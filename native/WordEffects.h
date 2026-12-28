#pragma once
#include "Dial.h"
#include "HallReverb.h"
#include "RoomReverb.h"
#include "ScoredVst.h"
#include "VocalDelay.h"
#include <algorithm>
#include <array>
#include <climits>
#include <cmath>
#include <tuple>
#include <vector>

// Settings that hold while certain words are sung, in seconds of the recording. The control
// thread builds a plan and publishes it whole. Windows are in order and never overlap.
struct WordWindow {
    struct Hold {
        Holdable *dial;
        float value, end; // A ramp starts at `value` and gets to `end` with the window.
    };
    double start, end;
    std::vector<Hold> holds[Holdable::stages];
    // Move the ramps to where they are at this time.
    void slide(double seconds) const {
        const float at = float(std::clamp((seconds - start) / (end - start), 0., 1.));
        for (auto &h : holds[Holdable::level])
            if (h.end != h.value) h.dial->hold(h.value + at * (h.end - h.value));
    }
};
struct WordPlan {
    int recording = 0, serial = 0;
    std::vector<WordWindow> windows;
    // The window under this time, or -1, and the seconds left before that answer changes.
    int at(double seconds, double &left) const {
        constexpr double tolerance = 1e-7;
        auto next = std::upper_bound(windows.begin(), windows.end(), seconds + tolerance,
                                     [](double t, const WordWindow &w) { return t < w.start; });
        left = next == windows.end() ? INFINITY : next->start - seconds;
        if (next == windows.begin() || (next - 1)->end <= seconds + tolerance) return -1;
        left = std::min(left, (next - 1)->end - seconds);
        return int(next - windows.begin()) - 1;
    }
};

// One processor taking over from another at the edge of a word. The old one hears silence from here on
// and plays out what is still inside it, such as the last syllable in a pitch shifter. The new one has
// been listening ahead of time, so there is no hole while it fills up.
struct Handover {
    float ring = 0, elapsed = 0, cross = 1;
    bool primed = false;
    void start(double samples) { ring = float(samples); elapsed = cross = 0; }
    void stop() { ring = 0; cross = 1; primed = false; }
    // Split the input between them. A primed processor fades in at its output instead.
    template <class Block> void split(Block &now, Block &old, unsigned n, double rate) {
        const float step = 1.f / float(.004 * rate);
        float level = cross;
        for (unsigned i = 0; i < n; ++i) {
            level = std::min(1.f, level + step);
            old[i] = (1 - level) * now[i];
            if (!primed) now[i] *= level;
        }
    }
    template <class Block> void join(Block &now, const Block &old, unsigned n, double rate) const {
        const float step = 1.f / float(.004 * rate), fade = 1.f / float(.01 * rate);
        float level = cross;
        for (unsigned i = 0; i < n; ++i) {
            level = std::min(1.f, level + step);
            now[i] = (primed ? level : 1.f) * now[i] + std::clamp((ring - i) * fade, 0.f, 1.f) * old[i];
        }
    }
    // Returns true when the old processor is finished.
    bool advance(unsigned n, double rate) {
        cross = std::min(1.f, cross + n / float(.004 * rate));
        elapsed += n;
        ring -= n;
        if (ring > 0) return false;
        stop();
        return true;
    }
    // The old processor is wanted again soon. Let it finish its last syllable and get ready.
    void hurry(double rate) {
        if (elapsed > .06 * rate) ring = std::min(ring, float(.01 * rate));
    }
};

// A jump in level that dies away in a few milliseconds, to join two signals without a click.
struct Seam {
    float gap = 0;
    float next() {
        const float now = gap;
        gap = std::abs(gap) < 1.e-6f ? 0.f : gap * .985f;
        return now;
    }
};

