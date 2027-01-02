#pragma once
#include <algorithm>
#include <atomic>
#include <cmath>
#include <vector>

// The raw mics and the desk's own mix while a take runs. The audio thread only copies into
// memory here. An ordinary thread writes the files, so a slow disk can't hold up the sound.
class TakeRing {
public:
    // Where in which song a stretch of sound began. `place` counts the song's own beats, 24000 to
    // each, and rises by `step` a frame, so a recording finds its way back at any tempo.
    // `cut` says that its take carries on from the one before, which `arm` ended without a pause.
    struct Mark { double position = 0, place = 0, step = 1; int track = 0; bool cut = false; };

    static constexpr unsigned channels = 6, chunk = 256, count = 4096; // About 20 seconds.

    // Control thread. Memory comes once, before the audio thread is told to use it.
    // Asking again while a take runs ends it there and starts another.
    void arm(bool on) {
        if (on && slots.empty()) slots.resize(count);
        if (on && armed.load()) cut.store(true);
        armed.store(on, std::memory_order_release);
    }

    // Audio thread. Playing and armed makes a take. Stopping, or a jump to another place, ends it.
    void add(const float *const *mics, const float *left, const float *right, unsigned n,
             bool playing, bool jumped, const Mark &from) {
        if (!playing || !armed.load(std::memory_order_acquire)) {
            current.store(0, std::memory_order_release);
            return;
        }
        const bool fresh = jumped || !current.load(std::memory_order_relaxed);
        if (cut.exchange(false) || fresh) {
            carriesOn = !fresh;
            current.store(++takes, std::memory_order_release);
        }
        for (unsigned at = 0; at < n; at += chunk) {
            const unsigned end = written.load(std::memory_order_relaxed);
            if (end - read.load(std::memory_order_acquire) == count) { lost.fetch_add(n - at); return; }
            Slot &slot = slots[end % count];
            slot.take = takes;
            slot.frames = std::min(chunk, n - at);
            slot.mark = {from.position + at / 48000., from.place + at * from.step, from.step, from.track, carriesOn};
            for (unsigned c = 0; c < channels; ++c) {
                const float *heard = c < 4 ? (mics ? mics[c] : nullptr) : c == 4 ? left : right;
                for (unsigned i = 0; i < slot.frames; ++i) slot.audio[i * channels + c] = heard ? heard[at + i] : 0.f;
            }
            written.store(end + 1, std::memory_order_release);
        }
    }

    // Writer thread. Fills `out` with unbroken sound from one take and returns how many frames that was.
    unsigned take(float *out, unsigned room, unsigned &id, Mark &mark) {
        unsigned from = read.load(std::memory_order_relaxed), got = 0;
        const unsigned end = written.load(std::memory_order_acquire);
        for (; from != end; ++from) {
            const Slot &slot = slots[from % count];
            if (!got) { id = slot.take; mark = slot.mark; }
            if (slot.take != id || got + slot.frames > room) break;
            // A loop back to its start, a new tempo or another song.
            if (slot.mark.track != mark.track || slot.mark.step != mark.step
                || std::abs(slot.mark.place - mark.place - got * mark.step) > .5 * mark.step) break;
            std::copy_n(slot.audio, slot.frames * channels, out + got * channels);
            got += slot.frames;
        }
        read.store(from, std::memory_order_release);
        return got;
    }

    std::atomic<unsigned> current{0}; // The take being sung now, or 0.
    std::atomic<unsigned> lost{0};    // Frames there was no room for.

private:
    struct Slot { unsigned take, frames; Mark mark; float audio[channels * chunk]; };
    std::vector<Slot> slots;
    std::atomic<bool> armed{false}, cut{false};
    std::atomic<unsigned> written{0}, read{0};
    unsigned takes = 0; // These two are the audio thread's only.
    bool carriesOn = false;
};
