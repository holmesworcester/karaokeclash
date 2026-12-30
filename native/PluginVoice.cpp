#include "PluginVoice.h"
#include <algorithm>
#include <cerrno>
#include <csignal>
#include <cstdlib>
#include <ctime>
#include <fcntl.h>
#include <new>
#include <poll.h>
#include <spawn.h>
#include <stdexcept>
#include <string_view>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>

PluginVoice::PluginVoice(const char *host, const char *path, double rate, bool wait) {
    constexpr std::string_view prefix = "midi-choir:";
    if (std::string_view(path).rfind(prefix, 0) == 0) {
        choirSize = std::atoi(path + prefix.size());
        follow(PluginLink::block);
    }
    const int memory = memfd_create("karaoke-plugin", MFD_CLOEXEC);
    if (memory < 0 || ftruncate(memory, sizeof(PluginLink))) throw std::runtime_error("no shared memory");
    void *shared = mmap(nullptr, sizeof(PluginLink), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_POPULATE, memory, 0);
    int ends[2];
    if (shared == MAP_FAILED || socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, ends)) {
        close(memory);
        throw std::runtime_error("no shared memory");
    }
    link = new (shared) PluginLink{};
    link->wait = wait;
    link->bpm = 120;
    sem_init(&link->work, 1, 0);
    sem_init(&link->answer, 1, 0);
    // Move both clear of 3 and 4 first, so neither lands on the other.
    const int first = fcntl(memory, F_DUPFD_CLOEXEC, 10), second = fcntl(ends[1], F_DUPFD_CLOEXEC, 10);
    posix_spawn_file_actions_t files;
    posix_spawn_file_actions_init(&files);
    posix_spawn_file_actions_adddup2(&files, first, PluginLink::memory);
    posix_spawn_file_actions_adddup2(&files, second, PluginLink::control);
    const auto hz = std::to_string(rate);
    const char *command[] = {host, path, hz.c_str(), nullptr};
    const int error = posix_spawn(&process, host, &files, nullptr, const_cast<char **>(command), environ);
    posix_spawn_file_actions_destroy(&files);
    for (int fd : {memory, ends[1], first, second}) close(fd);
    control = ends[0];
    if (error) {
        process = -1;
        std::snprintf(link->message, sizeof link->message, "cannot run %s", host);
        link->state = PluginLink::failed;
    }
}

PluginVoice::~PluginVoice() {
    close(control); // The process ends when its socket does.
    if (process > 0)
        std::thread([pid = process] {
            for (int i = 0; i < 100; ++i) {
                if (waitpid(pid, nullptr, WNOHANG)) return;
                std::this_thread::sleep_for(std::chrono::milliseconds(20));
            }
            kill(pid, SIGKILL);
            waitpid(pid, nullptr, 0);
        }).detach();
    munmap(link, sizeof(PluginLink));
}

int PluginVoice::state() {
    int now = link->state.load(std::memory_order_acquire);
    if (now == PluginLink::starting && process > 0 && Clock::now() - started > std::chrono::seconds(30)) {
        kill(process, SIGKILL);
        waitpid(process, nullptr, 0);
        process = -1;
        std::snprintf(link->message, sizeof link->message, "took more than 30 seconds to start");
        link->state = now = PluginLink::failed;
    }
    if (process > 0 && waitpid(process, nullptr, WNOHANG) == process) {
        process = -1;
        if (now != PluginLink::failed) {
            if (now == PluginLink::starting) std::snprintf(link->message, sizeof link->message, "stopped while starting");
            link->state = now = PluginLink::failed;
        }
    }
    return now;
}

std::string PluginVoice::ask(int index, float value, const char *text) {
    // The desk draws many dials at once. Don't wait on each of them for a plug-in that has stalled.
    if (Clock::now() - unanswered < std::chrono::seconds(1)) return "";
    PluginLink::Ask question{index, value, {}};
    std::snprintf(question.text, sizeof question.text, "%s", text);
    char answer[600];
    while (recv(control, answer, sizeof answer, MSG_DONTWAIT) > 0) {} // One that came too late.
    pollfd ready{control, POLLIN, 0};
    if (send(control, &question, sizeof question, MSG_NOSIGNAL | MSG_DONTWAIT) != sizeof question ||
        poll(&ready, 1, 100) != 1) {
        unanswered = Clock::now();
        return "";
    }
    const auto size = recv(control, answer, sizeof answer, MSG_DONTWAIT);
    return size > 0 ? std::string(answer, size - 1) : "";
}
std::string PluginVoice::display(int index, float value) { return ask(index, value, ""); }
float PluginVoice::value(int index, const char *text) {
    const auto found = ask(index, 0, text);
    return found.empty() ? -1 : std::strtof(found.c_str(), nullptr);
}

