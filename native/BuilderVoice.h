#pragma once
#include "ClearVoice.h"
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
struct BuilderFx { double start, end, reset, beats, decay, sustain; };
struct BuilderScore {
    struct Frame { double at; std::vector<unsigned> notes; };
    std::vector<BuilderNote> notes;
    std::vector<BuilderFx> effects;
    std::vector<Frame> frames;
    // Preallocate independent oscillator state for each live mic. A score can also
    // be routed onto a second mic. Only the audio callback writes these states.
    mutable std::array<std::vector<ClearChord::Oscillator>,4> oscillators;
    void compile() {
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

class BuilderVoice {
    ClearVoice voice;
    ClearChord chord;
    std::unique_ptr<float[]> delay;
    size_t capacity=0, written=0, cursor=0;
    double rate=0, next=-1;
    const BuilderScore *source=nullptr;
    const BuilderFx *fx=nullptr;
public:
    void prepare(double hz) {
        rate=hz;
        // 16 quarter notes at the desk's minimum 20 BPM. Pages are touched only by a delayed mic.
        capacity=size_t(48*hz)+2;
        delay.reset(new float[capacity]);
        voice.prepare(hz); chord.prepare(hz); source=nullptr;
    }
    void reset() { source=nullptr; }
    void process(const BuilderScore &score,float *signal,float *monitor,unsigned n,
                 double time,double speed,double beatSeconds,float clarity,bool stopped,unsigned lane,bool monitorOnly) {
        if (stopped) {
            if (!monitorOnly) std::fill_n(signal,n,0.f);
            if (monitor) std::fill_n(monitor,n,0.f);
            reset(); return;
        }
        auto &osc=score.oscillators[lane];
        if (&score!=source || std::abs(time-next)>.001) {
            voice.reset(); chord.reset(); std::fill(osc.begin(),osc.end(),ClearChord::Oscillator{});
            cursor=written=0; fx=nullptr; source=&score;
        }
        auto frame=std::upper_bound(score.frames.begin(),score.frames.end(),time,
                                    [](double t,const auto &f){return t<f.at;});
        auto effect=std::upper_bound(score.effects.begin(),score.effects.end(),time,
                                     [](double t,const auto &f){return t<f.start;});
        for (unsigned i=0;i<n;++i) {
            double at=time+i*speed/rate;
            while (frame!=score.frames.end() && frame->at<=at) ++frame;
            while (effect!=score.effects.end() && effect->start<=at) ++effect;
            const auto *chunk=effect==score.effects.begin()?nullptr:&*std::prev(effect);
            if (chunk && at>=chunk->end) chunk=nullptr;
            if (chunk!=fx) {
                written=0; fx=chunk;
                double release=(fx && fx->sustain>0)?fx->sustain:.035;
                voice.release=1-std::exp(-1/(release*rate));
            }
            float carrier=0;
            if (frame!=score.frames.begin()) {
                const auto &keys=std::prev(frame)->notes;
                for (auto idx:keys) {
                    const auto &note=score.notes[idx];
                    float mix=note.glide>0?std::min(1.,(at-note.start)/note.glide):1.;
                    float pitch=note.from+(note.key-note.from)*mix;
                    carrier+=chord.builderTone(osc[note.slot],pitch)*note.level;
                }
                carrier*=.65f/std::sqrt(float(std::max(size_t(1),keys.size())));
            }
            if (monitor) monitor[i]=carrier;
            if (monitorOnly) continue;
            float wet=voice.process(signal[i],carrier,carrier!=0,1.f,clarity);
            if (carrier==0) wet=0;
            if (fx && fx->beats>0 && fx->decay>0 && at<fx->reset) {
                auto back=size_t(std::clamp(std::round(fx->beats*beatSeconds*rate),1.,double(capacity-1)));
                if (written>=back) wet+=fx->decay*delay[(cursor+capacity-back)%capacity];
                delay[cursor]=std::clamp(wet,-1.f,1.f);
                cursor=(cursor+1)%capacity;
                written=std::min(capacity,written+1);
            }
            signal[i]=std::clamp(wet,-1.f,1.f);
        }
        next=time+n*speed/rate;
    }
};
