#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

class VocalDelay {
    std::vector<float> ring;
    size_t write=0, valid=0;
    double hz=0;
    float filtered=0, coefficient=0;
public:
    void clear() { valid=0; filtered=0; }
    void prepare(double sampleRate) {
        hz=sampleRate;
        ring.assign(size_t(std::ceil(hz*2))+1,0);
        write=valid=0; filtered=0;
        coefficient=1-std::exp(-2*3.141592653589793*4200/hz);
    }
    void process(float *voice,unsigned frames,float mix,double seconds,float feedback) {
        if (!std::isfinite(mix) || mix<=0 || ring.size()<2 || !std::isfinite(seconds) || !(seconds>0)) {
            clear();
            return;
        }
        mix=std::clamp(mix,0.f,1.f);
        size_t lag=std::clamp<long>(std::lround(hz*seconds),1,long(ring.size())-1);
        feedback=std::isfinite(feedback) ? std::clamp(feedback,0.f,.85f) : 0.f;
        if (!std::isfinite(filtered)) filtered=0.f;
        for (unsigned i=0;i<frames;++i) {
            const float in=std::isfinite(voice[i]) ? voice[i] : 0.f;
            float tap=valid>=lag ? ring[(write+ring.size()-lag)%ring.size()] : 0.f;
            filtered+=coefficient*(tap-filtered);
            if (!std::isfinite(filtered)) filtered=0.f;
            const float next=in+feedback*filtered;
            ring[write]=std::isfinite(next) ? next : 0.f;
            voice[i]=in+mix*filtered;
            if (++write==ring.size()) write=0;
            if (valid<ring.size()) ++valid;
        }
    }
};
