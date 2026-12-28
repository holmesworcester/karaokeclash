#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <vector>

namespace karaoke_four {

// Pre-computed exact drum trigger timeline for a loaded song (48 kHz recording frames).
// Owned & retired exclusively by the control thread; read lock-free on the audio thread.
struct DrumHitEvent {
    int64_t frame = 0;   // Exact leading-edge attack frame in recording clock (48 kHz)
    uint8_t voice = 0;   // 0 = kick, 1 = snare, 2 = closed hat, 3 = open hat
    float velocity = 1.f;
};

struct DrumPattern {
    std::vector<DrumHitEvent> hits;
};

// Zero-latency, real-time parametric Studio Merge drum engine (48 kHz, lock-free).
//
// Signal flow when enabled:
//   1. Splits incoming backing stem at 150 Hz so organic cymbals, hats, ghost notes, and
//      room air (> 150 Hz) stay alive while sub-bass (< 150 Hz) clears out for the kick.
//   2. Synthesizes sample-exact (< 1 ms snapped) parametric Kick, Snare, Closed Hat, and
//      Open Hat voices in real time with authentic CH->OH choke and 3 classic kit characters
//      (0 = TR-707 PCM-gritty, 1 = TR-909 punch/clap, 2 = TR-808 warm sub/metallic).
//   3. Dynamically carves a brief 55 ms -3.6 dB mid-pocket (220-900 Hz) in the original stem
//      during reinforced snare hits and fires a stereo 80s snare-keyed gated room burst.
//   4. Glues Original HPF Stem + Drum Machine through a shared parallel 4:1 bus compressor,
//      subtle warm tape saturation, and mono-sub (< 120 Hz) PA hygiene.
//
// When disabled (enabled == 0 and bypass ramp == 0), returns immediately with 100% bit-exact
// pass-through so all non-drum playback paths stay untouched.
class StudioDrums {
public:
    static constexpr int rate = 48000;
    static constexpr int rampFrames = rate / 40;  // 25 ms clickless ramp
    static constexpr int numKits = 3;             // 0 = 707, 1 = 909, 2 = 808
    static constexpr int maxVoices = 24;

    // Parameter indices for desk_drum_param(engine, control, value):
    //   0: enabled      (0..1)
    //   1: kit          (0=707, 1=909, 2=808)
    //   2: kick         (0.0..1.5, default 0.85)
    //   3: snare        (0.0..1.5, default 0.68)
    //   4: orig         (0.0..1.0, default 0.90 — original >150 Hz top-end stem level)
    //   5: gate         (0.0..1.0, default 0.25 — snare-keyed 80s gated room)
    //   6: glue         (0.0..1.0, default 0.30 — shared parallel 4:1 bus glue + tape warmth)
    //   7: kick.tune    (-7.0..+7.0 st, default 0.0)
    //   8: kick.decay   (0.0..1.0, default 0.50)
    //   9: kick.attack  (0.0..1.0, default 0.50)
    //  10: snare.tune   (-7.0..+7.0 st, default 0.0)
    //  11: snare.snappy (0.0..1.0, default 0.65)
    //  12: snare.decay  (0.0..1.0, default 0.45)
    //  13: hat          (0.0..1.5, default 0.00 — off while Orig >150 carries real hats)
    //  14: hat.tone     (0.0..1.0, default 0.50)
    //  15: hat.decay    (0.0..1.0, default 0.40)
    //  16: hat.metal    (0.0..1.0, default 0.55)
    static constexpr int numParams = 17;

private:
    static constexpr double twoPi = 6.283185307179586;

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

    struct Pole {
        double state = 0;
        void reset() { state = 0; }
        double low(double x, double c) {
            if (!std::isfinite(x)) x = 0;
            double d = c * (x - state);
            double y = state + d;
            state = y + d;
            if (!std::isfinite(state) || std::abs(state) < 1e-24) state = 0;
            return std::isfinite(y) ? y : 0;
        }
    };

