#pragma once
#include "Score.h"
#include "VocalPitch.h"
#include "ChoraleHarmony.h"
#include "RubberBandChord.h"
#include <memory>
#include <tuple>

struct ScoreHarmony;
extern "C" {
ScoreHarmony *score_harmony_new(unsigned rate);
void score_harmony_free(ScoreHarmony *);
void score_harmony_reset(ScoreHarmony *);
void score_harmony_render(ScoreHarmony *, const int notes[4], const float levels[4][2],
                          float glideMs, bool jumped, float *mid, float *side, size_t frames);
}

constexpr int tunelet = -2, chorale = -4, rubberChord = -6;
inline bool tunesChord(int voice) { return voice == tunelet || voice == chorale || voice == rubberChord; }

class ChordTune {
    std::unique_ptr<ScoreHarmony, decltype(&score_harmony_free)> dsp{nullptr, score_harmony_free};
    std::array<int,4> assigned{};
    ChoraleHarmony vstHarmony;
    std::unique_ptr<RubberBandChord> rubber;
    size_t leadIndex=0, bassIndex=0;

    VocalPitch pitchTracker;
    int previousMode=-1, sungKey=-1;
    float supportStep=0;
    std::array<float,128> voiceMix{};

    std::array<int,4> previousVocalKeys{-1,-1,-1,-1};

    // Keep two distinct scored tones. The nearest carries the lyric, while a
    // quieter third, fourth or fifth supports it without a close-interval clash.
    unsigned vocalNotes(int singer, const Score &score, const CarrierChord *held, int melody, int bass,
                        float lead, float width, std::array<int,4> &keys,
                        std::array<float,4> &gains, std::array<float,4> &pans) const {
        if (singer<0) return 0;
        std::array<float,12> level{}, pan{};
        auto add=[&](int key,float gain) {
            if (key<0 || gain<=level[key%12]) return;
            level[key%12]=gain;
            pan[key%12]=width*score.pan[key];
        };
        add(melody,lead);
        if (held) {
            add(bass,.65f);
            for (int key=0;key<128;++key) if (held->notes[key]) add(key,score.gains[key]);
        }
        unsigned used=0;
        for (;used<2;++used) {
            int best=-1;
            auto bestRank=std::make_tuple(128,true,0.f);
            for (int key=singer-6;key<=singer+6;++key) {
                const int pc=key%12;
                if (level[pc]<=0) continue;
                const bool tied=key==previousVocalKeys[used];
                if (used) {
                    const int interval=std::abs(keys[0]-key);
                    if (std::abs(key-singer)>(tied ? 5 : 4) || interval<3 || interval>7) continue;
                }
                // Prefer distance, then a tied voice, then the louder scored part.
                const auto rank=std::make_tuple(std::abs(key-singer),!tied,-level[pc]);
                if (rank<bestRank) { bestRank=rank; best=key; }
            }
            if (best<0) break;
            keys[used]=best;
            gains[used]=used ? .5f*std::min(gains[0],level[best%12]) : level[best%12];
            pans[used]=pan[best%12];
            level[best%12]=0;
        }
        return used;
    }

    static int sounding(const std::vector<Note> &line, double time, size_t &index) {
        const Note *n=Score::noteBefore(line,time,index);
        return n && time<n->end ? n->pitch : -1;
    }
public:
    void prepare(double hz) {
        pitchTracker.prepare(hz);
        dsp.reset(score_harmony_new(unsigned(hz)));
        supportStep=1.f/(.040f*hz);
        rubber = std::make_unique<RubberBandChord>(unsigned(hz));
    }
    void prepareChorale(unsigned rate) { vstHarmony.prepare(rate); }
    bool choraleReady() const { return vstHarmony.ready(); }
    void reset(int mode) {
        if (mode == chorale) vstHarmony.reset();
        else if (mode == rubberChord) rubber->reset();
        else if (dsp) score_harmony_reset(dsp.get());
        previousMode=sungKey=-1; voiceMix.fill(1.f);
        assigned.fill(-1);
        leadIndex=bassIndex=0;
    }

