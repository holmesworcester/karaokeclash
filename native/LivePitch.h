#pragma once
#include <rubberband/rubberband-c.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <memory>

namespace karaoke_four {
constexpr int pitchShift = -5;

// The dry half of a blend. It waits for the shifted half, so that the two sing together. A new wait
// starts in a 5 ms crossfade.
class DryHalf {
    std::array<float, 1200> ring{};
    size_t write = 0;
    unsigned from = 0, to = 0;
    float moved = 1;
public:
    void reset(unsigned behind) {
        ring.fill(0);
        from = to = behind;
        moved = 1;
    }
    void process(float *x, unsigned frames, unsigned behind) {
        const auto heard = [&](unsigned lag) { return ring[(write + ring.size() - lag) % ring.size()]; };
        for (unsigned i = 0; i < frames; ++i) {
            if (moved >= 1 && behind != to) {
                from = to;
                to = behind;
                moved = 0;
            }
            ring[write] = x[i];
            moved = std::min(1.f, moved + 1.f / 240);
            x[i] = moved < 1 ? (1 - moved) * heard(from) + moved * heard(to) : heard(to);
            if (++write == ring.size()) write = 0;
        }
    }
};

class LivePitch {
    static constexpr unsigned feedFrames = 32;
    static constexpr int options = RubberBandOptionProcessRealTime | RubberBandOptionEngineFaster |
        RubberBandOptionThreadingNever | RubberBandOptionWindowShort | RubberBandOptionFormantPreserved |
        RubberBandOptionTransientsSmooth;
    std::unique_ptr<RubberBandState_, decltype(&rubberband_delete)> state;
    double interval;
    bool preserved = true;
    unsigned owed = 0;
public:
    explicit LivePitch(unsigned rate, double steps = 3, bool variable = false)
        : state(rubberband_new(rate, 1, options | (variable ? RubberBandOptionPitchHighConsistency
                                                          : RubberBandOptionPitchHighQuality),
                               1., std::exp2(steps / 12.)), rubberband_delete),
          interval(steps) {
        if (state) rubberband_set_max_process_size(state.get(), feedFrames);
    }
    bool ready() const { return bool(state); }
    // The shifter releases audio in uneven bursts. Start this far behind so that it never runs dry
    // mid-word. Measured over ten seconds at every whole step, with room for one more feed.
    static unsigned cushion(double steps) { return steps < -4 ? 912 : 592; }
    // Samples from the mic to the shifted voice. It is 11 to 13.5 ms from four steps down to an octave up.
    static unsigned late(double steps) { return steps < -4 ? 1080 : 576; }
    void reset(unsigned behind = 0) {
        if (state) rubberband_reset(state.get());
        owed = behind;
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
        const unsigned waiting = std::min(owed, frames);
        owed -= waiting;
        unsigned available = std::max(0, rubberband_available(state.get()));
        unsigned count = std::min(available, frames - waiting);
        float *wet = out + frames - count;
        std::fill(out, wet, 0.f);
        if (count) {
            unsigned got = rubberband_retrieve(state.get(), &wet, count);
            std::fill(wet + got, out + frames, 0.f);
        }
    }
};
}