    static double warp(double hz) {
        double clamped = std::clamp(hz, 20.0, rate * 0.45);
        return std::tan(3.141592653589793 * clamped / rate);
    }
    static double coeff(double w) { return w / (1.0 + w); }

    static float nextRand(uint32_t &s) {
        s = s * 1664525u + 1013904223u;
        return (static_cast<float>(s >> 8) / 8388608.f) - 1.f;
    }

    struct VoiceSlot {
        bool active = false;
        uint8_t kind = 0;     // 0=kick, 1=snare, 2=gatedRoom, 3=ch, 4=oh
        uint8_t kit = 0;
        size_t pos = 0;
        float gain = 0.f;
        float velocity = 1.f;
        // Real-time parametric synth state
        double phase1 = 0.0;
        double phase2 = 0.0;
        double hatPh[6] = {0, 0, 0, 0, 0, 0};
        uint32_t rng = 1u;
        Pole fHp, fLp, fDac;
        double holdSample = 0.0;
        // Open-hat choke envelope (1.0 -> 0.0 over 4 ms when closed hat fires)
        bool choking = false;
        double chokeGain = 1.0;
    };

    std::vector<float> gateBurstL, gateBurstR;

    std::array<std::atomic<float>, numParams> targets{};
    Ramp bypassMix{0}, kickGain{0.85}, snareGain{0.68}, origGain{0.90}, gateGain{0.25}, glueGain{0.30};
    Ramp kickTune{0.0}, kickDecay{0.50}, kickAttack{0.50};
    Ramp snareTune{0.0}, snareSnappy{0.65}, snareDecay{0.45};
    Ramp hatGain{0.0}, hatTone{0.50}, hatDecay{0.40}, hatMetal{0.55};

    std::array<VoiceSlot, maxVoices> voices{};
    uint32_t seedCounter = 0x51a707u;
    double lastCursor = -1e12;
    const DrumPattern *lastPattern = nullptr;

    // Per-channel crossover & mid-pocket filter state (audio thread only)
    struct ChanFilters {
        Pole split150[2];
        Pole midLo, midHi;
        Pole sub120[2];
    } ch[2];

    const double c150 = coeff(warp(150.0));
    const double c220 = coeff(warp(220.0));
    const double c900 = coeff(warp(900.0));
    const double c120 = coeff(warp(120.0));
    const double c707Dac = coeff(warp(11500.0));

    // Snare mid-pocket duck envelope (0..1, dips to 0.66 for ~55 ms on snare hit)
    double snareDuck = 1.0;
    int snareDuckHold = 0;

    // Shared parallel bus compressor envelope (audio thread only)
    double compEnv = 0.0;
    const double compAtt = std::exp(-1.0 / (0.008 * rate));
    const double compRel = std::exp(-1.0 / (0.085 * rate));

    static void normalize(std::vector<float> &v, float peakTarget = 0.55f) {
        float pk = 1e-6f;
        for (float x : v) pk = std::max(pk, std::abs(x));
        float g = peakTarget / pk;
        for (float &x : v) x *= g;
    }

    void buildGateBurst() {
        // Stereo 80s Gated Snare burst (Phil Collins / Sweet Dreams flat 105 ms plate -> 28 ms gate slam, HPF > 260 Hz)
        uint32_t rngL = 12345u, rngR = 67891u;
        size_t ng = static_cast<size_t>(0.155 * rate);
        gateBurstL.resize(ng);
        gateBurstR.resize(ng);
        Pole hpL, lpL, hpR, lpR;
        double chp = coeff(warp(320.0)), clp = coeff(warp(6200.0));
        for (size_t i = 0; i < ng; ++i) {
            double t = static_cast<double>(i) / rate;
            double att = std::min(1.0, t / 0.006);
            double env = (t < 0.105) ? att : std::exp(-(t - 0.105) / 0.012);
            double nL = nextRand(rngL), nR = nextRand(rngR);
            gateBurstL[i] = static_cast<float>(lpL.low(nL - hpL.low(nL, chp), clp) * env);
            gateBurstR[i] = static_cast<float>(lpR.low(nR - hpR.low(nR, chp), clp) * env);
        }
        normalize(gateBurstL, 0.55f);
        normalize(gateBurstR, 0.55f);
    }

