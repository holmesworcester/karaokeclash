#pragma once
#include "PluginLink.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <numeric>
#include <string>
#include <sys/types.h>

// The desk's end of a plug-in in its own process. The audio thread leaves sound in shared memory and
// takes what was finished since the last block, so it never waits. When nothing is there in time it
// hands back the dry voice, as late as the plug-in's would have been.
class PluginVoice {
    PluginLink *link = nullptr;
    int control = -1;
    pid_t process = -1;
    using Clock = std::chrono::steady_clock;
    Clock::time_point started = Clock::now(), unanswered{};
    std::string ask(int index, float value, const char *text);
    std::bitset<128> held;
    unsigned healthy = 0;
    uint64_t since = 0;
    std::atomic<unsigned> delay{PluginLink::block};
    int choirSize = 0;
    bool dry = true;
    float last[2]{}, gap[2]{};
    float gateLevel = 1.f;

public:
    std::atomic<unsigned> missed{0};       // Blocks the plug-in did not finish in time.

    // Control thread. Starting takes a while, so ask `state` until it leaves `starting`.
    PluginVoice(const char *host, const char *path, double rate, bool wait = false);
    ~PluginVoice();
    int state();
    // The plug-in has until the next callback. One of 256 frames makes it 256 late. An odd size can fill
    // a block early in one callback and need its sound late in the same one, so allow for both.
    void follow(unsigned frames) {
        frames = std::clamp(frames, 1u, 4096u);
        // Large choirs make several trips through Wine per block. Give them
        // two more blocks of headroom and report the extra delay to the desk.
        const unsigned minimum = (choirSize > 4 ? 3 : 1) * PluginLink::block;
        delay = std::max(minimum, frames + PluginLink::block - std::gcd(frames, PluginLink::block));
    }
    unsigned late() const { return delay + unsigned(link->latency); }
    const PluginLink &info() const { return *link; }
    std::string display(int index, float value);
    float value(int index, const char *text); // The setting the plug-in shows this way, or -1.

    // Audio thread.
    void begin(uint64_t frame);               // The mic was on another voice until this frame of the sound card.
    void notes(const std::bitset<128> &keys); // Held from the next sample on.
    void set(int index, float value) { link->target[index].store(value, std::memory_order_relaxed); }
    // `left` and `right` are the carrier going in and the plug-in's stereo coming out, with `source` of the dry mic.
    // When `restGate` is given (one target gain per sample, 0 in written rests and 1 during notes), the
    // output is gated with matching plug-in latency so exact rhythmic cuts are enforced even on a held vowel.
    bool render(const float *mic, float *left, float *right, unsigned n, float source, float bpm,
                const float *restGate = nullptr);
};
