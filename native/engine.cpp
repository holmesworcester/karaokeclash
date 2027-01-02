// The PipeWire/JACK graph supplies planar 48 kHz audio. This callback never
// enters Python, allocates, decodes a file, takes a mutex or waits for the GPU.
#include "FourMixer.h"
#include "StageFeed.h"
#include "TakeRing.h"
#include "DjEffects.h"
#include "StudioDrums.h"
#include "PartialSynth.h"
#include "TempoWarp.h"
#include "CharacterGate.h"
#include "character.h"
#include "TestSinger.h"
#include "Overdub.h"
#include <chrono>
#include <cstring>
#include <ctime>
#include <fstream>
#include <jack/jack.h>
#include <vector>
using namespace karaoke_four;
static inline bool validLane(int lane) { return lane >= 0 && lane < int(lanes); }
static inline bool validSample(int id) { return id >= 0 && id < FourMixer::maxSamples; }
static inline float safeClamp(float v, float lo, float hi, float fallback) {
    return std::isfinite(v) ? std::clamp(v, lo, hi) : fallback;
}
static constexpr int maxBackingStems = 8;
struct BackingStem {
    std::vector<int16_t> pcm;
    bool isDrums = false;
    std::shared_ptr<ObpPartials> partials;
    std::shared_ptr<StemMidiScore> midi;
};
struct Recording {
    int id = 0;
    std::vector<int16_t> bed, guide;
    std::vector<BackingStem> stems;
};
static void setHarmony(BackingLine &harmonies, const int *rows, int count) {
    harmonies.clear();
    for (int i=0;i<count;++i,rows+=6) {
        double start=rows[0]*.001, end=rows[1]*.001;
        double phraseStart=(!harmonies.empty() && harmonies.back().end==start)
            ? harmonies.back().phraseStart : start;
        BackingInterval row{start,end,{},phraseStart,end};
        std::copy_n(rows+2,4,row.intervals.begin());
        harmonies.push_back(row);
    }
    for (size_t i=harmonies.size(); i>1; --i) {
        auto &previous=harmonies[i-2];
        const auto &next=harmonies[i-1];
        if (previous.end==next.start) previous.phraseEnd=next.phraseEnd;
    }
}

