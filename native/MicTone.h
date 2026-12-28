#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <vector>

// Authored tone for one mic: a filter on the voice, a ping-pong or filtered
// echo, and the notes its tuner may land on. Zero means off throughout, so an
// untouched mic keeps the plain signal path.
class MicTone {
public:
    std::atomic<float> highpass{0}, lowpass{0}, echoHighpass{0}, echoLowpass{0};
    std::atomic<bool> pingpong{false};
    std::atomic<unsigned> notes{0}; // Pitch classes, bit 0 is C.
    std::atomic<bool> follow{false}; // Tune to the recorded singer, not to notes.

    bool shapesEcho() const {
        return pingpong.load() || echoHighpass.load() > 0 || echoLowpass.load() > 0;
    }

    void prepare(double sampleRate) {
        hz = sampleRate;
        for (auto &line : ring) line.assign(size_t(std::ceil(hz * 2)) + 1, 0);
        clear();
    }

    void clearEcho() {
        write = valid = 0;
        for (auto &f : echoFilters) f.clear();
    }

    void clear() {
        clearEcho();
        for (auto &f : voiceFilters) f.clear();
        high = low = 0;
    }

    // Two 24 dB/octave sections. Cutoffs glide, so a written step is a sweep.
    void filter(float *mid, float *side, unsigned n) {
        for (unsigned at = 0; at < n; at += 64) {
            const unsigned count = std::min(64u, n - at);
            high = glide(high, highpass.load(), 20, count);
            low = glide(low, lowpass.load(), 20000, count);
            float *channels[] = {mid + at, side + at};
            for (int c = 0; c < 2; ++c) {
                if (high > 0) pass(voiceFilters[c * 2], channels[c], count, high, true);
                else voiceFilters[c * 2].clear();
                if (low > 0) pass(voiceFilters[c * 2 + 1], channels[c], count, low, false);
                else voiceFilters[c * 2 + 1].clear();
            }
        }
    }

    // The voice feeds the left line. With ping-pong on, each repeat crosses
    // over. The desk forms left as mid - side and right as mid + side. While a word
    // has its own echo this is not open, and only rings on.
    void echo(float *mid, float *side, unsigned n, float mix, double seconds, float feedback, bool open = true) {
        if (!(mix > 0) || !(seconds > 0) || ring[0].size() < 2) {
            clearEcho();
            return;
        }
        const size_t size = ring[0].size();
        const size_t lag = std::clamp<long>(std::lround(hz * seconds), 1, long(size) - 1);
        const bool bounce = pingpong.load();
        const float hp = echoHighpass.load(), lp = echoLowpass.load();
        mix = std::min(mix, 1.f);
        feedback = std::clamp(feedback, 0.f, .85f);
        for (int c = 0; c < 2; ++c) {
            if (hp > 0) echoFilters[c * 2].prepare(hz, hp, true);
            echoFilters[c * 2 + 1].prepare(hz, lp > 0 ? lp : 4200.f, false);
        }
        for (unsigned i = 0; i < n; ++i) {
            float tap[2]{};
            for (int c = 0; c < 2; ++c) {
                if (valid >= lag) tap[c] = ring[c][(write + size - lag) % size];
                if (hp > 0) tap[c] = echoFilters[c * 2].process(tap[c]);
                tap[c] = echoFilters[c * 2 + 1].process(tap[c]);
            }
            const float in = open && std::isfinite(mid[i]) ? mid[i] : 0.f;
            ring[0][write] = in + feedback * tap[bounce ? 1 : 0];
            ring[1][write] = bounce ? feedback * tap[0] : 0.f;
            // A bouncing repeat uses one side at a time, so it gets twice the
            // share of the centre to sound as loud as a centred repeat.
            const float left = bounce ? tap[0] : .5f * tap[0];
            const float right = bounce ? tap[1] : .5f * tap[0];
            mid[i] += mix * (left + right);
            side[i] += mix * (right - left);
            if (++write == size) write = 0;
            if (valid < size) ++valid;
        }
    }

private:
    struct Biquad {
        float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
        void set(double rate, double cutoff, double q, bool highpass) {
            const double w = 2 * 3.141592653589793 * std::clamp(cutoff, 20., .45 * rate) / rate;
            const double c = std::cos(w), alpha = std::sin(w) / (2 * q), a0 = 1 + alpha;
            b0 = float((highpass ? 1 + c : 1 - c) / 2 / a0);
            b1 = highpass ? -2 * b0 : 2 * b0;
            b2 = b0;
            a1 = float(-2 * c / a0);
            a2 = float((1 - alpha) / a0);
        }
        float process(float x) {
            if (!std::isfinite(x)) x = 0;
            const float y = b0 * x + z1;
            z1 = b1 * x - a1 * y + z2;
            z2 = b2 * x - a2 * y;
            if (!std::isfinite(y)) { z1 = z2 = 0; return 0; }
            return y;
        }
    };
    struct Fourth {
        Biquad first, second;
        void prepare(double rate, double cutoff, bool highpass) {
            first.set(rate, cutoff, .5411961, highpass);
            second.set(rate, cutoff, 1.3065630, highpass);
        }
        float process(float x) { return second.process(first.process(x)); }
        void clear() { first.z1 = first.z2 = second.z1 = second.z2 = 0; }
    };

    float glide(float now, float target, float open, unsigned count) const {
        const float goal = target > 0 ? target : open;
        if (now <= 0) return target > 0 ? target : 0;
        const float share = float(1 - std::exp(-double(count) / (.25 * hz)));
        now *= std::pow(goal / now, share);
        return target <= 0 && std::abs(std::log(now / open)) < .05f ? 0 : now;
    }
    void pass(Fourth &f, float *x, unsigned n, float cutoff, bool highpass) const {
        f.prepare(hz, cutoff, highpass);
        for (unsigned i = 0; i < n; ++i) x[i] = f.process(x[i]);
    }

    double hz = 48000;
    float high = 0, low = 0;
    std::array<Fourth, 4> voiceFilters{}, echoFilters{};
    std::array<std::vector<float>, 2> ring;
    size_t write = 0, valid = 0;
};
