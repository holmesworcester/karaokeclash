#pragma once
#include <algorithm>
#include <array>
#include <cmath>

// Chorale mutes its MIDI voices if its input doesn't repeat reliably. Reinforce
// the mic's own short cycles during irregular speech, before the fully wet VST.
class ChoraleSpeechInput {
    static constexpr unsigned size=2048;
    std::array<float,size> history{};
    std::array<float,128> periods{};
    unsigned write=0;
    float inputPower=0, periodicPower=0, blend=1, smoothing=0;
public:
    void prepare(float rate) {
        for (int note=0;note<128;++note)
            periods[note]=rate/(440.f*std::exp2((note-69)/12.f));
        smoothing=1.f-std::exp(-1.f/(.008f*rate));
    }
    void reset() {
        history.fill(0);
        write=0;
        inputPower=periodicPower=0;
        blend=1;
    }
    void process(const float *mic,float *out,unsigned n,int note,float confidence) {
        const float support=std::clamp((.995f-confidence)/.07f,0.f,1.f);
        const float period=std::clamp(periods[note],2.f,float(size-2));
        const unsigned lag=unsigned(period);
        const float fraction=period-lag;
        for (unsigned i=0;i<n;++i) {
            const float x=mic[i];
            const float newer=history[(write-lag)%size], older=history[(write-lag-1)%size];
            const float previousCycle=newer+fraction*(older-newer);
            const float periodic=.13f*x+.87f*previousCycle;
            history[write]=periodic;
            write=(write+1)%size;
            inputPower+=smoothing*(x*x-inputPower);
            periodicPower+=smoothing*(periodic*periodic-periodicPower);
            // Keep the level of the syllable as its cycles add or cancel.
            const float gain=std::clamp(std::sqrt(inputPower/(periodicPower+1e-9f)),1.f,4.f);
            blend+=smoothing*(support-blend);
            out[i]=x+blend*(gain*periodic-x);
        }
    }
};

// A shouted phrase can contain alternating fundamentals or none at all. Keep a
// short repeating window of that mic's waveform for the VST to track. Its pitch
// is only the analysis reference. Chorale still sings the written MIDI pitches.
class ChoraleSpeechCycles {
    static constexpr unsigned capacity=2048, mask=capacity-1;
    std::array<float,capacity> samples{}, lowBand{};
    std::array<float,capacity/2> cycle{}, window{};
    unsigned write=0, phase=0, period=0, voicedFrames=0, clearHold=0;
    float lowpass=0, smooth=0, blend=1, inputPower=0, cyclePower=0;

    void updateCycle() {
        // Center each window on a positive pressure peak so opposite phases
        // don't cancel when successive glimpses of the same vowel are averaged.
        unsigned latest=write-period/2, peak=latest;
        for (unsigned k=1;k<=period;++k) {
            unsigned pos=latest-k;
            if (lowBand[pos&mask]>lowBand[peak&mask]) peak=pos;
        }
        cyclePower=0;
        for (unsigned k=0;k<period;++k) {
            const float sample=samples[(peak-period/2+k)&mask]*window[k];
            cycle[k]+=.18f*(sample-cycle[k]);
            cyclePower+=cycle[k]*cycle[k];
        }
        cyclePower/=period;
    }
public:
    void prepare(float rate) {
        // D3 is inside Chorale's reliable detection range and near a speaking
        // voice. The analysis period stays fixed through octave-ambiguous yells.
        period=std::clamp(unsigned(std::lround(rate/146.8324f)),2u,capacity/2);
        for (unsigned k=0;k<period;++k)
            window[k]=.5f-.5f*std::cos(2.f*3.14159265f*k/period);
        lowpass=1.f-std::exp(-2.f*3.14159265f*1100.f/rate);
        smooth=1.f-std::exp(-1.f/(.006f*rate));
        clearHold=std::max(1u,unsigned(.045f*rate));
    }
    void reset() {
        samples.fill(0); lowBand.fill(0); cycle.fill(0);
        write=phase=voicedFrames=0;
        blend=1;
        inputPower=cyclePower=0;
    }
    void process(const float *mic,float *dst,unsigned n,float confidence,float natural) {
        voicedFrames=confidence>.92f ? std::min(clearHold,voicedFrames+n) : 0;
        const float support=1.f-natural*float(voicedFrames)/clearHold;
        for (unsigned i=0;i<n;++i) {
            const float x=mic[i], previous=lowBand[(write-1)&mask];
            samples[write]=x;
            lowBand[write]=previous+lowpass*(x-previous);
            if (phase==period) { updateCycle(); phase=0; }
            inputPower+=smooth*(x*x-inputPower);
            const float gain=std::min(8.f,std::sqrt(inputPower/(cyclePower+1e-8f)));
            blend+=smooth*(support-blend);
            dst[i]=x+blend*(gain*cycle[phase++]-x);
            write=(write+1)&mask;
        }
    }
};
