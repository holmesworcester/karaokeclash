#pragma once
// Throat length for one singer, the control Auto-Tune calls Throat. It moves the resonances of the
// voice and leaves its pitch alone. A longer throat brings them down, a shorter one raises them.
//
// Each frame's smooth spectral envelope is found through the cepstrum, then every bin is turned up or
// down to where that envelope would be on the other throat. Phases stay, so the note can't move.
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>

namespace mic_effects {

class Throat {
public:
    static constexpr unsigned size = 1024, hop = 256, latency = size;

private:
    static constexpr unsigned lifter = 112, lifterFlat = 88; // Preserves vocal formants cleanly while avoiding harmonic ripple and Gibbs ringing.
    using Frame = std::array<std::complex<float>, size>;
    std::array<float, size> window{}, input{}, output{};
    std::array<float, lifter> lifterWin{};
    std::array<std::complex<float>, size / 2> turn{};
    unsigned at = 0, since = 0;
    bool engaged = false;

    void fft(Frame &x, bool back) const {
        for (unsigned i = 1, j = 0; i < size; ++i) {
            unsigned bit = size >> 1;
            for (; j & bit; bit >>= 1) j ^= bit;
            j |= bit;
            if (i < j) std::swap(x[i], x[j]);
        }
        for (unsigned len = 2; len <= size; len <<= 1) {
            const unsigned step = size / len;
            for (unsigned i = 0; i < size; i += len)
                for (unsigned k = 0; k < len / 2; ++k) {
                    const auto w = back ? std::conj(turn[k * step]) : turn[k * step];
                    const auto a = x[i + k], b = x[i + k + len / 2] * w;
                    x[i + k] = a + b;
                    x[i + k + len / 2] = a - b;
                }
        }
        if (back)
            for (auto &v : x) v /= float(size);
    }

    void smooth(std::array<float, size> &level) const {
        Frame c;
        for (unsigned i = 0; i < size; ++i) c[i] = level[i];
        fft(c, true);
        for (unsigned i = 1; i < lifter; ++i) {
            c[i] *= lifterWin[i];
            c[size - i] *= lifterWin[i];
        }
        for (unsigned i = lifter; i <= size - lifter; ++i) c[i] = 0;
        fft(c, false);
        for (unsigned i = 0; i < size; ++i) level[i] = c[i].real();
    }

    // The envelope rides over the harmonics instead of averaging them with the gaps between.
    void envelope(const std::array<float, size> &level, std::array<float, size> &shape) const {
        auto held = level;
        for (int pass = 0; pass < 4; ++pass) {
            shape = held;
            smooth(shape);
            for (unsigned i = 0; i < size; ++i) held[i] = std::max(level[i], shape[i]);
        }
        shape = held;
        smooth(shape);
    }

    void frame(float semitones) {
        Frame x;
        for (unsigned i = 0; i < size; ++i) x[i] = window[i] * input[(at + i) % size];
        fft(x, false);
        if (semitones != 0) {
            std::array<float, size> level, shape;
            for (unsigned i = 0; i < size; ++i) level[i] = std::log(std::abs(x[i]) + 1.e-6f);
            envelope(level, shape);
            // A longer throat puts what was at a higher bin down here.
            const float ratio = std::exp2(semitones / 12.f);
            double before = 0, after = 0;
            std::array<float, size / 2 + 1> gain;
            for (unsigned i = 0; i <= size / 2; ++i) {
                // Keep sibilance / air above ~9 kHz natural so short throats don't turn hissy.
                const float blend = i <= 170 ? 1.f : (i >= 240 ? 0.f : (240.f - i) / 70.f);
                const float from = std::min(float(size / 2), i * ratio);
                const unsigned low = std::min(size / 2 - 1, unsigned(from));
                const float there = shape[low] + (from - low) * (shape[low + 1] - shape[low]);
                gain[i] = std::exp(blend * std::clamp(there - shape[i], -3.5f, 3.0f));
                const double power = std::norm(x[i]);
                before += power;
                after += power * gain[i] * gain[i];
            }
            const float level_back = after > 0 ? float(std::sqrt(before / after)) : 1.f;
            for (unsigned i = 0; i <= size / 2; ++i) {
                x[i] *= gain[i] * level_back;
                if (i && i < size / 2) x[size - i] = std::conj(x[i]);
            }
        }
        fft(x, true);
        // Four Hann windows squared overlap to 1.5.
        for (unsigned i = 0; i < size; ++i) output[(at + i) % size] += x[i].real() * window[i] / 1.5f;
    }

public:
    Throat() {
        for (unsigned i = 0; i < size; ++i) window[i] = .5f - .5f * std::cos(2 * float(M_PI) * i / size);
        for (unsigned i = 0; i < lifter; ++i) {
            if (i < lifterFlat) lifterWin[i] = 1.f;
            else lifterWin[i] = .5f + .5f * std::cos(float(M_PI) * (i - lifterFlat) / float(lifter - lifterFlat));
        }
        for (unsigned i = 0; i < size / 2; ++i) turn[i] = std::polar(1.f, -2 * float(M_PI) * i / size);
    }
    void clear() {
        input.fill(0);
        output.fill(0);
        at = since = 0;
        engaged = false;
    }
    // Seconds this mic is late. Once used, it stays in the path so the timing never jumps mid-song.
    double late(double rate) const { return engaged ? latency / rate : 0.; }

    void process(float *x, unsigned frames, float semitones) {
        if (!std::isfinite(semitones)) semitones = 0;
        if (!engaged && semitones == 0) return;
        engaged = true;
        for (unsigned i = 0; i < frames; ++i) {
            input[at] = x[i];
            x[i] = output[at];
            output[at] = 0;
            at = (at + 1) % size;
            if (++since == hop) {
                since = 0;
                frame(semitones);
            }
        }
    }
};

} // namespace mic_effects
