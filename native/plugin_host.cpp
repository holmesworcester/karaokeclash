// Runs one VST3 effect for the desk in a process of its own, so that a plug-in or Wine can stall or
// crash without touching the sound. The desk starts it with the shared memory and a control socket.
#include "PluginHost.h"
#include "PluginLink.h"
#include "MidiChoir.h"
#include <csignal>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <poll.h>
#include <spawn.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>

namespace {
namespace fs = std::filesystem;

// PipeWire gets realtime threads from the same service. No root or raised limits needed, but it stops at
// 15 processes for one user. A bridged plug-in takes two.
bool realtime(pid_t process, pid_t thread) {
    std::string pid = std::to_string(process), tid = std::to_string(thread);
    const char *command[] = {"busctl", "call", "org.freedesktop.RealtimeKit1", "/org/freedesktop/RealtimeKit1",
        "org.freedesktop.RealtimeKit1", "MakeThreadRealtimeWithPID", "ttu", pid.c_str(), tid.c_str(), "15", nullptr};
    pid_t child;
    int status = 1;
    return !posix_spawnp(&child, command[0], nullptr, nullptr, const_cast<char **>(command), environ) &&
        waitpid(child, &status, 0) == child && status == 0;
}

// Wine's half of a bridged plug-in is a separate process. It inherits this one's marker, and yabridge
// names the threads that render sound.
bool bridgeRealtime(const std::string &marker) {
    bool all = true;
    std::error_code gone;
    for (auto &entry : fs::directory_iterator("/proc", gone)) {
        const auto pid = std::atoi(entry.path().filename().c_str());
        if (pid <= 0 || pid == getpid()) continue;
        std::ifstream file(entry.path() / "environ", std::ios::binary);
        const std::string environment((std::istreambuf_iterator<char>(file)), {});
        if (environment.find(marker) == std::string::npos) continue;
        for (auto &task : fs::directory_iterator(entry.path() / "task", gone)) {
            std::string name;
            std::ifstream(task.path() / "comm") >> name;
            if (name.rfind("audio-", 0) == 0) all &= realtime(pid, std::atoi(task.path().filename().c_str()));
        }
    }
    return all;
}

void play(PluginLink &link, plugin::Effect &effect, const std::vector<int> &places, std::atomic<pid_t> &thread, MidiChoir *choir) {
    thread = pid_t(syscall(SYS_gettid));
    constexpr unsigned ring = PluginLink::ring, n = PluginLink::block;
    std::vector<float> sent(places.size(), NAN);
    std::array<float, PluginLink::block> mic, side[2], wet[2];
    const float *carrier[] = {side[0].data(), side[1].data()};
    uint32_t note = 0;
    while (true) {
        while (sem_wait(&link.work)) {}
        while (true) {
            // After a stall, sound the desk has already gone past is no use to it.
            const uint64_t used = link.used.load(std::memory_order_acquire);
            const uint64_t at = std::max(link.rendered.load(), used - used % n);
            if (link.written.load(std::memory_order_acquire) < at + n) break;
            for (unsigned i = 0; i < n; ++i) {
                const unsigned from = (at + i) % ring;
                mic[i] = link.mic[from];
                for (int c : {0, 1}) side[c][i] = link.carrier[c][from];
            }
            for (size_t i = 0; i < places.size(); ++i)
                if (const float value = link.target[i].load(); value != sent[i] &&
                        effect.changes.push(effect.parameters[places[i]].id, value)) sent[i] = value;
            const uint32_t notes = link.noteCount.load(std::memory_order_acquire);
            if (notes - note > PluginLink::maxNotes) note = notes - PluginLink::maxNotes;
            unsigned offset = 0;
            for (; note != notes; ++note) {
                const auto &next = link.notes[note % PluginLink::maxNotes];
                if (next.at >= at + n) break;
                Steinberg::Vst::Event e{};
                e.sampleOffset = next.at > at ? int(next.at - at) : 0;
                if (next.on) {
                    e.type = Steinberg::Vst::Event::kNoteOnEvent;
                    e.noteOn.pitch = next.key;
                    e.noteOn.velocity = .8f;
                    e.noteOn.noteId = next.key;
                } else {
                    e.type = Steinberg::Vst::Event::kNoteOffEvent;
                    e.noteOff.pitch = next.key;
                    e.noteOff.noteId = next.key;
                }
                if (!choir) effect.events.addEvent(e);
                else {
                    if (unsigned(e.sampleOffset) != offset) {
                        choir->route(offset);
                        choir->envelope(offset, e.sampleOffset);
                        offset = e.sampleOffset;
                    }
                    choir->note(e);
                }
            }
            effect.context.tempo = link.bpm.load();
            if (choir) {
                choir->route(offset);
                choir->envelope(offset, n);
                if (!choir->render(mic.data(), carrier, wet[0].data(), wet[1].data(), effect.context.tempo)) _exit(3);
            } else if (!effect.render(mic.data(), carrier, wet[0].data(), wet[1].data(), n)) _exit(3);
            for (unsigned i = 0; i < n; ++i)
                for (int c : {0, 1}) link.wet[c][(at + i) % ring] = std::isfinite(wet[c][i]) ? wet[c][i] : 0.f;
            link.rendered.store(at + n, std::memory_order_release);
            if (link.wait) sem_post(&link.answer);
        }
    }
}
} // namespace

