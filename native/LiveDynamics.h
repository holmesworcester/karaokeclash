#pragma once
#include <algorithm>
#include "Dial.h"
#include <cmath>

// The desk writes these values. Each render callback reads them once per block.
struct DynamicsControls {
    Dial<bool> compressor{true}, muted{false};
    Dial<float> thresholdDB{-20}, ratio{6}, attackMs{8}, releaseMs{100};
    Dial<float> maxLiftDB{15}, floorDB{-48}, ceilingDB{-6};
    Dial<float> makeupDB{0}; // The same boost at every level, so it never opens up on a silence.
};

class LiveDynamics {
    float rate = 48000;
    float rmsStep = 0, bypassStep = 0, limiterRelease = 0;
    float power = 0, vocalGain = 1, targetGain = 1, limitGain = 1, unmuteGain = 1;
    unsigned controlCountdown = 0, liftDelay = 0, aboveFloor = 0;
    float attackMs = 0, releaseMs = 0, attackStep = 0, releaseStep = 0;
    float ceilingDB = 0, ceiling = 1;

    static float finiteOr(float v, float fallback) { return std::isfinite(v) ? v : fallback; }
    float step(float ms) const {
        const float safeMs = std::max(.1f, finiteOr(ms, 10.f));
        return -std::expm1(-1000.f / (safeMs * rate));
    }
    static float amplitude(float db) { return std::pow(10.f, std::clamp(finiteOr(db, 0.f), -120.f, 48.f) / 20.f); }

public:
    void prepare(float hz, float liftDelayMs = 0) {
        rate = hz;
        rmsStep = step(12);
        bypassStep = step(5);
        limiterRelease = step(120);
        power = 0;
        liftDelay = unsigned(liftDelayMs * .001f * rate);
        aboveFloor = 0;
        controlCountdown = 0;
        vocalGain = targetGain = limitGain = unmuteGain = 1;
        attackMs = releaseMs = ceilingDB = 0;
        ceiling = 1;
    }

    // Compress above the RMS threshold and lift softer phrases towards it.
    // Below the room floor the upward part of the curve returns to unity.
    void processSinger(float *samples, unsigned frames, const DynamicsControls &controls, float *side=nullptr) {
        const bool enabled = controls.compressor.load();
        const float threshold = std::clamp(finiteOr(controls.thresholdDB.load(), -20.f), -80.f, 0.f);
        const float floor = std::clamp(finiteOr(controls.floorDB.load(), -48.f), -96.f, 0.f);
        const float ratio = std::clamp(finiteOr(controls.ratio.load(), 6.f), 1.f, 100.f);
        const float slope = 1.f - 1.f / ratio;
        const float maxLift = std::clamp(finiteOr(controls.maxLiftDB.load(), 15.f), 0.f, 48.f);
        const float makeup = std::clamp(finiteOr(controls.makeupDB.load(), 0.f), 0.f, 24.f);
        const float attack = std::clamp(finiteOr(controls.attackMs.load(), 8.f), .1f, 500.f);
        const float release = std::clamp(finiteOr(controls.releaseMs.load(), 100.f), 1.f, 5000.f);
        if (attack != attackMs) { attackMs = attack; attackStep = step(attack); }
        if (release != releaseMs) { releaseMs = release; releaseStep = step(release); }
        if (!std::isfinite(power) || power < 0.f) power = 0.f;
        if (!std::isfinite(vocalGain) || vocalGain < 0.f) vocalGain = 1.f;
        for (unsigned i = 0; i < frames; ++i) {
            const float sample = std::isfinite(samples[i]) ? samples[i] : 0.f;
            const float sideSample = side && std::isfinite(side[i]) ? side[i] : 0.f;
            power += rmsStep * (sample * sample + sideSample * sideSample - power);
            if (!std::isfinite(power)) power = 0.f;
            // Evaluate the dB curve every 16 samples independently of callback size.
            if (controlCountdown == 0) {
                controlCountdown = 16;
                const float db = 10.f * std::log10(std::max(power, 1.e-12f));
                float change = std::min(maxLift, (threshold - db) * slope);
                // Preserve the initial consonant before lifting a quiet phrase.
                if (liftDelay) {
                    aboveFloor = db > floor ? std::min(liftDelay, aboveFloor + 16) : 0;
                    if (aboveFloor < liftDelay) change = std::min(change, 0.f);
                }
                if (change > 0) change *= std::clamp((db - floor) / 6.f, 0.f, 1.f);
                targetGain = amplitude(change + makeup);
            }
            --controlCountdown;
            const float target = enabled ? targetGain : 1.f;
            const float speed = enabled ? (target < vocalGain ? attackStep : releaseStep) : bypassStep;
            vocalGain += speed * (target - vocalGain);
            if (std::abs(target - vocalGain) < .0001f) vocalGain = target;
            samples[i] = sample * vocalGain;
            if (side) side[i] = sideSample * vocalGain;
        }
    }

    // Hold one singer's peaks as mid and side, before their fader. The fader then changes how loud
    // the voice is and nothing else.
    void limitSinger(float *mid, float *side, unsigned frames, const DynamicsControls &controls) {
        if (controls.ceilingDB.load() == 0) { limitGain = 1; return; }
        limit(mid, side, frames, controls, [](float m, float s) { return std::abs(m) + std::abs(s); });
    }
    void finishMix(float *left, float *right, unsigned frames, const DynamicsControls &controls) {
        limit(left, right, frames, controls, [](float l, float r) { return std::max(std::abs(l), std::abs(r)); });
    }
    float singerPower() const { return power; }
    float singerGain() const { return vocalGain; }
    float limiterGain() const { return limitGain; }

private:
    // One gain for both channels. Attack is immediate. A new peak also interrupts any release in progress.
    template <class Peak>
    void limit(float *left, float *right, unsigned frames, const DynamicsControls &controls, Peak loudest) {
        const float rawDb = controls.ceilingDB.load();
        const float db = std::isfinite(rawDb) ? std::clamp(rawDb, -60.f, 0.f) : -6.f;
        if (db != ceilingDB) { ceilingDB = db; ceiling = amplitude(db); }
        const bool muted = controls.muted.load();
        if (!std::isfinite(limitGain) || limitGain < 0.f) limitGain = 1.f;
        for (unsigned i = 0; i < frames; ++i) {
            const float l = std::isfinite(left[i]) ? left[i] : 0.f;
            const float r = std::isfinite(right[i]) ? right[i] : 0.f;
            const float peak = loudest(l, r);
            // C1 parabolic soft knee across [0.85*ceiling, 1.15*ceiling] rounds gentle
            // transient overshoots while still reaching exact ceiling for hard screams.
            const float knee = .85f * ceiling;
            float allowed = 1.f;
            if (peak > knee && peak > 0.f) {
                const float head = ceiling - knee;
                const float t = std::min(1.f, (peak - knee) / (2.f * head));
                allowed = (knee + head * t * (2.f - t)) / peak;
            }
            limitGain = std::min(allowed, limitGain + limiterRelease * (1.f - limitGain));
            if (allowed == 1.f && limitGain > .9998f) limitGain = 1.f;
            if (muted) unmuteGain = 0;
            else unmuteGain = std::min(1.f, unmuteGain + 1.f / (.005f * rate));
            const float gain = limitGain * unmuteGain;
            left[i] = l * gain;
            right[i] = r * gain;
        }
    }
};
