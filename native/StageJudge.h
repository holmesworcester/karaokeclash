#pragma once
#include "StageEar.h"
#include <cstdint>
#include <deque>

// Marks the words a mic lands. It only ever adds: a word nobody sang says nothing at all.
namespace stage {
struct Note { double from, to; float pitch; };
struct Word {
    int64_t id;       // The same word keeps its id when the desk sends the page again.
    double from, to;  // Room bars.
    bool last;        // The line ends here.
    std::vector<Note> notes; // What the record sings, or nothing for rap and robots.
};
enum Kind { sang = 0, tuned = 1, held = 2, finished = 3 };
struct Mark {
    int64_t id;
    double bar;
    int kind, grade; // 3 perfect, 2 great, 1 good.
    float late;      // Seconds after the record's own singer, less this singer's habit.
    float share;     // Of a finished line: how many of its words landed.
    unsigned streak;
};

class Judge {
    struct Entry {
        Word word;
        bool hit = false, inTune = false, sustained = false, closed = false;
        float late = NAN;             // The best attack so far.
        float onNote = 0, sung = 0;   // Seconds.
    };
    static constexpr float perfect = .06f, great = .11f, good = .17f;
    std::deque<Entry> words;
    double heard = NAN;
    int lineWords = 0, lineHits = 0;
    unsigned dropped = 0;

    // Singers sit a little behind or ahead of the beat, and so do speakers and screens.
    // Follow this one's habit instead of marking it down.
    float habit = .03f;

    // Does this voice follow the words, or does it only make sounds while they pass? In a fast song
    // some word is always near, so being near one proves little. Every attack is weighed: how much
    // likelier is its distance from a singer than from chance? Words land while the sum is above zero.
    // It starts there, so a first word counts, and a wrong song soon earns nothing.
    static constexpr float trust = .6f;
    float proof = trust;
    void weigh(float before, float after) { // Seconds since the last word began, and to the next one.
        constexpr float spread = .045f, stray = .65f, far = .35f;
        const float off = std::min(before, after), half = std::min((before + after) / 2, far);
        if (off > far) return; // Nobody sings here. Talk between the lines counts for nothing.
        const float singer = .8f / spread * std::exp(-.5f * off * off / (spread * spread)); // Both sides of a bell curve.
        proof = std::clamp(proof + std::log((1 - stray) * singer * half + stray), -3.f, 3.f);
    }

public:
    float want = -1, onPitch = 0, power = 0;
    unsigned streak = 0, landed = 0;

