#pragma once
#include "VoiceGate.h"
#include "character.h"
#include <array>

// Voice models turn room noise into mumbling. Follow the microphone and close the
// converted voice between phrases. Its playout delay lets the gate open before the
// first consonant arrives.
class CharacterGate {
    static constexpr unsigned size = 4096, hop = 960, early = 960;
    std::array<float, size> gains{};
    unsigned at = 0, epoch = 0;
    VoiceGate gate;

public:
    void process(CharacterLane &lane, float *pcm, unsigned n, float floorDB) {
        if (epoch != lane.epoch.load()) {
            epoch = lane.epoch.load();
            gains.fill(0);
            gate.reset();
        }
        VoiceGate::Threshold threshold(floorDB);
        // The model can turn steady room noise into full-volume speech.
        // Only a signal above Room floor may extend the 250 ms hold.
        threshold.stay = threshold.open;
        const unsigned start = at;
        for (unsigned i = 0; i < n; ++i)
            gains[at++ % size] = gate.next(pcm[i], threshold);
        const unsigned lag = lane.hops.load() * hop - early;
        lane.process(pcm, n);
        // The direct mic heard during warm-up and missed packets stays open.
        for (unsigned i = 0; i < n; ++i)
            pcm[i] *= 1 + lane.blend * (gains[(start + i - lag) % size] - 1);
    }
};
