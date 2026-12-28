#pragma once
#include "VocalPitch.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <vector>

// What the game stage hears. The audio thread only copies samples into a ring. An ordinary
// thread finds the pitch and the word attacks, so no picture can ever hold up the sound.
namespace stage {
constexpr unsigned rate = 48000, hop = 384, chunk = 512; // One look at the voice every 8 ms.

class EarRing {
public:
    struct Slot {
        unsigned frames;
        int voice;
        double bar, step; // Room bars at the first sample, and for each sample.
        float gain;       // What the desk turned this singer up by.
        float audio[chunk];
    };
    // Control thread. Memory comes once, before the audio thread is told to use it.
    void arm(bool on) {
        if (on && slots.empty()) slots.resize(count);
        armed.store(on, std::memory_order_release);
    }
    // Audio thread.
    void add(const float *left, const float *right, unsigned n, double bar, double step, float gain, int voice) {
        if (!armed.load(std::memory_order_acquire) || !std::isfinite(bar) || n > chunk) return;
        const unsigned end = written.load(std::memory_order_relaxed);
        if (end - read.load(std::memory_order_acquire) == count) return;
        Slot &slot = slots[end % count];
        slot.frames = n;
        slot.voice = voice;
        slot.bar = bar;
        slot.step = step;
        slot.gain = gain;
        if (right) for (unsigned i = 0; i < n; ++i) slot.audio[i] = .5f * (left[i] + right[i]);
        else std::copy_n(left, n, slot.audio);
        written.store(end + 1, std::memory_order_release);
    }
    // Stage thread.
    const Slot *next() const {
        const unsigned at = read.load(std::memory_order_relaxed);
        return at == written.load(std::memory_order_acquire) ? nullptr : &slots[at % count];
    }
    void done() { read.store(read.load(std::memory_order_relaxed) + 1, std::memory_order_release); }

private:
    static constexpr unsigned count = 1024;
    std::vector<Slot> slots;
    std::atomic<bool> armed{false};
    std::atomic<unsigned> written{0}, read{0};
};

// A second-order band-pass (RBJ cookbook), for the energy in one part of the voice.
class Band {
    float b = 0, a1 = 0, a2 = 0, x1 = 0, x2 = 0, y1 = 0, y2 = 0;
public:
    float power = 0;
    void tune(float hz, float q) {
        const float w = 2 * float(M_PI) * hz / rate, alpha = std::sin(w) / (2 * q), a0 = 1 + alpha;
        b = alpha / a0;
        a1 = -2 * std::cos(w) / a0;
        a2 = (1 - alpha) / a0;
    }
    void add(float x) {
        const float y = b * (x - x2) - a1 * y1 - a2 * y2;
        x2 = x1; x1 = x; y2 = y1; y1 = y;
        power += y * y;
    }
    void clear() { x1 = x2 = y1 = y2 = power = 0; }
};

struct Heard {
    double bar = 0, step = 0; // The middle of this look, and bars per second.
    float level = -120;       // dB as sung into the mic, before the desk's own gain.
    float loud = -120;        // The loudest this mic has sung lately.
    float pitch = -1, clarity = 0;
    float attack = 0;         // How hard a word starts here, in dB, or 0.
    bool singing = false;
    int voice = 0;
};

class Ear {
    static constexpr int bands = 7;
    static constexpr float centres[bands] = {250, 500, 1000, 2000, 3500, 5500, 8000};
    std::array<Band, bands> bank;
    VocalPitch tracker;
    std::array<float, hop> block{};
    // A short memory of each band, to see what has just risen.
    std::array<std::array<float, bands>, 8> past{};
    std::array<float, 3> rise{};
    unsigned filled = 0, looks = 0, rest = 0;
    double expected = NAN;
    float loudest = 0, lastPitch = -1, heldPitch = -1;
    unsigned pitchHeld = 0;

    static float dB(float power) { return 10 * std::log10(power + 1e-12f); }

public:
    Ear() {
        for (int i = 0; i < bands; ++i) bank[i].tune(centres[i], 1.4f);
        tracker.prepare(rate);
        reset();
    }
    void reset() {
        for (auto &band : bank) band.clear();
        for (auto &frame : past) frame.fill(-120);
        tracker.reset();
        rise.fill(0);
        filled = looks = rest = pitchHeld = 0;
        lastPitch = heldPitch = -1;
        expected = NAN;
    }
    // Calls `out` once for every 8 ms of voice.
    template <class Out> void listen(const EarRing::Slot &slot, Out out) {
        if (std::isfinite(expected) && std::abs(slot.bar - expected) > .01) reset();
        expected = slot.bar + slot.frames * slot.step;
        const float ungain = 1 / std::max(1e-4f, slot.gain);
        for (unsigned i = 0; i < slot.frames; ++i) {
            const float x = slot.audio[i];
            block[filled] = x;
            for (auto &band : bank) band.add(x);
            if (++filled < hop) continue;
            filled = 0;
            float sum = 0;
            for (float v : block) sum += v * v;
            Heard now;
            now.voice = slot.voice;
            now.step = slot.step * rate;
            now.bar = slot.bar + (i + 1. - hop / 2) * slot.step;
            const float power = sum / hop * ungain * ungain;
            now.level = dB(power);
            loudest = std::max(loudest * .99991f, power); // 3 dB a minute.
            now.loud = dB(loudest);
            now.singing = now.level > std::max(-58.f, now.loud - 26);

            tracker.observe(block.data(), hop);
            now.clarity = tracker.clarity();
            now.pitch = now.singing && now.clarity > .8f ? tracker.pitch() : -1;

            // An attack is a rise in several bands at once. A steady vowel or the room has none.
            auto &frame = past[looks % past.size()];
            const float floor = now.loud - 48;
            float flux = 0;
            for (int b = 0; b < bands; ++b) {
                frame[b] = std::max(floor, dB(bank[b].power / hop * ungain * ungain));
                bank[b].power = 0;
                if (looks >= 4) {
                    const float before = std::min(past[(looks - 3) % past.size()][b], past[(looks - 4) % past.size()][b]);
                    flux += std::clamp(frame[b] - before, 0.f, 24.f);
                }
            }
            flux /= bands;
            ++looks;
            // Sliding to another note starts a word too, even on one breath.
            bool stepped = false;
            if (now.pitch > 0) {
                if (heldPitch > 0 && std::abs(now.pitch - heldPitch) > .75f) {
                    if (std::abs(now.pitch - lastPitch) < .35f && ++pitchHeld >= 4) {
                        stepped = std::abs(now.pitch - heldPitch) < 10; // Not an octave slip.
                        heldPitch = now.pitch;
                        pitchHeld = 0;
                    }
                } else {
                    heldPitch = heldPitch > 0 ? heldPitch + .1f * (now.pitch - heldPitch) : now.pitch;
                    pitchHeld = 0;
                }
                lastPitch = now.pitch;
            }
            const bool top = rise[1] >= rise[0] && rise[1] >= flux && rise[1] > 4.2f;
            rise = {rise[1], flux, 0};
            if (rest) --rest;
            if (!rest && now.singing && (top || stepped)) {
                now.attack = std::max(top ? rise[0] : 0.f, 3.f);
                rest = 9;
            }
            out(now);
        }
    }
};
} // namespace stage
