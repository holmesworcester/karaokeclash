#pragma once
#include "MicEffects.h"
#include <algorithm>
#include <cmath>
#include <vector>

// The cuts work on what is heard of an echo and not on what goes round again, so every repeat has the
// same colour. A pure echo goes round without the delay's own filter and never fades.
struct EchoColour {
    float lowCut=0, highCut=mic_effects::open;
    bool pure=false;
};

class VocalDelay {
    std::vector<float> ring;
    size_t write=0, valid=0, still=0;
    double hz=0;
    float filtered=0, coefficient=0, send=1;
    mic_effects::TwoPole low, high;
    float lowEdge=0, highEdge=0; // Where the cuts are, or 0 until one is asked for.
public:
    float last=0; // What it added to the voice most recently.
    // `opening` is where the send starts. A word fades in, a delay left on all the time doesn't need to.
    void clear(float opening=1) { valid=still=0; filtered=last=0; send=opening; lowEdge=highEdge=0; }
    bool ringing() const { return valid>0; }
    // Four seconds hold a whole bar down to 60 BPM.
    void prepare(double sampleRate) {
        hz=sampleRate;
        ring.assign(size_t(std::ceil(hz*4))+1,0);
        write=0;
        clear();
        coefficient=1-std::exp(-2*3.141592653589793*4200/hz);
    }
    void process(float *voice,unsigned frames,float mix,double seconds,float feedback,bool open=true,
                 const EchoColour &colour={}) {
        process(voice,voice,frames,mix,seconds,feedback,open,colour);
    }
    // Add the echoes of `voice` to `out`. A closed send lets what is already in the ring
    // repeat until it is silent, and then the delay stops working.
    void process(const float *voice,float *out,unsigned frames,float mix,double seconds,float feedback,bool open,
                 const EchoColour &colour) {
        if (!std::isfinite(mix) || mix<=0 || ring.size()<2 || !std::isfinite(seconds) || !(seconds>0)) {
            clear();
            return;
        }
        if (!open && !ringing()) { send=0; return; }
        mix=std::clamp(mix,0.f,1.f);
        // A slow song's long echo falls back to a shorter one on the beat.
        while (hz*seconds>double(ring.size()-1)) seconds*=.5;
        size_t lag=std::clamp<long>(std::lround(hz*seconds),1,long(ring.size())-1);
        feedback=colour.pure ? 1.f : std::isfinite(feedback) ? std::clamp(feedback,0.f,.85f) : 0.f;
        if (!std::isfinite(filtered)) filtered=0.f;
        const float step=1.f/float(.005*hz), target=open;
        if (colour.lowCut>0 || lowEdge>0) {
            if (lowEdge==0) low={};
            lowEdge=mic_effects::pole(colour.lowCut,hz);
        }
        if (colour.highCut<mic_effects::open || highEdge>0) {
            if (highEdge==0) high={0,filtered};
            highEdge=mic_effects::pole(colour.highCut,hz);
        }
        for (unsigned i=0;i<frames;++i) {
            const float in=std::isfinite(voice[i]) ? voice[i] : 0.f;
            send+=std::clamp(target-send,-step,step);
            float tap=valid>=lag ? ring[(write+ring.size()-lag)%ring.size()] : 0.f;
            filtered=colour.pure ? tap : filtered+coefficient*(tap-filtered);
            if (!std::isfinite(filtered)) filtered=0.f;
            const float next=send*in+feedback*filtered;
            ring[write]=std::isfinite(next) ? next : 0.f;
            float heard=filtered;
            if (lowEdge>0) heard=low.next(heard,lowEdge,float(M_SQRT2)).high;
            if (highEdge>0) heard=high.next(heard,highEdge,float(M_SQRT2)).low;
            last=mix*heard;
            out[i]=(std::isfinite(out[i]) ? out[i] : 0.f)+last;
            if (++write==ring.size()) write=0;
            if (valid<ring.size()) ++valid;
            still=open || std::abs(next)>1.e-5f || std::abs(filtered)>1.e-5f ? 0 : still+1;
        }
        if (still>lag) clear(0);
    }
};