// A pane can follow the shared beat while reading a different recording.
struct SourceClock {
    SingerClock clip{};
    const Score *backingScore = nullptr;
    BackingLine harmonies;
    LeadPitch pitch;
    VocalKey key;
    double origin = 0, first = 0, bars = 0, length = 0;
    double voiceStart = 0, voiceEnd = 0, albumBarOffset = 0;
    SingerClock measured{}; // The recording's own bar lines. A song played at its original tempo leaves the grid.
    bool same = false;
    void set(const double *p, const double *grid, int n, const int *rows, int count, const int *keys, int sectionCount,
             const float *sung = nullptr, int sungCount = 0) {
        pitch.set(sung, sungCount);
        key.root=unsigned(p[9]);
        key.sections.clear();
        for (int i=0;i<sectionCount;++i,keys+=3)
            key.sections.push_back({keys[0]*.001,keys[1]*.001,unsigned(keys[2])});
        setHarmony(harmonies, rows, count);
        clip = {p[0], p[1], p[2], p[3], 0, 1, {}};
        clip.grid(grid, n);
        origin = p[4];
        voiceStart = p[5];
        voiceEnd = p[6];
        same = p[7] != 0;
        albumBarOffset = p[8];
        measured = clip;
        if (p[10] >= 2) measured.grid(p + 11, int(p[10]));
        first = clip.bar(clip.start);
        bars = clip.bar(clip.end) - first;
        if (std::round(bars) > 0 && std::abs(bars - std::round(bars)) < .00005)
            bars = std::round(bars);
        length = clip.end - clip.start;
        if (!std::isfinite(length) || length <= 0 || !std::isfinite(bars) || bars <= 0) {
            length = 0;
            bars = 0;
        }
    }
    double global(double t) const {
        if (!(length > 0) || !(bars > 0) || !std::isfinite(t)) return origin;
        double laps = std::floor(t / length);
        return origin + laps * bars + clip.bar(clip.start + (t - laps * length)) - first;
    }
    double local(double beat) const {
        if (!(length > 0) || !(bars > 0) || !std::isfinite(beat)) return 0.;
        double phase = beat - origin;
        return clip.seconds(first + (phase - bars * std::floor(phase / bars))) - clip.start;
    }
};
struct PanePlan {
    SourceClock current, next;
    double boundary;
};
struct Track {
    std::shared_ptr<const Recording> audio;
    int64_t start = 0, end = 0;
    bool loop = false;
    double bpm = 120;
    int64_t voiceStart = 0, voiceEnd = INT64_MAX;
    SourceClock clock;
    std::atomic<int> lane{-1};
    std::atomic<bool> backingEnabled{true};
    bool recordedBacking = true, carrierBacking = false;
    int id = 0;
    // Internal time is measured in 120 BPM frames so a queued bar boundary
    // survives live tempo edits and switches between recordings.
    double safeBpm() const { return std::isfinite(bpm) && bpm > 0 ? bpm : 120.; }
    double ticks(double sourceFrame) const {
        if (!(clock.length > 0) || !(clock.bars > 0)) return sourceFrame * safeBpm() / 120.;
        return (clock.global(sourceFrame/48000.) - clock.origin) * 96000.;
    }
    double launchTicks(int64_t frame) const {
        double exact = ticks(frame);
        if (!(clock.length > 0) || !(clock.bars > 0)) return exact;
        // The control API addresses 48 kHz recording samples. Recover a
        // musical subdivision when that sample is its nearest representation.
        double origin = clock.origin*96000.;
        double subdivision = std::round((origin+exact)/6000.)*6000. - origin;
        return std::abs(sourceFrame(subdivision)-frame) <= .501 ? subdivision : exact;
    }
    double sourceFrame(double ticks) const {
        if (!(clock.length > 0) || !(clock.bars > 0)) return ticks * 120. / safeBpm();
        double bar = ticks / 96000.;
        double laps = std::floor(bar / clock.bars);
        return 48000. * (laps*clock.length +
            clock.clip.seconds(clock.first + bar - laps*clock.bars) - clock.clip.start);
    }
    bool vocalAt(int64_t pos) const { return pos >= voiceStart && pos < voiceEnd; }
};
struct Timeline {
    std::shared_ptr<Track> current, next;
    double origin = 0, boundary = INFINITY, offset = 0;
    double seek = 0;
    unsigned revision = 0;
    bool launched(double frame) const { return next && frame + 1e-7 >= boundary; }
    void seekTo(int64_t frame) {
        seek = origin + current->ticks(frame);
        ++revision;
    }
};
struct Engine {
    FourMixer mix;
    StudioDrums studioDrums;
    DjEffects dj;
    // One post-DJ stereo fader for the whole desk, including queued songs.
    std::atomic<float> backingVolume{1}, backingPeak{0};
    float backingGain = -1;  // Owned by the audio thread.
    // The room's volume. It comes before the output ceiling, so that turning it down leaves the ceiling nothing to squash.
    std::atomic<float> masterVolume{1}, outputPeak{0};
    float masterGain = -1;  // Owned by the audio thread.
    std::atomic<uint32_t> mutedStems{0};
    std::array<float, maxBackingStems> stemGain{-1.f, -1.f, -1.f, -1.f, -1.f, -1.f, -1.f, -1.f};
    std::array<StemPartialSynth, maxBackingStems> stemSynths;
    std::vector<std::unique_ptr<VocalPart>> voices;
    CharacterLane characters[4];
    CharacterGate characterGates[4];
    jack_client_t *client = nullptr;
    jack_port_t *in[4]{}, *out[4]{};  // Left, right, and the two of them in mono twice.
    std::atomic<unsigned> xruns{0}, period{0};
    // The most processor time one callback used and the longest wait between two since the desk last read them.
    std::atomic<unsigned> slowestUs{0}, gapUs{0};
    std::chrono::steady_clock::time_point lastCallback{};
    std::atomic<bool> offline{false}, playing{false}, guide{false};
    // Only the control thread owns or retires plans. The callback reads an
    // immutable plan and splits a render block at its exact launch frame.
    std::atomic<Timeline *> timeline{nullptr};
    std::shared_ptr<Track> staged;
    std::shared_ptr<Recording> stagedAudio;
    int serial = 0;
    std::atomic<unsigned> readers{0}, lastRevision{0};
    std::atomic<double> elapsed{0}, roomBpm{0};
    TempoWarp backingWarp, guideWarp, singerWarp[lanes], stemWarp[maxBackingStems];
    std::vector<std::unique_ptr<Timeline>> plans;
    void publish(Timeline plan) {
        plans.push_back(std::make_unique<Timeline>(std::move(plan)));
        timeline.store(plans.back().get());
    }
    double frame(const Timeline &p) const { return lastRevision.load() == p.revision ? elapsed.load() : p.seek; }
    Timeline currentTimeline(bool takeQueued = false) const {
        auto *p = timeline.load();
        if (!p)
            return {};
        Timeline plan = *p;
        if (plan.next && (takeQueued || plan.launched(frame(plan)))) {
            plan.current = plan.next;
            plan.origin = plan.boundary - plan.offset;
        }
        plan.next.reset();
        return plan;
    }
    std::atomic<unsigned> testing{0}, mutedBackings{0};
    std::atomic<TestSinger *> singers[4]{};
    std::atomic<PanePlan *> pane[4]{};
    std::array<std::unique_ptr<PanePlan>, lanes> paneOwners;
    std::vector<std::unique_ptr<PanePlan>> retiredPanes;
    std::array<std::unique_ptr<MicEnvelope>, lanes> envelopes;
    std::vector<std::unique_ptr<MicEnvelope>> retiredEnvelopes;
    std::array<std::unique_ptr<ScoredVst>, lanes> instruments;
    std::vector<std::unique_ptr<ScoredVst>> retiredInstruments;
    // The newest of each mic, and the one it still sounds through while that starts.
    std::array<std::unique_ptr<PluginVoice>, lanes> plugins, olderPlugins;
    uint64_t framesHeard = 0;
    std::vector<std::unique_ptr<PluginVoice>> retiredPlugins;
    std::atomic<const WordPlan *> words[lanes]{};
    std::array<std::unique_ptr<const WordPlan>, lanes> wordOwners;
    std::vector<std::unique_ptr<const WordPlan>> retiredWords;
    std::unique_ptr<const DrumPattern> drumOwner;
    std::vector<std::unique_ptr<const DrumPattern>> retiredDrums;
    std::array<int, 2> singing[lanes][Holdable::stages]; // The audio thread's plan and window at each stage.
    std::array<std::unique_ptr<TestSinger>, lanes> current;
    std::vector<std::unique_ptr<TestSinger>> retired;
    std::array<std::unique_ptr<Sample>, FourMixer::maxSamples> sampleOwners;
    std::vector<std::unique_ptr<Sample>> retiredSamples;
    double clock = 0;
    TakeRing takes;
    Overdub overdub;
    stage::Feed feed;
    const Score *carrier(const char *id) const {
        if (!id || !*id) return nullptr;
        auto it = mix.scores.find(id);
        if (it == mix.scores.end()) return nullptr;
        if (it->second.playable() || it->second.voices.load()) return &it->second;
        for (const auto &variant : it->second.versions)
            if (variant.load()) return &it->second;
        return nullptr;
    }
    const SourceClock *paneSource(unsigned lane, const Track &t, double bar) const {
        auto *schedule = pane[lane].load();
        if (!schedule || !(t.clock.length > 0)) return nullptr;
        return bar >= schedule->boundary ? &schedule->next : &schedule->current;
    }
    Engine() {
        mix.prepare(48000);
        mix.ears = feed.ears;
        for (auto &lane : singing)
            for (auto &sung : lane) sung = {0, -1};
    }
    ~Engine() {
        if (client)
            jack_client_close(client);
    }
    // `stems` is only for an offline bounce: ten zeroed channels of `frames`, a stereo
    // pair for each mic's return and then the backing after its fader.
    void render(const float *const *input, float *left, float *right, unsigned frames, float *stems = nullptr) {
        readers.fetch_add(1);
        auto *plan = timeline.load();
        unsigned rev = plan ? plan->revision : 0;
        const bool jumped = plan && rev != lastRevision.load();
        if (jumped)
            clock = plan->seek;
        float musicPeak = 0, loudest = 0;
        const bool sung = playing.load();
        TakeRing::Mark heardFrom;
        for (unsigned at = 0; at < frames;) {
            bool launched = plan && plan->launched(clock);
            auto *t = plan ? (launched ? plan->next : plan->current).get() : nullptr;
            double ticks = plan ? std::max(0., clock - (launched ? plan->boundary-plan->offset : plan->origin)) : 0;
            bool run = t && playing.load();
            const double globalBpm = roomBpm.load();
            double tempo = (std::isfinite(globalBpm) && globalBpm > 0) ? globalBpm : (t ? t->safeBpm() : 120.);
            double step = tempo / 120.;
            auto size = std::min(quantum, frames - at);
            auto until = [&](double distance) {
                if (!std::isfinite(distance)) return size;
                const double steps = std::ceil(distance/step - 1e-7);
                if (!std::isfinite(steps)) return size;
                return unsigned(std::clamp(steps, 1., double(size)));
            };
            if (run && !launched && plan->next)
                size = until(plan->boundary - clock);
            double local = 0, pos = 0, speed = 1, place = ticks;
            double bar = ticks/96000. + (t ? t->clock.origin : 0);
            if (t) {
                double length = t->end - t->start;
                if (!(length > 0)) { playing = false; run = false; }
                local = t->sourceFrame(ticks);
                if (std::abs(local-std::round(local)) < 1e-6) local = std::round(local);
                pos = length > 0 ? (t->start + (t->loop ? std::fmod(local, length) : std::min(local, length))) : t->start;
                if (t->loop && length > 0) place = std::fmod(ticks, std::max(1., t->ticks(length)));
                if (!at) heardFrom = {pos/48000., place, step, t->id};
                if (!at) feed.tick(bar, tempo/240., run && pos < t->end, jumped);
                if (run && pos >= t->end) { playing = false; run = false; }
                if (run) {
                    // Split at every slope change in the recording-to-room map.
                    double next = t->ticks((std::floor(local/length) + 1)*length);
                    if (t->clock.length > 0 && t->clock.bars > 0 && !t->clock.clip.bars.empty()) {
                        double phase = t->clock.clip.bar(pos/48000.);
                        double scale = t->clock.clip.subdivisions;
                        double edge = t->clock.clip.seconds((std::floor(phase*scale+1e-8)+1)/scale)*48000.;
                        next = std::min(next, t->ticks(local + edge - pos));
                    }
                    size = until(next - ticks);
                    speed = (t->sourceFrame(ticks + step*size) - local)/size;
                    if (!std::isfinite(speed) || speed <= 0) speed = 1.;
                    mix.bpm = tempo;
                    mix.time = pos / 48000.;
                }
            }
            if (run && t->clock.length > 0 && t->clock.bars > 0) {
                for (auto &lane : pane) {
                    auto *schedule = lane.load();
                    if (!schedule) continue;
                    // Effects following another pane must see its launch and
                    // loop wrap on the same sample as that pane's test singer.
                    if (bar < schedule->boundary && std::isfinite(schedule->boundary))
                        size = until((schedule->boundary-bar)*96000.);
                    auto &source = bar >= schedule->boundary ? schedule->next : schedule->current;
                    if (source.bars > 0 && source.length > 0) {
                        double laps = std::floor((bar-source.origin)/source.bars + 1e-10);
                        size = until((source.origin + (laps+1)*source.bars-bar)*96000.);
                    }
                }
            }
            if (run) {
                // A word starts and ends on its own sample, wherever that falls in this callback.
                const WordPlan *plans[lanes];
                for (unsigned j = 0; j < lanes; ++j) {
                    auto *plan = words[j].load();
                    if (plan && plan->recording != t->audio->id) plan = nullptr;
                    plans[j] = plan;
                    const auto *source = paneSource(j, *t, bar);
                    const double seconds = source ? source->clip.start + source->local(bar) : pos/48000.;
                    const double rate = (source ? source->clip.secondsPerBar(seconds)*tempo/240. : speed)/48000.;
                    // Echoes don't cross a seek, a loop's wrap or a change of song.
                    auto &lane = mix.lane[j];
                    if (!(std::abs(seconds - lane.expected) < .02)) lane.throws.cut();
                    // Leave the lane alone until it has words, or while it still holds one.
                    const int serial = plan ? plan->serial : 0;
                    lane.look();
                    for (int stage = 0; stage < Holdable::stages; ++stage) {
                        auto &sung = singing[j][stage];
                        if (!plan && sung[1] < 0) continue;
                        const double at = seconds - lane.lag(stage)*48000*rate;
                        double left = INFINITY;
                        const int window = plan ? plan->at(at, left) : -1;
                        if (sung[0] != serial || sung[1] != window) {
                            lane.enter(stage, window < 0 ? nullptr : &plan->windows[window], 48000);
                            sung[0] = serial;
                            sung[1] = window;
                        }
                        if (!std::isfinite(left) || !(rate > 0)) continue;
                        const double samples = std::ceil(left/rate - 1e-7);
                        if (samples < .06*48000 && stage != Holdable::level) {
                            double unused;
                            const int next = plan->at(at + left, unused);
                            lane.expect(stage, next < 0 ? nullptr : &plan->windows[next]);
                        }
                        size = unsigned(std::clamp(samples, 1., double(size)));
                    }
                    lane.looked();
                    lane.expected = seconds;
                }
                for (unsigned j = 0; j < lanes; ++j) {
                    const auto *source = paneSource(j, *t, bar);
                    auto &lane = mix.lane[j];
                    lane.expected += size/48000.*(source ?
                        source->clip.secondsPerBar(lane.expected)*tempo/240. : speed);
                    // Aim a word's ramps at the end of this block.
                    if (const int window = singing[j][Holdable::level][1]; plans[j] && window >= 0)
                        plans[j]->windows[window].slide(lane.expected - lane.lag(Holdable::level));
                }
            }
            mix.roomBar = run ? bar : NAN;
            mix.recordedBar = NAN;
            if (run && t->clock.length > 0) {
                const auto &lines = t->clock.measured;
                mix.recordedBar = lines.bar(pos/48000.);
                mix.barStep = speed/48000./lines.secondsPerBar(pos/48000.);
            }
            unsigned test = testing.load();
            for (unsigned j = 0; j < lanes; ++j) {
                auto *schedule = pane[j].load();
                bool independent = schedule && t && t->clock.length > 0;
                auto phaseAt = [&](unsigned k, const SourceClock *&source) {
                    double beat = bar + k * step / 96000.;
                    source = beat >= schedule->boundary ? &schedule->next : &schedule->current;
                    return source->local(beat);
                };
                const SourceClock *source = nullptr;
                double phase = independent ? phaseAt(0, source) : 0;
                mix.sourceTime[j] = independent ? source->clip.start + phase : -1;
                mix.scoreBar[j] = run && t->clock.length ?
                    (independent ? source->clip.bar(source->clip.start+phase) : t->clock.clip.bar(pos/48000.)) : NAN;
                mix.albumBar[j] = mix.scoreBar[j] + (independent ? source->albumBarOffset : t ? t->clock.albumBarOffset : 0);
                const SourceClock *clip = independent ? source : t ? &t->clock : nullptr;
                mix.clipKey[j] = run && clip && clip->key.root ? &clip->key : nullptr;
                mix.clipHarmony[j] = run && clip ? &clip->harmonies : nullptr;
                mix.clipPitch[j] = run && clip ? &clip->pitch : nullptr;
                mix.clipScore[j] = clip ? clip->backingScore : nullptr;
                mix.clipTime[j] = independent ? source->clip.start + phase : pos/48000.;
                mix.clipSpeed[j] = independent ? source->clip.secondsPerBar(mix.clipTime[j])*tempo/240. : speed;
                if (test & (1u << j)) {
                    auto *singer = singers[j].load();
                    for (unsigned k = 0; k < size; ++k) {
                        float sample = 0;
                        if (run && singer) {
                            const SourceClock *part = nullptr;
                            double phase = independent ? phaseAt(k, part) : (local+k*speed)/48000.;
                            bool audible = independent ? (part->voiceStart <= part->clip.start+phase &&
                                part->clip.start+phase < part->voiceEnd) : t->vocalAt(std::llround(pos+k*speed));
                            if (audible) {
                                const auto &clip = independent ? part->clip : singer->backing;
                                bool same = independent ? part->same : singer->same;
                                double secs = singer->position(phase, clip, same);
                                double rate = singer->lyrics.secondsPerBar(secs) * tempo / 240.;
                                singerWarp[j].read<1>(singer->pcm.data(), 0, singer->pcm.size(),
                                                      secs*48000., rate, &sample);
                                sample /= 32768.f;
                            } else singerWarp[j].audio = nullptr;
                        }
                        mix.captured[j][k] = sample;
                    }
                } else if (run && overdub.read(j, t->id, place, step, mix.captured[j], size)) {
                } else if (run && input && input[j] && !(overdub.hushed.load() & (1u << j)))
                    std::copy_n(input[j] + at, size, mix.captured[j]);
                else
                    std::fill_n(mix.captured[j], size, 0);
            }
            const int owner = run ? t->lane.load() : -1;
            const bool audibleBed = run && t->backingEnabled.load() &&
                (owner < 0 || !(mutedBackings.load() & (1u << owner)));
            bool needRealCarrier = false;
            if (run && t && t->audio) {
                for (unsigned j = 0; j < lanes; ++j) {
                    const auto &l = mix.lane[j];
                    if (l.voice.load() == realVocoder ||
                        (l.revoice.ring > 0 && l.oldVoice == realVocoder) ||
                        (l.voiceSoon && l.nextVoice == realVocoder)) {
                        needRealCarrier = true;
                        break;
                    }
                }
            }
            RealCarrierBus realBus;
            realBus.clear();
            Block musicLeft{}, musicRight{}, recLeft{}, recRight{}, drumLeft{}, drumRight{};
            bool hasDrumStem = false, drumsAudible = false, separateDrums = false;
            const bool mixRecorded = audibleBed && t->recordedBacking;
            if (run && t && t->audio && (mixRecorded || needRealCarrier)) {
                const size_t nStems = std::min(t->audio->stems.size(), size_t(maxBackingStems));
                if (nStems > 0) {
                    const uint32_t mask = mutedStems.load(std::memory_order_relaxed);
                    constexpr float stemStep = 1.f / 480.f;  // 10 ms clickless mute/unmute ramp at 48 kHz
                    const auto *drumPat = studioDrums.pattern.load(std::memory_order_acquire);
                    if (needRealCarrier) realBus.stemCount = unsigned(nStems);
                    if (!mixRecorded) stemGain.fill(-1.f);
                    for (size_t s = 0; s < nStems; ++s) {
                        const auto &st = t->audio->stems[s];
                        const float target = (mask & (1u << s)) ? 0.f : 1.f;
                        if (mixRecorded && stemGain[s] < 0.f) stemGain[s] = target;
                        const int64_t stemEnd = std::min(t->end, int64_t(st.pcm.size() / 2));
                        if (st.isDrums) {
                            if (mixRecorded) hasDrumStem = true;
                            if (needRealCarrier) realBus.drumMask |= (1u << s);
                        }
                        const float userGain = st.isDrums
                            ? 1.f
                            : std::clamp(stemSynths[s].targetGain.load(std::memory_order_relaxed), 0.f, 2.f);
                        const bool hasSource = (st.partials && st.partials->valid()) || (st.midi && st.midi->valid());
                        const int smode = stemSynths[s].targetMode.load(std::memory_order_relaxed);
                        const bool useSynth = !st.isDrums && !stemSynths[s].isIdle()
                            && (hasSource || smode == kModeToneXY || smode == kModeTimbreAB || smode == kModeDirect);
                        if (useSynth) {
                            Block sL{}, sR{}, gArr{};
                            bool anyRead = false;
                            for (unsigned i = 0; i < size; ++i) {
                                if (mixRecorded) stemGain[s] += std::clamp(target - stemGain[s], -stemStep, stemStep);
                                gArr[i] = mixRecorded ? stemGain[s] * userGain : 0.f;
                                if ((gArr[i] > 1e-6f || needRealCarrier) && stemEnd > t->start) {
                                    float stereo[2];
                                    stemWarp[s].read<2>(st.pcm.data(), t->start, stemEnd, pos + i*speed, speed, stereo);
                                    sL[i] = stereo[0] / 32768.f;
                                    sR[i] = stereo[1] / 32768.f;
                                    anyRead = true;
                                }
                            }
                            if (anyRead) {
                                stemSynths[s].processBlock(
                                    st.partials.get(), st.midi.get(),
                                    sL.data(), sR.data(), sL.data(), sR.data(),
                                    size, pos, speed, tempo, drumPat);
                                for (unsigned i = 0; i < size; ++i) {
                                    if (needRealCarrier) {
                                        realBus.stemMid[s][i] = 0.5f * (sL[i] + sR[i]);
                                        realBus.stemSide[s][i] = 0.5f * (sR[i] - sL[i]);
                                    }
                                    if (gArr[i] > 1e-6f) {
                                        recLeft[i] += gArr[i] * sL[i];
                                        recRight[i] += gArr[i] * sR[i];
                                    }
                                }
                            }
                        } else {
                            for (unsigned i = 0; i < size; ++i) {
                                if (mixRecorded) stemGain[s] += std::clamp(target - stemGain[s], -stemStep, stemStep);
                                const bool wantMix = mixRecorded && stemGain[s] > 1e-6f;
                                if ((wantMix || needRealCarrier) && stemEnd > t->start) {
                                    float stereo[2];
                                    stemWarp[s].read<2>(st.pcm.data(), t->start, stemEnd, pos + i*speed, speed, stereo);
                                    const float lVal = stereo[0] / 32768.f;
                                    const float rVal = stereo[1] / 32768.f;
                                    if (needRealCarrier) {
                                        realBus.stemMid[s][i] = 0.5f * (lVal + rVal);
                                        realBus.stemSide[s][i] = 0.5f * (rVal - lVal);
                                    }
                                    if (wantMix) {
                                        const float g = stemGain[s] * userGain;
                                        if (st.isDrums) {
                                            drumLeft[i] += g * lVal;
                                            drumRight[i] += g * rVal;
                                            drumsAudible = true;
                                        } else {
                                            recLeft[i] += g * lVal;
                                            recRight[i] += g * rVal;
                                        }
                                    }
                                }
                            }
                        }
                        if (mixRecorded && st.isDrums && target > 0.5f) drumsAudible = true;
                    }
                } else {
                    if (!mixRecorded) stemGain.fill(-1.f);
                    for (unsigned i = 0; i < size; ++i) {
                        double cursor = pos + i*speed;
                        float stereo[2];
                        backingWarp.read<2>(t->audio->bed.data(), t->start, t->end, cursor, speed, stereo);
                        const float lVal = stereo[0] / 32768.f;
                        const float rVal = stereo[1] / 32768.f;
                        if (needRealCarrier) {
                            realBus.bedMid[i] = 0.5f * (lVal + rVal);
                            realBus.bedSide[i] = 0.5f * (rVal - lVal);
                        }
                        if (mixRecorded) {
                            recLeft[i] += lVal;
                            recRight[i] += rVal;
                        }
                    }
                    if (needRealCarrier) realBus.hasBed = true;
                }
            } else {
                stemGain.fill(-1.f);
            }
            for (unsigned c = 0; c < 2*lanes; ++c)
                mix.returns[c/2][c%2] = stems ? stems + c*frames + at : nullptr;
            mix.frame = framesHeard + at;
            mix.renderCaptured(
                left + at, right + at, size,
                [this](unsigned i, float *p, unsigned n) {
                    characterGates[i].process(characters[i], p, n, mix.lane[i].roomFloor);
                }, test,
                audibleBed && t->carrierBacking ? owner : -1, musicLeft, musicRight,
                needRealCarrier ? &realBus : nullptr);
            if (mixRecorded) {
                for (unsigned i = 0; i < size; ++i) {
                    musicLeft[i] += recLeft[i];
                    musicRight[i] += recRight[i];
                }
                if (guide.load() && !t->audio->guide.empty()) {
                    for (unsigned i = 0; i < size; ++i) {
                        double cursor = pos + i*speed;
                        if (t->vocalAt(std::llround(cursor))) {
                            float gStereo[2];
                            guideWarp.read<2>(t->audio->guide.data(), std::max(t->start, t->voiceStart),
                                              std::min<int64_t>(t->voiceEnd, t->audio->guide.size()/2),
                                              cursor, speed, gStereo);
                            left[at+i] += .8f*gStereo[0]/32768.f;
                            right[at+i] += .8f*gStereo[1]/32768.f;
                        }
                    }
                }
                if (hasDrumStem) {
                    separateDrums = true;
                    studioDrums.process(drumLeft.data(), drumRight.data(), size, pos, speed,
                                        drumsAudible);
                    for (unsigned i = 0; i < size; ++i) {
                        musicLeft[i] += drumLeft[i];
                        musicRight[i] += drumRight[i];
                    }
                }
            }
            if (!separateDrums) {
                studioDrums.process(musicLeft.data(), musicRight.data(), size, pos, speed,
                                    audibleBed && t->recordedBacking);
            }
            dj.process(musicLeft.data(), musicRight.data(), size);
            mix.played = 0;
            if (audibleBed) {
                // Meter before gain. Muting keeps the DJ and MIDI clocks moving
                // and leaves the separate guide, live and test vocal paths alone.
                const float target = backingVolume.load() * mix.restGain();
                if (backingGain < 0) backingGain = target;
                constexpr float stepGain = 1.f / 240;  // 5 ms per unity at 48 kHz
                for (unsigned i = 0; i < size; ++i) {
                    backingGain += std::clamp(target - backingGain, -stepGain, stepGain);
                    musicPeak = std::max({musicPeak, std::abs(musicLeft[i]), std::abs(musicRight[i])});
                    mix.played += backingGain*backingGain * (musicLeft[i]*musicLeft[i] + musicRight[i]*musicRight[i]) / (2*size);
                    left[at+i] += backingGain * musicLeft[i];
                    right[at+i] += backingGain * musicRight[i];
                    if (stems) {
                        stems[2*lanes*frames + at+i] = backingGain * musicLeft[i];
                        stems[(2*lanes+1)*frames + at+i] = backingGain * musicRight[i];
                    }
                }
            } else {
                backingGain = -1;
            }
            if (run && audibleBed) {
                for (unsigned i = 0; i < size; ++i) {
                    musicLeft[i] *= backingGain;
                    musicRight[i] *= backingGain;
                }
                feed.music.add(musicLeft.data(), musicRight.data(), size, bar, step/96000., 1, 0);
            }
            if (run) clock += size * step;
            const float volume = masterVolume.load();
            if (masterGain < 0) masterGain = volume;
            for (unsigned i = 0; i < size; ++i) {
                masterGain += std::clamp(volume - masterGain, -1.f / 240, 1.f / 240);
                left[at+i] *= masterGain;
                right[at+i] *= masterGain;
            }
            mix.limiter.finishMix(left + at, right + at, size, mix.master);
            for (unsigned i = 0; i < size; ++i)
                loudest = std::max({loudest, std::abs(left[at+i]), std::abs(right[at+i])});
            at += size;
        }
        framesHeard += frames;
        takes.add(input, left, right, frames, sung && playing.load(), jumped, heardFrom);
        backingPeak.store(std::max(musicPeak, backingPeak.load() * .95f));
        outputPeak.store(std::max(loudest, outputPeak.load() * .95f));
        elapsed.store(clock);
        lastRevision.store(rev);
        readers.fetch_sub(1);
    }
};
static int callback(jack_nframes_t n, void *arg) {
    auto &e = *static_cast<Engine *>(arg);
    using Clock = std::chrono::steady_clock;
    const auto started = Clock::now();
    // Processor time leaves out any moment the machine gave this thread's core to other work.
    const auto worked = [] {
        timespec t{};
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
        return std::chrono::seconds(t.tv_sec) + std::chrono::nanoseconds(t.tv_nsec);
    };
    const auto before = worked();
    const auto longest = [](std::atomic<unsigned> &value, Clock::duration span) {
        const unsigned us = std::chrono::duration_cast<std::chrono::microseconds>(span).count();
        if (us > value.load()) value = us;
    };
    if (e.lastCallback != Clock::time_point{}) longest(e.gapUs, started - e.lastCallback);
    e.lastCallback = started;
    const float *inputs[4];
    for (unsigned i = 0; i < 4; i++)
        inputs[i] = static_cast<float *>(jack_port_get_buffer(e.in[i], n));
    float *out[4];
    for (unsigned i = 0; i < 4; i++)
        out[i] = static_cast<float *>(jack_port_get_buffer(e.out[i], n));
    e.render(inputs, out[0], out[1], n);
    for (unsigned i = 0; i < n; i++)
        out[2][i] = out[3][i] = .5f * (out[0][i] + out[1][i]);
    longest(e.slowestUs, worked() - before);
    return 0;
}
// Load the plug-in a voice needs on the control thread, before the audio thread can select it.
static void prepareVoice(Engine *e, int lane, int voice) {
    auto &effect = e->mix.lane[lane].effect;
    if (namedVoice(voice)) {
        const auto engine=e->mix.voicePresets[firstVoicePreset-voice].engine;
        if (usesTal(engine) || engine==BuilderEngine::Chorale)
            effect.prepareBuilderPlugin(engine==BuilderEngine::Chorale);
    }
    if (voice==chorale) effect.prepareChorale();
}
extern "C" {
Engine *desk_new() { return new Engine(); }
void desk_free(Engine *e) { delete e; }
const char *desk_open(Engine *e) {
    if (e->client)
        return e->offline ? "Audio server disconnected. Reopen the desk." : nullptr;
    jack_status_t status{};
    auto *c = jack_client_open("Karaoke Playground 4", JackNoStartServer, &status);
    if (!c)
        return "Cannot open the PipeWire JACK graph.";
    if (jack_get_sample_rate(c) != 48000) {
        jack_client_close(c);
        return "Set the audio graph to 48000 Hz.";
    }
    for (int i = 0; i < 4; i++)
        e->in[i] = jack_port_register(c, ("mic_" + std::to_string(i + 1)).c_str(),
                                      JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    for (int i = 0; i < 4; i++)
        e->out[i] = jack_port_register(c, std::array{"left", "right", "mono_1", "mono_2"}[i],
                                       JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    if (std::count(e->in, e->in + 4, nullptr) || std::count(e->out, e->out + 4, nullptr)) {
        std::fill_n(e->in, 4, nullptr);
        std::fill_n(e->out, 4, nullptr);
        jack_client_close(c);
        return "Could not register the eight audio ports.";
    }
    jack_set_process_callback(c, callback, e);
    jack_set_xrun_callback(
        c,
        [](void *arg) {
            ++static_cast<Engine *>(arg)->xruns;
            return 0;
        },
        e);
    jack_set_buffer_size_callback(
        c,
        [](jack_nframes_t n, void *arg) {
            static_cast<Engine *>(arg)->period = n;
            return 0;
        },
        e);
    jack_on_shutdown(c, [](void *arg) { static_cast<Engine *>(arg)->offline = true; }, e);
    e->period = jack_get_buffer_size(c);
    if (jack_activate(c)) {
        std::fill_n(e->in, 4, nullptr);
        std::fill_n(e->out, 4, nullptr);
        jack_client_close(c);
        return "Could not activate audio.";
    }
    e->client = c;
    return nullptr;
}
const char **desk_ports(Engine *e, int capture) {
    if (!e || !e->client) return nullptr;
    return jack_get_ports(e->client, nullptr, JACK_DEFAULT_AUDIO_TYPE,
                          capture ? JackPortIsOutput : JackPortIsInput);
}
void desk_ports_free(const char **p) {
    if (p)
        jack_free(p);
}
int desk_route(Engine *e, int capture, int i, const char *name) {
    if (!e || !e->client || !name || i < 0 || i >= 4) return -1;
    auto port = capture ? e->in[i] : e->out[i];
    if (!port) return -1;
    auto self = jack_port_name(port);
    if (*name && jack_port_connected_to(port, name))
        return 0;
    if (!*name)
        return jack_port_connected(port) ? jack_port_disconnect(e->client, port) : 0;
    // Keep the working route if a controller selects a port that just disappeared.
    auto previous = jack_port_get_all_connections(e->client, port);
    int result = capture ? jack_connect(e->client, name, self) : jack_connect(e->client, self, name);
    if (previous) {
        for (unsigned j = 0; !result && previous[j]; ++j) {
            if (capture)
                jack_disconnect(e->client, previous[j], self);
            else
                jack_disconnect(e->client, self, previous[j]);
        }
        jack_free(previous);
    }
    return result;
}
int desk_status(Engine *e, int which) {
    if (which == 3) return e->slowestUs.exchange(0);
    if (which == 4) return e->gapUs.exchange(0);
    return which == 0 ? e->period.load() : which == 1 ? e->xruns.load() : e->offline.load();
}
// Settings that hold while a mic sings certain words. `spans` has the start and end of each window in
// recording seconds, `counts` how many of the `keys` and `values` belong to it. The keys and units are
// the desk's. An empty plan ends the last one. Returns 0 if a setting can't be held for a word.
int desk_words(Engine *e, int lane, const double *spans, const int *counts, int n,
               const char *const *keys, const float *values, const float *ends) {
    if (!e || !validLane(lane)) return 0;
    auto &l = e->mix.lane[lane];
    auto track = e->currentTimeline().current;
    std::unique_ptr<WordPlan> plan;
    if (n > 0 && track) {
        plan = std::make_unique<WordPlan>();
        plan->recording = track->audio->id;
        plan->serial = ++e->serial;
        for (int i = 0; i < n; ++i) {
            WordWindow window{spans[2*i], spans[2*i+1], {}};
            for (int k = 0; k < counts[i]; ++k, ++keys, ++values, ++ends) {
                Holdable *dial = nullptr;
                float value = *values, end = *ends;
                if (!std::strncmp(*keys, "tal.", 4)) {
                    auto &tal = l.effect.talPlugin();
                    dial = tal.dial(tal.parameterIndex(*keys + 4));
                } else if (!std::strncmp(*keys, "plugin.", 7)) {
                    const int index = std::atoi(*keys + 7);
                    // The mic owns these, so its words keep them while a plug-in starts again.
                    if (index >= 0 && index < int(l.pluginDials.size())) dial = &l.pluginDials[index];
                } else if (const auto *named = l.named(*keys)) {
                    dial = named->dial;
                    value = named->unit(value);
                    end = named->unit(end);
                }
                if (!dial || !std::isfinite(value) || !std::isfinite(end)) return 0;
                if (dial == &l.voice) prepareVoice(e, lane, int(value));
                window.holds[dial->stage].push_back({dial, value, end});
            }
            plan->windows.push_back(std::move(window));
        }
    }
    e->words[lane].store(plan.get());
    if (e->wordOwners[lane]) e->retiredWords.push_back(std::move(e->wordOwners[lane]));
    e->wordOwners[lane] = std::move(plan);
    return 1;
}
void desk_note(Engine *e, const char *id, double a, double b, int key) {
    if (!e || !id || key < 0 || key >= 128 || !std::isfinite(a) || !std::isfinite(b) || b <= a) return;
    e->mix.scores[id].notes.push_back({a, b, key});
}
void desk_bass_note(Engine *e, const char *id, double a, double b, int key) {
    if (!e || !id || key < 0 || key >= 128 || !std::isfinite(a) || !std::isfinite(b) || b <= a) return;
    e->mix.scores[id].bass.push_back({a,b,key});
}
void desk_lead_note(Engine *e, const char *id, double a, double b, int key) {
    if (!e || !id || key < 0 || key >= 128 || !std::isfinite(a) || !std::isfinite(b) || b <= a) return;
    e->mix.scores[id].lead.push_back({a,b,key});
}
void desk_score_unison(Engine *e, const char *id, float amount) {
    if (!e || !id) return;
    e->mix.scores[id].unison=safeClamp(amount,0.f,1.f,0.f);
}
// Where the words of a part start with a consonant, in the score's own seconds. Call it before a mic can select the part.
void desk_score_dips(Engine *e, const char *id, const double *times, int n) {
    if (!e || !id || !times || n < 0) return;
    auto &dips = e->mix.scores[id].dips;
    dips.assign(times, times + n);
    dips.erase(std::remove_if(dips.begin(), dips.end(), [](double t) { return !std::isfinite(t); }), dips.end());
    std::sort(dips.begin(), dips.end());
}
// Continuous [time_s, pitch_midi, gate_0_1, formant_st] guide frames extracted from an isolated original recording.
void desk_score_guide(Engine *e, const char *id, const float *frames, int n) {
    if (!e || !id || !frames || n < 0) return;
    auto &guide = e->mix.scores[id].guide;
    guide.clear();
    guide.reserve(size_t(n));
    for (int i = 0; i < n; ++i) {
        const float *row = frames + 4 * i;
        if (!std::isfinite(row[0])) continue;
        guide.push_back({double(row[0]), row[1], std::clamp(row[2], 0.f, 1.f),
                         std::isfinite(row[3]) ? std::clamp(row[3], -12.f, 12.f) : 0.f});
    }
    std::sort(guide.begin(), guide.end(), [](const Score::GuideFrame &a, const Score::GuideFrame &b) { return a.at < b.at; });
}
void desk_score_gains(Engine *e, const char *id, const float *gains) {
    if (!e || !id || !gains) return;
    auto &levels = e->mix.scores[id].gains;
    std::copy_n(gains, levels.size(), levels.begin());
}
void desk_score(Engine *e, const char *id, double loop, const int16_t *pcm, int n) {
    if (!e || !id) return;
    auto &s = e->mix.scores[id];
    s.loop = std::isfinite(loop) && loop >= 0 ? loop : 0.;
    s.compile(pcm && n > 0 ? pcm : nullptr, pcm && n > 0 ? n / 2 : 0);
    s.findSpeechRegister();
}
// Build once on the control thread, before any mic can select this immutable score.
int desk_builder_plugin(Engine *e, int lane, int chorale) {
    if (!e || !validLane(lane)) return 0;
    return e->mix.lane[lane].effect.prepareBuilderPlugin(chorale);
}
void desk_builder_score_shaped(Engine *e, const char *id, const double *notes, int n,
                        const double *effects, int count, const double *patches, double bpm, const double *bars, int m,
                        const double *partials,int partialCount, const double *points, int pointCount) {
    auto [entry, inserted]=e->mix.scores.try_emplace(id);
    if (!inserted) return;
    Score &s=entry->second;
    s.builder=std::make_unique<BuilderScore>();
    for (int i=0; i<pointCount; ++i)
        s.builder->envelope.push_back({points[2*i],float(points[2*i+1])});
    int partial=0;
    for (int i=0;i<n;++i) {
        auto p=notes+6*i;
        const float key=std::clamp(float(p[2]),0.f,127.f), from=std::clamp(float(p[3]),0.f,127.f);
        if (!std::isfinite(key) || !std::isfinite(from)) continue;
        s.builder->notes.push_back({p[0],p[1],key,from,float(p[4]),float(p[5])});
        s.notes.push_back({p[0],p[1],int(std::lround(key))});
        while (partial<partialCount && partials[5*partial]<=i) {
            const double *h=partials+5*partial++;
            if (h[0]==i && h[1]>=1 && h[1]<=64 && h[2]>=0 && h[2]<ClearVoice::bands &&
                    std::isfinite(float(h[3])) && std::isfinite(float(h[4])))
                s.builder->notes.back().partials.push_back({unsigned(h[1]),unsigned(h[2]),float(h[3]),float(h[4])});
        }
    }
    for (int i=0;i<count;++i) {
        auto p=effects+6*i;
        s.builder->effects.push_back({p[0],p[1],p[2],p[3],p[4],p[5]!=0, patches ? BuilderSound(patches+16*i) : BuilderSound{}});
    }
    s.builder->compile(); s.compile(); s.recordingGrid.bpm=bpm;
    s.recordingGrid.grid(bars, m);
}
void desk_builder_score_carrier(Engine *e, const char *id, const double *notes, int n,
                        const double *effects, int count, const double *patches, double bpm, const double *bars, int m,
                        const double *partials,int partialCount) {
    desk_builder_score_shaped(e,id,notes,n,effects,count,patches,bpm,bars,m,partials,partialCount,nullptr,0);
}
void desk_builder_score_voiced(Engine *e, const char *id, const double *notes, int n,
                        const double *effects, int count, const double *patches, double bpm, const double *bars, int m) {
    desk_builder_score_carrier(e,id,notes,n,effects,count,patches,bpm,bars,m,nullptr,0);
}
void desk_builder_score(Engine *e, const char *id, const double *notes, int n,
                        const double *effects, int count, double bpm, const double *bars, int m) {
    desk_builder_score_voiced(e,id,notes,n,effects,count,nullptr,bpm,bars,m);
}
void desk_backing_score_with_melody(Engine *e, const char *id, const char *written, const char *family,
                       const int *notes, int count, double duration, double bpm, double origin,
                       const double *bars, int n, double offsetBars, int keepWritten, int repeat, const float *pan,
                       const int *melody, int melodyCount) {
    auto [entry, inserted] = e->mix.scores.try_emplace(id);
    if (!inserted) return;
    Score &s = entry->second;
    s.backingFamily = family;
    if (pan) {
        std::copy_n(pan, s.pan.size(), s.pan.begin());
        s.stereo = std::any_of(s.pan.begin(), s.pan.end(), [](float p) { return p != 0; });
    }
    s.recordingGrid.bpm = bpm;
    s.recordingGrid.origin = origin;
    s.recordingGrid.grid(bars, n);
    for (int i=0; i<count; ++i) {
        int start = notes[i*3], end = notes[i*3+1], pitch = notes[i*3+2];
        if (start >= 0 && end > start && pitch >= 0 && pitch < 128)
            s.notes.push_back({start*.001, end*.001, pitch});
    }
    std::vector<Note> riff;
    if (const Score *source = e->carrier(written)) {
        auto fit = [&](const std::vector<Note> &part, bool cycle) {
            return s.project(part, *source, duration, offsetBars, cycle);
        };
        s.bass = fit(source->bass, repeat);
        if (keepWritten) {
            s.unison = source->unison;
            s.gains = source->gains;
            s.lead = fit(source->lead, false);
            auto accompaniment = fit(source->notes, repeat);
            s.notes.insert(s.notes.end(), accompaniment.begin(), accompaniment.end());
            riff = fit(source->upper, repeat);
        }
    }
    s.compile();
    if (melodyCount > 0) {
        // The separated singer supplies the glide line across changes of accompaniment.
        riff.clear();
        for (int i=0; i<melodyCount; ++i) {
            int a=melody[3*i], b=melody[3*i+1], key=melody[3*i+2];
            if (a>=0 && b>a && key>=0 && key<128) riff.push_back({a*.001,b*.001,key});
        }
        std::sort(riff.begin(),riff.end(),[](const Note &a,const Note &b){return a.start<b.start;});
    }
    if (!riff.empty()) s.upper.swap(riff);
    s.findSpeechRegister();
}
void desk_backing_score(Engine *e, const char *id, const char *written, const char *family,
                       const int *notes, int count, double duration, double bpm, double origin,
                       const double *bars, int n, double offsetBars, int keepWritten, int repeat, const float *pan) {
    desk_backing_score_with_melody(e,id,written,family,notes,count,duration,bpm,origin,bars,n,
                                  offsetBars,keepWritten,repeat,pan,nullptr,0);
}
void desk_score_variant(Engine *e, const char *primary, int slot, const char *alternate) {
    auto it = e->mix.scores.find(primary);
    if (it != e->mix.scores.end() && slot > 0 && slot <= int(it->second.versions.size()))
        it->second.versions[slot-1] = e->carrier(alternate);
}
// Publish a fully built per-singer score on the control thread. Audio readers
// can finish using an older chart while a corrected recording is published.
void desk_score_voice(Engine *e, const char *parent, int slot, const char *score,
                      const int *rows, int count) {
    auto &base = e->mix.scores[parent];
    auto voice = std::make_unique<VocalPart>();
    voice->slot = slot;
    voice->score = e->carrier(score);
    voice->next = base.voices.load();
    setHarmony(voice->harmonies, rows, count);
    e->voices.push_back(std::move(voice));
    base.voices.store(e->voices.back().get());
}
void desk_midi_version(Engine *e, int lane, int slot) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].midiVersion = slot;
}
void desk_sample(Engine *e, int id, const float *pcm, int n) {
    if (!e || !validSample(id) || !pcm || n < 0) return;
    auto next = std::make_unique<Sample>();
    next->rate = 48000;
    next->data.assign(pcm, pcm + n);
    e->mix.sampleSlots[id].store(next.get(), std::memory_order_release);
    if (e->sampleOwners[id]) e->retiredSamples.push_back(std::move(e->sampleOwners[id]));
    e->sampleOwners[id] = std::move(next);
}
int desk_tal_count(Engine *e,int lane) { return e && validLane(lane) ? e->mix.lane[lane].effect.talPlugin().parameterCount() : 0; }
const TalParameter *desk_tal_info(Engine *e,int lane,int index) {
    return e && validLane(lane) ? e->mix.lane[lane].effect.talPlugin().parameter(index) : nullptr;
}
const char *desk_tal_display(Engine *e,int lane,int index,float value) {
    return e && validLane(lane) ? e->mix.lane[lane].effect.talPlugin().display(index,value) : "";
}
void desk_tal_set(Engine *e,int lane,int index,float value) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].effect.talPlugin().setParameter(index,value);
}
// Publish complete snapshots. No allocation, unloading or locking on the render thread.
int desk_mic_envelope(Engine *e, int lane, const char *id, const double *points, int count) {
    if (!e || !validLane(lane) || count < 0 || (count && !points)) return 0;
    std::unique_ptr<MicEnvelope> next;
    if (id) {
        const auto *score = e->carrier(id);
        if (!score || !score->builder) return 0;
        next = std::make_unique<MicEnvelope>();
        next->score = score;
        next->points.reserve(count);
        for (int i = 0; i < count; ++i) {
            auto at = points[2*i], gain = points[2*i+1];
            if (!std::isfinite(at) || !(gain >= 0 && gain <= 4) ||
                (i && at < next->points.back().at)) return 0;
            next->points.push_back({at, float(gain)});
        }
    }
    e->mix.lane[lane].envelope.store(next.get());
    if (e->envelopes[lane]) e->retiredEnvelopes.push_back(std::move(e->envelopes[lane]));
    e->envelopes[lane] = std::move(next);
    return 1;
}
void desk_tal_tail(Engine *e, int lane, float ms) {
    if (e && validLane(lane) && std::isfinite(ms))
        e->mix.lane[lane].effect.tailMs = std::clamp(ms, 2.f, 2000.f);
}
// Loads the bundle just as desk_instrument would, without a desk. The desk asks
// from a process of its own, so a plug-in that crashes here takes nothing with it.
int desk_is_instrument(const char *path) {
    return path && ScoredVst(VstKind::Instrument).loadInstrument(path, 48000);
}
int desk_instrument(Engine *e, int lane, const char *path) {
    if (!e || !validLane(lane)) return 0;
    std::unique_ptr<ScoredVst> next;
    if (path && *path) {
        if (!e->mix.lane[lane].effect.talReady()) return 0;
        next = std::make_unique<ScoredVst>(VstKind::Instrument);
        if (!next->loadInstrument(path, 48000)) return 0;
    }
    e->mix.lane[lane].effect.instrument.store(next.get());
    if (e->instruments[lane]) e->retiredInstruments.push_back(std::move(e->instruments[lane]));
    e->instruments[lane] = std::move(next);
    return 1;
}
int desk_instrument_count(Engine *e, int lane) {
    auto *s = e && validLane(lane) ? e->instruments[lane].get() : nullptr;
    return s ? s->parameterCount() : 0;
}
const TalParameter *desk_instrument_info(Engine *e, int lane, int index) {
    auto *s = e && validLane(lane) ? e->instruments[lane].get() : nullptr;
    return s ? s->parameter(index) : nullptr;
}
void desk_instrument_set(Engine *e, int lane, int index, float value) {
    if (e && validLane(lane) && e->instruments[lane])
        e->instruments[lane]->setParameter(index, value);
}
// A voice plug-in, native or Windows, in a process of its own. Start one with a path, then ask for its
// state until it is ready: 0 none, 1 starting, 2 ready, 3 stopped. One that stops leaves its mic dry.
int desk_plugin(Engine *e, int lane, const char *path, int wait) {
    if (!e || !validLane(lane)) return 0;
    auto &l = e->mix.lane[lane];
    std::unique_ptr<PluginVoice> next;
    if (path && *path) {
        const char *host = std::getenv("KARAOKE_PLUGIN_HOST");
        try { next = std::make_unique<PluginVoice>(host ? host : KARAOKE_PLUGIN_HOST, path, 48000, wait); }
        catch (const std::exception &) { return 0; }
    }
    if (!next) l.plugin = nullptr;
    auto &last = e->plugins[lane], &older = e->olderPlugins[lane];
    if (last && last.get() == l.plugin) older.swap(last);
    if (last) e->retiredPlugins.push_back(std::move(last));
    if (!next && older) e->retiredPlugins.push_back(std::move(older));
    last = std::move(next);
    return 1;
}
int desk_plugin_state(Engine *e, int lane) {
    auto *p = e && validLane(lane) ? e->plugins[lane].get() : nullptr;
    if (!p) return 0;
    p->follow(e->period);
    e->mix.lane[lane].pluginLate = p->late();
    return p->state() + 1;
}
// Set every dial first. The mic hears the plug-in from here on.
void desk_plugin_play(Engine *e, int lane) {
    if (desk_plugin_state(e, lane) != PluginLink::ready + 1) return;
    e->mix.lane[lane].plugin = e->plugins[lane].get();
    if (e->olderPlugins[lane]) e->retiredPlugins.push_back(std::move(e->olderPlugins[lane]));
}
const char *desk_plugin_message(Engine *e, int lane) {
    return e && validLane(lane) && e->plugins[lane] ? e->plugins[lane]->info().message : "";
}
int desk_plugin_missed(Engine *e, int lane) {
    return e && validLane(lane) && e->plugins[lane] ? int(e->plugins[lane]->missed.load()) : 0;
}
int desk_plugin_realtime(Engine *e, int lane) {
    return e && validLane(lane) && e->plugins[lane] && e->plugins[lane]->info().realtime;
}
int desk_plugin_count(Engine *e, int lane) {
    return e && validLane(lane) && e->plugins[lane] && e->plugins[lane]->info().state == PluginLink::ready
        ? e->plugins[lane]->info().count : 0;
}
const TalParameter *desk_plugin_info(Engine *e, int lane, int index) {
    return index >= 0 && index < desk_plugin_count(e, lane) ? &e->plugins[lane]->info().parameters[index] : nullptr;
}
const char *desk_plugin_display(Engine *e, int lane, int index, float value) {
    thread_local std::string text;
    text = desk_plugin_info(e, lane, index) ? e->plugins[lane]->display(index, value) : "";
    return text.c_str();
}
float desk_plugin_value(Engine *e, int lane, int index, const char *text) {
    return text && *text && desk_plugin_info(e, lane, index) ? e->plugins[lane]->value(index, text) : -1;
}
void desk_plugin_set(Engine *e, int lane, int index, float value) {
    if (const auto *p = desk_plugin_info(e, lane, index); p && std::isfinite(value) && !((p->flags & 2) && p->steps == 0)) {
        value = std::clamp(value, 0.f, 1.f);
        e->mix.lane[lane].pluginDials[index] = p->steps > 0 ? std::round(value * p->steps) / p->steps : value;
    }
}
int desk_chorale_ready(Engine *e, int i) { return e && validLane(i) ? e->mix.lane[i].effect.choraleReady() : 0; }
int desk_tal_ready(Engine *e, int i) { return e && validLane(i) ? e->mix.lane[i].effect.talReady() : 0; }
// Offline export of the same projected arrangement selected by the monitor at zero glide.
int desk_export_notes(Engine *e, const char *anchor, int version, int *out, int capacity) {
    const auto *main = e->carrier(anchor);
    const auto *score = main ? main->version(version) : nullptr;
    if (!score) return 0;
    const auto &notes = score->notes.empty() ? score->bass : score->notes;
    int count = 0;
    auto append = [&](const Note &n, int lead) {
        if (out && count < capacity) {
            int *row = out + count*6;
            row[0] = int(std::lround(n.start*1000));
            row[1] = int(std::lround(n.end*1000));
            row[2] = n.pitch;
            row[3] = lead;
            row[4] = std::clamp(int(std::lround(63.5f*(1.f+score->pan[n.pitch]))),0,127);
            row[5] = std::clamp(int(std::lround(82.f*score->gains[n.pitch])),1,127);
        }
        ++count;
    };
    for (const auto &n : notes) append(n,0);
    for (const auto &n : score->lead) append(n,1);
    return count;
}
int desk_has_carrier(Engine *e, const char *anchor) { return e->carrier(anchor) != nullptr; }
void desk_backing_volume(Engine *e, float gain) {
    if (std::isfinite(gain)) e->backingVolume = std::clamp(gain, 0.f, 2.f);
}
void desk_master_volume(Engine *e, float gain) {
    if (e && std::isfinite(gain)) e->masterVolume = std::clamp(gain, 0.f, 1.f);
}
float desk_output_peak(Engine *e) { return e ? e->outputPeak.load() : 0.f; }
void desk_backing_stem_mutes(Engine *e, uint32_t mask) {
    if (e) e->mutedStems.store(mask, std::memory_order_relaxed);
}
int desk_stage_backing_stem(Engine *e, const int16_t *pcm, int frames, int isDrums) {
    if (!e || !e->staged || !e->stagedAudio || !pcm || frames <= 0)
        return 0;
    if (e->stagedAudio->stems.size() >= size_t(maxBackingStems))
        return 0;
    BackingStem st;
    st.pcm.assign(pcm, pcm + 2ull * size_t(frames));
    st.isDrums = isDrums != 0;
    e->stagedAudio->stems.push_back(std::move(st));
    return int(e->stagedAudio->stems.size());
}
int desk_stage_stem_partials(Engine *e, int stemIndex, const char *obpPath) {
    if (!e || !e->stagedAudio || stemIndex < 0 || size_t(stemIndex) >= e->stagedAudio->stems.size())
        return 0;
    auto obp = loadObpPartials(obpPath);
    if (!obp || !obp->valid()) return 0;
    e->stagedAudio->stems[size_t(stemIndex)].partials = std::move(obp);
    return 1;
}
int desk_stage_stem_midi(
    Engine *e, int stemIndex,
    const double *startsSec, const double *endsSec,
    const int *pitches, const float *vels, int count)
{
    if (!e || !e->stagedAudio || stemIndex < 0 || size_t(stemIndex) >= e->stagedAudio->stems.size())
        return 0;
    if (!startsSec || !endsSec || !pitches || !vels || count <= 0)
        return 0;
    auto score = std::make_shared<StemMidiScore>();
    score->notes.reserve(size_t(count));
    for (int i = 0; i < count; ++i) {
        if (!std::isfinite(startsSec[i]) || !std::isfinite(endsSec[i]) || endsSec[i] <= startsSec[i])
            continue;
        StemMidiNote n;
        n.startFrame = std::max<int64_t>(0, std::llround(startsSec[i] * 48000.0));
        n.endFrame = std::max<int64_t>(n.startFrame + 240, std::llround(endsSec[i] * 48000.0));
        n.pitch = static_cast<uint8_t>(std::clamp(pitches[i], 12, 115));
        n.velocity = std::clamp(std::isfinite(vels[i]) ? vels[i] : 0.8f, 0.1f, 1.f);
        score->notes.push_back(n);
    }
    if (score->notes.empty()) return 0;
    std::sort(score->notes.begin(), score->notes.end(),
              [](const StemMidiNote &a, const StemMidiNote &b) { return a.startFrame < b.startFrame; });
    e->stagedAudio->stems[size_t(stemIndex)].midi = std::move(score);
    return int(e->stagedAudio->stems[size_t(stemIndex)].midi->notes.size());
}
void desk_stem_mode(Engine *e, int stemIndex, int mode, int timbreTarget) {
    if (!e || stemIndex < 0 || stemIndex >= maxBackingStems) return;
    auto &syn = e->stemSynths[size_t(stemIndex)];
    syn.targetMode.store(std::clamp(mode, 0, 5), std::memory_order_relaxed);
    syn.targetTimbre.store(std::clamp(timbreTarget, 0, 10), std::memory_order_relaxed);
}
void desk_stem_params(Engine *e, int stemIndex, const float *params, int count) {
    if (!e || !params || stemIndex < 0 || stemIndex >= maxBackingStems) return;
    auto &syn = e->stemSynths[size_t(stemIndex)];
    const int n = std::min(count, StemPartialSynth::kNumDirectParams);
    for (int i = 0; i < n; ++i) {
        if (std::isfinite(params[i])) {
            syn.directParams[size_t(i)].store(std::clamp(params[i], 0.f, 1.f), std::memory_order_relaxed);
        }
    }
}
void desk_stem_xy(Engine *e, int stemIndex, float x, float y, float intensity) {
    if (!e || stemIndex < 0 || stemIndex >= maxBackingStems) return;
    auto &syn = e->stemSynths[size_t(stemIndex)];
    if (std::isfinite(x)) syn.targetX.store(std::clamp(x, 0.f, 1.f), std::memory_order_relaxed);
    if (std::isfinite(y)) syn.targetY.store(std::clamp(y, 0.f, 1.f), std::memory_order_relaxed);
    if (std::isfinite(intensity)) syn.targetIntensity.store(std::clamp(intensity, 0.f, 1.f), std::memory_order_relaxed);
}
void desk_stem_gain(Engine *e, int stemIndex, float gain) {
    if (!e || stemIndex < 0 || stemIndex >= maxBackingStems || !std::isfinite(gain)) return;
    e->stemSynths[size_t(stemIndex)].targetGain.store(std::clamp(gain, 0.f, 2.f), std::memory_order_relaxed);
}
void desk_stem_reset_all(Engine *e) {
    if (!e) return;
    for (auto &syn : e->stemSynths) {
        syn.targetX.store(0.f, std::memory_order_relaxed);
        syn.targetY.store(0.f, std::memory_order_relaxed);
        syn.targetIntensity.store(0.f, std::memory_order_relaxed);
        syn.targetGain.store(1.f, std::memory_order_relaxed);
        syn.directParams[22].store(0.f, std::memory_order_relaxed);
    }
}
void desk_studio_mics(Engine *e, int on) { e->mix.studioMics = on != 0; }
float desk_backing_peak(Engine *e) { return e->backingPeak.load(); }
void desk_mic_volume(Engine *e, int lane, float gain) {
    if (lane >= 0 && lane < int(lanes) && std::isfinite(gain))
        e->mix.lane[lane].volume = std::clamp(gain, 0.f, 2.f);
}
// Where a mic's automatic level starts, its fixed base gain when off, and where it is now.
void desk_mic_gain(Engine *e, int lane, float db) {
    if (e && validLane(lane) && std::isfinite(db)) e->mix.lane[lane].singing.start(db);
}
void desk_mic_base_gain(Engine *e, int lane, float db) {
    if (e && validLane(lane) && std::isfinite(db))
        e->mix.lane[lane].baseGainDB.store(std::clamp(db, -12.f, 48.f));
}
void desk_mic_auto_level(Engine *e, int lane, int on) {
    if (e && validLane(lane)) e->mix.lane[lane].autoLevel.store(on != 0);
}
void desk_mic_follow(Engine *e, int lane, int on) {
    if (e && validLane(lane)) e->mix.lane[lane].singing.follow(on);
}
float desk_mic_gain_now(Engine *e, int lane) {
    if (!e || !validLane(lane)) return 0;
    const auto &l = e->mix.lane[lane];
    return l.autoLevel.load() ? l.singing.db() : l.baseGainDB.load();
}
void desk_mic_mute(Engine *e, int lane, int muted) {
    if (e && validLane(lane)) e->mix.lane[lane].muted = muted != 0;
}
void desk_dj(Engine *e, int control, float value) { e->dj.set(control, value); }
void desk_drum_param(Engine *e, int control, float value) {
    if (e) e->studioDrums.set(control, value);
}
void desk_drum_hits(Engine *e, const int64_t *frames, const uint8_t *voices, const float *velocities, int count) {
    if (!e) return;
    auto next = std::make_unique<DrumPattern>();
    if (frames && voices && velocities && count > 0) {
        next->hits.reserve(static_cast<size_t>(count));
        for (int i = 0; i < count; ++i) {
            if (frames[i] >= 0 && std::isfinite(velocities[i]))
                next->hits.push_back({frames[i], voices[i], std::clamp(velocities[i], 0.15f, 1.f)});
        }
        std::sort(next->hits.begin(), next->hits.end(),
                  [](const DrumHitEvent &a, const DrumHitEvent &b) { return a.frame < b.frame; });
    }
    e->studioDrums.pattern.store(next.get(), std::memory_order_release);
    if (e->drumOwner) e->retiredDrums.push_back(std::move(e->drumOwner));
    e->drumOwner = std::move(next);
}
void desk_mic_tone(Engine *e, int lane, float highpass, float lowpass, float echoHighpass,
                   float echoLowpass, int pingpong, unsigned notes, int follow) {
    if (!e || !validLane(lane)) return;
    auto &tone = e->mix.lane[lane].tone;
    tone.highpass = safeClamp(highpass, 0.f, 20000.f, 0.f);
    tone.lowpass = safeClamp(lowpass, 0.f, 20000.f, 0.f);
    tone.echoHighpass = safeClamp(echoHighpass, 0.f, 20000.f, 0.f);
    tone.echoLowpass = safeClamp(echoLowpass, 0.f, 20000.f, 0.f);
    tone.pingpong = pingpong != 0;
    tone.notes = notes & 0xfff;
    tone.follow = follow != 0;
}
// Registered once during DeskAudio construction, before activating the audio client.
void desk_register_voice_preset(Engine *e, int voice, const double *params) {
    if (namedVoice(voice)) e->mix.voicePresets[firstVoicePreset-voice]=BuilderSound(params);
}
void desk_config(Engine *e, int i, int voice, const char *anchor, int mask, int flags, const float *v) {
    if (!e || !validLane(i) || !v) return;
    auto &l = e->mix.lane[i];
    const Score *score=e->carrier(anchor);
    prepareVoice(e, i, voice);
    if (score && score->builder && voice==1) {
        if (score->builder->needsTal) l.effect.prepareBuilderPlugin(false);
        if (score->builder->needsChorale) l.effect.prepareBuilderPlugin(true);
    }
    l.score = score;
    l.voice = voice;
    l.tuned = mask != 0;
    l.mask = mask;
    l.pulse = flags & 1;
    l.delayOn = flags & 2;
    l.dynamics.compressor = flags & 4;
    l.effect.holdNotes = flags & 8;
    l.rubberBandTuning = flags & 16;
    for (int j = 0; j < 8; j++)
        l.knobs[j] = safeClamp(v[j], 0.f, 100.f, 0.f);
    auto &d = l.dynamics;
    d.thresholdDB = safeClamp(v[8], -80.f, 0.f, -20.f);
    d.ratio = safeClamp(v[9], 1.f, 100.f, 6.f);
    d.attackMs = safeClamp(v[10], .1f, 500.f, 8.f);
    d.releaseMs = safeClamp(v[11], 1.f, 5000.f, 100.f);
    d.makeupDB = safeClamp(v[12], 0.f, 24.f, 0.f);
    d.floorDB = safeClamp(v[13], -96.f, 0.f, -48.f);
}
void desk_mic_dynamics(Engine *e, int lane, float gate, float ceiling) {
    if (!e || !validLane(lane)) return;
    auto &l = e->mix.lane[lane];
    l.gateDB = safeClamp(gate, -80.f, -12.f, -80.f);
    l.dynamics.ceilingDB = safeClamp(ceiling, -36.f, 0.f, 0.f);
}
void desk_song_gate(Engine *e, int lane, float gate) {
    if (e && validLane(lane)) e->mix.lane[lane].songGateDB = safeClamp(gate, -80.f, -12.f, -80.f);
}
void desk_pitch_shift(Engine *e, int lane, int steps, int wet, int preserve) {
    if (!e || !validLane(lane)) return;
    auto &l = e->mix.lane[lane];
    l.semitones = std::clamp(steps, -12, 12);
    l.pitchWet = std::clamp(wet, 0, 100);
    l.preserveFormants = preserve != 0;
}
void desk_harmony_mix(Engine *e, int lane, float db, float pan, float width) {
    if (!e || !validLane(lane)) return;
    if (!std::isfinite(db)) db = 0.f;
    if (!std::isfinite(pan)) pan = 0.f;
    if (!std::isfinite(width)) width = 100.f;
    e->mix.lane[lane].harmonyMix.set(db, pan, width);
}
// One setting by the desk's name for it, in the desk's units.
int desk_mic_setting(Engine *e, int lane, const char *key, float value) {
    if (!e || !validLane(lane) || !std::isfinite(value)) return 0;
    const auto *named = e->mix.lane[lane].named(key);
    if (named) named->dial->write(named->unit(value));
    return named != nullptr;
}
void desk_live_vocals(Engine *e,int i,float ms,int harmonize,unsigned scale) {
    if (!e || !validLane(i)) return;
    auto &lane=e->mix.lane[i];
    lane.retuneMs=safeClamp(ms,0.f,400.f,40.f);
    lane.addHarmony=harmonize!=0;
    lane.harmonyMask=scale ? scale : 4095;
}
void desk_vocoder(Engine *e, int i, float mix, float clarity, float attack, float release) {
    if (!e || !validLane(i)) return;
    auto &effect=e->mix.lane[i].effect;
    effect.targetMix=safeClamp(mix*.01f,0.f,1.f,1.f);
    effect.targetClarity=safeClamp(clarity*.01f,0.f,1.f,.5f);
    effect.attackMs=safeClamp(attack,1.f,80.f,5.f);
    effect.releaseMs=safeClamp(release,0.f,300.f,40.f);
}
void desk_vocoder_shape(Engine *e, int i, float formant, float harmonics, int registerMode) {
    if (!e || !validLane(i)) return;
    auto &effect=e->mix.lane[i].effect;
    effect.synthRegister=std::clamp(registerMode,-2,1);
    effect.formant=safeClamp(formant,-12.f,12.f,0.f);
    effect.targetHarmonics=safeClamp(harmonics*.01f,0.f,1.f,.55f);
}
void desk_real_vocoder(Engine *e, int lane, float wet, float richness, float hold, float clarity,
                       float attack, float release, int stems) {
    if (!e || !validLane(lane)) return;
    auto &d = e->mix.lane[lane].effect.realDials;
    d.wet = safeClamp(wet * .01f, 0.f, 1.f, 1.f);
    d.richness = safeClamp(richness * .01f, 0.f, 1.f, .65f);
    d.hold = safeClamp(hold * .01f, 0.f, 1.f, .60f);
    d.clarity = safeClamp(clarity * .01f, 0.f, 1.f, .65f);
    d.attackMs = safeClamp(attack, 1.f, 40.f, 4.f);
    d.releaseMs = safeClamp(release, 8.f, 160.f, 24.f);
    d.stems = std::clamp(stems, 0, 255);
}
void desk_harmony_register(Engine *e, int lane, int mode) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].effect.harmonyRegister=std::clamp(mode,-2,3);
}
void desk_stereo_width(Engine *e, int lane, float percent) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].effect.stereoWidth = safeClamp(percent * .01f, 0.f, 1.f, 1.f);
}
void desk_rubber_chord(Engine *e, int lane, int wet, int voices, int toneDB, int cents, int driveDB, int preserve) {
    if (!e || !validLane(lane)) return;
    auto &sound = e->mix.lane[lane].effect.chordSound;
    sound.wet = std::clamp(wet, 0, 100) * .01f;
    sound.voices = std::clamp(voices, 1, 4);
    sound.treble = std::pow(10.f, std::clamp(toneDB, -12, 9) / 20.f);
    sound.detune = std::clamp(cents, 0, 25) * .01f;
    sound.drive = std::pow(10.f, std::clamp(driveDB, 0, 24) / 20.f) - 1;
    sound.preserve = preserve != 0;
}
void desk_voice_meter(Engine *e, int lane, float *share, float *peak) {
    *share = *peak = 0;
    if (e && validLane(lane)) e->mix.lane[lane].effect.readMeter(*share, *peak);
}
void desk_tal_source_level(Engine *e, int lane, float percent) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].talSourceLevel = safeClamp(percent * .01f, 0.f, 1.f, 0.f);
}
void desk_glide(Engine *e,int lane,float ms) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].effect.glideMs=safeClamp(ms,0.f,240.f,100.f);
}
void desk_lead_level(Engine *e,int lane,float percent) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].effect.targetLead=safeClamp(percent*.01f,0.f,1.f,.7f);
}
void desk_reverb(Engine *e, int i, float mix) {
    if (!e || !validLane(i)) return;
    e->mix.lane[i].roomMix = safeClamp(mix, 0.f, .65f, 0.f);
}
void desk_live(Engine *e, int i, int on) {
    if (!e || !validLane(i)) return;
    e->mix.lane[i].live = on;
}
int desk_hear(Engine *e, int i, int id) {
    if (!e || !validLane(i)) return 0;
    auto &l = e->mix.lane[i];
    if (id >= 0) {
        if (!validSample(id)) return 0;
        auto *s = e->mix.sampleSlots[id].load(std::memory_order_acquire);
        if (!s || s->data.empty()) return 0;
    }
    l.sampleID = id;
    ++l.token;
    return 1;
}
int desk_hearing(Engine *e, int i) { return e && validLane(i) ? e->mix.lane[i].sampleID >= 0 : 0; }
float desk_peak(Engine *e, int i) { return e && validLane(i) ? e->mix.lane[i].peak.load() : 0.f; }
void desk_master(Engine *e, float ceiling, int mute) {
    if (!e) return;
    if (std::isfinite(ceiling)) e->mix.master.ceilingDB = std::clamp(ceiling, -60.f, 0.f);
    e->mix.master.muted = mute;
}
void desk_buffer(Engine *e, int k) {
    for (auto &lane : e->characters)
        lane.hops = (k == 2 ? 2 : 4);
}
// Bake the upstream pitch stage into pre-rendered character vocals on a worker thread.
void desk_tune_recording_at(int16_t *pcm, int frames, unsigned mask, float ms) {
    if (!mask) return;
    std::unique_ptr<LeadTuner, decltype(&lead_tuner_free)> tuner(lead_tuner_new(48000), lead_tuner_free);
    Block samples{};
    for (int pos = 0; pos < frames;) {
        const int n = std::min<int>(quantum, frames - pos);
        for (int i=0; i<n; ++i) samples[i] = pcm[pos+i]/32768.f;
        lead_tuner_render(tuner.get(), mask, std::clamp(ms,0.f,400.f), samples.data(), n);
        for (int i=0; i<n; ++i) pcm[pos+i] = std::clamp(std::lround(samples[i]*32768.f), -32768L, 32767L);
        pos += n;
    }
}
void desk_tune_recording(int16_t *pcm, int frames, unsigned mask) {
    desk_tune_recording_at(pcm,frames,mask,40.f);
}
void desk_test_lanes(Engine *e, unsigned mask) { e->testing = mask; }
void desk_test_level(Engine *e, int lane, float gain) {
    if (lane >= 0 && lane < int(lanes) && std::isfinite(gain))
        e->mix.lane[lane].testLevel = std::clamp(gain, 0.f, 1.f);
}
void desk_backing_enabled(Engine *e, int enabled) {
    auto plan = e->timeline.load();
    if (!plan) return;
    if (plan->current) plan->current->backingEnabled = enabled;
    if (plan->next) plan->next->backingEnabled = enabled;
}
void desk_stage_backing_enabled(Engine *e, int enabled) {
    if (e->staged) e->staged->backingEnabled = enabled;
}
void desk_stage_backing_mix(Engine *e, int recorded, int carrier) {
    if (e->staged) {
        e->staged->recordedBacking = recorded;
        e->staged->carrierBacking = carrier;
    }
}
void desk_stage_carrier_backing(Engine *e, int enabled) {
    desk_stage_backing_mix(e, !enabled, enabled);
}
void desk_mute_lanes(Engine *e, unsigned mask) { e->mutedBackings = mask; }
// An aligned handoff of the same loop changes ownership without restarting its clock.
void desk_active_lane(Engine *e, int lane) {
    auto track = e->currentTimeline().current;
    if (track) track->lane = lane;
}
void desk_stage_lane(Engine *e, int lane) { if (e->staged) e->staged->lane = lane; }
void desk_test_source(Engine *e, int lane, const int16_t *pcm, int frames, int same,
                      const double *spec, const double *lyricBars, int nl,
                      const double *backingBars, int nb) {
    if (!e || !validLane(lane)) return;
    std::unique_ptr<TestSinger> source;
    if (frames > 0 && pcm && spec) {
        auto clock = [](const double *p, const double *bars, int n) {
            SingerClock c{p[0],p[1],p[2],p[3],p[4],int(p[5]),{}};
            c.grid(bars, n);
            return c;
        };
        source = std::make_unique<TestSinger>();
        source->lyrics = clock(spec, lyricBars, nl);
        source->backing = clock(spec+6, backingBars, nb);
        source->same = same;
        source->pcm.assign(pcm, pcm+frames);
    }
    e->singers[lane].store(source.get());
    if (e->current[lane]) e->retired.push_back(std::move(e->current[lane]));
    e->current[lane] = std::move(source);
}
void desk_stage_clock_with_vocals(Engine *e, const double *p, const double *grid, int n, const char *score,
                                 const int *rows, int count, const int *keys, int sectionCount,
                                 const float *sung, int sungCount) {
    if (e && e->staged && p) {
        e->staged->clock.set(p, grid, n, rows,count,keys,sectionCount,sung,sungCount);
        e->staged->clock.backingScore = e->carrier(score);
    }
}
void desk_pane_clock_with_vocals(Engine *e, int lane, double boundary,
                     const double *p, const double *grid, int n, const char *score, const int *rows,int count,const int *keys,int sectionCount,
                     const float *sung,int sungCount,
                     const double *q, const double *nextGrid, int m, const char *nextScore, const int *nextRows,int nextCount,const int *nextKeys,int nextSectionCount,
                     const float *nextSung,int nextSungCount) {
    if (!e || !validLane(lane)) return;
    std::unique_ptr<PanePlan> plan;
    if (p) {
        plan = std::make_unique<PanePlan>();
        plan->boundary = q ? boundary : INFINITY;
        plan->current.set(p, grid, n, rows,count,keys,sectionCount,sung,sungCount);
        plan->current.backingScore = e->carrier(score);
        if (q) {
            plan->next.set(q, nextGrid, m, nextRows,nextCount,nextKeys,nextSectionCount,nextSung,nextSungCount);
            plan->next.backingScore = e->carrier(nextScore);
        }
    }
    e->pane[lane].store(plan.get());
    if (e->paneOwners[lane]) e->retiredPanes.push_back(std::move(e->paneOwners[lane]));
    e->paneOwners[lane] = std::move(plan);
}
// Older desk binaries pass nine clock fields and no vocal score.
void desk_stage_clock(Engine *e, const double *p, const double *grid, int n, const char *score) {
    double clock[11]{};
    if (!p) return;
    std::copy_n(p, 9, clock);
    desk_stage_clock_with_vocals(e, clock, grid, n, score, nullptr, 0, nullptr, 0, nullptr, 0);
}
void desk_pane_clock(Engine *e, int lane, double boundary,
                     const double *p, const double *grid, int n, const char *score,
                     const double *q, const double *nextGrid, int m, const char *nextScore) {
    double current[11]{}, next[11]{};
    if (p) std::copy_n(p, 9, current);
    if (q) std::copy_n(q, 9, next);
    desk_pane_clock_with_vocals(e, lane, boundary,
        p ? current : nullptr, grid, n, score, nullptr, 0, nullptr, 0, nullptr, 0,
        q ? next : nullptr, nextGrid, m, nextScore, nullptr, 0, nullptr, 0, nullptr, 0);
}
void desk_collect(Engine *e) {
    if (!e) return;
    if (!e->readers.load()) {
        e->retired.clear();
        e->overdub.collect();
        e->retiredPanes.clear();
        e->retiredEnvelopes.clear();
        e->retiredInstruments.clear();
        e->retiredPlugins.clear();
        e->retiredSamples.clear();
        e->retiredWords.clear();
        e->retiredDrums.clear();
    }
    if (e->plans.size() > 1 && !e->readers.load())
        e->plans.erase(e->plans.begin(), e->plans.end() - 1);
}
void desk_character(Engine *e, int i, unsigned epoch) { if (e && validLane(i)) e->characters[i].epoch = epoch; }
int desk_take(Engine *e, int i, CharacterHop *h) { return e && validLane(i) && h ? e->characters[i].requests.pop(*h) : 0; }
int desk_put(Engine *e, int i, const CharacterHop *h) { return e && validLane(i) && h ? e->characters[i].results.push(*h) : 0; }
int desk_wet(Engine *e, int i) { return e && validLane(i) ? e->characters[i].converted.load() : 0; }
int desk_misses(Engine *e, int i) { return e && validLane(i) ? e->characters[i].misses.load() : 0; }
void desk_render(Engine *e, const float **input, float *l, float *r, unsigned n) {
    if (!e || !l || !r || n == 0) return;
    e->render(input, l, r, n);
}
void desk_render_stems(Engine *e, const float **input, float *l, float *r, float *stems, unsigned n) {
    if (!e || !l || !r || !stems || n == 0) return;
    e->render(input, l, r, n, stems);
}
void desk_tempo(Engine *e, double bpm) {
    if (e && std::isfinite(bpm) && bpm > 0) e->roomBpm = bpm;
}
void desk_score_grid(Engine *e, const char *id, double bpm, double zero, const double *bars, int n) {
    if (!e || !id) return;
    auto it = e->mix.scores.find(id);
    if (it == e->mix.scores.end()) return;
    auto &grid = it->second.recordingGrid;
    grid.bpm = std::isfinite(bpm) && bpm > 0 ? bpm : 120.;
    grid.origin = std::isfinite(zero) ? zero : 0.;
    grid.grid(bars, n);
}
void desk_carrier_clock(Engine *e, int lane, int leader, double bpm) {
    if (!e || !validLane(lane)) return;
    e->mix.lane[lane].scoreBpm = std::isfinite(bpm) && bpm >= 0 ? bpm : 0.;
    e->mix.lane[lane].follows = (leader >= 0 && leader < int(lanes)) ? leader : -1;
}
void desk_transport(Engine *e, int op, int64_t arg) {
    switch (op) {
    case 0:
        e->playing = arg;
        break;
    case 1: {
        // Publish the selected track and its new position together. A rewind
        // before a previous handoff must never replay the outgoing track.
        auto plan = e->currentTimeline(true);
        if (plan.current) {
            plan.seekTo(arg);
            e->publish(std::move(plan));
        }
        break;
    }
    case 2:
        e->guide = arg;
        break;
    }
}
int64_t desk_clock(Engine *e) {
    auto *p = e->timeline.load();
    if (!p) return 0;
    auto frame = e->frame(*p);
    bool launched = p->launched(frame);
    auto *track = (launched ? p->next : p->current).get();
    return track ? std::llround(track->sourceFrame(frame - (launched ? p->boundary-p->offset : p->origin))) : 0;
}
int desk_playing(Engine *e) { return e->playing; }
// The game stage. With a path, a background thread keeps that file current. Without one the
// caller pumps, so an offline render hears exactly what it rendered.
int desk_stage_open(Engine *e, const char *path) { return e && e->feed.open(path); }
void desk_stage_close(Engine *e) { if (e) e->feed.close(); }
void desk_stage_pump(Engine *e) { if (e) e->feed.pump(); }
void desk_stage_frame(Engine *e, void *out) {
    if (!e || !out) return;
    const auto frame = e->feed.snapshot();
    std::memcpy(out, &frame, sizeof frame);
}
int desk_stage_marks(Engine *e, stage::FeedMark *out, int room) { return e && out ? e->feed.marks(out, room) : 0; }
void desk_stage_restart(Engine *e, int lane) { if (e && validLane(lane)) e->feed.restart(lane); }
// Words in room bars as {id, from, to, last of its line, notes}, and their notes as {from, to, pitch}.
void desk_stage_page(Engine *e, int lane, const double *words, int n, const double *notes, int m) {
    if (!e || !validLane(lane) || (n > 0 && !words)) return;
    std::vector<stage::Word> page;
    int at = 0;
    for (int i = 0; i < n; ++i, words += 5) {
        if (!std::isfinite(words[1]) || !(words[2] > words[1])) { at += int(words[4]); continue; }
        stage::Word word{int64_t(words[0]), words[1], words[2], words[3] != 0, {}};
        for (int k = 0; k < int(words[4]) && notes && at < m; ++k, ++at)
            word.notes.push_back({notes[3*at], notes[3*at+1], float(notes[3*at+2])});
        page.push_back(std::move(word));
    }
    e->feed.page(lane, std::move(page));
}
// What a recorded vocal does: {start, end, attack} for each word and {word, from, to, pitch} for each note.
int desk_stage_study(const int16_t *pcm, int64_t frames, const double *spans, int words, double *times, double *notes, int room) {
    if (!pcm || frames <= 0 || !spans || words <= 0 || !times || !notes) return 0;
    int count = 0, i = 0;
    for (const auto &word : stage::study(pcm, frames, spans, words)) {
        const double row[] = {word.from, word.to, word.attack};
        std::copy_n(row, 3, times + 3*i);
        for (const auto &note : word.notes) {
            if (count == room) break;
            const double line[] = {double(i), note.from, note.to, note.pitch};
            std::copy_n(line, 4, notes + 4*count++);
        }
        ++i;
    }
    return count;
}
void desk_record(Engine *e, int on) { if (e) e->takes.arm(on); }
unsigned desk_recording(Engine *e) { return e ? e->takes.current.load() : 0; }
unsigned desk_record_lost(Engine *e) { return e ? e->takes.lost.exchange(0) : 0; }
// `place` receives five numbers: seconds into the recording, the place in the song, its step a frame, the track and
// whether the take carries on from the one before without a pause.
unsigned desk_record_read(Engine *e, float *out, unsigned room, unsigned *take, double *place) {
    if (!e || !out || !take || !place) return 0;
    TakeRing::Mark mark;
    const unsigned got = e->takes.take(out, room, *take, mark);
    if (got) place[0] = mark.position, place[1] = mark.place, place[2] = mark.step, place[3] = mark.track, place[4] = mark.cut;
    return got;
}
void desk_overdub(Engine *e, int lane, const int16_t *pcm, int frames, double step, float level) {
    if (e && validLane(lane)) e->overdub.set(lane, pcm, frames, step, level);
}
void desk_overdub_lanes(Engine *e, unsigned playing, unsigned hushed, int track) {
    if (!e) return;
    // Nothing plays while its song changes.
    if (e->overdub.track.load() != track) e->overdub.playing = 0;
    e->overdub.track = track;
    e->overdub.hushed = hushed;
    e->overdub.playing = playing;
}
int desk_active(Engine *e) {
    auto track = e->currentTimeline().current;
    return track ? track->id : 0;
}
void desk_cancel(Engine *e) { e->publish(e->currentTimeline()); }
int desk_launch_at(Engine *e, int64_t boundary, int64_t offset) {
    if (!e->staged)
        return 0;
    auto plan = e->currentTimeline();
    if (boundary >= 0 && plan.current) {
        if (e->frame(plan) >= plan.origin + plan.current->launchTicks(boundary))
            return 0;
        plan.offset = e->staged->ticks(offset);
        plan.next = e->staged;
        plan.boundary = plan.origin + plan.current->launchTicks(boundary);
    } else {
        e->playing = false;
        plan.current = e->staged;
        plan.origin = 0;
        plan.seekTo(offset);
    }
    int id = e->staged->id;
    e->publish(std::move(plan));
    e->staged.reset();
    e->stagedAudio.reset();
    return id;
}
int desk_launch(Engine *e, int64_t boundary) { return desk_launch_at(e, boundary, 0); }
int64_t desk_prepare(Engine *e, const int16_t *bed, int frames, const int16_t *guide, int guideFrames,
                     int start, int end, int loop, double bpm, int voiceStart, int voiceEnd) {
    if (!e || !std::isfinite(bpm) || bpm <= 0)
        return 0;
    auto t = std::make_shared<Track>();
    e->stagedAudio.reset();
    if (bed) {
        if (frames <= 0 || std::max(0, start) >= std::min(frames, end))
            return 0;
        auto audio = std::make_shared<Recording>();
        audio->id = ++e->serial;
        audio->bed.assign(bed, bed + 2ull * size_t(frames));
        if (guide && guideFrames > 0)
            audio->guide.assign(guide, guide + 2ull * size_t(guideFrames));
        e->stagedAudio = audio;
        t->audio = std::move(audio);
    } else {
        auto current = e->currentTimeline().current;
        if (!current)
            return 0;
        t->audio = current->audio;
        frames = int(t->audio->bed.size() / 2);
        if (frames <= 0 || std::max(0, start) >= std::min(frames, end))
            return 0;
    }
    t->start = start;
    t->end = std::min(frames, end);
    t->loop = loop;
    t->bpm = bpm;
    t->voiceStart = voiceStart;
    t->voiceEnd = voiceEnd;
    t->id = ++e->serial;
    e->staged = t;
    return t->end - start;
}
struct RecordingHandle {
    std::shared_ptr<Recording> rec;
};
static std::atomic<int> nextPrebuiltRecordingId{1000000};

