// The live talk box on its own, for scripts and tests: a voice and its notes in, stereo out.
#include "../native/TalkBox.h"
#include <memory>
#include <time.h>

// Processor time of this thread, so other programs on the machine don't count.
static double used() {
    timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

// keys: four for each sample, below 0 for none. dials: as in TalkBoxDials, or null.
// load: the share of real time used on average and by the slowest block.
extern "C" void talk_box(const float *mic, const float *keys, float *mid, float *side, unsigned n, unsigned block,
                         double rate, const float *dials, float room, double *load) {
    const auto box = std::make_unique<TalkBox>();
    box->prepare(rate);
    TalkBoxDials d;
    if (dials) d = {dials[0], dials[1], dials[2], dials[3], dials[4], dials[5], dials[6], dials[7]};
    double worst = 0, total = 0;
    for (unsigned at = 0; at < n; at += block) {
        const unsigned end = std::min(at + block, n);
        const double start = used();
        for (unsigned i = at; i < end;) {
            unsigned stop = i + 1;
            while (stop < end && std::equal(keys + 4 * i, keys + 4 * i + 4, keys + 4 * stop)) ++stop;
            TalkBox::Notes notes;
            for (unsigned v = 0; v < 4; ++v)
                if (keys[4 * i + v] >= 0) notes.key[notes.count++] = keys[4 * i + v];
            box->process(mic + i, mid + i, side + i, stop - i, notes, d, room);
            i = stop;
        }
        const double spent = used() - start;
        total += spent;
        worst = std::max(worst, spent * rate / (end - at));
    }
    if (load) load[0] = total * rate / n, load[1] = worst;
}
