#pragma once
#include <algorithm>
#include <cmath>

// Follow a microphone against its Room floor. The gain opens in 5 ms, stays through
// a 250 ms pause and closes over 60 ms.
class VoiceGate {
    static constexpr float rate = 48000, hold = .25f * rate, hysteresisDB = 4;
    float low = 0, power = 0, gain = 0, remaining = 0;

public:
    struct Threshold {
        float open, stay;
        explicit Threshold(float floorDB)
            : open(std::pow(10.f, floorDB / 10)), stay(open * std::pow(10.f, -hysteresisDB / 10)) {}
    };
    void reset() { low = power = gain = remaining = 0; }
    float next(float sample, const Threshold &threshold) {
        // Ignore stand rumble and use the compressor's 12 ms RMS time.
        static const float lowStep = -std::expm1(-2 * float(M_PI) * 120 / rate);
        static const float powerStep = -std::expm1(-1 / (.012f * rate));
        constexpr float attack = 1 / (.005f * rate), release = 1 / (.06f * rate);
        low += lowStep * (sample - low);
        const float voice = sample - low;
        power += powerStep * (voice * voice - power);
        if (power >= threshold.open || (remaining > 0 && power >= threshold.stay)) remaining = hold;
        else remaining = std::max(0.f, remaining - 1);
        gain = std::clamp(gain + (remaining > 0 ? attack : -release), 0.f, 1.f);
        return gain;
    }
    // Returns false when the whole block is silent.
    bool process(float *samples, unsigned frames, float floorDB) {
        const Threshold threshold(floorDB);
        bool open = false;
        for (unsigned i = 0; i < frames; ++i) {
            const float amount = next(samples[i], threshold);
            samples[i] *= amount;
            open |= amount > 0;
        }
        return open;
    }
};
