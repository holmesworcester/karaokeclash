#pragma once
#include "StageJudge.h"

// Learns from the record's own singer when each word truly starts and which notes it holds.
// Lyric sheets are often a tenth of a second out, which is most of a perfect hit.
namespace stage {
struct Studied {
    double from, to;         // Seconds.
    float attack;            // dB, or 0 for a word that is slurred into.
    std::vector<Note> notes; // Empty for a spoken word.
};

inline std::vector<Studied> study(const int16_t *pcm, int64_t frames, const double *spans, int words) {
    std::vector<Heard> looks;
    looks.reserve(frames / hop + 1);
    Ear ear;
    EarRing::Slot slot{};
    slot.step = 1. / rate;
    slot.gain = 1;
    for (int64_t at = 0; at < frames; at += chunk) {
        slot.frames = unsigned(std::min<int64_t>(chunk, frames - at));
        slot.bar = double(at) / rate;
        for (unsigned i = 0; i < slot.frames; ++i) slot.audio[i] = pcm[at + i] / 32768.f;
        ear.listen(slot, [&](const Heard &h) { looks.push_back(h); });
    }
    const auto look = [&](double t) { return std::clamp<int64_t>(std::llround(t * rate / hop - .5), 0, int64_t(looks.size())); };
    std::vector<Studied> result;
    for (int i = 0; i < words; ++i) {
        const double a = spans[2*i], b = std::max(spans[2*i+1], a + .05);
        Studied word{a, b, 0, {}};
        const double before = i ? std::max(a - .16, .5 * (result.back().from + a)) : a - .16;
        const double after = std::min(a + .16, i + 1 < words && spans[2*i+2] > a ? .5 * (a + spans[2*i+2]) + .02 : a + .16);
        float best = 0;
        for (int64_t k = look(before); k < look(after); ++k) {
            const float off = float(looks[k].bar - a) / .09f, score = looks[k].attack * std::exp(-.5f * off * off);
            if (score > best) {
                best = score;
                word.from = looks[k].bar;
                word.attack = looks[k].attack;
            }
        }
        word.to = std::max(word.to, word.from + .05);
        // Hold a note for as long as the voice stays on it. A rapper's never does.
        double stop = word.to + .08;
        if (i + 1 < words && spans[2*i+2] > a) stop = std::min(stop, spans[2*i+2]);
        std::vector<float> run;
        double began = 0, steady = 0;
        const auto close = [&](double end) {
            if (run.size() >= 8) {
                auto middle = run;
                std::nth_element(middle.begin(), middle.begin() + middle.size() / 2, middle.end());
                word.notes.push_back({began, end, middle[middle.size() / 2]});
                steady += end - began;
            }
            run.clear();
        };
        float mean = 0;
        for (int64_t k = look(word.from); k < look(stop); ++k) {
            const float p = looks[k].pitch;
            if (p <= 0 || (!run.empty() && std::abs(p - mean) > .8f)) close(looks[k].bar);
            if (p <= 0) continue;
            if (run.empty()) { began = looks[k].bar; mean = p; }
            else mean += .2f * (p - mean);
            run.push_back(p);
        }
        close(stop);
        if (steady < std::max(.09, .35 * (word.to - word.from))) word.notes.clear();
        result.push_back(std::move(word));
    }
    return result;
}
} // namespace stage
