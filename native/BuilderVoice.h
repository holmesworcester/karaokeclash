#pragma once
#include "ClearVoice.h"
#include "ChantTimbres.h"
#include "SyllableLoop.h"
#include "ScoredVst.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <memory>
#include <vector>

// Immutable event lists live on the saved version's score. Each physical mic
// owns its oscillator phases, speech envelopes and feedback samples.
struct BuilderNote {
    double start, end;
    float key, from;
    float glide, level;
    unsigned slot=0;
    std::vector<CarrierPartial> partials;
    double frequency=0;
    std::array<CarrierTimbre,3> timbres{};
};
enum class BuilderEngine { Clear, Hold, TalkBox, Fixed, Tal, Tunelet, Chorale, SyllableLoop, ArticulatedHold, VocalEnsemble, DeskClear };
inline bool usesTal(BuilderEngine e) { return e==BuilderEngine::Tal || e==BuilderEngine::VocalEnsemble; }
struct BuilderSound {
    BuilderEngine engine=BuilderEngine::DeskClear;
    unsigned bands=24;
    float low=80, high=8400, formant=0, attack=5, release=40, consonants=.5f;
    float brightness=.75f, unison=0, through=0, saw=.8f, pulse=.3f, chorus=0;
    float bassDb=0, airDb=0;
    int carrierProfile() const {
        if (engine==BuilderEngine::ArticulatedHold) return 0;
        if (engine==BuilderEngine::Hold && bands==20) return 1;
        if (engine==BuilderEngine::Hold && bands==8) return 2;
        return -1;
    }
    BuilderSound() = default;
    explicit BuilderSound(const double *p):
        engine(BuilderEngine(int(p[0]))), bands(unsigned(p[1])), low(p[2]), high(p[3]),
        formant(p[4]), attack(p[5]), release(p[6]), consonants(p[7]), brightness(p[8]),
        unison(p[9]), through(p[10]), saw(p[11]), pulse(p[12]), chorus(p[13]), bassDb(p[14]), airDb(p[15]) {}
};
// `rests` leaves the written rests of a part open, even for a sound that holds its chords through them.
struct BuilderFx { double start, end, reset, beats, decay; bool rests; BuilderSound sound; };
struct BuilderScore {
    struct Frame { double at; std::vector<unsigned> notes; bool shaped=false; unsigned profiles=0; };
    struct GainPoint { double at; float gain; };
    using Envelope = std::vector<GainPoint>;
    Envelope envelope;