    void render(float *mic, float *side, unsigned frames, const Score &score, double time,
                double step, int registerMode, float lead, float width, float glideMs, int mode, bool jumped,
                const RubberChordSound &sound, float supportGain=1.f) {
        const bool vst=mode==chorale;
        const bool scoreHarmony=registerMode==2;
        const bool nearSinger=registerMode==3;
        const bool soloTune=registerMode==4;
        const bool trackInput=nearSinger || soloTune || (vst && scoreHarmony) || mode==rubberChord;
        if (trackInput && previousMode!=registerMode) {
            pitchTracker.reset();
            if (vst) vstHarmony.resetSpeech();
            previousVocalKeys.fill(-1);
        }
        previousMode=registerMode;
        // Limit note-control quantization to 1.3 ms even for long offline blocks.
        for (unsigned pos=0; pos<frames; pos+=64) {
            const unsigned count=std::min(64u,frames-pos);
            const double at=time+pos*step;
            auto held=score.heldAt(at);
            std::array<int,4> keys{-1,-1,-1,-1};
            std::array<float,4> gains{}, pans{};
            unsigned used=0;
            auto add=[&](int key, float gain) {
                if (key<0 || gain<=0) return;
                int pitch=key;
                if (scoreHarmony) {
                    pitch=score.vocalKey(key);
                } else if (registerMode==1) {
                    // Fold instrumental bass and synth notes into C3–B4.
                    // Merge octave doubles before counting or normalizing voices.
                    if (key<48) pitch=48+key%12;
                    if (key>71) pitch=60+key%12;
                } else {
                    pitch+=12*registerMode;
                    if (pitch<0 || pitch>127) return;
                }
                for (unsigned k=0;k<used;++k) if (keys[k]==pitch) {
                    gains[k]=std::max(gains[k],gain);
                    return;
                }
                if (used<4) {
                    keys[used]=pitch;
                    gains[used]=gain;
                    pans[used]=score.pan[key]*width;
                    ++used;
                }
            };
            const int melody=sounding(score.lead,at,leadIndex);
            const int bass=held ? sounding(score.bass,score.localTime(at),bassIndex) : -1;
            bool consonants=false;
            const int singer=trackInput ? pitchTracker.observe(mic+pos,count) : -1;
            if (soloTune) {
                if (singer>=0) { keys[0]=singer; gains[0]=1; used=1; }
                consonants=singer<0;
            } else if (nearSinger) {
                const int reg=vst ? pitchTracker.speechRegister() : singer;
                used=vocalNotes(reg,score,held,melody,bass,lead,width,keys,gains,pans);
                previousVocalKeys=keys;
                consonants=singer<0 && (held || (melody>=0 && lead>0));
            } else {
                add(melody,lead);
                if (held) {
                    // Preserve the outer voices when a dense score exceeds four singers.
                    for (int k=127;k>=0;--k) if (held->notes[k]) { add(k,score.gains[k]); break; }
                    for (int k=0;k<128;++k) if (held->notes[k]) { add(k,score.gains[k]); break; }
                    add(bass,.65f);
                    for (int k=0;k<128 && used<4;++k) if (held->notes[k]) add(k,score.gains[k]);
                }
            }
            std::array<int,4> next{-1,-1,-1,-1};
            float levels[4][2]{};
            float scale=.85f/std::sqrt(float(std::max(1u,used)));
            if (vst && used && supportGain<1.f) {
                if (singer>=0) sungKey=singer;
                const auto main=std::min_element(keys.begin(),keys.begin()+used,[&](int a,int b) {
                    return std::abs(a-sungKey)<std::abs(b-sungKey);
                });
                for (unsigned i=0;i<used;++i) {
                    const float target=sungKey<0 || keys[i]==*main ? 1.f : supportGain;
                    auto &mix=voiceMix[keys[i]];
                    mix+=std::min(1.f,count*supportStep)*(target-mix);
                    gains[i]*=mix;
                }
            }
            // Keep tied notes on the same Tunelet reader when another part moves.
            if (vst) {
                vstHarmony.render(mic+pos,side+pos,count,keys,gains,pans,used,
                               trackInput ? pitchTracker.speechRegister() : -1,pitchTracker.clarity(),scoreHarmony);
                continue;
            }
            for (unsigned k=0;k<used;++k) {
                auto old=std::find(assigned.begin(),assigned.end(),keys[k]);
                if (old!=assigned.end()) next[old-assigned.begin()]=keys[k];
            }
            for (unsigned k=0;k<used;++k) {
                auto slot=std::find(next.begin(),next.end(),keys[k]);
                if (slot==next.end()) slot=std::find(next.begin(),next.end(),-1);
                *slot=keys[k];
                auto &pair=levels[slot-next.begin()];
                pair[0]=scale*gains[k]*(1-pans[k]);
                pair[1]=scale*gains[k]*(1+pans[k]);
            }
            assigned=next;
            if (mode == rubberChord) {
                const float pitch = pitchTracker.pitch() < 0 ? pitchTracker.speechRegister() : pitchTracker.pitch();
                rubber->render(mic+pos,side+pos,count,pitch,assigned,levels,glideMs,jumped && pos==0,consonants,
                               sound,pitchTracker.speechRegister(),width);
                continue;
            }
            if (dsp) score_harmony_render(dsp.get(),assigned.data(),levels,glideMs,
                                          jumped && pos==0,mic+pos,side+pos,count);
            if (!dsp || (!used && !consonants)) {
                std::fill_n(mic+pos,count,0.f);
                std::fill_n(side+pos,count,0.f);
            }
        }
    }
};
