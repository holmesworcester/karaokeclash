#pragma once
#include "ClearVoice.h"
#include "LiveDynamics.h"
#include "ChordTune.h"
#include "CarrierStereo.h"
#include "ScoredVst.h"
#include <atomic>
#include "Score.h"
#include "VocalBass.h"
#include "TalkBox.h"
#include "RealInstrumentVocoder.h"

constexpr int vocoderHold = -1, talVocoder = -3, pluginVoice = -7, talkBox = -8, realVocoder = -9;
inline bool isVocoder(int voice) { return voice == 1 || voice == vocoderHold || voice == talVocoder; }
constexpr int firstVoicePreset = -100, voicePresetSlots = 32;
inline bool namedVoice(int voice) { return voice<=firstVoicePreset && voice>firstVoicePreset-voicePresetSlots; }
inline bool fullyWet(int voice) { return tunesChord(voice) || voice == talVocoder || voice == talkBox || namedVoice(voice); }
inline bool usesCarrier(int voice) { return voice == 1 || voice == vocoderHold || voice == pluginVoice || fullyWet(voice); }

class ScoredVoiceEffect {
    ScoredVst tal{VstKind::Tal};
    ChordTune harmony;
    CarrierStereo talStereo;
    int lastMode=0;
    unsigned quietFrames=0, quietHold=0;
    Pitches ringing;
    BuilderVoice builder;
    ClearVoice vocoder;
    LiveDynamics modulator;
    DynamicsControls inputLevel;
    VoiceBiquad talModHighpass[2];
    VocalBass bass;
    TalkBox talk;
    RealInstrumentVocoder realVoc;
    size_t dipIndex=0;
    ClearChord chord;
    const Pitches *previous=nullptr;
    const Score *lastScore=nullptr;
    bool previewing=false;
    size_t riffIndex=0, leadIndex=0, bassIndex=0, talRiffIndex=0, talLeadIndex=0;
    int previousRiff=-1, previousRegister=0;
    float leadLevel=.7f;
    double rate=0, nextTime=0;
    float gate=0, talNoteGate=0, mix=1.f, clarity=.5f, harmonics=.55f, lastAttack=5, lastRelease=40, lastFormant=0;
public:
    static constexpr double talDelay=.012;
    std::atomic<ScoredVst *> instrument{nullptr};
    struct {
        Dial<float> hiss{0}, treble{0}, smooth{1}, wide{1}, dips{1}, scoop{0};
    } talkDials;
    RealVocoderDials realDials;
    std::atomic<float> tailMs{2.f};
    Dial<bool> holdNotes{false};
    RubberChordSound chordSound;
    Dial<float> stereoWidth{1.f};
    float width=1.f;
    Dial<int> synthRegister{0}, harmonyRegister{-3}; // Earlier clients shared the carrier register.
    Dial<float> glideMs{100}, targetLead{.7f};
    Dial<float> targetMix{1.f}, targetClarity{.5f}, attackMs{5}, releaseMs{40}, formant{0}, targetHarmonics{.55f};
private:
    void updateEnvelope() {
        float semitones=formant.load();
        if (semitones!=lastFormant) {
            vocoder.formants(semitones); lastFormant=semitones;
        }
        const float attack=attackMs.load(), release=releaseMs.load();
        if (attack!=lastAttack || release!=lastRelease) {
            vocoder.attack=1-std::exp(-1000/(attack*rate));
            vocoder.release=release<=0 ? 1.f : -std::expm1(-1000/(release*rate));
            lastAttack=attack; lastRelease=release;
        }
    }
    // limitVoice bends every sample over .8 on its own, so a synth that arrives hotter than that is
    // overdriven before the compressor or the fader can turn it down.
    std::atomic<unsigned> voiced{0}, bent{0};
    std::atomic<float> hottest{0};
    void meter(const float *x, unsigned n) {
        unsigned sounding=0, over=0;
        float peak=0;
        for (unsigned i=0;i<n;++i) {
            const float size=std::abs(x[i]);
            sounding+=size>.01f; over+=size>.8f; peak=std::max(peak,size);
        }
        voiced.fetch_add(sounding,std::memory_order_relaxed);
        bent.fetch_add(over,std::memory_order_relaxed);
        if (peak>hottest.load(std::memory_order_relaxed)) hottest.store(peak,std::memory_order_relaxed);
    }
public:
    // Share of sounding samples that were bent, and the highest peak, since the last call.
    void readMeter(float &share, float &peak) {
        const unsigned total=voiced.exchange(0), over=bent.exchange(0);
        share=total ? float(over)/total : 0.f;
        peak=hottest.exchange(0);
    }
    ScoredVst &talPlugin() { return tal; }
    bool prepareBuilderPlugin(bool vstHarmony) {
        if (!vstHarmony) return builder.prepareTal();
        prepareChorale();
        return choraleReady();
    }
    void prepareChorale() { harmony.prepareChorale(unsigned(rate)); }
    bool choraleReady() const { return harmony.choraleReady(); }
    bool talReady() const { return tal.ready(); }

