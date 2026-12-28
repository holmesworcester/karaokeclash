#pragma once
#include "MicEffects.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

// Four damped comb filters followed by two all-pass diffusers. The direct signal
// stays sample-aligned. Storage is allocated before the audio device opens.
class RoomReverb {
    struct Tap {
        std::vector<float> buffer;
        unsigned pos = 0, valid = 0;
        float lowpass = 0;
        void prepare(double rate, double seconds) { buffer.assign(std::lround(rate * seconds), 0); }
        float delayed() const { return valid == buffer.size() ? buffer[pos] : 0.f; }
        void put(float v) {
            buffer[pos] = v;
            if (++pos == buffer.size())
                pos = 0;
            if (valid < buffer.size())
                ++valid;
        }
        void clear() {
            valid = 0;
            lowpass = 0;
        }
    };
    std::array<Tap, 4> comb;
    std::array<Tap, 2> diffuser;
    bool active = false;
    float send = 1;
    unsigned still = 0;
    double hz = 48000;
    mic_effects::LowCut cut;

    float next(float in) {
        in = cut.next(in);
        float wet = 0;
        for (auto &t : comb) {
            const float tail = t.delayed();
            t.lowpass += .43f * (tail - t.lowpass);
            if (!std::isfinite(t.lowpass)) t.lowpass = 0.f;
            const float next = in + .72f * t.lowpass;
            t.put(std::isfinite(next) ? next : 0.f);
            wet += .25f * tail;
        }
        for (auto &t : diffuser) {
            const float delayed = t.delayed(), next = delayed - .5f * wet;
            const float pushed = wet + .5f * next;
            t.put(std::isfinite(pushed) ? pushed : 0.f);
            wet = std::isfinite(next) ? next : 0.f;
        }
        return wet;
    }

  public:
    void clear() {
        for (auto &t : comb)
            t.clear();
        for (auto &t : diffuser)
            t.clear();
        cut.clear();
        active = false;
        still = 0;
    }
    bool ringing() const { return active; }
    void prepare(double rate) {
        hz = rate;
        constexpr double times[] = {.0297, .0371, .0411, .0437, .0051, .0017};
        for (unsigned i = 0; i < comb.size(); ++i)
            comb[i].prepare(rate, times[i]);
        for (unsigned i = 0; i < diffuser.size(); ++i)
            diffuser[i].prepare(rate, times[4 + i]);
    }
    // Close the send to let the room ring out under a voice that no longer feeds it. `lowCut` keeps the
    // lows out of the room, 0 is off.
    void process(float *x, unsigned n, float mix, bool open = true, float lowCut = 0) {
        if (!std::isfinite(mix) || mix <= 0) {
            if (active) clear();
            send = 1;
            return;
        }
        mix = std::min(mix, 1.f);
        active = true;
        cut.set(lowCut, hz);
        for (unsigned i = 0; i < n; ++i) {
            const float in = std::isfinite(x[i]) ? x[i] : 0.f;
            send += std::clamp(float(open) - send, -1.f / 240, 1.f / 240);
            x[i] = in + mix * next(send * in);
        }
    }
    // Add only the reflections of `feed`. A silent feed rings out and then costs nothing.
    void add(const float *feed, float *out, unsigned n, float lowCut = 0) {
        constexpr unsigned longest = 4800;
        cut.set(lowCut, hz);
        for (unsigned i = 0; i < n; ++i) {
            const float in = std::isfinite(feed[i]) ? feed[i] : 0.f;
            if (!active && in == 0) continue;
            active = true;
            const float wet = next(in);
            out[i] += wet;
            still = in == 0 && std::abs(wet) < 1.e-5f ? still + 1 : 0;
            if (still > longest) clear();
        }
    }
};
