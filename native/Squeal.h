#pragma once
#include <algorithm>
#include <array>
#include <cmath>

// Hears a mic squeal: its own sound coming back out of the speakers, round and round.
// The loop rings at one pitch and holds it exactly, with hardly any overtones. A voice has overtones, and even a
// plain held note wanders by more than the few cents allowed here. Two or three squeals at once make no single
// pitch, but they keep one level, without the breaths and syllables of singing. People do hold a note that evenly,
// so InputLevel then turns the mic down to find out: a squeal dies and a singer carries on.
class Squeal {
    static constexpr float pure = .7f;     // The share of the sound that has to be the one tone.
    static constexpr float steady = 1.003f; // 5 cents between the lowest and highest pitch of the whole stretch.
    static constexpr float sung = 1200;    // Nobody sings higher than this, so a whistle up there is sooner believed.
    static constexpr unsigned low = 12, high = 6; // Frames of 25 ms.
    static constexpr float even = 5;       // dB between the softest and the loudest moment of a drone,
    static constexpr unsigned whole = 40;  // over a whole second.
    std::array<float, 4800> frame{}; // 25 ms at 192 kHz.
    unsigned filled = 0, held = 0, level = 0;
    float lowest = 0, highest = 0, softest = 0, loudest = 0;

public:
    void add(float x) {
        if (filled < frame.size()) frame[filled] = x;
        ++filled;
    }

    // After each frame: has this mic been ringing at one pitch for long enough?
    bool ringing(float rate) {
        const unsigned n = std::min<unsigned>(filled, frame.size());
        filled = 0;
        // Whole cycles, from the first upward crossing to the last.
        unsigned first = 0, last = 0, crossings = 0;
        float from = 0, to = 0;
        for (unsigned i = 1; i < n; ++i) {
            if (frame[i - 1] >= 0 || frame[i] < 0) continue;
            const float at = i - 1 + frame[i - 1] / (frame[i - 1] - frame[i]);
            if (!crossings++) first = i, from = at;
            last = i, to = at;
        }
        if (crossings < 4) return held = 0;
        const float cycle = (to - from) / (crossings - 1), pitch = rate / cycle;
        const double turn = 2 * M_PI / cycle, stepRe = std::cos(turn), stepIm = std::sin(turn);
        double re = 1, im = 0, a = 0, b = 0, power = 0;
        for (unsigned i = first; i < last; ++i) {
            const double x = frame[i], next = re * stepRe - im * stepIm;
            a += x * re, b += x * im, power += x * x;
            im = re * stepIm + im * stepRe, re = next;
        }
        if (power <= 0 || 2 * (a * a + b * b) < pure * power * (last - first)) return held = 0;
        if (!held || pitch > lowest * steady || pitch < highest / steady) held = 0, lowest = highest = pitch;
        lowest = std::min(lowest, pitch), highest = std::max(highest, pitch);
        return ++held >= (pitch > sung ? high : low);
    }

    // The same for a level in dB: has it stayed even for a whole second?
    bool droning(float db) {
        softest = level ? std::min(softest, db) : db;
        loudest = level ? std::max(loudest, db) : db;
        if (loudest - softest > even) level = 0, softest = loudest = db;
        return ++level >= whole;
    }
    void rest() { level = 0; }
};
