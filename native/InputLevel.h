#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>

// Brings whoever is singing to one level. It follows them over seconds, and only during their own
// lines: a rest never turns the next word up, and nor do the others coming through the speakers.
class InputLevel {
    // Test vocals arrive at the same level: SUNG_DB in performance_controls.py.
    static constexpr float sungDB = -20, lowest = -12, highest = 48;
    static constexpr float rise = .3f, fall = 2; // dB in each tenth of a second that somebody sings.
    static constexpr float forget = .9988f;      // 3 dB a minute, for a mic handed to somebody much quieter.
    static constexpr unsigned kept = 20;         // The last two seconds of singing.
    std::array<float, kept> power{};
    unsigned at = 0, heard = 0, counted = 0;
    float sum = 0, loudest = 0;
    std::atomic<float> gain{0}, next{NAN};
    std::atomic<bool> line{false};

    void hear(float now) {
        loudest = std::max(loudest * forget, now);
        if (now < .01f * loudest) return; // The room, or the others through the speakers.
        power[at] = now;
        at = (at + 1) % kept;
        heard = std::min(heard + 1, kept);
        if (heard < 3) return;
        float total = 0;
        for (unsigned i = 0; i < heard; ++i) total += power[i];
        const float current = gain.load(), wanted = std::clamp(sungDB - 10 * std::log10(total / heard), lowest, highest);
        gain.store(current + std::clamp(wanted - current, -fall, rise));
    }

public:
    // The desk starts each mic where its last singer left it.
    void start(float db) { next.store(std::clamp(db, lowest, highest)); }
    float db() const {
        const float db = next.load();
        return std::isnan(db) ? gain.load() : db;
    }
    // Whether this mic has words to sing right now.
    void follow(bool on) { line.store(on); }

    // Called by the audio thread before each block.
    void begin() {
        const float db = next.exchange(NAN);
        if (std::isnan(db)) return;
        gain.store(db);
        loudest = std::pow(10.f, (sungDB - db) / 10);
        at = heard = counted = 0;
        sum = 0;
    }
    void add(float sample, unsigned tenth) {
        if (!line.load()) return;
        sum += sample * sample;
        if (++counted < tenth) return;
        if (sum > 0) hear(sum / counted); // Nothing at all comes through a shut gate.
        sum = 0;
        counted = 0;
    }
};