    void triggerVoice(uint8_t kind, uint8_t kit, float gain, float vel) {
        if (kind == 3) {
            // Authentic hi-hat pedal physics: Closed Hat chokes any ringing Open Hat over 4 ms
            for (auto &v : voices) {
                if (v.active && v.kind == 4) v.choking = true;
            }
        }
        // Reuse free or oldest slot (fixed 24-voice pool, zero heap allocation).
        int pick = 0;
        size_t oldest = 0;
        for (int i = 0; i < maxVoices; ++i) {
            if (!voices[i].active) { pick = i; break; }
            if (voices[i].pos >= oldest) { oldest = voices[i].pos; pick = i; }
        }
        VoiceSlot slot{};
        slot.active = true;
        slot.kind = kind;
        slot.kit = kit;
        slot.pos = 0;
        slot.gain = gain;
        slot.velocity = vel;
        seedCounter = seedCounter * 1664525u + 1013904223u + static_cast<uint32_t>(kind * 7919u);
        slot.rng = seedCounter | 1u;
        voices[pick] = slot;
    }

    void fireHitsInRange(const DrumPattern *pat, double prevPos, double curPos, uint8_t kit) {
        if (!pat || pat->hits.empty()) return;
        const auto &h = pat->hits;
        int64_t lo = static_cast<int64_t>(std::floor(prevPos));
        int64_t hi = static_cast<int64_t>(std::floor(curPos));
        if (hi < lo) return;
        auto it = std::lower_bound(h.begin(), h.end(), lo,
            [](const DrumHitEvent &ev, int64_t f) { return ev.frame < f; });
        while (it != h.end() && it->frame <= hi) {
            float vel = std::clamp(it->velocity, 0.2f, 1.f);
            float g = 0.35f + 0.65f * vel;
            if (it->voice == 0) {
                triggerVoice(0, kit, g, vel);
            } else if (it->voice == 1) {
                triggerVoice(1, kit, g, vel);
                triggerVoice(2, kit, g, vel);  // Paired snare-keyed 80s gated burst
                snareDuckHold = static_cast<int>(0.010 * rate);
                snareDuck = 0.66;              // -3.6 dB mid-pocket carve on original stem
            } else if (it->voice == 2) {
                triggerVoice(3, kit, g, vel);  // Closed Hat (also chokes ringing OH)
            } else if (it->voice == 3) {
                triggerVoice(4, kit, g, vel);  // Open Hat
            }
            ++it;
        }
    }

    double renderKick(VoiceSlot &v, double tuneRatio, double decayNorm, double attackNorm) {
        // Kit base params: 0=707 (tight 10-bit PCM), 1=909 (club punch), 2=808 (warm sub boom)
        static constexpr double baseHz[3]  = {58.0, 48.0, 44.0};
        static constexpr double sweepHz[3] = {135.0, 190.0, 115.0};
        static constexpr double sweepTc[3] = {0.013, 0.015, 0.014};
        static constexpr double baseDec[3] = {0.055, 0.078, 0.135};
        static constexpr double clickHz[3] = {2100.0, 2800.0, 1800.0};
        static constexpr double drive[3]   = {1.45, 1.65, 1.35};

        const uint8_t k = v.kit < 3 ? v.kit : 0;
        const double t = static_cast<double>(v.pos) / rate;
        const double decTau = baseDec[k] * (0.42 * std::pow(6.0, decayNorm));
        const double env = std::exp(-t / decTau);
        if (env < 5e-4 || t > 0.75) {
            v.active = false;
            return 0.0;
        }

        const double f0 = baseHz[k] * tuneRatio;
        const double swScale = 0.25 + 1.50 * attackNorm;
        const double fk = f0 + sweepHz[k] * swScale * std::exp(-t / sweepTc[k]);
        v.phase1 += twoPi * fk / rate;
        if (v.phase1 > twoPi) v.phase1 -= twoPi;

        // Smooth 0.35 ms fade-in avoids DC click at attack = 0 while preserving snappy punch
        const double attIn = std::min(1.0, t / 0.00035);
        double body = std::sin(v.phase1) * env * attIn;
        double click = 0.0;
        if (t < 0.020 && attackNorm > 0.005) {
            double cAmp = (k == 1 ? 0.65 : k == 0 ? 0.55 : 0.45) * attackNorm;
            click = cAmp * std::sin(twoPi * clickHz[k] * t) * std::exp(-t / 0.0024);
        }
        double x = std::tanh((body + click) * drive[k]) / std::tanh(drive[k]);
        if (k == 0) {
            // Subtle TR-707 10-bit / 24 kHz DAC character
            if ((v.pos & 1u) == 0u) {
                v.holdSample = std::round(std::clamp(x, -1.0, 1.0) * 512.0) / 512.0;
            }
            x = v.fDac.low(v.holdSample, c707Dac);
        }
        ++v.pos;
        return x * 0.92;
    }