    void prepare(double hz) {
        builder.prepare(hz);
        // Level the singer independently of the optional post-effect compressor.
        inputLevel.ratio=20;
        inputLevel.attackMs=5;
        inputLevel.releaseMs=150;
        inputLevel.maxLiftDB=22;
        rate=hz; quietHold=unsigned(.012*hz); lastScore=nullptr; previous=nullptr; gate=0; talNoteGate=0;
        lastAttack=lastRelease=-1;
        for (auto &hp : talModHighpass) {
            hp.prepare(hz, 120, true);
            hp.z1 = hp.z2 = 0;
        }
        vocoder.prepare(hz); chord.prepare(hz); tal.prepare(hz); harmony.prepare(hz); talStereo.prepare(hz); bass.prepare(hz); talk.prepare(hz); realVoc.prepare(hz);
    }

    // Real-instrument-driven robot vocoder using live separated backing stems.
    void processRealInstrument(float *signal, float *side, unsigned n,
                               const float *carrierMid, const float *carrierSide,
                               bool carrierActive, float roomFloor) {
        std::array<float, ScoredVst::blockSize> normalized;
        if (lastMode != realVocoder) {
            modulator.prepare(rate, 100);
            realVoc.reset();
        }
        inputLevel.thresholdDB = -22;
        inputLevel.floorDB = roomFloor;
        std::copy_n(signal, n, normalized.begin());
        modulator.processSinger(normalized.data(), n, inputLevel);
        realVoc.process(signal, normalized.data(), side, carrierMid, carrierSide, n,
                        carrierActive, realDials, stereoWidth.load());
        lastMode = realVocoder;
    }

    // The talk box plays the part's notes through the singer's mouth.
    void speak(float *signal, float *side, unsigned n, double time, double step, const Score &score, float roomFloor) {
        TalkBoxDials dials;
        dials.hissDB=talkDials.hiss.load();
        dials.brightDB=talkDials.treble.load();
        dials.smooth=talkDials.smooth.load();
        dials.wide=talkDials.wide.load();
        dials.scoop=talkDials.scoop.load();
        dials.dipDB*=talkDials.dips.load();
        dials.gapDB*=talkDials.dips.load();
        const int reg=synthRegister.load(), octave=reg==1 ? 0 : reg;
        constexpr unsigned stride=16; // Notes move in steps of a third of a millisecond.
        for (unsigned at=0; at<n; at+=stride) {
            const double now=time+at*step;
            TalkBox::Notes notes;
            const auto *keys=score.dipping(now,dipIndex) ? nullptr : score.sung(now);
            if (keys)
                for (int k=127; k>=0 && notes.count<notes.key.size(); --k)
                    if ((*keys)[k]) notes.key[notes.count++]=float(k+12*octave);
            notes.silent=!notes.count && score.resting(now);
            talk.process(signal+at,signal+at,side+at,std::min(stride,n-at),notes,dials,roomFloor);
        }
        meter(signal,n);
        for (unsigned i=0;i<n;++i) signal[i]=limitVoice(signal[i]);
    }

