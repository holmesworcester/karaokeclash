#pragma once
#include "ChoraleHarmony.h"
#include "RubberBandVocals.h"

#include <atomic>

// Control-thread targets. The audio thread alone owns the blend and EQ history.
struct RubberChordSound {
    std::atomic<float> wet{1}, treble{1}, detune{0}, drive{0};
    std::atomic<unsigned> voices{4};
    std::atomic<bool> preserve{true};
private:
    float mix = -1, high = 1, lowMid = 0, lowSide = 0, heat = 0;
public:
    void clear() { mix = -1; lowMid = lowSide = 0; }

    // Compare at the same point in the signal chain. Keep the chord running
    // while dry so a return to the effect never restarts its pitch detector.
    void blend(const float *dry, float *mid, float *side, unsigned n, float rate) {
        const float goal = wet.load(), shelf = treble.load(), saturation = drive.load();
        if (mix < 0) { mix = goal; high = shelf; heat = saturation; }
        const float step = 1.f / (.006f * rate);
        const float filter = 1 - std::exp(-2.f * 3.14159265f * 1600.f / rate);
        for (unsigned i = 0; i < n; ++i) {
            mix += std::clamp(goal - mix, -step, step);
            high += std::clamp(shelf - high, -step, step);
            lowMid += filter * (mid[i] - lowMid);
            lowSide += filter * (side[i] - lowSide);
            float m = mid[i] + (high - 1) * (mid[i] - lowMid);
            float s = side[i] + (high - 1) * (side[i] - lowSide);
            heat += std::clamp(saturation - heat, -16 * step, 16 * step);
            if (heat > 0) {
                // Saturate the wet stereo pair together, keeping its pan. Match
                // the original level at a typical vocal peak of -18 dBFS.
                const float peak = std::abs(m) + std::abs(s);
                const float gain = std::sqrt((1 + heat * heat / 64) / (1 + peak * peak * heat * heat));
                m *= gain;
                s *= gain;
            }
            mid[i] = (1 - mix) * dry[i] + mix * m;
            side[i] = mix * s;
        }
    }
};

class RubberBandChord {
    std::array<RubberBandVoice,4> voices;
    std::array<float,4> target{};
    std::array<int,4> previous{};
    std::array<unsigned,4> remaining{};
    unsigned rate;
    float voiceGate = 0;
    std::unique_ptr<Diction, decltype(&score_diction_free)> diction;

public:
    explicit RubberBandChord(unsigned hz)
        : voices{RubberBandVoice(hz), RubberBandVoice(hz), RubberBandVoice(hz), RubberBandVoice(hz)},
          rate(hz), diction(score_diction_new(hz, hz / 100), score_diction_free) {
        reset();
    }

    void reset() {
        for (auto &voice : voices) voice.stop();
        previous.fill(-1);
        voiceGate = 0;
        score_diction_reset(diction.get());
    }

    void render(float *mic, float *side, unsigned count, float pitch, const std::array<int,4> &keys,
                const float levels[4][2], float glideMs, bool jumped, bool consonants,
                const RubberChordSound &sound, int singer, float width) {
        // Wait for the first reliable pitch before opening the shifted
        // voices. Diction still receives the full consonant on the mic clock.
        float gated[64], mid[64]{}, wet[64];
        const bool pitched = pitch >= 0;
        const float sourcePitch = pitched ? pitch : float(singer);
        const float openStep = 1.f / (.003f * rate);
        const float closeStep = 1.f / (.012f * rate);
        for (unsigned j = 0; j < count; ++j) {
            if (pitched) voiceGate = std::min(1.f, voiceGate + openStep);
            else voiceGate = std::max(0.f, voiceGate - closeStep);
            gated[j] = mic[j] * voiceGate;
        }
        std::fill_n(side, count, 0.f);
        // Keep the notes nearest the singer when thinning a chord. Rank by
        // the stable register, not the instantaneous vibrato. Preserve tied slots.
        std::array<unsigned,4> order{};
        unsigned available = 0;
        for (unsigned i = 0; i < keys.size(); ++i) {
            if (keys[i] < 0) continue;
            unsigned at = available++;
            while (at && std::abs(keys[i] - singer) < std::abs(keys[order[at-1]] - singer)) {
                order[at] = order[at-1];
                --at;
            }
            order[at] = i;
        }
        const unsigned used = std::min(available, sound.voices.load());
        const float scale = used ? std::sqrt(float(available) / used) : 1;
        const float spread = sound.detune.load();
        const bool preserve = sound.preserve.load();
        for (unsigned i = 0; i < voices.size(); ++i) {
            const auto end = order.begin() + used;
            const auto part = std::find(order.begin(), end, i);
            const int key = part == end ? -1 : keys[i];
            if (key < 0) {
                voices[i].stop();
                previous[i] = -1;
                continue;
            }
            if (key != previous[i] || jumped) {
                const bool snap = previous[i] < 0 || jumped || (!pitched && voiceGate == 0);
                remaining[i] = snap ? 0 : unsigned(rate * .001f * glideMs);
                previous[i] = key;
            }
            if (remaining[i] <= count) {
                target[i] = key;
                remaining[i] = 0;
            } else {
                target[i] += (key - target[i]) * count / remaining[i];
                remaining[i] -= count;
            }
            // Spread in cents, symmetric about the written notes, even when
            // the order of the underlying readers changes between chords.
            int below = 0;
            for (unsigned j = 0; j < used; ++j) below += keys[order[j]] < key;
            const float position = used > 1 ? 2.f * below / (used - 1) - 1 : 0;
            const float offset = spread * position;
            voices[i].render(gated, wet, count, target[i] + offset - sourcePitch, preserve);
            const float gain = scale * (levels[i][0] + levels[i][1]) * .5f;
            // Give doubled, centred score parts a stereo image too.
            const float pan = levels[i][1] == levels[i][0]
                ? gain * width * position * std::min(.7f, spread * 5)
                : scale * (levels[i][1] - levels[i][0]) * .5f;
            for (unsigned j = 0; j < count; ++j) {
                mid[j] += gain * wet[j];
                side[j] += pan * wet[j];
            }
        }
        // Share one aligned S/T return across the chord, as on Chorale.
        score_diction_process(diction.get(), mic, mid, side, count);
        if (used || consonants) std::copy_n(mid, count, mic);
        else {
            std::fill_n(mic, count, 0.f);
            std::fill_n(side, count, 0.f);
        }
    }
};