void PluginVoice::begin(uint64_t frame) {
    // A word can start anywhere in a callback. Every block for the plug-in still ends with one, or it
    // would only be complete when its sound is already due.
    since = link->written.load(std::memory_order_relaxed);
    for (; !link->wait && (since - frame) % PluginLink::block; ++since)
        link->mic[since % PluginLink::ring] = link->carrier[0][since % PluginLink::ring] = link->carrier[1][since % PluginLink::ring] = 0;
    link->written.store(since, std::memory_order_release);
    dry = false; // Its first sound is as late as its last, so start without the dry voice between them.
    healthy = 0;
    last[0] = last[1] = gap[0] = gap[1] = 0;
    gateLevel = 1.f;
}

void PluginVoice::notes(const std::bitset<128> &keys) {
    if (keys == held) return;
    auto count = link->noteCount.load(std::memory_order_relaxed);
    const auto at = link->written.load(std::memory_order_relaxed);
    // Release ended notes before pressing new ones so monophonic plug-ins (like Auto-Tune MIDI Perform)
    // treat downward transitions the same as upward ones.
    for (unsigned k = 0; k < 128; ++k)
        if (held[k] && !keys[k]) link->notes[count++ % PluginLink::maxNotes] = {at, uint8_t(k), false};
    for (unsigned k = 0; k < 128; ++k)
        if (keys[k] && !held[k]) link->notes[count++ % PluginLink::maxNotes] = {at, uint8_t(k), true};
    held = keys;
    link->noteCount.store(count, std::memory_order_release);
}

bool PluginVoice::render(const float *mic, float *left, float *right, unsigned n, float source, float bpm,
                         const float *restGate) {
    // The dry send belongs to the underlying playlist vocoder, not its Force MIDI override.
    if (choirSize) source = 0;
    constexpr unsigned ring = PluginLink::ring;
    link->bpm.store(bpm, std::memory_order_relaxed);
    const uint64_t at = link->written.load(std::memory_order_relaxed), end = at + n;
    for (unsigned i = 0; i < n; ++i) {
        const unsigned to = (at + i) % ring;
        link->mic[to] = mic[i];
        link->carrier[0][to] = left[i];
        link->carrier[1][to] = right[i];
    }
    link->written.store(end, std::memory_order_release);
    sem_post(&link->work);
    const unsigned delay = this->delay;
    const uint64_t need = end > since + delay ? end - delay : 0;
    if (link->wait) {
        timespec limit;
        clock_gettime(CLOCK_REALTIME, &limit);
        limit.tv_sec += 5;
        while (link->rendered.load(std::memory_order_acquire) < need)
            if (sem_timedwait(&link->answer, &limit) && errno == ETIMEDOUT) break;
    }
    const bool done = link->rendered.load(std::memory_order_acquire) >= need;
    if (!done) missed.fetch_add(1, std::memory_order_relaxed);
    healthy = done ? std::min(healthy + n, ring) : 0;
    // Return after a run of finished blocks, so that a struggling plug-in doesn't flicker.
    const bool wasDry = dry;
    dry = !done || (dry && healthy < (link->wait ? 1 : 4096));
    // Smooth the output rest gate (2 ms open, 3 ms cut at 48 kHz) aligned directly to the recording clock.
    constexpr float attackStep = 1.f / 96.f, releaseStep = 1.f / 144.f;
    std::array<float, ScoredVst::blockSize> env{};
    for (unsigned i = 0; i < n; ++i) {
        const float target = !choirSize && restGate ? restGate[i] : 1.f;
        gateLevel += std::clamp(target - gateLevel, -releaseStep, attackStep);
        env[i] = gateLevel;
    }
    float *out[] = {left, right};
    const uint64_t start = since + delay, late = this->late();
    for (int c : {0, 1}) {
        for (unsigned i = 0; i < n; ++i) {
            const uint64_t from = at + i;
            const float voice = from >= since + late ? link->mic[(from - late) % ring] : 0.f;
            float value = dry ? voice : source * voice;
            if (!dry && from >= start) value += link->wet[c][(from - delay) % ring];
            value *= env[i];
            if (!i && dry != wasDry) gap[c] = last[c] - value; // Join the two without a click.
            gap[c] *= .985f;
            out[c][i] = value + gap[c];
        }
        last[c] = out[c][n - 1];
    }
    link->used.store(end > delay ? end - delay : 0, std::memory_order_release);
    return !dry;
}