// Echo and reverb that belong to single words. Only those words go in. Each echo keeps the time,
// feedback and level it was written with until it dies away, even if the next word asks for others.
class WordThrows {
public:
    // An echo as it was written.
    struct Written {
        double beats = 0;
        float feedback = 0, mix = 0, reverb = 0, pan = 0;
        EchoColour colour;
        double until = 0; // Repeat at full level up to this second of the recording, or 0 to fade as usual.
        auto fields() const {
            return std::make_tuple(beats, feedback, mix, reverb, pan, colour.lowCut, colour.highCut, until);
        }
    };

private:
    using Block = std::array<float, ScoredVst::blockSize>;
    struct Echo : Written {
        VocalDelay delay[2]; // Mid and side.
        float last[2]{}, gain = 1;
        bool taken = false; // Its settings just changed under a sound that goes on.
        double seconds = 0;
        unsigned age = 0; // Samples since its word ended.
        bool ringing() const { return delay[0].ringing() || delay[1].ringing(); }
        void clear() {
            for (auto &d : delay) d.clear(0);
            last[0] = last[1] = 0;
            gain = 1;
            taken = false;
        }
    };
    std::array<Echo, 3> echoes;
    int open = -1;
    RoomReverb room[2];
    HallReverb hall;
    float seconds = 0; // How long the last word's reverb rings in the hall, or 0 for the short room.
    float lowCut = 0;  // And what stays out of it.
    float send = 0, step = 0, reflected[2]{};
    Seam seam[2];
    Block repeats[2], feed[2];

public:
    void prepare(double rate) {
        step = 1.f / float(.005 * rate);
        for (auto &e : echoes)
            for (auto &d : e.delay) d.prepare(rate);
        for (auto &r : room) r.prepare(rate);
        hall.prepare(rate);
        clear();
    }
    void clear() {
        for (auto &e : echoes) e.clear();
        open = -1;
        send = 0;
        if (hall.ringing()) hall.clear();
        for (unsigned c = 0; c < 2; ++c) {
            room[c].clear();
            reflected[c] = seam[c].gap = 0;
        }
    }
    bool ringing() const {
        return open >= 0 || send > 0 || room[0].ringing() || room[1].ringing() || hall.ringing() || seam[0].gap || seam[1].gap ||
            std::any_of(echoes.begin(), echoes.end(), [](const Echo &e) { return e.ringing(); });
    }
    // The music jumped, so a word thrown before the jump has nothing to do with this place.
    void cut() {
        float gap[2];
        for (unsigned c = 0; c < 2; ++c) {
            gap[c] = reflected[c] + seam[c].gap;
            for (auto &e : echoes) gap[c] += e.last[c];
        }
        clear();
        for (unsigned c = 0; c < 2; ++c) seam[c].gap = gap[c];
    }
    void close() { open = -1; }
    // The desk's own echo on this mic, for a held word that finds it running.
    struct Running {
        VocalDelay *delay[2];
        double seconds;
        float pan;
    };
    void echo(const Written &now, double beat, const Running &desk) {
        auto same = [&](const Echo &e) { return e.fields() == now.fields(); };
        if (open >= 0 && same(echoes[open])) return;
        open = -1;
        for (unsigned i = 0; i < echoes.size(); ++i)
            if (same(echoes[i]) && std::abs(echoes[i].seconds - now.beats * beat) < .001 &&
                (now.until == 0 || echoes[i].ringing())) open = int(i);
        if (open >= 0) return;
        if (now.until > 0 && takeOver(now, now.beats * beat)) return;
        // Take a silent one, or the one whose word ended longest ago.
        auto rank = [](const Echo &e) { return e.ringing() ? e.age : UINT_MAX; };
        auto &e = *std::max_element(echoes.begin(), echoes.end(),
                                    [&](const Echo &a, const Echo &b) { return rank(a) < rank(b); });
        open = int(&e - echoes.data());
        for (unsigned c = 0; c < 2; ++c) seam[c].gap += e.last[c];
        e.clear();
        static_cast<Written &>(e) = now;
        e.seconds = now.beats * beat;
        if (now.until > 0 && std::abs(desk.seconds - e.seconds) < .001 && desk.delay[0]->ringing()) {
            for (unsigned c = 0; c < 2; ++c) {
                std::swap(e.delay[c], *desk.delay[c]);
                e.last[c] = e.delay[c].last;
            }
            mic_effects::Place(desk.pan).apply(e.last[0], e.last[1]);
            e.taken = true;
        }
    }
    // A held word goes into the newest echo that already runs at its speed. The words still in there go
    // round with it.
    bool takeOver(const Written &now, double seconds) {
        Echo *running = nullptr;
        for (auto &e : echoes)
            if (e.until == 0 && e.ringing() && std::abs(e.seconds - seconds) < .001 && (!running || e.age < running->age))
                running = &e;
        if (!running) return false;
        static_cast<Written &>(*running) = now;
        running->taken = true;
        open = int(running - echoes.data());
        return true;
    }
    // Take the words from the voice before any other echo is on it. `now` is where the recording is at the
    // end of this block.
    void repeat(const float *mid, const float *side, unsigned n, double now) {
        for (unsigned c = 0; c < 2; ++c) {
            std::fill_n(repeats[c].begin(), n, 0.f);
            std::fill_n(feed[c].begin(), n, 0.f);
        }
        for (unsigned k = 0; k < echoes.size(); ++k) {
            auto &e = echoes[k];
            const bool sung = int(k) == open;
            e.age = sung ? 0 : e.age + n;
            if (!sung && !e.ringing()) continue;
            Block wet[2]{};
            for (unsigned c = 0; c < 2; ++c)
                e.delay[c].process(c ? side : mid, wet[c].data(), n, e.mix, e.seconds, e.feedback, sung, e.colour);
            const mic_effects::Place place(e.pan);
            const float goal = e.until > 0 && now >= e.until ? 0.f : 1.f;
            for (unsigned i = 0; i < n; ++i) {
                e.gain += std::clamp(goal - e.gain, -step, step);
                place.apply(wet[0][i], wet[1][i]);
                for (unsigned c = 0; c < 2; ++c) {
                    wet[c][i] *= e.gain;
                    repeats[c][i] += wet[c][i];
                    feed[c][i] += e.reverb * wet[c][i];
                }
            }
            for (unsigned c = 0; c < 2; ++c) {
                if (e.taken) seam[c].gap += e.last[c] - wet[c][0];
                e.last[c] = wet[c][n - 1];
            }
            e.taken = false;
            if (goal == 0 && e.gain == 0 && !sung) e.clear();
        }
        for (unsigned c = 0; c < 2; ++c)
            for (unsigned i = 0; i < n && seam[c].gap; ++i) repeats[c][i] += seam[c].next();
    }
    void reverb(float time, float cut) { seconds = time; lowCut = cut; }
    // `level` is the reverb written for the word being sung, or 0.
    void join(float *mid, float *side, unsigned n, float level) {
        for (unsigned i = 0; i < n; ++i) {
            send += std::clamp(level - send, -step, step);
            feed[0][i] += send * mid[i];
            feed[1][i] += send * side[i];
            mid[i] += repeats[0][i];
            side[i] += repeats[1][i];
        }
    }
    void reflect(float *mid, float *side, unsigned n) {
        const Block none{};
        Block wet[2]{};
        const bool wide = seconds > 0;
        for (unsigned c = 0; c < 2; ++c) room[c].add((wide ? none : feed[c]).data(), wet[c].data(), n, lowCut);
        hall.add((wide ? feed[0] : none).data(), (wide ? feed[1] : none).data(), wet[0].data(), wet[1].data(), n, seconds, lowCut);
        for (unsigned c = 0; c < 2; ++c) {
            for (unsigned i = 0; i < n; ++i) (c ? side : mid)[i] += wet[c][i];
            reflected[c] = wet[c][n - 1];
        }
    }
};
