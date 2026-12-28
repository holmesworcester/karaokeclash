#pragma once
#include "LivePitch.h"
#include "VocalPitch.h"

// A reader owns its phase history until that singer takes a rest. Allocate all
// readers before the audio callback, including those needed by later chords.
class RubberBandVoice {
    karaoke_four::LivePitch shifter;
    bool active = false;
public:
    explicit RubberBandVoice(unsigned rate) : shifter(rate, 0, true) {}
    void stop() { active = false; }
    void render(const float *input, float *output, unsigned count, float steps, bool keepFormants = true) {
        if (!active) shifter.reset();
        active = true;
        if (!std::isfinite(steps)) steps = 0.f;
        // Keep extreme instrumental parts within two octaves of the singer.
        while (steps > 24) steps -= 12;
        while (steps < -24) steps += 12;
        // Half-cent resolution avoids resampling for inaudible tracker jitter.
        const float quantized = std::round(steps * 200) / 200;
        shifter.process(input, output, count, quantized, keepFormants);
    }
};

class RubberBandTuning {
    VocalPitch tracker;
    RubberBandVoice lead;
    std::array<RubberBandVoice,4> backing;
    float rate;
    int held = -1;
    float correction = 0;
    float octave = NAN; // Brings the recorded singer to the live one's octave.
    std::array<float,4> offsets{};

    static int nearest(float pitch, unsigned mask) {
        const int center = std::lround(pitch);
        int best = center;
        float distance = 128;
        for (int note = center - 6; note <= center + 6; ++note) {
            if (note < 0 || note > 127 || !(mask & (1u << (note % 12)))) continue;
            float delta = std::abs(note - pitch);
            if (delta < distance) {
                best = note;
                distance = delta;
            }
        }
        return best;
    }

public:
    explicit RubberBandTuning(unsigned hz)
        : lead(hz), backing{RubberBandVoice(hz), RubberBandVoice(hz),
                            RubberBandVoice(hz), RubberBandVoice(hz)}, rate(hz) {
        tracker.prepare(hz);
    }
    void reset() {
        tracker.reset();
        lead.stop();
        for (auto &voice : backing) voice.stop();
        held = -1;
        correction = 0;
        octave = NAN;
        offsets.fill(0);
    }

    // Read the uncorrected mic once for both the lead and all chart intervals.
    void render(float *mic, float *mix, unsigned count, const std::array<int,4> &intervals,
                unsigned mask, float retuneMs, bool tuneLead, float gain, float sung = NAN) {
        tracker.observe(mic, count, true);
        const float pitch = tracker.pitch();
        const unsigned scale = tuneLead ? mask : 0xfff;
        const float safeRetune = std::isfinite(retuneMs) && retuneMs > 0 ? retuneMs : 0.f;
        const float amount = safeRetune > 0 ? 1 - std::exp2(-1000.f * count / (rate * safeRetune)) : 1;
        // Start on the target after a breath. Retune controls movement
        // within the phrase, with the same undelayed input on every voice.
        const bool onset = held < 0 && pitch >= 0;
        const bool follows = std::isfinite(sung) && pitch >= 0;
        // A singer near the tritone must not flip between octaves.
        if (!follows) octave = NAN;
        else if (!(std::abs(sung + octave - pitch) < 7.5f)) octave = -12 * std::round((sung - pitch) / 12);
        // Written parts sit on what the lead sings, which can be the recorded line.
        const float line = follows ? sung + octave : pitch;
        if (pitch >= 0) {
            const int note = nearest(line, scale);
            // Match the live chart reader's hysteresis through shallow vibrato.
            if (held < 0 || !(scale & (1u << (held % 12))) ||
                std::abs(line - held) >= std::abs(line - note) + .44f)
                held = note;
        } else {
            held = -1;
        }
        float wet[64];
        std::fill_n(mix, count, 0.f);
        for (unsigned i = 0; i < backing.size(); ++i) {
            const int interval = intervals[i];
            if (interval == 128) {
                backing[i].stop();
                offsets[i] = 0;
                continue;
            }
            float target = 0;
            if (held >= 0) {
                const float bend = tuneLead ? std::clamp(line - held, -.25f, .25f) : 0.f;
                target = nearest(held + interval + bend, mask) - pitch - interval;
            }
            // A written interval changes immediately. Retune only its deviation.
            offsets[i] += (onset ? 1.f : amount) * (target - offsets[i]);
            backing[i].render(mic, wet, count, interval + offsets[i]);
            for (unsigned j = 0; j < count; ++j) mix[j] += gain * wet[j];
        }
        if (tuneLead) {
            if (follows) {
                // The recorded line needs no retune time. It arrives with every slide and all of its vibrato.
                correction = line - pitch;
            } else {
                const float target = held >= 0 ? held - pitch : 0;
                correction += (onset ? 1.f : amount) * (target - correction);
            }
            lead.render(mic, wet, count, correction);
            std::copy_n(wet, count, mic);
        } else {
            lead.stop();
            correction = 0;
        }
    }
};
