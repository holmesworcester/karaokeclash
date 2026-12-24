#pragma once
#include "ChordTune.h"
#include "RubberBandVocals.h"

struct LeadTuner;
extern "C" {
LeadTuner *lead_tuner_new(unsigned rate);
void lead_tuner_free(LeadTuner *);
void score_backing_intervals(ScoreHarmony *, const int intervals[4], unsigned mask, float retuneMs, bool tuneLead);
void lead_tuner_reset(LeadTuner *);
void lead_tuner_render(LeadTuner *, unsigned mask, float ms, float *input, size_t frames);
}

// The importer splits the backing on every lead/backing note edge. Each row
// holds simultaneous signed semitones against the lead. 128 denotes a rest.
struct BackingInterval {
    double start, end;
    std::array<int,4> intervals;
    double phraseStart, phraseEnd;
};
using BackingLine = std::vector<BackingInterval>;

// Sections are ordered, non-overlapping intervals on this cut's source clock.
struct TonalSection { double start, end; unsigned mask; };
struct VocalKey {
    unsigned root=0;
    std::vector<TonalSection> sections;
    unsigned at(double seconds, double &next) const {
        auto it=std::lower_bound(sections.begin(),sections.end(),seconds,
            [](const TonalSection &s,double t){ return s.end<=t+1e-10; });
        if (it==sections.end()) return root;
        if (seconds+1e-10<it->start) { next=it->start; return root; }
        next=it->end;
        return it->mask;
    }
};

class BackingHarmony {
    std::unique_ptr<ScoreHarmony, decltype(&score_harmony_free)> dsp{nullptr, score_harmony_free};
    std::unique_ptr<RubberBandTuning> rubber;
    bool running=false, usingRubber=false;
public:
    void prepare(unsigned rate) {
        dsp.reset(score_harmony_new(rate));
        rubber = std::make_unique<RubberBandTuning>(rate);
    }

    void stop() {
        if (running) {
            if (usingRubber) rubber->reset();
            else score_harmony_reset(dsp.get());
            running=false;
        }
    }

    void render(float *input, float *out, unsigned n, const BackingLine &line,
                double at, double step, unsigned mask, float retuneMs, bool tuneLead, bool useRubber) {
        if (usingRubber != useRubber) stop();
        usingRubber = useRubber;
        if (!useRubber && !dsp) return;
        running=true;
        auto row=std::lower_bound(line.begin(),line.end(),at,
            [](const BackingInterval &r, double t){return r.end<=t;});
        for (unsigned i=0; i<n;) {
            while (row!=line.end() && at>=row->end-1e-10) ++row;
            bool active=row!=line.end() && at>=row->start-1e-10;
            unsigned count=std::min(64u,n-i);
            if (step>0 && row!=line.end()) {
                double boundary=active ? row->end : row->start;
                count=unsigned(std::clamp(std::ceil((boundary-at)/step-1e-7),1.,double(count)));
            }
            constexpr std::array<int,4> rest{128,128,128,128};
            const auto &intervals=active ? row->intervals : rest;
            const unsigned voices=4-std::count(intervals.begin(),intervals.end(),128);
            const float gain=.52f/std::sqrt(float(std::max(1u,voices)));
            float mid[64];
            if (useRubber) {
                rubber->render(input+i,mid,count,intervals,mask,retuneMs,tuneLead,gain);
            } else {
                score_backing_intervals(dsp.get(), intervals.data(), mask, retuneMs, tuneLead);
                const int keys[4]={-1,-1,-1,-1};
                float levels[4][2]{};
                for (unsigned k=0;k<voices;++k) levels[k][0]=levels[k][1]=gain;
                float side[64]{};
                std::copy_n(input+i,count,mid);
                score_harmony_render(dsp.get(),keys,levels,0,mid,side,count);
            }
            if (voices) {
                // Fade only at the outside edges of a sung phrase. Consecutive
                // interval changes share the same envelope, even in a fast run.
                constexpr double fadeSeconds = .004;
                for (unsigned j=0; j<count; ++j) {
                    double t=at+j*step;
                    double edge=std::min(t-row->phraseStart,row->phraseEnd-t);
                    float envelope=float(std::clamp(edge/fadeSeconds,0.,1.));
                    out[i+j]=mid[j]*envelope;
                }
            } else {
                // During a rest the DSP returns only previously admitted consonants.
                std::copy_n(mid,count,out+i);
            }
            at+=step*count;
            i+=count;
        }
    }
};