    double renderSnare(VoiceSlot &v, double tuneRatio, double snappyNorm, double decayNorm) {
        static constexpr double baseF1[3]  = {195.0, 185.0, 190.0};
        static constexpr double baseF2[3]  = {330.0, 330.0, 340.0};
        static constexpr double hpHz[3]    = {1100.0, 1200.0, 1600.0};
        static constexpr double lpHz[3]    = {8800.0, 10500.0, 11000.0};
        static constexpr double baseDec[3] = {0.045, 0.056, 0.042};

        const uint8_t k = v.kit < 3 ? v.kit : 0;
        const double t = static_cast<double>(v.pos) / rate;
        const double wireTau = baseDec[k] * (0.42 * std::pow(7.0, decayNorm));
        const double shellTau = 0.018 + 0.045 * decayNorm;
        const double wireEnv = std::exp(-t / wireTau);
        const double shellEnv = std::exp(-t / shellTau);
        if (wireEnv < 5e-4 && shellEnv < 5e-4) {
            v.active = false;
            return 0.0;
        }
        if (t > 0.65) {
            v.active = false;
            return 0.0;
        }

        const double f1 = (baseF1[k] + 55.0 * std::exp(-t / 0.008)) * tuneRatio;
        const double f2 = baseF2[k] * tuneRatio;
        v.phase1 += twoPi * f1 / rate;
        v.phase2 += twoPi * f2 / rate;
        if (v.phase1 > twoPi) v.phase1 -= twoPi;
        if (v.phase2 > twoPi) v.phase2 -= twoPi;

        const double body = (std::sin(v.phase1) + (k == 0 ? 0.30 : 0.55) * std::sin(v.phase2)) * shellEnv;

        const double n = nextRand(v.rng);
        // Subtle velocity-to-brightness damping on soft ghost hits
        const double velCut = (v.velocity < 0.75f) ? (4200.0 + 6800.0 * v.velocity) : lpHz[k];
        const double cHp = coeff(warp(hpHz[k]));
        const double cLp = coeff(warp(std::min(lpHz[k], velCut)));
        double wEnv = wireEnv;
        if (k == 1 && t < 0.032) {
            // Subtle TR-909 clap/wire micro-burst accent at 0, 9, 19 ms
            double b1 = std::exp(-std::abs(t - 0.009) / 0.0025);
            double b2 = std::exp(-std::abs(t - 0.019) / 0.0030);
            wEnv *= (1.0 + 0.28 * (b1 + b2));
        }
        const double wire = v.fLp.low(n - v.fHp.low(n, cHp), cLp) * wEnv;

        const double shellWeight = 1.05 - 0.55 * snappyNorm;
        const double wireWeight = 0.12 + 1.65 * snappyNorm;
        double x = std::tanh((body * shellWeight + wire * wireWeight) * 1.32) * 0.90;
        if (k == 0) {
            if ((v.pos & 1u) == 0u) {
                v.holdSample = std::round(std::clamp(x, -1.0, 1.0) * 512.0) / 512.0;
            }
            x = v.fDac.low(v.holdSample, c707Dac);
        }
        ++v.pos;
        return x;
    }

