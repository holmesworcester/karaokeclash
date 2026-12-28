#pragma once
#include "MicEffects.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

// A long stereo reverb for a mid/side pair. Eight delay lines feed each other, and each one loses just
// enough on every turn to be 60 dB down after `seconds`. The highs die first. The lines move a little,
// so that a long tail doesn't ring at fixed pitches.
class HallReverb {
    static constexpr unsigned lines = 8, blurs = 4;
    struct Line {
        std::vector<float> ring;
        size_t write = 0;
        float length = 0, gain = 0, damping = 0, low = 0;
        double phase = 0, pace = 0;
        void put(float x) {
            ring[write] = x;
            if (++write == ring.size()) write = 0;
        }
    };
    struct Blur { // An all-pass that turns one echo into many.
        std::vector<float> ring;
        size_t at = 0;
        float next(float x) {
            const float old = ring[at], in = x - .6f * old;
            ring[at] = in;
            if (++at == ring.size()) at = 0;
            return old + .6f * in;
        }
    };
    std::array<Line, lines> line;
    std::array<Blur, blurs> blur[2];
    double hz = 48000;
    float rumble[2]{}, seconds = 0, level = 0;
    mic_effects::LowCut cut[2];
    bool active = false;
    unsigned still = 0;

    void decay(float next) {
        seconds = next;
        double kept = 0;
        for (auto &l : line) {
            l.gain = float(std::pow(10., -3 * l.length / (hz * next)));
            // At 6 kHz the tail is two and a half times shorter. Find the one-pole filter that does that.
            const double extra = std::pow(10., -6 * l.length / (hz * next) * (2.5 - 1)), top = 2 * M_PI * 6000 / hz;
            const double lost = 1 - extra, middle = 1 - extra * std::cos(top);
            l.damping = float((middle - std::sqrt(middle * middle - lost * lost)) / lost);
            // What a turn keeps of the middle of a voice, at 1 kHz.
            const double pole = l.damping, turn = 2 * M_PI * 1000 / hz;
            kept += std::pow(l.gain * (1 - pole), 2) / (1 - 2 * pole * std::cos(turn) + pole * pole) / lines;
        }
        // From 1.5 seconds up, the same amount is within 2 dB of the short room, measured on singing.
        level = float(.43 * std::sqrt(1 - kept));
    }

public:
    void prepare(double rate) {
        hz = rate;
        constexpr double times[lines] = {.0437, .0499, .0571, .0633, .0709, .0787, .0857, .0953};
        constexpr double paces[lines] = {.31, .43, .37, .53, .47, .61, .59, .71};
        constexpr double smears[2][blurs] = {{.0047, .0083, .0131, .0193}, {.0053, .0089, .0121, .0207}};
        for (unsigned i = 0; i < lines; ++i) {
            line[i].length = float(times[i] * rate);
            line[i].ring.assign(size_t(times[i] * rate) + 64, 0.f);
            line[i].pace = paces[i] / rate;
        }
        for (unsigned c = 0; c < 2; ++c)
            for (unsigned i = 0; i < blurs; ++i) blur[c][i].ring.assign(size_t(smears[c][i] * rate), 0.f);
        decay(2);
        clear();
    }
    void clear() {
        for (unsigned i = 0; i < lines; ++i) {
            std::fill(line[i].ring.begin(), line[i].ring.end(), 0.f);
            line[i].low = 0;
            line[i].phase = i / double(lines);
        }
        for (auto &side : blur)
            for (auto &b : side) std::fill(b.ring.begin(), b.ring.end(), 0.f);
        rumble[0] = rumble[1] = 0;
        for (auto &c : cut) c.clear();
        active = false;
        still = 0;
    }
    bool ringing() const { return active; }
    // Add the reflections of one pair to another. A silent feed rings out and then costs nothing. Without
    // a time the tail keeps the one it has. `lowCut` keeps the lows out of the hall, 0 is off.
    void add(const float *mid, const float *side, float *outMid, float *outSide, unsigned n, float time, float lowCut = 0) {
        if (time > 0) time = std::clamp(time, .3f, 5.f);
        if (time > 0 && time != seconds) decay(time);
        const float rumbling = 1 - std::exp(-2 * float(M_PI) * 120 / float(hz)), sway = .00012f * float(hz);
        // The sway is slow, so work out where it goes once a block.
        std::array<float, lines> from, step;
        if (active || std::any_of(mid, mid + n, [](float x) { return x != 0; }) ||
            std::any_of(side, side + n, [](float x) { return x != 0; }))
            for (unsigned i = 0; i < lines; ++i) {
                auto &l = line[i];
                from[i] = l.length + sway * float(std::sin(2 * M_PI * l.phase));
                l.phase += n * l.pace;
                l.phase -= std::floor(l.phase);
                step[i] = (l.length + sway * float(std::sin(2 * M_PI * l.phase)) - from[i]) / n;
            }
        else return;
        active = true;
        for (auto &c : cut) c.set(lowCut, hz);
        for (unsigned i = 0; i < n; ++i) {
            const float m = std::isfinite(mid[i]) ? mid[i] : 0.f, s = std::isfinite(side[i]) ? side[i] : 0.f;
            float in[2] = {m - s, m + s};
            for (unsigned c = 0; c < 2; ++c) {
                rumble[c] += rumbling * (in[c] - rumble[c]);
                in[c] = cut[c].next(in[c] - rumble[c]);
                for (auto &b : blur[c]) in[c] = b.next(in[c]);
            }
            std::array<float, lines> x;
            for (unsigned k = 0; k < lines; ++k) {
                auto &l = line[k];
                const float heard = mic_effects::tap(l.ring, l.write, from[k] + i * step[k]);
                l.low = (1 - l.damping) * l.gain * heard + l.damping * l.low;
                x[k] = l.low;
            }
            const float left = x[0] - x[2] + x[4] - x[6], right = x[1] - x[3] + x[5] - x[7];
            // Every line goes to every other one at the same strength.
            for (unsigned span = 1; span < lines; span *= 2)
                for (unsigned a = 0; a < lines; ++a)
                    if (!(a & span)) {
                        const float p = x[a], q = x[a + span];
                        x[a] = p + q;
                        x[a + span] = p - q;
                    }
            for (unsigned k = 0; k < lines; ++k) {
                const float next = x[k] * .3535533906f + in[k & 1];
                line[k].put(std::isfinite(next) ? next : 0.f);
            }
            outMid[i] += level * .5f * (left + right);
            outSide[i] += level * .5f * (right - left);
            still = in[0] * in[0] + in[1] * in[1] + left * left + right * right < 1.e-10f ? still + 1 : 0;
        }
        if (still > .2 * hz) clear();
    }
};
