#pragma once
#include "ClearVoice.h"
#include "ScoredVst.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <memory>
#include <vector>

// Immutable event lists live on the saved version's score. Each physical mic
// owns its oscillator phases, speech envelopes and feedback samples.
struct BuilderNote {
    double start, end;
    int key, from;
    float glide, level;
    unsigned slot=0;
};
enum class BuilderEngine { Clear, Hold, TalkBox, Fixed, Tal, Tunelet, Chorale, SyllableLoop, ArticulatedHold };
struct BuilderSound {
    BuilderEngine engine=BuilderEngine::Clear;
    unsigned bands=24;
    float low=80, high=8400, formant=0, attack=5, release=40, consonants=.5f;
    float brightness=.75f, unison=0, through=0, saw=.8f, pulse=.3f, chorus=0;
    float bassDb=0, airDb=0;
    BuilderSound() = default;
    explicit BuilderSound(const double *p):
        engine(BuilderEngine(int(p[0]))), bands(unsigned(p[1])), low(p[2]), high(p[3]),
        formant(p[4]), attack(p[5]), release(p[6]), consonants(p[7]), brightness(p[8]),
        unison(p[9]), through(p[10]), saw(p[11]), pulse(p[12]), chorus(p[13]), bassDb(p[14]), airDb(p[15]) {}
};
struct BuilderFx { double start, end, reset, beats, decay, sustain; BuilderSound sound; };
struct BuilderScore {
    struct Frame { double at; std::vector<unsigned> notes; };
    std::vector<BuilderNote> notes;
    std::vector<BuilderFx> effects;
    std::vector<Frame> frames;
    // Preallocate independent oscillator state for each live mic. A score can also
    // be routed onto a second mic. Only the audio callback writes these states.
    mutable std::array<std::vector<ClearChord::Oscillator>,4> oscillators;
    bool needsTal=false, needsChorale=false;
    void compile() {
        for (const auto &fx:effects) {
            needsTal|=fx.sound.engine==BuilderEngine::Tal;
            needsChorale|=fx.sound.engine==BuilderEngine::Chorale;
        }
        struct Edge { double at; unsigned note; bool on; };
        std::vector<Edge> edges;
        for (unsigned i=0; i<notes.size(); ++i) {
            edges.push_back({notes[i].start,i,true});
            edges.push_back({notes[i].end,i,false});
        }
        std::sort(edges.begin(),edges.end(),[](auto a,auto b) { return a.at<b.at; });
        std::vector<unsigned> active, free;
        unsigned slots=0;
        for (size_t i=0; i<edges.size();) {
            double at=edges[i].at;
            do {
                auto e=edges[i++];
                if (e.on) {
                    notes[e.note].slot=free.empty()?slots++:free.back();
                    if (!free.empty()) free.pop_back();
                    active.push_back(e.note);
                } else {
                    free.push_back(notes[e.note].slot);
                    active.erase(std::remove(active.begin(),active.end(),e.note), active.end());
                }
            } while (i<edges.size() && edges[i].at==at);
            frames.push_back({at,active});
        }
        for (auto &mic:oscillators) mic.resize(slots);
        std::sort(effects.begin(),effects.end(),[](auto a,auto b) { return a.start<b.start; });
    }
};

// The Eventide part on O Superman repeats one captured syllable underneath the
// separately vocoded lead. Capture once per part and retrigger on the song clock.
class SyllableLoop {
    std::vector<float> sample;
    size_t written=0;
    size_t read=0;
    double phase=0;
    bool recording=false;
public:
    void prepare(double rate) { sample.resize(size_t(.22*rate)); reset(); }
    void reset() { written=read=0; phase=0; recording=false; }
    float process(float mic,double rate,double beatSeconds) {
        if (!written && !recording) {
            if (std::abs(mic)<.012f) return 0;
            recording=true;
        }
        if (recording) {
            sample[written++]=mic;
            if (written==sample.size()) recording=false;
        }
        // Advance one sample at its recorded rate, even when transport tempo changes.
        const size_t pos=read++;
        phase+=1/(beatSeconds*rate);
        if (phase>=1) { phase-=1; read=0; }
        if (pos>=written) return 0;
        const float edge=std::min(1.,std::min(double(pos),double(sample.size()-pos))/(.005*rate));
        return sample[pos]*edge;
    }
};