    // Read the pane's recording clock on every block, including seeks and loop wraps.
    static void shape(const Envelope &envelope, float *mid, float *side, unsigned n, double at, double step) {
        if (envelope.empty() || at >= envelope.back().at) return;
        auto next = std::upper_bound(envelope.begin(), envelope.end(), at,
            [](double t, const GainPoint &p) { return t < p.at; });
        for (unsigned i = 0; i < n; ++i, at += step) {
            while (next != envelope.end() && at >= next->at) ++next;
            if (next == envelope.end()) break;
            float gain = next->gain;
            if (next != envelope.begin()) {
                const auto &prev = *std::prev(next);
                gain = prev.gain + (gain - prev.gain) * float((at - prev.at) / (next->at - prev.at));
            }
            mid[i] *= gain;
            side[i] *= gain;
        }
    }
    std::vector<BuilderNote> notes;
    std::vector<BuilderFx> effects;
    std::vector<Frame> frames;
    // Preallocate independent oscillator state for each live mic. A score can also
    // be routed onto a second mic. Only the audio callback writes these states.
    mutable std::array<std::vector<ClearChord::Oscillator>,4> oscillators;
    struct Phase { const BuilderNote *note=nullptr; double cycles=0; };
    mutable std::array<std::vector<Phase>,4> phases;
    bool needsTal=false, needsChorale=false, shapedCarrier=false;
    void compile() {
        for (const auto &fx:effects) {
            needsTal|=usesTal(fx.sound.engine);
            needsChorale|=fx.sound.engine==BuilderEngine::Chorale;
        }
        struct Edge { double at; unsigned note; bool on; };
        std::vector<Edge> edges;
        std::array<unsigned,128> occurrences{};
        for (unsigned i=0; i<notes.size(); ++i) {
            using namespace chant_timbres;
            auto &note=notes[i];
            int pitch=int(std::round(note.key));
            if (pitch>=0 && pitch<128 && std::abs(pitch-note.key)<.01f) {
                unsigned occurrence=occurrences[pitch]++;
                note.timbres={lookup(keys0,variations0,pitch,occurrence),lookup(keys1,variations1,pitch,occurrence),
                              lookup(keys2,variations2,pitch,occurrence)};
                shapedCarrier|=note.timbres[0].count!=0;
            }
            notes[i].frequency=440*std::exp2((notes[i].key-69)/12.);
            shapedCarrier|=!notes[i].partials.empty();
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
            const bool shaped=std::any_of(active.begin(),active.end(),[&](unsigned k){return !notes[k].partials.empty();});
            unsigned profiles=active.empty() ? 0 : 7;
            uint64_t voicing=0;
            for (auto idx:active) {
                const int pitch=int(std::lround(notes[idx].key));
                if (pitch>=24 && pitch<88) voicing |= uint64_t(1)<<(pitch-24);
                for (unsigned j=0;j<3;++j)
                    if (!notes[idx].timbres[j].count) profiles &= ~(1u<<j);
            }
            if (!chant_timbres::calibratedChord(voicing)) profiles=0;
            frames.push_back({at,active,shaped,profiles});
        }
        for (auto &mic:oscillators) mic.resize(slots);
        if (shapedCarrier) for (auto &mic:phases) mic.resize(slots);
        std::sort(effects.begin(),effects.end(),[](auto a,auto b) { return a.start<b.start; });
    }
};

struct VoiceBiquad {
    float b0=0, b1=0, b2=0, a1=0, a2=0, z1=0, z2=0;
    void prepare(double rate,double hz,bool highpass) {
        const double k=std::tan(3.141592653589793*hz/rate);
        const double norm=1/(1+std::sqrt(2.)*k+k*k);
        b0=(highpass?1:k*k)*norm;
        b1=(highpass?-2:2)*b0; b2=b0;
        a1=2*(k*k-1)*norm;
        a2=(1-std::sqrt(2.)*k+k*k)*norm;
    }
    void bandpass(double rate,float hz,float q) {
        const double angle=6.283185307*hz/rate, alpha=std::sin(angle)/(2*q);
        b0=alpha/(1+alpha); b1=0; b2=-b0;
        a1=-2*std::cos(angle)/(1+alpha); a2=(1-alpha)/(1+alpha);
    }
    float process(float x) {
        const float y=b0*x+z1;
        z1=b1*x-a1*y+z2;
        z2=b2*x-a2*y;
        return y;
    }
};

// The VP-style word sound has a pitched singer underneath its chord.
// A low-pass modulator keeps the consonant from opening every upper carrier band.
struct VocalEnsemble {
    VoiceBiquad modulator, body, body2, consonant, lowMid, vowel, upperVowel, presence, soloBody;
    float soloBlend=0, blendStep=0;
    void prepare(double hz) {
        blendStep=1-std::exp(-1/(.008*hz));
        modulator.prepare(hz,1800,false);
        body.prepare(hz,275,false); body2.prepare(hz,275,false);
        consonant.bandpass(hz,2980,1.15);
        presence.bandpass(hz,1020,1.5); soloBody.bandpass(hz,425,1.8);
        lowMid.bandpass(hz,520,2.2); vowel.bandpass(hz,635,2.9); upperVowel.bandpass(hz,840,2.2);
    }
    void reset() {
        soloBlend=0;
        for (auto filter:{&modulator,&body,&body2,&consonant,&lowMid,&vowel,&upperVowel,&presence,&soloBody})
            filter->z1=filter->z2=0;
    }
    float articulation(float mic,float solo) {
        return 1.51f*body2.process(body.process(mic))+.93f*consonant.process(mic)
               -1.45f*solo*soloBody.process(mic);
    }
    float mix(float chord,float mouth,float solo) {
        const float words=.19f*(1.41f*chord+3.f*vowel.process(chord)+3.f*upperVowel.process(chord)
                     +.45f*lowMid.process(chord)+mouth);
        return words+2.1f*(1-solo)*presence.process(words);
    }
};

