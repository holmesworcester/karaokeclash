#pragma once
#include "TestSinger.h"
#include "BuilderVoice.h"
#include "CarrierNotes.h"
#include <algorithm>
#include <array>
#include <bitset>
#include <atomic>
#include <cmath>
#include <vector>
#include <string>

struct Note { double start, end; int pitch; };
using Pitches = std::bitset<128>;

// The importer splits the backing on every lead/backing note edge. Each row
// holds simultaneous signed semitones against the lead. 128 denotes a rest.
struct BackingInterval {
    double start, end;
    std::array<int,4> intervals;
    double phraseStart, phraseEnd;
};
using BackingLine = std::vector<BackingInterval>;

struct Score;
struct VocalPart {
    int slot;
    const Score *score;
    const VocalPart *next;
    BackingLine harmonies;
};

struct Score {
    std::atomic<const VocalPart *> voices{nullptr};
    const VocalPart *voice(int slot) const {
        for (auto p = voices.load(); p; p = p->next)
            if (p->slot == slot) return p;
        return nullptr;
    }
    static constexpr double phraseGap=.16;  // maximum scored rest to connect, in seconds
    struct Frame {
        double start;
        Pitches held, attacks, legato;
    };
    // The device thread can select an edition while the library publishes another cut.
    std::array<std::atomic<const Score *>, 11> versions{};
    const Score *version(int slot) const {
        if (slot < 0) {
            auto p = voice(slot);
            return p ? p->score : nullptr;
        }
        if (slot > 0 && slot <= int(versions.size()))
            if (auto alternative = versions[slot-1].load()) return alternative;
        return playable() ? this : nullptr;
    }
    std::unique_ptr<BuilderScore> builder;
    // The same oscillator renderer follows regular catalog scores and saved builder parts.
    BuilderScore presetNotes;
    std::string backingFamily;
    std::vector<Note> notes;
    std::vector<Note> upper, lead, bass;
    float unison=0;
    std::array<float, 128> pan{};  // -1 left, +1 right, measured at the note fundamental
    bool stereo = false;
    std::array<float, 128> gains;
    Score() { gains.fill(1.f); }
    SingerClock recordingGrid{};
    bool playable() const { return builder || !chords.empty(); }
    std::vector<Frame> frames;
    std::vector<CarrierChord> chords;
    std::vector<double> dips; // Where the words start with a consonant. A talk box drops there for a moment.
    static constexpr double dipSeconds=.03;
    // Continuous pitch/gate/formant guide extracted directly from an isolated original recording.
    struct GuideFrame { double at; float pitch, gate, formant; };
    std::vector<GuideFrame> guide;
    Pitches loopTies;  // keys sustained across the join of an extracted MIDI loop
    double previewStart=0;
    double cycle = 0;        // optional break fill, in seconds
    double loop = 0, downbeat = 0; // repeating chant, on its backing clock

    // Transpose the full written harmony together. Prefer its original octave
    // while the center of its ordinary chords is in a practical vocal register.
    int harmonyTranspose = 0;
    void findHarmonyRegister() {
        std::array<double, 128> duration{};
        double total = 0;
        for (size_t i=1; i<frames.size(); ++i) {
            const auto &frame=frames[i-1];
            const double span=frames[i].start-frame.start;
            for (int key=0; key<128; ++key) if (frame.held[key]) {
                duration[key]+=span;
                total+=span;
            }
        }
        harmonyTranspose = 0;
        double sum = 0;
        for (int key = 0; key < 128 && total > 0; ++key) {
            sum += duration[key];
            if (sum < total * .5) continue;
            if (key<48 || key>64)
                harmonyTranspose = 12 * int(std::round((55 - key) / 12.));
            break;
        }
    }

    int vocalKey(int key) const {
        int pitch = key + harmonyTranspose;
        // Exceptionally wide instrumental stacks can still contain sub-bass or
        // piccolo parts. Fold those outliers by whole octaves only.
        while (pitch < 40) pitch += 12;
        while (pitch > 74) pitch -= 12;
        return pitch;
    }

    int speechOctave = 0;
    void findSpeechRegister() {
        // Choose one transposition for the whole melody, using the median
        // lowest sounding chord note. Keep intervals across high/low phrases intact.
        std::array<size_t, 128> counts{};
        size_t total = 0;
        for (const auto &chord : chords) {
            for (unsigned k=0; k<128; ++k) if (chord.notes[k]) {
                ++counts[k]; ++total; break;
            }
        }
        speechOctave = 0;
        size_t sum = 0;
        for (unsigned k=0; k<128 && total; ++k) {
            sum += counts[k];
            if (sum*2 >= total) {
                speechOctave = k >= 68 ? -2 : k >= 56 ? -1 : 0;
                break;
            }
        }
    }