// Parallel speech band for the Daft Punk chant. Keep the pitched chord in the
// low register and recover the singer's vowel changes and consonant attacks.
class ChantPresence {
    struct Biquad {
        float b0=0, b1=0, a1=0, a2=0, z1=0, z2=0;
        void prepare(double rate,double hz,bool highpass) {
            const double k=std::tan(3.141592653589793*hz/rate);
            const double norm=1/(1+std::sqrt(2.)*k+k*k);
            b0=(highpass?1:k*k)*norm;
            b1=(highpass?-2:2)*b0;
            a1=2*(k*k-1)*norm;
            a2=(1-std::sqrt(2.)*k+k*k)*norm;
        }
        float process(float x) {
            const float y=b0*x+z1;
            z1=b1*x-a1*y+z2;
            z2=b0*x-a2*y;
            return y;
        }
    } highpass, lowpass;
public:
    void prepare(double rate) {
        highpass.prepare(rate,800,true);
        lowpass.prepare(rate,2900,false);
    }
    void reset() { highpass.z1=highpass.z2=lowpass.z1=lowpass.z2=0; }
    float process(float vocoded,float mic) {
        return vocoded+lowpass.process(highpass.process(1.7f*vocoded+1.1f*mic));
    }
};

class BuilderVoice {
    ClearVoice voice;
    ChantPresence presence;
    ClearChord chord;
    SyllableLoop syllable;
    std::unique_ptr<float[]> delay;
    size_t capacity=0, written=0, cursor=0;
    double rate=0, next=-1;
    const BuilderScore *source=nullptr;
    const BuilderFx *fx=nullptr;
    ScoredVst tal{VstKind::Tal};
    int saw=-1, pulse=-1, chorus=-1, release=-1, esser=-1;
    ClearChord::Oscillator solo{};
    float soloPitch=-1, talkBoxSlide=0;
    ClearVoice::Filter horn;
    float hornB=0, hornA1=0, hornA2=0;
    const BuilderScore::Frame *held=nullptr;

