// The sound card's callback with voice plug-ins in their own processes, at the speed of the sound card.
// plugin_voice_bench HOST PLUGIN SECONDS COUNT [name=value]...   Prints JSON, times in microseconds.
#include "PluginVoice.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <thread>
#include <unistd.h>
#include <vector>
using Clock = std::chrono::steady_clock;

int main(int count, char **v) {
    if (count < 5) return 2;
    constexpr unsigned N = 256;
    std::vector<std::unique_ptr<PluginVoice>> voices;
    for (int i = 0; i < std::atoi(v[4]); ++i) voices.push_back(std::make_unique<PluginVoice>(v[1], v[2], 48000));
    for (auto &voice : voices) {
        while (voice->state() == PluginLink::starting) std::this_thread::sleep_for(std::chrono::milliseconds(10));
        if (voice->state() != PluginLink::ready) { std::fprintf(stderr, "%s\n", voice->info().message); return 1; }
        int notes = 0;
        if (std::sscanf(v[2], "midi-choir:%d:", &notes) == 1) {
            std::bitset<128> chord;
            for (int i = 0; i < notes; ++i) chord.set((48 + i) % 128);
            voice->begin(0);
            voice->notes(chord);
        }
        for (int a = 5; a < count; ++a)
            for (int i = 0; i < voice->info().count; ++i) {
                const std::string name = voice->info().parameters[i].name;
                if (!std::strncmp(v[a], (name + "=").c_str(), name.size() + 1)) voice->set(i, std::atof(v[a] + name.size() + 1));
            }
    }
    // Realtime from the service PipeWire asks, as the desk's own callback has.
    rlimit limit{200000, 200000};
    setrlimit(RLIMIT_RTTIME, &limit);
    const auto ask = "busctl call org.freedesktop.RealtimeKit1 /org/freedesktop/RealtimeKit1 org.freedesktop.RealtimeKit1 "
        "MakeThreadRealtimeWithPID ttu " + std::to_string(getpid()) + " " + std::to_string(syscall(SYS_gettid)) + " 20 >&2";
    const bool realtime = !std::system(ask.c_str());
    std::array<float, N> mic, left, right;
    for (unsigned i = 0; i < N; ++i) mic[i] = .2f * std::sin(i * float(2 * M_PI * 2 / N));
    std::vector<double> took;
    double wet = 0, peak = 0;
    timespec next;
    clock_gettime(CLOCK_MONOTONIC, &next);
    for (size_t b = 0, end = size_t(std::atof(v[3]) * 48000 / N); b < end; ++b) {
        const auto start = Clock::now();
        for (auto &voice : voices) {
            for (unsigned i = 0; i < N; ++i) left[i] = right[i] = float((i * 7) % 100) / 200 - .25f;
            voice->render(mic.data(), left.data(), right.data(), N, 0, 120);
        }
        took.push_back(std::chrono::duration<double, std::micro>(Clock::now() - start).count());
        // The mic repeats every block, so a dry voice would be the same as what went in.
        if (b > end / 2) for (unsigned i = 0; i < N; ++i) {
            wet = std::max(wet, double(std::abs(left[i] - mic[i])));
            peak = std::max(peak, double(std::abs(left[i])));
        }
        next.tv_nsec += 5333333;
        if (next.tv_nsec >= 1000000000) next.tv_nsec -= 1000000000, ++next.tv_sec;
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, nullptr);
    }
    std::sort(took.begin(), took.end());
    unsigned missed = 0, running = 0;
    for (auto &voice : voices) missed += voice->missed, running += voice->state() == PluginLink::ready;
    std::printf("{\"plugins\": %u, \"blocks\": %zu, \"median\": %.1f, \"p999\": %.1f, \"worst\": %.1f, \"missed\": %u, "
                "\"wet\": %.3f, \"peak\": %.3f, \"realtime\": [%d, %d]}\n", running, took.size(), took[took.size() / 2],
                took[size_t(took.size() * .999)], took.back(), missed, wet, peak, realtime, voices[0]->info().realtime.load());
}