// Per-mic filters for the recorded voice and the consonants mixed over the synth.
class SpeechShaping {
    VoiceBiquad highpass, lowpass, articulation, detailLowpass, sibilants;
    VoiceBiquad air1, air2, vowelBody, vowelUpper, vowelSense;
    float vowelPower=0, upperPower=0;
    float airFullPower=0, airNoisePower=0;
    VoiceBiquad robotLow, micHigh, micLowpass, combHigh, combLow, hissHigh, hissLow;
    std::vector<float> comb;
    unsigned combWrite=0;
    float speechPeriod=0, speechPower=0, powerStep=0;
    float micLow=0, detector=0, micPole=0, gainAttack=0, gainRelease=0;
public:
    void prepare(double rate) {
        micPole=1-std::exp(-6.2831853f*1800/rate);
        gainAttack=1-std::exp(-1/(.003*rate)); gainRelease=1-std::exp(-1/(.016*rate));
        sibilants.prepare(rate,3900,true);
        vowelBody.bandpass(rate,395,1); vowelUpper.bandpass(rate,840,1.55); vowelSense.bandpass(rate,840,1.9);
        air1.prepare(rate,5100,true); air2.prepare(rate,5100,true);
        robotLow.prepare(rate,420,false);
        micHigh.prepare(rate,95,true); micLowpass.prepare(rate,7900,false);
        combHigh.prepare(rate,500,true); combLow.prepare(rate,5200,false);
        hissHigh.prepare(rate,3300,true); hissLow.prepare(rate,7200,false);
        speechPeriod=rate/(440*std::exp2((33.71-69)/12.0));
        comb.resize(size_t(std::ceil(2*speechPeriod))+2);
        powerStep=1-std::exp(-1/(.02083*rate));
        highpass.prepare(rate,800,true);
        lowpass.prepare(rate,2900,false);
        // Keep the singer's articulation in the 1.7–2.8 kHz region without
        // pushing the much higher hiss above the exposed record's consonants.
        articulation.prepare(rate,1700,true);
        detailLowpass.prepare(rate,2800,false);
    }
    void reset() {
        micLow=detector=0;
        sibilants.z1=sibilants.z2=0;
        airFullPower=airNoisePower=vowelPower=upperPower=0;
        for (auto *f:{&air1,&air2,&vowelBody,&vowelUpper,&vowelSense,&robotLow,&micHigh,&micLowpass,&combHigh,&combLow,&hissHigh,&hissLow}) f->z1=f->z2=0;
        combWrite=0; speechPower=0; std::fill(comb.begin(),comb.end(),0.f);
        highpass.z1=highpass.z2=lowpass.z1=lowpass.z2=0;
        articulation.z1=articulation.z2=detailLowpass.z1=detailLowpass.z2=0;
    }
    float levelChant(float mic) {
        micLow+=micPole*(mic-micLow);
        const float tilted=micLow+.60f*(mic-micLow);
        const float peak=std::abs(tilted);
        detector+=(peak>detector ? gainAttack : gainRelease)*(peak-detector);
        const float gain=.033f/std::max(.033f,detector);
        return 2.f*tilted*std::sqrt(gain*std::sqrt(gain));
    }
    float breath(float mic) { return sibilants.process(mic); }
    float smoothVowel(float mic) {
        const float body=vowelBody.process(mic), upper=vowelUpper.process(mic);
        const float resonant=vowelSense.process(upper);
        vowelPower+=powerStep*(body*body-vowelPower);
        upperPower+=powerStep*(resonant*resonant-upperPower);
        const float ratio=std::sqrt(upperPower/(vowelPower+.0000001f));
        const float bright=std::clamp((ratio-.23f)/.5f,0.f,1.f);
        const float hollow=std::clamp((.32f-ratio)/.16f,0.f,1.f);
        // Soften a strong second harmonic. On nearly sinusoidal vowels a
        // bounded third harmonic keeps each shifted voice audible above its root.
        const float third=body*std::clamp(body*body/(vowelPower+.00007f)-1.5f,-2.f,2.f);
        return mic-.42f*bright*upper+.48f*hollow*third;
    }
    float harmonyAir(float mic) {
        const float high=air2.process(air1.process(mic));
        airFullPower+=powerStep*(mic*mic-airFullPower);
        airNoisePower+=powerStep*(high*high-airNoisePower);
        const float fraction=std::sqrt(airNoisePower/(.000001f+airFullPower));
        const float unvoiced=std::clamp((fraction-.20f)/.40f,0.f,1.f);
        return .34f*breath(mic)+(.49f+1.65f*unvoiced)*high;
    }
    float levelSpeech(float mic) {
        const float x=micLowpass.process(micHigh.process(mic));
        speechPower+=powerStep*(x*x-speechPower);
        return x*std::min(2.f,std::pow(.065f/std::sqrt(std::max(.000081f,speechPower)),.6f));
    }
    float robotSpeech(float mic,float vocoded) {
        // Delayed copies one carrier period apart reinforce the fixed-pitch harmonics.
        // The short, separately filtered sibilants keep the leading consonants distinct.
        const float body=combLow.process(combHigh.process(mic));
        comb[combWrite]=body;
        const auto past=[&](float offset) {
            const unsigned n=unsigned(offset);
            const unsigned a=(combWrite+comb.size()-n)%comb.size();
            const unsigned b=a ? a-1 : comb.size()-1;
            return comb[a]+(offset-n)*(comb[b]-comb[a]);
        };
        const float hiss=hissLow.process(hissHigh.process(mic));
        airFullPower+=powerStep*(mic*mic-airFullPower);
        airNoisePower+=powerStep*(hiss*hiss-airNoisePower);
        const float hissFraction=std::sqrt(airNoisePower/(.000001f+airFullPower));
        const float second=.70f*std::clamp((.30f-hissFraction)/.22f,0.f,1.f);
        const float shaped=body+.80f*past(speechPeriod)+second*past(2*speechPeriod);
        combWrite=(combWrite+1)%comb.size();
        const float words=1.70f*shaped/std::sqrt(1.64f+second*second)+.56f*hiss;
        return .115f*vocoded+.085f*robotLow.process(vocoded)+.45f*words;
    }
    float speechDetail(float mic) { return detailLowpass.process(articulation.process(mic)); }
    float process(float vocoded,float mic) {
        return vocoded+lowpass.process(highpass.process(1.7f*vocoded+1.1f*mic));
    }
};