    double renderHat(VoiceSlot &v, bool isOpen, double toneNorm, double decayNorm, double metalNorm) {
        // Classic Roland 6-oscillator inharmonic metallic cluster frequencies per kit
        static constexpr double metalFreqs[3][6] = {
            {311.0, 415.0, 587.0, 830.0, 1174.0, 1661.0},  // 707
            {320.0, 470.0, 620.0, 910.0, 1280.0, 1790.0},  // 909
            {296.0, 415.0, 540.0, 800.0, 1040.0, 1480.0},  // 808
        };
        const uint8_t k = v.kit < 3 ? v.kit : 0;
        const double t = static_cast<double>(v.pos) / rate;
        const double decTau = isOpen
            ? (0.070 * std::pow(6.2, decayNorm))   // 70 ms -> 434 ms open wash
            : (0.011 * std::pow(7.2, decayNorm));  // 11 ms -> 79 ms closed tick
        const double env = std::exp(-t / decTau);

        if (v.choking) {
            v.chokeGain -= 1.0 / (0.004 * rate);  // 4 ms clean pedal choke
            if (v.chokeGain <= 0.0) {
                v.active = false;
                return 0.0;
            }
        }
        if (env < 5e-4 || t > 0.80) {
            v.active = false;
            return 0.0;
        }

        // Sum 6 inharmonic square oscillators (authentic 808/909 metallic shimmer)
        double met = 0.0;
        const double pitchShift = 0.82 + 0.38 * toneNorm;
        for (int j = 0; j < 6; ++j) {
            v.hatPh[j] += twoPi * (metalFreqs[k][j] * pitchShift) / rate;
            if (v.hatPh[j] > twoPi) v.hatPh[j] -= twoPi;
            met += (v.hatPh[j] < 3.141592653589793) ? 1.0 : -1.0;
        }
        met *= (1.0 / 6.0);
        const double noise = nextRand(v.rng);
        const double raw = noise * (1.0 - 0.65 * metalNorm) + met * (0.20 + 1.10 * metalNorm);

        // Tone knob sweeps hat bandpass cleanly from dark vintage bronze to bright modern shimmer
        const double hpCut = 3800.0 + 4700.0 * toneNorm;
        const double lpCut = 8800.0 + 7200.0 * toneNorm;
        const double cHp = coeff(warp(hpCut));
        const double cLp = coeff(warp(lpCut));
        double x = v.fLp.low(raw - v.fHp.low(raw, cHp), cLp) * env * v.chokeGain;
        if (k == 0 || k == 1) {
            // Subtle vintage 8/9-bit PCM shimmer on 707/909 hats
            if ((v.pos & 1u) == 0u) {
                v.holdSample = std::round(std::clamp(x, -1.0, 1.0) * 256.0) / 256.0;
            }
            x = v.holdSample;
        }
        ++v.pos;
        return x * (isOpen ? 0.85 : 0.72);
    }

public:
    std::atomic<const DrumPattern *> pattern{nullptr};

    StudioDrums() {
        targets[0]  = 0.f;    // enabled = OFF by default (100% bit-exact pass-through!)
        targets[1]  = 0.f;    // kit = 707
        targets[2]  = 0.85f;  // kick level
        targets[3]  = 0.68f;  // snare level
        targets[4]  = 0.90f;  // orig >150 Hz
        targets[5]  = 0.25f;  // gate (80s snare-keyed gated room)
        targets[6]  = 0.30f;  // glue (shared parallel 4:1 bus comp + tape warmth)
        targets[7]  = 0.0f;   // kick.tune (semitones, -7..+7)
        targets[8]  = 0.50f;  // kick.decay
        targets[9]  = 0.50f;  // kick.attack
        targets[10] = 0.0f;   // snare.tune (semitones, -7..+7)
        targets[11] = 0.65f;  // snare.snappy
        targets[12] = 0.45f;  // snare.decay
        targets[13] = 0.0f;   // hat level (0% in Studio Merge where Orig >150 carries real hats)
        targets[14] = 0.50f;  // hat.tone
        targets[15] = 0.40f;  // hat.decay
        targets[16] = 0.55f;  // hat.metal
        buildGateBurst();
    }

