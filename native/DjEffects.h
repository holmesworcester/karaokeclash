#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>

namespace karaoke_four {

// This desk opens a 48 kHz graph. Targets belong to the control thread. The
// render thread owns the ramps and the stereo filters, including across loops.
class DjEffects {
    static constexpr int rate = 48000, rampFrames = rate / 40;

    struct Ramp {
        double value, target, step = 0;
        int remaining = 0;
        explicit Ramp(double initial) : value(initial), target(initial) {}
        void aim(double next) {
            if (next == target) return;
            target = next;
            step = (target - value) / rampFrames;
            remaining = rampFrames;
        }
        double advance() {
            if (remaining && --remaining) value += step;
            else value = target;
            return value;
        }
    };

    // Trapezoidal one-pole integrator. Keep the state warm in bypass.
    struct Pole {
        double state = 0;
        double low(double x, double coefficient) {
            if (!std::isfinite(x)) x = 0;
            double delta = coefficient * (x - state);
            double y = state + delta;
            state = y + delta;
            if (!std::isfinite(state) || std::abs(state) < 1.e-24) state = 0;
            return std::isfinite(y) ? y : 0;
        }
    };
    static double warp(double hz) { return std::tan(3.141592653589793 * hz / rate); }
    static double coefficient(double warped) { return warped / (1 + warped); }

    // Split into LP, BP and HP with the same two poles. Their sum is exactly
    // the input. Two cascaded sections sharpen cuts without delaying flat EQ.
    struct Bands {
        Pole lower, upper;
        double process(double x, double lowPole, double highPole, double poleRatio,
                       double bass, double mid, double treble) {
            double bottom = lower.low(x, lowPole);
            double band = upper.low(x - bottom, highPole);
            double low = bottom - poleRatio * band;
            double high = x - bottom - band;
            return mid * x + (bass - mid) * low + (treble - mid) * high;
        }
    };
    struct Channel {
        Bands eq[2];
        Pole lp[2], hp[2];
    } channels[2];

    const double lowPole = coefficient(warp(250)), highPole = coefficient(warp(2500));
    const double poleRatio = warp(250) / warp(2500);
    std::array<std::atomic<float>, 4> targets{};
    Ramp bass{1}, mid{1}, treble{1};
    Ramp lp{coefficient(warp(18000))}, hp{coefficient(warp(30))}, lpWet{0}, hpWet{0};
    float previousSweep = 0;

public:
    DjEffects() {
        targets[0] = 0;
        for (int i = 1; i < 4; ++i) targets[i] = 1;
    }
    // Sweep -1..1, EQ 0..2 (linear amplitude, unity at 1).
    void set(int control, float value) {
        if (control >= 0 && control < 4 && std::isfinite(value))
            targets[control].store(std::clamp(value, control ? 0.f : -1.f, control ? 2.f : 1.f),
                                   std::memory_order_relaxed);
    }
    void process(float *left, float *right, unsigned n) {
        float sweep = targets[0].load(std::memory_order_relaxed);
        if (sweep != previousSweep) {
            double down = std::max(0.f, -sweep), up = std::max(0.f, sweep);
            lp.aim(coefficient(warp(18000 * std::pow(60. / 18000, down))));
            hp.aim(coefficient(warp(30 * std::pow(12000. / 30, up))));
            lpWet.aim(std::min(1., down * 12));
            hpWet.aim(std::min(1., up * 12));
            previousSweep = sweep;
        }
        bass.aim(std::sqrt(targets[1].load(std::memory_order_relaxed)));
        mid.aim(std::sqrt(targets[2].load(std::memory_order_relaxed)));
        treble.aim(std::sqrt(targets[3].load(std::memory_order_relaxed)));
        for (unsigned i = 0; i < n; ++i) {
            double b = bass.advance(), m = mid.advance(), t = treble.advance();
            double l = lp.advance(), h = hp.advance(), lw = lpWet.advance(), hw = hpWet.advance();
            float *stereo[] = {left + i, right + i};
            for (int c = 0; c < 2; ++c) {
                Channel &channel = channels[c];
                double x = *stereo[c];
                for (auto &stage : channel.eq) x = stage.process(x, lowPole, highPole, poleRatio, b, m, t);
                double low = channel.lp[1].low(channel.lp[0].low(x, l), l);
                x += lw * (low - x);
                double high = x - channel.hp[0].low(x, h);
                high -= channel.hp[1].low(high, h);
                *stereo[c] = x + hw * (high - x);
            }
        }
    }
};
} // namespace karaoke_four