class BuilderVoice {
    ClearVoice voice;
    float deskWet=1.f;
    SpeechShaping presence;
    VocalEnsemble ensemble;
    ClearChord chord;
    SyllableLoop syllable;
    std::unique_ptr<float[]> delay;
    size_t capacity=0, written=0, cursor=0;
    double rate=0, next=-1;
    const BuilderScore *source=nullptr;
    const BuilderFx *fx=nullptr;
    ScoredVst tal{VstKind::Tal};
    int saw=-1, pulse=-1, chorus=-1, release=-1, esser=-1;
    bool talAttempted=false;
    std::atomic<bool> talReadyFlag{false};
    ClearChord::Oscillator solo{};
    float soloPitch=-1, talkBoxSlide=0;
    ClearVoice::Filter horn, harmonyBody, harmonySide;
    float bodyB=0, bodyA1=0, bodyA2=0;
    float hornB=0, hornA1=0, hornA2=0, mouthPole=0, mouthLow=0, mouthLow2=0;
    const BuilderScore::Frame *held=nullptr;
    float breath=1; // Closed in an open rest.

    struct Tone {
        float low=0, mid=0;
        float apply(float x,float bass,float air,float lowCoef,float highCoef) {
            low+=lowCoef*(x-low); mid+=highCoef*(x-mid);
            return x+bass*low+air*(x-mid);
        }
    } midTone, sideTone;
    static constexpr unsigned tableSize=2048;
    std::array<float,tableSize+1> sineTable{};
    float tableAt(unsigned index,float fraction) const {
        const unsigned i=index&(tableSize-1);
        return sineTable[i]+fraction*(sineTable[i+1]-sineTable[i]);
    }
    float partialReturn(const BuilderScore &score,const BuilderScore::Frame &f,unsigned lane,double at,double speed,int profile,float *monitor) {
        float sum=0, raw=0, norm=0;
        for (auto index:f.notes) {
            const auto &note=score.notes[index];
            CarrierTimbre timbre{note.partials.data(),unsigned(note.partials.size())};
            if (!f.shaped && profile>=0) timbre=note.timbres[profile];
            if (!timbre.count) continue;
            auto &phase=score.phases[lane][note.slot];
            if (phase.note!=&note) {
                phase.note=&note;
                phase.cycles=(at-note.start)*note.frequency/std::max(.01,speed);
                phase.cycles-=std::floor(phase.cycles);
            }
            double hz=note.frequency;
            if (note.glide>0 && at<note.start+note.glide) {
                const double glide=std::clamp((at-note.start)/note.glide,0.,1.);
                hz=440*std::exp2((note.from+(note.key-note.from)*glide-69)/12.);
            }
            unsigned lastHarmonic=0;
            float sine=0, cosine=0;
            for (unsigned j=0;j<timbre.count;++j) {
                const auto &part=timbre.data[j];
                if (part.harmonic*hz>=.46*rate) continue;
                const auto band=std::min(part.band,voice.activeBands-1);
                const auto &filter=voice.bank[band];
                const float env=voice.bank[filter.lower].envelope
                    +filter.fraction*(voice.bank[filter.upper].envelope-voice.bank[filter.lower].envelope);
                if (part.harmonic!=lastHarmonic) {
                    const double pos=phase.cycles*part.harmonic*tableSize;
                    const unsigned index=unsigned(pos);
                    const float fraction=float(pos-index);
                    sine=tableAt(index,fraction);
                    cosine=tableAt(index+tableSize/4,fraction);
                    lastHarmonic=part.harmonic;
                }
                const float tone=note.level*(part.cosine*cosine+part.sine*sine);
                sum+=env*tone;
                if (monitor) { raw+=tone; norm+=note.level*(std::abs(part.cosine)+std::abs(part.sine)); }
            }
            phase.cycles+=hz/rate; phase.cycles-=std::floor(phase.cycles);
        }
        if (monitor) *monitor=.65f*raw/std::max(1.f,norm);
        return sum;
    }