    void process(float *signal, unsigned n, double time, const Score &score, int mode, double speed,
                 bool preview, float *carrierOut, float *carrierSide, float *voiceSide, double beatSeconds=.5, unsigned lane=0,
                 float roomFloor=-48, const BuilderSound *patch=nullptr) {
        std::array<float,ScoredVst::blockSize> normalized;
        if (isVocoder(mode)) {
            if (!lastScore || !isVocoder(lastMode)) modulator.prepare(rate,100);
            if (lastScore!=&score || lastMode!=talVocoder)
                for (auto &hp : talModHighpass) hp.z1 = hp.z2 = 0;
            // Leave an extra dB of headroom for TAL’s ringing filters.
            inputLevel.thresholdDB=mode==talVocoder ? -24 : -23;
            inputLevel.floorDB=roomFloor;
            std::copy_n(signal,n,normalized.begin());
            if (mode==talVocoder) {
                // Reject mic plosives and handling rumble before the 20:1 leveler
                // and TAL's low bands so close-mic'd singers don't pump or distort.
                for (unsigned i=0;i<n;++i)
                    normalized[i]=talModHighpass[1].process(talModHighpass[0].process(normalized[i]));
            }
            modulator.processSinger(normalized.data(),n,inputLevel);
        }
        updateEnvelope();
        if (patch || (score.builder && (mode==1 || mode==0))) {
            const auto &arrangement = score.builder ? *score.builder : score.presetNotes;
            const bool changed = lastScore!=&score || lastMode!=mode || preview!=previewing;
            if (changed) builder.reset();
            if (patch && preview)
                time = changed ? (score.chords.empty() ? 0 : score.chords.front().start) : nextTime;
            nextTime=time+n*speed/rate;
            previewing=preview;
            if (carrierSide) std::fill_n(carrierSide,n,0.f);
            std::fill_n(voiceSide,n,0.f);
            builder.process(arrangement,signal,voiceSide,carrierOut,n,score.localTime(time),speed,beatSeconds,
                patch ? .5f : targetClarity.load(),vocoder.release,preview && !patch,lane,mode==0,patch,mode==1 ? normalized.data() : nullptr, targetMix.load(),
                [&](float *mid,float *side,unsigned count,double at,BuilderEngine engine,bool changed) {
                    const int engineMode=engine==BuilderEngine::Chorale ? chorale : tunelet;
                    if (changed) harmony.reset(engineMode);
                    harmony.render(mid,side,count,score,at,speed/rate,engineMode==chorale ? 2 : 4,0,1,0,engineMode,changed,{},.32f);
                });
            lastScore=&score; lastMode=mode;
            return;
        }
        builder.reset();
        if (score.chords.empty()) {
            std::fill_n(signal,n,0.f); std::fill_n(voiceSide,n,0.f);
            if (carrierOut) std::fill_n(carrierOut,n,0.f);
            if (carrierSide) std::fill_n(carrierSide,n,0.f);
            return;
        }
        bool changed=lastScore!=&score || mode!=lastMode || preview!=previewing;
        // With the transport stopped there is no backing clock to follow.
        // Let a Hear sample audition the new score from its first attack.
        if (preview) time=changed ? score.chords.front().start : nextTime;
        previewing=preview;
        // A backing loop or seek changes the score cursor while the mic keeps
        // streaming. Held effects retarget from the new time without flushing
        // the singer's pitch tracker, consonant delay or carrier oscillators.
        const bool midiHold=holdNotes.load();
        // TAL wet routing is independent of MIDI sustain. Only an explicit
        // Hold notes selection should make its carrier ignore written rests.
        const bool hold=midiHold || mode==vocoderHold || tunesChord(mode);
        const bool jumped = std::abs(time-nextTime)>.02;
        if (changed || (!hold && mode!=talVocoder && jumped)) {
            previous=nullptr; previousRiff=-1; gate=0; talNoteGate=0; chord.reset(); leadLevel=targetLead.load();
            vocoder.reset(); bass.reset(); talStereo.reset();
            if (tunesChord(mode)) harmony.reset(mode);
            if (fullyWet(mode)) { mix=targetMix.load(); quietFrames=quietHold; }
        }
        int reg=synthRegister.load();
        int octave=reg==1 ? score.speechOctave : reg;
        if (octave!=previousRegister) { previous=nullptr; previousRiff=-1; }
        previousRegister=octave;
        chord.setRegister(octave);

        const float blend=targetMix.load(), detail=targetClarity.load(), bite=targetHarmonics.load();
        const double glide=glideMs.load()*.001*speed;
        const float leadTarget=targetLead.load();
        lastMode=mode;
        lastScore=&score; nextTime=time+n*speed/rate;
        std::array<float,ScoredVst::blockSize> panReference, sideDifference, wet, wetGain, wetBass;
        const float targetWidth=stereoWidth.load();
        auto *synth=mode==talVocoder ? instrument.load() : nullptr;
        const bool talPoly=mode==talVocoder && (synth || tal.polyphonic());
        const double talLead=mode==talVocoder ? (talDelay+(synth ? synth->latency()/rate : 0.))*speed : 0.;
        const float tail=tailMs.load();
        const float closeStep=float(1000/(tail*rate));
        if (changed || jumped || tail<=2) ringing.reset();
        if (synth) tal.notes({},0);
        if (changed) width=targetWidth;
        if (tunesChord(mode)) {
            const int voicing=harmonyRegister.load();
            harmony.render(signal,voiceSide,n,score,time,speed/rate,voicing==-3 ? reg : voicing,leadTarget,targetWidth,
                           glideMs.load(),mode,jumped && !changed,chordSound);
            for (unsigned i=0;i<n;++i) {
                mix+=std::clamp(blend-mix,-.005f,.005f);
                signal[i]*=mix;
                voiceSide[i]*=mix;
            }
            if (!carrierOut) return;
        }
        if (mode==talkBox) {
            if (changed) talk.reset(lane);
            speak(signal,voiceSide,n,time,speed/rate,score,roomFloor);
            if (!carrierOut) return;
        }
        for (unsigned i=0;i<n;++i) {
            const float input=signal[i];
            mix+=std::clamp(blend-mix,-.005f,.005f);
            clarity+=std::clamp(detail-clarity,-.005f,.005f);
            harmonics+=std::clamp(bite-harmonics,-.005f,.005f);
            const double at=time+i*speed/rate;
            const Pitches *notes=nullptr;
            if (hold) {
                if (auto held=score.heldAt(at, !midiHold)) notes=&held->notes;
            } else if (auto frame=score.at(at,true,glide>0)) {
                notes=glide>0 ? &frame->legato : &frame->held;
            }
            Score::Slide slide;
            if (glide>0 && at>=0 && (!midiHold || notes))
                slide=Score::slideAt(score.upper,score.localTime(at),glide,score.loop,riffIndex,hold);
            // A held slide from the preceding part cannot join the new pickup.
            if (midiHold && score.builder && slide.key>=0 && (!notes || !(*notes)[slide.key])) slide={};
            if (notes!=previous || previousRiff!=slide.key) {
                unsigned char keys[128]; unsigned count=0;
                if (notes) for (unsigned k=0;k<128;++k) if ((*notes)[k] && int(k)!=slide.key) keys[count++]=k;
                chord.setNotes(keys,count,score.gains.data());
                previous=notes; previousRiff=slide.key;
            }
            leadLevel+=std::clamp(leadTarget-leadLevel,-.005f,.005f);
            Score::Slide melody;
            if (leadLevel>0) melody=Score::slideAt(score.lead,at,glide,0,leadIndex,midiHold);
            float leadPitch=melody.key<0 ? -1 : melody.pitch;
            const float riffPitch=slide.key<0 ? -1 : slide.pitch;
            const float riffGain=slide.key<0 ? 0 : score.gains[slide.key];
            width+=std::clamp(targetWidth-width,-.005f,.005f);
            float side=0;
            float carrier=chord.next(harmonics,score.unison,riffPitch,riffGain,leadPitch,leadLevel,
                                     score.stereo ? score.pan.data() : nullptr,&side);
            side*=width;
            if (carrierSide) carrierSide[i]=side;
            if (carrierOut) carrierOut[i]=carrier;
            if (tunesChord(mode) || mode==talkBox || !usesCarrier(mode)) continue;  // Audition the synth while leaving the mic in its own mode.
            float lowVoice=0;
            if (!score.bass.empty()) {
                const double local=score.localTime(at);
                const auto *note=at>=0 ? Score::noteBefore(score.bass,local,bassIndex) : nullptr;
                lowVoice=bass.process(normalized[i],note && local<note->end ? note->pitch : -1,
                                        mode==talVocoder ? bass.releaseStep() : vocoder.release);
            }
            bool active=(notes && notes->any()) || slide.key>=0 || leadPitch>=0;
            if (mode==talVocoder) {
                const bool talLeadActive=melody.key>=0 && (!talPoly || midiHold || (leadIndex<score.lead.size() && at<score.lead[leadIndex].end));
                const bool talActive=(notes && notes->any()) || (!talPoly && slide.key>=0) || talLeadActive;
                // TAL's analysis filters can ring after the singer stops. The
                // short hold bridges zero crossings and closes on a silent mic.
                quietFrames=std::abs(input)>1.e-5f ? 0 : std::min(quietFrames+1,quietHold);
                float target=quietFrames<quietHold && (talActive || tail<=2) ? 1.f : 0.f;
                gate+=std::clamp(target-gate,-closeStep,float(1/(.002*rate)));
                // Advance TAL's MIDI lookup by its filterbank delay so notes emerge
                // on the beat, while keeping the wet gate on `at` so rests stay silent.
                const double talAt=at+talLead;
                const Pitches *talNotes=nullptr;
                if (hold) {
                    if (auto held=score.heldAt(talAt, !midiHold)) talNotes=&held->notes;
                } else if (auto frame=score.at(talAt,true,glide>0)) {
                    talNotes=glide>0 ? &frame->legato : &frame->held;
                }
                Pitches keys=talNotes ? *talNotes : Pitches{};
                // TAL accepts whole MIDI keys only. Never approximate a continuous
                // glide by stepping through chromatic keys; Mono bridges short gaps
                // for TAL's own continuous Portamento.
                if (!talPoly && glide>0 && talAt>=0 && (!midiHold || talNotes)) {
                    auto talSlide=Score::slideAt(score.upper,score.localTime(talAt),glide,score.loop,talRiffIndex,hold);
                    if (midiHold && score.builder && talSlide.key>=0 && (!talNotes || !(*talNotes)[talSlide.key])) talSlide={};
                    if (talSlide.key>=0 && talSlide.key<128) keys.set(talSlide.key);
                }
                if (leadLevel>0 && !score.lead.empty()) {
                    const auto *leadNote=talAt>=0 ? Score::noteBefore(score.lead,talAt,talLeadIndex) : nullptr;
                    if (leadNote && (midiHold || talAt<leadNote->end) && leadNote->pitch>=0 && leadNote->pitch<128)
                        keys.set(leadNote->pitch);
                }
                // Keep the last chord alive during a release into a rest. Stop
                // feeding new syllables into it. A new attack replaces it at once.
                if (tail>2) {
                    if (keys.any()) ringing=keys;
                    else if (talActive || gate>0) keys=ringing;
                    else ringing.reset();
                    if (!talActive && gate>0) normalized[i]=0;
                }
                (synth ? *synth : tal).notes(octave<0 ? keys >> (-12*octave) : keys << (12*octave), i);
                const float noteTarget=talActive || (tail>2 && ringing.any()) ? 1.f : 0.f;
                const float noteStep=float(1/(.002*rate));
                talNoteGate+=std::clamp(noteTarget-talNoteGate,-noteStep,noteStep);
                panReference[i]=carrier;
                sideDifference[i]=side;
                wetGain[i]=mix*gate*talNoteGate;
                wetBass[i]=mix*gate*lowVoice;
                continue;
            }
            float target=active ? 1 : 0;
            gate+=std::clamp(target-gate,-float(1/(.002*rate)),float(1/(.002*rate)));
            float shapedSide=0;
            const float voiced=vocoder.process(normalized[i],carrier,gate>0,1.f,clarity,side,
                                                score.stereo ? &shapedSide : nullptr);
            voiceSide[i]=limitVoice(gate*mix*shapedSide);
            signal[i]=limitVoice(input+gate*mix*(voiced-input)+mix*lowVoice);
        }
        if (mode==talVocoder) {
            if (tal.render(normalized.data(),wet.data(),n,voiceSide,synth)) {
                for (unsigned i=0;i<n;++i) signal[i]=wetGain[i]*wet[i]+wetBass[i];
                meter(signal,n);
                for (unsigned i=0;i<n;++i) {
                    signal[i]=limitVoice(signal[i]);
                    if (score.stereo)
                        voiceSide[i]+=talStereo.shape(wet[i],panReference[i],sideDifference[i]);
                    voiceSide[i]*=wetGain[i];
                }
            } else {
                std::fill_n(signal,n,0.f);
                std::fill_n(voiceSide,n,0.f);
            }
        }
    }
    void deselect() { builder.reset(); lastScore=nullptr; lastMode=0; }
};