void *desk_build_recording(const int16_t *bed, int frames, const int16_t *guide, int guideFrames) {
    if (!bed || frames <= 0)
        return nullptr;
    auto audio = std::make_shared<Recording>();
    audio->id = nextPrebuiltRecordingId.fetch_add(1, std::memory_order_relaxed);
    audio->bed.assign(bed, bed + 2ull * size_t(frames));
    if (guide && guideFrames > 0)
        audio->guide.assign(guide, guide + 2ull * size_t(guideFrames));
    return new RecordingHandle{std::move(audio)};
}
int desk_recording_add_stem(void *handle, const int16_t *pcm, int frames, int isDrums, const char *obpPath) {
    if (!handle || !pcm || frames <= 0)
        return 0;
    auto *rh = static_cast<RecordingHandle *>(handle);
    if (!rh->rec || rh->rec->stems.size() >= size_t(maxBackingStems))
        return 0;
    BackingStem st;
    st.pcm.assign(pcm, pcm + 2ull * size_t(frames));
    st.isDrums = isDrums != 0;
    if (!st.isDrums && obpPath && *obpPath) {
        auto obp = loadObpPartials(obpPath);
        if (obp && obp->valid())
            st.partials = std::move(obp);
    }
    rh->rec->stems.push_back(std::move(st));
    return int(rh->rec->stems.size());
}
void desk_free_recording(void *handle) {
    delete static_cast<RecordingHandle *>(handle);
}
int64_t desk_prepare_recording(Engine *e, void *handle, int start, int end, int loop, double bpm,
                               int voiceStart, int voiceEnd) {
    if (!e || !handle || !std::isfinite(bpm) || bpm <= 0)
        return 0;
    auto *rh = static_cast<RecordingHandle *>(handle);
    if (!rh->rec)
        return 0;
    int frames = int(rh->rec->bed.size() / 2);
    if (frames <= 0 || std::max(0, start) >= std::min(frames, end))
        return 0;
    auto t = std::make_shared<Track>();
    e->stagedAudio = rh->rec;
    t->audio = rh->rec;
    t->start = start;
    t->end = std::min(frames, end);
    t->loop = loop;
    t->bpm = bpm;
    t->voiceStart = voiceStart;
    t->voiceEnd = voiceEnd;
    t->id = ++e->serial;
    e->staged = t;
    return t->end - start;
}
int64_t desk_track(Engine *e, const int16_t *bed, int frames, const int16_t *guide, int guideFrames,
                   int start, int end, int loop, double bpm) {
    auto len = desk_prepare(e, bed, frames, guide, guideFrames, start, end, loop, bpm, 0, INT32_MAX);
    if (len)
        desk_launch(e, -1);
    return len;
}
}
