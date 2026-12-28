// What a mic recorded earlier, played back in its place so the next mic can be recorded with it.
// It goes in where the live mic would, so the gate, the levelling and every effect treat it as one.
#pragma once
#include <array>
#include <atomic>
#include <cstdint>
#include <memory>
#include <vector>
#include "TempoWarp.h"

class Overdub {
public:
    static constexpr unsigned lanes = 4;

    // Control thread.
    void set(unsigned lane, const int16_t *pcm, int frames, double step, float level) {
        std::unique_ptr<Recorded> made;
        if (pcm && frames > 0 && step > 0) made.reset(new Recorded{step, level / 32768.f, {pcm, pcm + frames}});
        recorded[lane].store(made.get());
        if (owners[lane]) retired.push_back(std::move(owners[lane]));
        owners[lane] = std::move(made);
    }
    void collect() { retired.clear(); }

    std::atomic<unsigned> playing{0}, hushed{0}; // Mics to play back, and mics to leave out while others record.
    std::atomic<int> track{0};                   // The song the recordings belong to.

    // Audio thread. False leaves the mic to its live input. `place` counts as in TakeRing.
    bool read(unsigned lane, int song, double place, double step, float *out, unsigned n) {
        const Recorded *from = playing.load() & (1u << lane) && song == track.load() ? recorded[lane].load() : nullptr;
        if (!from) return false;
        const double speed = step / from->step;
        for (unsigned i = 0; i < n; ++i) {
            // A hair past the middle, so a place halfway between two samples always rounds the same way.
            warp[lane].read<1>(from->pcm.data(), 0, from->pcm.size(), (place + i * step) / from->step + 1e-4, speed, out + i);
            out[i] *= from->level;
        }
        return true;
    }

private:
    struct Recorded { double step; float level; std::vector<int16_t> pcm; };
    std::atomic<const Recorded *> recorded[lanes]{};
    std::array<std::unique_ptr<Recorded>, lanes> owners;
    std::vector<std::unique_ptr<Recorded>> retired;
    TempoWarp warp[lanes]; // Audio thread only.
};
