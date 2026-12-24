#pragma once
#include "ChoraleHarmony.h"
#include "RubberBandVocals.h"

class RubberBandChord {
    std::array<RubberBandVoice,4> voices;
    std::array<float,4> target{};
    std::array<int,4> previous{};
    std::array<unsigned,4> remaining{};
    unsigned rate;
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
        score_diction_reset(diction.get());
    }

    void render(float *mic, float *side, unsigned count, float pitch, const std::array<int,4> &keys,
                const float levels[4][2], float glideMs, bool jumped, bool consonants) {
        float mid[64]{}, wet[64];
        std::fill_n(side, count, 0.f);
        bool active = false;
        for (unsigned i = 0; i < voices.size(); ++i) {
            const int key = keys[i];
            if (key < 0) {
                voices[i].stop();
                previous[i] = -1;
                continue;
            }
            active = true;
            if (key != previous[i] || jumped) {
                remaining[i] = previous[i] < 0 || jumped ? 0 : unsigned(rate * .001f * glideMs);
                previous[i] = key;
            }
            if (remaining[i] <= count) {
                target[i] = key;
                remaining[i] = 0;
            } else {
                target[i] += (key - target[i]) * count / remaining[i];
                remaining[i] -= count;
            }
            voices[i].render(mic, wet, count, target[i] - pitch);
            const float gain = (levels[i][0] + levels[i][1]) * .5f;
            const float pan = (levels[i][1] - levels[i][0]) * .5f;
            for (unsigned j = 0; j < count; ++j) {
                mid[j] += gain * wet[j];
                side[j] += pan * wet[j];
            }
        }
        // Share one aligned S/T return across the chord, as on Chorale.
        score_diction_process(diction.get(), mic, mid, side, count);
        if (active || consonants) std::copy_n(mid, count, mic);
        else {
            std::fill_n(mic, count, 0.f);
            std::fill_n(side, count, 0.f);
        }
    }
};