    float bassGain=0, airGain=0, lowCoef=0, highCoef=0;
    void select(const BuilderFx *chunk,const BuilderSound *patch) {
        fx=chunk; breath=1; syllable.reset(); presence.reset(); ensemble.reset(); horn={}; harmonyBody={}; harmonySide={}; mouthLow=mouthLow2=0; written=0; held=nullptr; soloPitch=-1;
        if (!fx) return;
        const auto &sound=patch ? *patch : fx->sound;
        bassGain=std::pow(10.f,sound.bassDb/20)-1;
        airGain=std::pow(10.f,sound.airDb/20)-1;
        midTone={}; sideTone={};
        // DeskClear has a separate dry/wet dial. Never pass its source
        // consonants directly through the synth when fully wet.
        voice.prepare(rate,sound.bands,sound.low,sound.high,
                      sound.engine==BuilderEngine::DeskClear ? 0.f : sound.through);
        voice.formants(sound.formant);
        voice.attack=1-std::exp(-1000/(sound.attack*rate));
        const double ms=sound.release;
        voice.release=ms<=0 ? 1.f : -std::expm1(-1000/(ms*rate));
        if (usesTal(sound.engine) && talReadyFlag.load(std::memory_order_acquire)) {
            tal.setParameter(saw,sound.saw); tal.setParameter(pulse,sound.pulse);
            tal.setParameter(chorus,sound.chorus); tal.setParameter(esser,sound.consonants);
            tal.setParameter(release,std::clamp(float(ms/500),0.f,1.f));
        }
    }
public:
    bool prepareTal() {
        if (talAttempted) return talReadyFlag.load(std::memory_order_acquire);
        talAttempted=true;
        tal.prepare(rate);
        if (!tal.ready()) return false;
        saw=tal.parameterIndex("sawvolume"); pulse=tal.parameterIndex("pulsevolume");
        chorus=tal.parameterIndex("chorus"); esser=tal.parameterIndex("esserintensity");
        release=tal.parameterIndex("enveloperelease");
        tal.setParameter(tal.parameterIndex("inputmode"),0);
        tal.setParameter(tal.parameterIndex("polymode"),1);
        // Leave headroom for four simultaneous notes and for the EQ after TAL.
        tal.setParameter(tal.parameterIndex("volume"),.16f);
        talReadyFlag.store(true, std::memory_order_release);
        return true;
    }
    void prepare(double hz) {
        for (unsigned i=0;i<=tableSize;++i) sineTable[i]=std::sin(6.283185307179586*i/tableSize);
        lowCoef=1-std::exp(-6.2831853f*700/hz);
        highCoef=1-std::exp(-6.2831853f*2200/hz);
        // Body resonance on the harmonized vocal.
        const double bodyAngle=6.2831853*390/hz, bodyAlpha=std::sin(bodyAngle)/(2*2.1);
        bodyB=bodyAlpha/(1+bodyAlpha); bodyA1=-2*std::cos(bodyAngle)/(1+bodyAlpha);
        bodyA2=(1-bodyAlpha)/(1+bodyAlpha);
        // Driver response shared by the talk box mouth shapes.
        mouthPole=1-std::exp(-6.2831853*2050/hz);
        const double angle=6.2831853*1150/hz, alpha=std::sin(angle)/(2*.95);
        hornB=alpha/(1+alpha); hornA1=-2*std::cos(angle)/(1+alpha); hornA2=(1-alpha)/(1+alpha);
        rate=hz; talkBoxSlide=1-std::exp(-1/(.016*hz));
        capacity=size_t(48*hz)+2;
        delay.reset(new float[capacity]);
        voice.prepare(hz); chord.prepare(hz); syllable.prepare(hz); presence.prepare(hz); ensemble.prepare(hz); source=nullptr;
    }
    void reset() { source=nullptr; }
    template<class Harmony>
    void process(const BuilderScore &score,float *signal,float *side,float *monitor,unsigned n,
                 double time,double speed,double beatSeconds,float clarity,float releaseStep,bool stopped,unsigned lane,
                 bool monitorOnly,const BuilderSound *patch,const float *normalized,float targetWet,Harmony harmonize) {
        if (stopped) {
            if (!monitorOnly) std::fill_n(signal,n,0.f);
            if (monitor) std::fill_n(monitor,n,0.f);
            reset(); return;
        }
        bool discontinuity=source!=&score || std::abs(time-next)>.001;
        auto &osc=score.oscillators[lane];
        if (discontinuity) {
            deskWet=targetWet;
            voice.reset(); chord.reset(); std::fill(osc.begin(),osc.end(),ClearChord::Oscillator{});
            cursor=written=0; fx=nullptr; held=nullptr; solo={}; soloPitch=-1; source=&score;
        }
        const double step=speed/rate;
        const double talLead=.012*speed;
        auto frame=std::upper_bound(score.frames.begin(),score.frames.end(),time,
                                    [](double t,const auto &f){return t<f.at;});
        auto talFrame=std::upper_bound(score.frames.begin(),score.frames.end(),time+talLead,
                                       [](double t,const auto &f){return t<f.at;});
        auto effect=std::upper_bound(score.effects.begin(),score.effects.end(),time,
                                     [](double t,const auto &f){return t<f.start;});
        std::array<float,ScoredVst::blockSize> carrier{}, wet{}, harmonics{}, mouth{}, ensembleSolo{};
        std::array<float,ScoredVst::blockSize> open{};
        std::array<bool,ScoredVst::blockSize> sounding{}, shaped{};
        for (unsigned begin=0;begin<n;) {
            const double first=time+begin*step;
            while (effect!=score.effects.end() && effect->start<=first) ++effect;
            const auto *chunk=effect==score.effects.begin()?nullptr:&*std::prev(effect);
            if (chunk && first>=chunk->end) chunk=nullptr;
            const double boundary=chunk ? chunk->end : effect!=score.effects.end() ? effect->start : INFINITY;
            unsigned end=begin+1;
            while (end<n && time+end*step<boundary) ++end;
            bool changed=chunk!=fx || discontinuity;
            if (changed) {
                select(chunk,patch);
                if (score.shapedCarrier) std::fill(score.phases[lane].begin(),score.phases[lane].end(),BuilderScore::Phase{});
            }
            discontinuity=false;
            const BuilderSound sound=fx ? (patch ? *patch : fx->sound) : BuilderSound{};
            auto engine=sound.engine;
            // Only the desk default follows the live envelope and mic levelling.
            // Named patches already shape their input and release independently.
            if (engine==BuilderEngine::DeskClear && normalized) {
                voice.release=releaseStep;
                std::copy(normalized+begin,normalized+end,signal+begin);
            }
            const int profile=sound.carrierProfile();
            for (unsigned i=begin;i<end;++i) {
                const double at=time+i*step;
                while (frame!=score.frames.end() && frame->at<=at) ++frame;
                auto f=frame==score.frames.begin()?nullptr:&*std::prev(frame);
                const bool rest=!f || f->notes.empty();
                if (!rest) held=f;
                breath=std::clamp(breath+(rest && fx && fx->rests ? -1/(.01f*float(rate)) : 1/(.003f*float(rate))),0.f,1.f);
                open[i]=breath;
                if ((engine==BuilderEngine::Hold || engine==BuilderEngine::ArticulatedHold) && rest) {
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
                        keys.set(std::clamp(int(std::lround(note.key)), 0, 127));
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
                } else if (engine==BuilderEngine::Fixed) {
                    // The German voice has harmonics spaced by 57.3 Hz.
                    sum=.65f*chord.speechCarrier(solo,33.71f);
                }
                carrier[i]=sum; sounding[i]=top>=0 || engine==BuilderEngine::Fixed;
                if (monitor) monitor[i]=sum;
                const bool chant=engine==BuilderEngine::ArticulatedHold || engine==BuilderEngine::Hold;
                shaped[i]=fx && chant && f && (f->shaped || (profile>=0 && (f->profiles & (1u<<profile))));
                if (monitorOnly) {
                    if (shaped[i] && monitor) partialReturn(score,*f,lane,at,speed,profile,monitor+i);
                    continue;
                }
                if (engine==BuilderEngine::SyllableLoop) {
                    wet[i]=syllable.process(signal[i],beatSeconds);
                    sounding[i]=true;
                } else if (usesTal(engine)) {
                    const double talAt=at+talLead;
                    while (talFrame!=score.frames.end() && talFrame->at<=talAt) ++talFrame;
                    auto tf=talFrame==score.frames.begin()?nullptr:&*std::prev(talFrame);
                    std::bitset<128> talKeys;
                    if (fx && tf)
                        for (auto idx:tf->notes)
                            talKeys.set(std::clamp(int(std::lround(score.notes[idx].key)), 0, 127));
                    if (engine==BuilderEngine::VocalEnsemble) {
                        ensemble.soloBlend+=ensemble.blendStep*(float(keys.count()==1)-ensemble.soloBlend);
                        ensembleSolo[i]=ensemble.soloBlend;
                        mouth[i]=ensemble.articulation(signal[i],ensembleSolo[i]);
                        signal[i]=ensemble.modulator.process(signal[i]);
                    }
                    if (talReadyFlag.load(std::memory_order_acquire)) tal.notes(talKeys,i-begin);
                }
                else if (engine!=BuilderEngine::Tunelet && engine!=BuilderEngine::Chorale) {
                    if (chant) signal[i]=presence.levelChant(signal[i]);
                    if (engine==BuilderEngine::Fixed) signal[i]=presence.levelSpeech(signal[i]);
                    const float detail=std::clamp(sound.consonants+(clarity-.5f),0.f,1.f);
                    wet[i]=voice.process(signal[i],sum,true,1.f,detail);
                    if (shaped[i])
                        harmonics[i]=partialReturn(score,*f,lane,at,speed,profile,monitor ? monitor+i : nullptr);
                }
            }
            if (!monitorOnly) {
                if (usesTal(engine)) {
                    if (talReadyFlag.load(std::memory_order_acquire))
                        tal.render(signal+begin,wet.data()+begin,end-begin,side+begin);
                    else {
                        std::fill_n(wet.data()+begin,end-begin,0.f);
                        std::fill_n(side+begin,end-begin,0.f);
                    }
                } else if (engine==BuilderEngine::Tunelet || engine==BuilderEngine::Chorale) {
                    if (engine==BuilderEngine::Chorale)
                        for (unsigned i=begin;i<end;++i) signal[i]=presence.smoothVowel(signal[i]);
                    std::copy(signal+begin,signal+end,wet.begin()+begin);
                    harmonize(wet.data()+begin,side+begin,end-begin,first,engine,changed);
                }
                for (unsigned i=begin;i<end;++i) {
                    if (fx && engine==BuilderEngine::DeskClear && normalized) {
                        // Exactly one dry path. At 100% wet the mic supplies
                        // only band envelopes, including on rests and pickups.
                        deskWet+=std::clamp(targetWet-deskWet,-.005f,.005f);
                        if (deskWet<1.f) {
                            const float synth=sounding[i] ? wet[i] : 0.f;
                            wet[i]=deskWet*synth+(1.f-deskWet)*signal[i];
                            sounding[i]=true;
                        }
                    }
                    if (fx && (bassGain!=0 || airGain!=0)) {
                        wet[i]=midTone.apply(wet[i],bassGain,airGain,lowCoef,highCoef);
                        side[i]=sideTone.apply(side[i],bassGain,airGain,lowCoef,highCoef);
                    }
                    if (engine==BuilderEngine::VocalEnsemble) {
                        wet[i]=ensemble.mix(wet[i],mouth[i],ensembleSolo[i]);
                        side[i]*=.135f;
                    }
                    if (engine==BuilderEngine::ArticulatedHold) {
                        wet[i]=presence.process(wet[i],signal[i]);
                        if (shaped[i]) wet[i]=.20f*wet[i]+harmonics[i]+1.35f*presence.speechDetail(signal[i]);
                    }
                    if (engine==BuilderEngine::Hold && shaped[i])
                        wet[i]=.36f*wet[i]+.9f*harmonics[i]+1.05f*presence.speechDetail(signal[i]);
                    if (engine==BuilderEngine::Fixed)
                        wet[i]=presence.robotSpeech(signal[i],wet[i]);
                    if (engine==BuilderEngine::TalkBox) {
                        const float vowel=wet[i]+2.1f*horn.run(wet[i],hornB,hornA1,hornA2);
                        mouthLow+=mouthPole*(vowel-mouthLow);
                        mouthLow2+=mouthPole*(mouthLow-mouthLow2);
                        wet[i]=.22f*vowel+.78f*mouthLow2;
                    }
                    if (engine==BuilderEngine::Chorale) {
                        // Keep the chord in tune and bring the singer’s consonants into the center.
                        const float lead=.72f*wet[i]+.36f*presence.speechDetail(signal[i]);
                        wet[i]=.105f*(lead+7.f*harmonyBody.run(lead,bodyB,bodyA1,bodyA2));
                        side[i]=.084f*(side[i]+7.f*harmonySide.run(side[i],bodyB,bodyA1,bodyA2));
                    }
                    if (engine==BuilderEngine::Tal && sound.through>0)
                        wet[i]+=sound.through*presence.breath(signal[i]);
                    if (engine==BuilderEngine::Chorale) wet[i]+=sound.through*presence.harmonyAir(signal[i]);
                    wet[i]*=open[i]; side[i]*=open[i];
                    if (!sounding[i]) { wet[i]=0; side[i]=0; }
                    if (fx && fx->beats>0 && fx->decay>0 && time+i*step<fx->reset && std::isfinite(fx->beats*beatSeconds*rate)) {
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