    static float apart(float a, float b) { // In semitones, in any octave.
        const float d = a - b;
        return std::abs(d - 12 * std::round(d / 12));
    }
    bool turn = false; // Whether this mic has words about now.
    float usual() const { return habit; }
    void restart() {
        words.clear();
        heard = NAN;
        lineWords = lineHits = 0;
        streak = landed = dropped = 0;
        habit = .03f;
        proof = trust;
        want = -1;
        onPitch = power = 0;
    }
    // The desk sends every word it can see coming. Words already marked stay marked.
    void set(std::vector<Word> next) {
        std::stable_sort(next.begin(), next.end(), [](const Word &a, const Word &b) { return a.from < b.from; });
        std::deque<Entry> fresh;
        for (auto &w : next) {
            const auto old = std::find_if(words.begin(), words.end(), [&](const Entry &e) { return e.word.id == w.id; });
            Entry e;
            if (old != words.end()) e = *old;
            else if (std::isfinite(heard) && w.to < heard) e.closed = true; // Too late to sing.
            e.word = std::move(w);
            fresh.push_back(std::move(e));
        }
        words = std::move(fresh);
    }
    template <class Out> void listen(const Heard &now, Out out) {
        if (!(now.step > 0)) return;
        const float second = 1 / now.step; // Seconds in a bar.
        if (std::isfinite(heard) && (now.bar < heard - .01 || now.bar > heard + .25)) {
            // A seek. Whatever comes round again can be sung again.
            for (auto &e : words) {
                Entry again;
                again.word = std::move(e.word);
                again.closed = again.word.to < now.bar;
                e = std::move(again);
            }
            lineWords = lineHits = 0;
        }
        heard = now.bar;
        want = -1;
        const auto mark = [&](Entry &e, int kind, int grade, float late, float share = 0) {
            out(Mark{e.word.id, now.bar, kind, grade, late, share, streak});
        };
        const auto land = [&](Entry &e, int grade, float late) {
            e.hit = true;
            dropped = 0;
            ++streak;
            ++landed;
            ++lineHits;
            power = std::min(1.f, power + .01f * grade);
            mark(e, sang, grade, late);
        };
        if (now.attack > 0) {
            // The nearest word takes the attack, if it is closer than the one it already has.
            Entry *best = nullptr;
            float nearest = good, before = 9, after = 9;
            for (auto &e : words) {
                const float late = float(now.bar - e.word.from) * second - habit;
                if (late >= 0) before = std::min(before, late);
                else after = std::min(after, -late);
                if (late < -good) break;
                if (e.closed || late > good) continue;
                if (std::abs(late) < std::abs(nearest)) { nearest = late; best = &e; }
            }
            weigh(before, after);
            if (std::abs(nearest) > .35f * (before + after)) best = nullptr; // Halfway to another word.
            if (best && !best->hit && !(std::abs(best->late) <= std::abs(nearest))) best->late = nearest;
        }
        float wanted = 0;
        turn = false;
        for (auto &e : words) {
            const auto &w = e.word;
            const float in = float(now.bar - w.from) * second - habit, length = float(w.to - w.from) * second;
            if (in > -.5f && in < length + .5f) turn = true;
            if (in < -.5f) break;
            if (in < -good || e.closed) continue;
            // An early attack waits until no better one can come.
            if (!e.hit && std::isfinite(e.late) && in >= -perfect && in >= std::abs(e.late) - .012f) {
                habit += .06f * std::clamp(e.late, -.08f, .08f);
                habit = std::clamp(habit, -.04f, .1f);
                const float off = std::abs(e.late);
                if (proof > 0) land(e, off < perfect ? 3 : off < great ? 2 : 1, e.late);
                else e.late = NAN;
            }
            const bool inside = in >= 0 && in <= length;
            if (inside && now.singing) e.sung += float(hop) / rate;
            if (inside)
                for (const auto &n : w.notes) {
                    const double at = now.bar - habit * now.step;
                    if (at < n.from || at >= n.to) continue;
                    want = n.pitch;
                    if (now.pitch > 0) {
                        const float off = apart(now.pitch, n.pitch);
                        wanted = std::clamp(1.6f - off * .8f, 0.f, 1.f);
                        if (off < 1.1f) e.onNote += float(hop) / rate;
                    }
                }
            if (!e.inTune && e.onNote > std::clamp(.4f * length, .08f, .3f)) {
                // One breath can carry several words. The right note lands a word with no attack.
                proof = std::min(3.f, proof + .5f);
                if (!e.hit && proof > 0) land(e, 1, in);
                e.inTune = true;
                power = std::min(1.f, power + .02f);
                mark(e, tuned, 3, 0);
            }
            if (e.hit && !e.sustained && length > .7f && e.sung > .8f * length) {
                e.sustained = true;
                power = std::min(1.f, power + .03f);
                mark(e, held, 3, 0);
            }
            if (in > std::max(length, good)) {
                e.closed = true;
                ++lineWords;
                // One dropped word is forgiven. After two the count quietly starts again.
                if (!e.hit && ++dropped >= 2) streak = 0;
                if (w.last) {
                    const float share = float(lineHits) / lineWords;
                    if (lineWords > 1 && share >= .6f)
                        mark(e, finished, share >= .95f ? 3 : share >= .8f ? 2 : 1, 0, share);
                    lineWords = lineHits = 0;
                }
            }
        }
        onPitch += .25f * (wanted - onPitch);
        if (!now.singing) power *= .9997f;
    }
};
} // namespace stage