    struct Tone {
        float low=0, mid=0;
        float apply(float x,float bass,float air,float lowCoef,float highCoef) {
            low+=lowCoef*(x-low); mid+=highCoef*(x-mid);
            return x+bass*low+air*(x-mid);
        }
    } midTone, sideTone;
    float bassGain=0, airGain=0, lowCoef=0, highCoef=0;
    void select(const BuilderFx *chunk) {
        fx=chunk; syllable.reset(); presence.reset(); horn={}; written=0; held=nullptr; soloPitch=-1;
        if (!fx) return;
        const auto &sound=fx->sound;
        bassGain=std::pow(10.f,sound.bassDb/20)-1;
        airGain=std::pow(10.f,sound.airDb/20)-1;
        midTone={}; sideTone={};
        voice.prepare(rate,sound.bands,sound.low,sound.high,sound.through);
        voice.formants(sound.formant);
        voice.attack=1-std::exp(-1000/(sound.attack*rate));
        const double ms=fx->sustain>0 ? 1000*fx->sustain : sound.release;
        voice.release=1-std::exp(-1000/(ms*rate));
        if (sound.engine==BuilderEngine::Tal) {
            tal.setParameter(saw,sound.saw); tal.setParameter(pulse,sound.pulse);
            tal.setParameter(chorus,sound.chorus); tal.setParameter(esser,sound.consonants);
            tal.setParameter(release,std::clamp(float(ms/500),0.f,1.f));
        }
    }
public:
    bool prepareTal() {
        if (tal.ready()) return true;
        tal.prepare(rate);
        if (!tal.ready()) return false;
        saw=tal.parameterIndex("sawvolume"); pulse=tal.parameterIndex("pulsevolume");
        chorus=tal.parameterIndex("chorus"); esser=tal.parameterIndex("esserintensity");
        release=tal.parameterIndex("enveloperelease");
        tal.setParameter(tal.parameterIndex("inputmode"),0);
        tal.setParameter(tal.parameterIndex("polymode"),1);
        return true;
    }
    void prepare(double hz) {
        lowCoef=1-std::exp(-6.2831853f*700/hz);
        highCoef=1-std::exp(-6.2831853f*2200/hz);
        // Broad driver resonance ahead of the mic output, shared by all mouth shapes.
        const double angle=6.2831853*1050/hz, alpha=std::sin(angle)/(2*.95);
        hornB=alpha/(1+alpha); hornA1=-2*std::cos(angle)/(1+alpha); hornA2=(1-alpha)/(1+alpha);
        rate=hz; talkBoxSlide=1-std::exp(-1/(.016*hz));
        capacity=size_t(48*hz)+2;
        delay.reset(new float[capacity]);
        voice.prepare(hz); chord.prepare(hz); syllable.prepare(hz); presence.prepare(hz); source=nullptr;
    }
    void reset() { source=nullptr; }
    template<class Harmony>
    void process(const BuilderScore &score,float *signal,float *side,float *monitor,unsigned n,
                 double time,double speed,double beatSeconds,float clarity,bool stopped,unsigned lane,
                 bool monitorOnly,Harmony harmonize) {
        if (stopped) {
            if (!monitorOnly) std::fill_n(signal,n,0.f);
            if (monitor) std::fill_n(monitor,n,0.f);
            reset(); return;
        }
        bool discontinuity=source!=&score || std::abs(time-next)>.001;
        auto &osc=score.oscillators[lane];
        if (discontinuity) {
            voice.reset(); chord.reset(); std::fill(osc.begin(),osc.end(),ClearChord::Oscillator{});
            cursor=written=0; fx=nullptr; held=nullptr; solo={}; soloPitch=-1; source=&score;
        }
        const double step=speed/rate;
        auto frame=std::upper_bound(score.frames.begin(),score.frames.end(),time,
                                    [](double t,const auto &f){return t<f.at;});
        auto effect=std::upper_bound(score.effects.begin(),score.effects.end(),time,
                                     [](double t,const auto &f){return t<f.start;});
        std::array<float,ScoredVst::blockSize> carrier{}, wet{};
        std::array<bool,ScoredVst::blockSize> sounding{};
        for (unsigned begin=0;begin<n;) {
            const double first=time+begin*step;
            while (effect!=score.effects.end() && effect->start<=first) ++effect;
            const auto *chunk=effect==score.effects.begin()?nullptr:&*std::prev(effect);
            if (chunk && first>=chunk->end) chunk=nullptr;
            const double boundary=chunk ? chunk->end : effect!=score.effects.end() ? effect->start : INFINITY;
            unsigned end=begin+1;
            while (end<n && time+end*step<boundary) ++end;
            bool changed=chunk!=fx || discontinuity;
            if (changed) select(chunk);
            discontinuity=false;
            const BuilderSound sound=fx ? fx->sound : BuilderSound{};
            auto engine=sound.engine;
            for (unsigned i=begin;i<end;++i) {
                const double at=time+i*step;
                while (frame!=score.frames.end() && frame->at<=at) ++frame;
                auto f=frame==score.frames.begin()?nullptr:&*std::prev(frame);
                if (f && !f->notes.empty()) held=f;
                if ((engine==BuilderEngine::Hold || engine==BuilderEngine::ArticulatedHold) && (!f || f->notes.empty())) {
                    if (!held && f) {
                        auto prior=frame;
                        while (prior!=score.frames.begin() && std::prev(prior)->at>=fx->start) {
                            if (!(--prior)->notes.empty()) { held=&*prior; break; }
                        }
                    }
                    f=held;
                }
                float sum=0, top=-1;
                const BuilderNote *lead=nullptr;
                std::bitset<128> keys;
                if (fx && f) {
                    for (auto idx:f->notes) {
                        const auto &note=score.notes[idx];
                        const float glide=note.glide>0 ? std::clamp((at-note.start)/note.glide,0.,1.) : 1;
                        const float pitch=note.from+(note.key-note.from)*glide;
                        if (pitch>top) { top=pitch; lead=&note; }
                        keys.set(note.key);
                        sum+=chord.builderTone(osc[note.slot],pitch,sound.brightness,sound.unison)*note.level;
                    }
                    sum*=.65f/std::sqrt(float(std::max(size_t(1),f->notes.size())));
                }
                if (engine==BuilderEngine::TalkBox) {
                    if (lead) {
                        // Let a written bend reach its destination on time. A fresh
                        // mouth attack starts at pitch; adjacent keys connect smoothly.
                        if (soloPitch<0 || lead->glide>0) soloPitch=top;
                        else soloPitch+=talkBoxSlide*(top-soloPitch);
                        const double age=(at-lead->start)/std::max(speed,.01);
                        const double held=std::max(0.,age-.28);
                        const float vibrato=.35f*std::min(1.,held/.44)*std::sin(6.2831853*4.9*held);
                        sum=.65f*chord.soloSaw(solo,soloPitch+vibrato);
                    } else soloPitch=-1;
                } else if (top>=0 && engine==BuilderEngine::Fixed) {
                    sum=.65f*chord.builderTone(solo,49.32f,sound.brightness);
                }
                carrier[i]=sum; sounding[i]=top>=0;
                if (monitor) monitor[i]=sum;
                if (monitorOnly) continue;
                if (engine==BuilderEngine::SyllableLoop) {
                    wet[i]=syllable.process(signal[i],rate,beatSeconds);
                    sounding[i]=true;
                } else if (engine==BuilderEngine::Tal) tal.notes(keys,i-begin);
                else if (engine!=BuilderEngine::Tunelet && engine!=BuilderEngine::Chorale) {
                    const float detail=std::clamp(sound.consonants+(clarity-.5f),0.f,1.f);
                    wet[i]=voice.process(signal[i],sum,true,1.f,detail);
                }
            }
            if (!monitorOnly) {
                if (engine==BuilderEngine::Tal) {
                    tal.render(signal+begin,carrier.data()+begin,wet.data()+begin,end-begin,side+begin);
                } else if (engine==BuilderEngine::Tunelet || engine==BuilderEngine::Chorale) {
                    std::copy(signal+begin,signal+end,wet.begin()+begin);
                    harmonize(wet.data()+begin,side+begin,end-begin,first,engine,changed);
                }
                for (unsigned i=begin;i<end;++i) {
                    if (fx && (bassGain!=0 || airGain!=0)) {
                        wet[i]=midTone.apply(wet[i],bassGain,airGain,lowCoef,highCoef);
                        side[i]=sideTone.apply(side[i],bassGain,airGain,lowCoef,highCoef);
                    }
                    if (engine==BuilderEngine::ArticulatedHold) wet[i]=presence.process(wet[i],signal[i]);
                    if (engine==BuilderEngine::TalkBox) wet[i]+=horn.run(wet[i],hornB,hornA1,hornA2);
                    if (!sounding[i]) { wet[i]=0; side[i]=0; }
                    if (fx && fx->beats>0 && fx->decay>0 && time+i*step<fx->reset) {
                        auto back=size_t(std::clamp(std::round(fx->beats*beatSeconds*rate),1.,double(capacity-1)));
                        if (written>=back) wet[i]+=fx->decay*delay[(cursor+capacity-back)%capacity];
                        delay[cursor]=std::clamp(wet[i],-1.f,1.f);
                        cursor=(cursor+1)%capacity;
                        written=std::min(capacity,written+1);
                    }
                    signal[i]=std::clamp(wet[i],-1.f,1.f);
                }
            }
            begin=end;
        }
        next=time+n*step;
    }
};
