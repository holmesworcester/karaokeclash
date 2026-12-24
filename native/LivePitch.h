#pragma once
#include <rubberband/rubberband-c.h>
#include <algorithm>
#include <cmath>
#include <memory>

namespace karaoke_four {
constexpr int pitchShift = -5;

class LivePitch {
    static constexpr unsigned feedFrames = 32;
    static constexpr int options = RubberBandOptionProcessRealTime | RubberBandOptionEngineFaster |
        RubberBandOptionThreadingNever | RubberBandOptionWindowShort | RubberBandOptionFormantPreserved |
        RubberBandOptionTransientsSmooth;
    std::unique_ptr<RubberBandState_, decltype(&rubberband_delete)> state;
    double interval;
    bool preserved = true;
public:
    explicit LivePitch(unsigned rate, double steps = 3, bool variable = false)
        : state(rubberband_new(rate, 1, options | (variable ? RubberBandOptionPitchHighConsistency
                                                          : RubberBandOptionPitchHighQuality),
                               1., std::exp2(steps / 12.)), rubberband_delete),
          interval(steps) {
        if (state) rubberband_set_max_process_size(state.get(), feedFrames);
    }
    bool ready() const { return bool(state); }
    void reset() {
        if (state) rubberband_reset(state.get());
    }
    void process(const float *in, float *out, unsigned frames, double steps, bool preserve) {
        if (!state) {
            std::copy_n(in, frames, out);
            return;
        }
        if (steps != interval) {
            rubberband_set_pitch_scale(state.get(), std::exp2(steps / 12.));
            interval = steps;
        }
        if (preserve != preserved) {
            rubberband_set_formant_option(state.get(), preserve ? RubberBandOptionFormantPreserved
                                                                : RubberBandOptionFormantShifted);
            preserved = preserve;
        }
        // Feed small chunks so the shifter can release audio within this period.
        for (unsigned start = 0; start < frames; start += feedFrames) {
            const float *part = in + start;
            rubberband_process(state.get(), &part, std::min(feedFrames, frames - start), 0);
        }
        unsigned available = std::max(0, rubberband_available(state.get()));
        unsigned count = std::min(available, frames);
        float *wet = out + frames - count;
        std::fill(out, wet, 0.f);
        if (count) {
            unsigned got = rubberband_retrieve(state.get(), &wet, count);
            std::fill(wet + got, out + frames, 0.f);
        }
    }
};
}