    void set(int control, float value) {
        if (control < 0 || control >= numParams || !std::isfinite(value)) return;
        float lo = 0.f, hi = 1.f;
        if (control == 1) {
            hi = static_cast<float>(numKits - 1);
        } else if (control == 2 || control == 3 || control == 13) {
            hi = 1.5f;
        } else if (control == 7 || control == 10) {
            lo = -7.f;
            hi = 7.f;
        }
        targets[control].store(std::clamp(value, lo, hi), std::memory_order_relaxed);
    }

    void process(float *left, float *right, unsigned n, double startFrame, double speed, bool audible) {
        const float enTarget = targets[0].load(std::memory_order_relaxed) >= 0.5f ? 1.f : 0.f;
        bypassMix.aim(enTarget);

        // Fast bit-exact bypass when completely OFF
        if (enTarget == 0.f && bypassMix.value <= 1e-6 && bypassMix.remaining == 0) {
            lastCursor = audible ? (startFrame + n * speed) : -1e12;
            return;
        }

        const uint8_t kit = static_cast<uint8_t>(std::clamp(
            static_cast<int>(std::lround(targets[1].load(std::memory_order_relaxed))), 0, numKits - 1));
        kickGain.aim(targets[2].load(std::memory_order_relaxed));
        snareGain.aim(targets[3].load(std::memory_order_relaxed));
        origGain.aim(targets[4].load(std::memory_order_relaxed));
        gateGain.aim(targets[5].load(std::memory_order_relaxed));
        glueGain.aim(targets[6].load(std::memory_order_relaxed));
        kickTune.aim(targets[7].load(std::memory_order_relaxed));
        kickDecay.aim(targets[8].load(std::memory_order_relaxed));
        kickAttack.aim(targets[9].load(std::memory_order_relaxed));
        snareTune.aim(targets[10].load(std::memory_order_relaxed));
        snareSnappy.aim(targets[11].load(std::memory_order_relaxed));
        snareDecay.aim(targets[12].load(std::memory_order_relaxed));
        hatGain.aim(targets[13].load(std::memory_order_relaxed));
        hatTone.aim(targets[14].load(std::memory_order_relaxed));
        hatDecay.aim(targets[15].load(std::memory_order_relaxed));
        hatMetal.aim(targets[16].load(std::memory_order_relaxed));

        const DrumPattern *pat = pattern.load(std::memory_order_acquire);
        if (pat != lastPattern) {
            lastPattern = pat;
            lastCursor = -1e12;
        }
        if (!audible) {
            lastCursor = -1e12;
        } else {
            // Detect seeks or loop wraps (cursor jumped backward or > 2048 frames ahead)
            if (lastCursor < -1e11 || startFrame < lastCursor - 2.0 || startFrame > lastCursor + 2048.0) {
                lastCursor = startFrame - std::max(0.0, speed);
            }
        }

        constexpr double duckRelease = 1.0 / (0.055 * rate);  // 55 ms mid-pocket recovery
        constexpr double hatPanL = 0.58;   // Subtle natural right-of-center hi-hat placement
        constexpr double hatPanR = 0.81;

        for (unsigned i = 0; i < n; ++i) {
            const double mixWet = bypassMix.advance();
            const double kG  = kickGain.advance();
            const double sG  = snareGain.advance();
            const double oG  = origGain.advance();
            const double gG  = gateGain.advance();
            const double glG = glueGain.advance();
            const double kTuneRatio = std::pow(2.0, kickTune.advance() / 12.0);
            const double kDec = kickDecay.advance();
            const double kAtt = kickAttack.advance();
            const double sTuneRatio = std::pow(2.0, snareTune.advance() / 12.0);
            const double sSnap = snareSnappy.advance();
            const double sDec = snareDecay.advance();
            const double hG   = hatGain.advance();
            const double hTon = hatTone.advance();
            const double hDec = hatDecay.advance();
            const double hMet = hatMetal.advance();

            if (audible && speed > 0.0) {
                double cur = startFrame + i * speed;
                fireHitsInRange(pat, lastCursor + 1e-6, cur, kit);
                lastCursor = cur;
            }

            // Sum active polyphonic parametric drum voices (kick, snare, gated room, CH, OH)
            double synL = 0.0, synR = 0.0;
            for (auto &v : voices) {
                if (!v.active) continue;
                if (v.kind == 0) {
                    double s = renderKick(v, kTuneRatio, kDec, kAtt) * v.gain * kG * 0.72;
                    synL += s; synR += s;
                } else if (v.kind == 1) {
                    double s = renderSnare(v, sTuneRatio, sSnap, sDec) * v.gain * sG * 0.65;
                    synL += s; synR += s;
                } else if (v.kind == 2) {
                    if (v.pos < gateBurstL.size()) {
                        double scale = v.gain * sG * gG * 0.62;
                        synL += gateBurstL[v.pos] * scale;
                        synR += gateBurstR[v.pos] * scale;
                        ++v.pos;
                    } else v.active = false;
                } else if (v.kind == 3 || v.kind == 4) {
                    double s = renderHat(v, v.kind == 4, hTon, hDec, hMet) * v.gain * hG * 0.42;
                    synL += s * hatPanL;
                    synR += s * hatPanR;
                }
            }

            // Update 55 ms dynamic snare mid-pocket envelope
            if (snareDuckHold > 0) {
                --snareDuckHold;
            } else if (snareDuck < 1.0) {
                snareDuck = std::min(1.0, snareDuck + duckRelease * 0.34);
            }

            const double dryL = left[i], dryR = right[i];
            double proc[2] = {0.0, 0.0};
            const double inStereo[2] = {dryL, dryR};
            const double synStereo[2] = {synL, synR};

            for (int c = 0; c < 2; ++c) {
                auto &f = ch[c];
                // 1) 150 Hz crossover split: organic >150 Hz cymbals/hats/room + tiny 15% sub whisper
                double lo = f.split150[1].low(f.split150[0].low(inStereo[c], c150), c150);
                double hi = inStereo[c] - lo;
                double bed = oG * (hi * 0.92 + lo * 0.15);
                // 2) Dynamic 220-900 Hz mid-pocket carve during reinforced snare impact
                double mid = f.midHi.low(bed, c900) - f.midLo.low(bed, c220);
                bed -= mid * (1.0 - snareDuck);
                proc[c] = bed + synStereo[c];
            }

            // 3) Shared parallel 4:1 Drum Bus glue + subtle warm tape drive
            double monoAbs = 0.5 * (std::abs(proc[0]) + std::abs(proc[1]));
            double coef = (monoAbs > compEnv) ? compAtt : compRel;
            compEnv = coef * compEnv + (1.0 - coef) * monoAbs;
            if (glG > 0.005) {
                constexpr double thr = 0.14;
                double gr = (compEnv > thr) ? std::pow(compEnv / thr, -0.75) : 1.0;
                double scale = (1.0 - glG) + glG * gr * 1.42;
                proc[0] *= scale;
                proc[1] *= scale;
            }
            const double drv = 1.0 + 0.32 * glG;
            const double invTanh = 1.0 / std::tanh(drv);
            proc[0] = std::tanh(proc[0] * drv) * invTanh;
            proc[1] = std::tanh(proc[1] * drv) * invTanh;

            // 4) Mono-sub < 120 Hz PA hygiene
            double subL = ch[0].sub120[1].low(ch[0].sub120[0].low(proc[0], c120), c120);
            double subR = ch[1].sub120[1].low(ch[1].sub120[0].low(proc[1], c120), c120);
            double subMono = 0.5 * (subL + subR);
            double outL = (proc[0] - subL) + subMono;
            double outR = (proc[1] - subR) + subMono;

            left[i]  = static_cast<float>(dryL + mixWet * (outL - dryL));
            right[i] = static_cast<float>(dryR + mixWet * (outR - dryR));
        }
    }
};

} // namespace karaoke_four
