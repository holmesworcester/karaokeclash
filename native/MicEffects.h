#pragma once
#include "Dial.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

// Tone, drive, doubling and flanging for one microphone, in its mid/side signal. Each one is off
// until a knob or a word asks for it, costs nothing until then, and fades in and out in 5 ms.
// Cutoffs are in semitones above 20 Hz, so knobs and ramps move evenly in octaves.
namespace mic_effects {
constexpr float open = 120; // A high cut up here is off.
inline float pole(float cutoff, double rate) {
    return float(std::tan(M_PI * std::min(20 * std::exp2(cutoff / 12.), .45 * rate) / rate));
}
// Move `n` samples towards `goal`, which is `left` samples away at the end of this block. A word's ramp
// arrives there on time. A jump takes longer.
inline float glide(float now, float goal, unsigned n, unsigned left, float limit) {
    const float gap = goal - now, most = n * limit;
    return n == left && std::abs(gap) <= most ? goal : now + std::clamp(gap * n / left, -most, most);
}

// Where a mid/side pair sits, from -1 on the left to 1 on the right. Constant power, and 0 changes nothing.
struct Place {
    float same, across;
    explicit Place(float position) : same(std::cos(position * float(M_PI_4))), across(std::sin(position * float(M_PI_4))) {}
    void apply(float &mid, float &side) const {
        const float middle = mid;
        mid = same * middle + across * side;
        side = same * side + across * middle;
    }
};

// A two-pole filter that stays steady while its cutoff moves (Simper's trapezoidal integrators).
struct TwoPole {
    float a = 0, b = 0;
    struct Bands { float low, band, high; };
    Bands next(float x, float g, float k) {
        const float band = (a + g * (x - b)) / (1 + g * (g + k)), low = b + g * band;
        a = 2 * band - a;
        b = 2 * low - b;
        return {low, band, x - k * band - low};
    }
    void check() { if (!std::isfinite(a + b)) a = b = 0; }
};

// Takes the lows out of what goes into an echo or a room, 12 dB an octave. Off, and exactly nothing, at 0.
struct LowCut {
    TwoPole filter;
    float edge = 0;
    void clear() { filter = {}; edge = 0; }
    void set(float cutoff, double rate) {
        if (cutoff > 0 || edge > 0) edge = pole(cutoff, rate);
        filter.check();
    }
    float next(float x) { return edge > 0 ? filter.next(x, edge, float(M_SQRT2)).high : x; }
};

// Read between samples of a ring, `delay` samples before the one written last.
inline float tap(const std::vector<float> &ring, size_t write, float delay) {
    const size_t whole = size_t(delay), size = ring.size();
    const float t = delay - whole;
    const auto at = [&](size_t back) { return ring[(write + size - back) % size]; };
    const float before = at(whole - 1), x = at(whole), y = at(whole + 1), after = at(whole + 2);
    const float slope = .5f * (y - before), next = .5f * (after - x);
    return x + t * (slope + t * (3 * (y - x) - 2 * slope - next + t * (2 * (x - y) + slope + next)));
}

// A low cut, a bump near 2.5 kHz and a high cut that can ring at its edge. Both cuts are 24 dB an octave.
class Filter {
    struct Channel { TwoPole low[2], bump, high[2]; } channels[2];
    struct Cut { float at = 0, wet = 0; } low, high;
    float peak = 0, bump = 0;
    bool busy = false;

public:
    Dial<float> lowCut{0}, highCut{open}, resonance{0}, presence{0};
    void clear() {
        for (auto &c : channels) c = {};
        low = high = {};
        peak = bump = 0;
        busy = false;
    }
    void process(float *mid, float *side, unsigned frames, double rate) {
        const float lowAt = lowCut, highAt = highCut, peakAt = resonance, bumpAt = presence;
        const bool cutsLow = lowAt > 0, cutsHigh = highAt < open;
        if (!cutsLow && !cutsHigh && bumpAt == 0 && low.wet == 0 && high.wet == 0 && bump == 0) {
            if (busy) clear();
            return;
        }
        busy = true;
        // Start at the written cutoff, not on the way to it.
        if (cutsLow && low.wet == 0) {
            low.at = lowAt;
            for (auto &c : channels) c.low[0] = c.low[1] = {};
        }
        if (cutsHigh && high.wet == 0) {
            high.at = highAt;
            peak = peakAt;
            for (auto &c : channels) c.high[0] = c.high[1] = {};
        }
        constexpr unsigned chunk = 16;
        const float fade = 1.f / float(.005 * rate), flat = float(M_SQRT2), centre = pole(12 * std::log2(125.f), rate);
        for (unsigned at = 0; at < frames; at += chunk) {
            const unsigned n = std::min(chunk, frames - at), left = frames - at;
            // A word's ramp is far slower than these limits: an octave in 2.5 ms, 24 dB in 5 ms.
            const float fromLow = pole(low.at, rate), fromHigh = pole(high.at, rate);
            if (cutsLow) low.at = glide(low.at, lowAt, n, left, 24 * fade);
            if (cutsHigh) high.at = glide(high.at, highAt, n, left, 24 * fade);
            if (cutsHigh) peak = glide(peak, peakAt, n, left, 24 * fade);
            bump = glide(bump, bumpAt, n, left, 24 * fade);
            const float toLow = pole(low.at, rate), toHigh = pole(high.at, rate);
            // Each half of the high cut makes half of the peak. The voice below it steps back, so the
            // peak doesn't hit the limiter.
            const float half = std::pow(10.f, peak / 40), damping = std::sqrt(2 / (half * half + half * std::sqrt(half * half - 1)));
            const float held = std::pow(10.f, -.03f * peak);
            const float tall = std::pow(10.f, bump / 40), narrow = 1 / tall, lift = narrow * (tall * tall - 1);
            for (unsigned i = 0; i < n; ++i) {
                const float t = (i + 1.f) / n, g = fromLow + t * (toLow - fromLow), h = fromHigh + t * (toHigh - fromHigh);
                low.wet += std::clamp(float(cutsLow) - low.wet, -fade, fade);
                high.wet += std::clamp(float(cutsHigh) - high.wet, -fade, fade);
                for (unsigned c = 0; c < 2; ++c) {
                    float &x = (c ? side : mid)[at + i];
                    auto &poles = channels[c];
                    if (!std::isfinite(x)) x = 0;
                    if (low.wet > 0) x += low.wet * (poles.low[1].next(poles.low[0].next(x, g, flat).high, g, flat).high - x);
                    if (bump != 0) x += lift * poles.bump.next(x, centre, narrow).band;
                    if (high.wet > 0)
                        x += high.wet * (held * poles.high[1].next(poles.high[0].next(x, h, damping).low, h, damping).low - x);
                }
            }
        }
        for (auto &c : channels)
            for (auto *p : {&c.low[0], &c.low[1], &c.bump, &c.high[0], &c.high[1]}) p->check();
    }
};

// Soft clipping measured against the voice's own recent peak, so a quiet mic breaks up like a loud one.
// The average level stays about the same.
class Drive {
    float heat = 0, loudest = 0;

public:
    Dial<float> level{0};
    void clear() { heat = loudest = 0; }
    void process(float *mid, float *side, unsigned n, double rate) {
        const float goal = std::pow(10.f, level / 20) - 1;
        if (!(goal > 0) && heat == 0) {
            loudest = 0;
            return;
        }
        const float limit = std::max(goal, 1.f) / float(.005 * rate), forget = std::exp(-1.f / float(rate));
        for (unsigned i = 0; i < n; ++i) {
            heat = glide(heat, goal, 1, n - i, limit);
            const float size = std::abs(mid[i]) + std::abs(side[i]);
            if (!std::isfinite(size)) continue;
            loudest = std::max(size, loudest * forget);
            if (loudest < 1.e-6f) continue;
            const float u = heat * size / loudest;
            const float gain = std::sqrt((1 + heat * heat / 16) / (1 + u * u));
            mid[i] *= gain;
            side[i] *= gain;
        }
    }
};

// A copy of the voice on each side, about 15 ms late on the left and 25 ms on the right, 8 cents flat
// and sharp. The voice in the middle steps back as they grow, so the loudness stays the same, and at 100%
// only the copies are left. A copy drifts through 10 ms of its delay in two seconds and starts over in a
// short crossfade.
class Double {
    std::vector<float> ring;
    size_t write = 0, still = 0;
    float feed = 0, middle = 1;
    double drift[2]{};
    bool busy = false;

public:
    Dial<float> amount{0};
    void prepare(double rate) {
        ring.assign(size_t(.034 * rate), 0.f);
        clear();
    }
    void clear() {
        std::fill(ring.begin(), ring.end(), 0.f);
        feed = 0;
        middle = 1;
        still = 0;
        drift[0] = .5;
        drift[1] = .4;
        busy = false;
    }
    void process(float *mid, float *side, unsigned n, double rate) {
        // At 45% the sides are 7 dB under the middle.
        const float goal = std::pow(amount.load(), .75f), rest = std::sqrt(std::max(0.f, 1 - goal * goal));
        if (!busy && goal == 0) return;
        busy = true;
        // The voice makes room no faster than the copies arrive.
        const float limit = 1.f / float(.005 * rate), step = limit / 4;
        const float first = float(.01 * rate), span = float(.01 * rate);
        const double pace = (std::exp2(8 / 1200.) - 1) / span;
        constexpr double join = .014;
        for (unsigned i = 0; i < n; ++i) {
            feed = glide(feed, goal, 1, n - i, limit);
            middle = glide(middle, rest, 1, n - i, step);
            // Only what is sung goes in. The last copies come out after the word.
            const float in = feed * (std::isfinite(mid[i]) ? mid[i] : 0.f);
            ring[write] = in;
            still = in == 0 ? still + 1 : 0;
            float copy[2];
            for (unsigned c = 0; c < 2; ++c) {
                const auto delay = [&](double at) { return float(c ? 3 * first - at * span : first + at * span); };
                const double over = (drift[c] - (1 - join)) / join;
                copy[c] = tap(ring, write, delay(drift[c]));
                if (over > 0) copy[c] = float(std::cos(M_PI_2 * over)) * copy[c] +
                                        float(std::sin(M_PI_2 * over)) * tap(ring, write, delay(drift[c] - 1));
                if ((drift[c] += pace) >= 1) drift[c] -= 1;
            }
            if (++write == ring.size()) write = 0;
            mid[i] = middle * mid[i] + .5f * (copy[0] + copy[1]);
            side[i] = middle * side[i] + .5f * (copy[1] - copy[0]);
        }
        if (goal == 0 && still > ring.size()) clear();
    }
};

// The voice with a copy 0.4 to 2.6 ms behind it. The copy swings once a bar, furthest back on the bar
// line, or stays at `time`. A negative amount turns the copy upside down.
class Flange {
    std::vector<float> ring[2];
    size_t write = 0;
    float depth = 0, delay = 0;
    bool busy = false;

public:
    Dial<float> amount{0}, time{0};
    void prepare(double rate) {
        for (auto &r : ring) r.assign(size_t(.0055 * rate), 0.f);
        clear();
    }
    void clear() {
        for (auto &r : ring) std::fill(r.begin(), r.end(), 0.f);
        depth = 0;
        busy = false;
    }
    void process(float *mid, float *side, unsigned n, double rate, double bar, double step) {
        const float goal = amount, still = time;
        if (goal == 0 && depth == 0) {
            if (busy) clear();
            return;
        }
        const float fade = 1.f / float(.005 * rate);
        const auto place = [&](double at) {
            return float((still > 0 ? std::clamp(still, .1f, 5.f) * .001
                                    : .0015 + .0011 * std::cos(2 * M_PI * (at - std::floor(at)))) * rate);
        };
        if (!busy) delay = place(bar);
        busy = true;
        for (unsigned i = 0; i < n; ++i) {
            depth = glide(depth, goal, 1, n - i, fade);
            // A seek or a loop can land anywhere in the bar.
            delay += std::clamp(place(bar + i * step) - delay, -.05f, .05f);
            const float level = 1 / std::sqrt(1 + depth * depth);
            for (unsigned c = 0; c < 2; ++c) {
                float &x = (c ? side : mid)[i];
                ring[c][write] = std::isfinite(x) ? x : 0.f;
                x = level * (ring[c][write] + depth * tap(ring[c], write, delay));
            }
            if (++write == ring[0].size()) write = 0;
        }
    }
};
} // namespace mic_effects