int main(int count, char **arguments) {
    if (count != 3 && count != 5) return 2;
    auto *link = static_cast<PluginLink *>(mmap(nullptr, sizeof(PluginLink), PROT_READ | PROT_WRITE, MAP_SHARED,
                                                 PluginLink::memory, 0));
    if (link == MAP_FAILED) return 2;
    close(PluginLink::memory);
    // The realtime service insists on the first limit. Wine's processes inherit both.
    rlimit limit{200000, 200000};
    setrlimit(RLIMIT_RTTIME, &limit);
    // Skip the crash report. Ubuntu's keeps a crashed process around for seconds, and the desk is waiting to
    // start another. 1 is the kernel's own value for this; 0 still runs a report that is piped to a program.
    const rlimit none{1, 1};
    setrlimit(RLIMIT_CORE, &none);
    const std::string marker = "KARAOKE_PLUGIN_PROCESS=" + std::to_string(getpid()) + "-";
    setenv("KARAOKE_PLUGIN_PROCESS", (std::to_string(getpid()) + "-").c_str(), 1);
    try {
        std::unique_ptr<MidiChoir> choir;
        std::unique_ptr<plugin::Effect> single;
        const double rate = std::atof(arguments[2]);
        if (count == 5) {
            const int voices = std::atoi(arguments[4]);
            if (std::string(arguments[3]) != "--midi-choir" || voices < 1 || voices > 128)
                throw std::runtime_error("Invalid MIDI choir size");
            choir = std::make_unique<MidiChoir>(arguments[1], rate, voices);
        }
        else single = std::make_unique<plugin::Effect>(arguments[1], rate, PluginLink::block);
        auto &effect = choir ? choir->first() : *single;
        if (!choir) effect.learn();
        std::vector<int> places; // JUCE adds 2,080 MIDI controllers to every list. Leave them out.
        for (size_t i = 0; !choir && i < effect.parameters.size() && places.size() < PluginLink::maxParameters; ++i) {
            const auto &p = effect.parameters[i];
            if (p.name.empty() || p.name.rfind("MIDI CC ", 0) == 0) continue;
            auto &out = link->parameters[places.size()];
            out.id = p.id;
            out.steps = p.steps;
            out.flags = p.flags;
            // A plug-in can start from other values than the defaults it lists. Keep what it starts with.
            out.initial = float(effect.controller->getParamNormalized(p.id));
            std::snprintf(out.name, sizeof out.name, "%s", p.name.c_str());
            link->target[places.size()] = out.initial;
            places.push_back(int(i));
        }
        link->count = int(places.size());
        link->latency = int(std::min<uint32_t>(effect.audio->getLatencySamples(), PluginLink::ring / 2));
        link->sidechain = effect.sidechain;
        link->midi = effect.midi;
        std::snprintf(link->message, sizeof link->message, "%s", effect.name.c_str());
        std::array<float, PluginLink::block> quiet{}, left, right;
        const float *carrier[] = {quiet.data(), quiet.data()};
        if (choir) {
            if (!choir->render(quiet.data(), carrier, left.data(), right.data(), 120)) throw std::runtime_error("Auto-Tune does not render");
        } else if (!effect.render(quiet.data(), carrier, left.data(), right.data(), PluginLink::block)) throw std::runtime_error("does not render");
        std::atomic<pid_t> thread{0};
        std::thread(play, std::ref(*link), std::ref(effect), std::cref(places), std::ref(thread), choir.get()).detach();
        while (!thread) std::this_thread::yield();
        link->realtime = !link->wait && realtime(getpid(), thread) & bridgeRealtime(marker);
        link->state.store(PluginLink::ready, std::memory_order_release);
        PluginLink::Ask ask;
        while (recv(PluginLink::control, &ask, sizeof ask, 0) == sizeof ask) {
            const bool known = ask.index >= 0 && ask.index < link->count;
            ask.text[sizeof ask.text - 1] = 0;
            const auto text = !known ? std::string() : ask.text[0] ? effect.value(places[ask.index], ask.text)
                : effect.display(places[ask.index], ask.value);
            send(PluginLink::control, text.c_str(), text.size() + 1, MSG_NOSIGNAL);
        }
        // The desk has finished with this plug-in. Its Wine half sees this process end and follows.
        _exit(0);
    } catch (const std::exception &error) {
        std::snprintf(link->message, sizeof link->message, "%s", error.what());
        link->state.store(PluginLink::failed, std::memory_order_release);
        _exit(1);
    }
}
