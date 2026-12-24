#pragma once
#include <algorithm>
#include <atomic>
#include <cmath>
#include <vector>

// Mix the generated backing into the lane's mid/side signal.
class HarmonyMix {
    std::atomic<float> level{1.f}, pan{0.f}, width{0.f};
    std::vector<float> history;
    size_t early = 0, write = 0, valid = 0;
    float step = 0, leftGain = 1, rightGain = 1, spread = 0;
    bool active = false;

public:
    void prepare(double rate) {
        early = std::max(1L, std::lround(.011 * rate));
        history.assign(std::max(2L, std::lround(.023 * rate)), 0.f);
        step = 1.f / (.010f * rate);
        reset();
    }

    void set(float db, float position, float amount) {
        if (!std::isfinite(db) || !std::isfinite(position) || !std::isfinite(amount)) return;
        level = db <= -60.f ? 0.f : std::pow(10.f, std::min(db, 12.f) / 20.f);
        pan = std::clamp(position, -1.f, 1.f);
        width = std::clamp(amount, 0.f, 1.f);
    }

    void reset() { active = false; valid = 0; }

    void add(const float *backing, float *mid, float *side, unsigned frames) {
        // Constant-power pan normalized to the original unity center gain.
        const float gain = level.load(), position = pan.load(), amount = width.load();
        const float angle = position * .7853981634f;
        const float center = gain * std::cos(angle), offset = gain * std::sin(angle);
        const float left = center - offset, right = center + offset;
        if (!active) {
            leftGain = left;
            rightGain = right;
            spread = amount;
            active = true;
        }
        for (unsigned i = 0; i < frames; ++i) {
            leftGain += std::clamp(left - leftGain, -step, step);
            rightGain += std::clamp(right - rightGain, -step, step);
            spread += std::clamp(amount - spread, -step, step);
            const float x = backing[i];
            size_t tap = write >= early ? write - early : write + history.size() - early;
            const float first = valid >= early ? history[tap] : 0.f;
            const float second = valid == history.size() ? history[write] : 0.f;
            history[write] = x;
            if (++write == history.size()) write = 0;
            if (valid < history.size()) ++valid;
            // Two fixed, short taps decorate only the side signal. Summing to
            // mono recovers the direct harmony, including its consonants.
            mid[i] += .5f * (rightGain + leftGain) * x;
            side[i] += .5f * ((rightGain - leftGain) * x +
                              std::min(leftGain, rightGain) * spread * (first - second));
        }
    }
};