    // Compile overlaps once when loading the file. The device thread only reads.
    void compile(const int16_t *reference = nullptr, int stereoFrames = 0) {
        struct Edge { double time; int pitch, change; };
        std::vector<Edge> edges;
        // An isolated bass can be the only pitched instrument recovered for a cut.
        const auto &carrierNotes = notes.empty() && !reference ? bass : notes;
        for (const auto &n : carrierNotes) {
            if (!std::isfinite(n.start) || !std::isfinite(n.end) || n.end <= n.start || n.pitch < 0 || n.pitch >= 128)
                continue;
            edges.push_back({n.start,n.pitch,1});
            edges.push_back({n.end,n.pitch,-1});
        }
        std::sort(notes.begin(),notes.end(),[](auto &a,auto &b){return a.start<b.start;});
        std::sort(edges.begin(),edges.end(),[](auto &a,auto &b){return a.time<b.time;});
        std::array<int,128> count{};
        Pitches active;
        frames.clear();
        for (size_t i=0; i<edges.size();) {
            double time=edges[i].time;
            Pitches attacks;
            do {
                auto &e=edges[i++];
                if (e.change>0) attacks.set(e.pitch);
                count[e.pitch]+=e.change;
                active.set(e.pitch,count[e.pitch]>0);
            } while (i<edges.size() && edges[i].time-time<1e-8);
            frames.push_back({time,active,attacks});
        }
        if (notes.empty() && reference && stereoFrames > 0) {
            for (const auto &change : pitchChanges(reference, stereoFrames, 48000)) {
                frames.push_back({change.start, change.notes, change.notes & ~active});
                active = change.notes;
            }
        }
        if (!builder) {
            presetNotes = {};
            presetNotes.effects.push_back({0, INFINITY, INFINITY, 0, 0, 0, {}});
            if (!carrierNotes.empty()) {
                for (const auto &note:carrierNotes) {
                    if (note.end<=note.start || note.pitch<0 || note.pitch>127) continue;
                    const float key=float(note.pitch);
                    presetNotes.notes.push_back({note.start,note.end,key,key,0,gains[note.pitch]});
                }
            } else {
                // Legacy audio-derived carriers contain chord frames only.
                for (size_t i=0;i<frames.size();++i) {
                    const double end=i+1<frames.size() ? frames[i+1].start : stereoFrames/48000.;
                    if (end<=frames[i].start) continue;
                    for (unsigned key=0;key<128;++key) if (frames[i].held[key])
                        presetNotes.notes.push_back({frames[i].start,end,float(key),float(key),0,gains[key]});
                }
            }
            presetNotes.compile();
        }
        findHarmonyRegister();
        compileLegato();
        // Follow the highest attacked part. Releasing it must not turn a
        // sustained bass note into the next pitch of a slide.
        upper.clear();
        for (const auto &frame : frames) {
            if (!upper.empty() && !frame.held[upper.back().pitch])
                upper.back().end=std::min(upper.back().end,frame.start);
            if (frame.attacks.none()) continue;
            int top=127;
            while (top>0 && !frame.attacks[top]) --top;
            // A new lower accompaniment note does not displace a sounding melody.
            if (!upper.empty() && upper.back().end>frame.start && top<upper.back().pitch) continue;
            if (!upper.empty()) upper.back().end=std::min(upper.back().end,frame.start);
            upper.push_back({frame.start,frames.back().start,top});
        }
        std::sort(lead.begin(),lead.end(),[](auto &a,auto &b){return a.start<b.start;});
        chords.clear();
        for (const auto &frame : frames)
            if (frame.attacks.any()) chords.push_back({frame.start, frame.held});
        if (!frames.empty() && frames.front().start==0)
            frames.front().attacks &= ~loopTies;
    }

    // Tie pitches common to adjacent chord attacks, including across a loop.
    // Longer rests still close the carrier when Vocoder Clear is selected.
    void compileLegato() {
        for (auto &frame:frames) frame.legato=frame.held;
        for (size_t i=1;i<frames.size();++i) {
            auto released=frames[i-1].held & ~frames[i].held;
            if (released.none()) continue;
            for (size_t j=i;j<i+frames.size();++j) {
                bool wrapped=j>=frames.size();
                if (wrapped && loop<=0) break;
                auto &next=frames[j%frames.size()];
                if (next.start+(wrapped ? loop : 0)-frames[i].start>phraseGap) break;
                if (next.attacks.none()) continue;
                auto common=released & next.attacks;
                for (size_t k=i;common.any() && k<j;++k) frames[k%frames.size()].legato|=common;
                break;
            }
        }
    }

