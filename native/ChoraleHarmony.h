#pragma once
#include "ScoredVst.h"
#include "ChoraleSpeechInput.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <bitset>
#include <cmath>
#include <string>

struct Diction;
extern "C" {
Diction *score_diction_new(unsigned rate, unsigned latency);
void score_diction_free(Diction *);
void score_diction_reset(Diction *);
void score_diction_process(Diction *, const float *mic, float *mid, float *side, size_t frames);
}

// Average successive periods of one VST voice to attenuate aperiodic grain
// noise. Apply just the change to the main mix so its stereo placement and the
// other voices survive. On note changes let the new attack through first.
class ChoraleVoicePeriods {
    static constexpr unsigned size=1024;
    std::array<std::array<float,size>,2> history{};
    unsigned write=0, available=0;
    int previous=-1;
    float sourcePower=0, tunedPower=0, gain=1, targetGain=1;
public:
    void reset() { previous=-1; }
    void process(const float *left,const float *right,float *mid,float *side,
                 unsigned n,int note,float period) {
        if (note!=previous) {
            available=0; previous=note;
            sourcePower=tunedPower=0; gain=targetGain=1;
        }
        const unsigned lag=unsigned(period);
        const float fraction=period-lag;
        for (unsigned i=0;i<n;++i) {
            const float mix=.65f*std::clamp((int(available)-int(lag)-1)/192.f,0.f,1.f);
            const float input[]={left[i],right[i]};
            float tuned[2];
            for (unsigned ch=0;ch<2;++ch) {
                auto &ring=history[ch];
                const float newer=ring[(write-lag)%size], older=ring[(write-lag-1)%size];
                const float lastCycle=newer+fraction*(older-newer);
                tuned[ch]=input[ch]+mix*(lastCycle-input[ch]);
                ring[write]=tuned[ch];
            }
            // Restore the syllable envelope as uncorrelated grain energy falls.
            // Limit the lift to 3 dB and keep the same gain on both channels.
            const float source=input[0]+input[1], filtered=tuned[0]+tuned[1];
            sourcePower+=.002f*(source*source-sourcePower);
            tunedPower+=.002f*(filtered*filtered-tunedPower);
            if (!(write%16))
                targetGain=std::clamp(std::sqrt(sourcePower/(tunedPower+1e-10f)),1.f,1.413f);
            gain+=.004f*(targetGain-gain);
            const float dl=gain*tuned[0]-input[0], dr=gain*tuned[1]-input[1];
            mid[i]+=.5f*(dl+dr);
            side[i]+=.5f*(dr-dl);
            write=(write+1)%size;
            available=std::min(2*size,available+1);
        }
    }
};

// Chorale uses one mono input, assigning held MIDI keys to voices from low to high.
class ChoraleHarmony {
    ChoraleSpeechInput speech;
    ChoraleSpeechCycles cycles;
    ScoredVst plugin{VstKind::Chorale};
    std::unique_ptr<Diction, decltype(&score_diction_free)> diction{nullptr,score_diction_free};
    std::array<int,4> gain{}, pan{};
    std::array<ChoraleVoicePeriods,4> voices;
    std::array<float,128> period{};
    unsigned warmup=0;
    bool attempted=false;
    std::atomic<bool> isReady{false};
public:
    bool ready() const { return isReady.load(std::memory_order_acquire); }
    void prepare(unsigned rate) {
        if (attempted) return;
        attempted=true;
        speech.prepare(rate);
        cycles.prepare(rate);
        for (int key=0;key<128;++key)
            period[key]=std::clamp(rate/(440.f*std::exp2((key-69)/12.f)),2.f,1022.f);
        plugin.prepare(rate);
        if (!plugin.ready()) return;
        const int mix=plugin.parameterIndex("Mix");
        const int humanize=plugin.parameterIndex("Humanize");
        if (mix<0 || humanize<0) return;
        plugin.setParameter(mix,1.f);
        plugin.setParameter(humanize,0.f);
        // Keep Studio's larger pitch-analysis window for low rap vocals.
        for (unsigned i=0;i<gain.size();++i) {
            std::string prefix="Voice "+std::to_string(i+1)+" ";
            int mode=plugin.parameterIndex((prefix+"Mode").c_str());
            gain[i]=plugin.parameterIndex((prefix+"Gain").c_str());
            pan[i]=plugin.parameterIndex((prefix+"Pan").c_str());
            if (mode<0 || gain[i]<0 || pan[i]<0) return;
            plugin.setParameter(mode,1.f); // Off / Scale / Note / MIDI
        }
        diction.reset(score_diction_new(rate,plugin.latency()));
        if (diction) isReady.store(true, std::memory_order_release);
    }
    void resetSpeech() { speech.reset(); cycles.reset(); }
    void reset() {
        if (!ready()) return;
        plugin.notes({},0);
        score_diction_reset(diction.get());
        for (auto &voice:voices) voice.reset();
        warmup=plugin.latency();
    }
    void render(float *mic,float *side,unsigned n,const std::array<int,4> &keys,
                const std::array<float,4> &gains,const std::array<float,4> &pans,unsigned used,int speechNote,float confidence,bool scoreHarmony) {
        if (!ready()) {
            std::fill_n(mic,n,0.f);
            std::fill_n(side,n,0.f);
            return;
        }
        std::array<unsigned,4> order{0,1,2,3};
        std::sort(order.begin(),order.begin()+used,[&](unsigned a,unsigned b){return keys[a]<keys[b];});
        std::bitset<128> held;
        const float normalization=1.f/std::sqrt(float(std::max(used,1u)));
        for (unsigned i=0;i<used;++i) {
            unsigned key=order[i];
            if (keys[key]>=0 && keys[key]<128) held.set(keys[key]);
            plugin.setParameter(gain[i],gains[key]*normalization);
            plugin.setParameter(pan[i],.5f*(1+pans[key]));
        }
        plugin.notes(held,0);
        std::array<float,ScoredVst::blockSize> wet{};
        std::array<float,ScoredVst::blockSize> prepared;
        float *input=mic;
        if (scoreHarmony) {
            // With a downward shift beyond an octave, Chorale's short grains
            // leave gaps in the bass even on a clearly pitched high vowel.
            const int down=used ? speechNote-keys[order[0]] : 0;
            const float natural=std::clamp((14.f-down)/5.f,0.f,1.f);
            cycles.process(mic,prepared.data(),n,confidence,natural);
            input=prepared.data();
        } else if (speechNote>=0) {
            speech.process(mic,prepared.data(),n,speechNote,confidence);
            input=prepared.data();
        }
        bool rendered=plugin.render(input,wet.data(),n,side);
        if (rendered) {
            for (unsigned i=0;i<voices.size();++i) {
                if (scoreHarmony && i<used) {
                    const float *left=plugin.voiceStem(i,0), *right=plugin.voiceStem(i,1);
                    const int key=keys[order[i]];
                    if (left && right && key>=0 && key<128) voices[i].process(left,right,wet.data(),side,n,key,period[key]);
                } else voices[i].reset();
            }
            score_diction_process(diction.get(),mic,wet.data(),side,n);
            std::copy_n(wet.begin(),n,mic);
        }
        const unsigned priming=std::min(n,warmup);
        warmup-=priming;
        const unsigned muted=rendered && used ? priming : n;
        std::fill_n(mic,muted,0.f);
        std::fill_n(side,muted,0.f);
    }
};
