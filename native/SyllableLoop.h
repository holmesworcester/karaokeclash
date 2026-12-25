#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

// Capture one voiced ha per part. Keep the singer's breath and successive
// vowel cycles, then replay them with the rounded pulse of the exposed intro.
class SyllableLoop {
    static constexpr unsigned bins=128;
    using Cycle=std::array<float,bins+1>;
    struct Frame { float position, blend, gain, breath; };
    std::array<float,256> pitchHistory{};
    unsigned pitchWrite=0, decimation=0, stride=0, hop=0, interval=0;
    float low=0, filtered=0, dc=0, lowStep=0, dcStep=0;
    std::vector<float> history, breath;
    std::vector<Frame> shape;
    Cycle first{}, last{}, oldFirst{}, oldLast{}, cosine{}, sine{};
    unsigned write=0, valid=0, qualified=0, read=0, learning=0;
    float power=0, bestPower=0, smoothing=0, rate=0, change=1, fadeStep=0;
    double phase=0;
    bool captured=false;

    // A spoken ha can slide by several semitones in 30 ms. Estimate the local
    // period on a short, low-passed window so the loud vowel wins over its h.
    float vowelPeriod() const {
        const float pitchRate=rate/stride;
        const unsigned count=unsigned(.012f*pitchRate);
        const unsigned high=std::min(130u,unsigned(pitchRate/70)), lowLag=std::max(2u,unsigned(pitchRate/500));
        std::array<float,256> x{};
        for (unsigned i=0;i<count+high+2;++i) x[i]=pitchHistory[(pitchWrite-1-i)&255];
        std::array<float,132> corr{};
        float best=0;
        for (unsigned k=lowLag-1;k<=high+1;++k) {
            float xy=0,xx=0,yy=0;
            for (unsigned i=0;i<count;++i) { xy+=x[i]*x[i+k]; xx+=x[i]*x[i]; yy+=x[i+k]*x[i+k]; }
            corr[k]=xy/std::sqrt(xx*yy+1e-16f);
            if (k>=lowLag && k<=high) best=std::max(best,corr[k]);
        }
        for (unsigned k=lowLag;k<=high;++k) {
            const float a=corr[k-1], b=corr[k], c=corr[k+1];
            if (b>=std::max(.68f,.93f*best) && b>a && b>=c)
                return stride*(k+.5f*(a-c)/(a-2*b+c));
        }
        return 0;
    }
    float ago(float lag) const {
        const unsigned k=unsigned(lag);
        if (k+1>=valid) return 0;
        const auto newer=(write+history.size()-1-k)%history.size();
        const auto older=(newer+history.size()-1)%history.size();
        return history[newer]+(lag-k)*(history[older]-history[newer]);
    }
    void captureCycle(Cycle &cycle,float end,float period,bool release) {
        float mean=0;
        std::array<float,4> re{}, im{};
        for (unsigned i=0;i<bins;++i) {
            const float u=float(i)/bins;
            const float lag=end+(1-u)*period;
            // Crossfade neighboring periods at the seam of the captured vowel.
            cycle[i]=(1-u)*ago(lag)+u*ago(lag+period);
            mean+=cycle[i];
            for (unsigned h=0;h<re.size();++h) {
                const auto phase=(i*(h+1))&(bins-1);
                re[h]+=cycle[i]*cosine[phase]; im[h]+=cycle[i]*sine[phase];
            }
        }
        // Keep each partial tied to energy in the captured mic. The exposed
        // pulse has a rounded front and loses most of its overtones on release.
        constexpr float balance[]={.89f,.22f,.31f,.23f};
        constexpr float relativePhase[]={0.f,1.55f,-2.68f,-1.48f};
        const float rms=.80f*std::sqrt(power);
        const float fundamentalPhase=std::atan2(im[0],re[0]);
        std::array<float,4> real{}, imag{};
        for (unsigned h=0;h<real.size();++h) {
            const float magnitude=std::hypot(re[h],im[h]);
            const float limit=(release && h>0 ? .24f : 1.f)*balance[h]*rms*bins*.70710678f;
            const float target=std::min((h==0 ? 48.f : 3.f)*magnitude,limit);
            const float angle=fundamentalPhase*(h+1)-relativePhase[h];
            // Leave some of the original phase and the high-frequency residual.
            real[h]=target*(.85f*std::cos(angle)+.15f*re[h]/std::max(magnitude,1e-8f));
            imag[h]=target*(.85f*std::sin(angle)+.15f*im[h]/std::max(magnitude,1e-8f));
        }
        Cycle shaped{};
        float residualPower=0;
        for (unsigned i=0;i<bins;++i) {
            float residual=cycle[i]-mean/bins;
            for (unsigned h=0;h<real.size();++h) {
                const auto phase=(i*(h+1))&(bins-1);
                shaped[i]+=2*(real[h]*cosine[phase]+imag[h]*sine[phase])/bins;
                residual-=2*(re[h]*cosine[phase]+im[h]*sine[phase])/bins;
            }
            cycle[i]=residual; residualPower+=residual*residual;
        }
        const float residualGain=std::min(1.f,(release ? .035f : .075f)*rms/std::sqrt(residualPower/bins+1e-9f));
        // The sustained vowel has two resonances above the low chord, at
        // about 1.55 and 3.3 kHz when played on middle C. Excite these with
        // the captured overtone energy so a silent mic still yields silence.
        const float upper=(release ? .30f : 1.f)*std::min(rms,2*std::sqrt(residualPower/bins));
        for (unsigned i=0;i<bins;++i) {
            const float angle=6.2831853f*i/bins-fundamentalPhase;
            shaped[i]+=residualGain*cycle[i]+upper*(.142f*std::cos(6*angle)
                      +.065f*std::cos(12*angle)+.078f*std::cos(13*angle)+.041f*std::cos(14*angle)
                      +.036f*std::cos(18*angle)+.023f*std::cos(21*angle));
        }
        shaped[bins]=shaped[0];
        const float offset=bins*(1+fundamentalPhase/6.2831853f);
        for (unsigned i=0;i<bins;++i) {
            const float pos=i+offset;
            const unsigned j=unsigned(pos)&(bins-1);
            cycle[i]=shaped[j]+(pos-unsigned(pos))*(shaped[j+1]-shaped[j]);
        }
        cycle[bins]=cycle[0];
    }
    static float value(const Cycle &cycle,unsigned k,float f) {
        return cycle[k]+f*(cycle[k+1]-cycle[k]);
    }
    static float smooth(float t) {
        t=std::clamp(t,0.f,1.f);
        return t*t*(3-2*t);
    }
public:
    void prepare(float hz) {
        rate=hz;
        stride=std::max(1u,unsigned(std::ceil(hz/8000)));
        interval=std::max(1u,unsigned(.008f*hz));
        lowStep=1-std::exp(-6.2831853f*850/hz); dcStep=1-std::exp(-6.2831853f*65/hz);
        history.resize(size_t(.12f*hz)+2);
        breath.resize(size_t(.038f*hz)+1);
        fadeStep=1/(.008f*hz);
        shape.resize(size_t(.205f*hz));
        smoothing=1-std::exp(-1/(.006f*hz));
        for (unsigned i=0;i<bins;++i) {
            cosine[i]=std::cos(6.2831853f*i/bins);
            sine[i]=std::sin(6.2831853f*i/bins);
        }
        // The original settles a little flat of middle C and lifts on release.
        double cycles=0;
        for (size_t i=0;i<shape.size();++i) {
            const float t=i/hz;
            const float hzAt=245.f+17.f*smooth((t-.018f)/.014f)
                             -4.f*smooth((t-.032f)/.012f)-1.7f*smooth((t-.055f)/.020f)
                             +7.4f*smooth((t-.077f)/.040f)-2.f*smooth((t-.120f)/.029f)
                             +5.f*smooth((t-.152f)/.027f);
            const float gain=(.11f*smooth(t/.015f)+.89f*smooth((t-.015f)/.018f))
                            *(1-.15f*smooth((t-.045f)/.066f))*smooth((.186f-t)/.091f);
            shape[i]={float(cycles)*bins,smooth((t-.068f)/.078f),gain,.14f*smooth(t/.008f)*smooth((.037f-t)/.021f)};
            cycles+=hzAt/hz; cycles-=std::floor(cycles);
        }
        reset();
    }
    void reset() {
        write=valid=qualified=read=learning=0; phase=0; power=bestPower=0; change=1; captured=false;
        pitchWrite=decimation=hop=0; low=filtered=dc=0; first.fill(0); last.fill(0);
    }
    float process(float mic,double beatSeconds) {
        if (!captured || learning) {
            history[write]=mic;
            write=(write+1)%history.size();
            valid=std::min(valid+1,unsigned(history.size()));
            power+=smoothing*(mic*mic-power);
            dc+=dcStep*(mic-dc); low+=lowStep*(mic-dc-low); filtered+=lowStep*(low-filtered);
            if (++decimation==stride) {
                pitchHistory[pitchWrite++&255]=filtered;
                decimation=0;
            }
            if (learning) --learning;
            if (++hop>=interval) {
                hop=0;
                const float period=valid>.035f*rate && power>.00004f ? vowelPeriod() : 0;
                qualified=period>0 ? qualified+1 : 0;
                if (qualified>=2 && change>=1 && power>1.18f*bestPower) {
                    oldFirst=first; oldLast=last;
                    captureCycle(first,2*period,period,false); captureCycle(last,0,period,true);
                    for (unsigned i=0;i<breath.size();++i) breath[i]=ago(.054f*rate-i);
                    bestPower=power;
                    if (!captured) {
                        learning=unsigned(.19f*rate);
                        // Keep repeats on the singer's entrance, accounting for
                        // the two pitch observations required to arm the loop.
                        read=2*interval;
                        phase=read/(beatSeconds*rate);
                    }
                    change=0;
                    captured=true;
                }
            }
            if (!captured) return 0;
        }
        const unsigned pos=read++;
        phase+=1/(beatSeconds*rate);
        if (phase>=1) { phase-=1; read=0; learning=0; }
        if (pos>=shape.size()) return 0;
        const auto &f=shape[pos];
        const unsigned k=std::min(unsigned(f.position),bins-1);
        const float frac=f.position-k;
        float a=value(first,k,frac), b=value(last,k,frac);
        if (change<1) {
            const float prevA=value(oldFirst,k,frac),prevB=value(oldLast,k,frac);
            a=prevA+change*(a-prevA); b=prevB+change*(b-prevB);
            change=std::min(1.f,change+fadeStep);
        }
        return f.gain*(a+f.blend*(b-a))+(pos<breath.size()?f.breath*breath[pos]:0);
    }
};