    // Project a written part onto this backing. Full-album parts can have a
    // measured tempo grid, while older chant/bass excerpts repeat every few bars.
    std::vector<Note> project(const std::vector<Note> &part, const Score &source,
                              double duration, double offsetBars, bool repeat) const {
        std::vector<Note> result;
        if (part.empty()) return result;
        const auto &grid = source.recordingGrid.bpm > 0 ? source.recordingGrid : recordingGrid;
        auto destination = [&](double t) { return recordingGrid.seconds(grid.bar(t) - offsetBars); };
        double stop = grid.seconds(recordingGrid.bar(duration) + offsetBars);
        double period = repeat && std::isfinite(source.loop) && source.loop > 0 ? source.loop : 0;
        double shift = period > 0 ? period * std::floor(
            grid.seconds(recordingGrid.bar(0) + offsetBars) / period) : 0.;
        if (!std::isfinite(stop) || !std::isfinite(shift)) return result;
        do {
            for (const Note &n : part) {
                double a = std::max(0., destination(n.start + shift));
                double b = std::min(duration, destination(n.end + shift));
                if (std::isfinite(a) && std::isfinite(b) && b > a && n.pitch >= 0 && n.pitch < 128)
                    result.push_back({a, b, n.pitch});
            }
            if (!(period > 0)) break;
            double nextShift = shift + period;
            if (!(nextShift > shift)) break;
            shift = nextShift;
        } while (shift < stop);
        return result;
    }

    void excerpt(const Score &source, double start, double end, double ratio) {
        notes.clear();
        gains=source.gains;
        loopTies.reset();
        for (const Note &n : source.notes) {
            if (n.end<=start || n.start>=end) continue;
            notes.push_back({(std::max(n.start,start)-start)*ratio,
                             (std::min(n.end,end)-start)*ratio, n.pitch});
            if (n.end>end) loopTies.set(n.pitch);
        }
        compile();
    }

    // Copy the polyphonic note events onto a second backing's beat grid.
    void fitChant(const Score &source,double timeRatio,double beatZero) {
        notes.clear();
        gains=source.gains;
        loopTies=source.loopTies;
        for (const Note &note:source.notes)
            notes.push_back({note.start*timeRatio,note.end*timeRatio,note.pitch});
        loop=source.loop*timeRatio;
        compile();
        downbeat=beatZero;
    }

    // The common case stays on the same note for an entire audio block.
    // A seek or loop wrap repositions directly on the score clock.
    static const Note *noteBefore(const std::vector<Note> &line, double t, size_t &index) {
        if (line.empty() || !std::isfinite(t) || t<line.front().start) return nullptr;
        if (index>=line.size() || t<line[index].start || (index+1<line.size() && t>=line[index+1].start)) {
            auto it=std::upper_bound(line.begin(),line.end(),t,
                [](double time,const Note &note){ return time<note.start; });
            index=size_t(it-line.begin()-1);
        }
        return &line[index];
    }

    double localTime(double t) const {
        if (loop<=0) return t;
        t=std::fmod(t-downbeat,loop);
        return t<0 ? t+loop : t;
    }

    struct Slide { int key=-1; float pitch=0; };
    static Slide slideAt(const std::vector<Note> &line,double t,double seconds,double period,size_t &index,
                         bool hold=false) {
        if (period>0 && !line.empty() && t<line.front().start) t+=period;
        const Note *note=noteBefore(line,t,index);
        if (!note) return {};
        const Note *next=index+1<line.size() ? &line[index+1] : nullptr;
        double offset=0;
        if (!next && period>0) { next=&line.front(); offset=period; }
        if (seconds>0 && next && next->start+offset-note->end<=phraseGap) {
            double arrival=next->start+offset;
            double span=std::min(seconds,arrival-note->start);
            if (span>0) {
                double amount=std::clamp(1-(arrival-t)/span,0.,1.);
                return {note->pitch,float(note->pitch+(next->pitch-note->pitch)*amount)};
            }
        }
        return hold || t<note->end ? Slide{note->pitch,float(note->pitch)} : Slide{};
    }

    const Frame *lookup(double t) const {
        auto i=std::upper_bound(frames.begin(),frames.end(),t,
            [](double time,const Frame &f){return time<f.start;});
        return i==frames.begin() ? nullptr : &*std::prev(i);
    }

