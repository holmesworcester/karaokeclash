// Random-access overlap-add for decoded PCM. Grain positions follow the beat
// grid, and both stereo channels share a splice so the original pitch and
// stereo image survive a tempo change. All buffers belong to the audio thread.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>

struct TempoWarp {
    static constexpr int hop = 1024, search = 720;
    const int16_t *audio = nullptr;
    int64_t older = 0, newer = 0;
    int phase = 0;
    double expected = -1;

    template<int channels>
    void read(const int16_t *pcm, int64_t first, int64_t end, double frame,
              double speed, float *out) {
        // An opening pickup can put the first bar line before the file.
        // Both grain search and direct reads must treat that time as silence.
        first = std::max<int64_t>(0, first);
        int64_t at = std::llround(frame);
        auto sample = [&](int64_t i, int ch) -> float {
            return i >= first && i < end ? pcm[i*channels+ch] : 0;
        };
        if (std::abs(speed - 1.) < .00002) {
            for (int c=0; c<channels; ++c) out[c] = sample(frame < end ? std::min(at, end-1) : at, c);
            audio = nullptr;
            return;
        }
        if (pcm != audio || std::abs(frame - expected) > 2) {
            audio = pcm;
            older = newer = at;
            phase = 0;
        } else if (phase == hop) {
            older = newer + hop;
            // Match the audible overlap to the next grain near the musical
            // cursor. On silence or equally good matches prefer the cursor.
            newer = at;
            constexpr int stride = 4, spacing = 12, taps = 1 + 511 / spacing;
            constexpr int candidates = 1 + 2 * search / stride;
            static_assert(spacing % stride == 0);
            std::array<std::array<float,taps>,channels> overlap;
            std::array<double,channels> power{};
            for (int c=0; c<channels; ++c) {
                for (int k=0; k<taps; ++k) {
                    float x = sample(older + k*spacing, c);
                    overlap[c][k] = x;
                    power[c] += x*x;
                }
            }
            // Both outputs use the same splice. A panned stem can have no
            // usable waveform on the left channel.
            int ch = std::max_element(power.begin(), power.end()) - power.begin();
            if (power[ch] > 0) {
                // Neighbouring candidates reuse nearly all of these samples.
                // Fetch and bounds-check each position once per grain.
                std::array<float,candidates + (taps-1)*spacing/stride> window;
                for (size_t i=0; i<window.size(); ++i)
                    window[i] = sample(at - search + int(i)*stride, ch);
                double best = -2;
                for (int i=0; i<candidates; ++i) {
                    int offset = i*stride - search;
                    int64_t candidate = at + offset;
                    if (candidate < first || candidate >= end) continue;
                    double xy = 0, bb = 0;
                    for (int k=0; k<taps; ++k) {
                        float b = window[i + k*(spacing/stride)];
                        xy += overlap[ch][k]*b;
                        bb += b*b;
                    }
                    double quality = xy / std::sqrt(power[ch]*bb+1.) - .015*std::abs(offset)/search;
                    if (quality > best) { best = quality; newer = candidate; }
                }
            }
            phase = 0;
        }
        float blend = float(phase)/hop;
        for (int c=0; c<channels; ++c)
            out[c] = (1-blend)*sample(older+phase, c) + blend*sample(newer+phase, c);
        ++phase;
        expected = frame + speed;
    }
};