    const CarrierChord *heldAt(double t, bool anticipateFirst=true) const {
        if (chords.empty() || !std::isfinite(t)) return nullptr;
        if (!anticipateFirst && builder && !builder->effects.empty()) {
            // A saved part may have a vocal pickup before the first MIDI attack.
            // Hold within that part only. Never borrow a different part's chord.
            const auto &parts=builder->effects;
            auto end=std::upper_bound(parts.begin(),parts.end(),t,
                [](double time,const BuilderFx &p){return time<p.start;});
            if (end==parts.begin()) return nullptr;
            const auto &part=*std::prev(end);
            if (t>=part.end) return nullptr;
            auto next=std::upper_bound(chords.begin(),chords.end(),t,
                [](double time,const CarrierChord &c){return time<c.start;});
            if (next!=chords.begin() && std::prev(next)->start>=part.start)
                return &*std::prev(next);
            return next!=chords.end() && next->start<part.end ? &*next : nullptr;
        }
        // The backing starts on its first attack. Held vocal effects can also
        // voice a singer during the intro, before the score has played a note.
        const double first=(loop>0 ? downbeat : 0) + chords.front().start;
        if (!anticipateFirst && t<first) return nullptr;
        t=localTime(t);
        auto next = std::upper_bound(chords.begin(), chords.end(), t,
            [](double time, const CarrierChord &c) { return time < c.start; });
        if (next != chords.begin()) return &*std::prev(next);
        return loop > 0 ? &chords.back() : &chords.front();
    }

    bool dipping(double t, size_t &index) const {
        if (dips.empty()) return false;
        t=localTime(t);
        if (index>dips.size() || (index && dips[index-1]>t) || (index<dips.size() && dips[index]<=t))
            index=size_t(std::upper_bound(dips.begin(),dips.end(),t)-dips.begin());
        return index && t<dips[index-1]+dipSeconds;
    }
    // Further than this from any note, a singer isn't singing the part. An s may lead its note by this much.
    static constexpr double leadIn=.3;
    bool resting(double t) const {
        const auto *now=at(t,true);
        if (!now) return frames.empty() || frames.front().start-localTime(t)>leadIn || localTime(t)-frames.back().start>leadIn;
        if (now->held.any()) return false;
        const auto next=size_t(now-frames.data())+1;
        return localTime(t)-now->start>leadIn && (next>=frames.size() || frames[next].start-localTime(t)>leadIn);
    }
    // The notes at this time, held over the short rests between syllables.
    const Pitches *sung(double t) const {
        const auto *now=at(t,true);
        if (!now || now->held.any()) return now ? &now->held : nullptr;
        const auto next=size_t(now-frames.data())+1;
        if (next<2 || next>=frames.size() || frames[next].start-now->start>phraseGap) return nullptr;
        return &frames[next-2].held;
    }

    const Frame *at(double t, bool fill, bool legato=false) const {
        if (!std::isfinite(t) || t<0 || frames.empty()) return nullptr;
        t=localTime(t);
        if (t>=frames.back().start || t<frames.front().start)
            return legato && loop>0 && frames.back().legato.any() ? &frames.back() : nullptr;
        auto f=lookup(t);
        if (!f || (legato ? f->legato : f->held).any() || !fill || cycle<=0) return f;
        return lookup(frames.front().start+std::fmod(t-frames.front().start,cycle));
    }

    // Interpolate a continuous audio-derived guide at recording time `t`.
    // Returns false (gate=0) outside active guide segments (> 50 ms gap between frames).
    bool guideAt(double t, GuideFrame &out) const {
        out = {t, NAN, 0.f, 0.f};
        if (!std::isfinite(t) || guide.empty()) return false;
        t = localTime(t);
        if (t < guide.front().at || t > guide.back().at) return false;
        auto next = std::upper_bound(guide.begin(), guide.end(), t,
            [](double time, const GuideFrame &g) { return time < g.at; });
        if (next == guide.begin()) { out = guide.front(); return true; }
        const auto &a = *(next - 1);
        if (next == guide.end()) { out = a; return true; }
        const auto &b = *next;
        const double span = b.at - a.at;
        if (span > 0.05) return false; // Gap between separate drops/phrases.
        const float u = span > 1e-9 ? float((t - a.at) / span) : 0.f;
        out.at = t;
        out.gate = a.gate + u * (b.gate - a.gate);
        out.formant = a.formant + u * (b.formant - a.formant);
        if (std::isfinite(a.pitch) && std::isfinite(b.pitch) && std::abs(b.pitch - a.pitch) < 6.f)
            out.pitch = a.pitch + u * (b.pitch - a.pitch);
        else
            out.pitch = std::isfinite(a.pitch) ? a.pitch : b.pitch;
        return true;
    }
};
