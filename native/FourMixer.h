#pragma once
#include "InputLevel.h"
#include "MicTone.h"
#include "LiveDynamics.h"
#include "LeadPitch.h"
#include "LivePitch.h"
#include "ScoredVoiceEffect.h"
#include "Singer.h"
#include "StageEar.h"
#include "BackingHarmony.h"
#include "HarmonyMix.h"
#include "PluginVoice.h"
#include "MicEffects.h"
#include "Throat.h"
#include "VoiceGate.h"
#include "WordEffects.h"
#include <array>
#include <cstring>
#include <map>
#include <memory>
#include <string>

namespace karaoke_four {
constexpr unsigned quantum = ScoredVst::blockSize, lanes = 4;
using Block = std::array<float, quantum>;
struct Sample {
    double rate = 0;
    std::vector<float> data;
};
struct MicEnvelope {
    const Score *score;
    BuilderScore::Envelope points;
};
struct Lane {
    Lane() {
        dynamics.ceilingDB = 0; // Per-mic limiter bypassed until selected.
        dynamics.maxLiftDB = 0; // The compressor only turns a singer down. `gain` sets how loud they arrive.
        nameDials();
    }
    std::atomic<bool> live{false};
    Dial<bool> tuned{false}, pulse{false}, delayOn{false};
    Dial<int> voice{0};
    std::atomic<int> token{0}, sampleID{-1};
    int renderedToken = -1;
    std::atomic<unsigned> mask{0xfff};
    std::atomic<float> peak{0};
    std::array<Dial<float>, 8> knobs{};
    std::atomic<const Score *> score{nullptr};
    std::atomic<const MicEnvelope *> envelope{nullptr};
    std::atomic<double> scoreBpm{0};
    std::atomic<int> follows{-1}, midiVersion{0};
    double samplePos = 0;
    std::unique_ptr<LeadTuner, decltype(&lead_tuner_free)> tuner{nullptr, lead_tuner_free};
    Dial<float> retuneMs{40};
    std::atomic<unsigned> harmonyMask{0xfff};
    Dial<bool> addHarmony{true}, rubberBandTuning{false};
    bool wasTuned=false;
    // A word can turn tuning on for a mic whose own setting is off.
    unsigned scale() const { const unsigned own = mask.load(); return own ? own : harmonyMask.load(); }
    BackingHarmony backingHarmony;
    HarmonyMix harmonyMix;
    LivePitch pitch{48000};
    DryHalf pitchDry;
    Dial<int> semitones{3}, pitchWet{100};
    Dial<bool> preserveFormants{true};
    bool pitchActive = false;
    TechnologicVoice shifter;
    bool shifting = false, strict = false;
    ScoredVoiceEffect effect;
    // The room's gate hears the mic as it arrives. A song's gate hears the singer after Auto level, so what a
    // song asks for means the same with every mic and in every room.
    VoiceGate inputGate, songGate;
    std::atomic<float> gateDB{-80};
    Dial<float> songGateDB{-80};
    LiveDynamics compressor;
    DynamicsControls dynamics;
    mic_effects::Filter filter;
    mic_effects::Drive drive;
    mic_effects::Double doubler;
    mic_effects::Flange flange;
    mic_effects::Throat throat, sideThroat;
    Dial<float> throatLength{0}; // Semitones. Above zero is a longer throat.
    void clearEffects() {
        filter.clear();
        drive.clear();
        doubler.clear();
        flange.clear();
        throat.clear();
        sideThroat.clear();
    }
    VocalDelay delay, echo, sideDelay, sideEcho;
    Dial<float> delayLowCut{0}, delayTone{mic_effects::open}, delayPan{0};
    Dial<float> delayHold{0}; // Repeat a word until this second of the recording.
    float echoPan = 0;
    MicTone tone;
    Block signal{}, wet{};
    RoomReverb room, sideRoom;
    HallReverb hall;
    Dial<float> roomMix{0}, reverbTime{0}, reverbLowCut{0};
    float hallSend = 0;
    Dial<float> pan{0};
    float panned = 0;
    Dial<float> talSourceLevel{0};
    Dial<float> volume{1};
    InputLevel singing; // Belongs to the person singing, so no song or word can write it.
    std::atomic<bool> autoLevel{true};
    std::atomic<float> baseGainDB{0};
    bool wasAutoLevel = true;
    float gainNow = 1;
    // The room is measured at the microphone, so its floor rises with the singer's gain.
    float roomFloor = -48;
    Dial<bool> muted{false};
    std::atomic<float> testLevel{1};
    float testGain = -1;
    float outputGain = -1; // Adopt the saved fader on the first callback.
    float sourceGain = 0;
    // A plug-in in its own process. Its dials belong to the mic, so they outlive one that stops.
    std::atomic<PluginVoice *> plugin{nullptr};
    std::array<Dial<float>, PluginLink::maxParameters> pluginDials;
    PluginVoice *plugged = nullptr;
    float filtered = 0, sideFiltered = 0;
    // What a written word can hold, by the desk's names and in the desk's units.
    struct Named {
        std::string name;
        Holdable *dial;
        float (*unit)(float);
    };
    std::vector<Named> dials;
    void nameDials();
    const Named *named(const char *name) const {
        const auto found = std::find_if(dials.begin(), dials.end(), [&](const Named &d) { return d.name == name; });
        return found == dials.end() ? nullptr : &*found;
    }
    WordThrows throws;
    // `borrowed` settings belong to a voice that is finishing or getting ready, not to the one that sings.
    std::vector<Holdable *> holding[Holdable::stages], borrowed, dropped;
    // What pitch correction does to the lead. It depends on the voice it is meant for, which can
    // still be on its way when tuning meets the word.
    struct Tuning {
        bool tune, rubber, harmony;
        bool operator==(const Tuning &o) const { return tune == o.tune && rubber == o.rubber && harmony == o.harmony; }
        bool shares(const Tuning &o) const {
            return (tune && !rubber && o.tune && !o.rubber) ||
                ((harmony || (tune && rubber)) && (o.harmony || (o.tune && o.rubber)));
        }
    };
    bool aimed = false;
    int aim = 0;
    Tuning tuning() const {
        const int target = aimed ? aim : voice.written();
        return {tuned && !tunesChord(target), rubberBandTuning, addHarmony && target != rubberChord};
    }
    static bool shares(int a, int b) { return a == b || (usesCarrier(a) && usesCarrier(b)); }
    Handover retune, revoice;
    Tuning oldTuning{}, nextTuning{};
    int oldVoice = 0, nextVoice = 0;
    bool tuningSoon = false, voiceSoon = false, tuningReady = false, voiceReady = false;
    bool strictRoom = false, echoHeld = false, joined = true;
    float echoMix = 0, lastMid = 0, lastSide = 0;
    Seam seam[2];
    double expected = NAN;
    std::atomic<unsigned> pluginLate{0};
    int pluginGuideNote = -1;
    static constexpr double tunerLag(bool rubber) { return rubber ? .0115 : .033; }
    // A new pitch is heard this long after it is set. Rubber Band applies it to audio already inside.
    static constexpr double tunerLead(bool rubber) { return rubber ? .0015 : .033; }
    // Seconds between the mic and each stage, measured through the desk.
    double lag(int stage) const {
        if (stage == Holdable::tuning) return 0;
        const auto t = tuning();
        const double tuner = t.tune ? tunerLag(t.rubber) : 0;
        if (stage == Holdable::voice) return tuner;
        const double late = tuner + throat.late(48000);
        const int v = voice;
        return late + (v == pitchShift ? LivePitch::late(semitones) / 48000. : v == talVocoder ? ScoredVoiceEffect::talDelay : v == talkBox ? .009 : v == pluginVoice ? pluginLate / 48000. : v == rubberChord ? .0145 :
                        v == tunelet ? .0365 : v == chorale ? .0495 : 0);
    }
    void enter(int stage, const WordWindow *window, double rate);
    void expect(int stage, const WordWindow *window);
    void giveBack() {
        for (auto *d : borrowed) d->drop();
        borrowed.clear();
    }
    // Bracket each block's calls to `enter` and `expect`.
    void look() {
        tuningReady = tuningSoon;
        voiceReady = voiceSoon;
        tuningSoon = voiceSoon = false;
    }
    void looked() {
        if (voiceReady && !voiceSoon && revoice.ring <= 0) giveBack();
    }
    void settle() {
        giveBack();
        retune.stop();
        revoice.stop();
        tuningSoon = voiceSoon = false;
        lastMid = lastSide = seam[0].gap = seam[1].gap = 0;
        joined = true;
    }
    void prepare(double rate) {
        for (auto *list : {&holding[0], &holding[1], &holding[2], &borrowed, &dropped}) list->reserve(256);
        throws.prepare(rate);
        tuner.reset(lead_tuner_new(rate));
        backingHarmony.prepare(rate);
        harmonyMix.prepare(rate);
        shifter.prepare(rate);
        effect.prepare(rate);
        compressor.prepare(rate);
        inputGate.reset();
        songGate.reset();
        doubler.prepare(rate);
        flange.prepare(rate);
        delay.prepare(rate);
        echo.prepare(rate);
        room.prepare(rate);
        hall.prepare(rate);
        sideDelay.prepare(rate);
        sideEcho.prepare(rate);
        sideRoom.prepare(rate);
        tone.prepare(rate);
        filtered = 0;
    }
};
inline void Lane::nameDials() {
    constexpr auto plain = [](float v) { return v; };
    constexpr auto percent = [](float v) { return v * .01f; };
    constexpr auto decibels = [](float v) { return v <= -60.f ? 0.f : std::pow(10.f, v / 20.f); };
    constexpr auto heat = [](float v) { return std::pow(10.f, v / 20.f) - 1; };
    const auto add = [&](const char *name, Holdable &dial, float (*unit)(float), int stage = Holdable::level) {
        dial.stage = stage;
        dials.push_back({name, &dial, unit});
    };
    for (auto &dial : pluginDials) dial.stage = Holdable::voice;
    add("voice", voice, plain, Holdable::voice);
    add("tuned", tuned, plain, Holdable::tuning);
    add("autoharmony", addHarmony, plain, Holdable::tuning);
    add("rubberband", rubberBandTuning, plain, Holdable::tuning);
    add("retune_ms", retuneMs, plain, Holdable::tuning);
    add("harmony_level_db", harmonyMix.level, decibels, Holdable::tuning);
    add("harmony_pan", harmonyMix.pan, percent, Holdable::tuning);
    add("harmony_width", harmonyMix.width, percent, Holdable::tuning);
    add("semitones", semitones, plain, Holdable::voice);
    add("pitch_wet", pitchWet, plain, Holdable::voice);
    add("preserve_formants", preserveFormants, plain, Holdable::voice);
    add("midi_hold", effect.holdNotes, plain, Holdable::voice);
    add("lead", effect.targetLead, percent, Holdable::voice);
    add("stereo_width", effect.stereoWidth, percent, Holdable::voice);
    add("tal_source_level", talSourceLevel, percent, Holdable::voice);
    add("vocoder.0", effect.targetMix, percent, Holdable::voice);
    add("vocoder.1", effect.targetClarity, percent, Holdable::voice);
    add("vocoder.2", effect.attackMs, plain, Holdable::voice);
    add("vocoder.3", effect.releaseMs, plain, Holdable::voice);
    add("vocoder.4", effect.formant, plain, Holdable::voice);
    add("vocoder.5", effect.targetHarmonics, percent, Holdable::voice);
    add("vocoder.7", effect.glideMs, plain, Holdable::voice);
    add("talkbox_consonants", effect.talkDials.hiss, plain, Holdable::voice);
    add("talkbox_treble", effect.talkDials.treble, plain, Holdable::voice);
    add("talkbox_smooth", effect.talkDials.smooth, percent, Holdable::voice);
    add("talkbox_double", effect.talkDials.wide, percent, Holdable::voice);
    add("talkbox_dips", effect.talkDials.dips, percent, Holdable::voice);
    add("talkbox_scoop", effect.talkDials.scoop, plain, Holdable::voice);
    add("realvoc_wet", effect.realDials.wet, percent, Holdable::voice);
    add("realvoc_richness", effect.realDials.richness, percent, Holdable::voice);
    add("realvoc_hold", effect.realDials.hold, percent, Holdable::voice);
    add("realvoc_clarity", effect.realDials.clarity, percent, Holdable::voice);
    add("realvoc_attack", effect.realDials.attackMs, plain, Holdable::voice);
    add("realvoc_release", effect.realDials.releaseMs, plain, Holdable::voice);
    add("realvoc_stems", effect.realDials.stems, plain, Holdable::voice);
    add("chord.wet", effect.chordSound.wet, percent, Holdable::voice);
    add("chord.voices", effect.chordSound.voices, plain, Holdable::voice);
    add("chord.tone", effect.chordSound.treble, decibels, Holdable::voice);
    add("chord.detune", effect.chordSound.detune, percent, Holdable::voice);
    add("chord.drive", effect.chordSound.drive, heat, Holdable::voice);
    add("chord.formants", effect.chordSound.preserve, plain, Holdable::voice);
    add("pulse.enabled", pulse, plain);
    add("delay.enabled", delayOn, plain);
    static const char *const values[] = {"values.0", "values.1", "values.2", "values.3",
                                         "values.4", "values.5", "values.6", "values.7"};
    for (unsigned i = 0; i < knobs.size(); ++i) add(values[i], knobs[i], plain);
    add("filter_low", filter.lowCut, plain);
    add("filter_high", filter.highCut, plain);
    add("filter_resonance", filter.resonance, plain);
    add("filter_presence", filter.presence, plain);
    add("drive", drive.level, plain);
    add("delay_low_cut", delayLowCut, plain);
    add("delay_tone", delayTone, plain);
    add("delay_pan", delayPan, percent);
    add("delay_hold", delayHold, plain);
    add("double", doubler.amount, percent);
    add("flange", flange.amount, percent);
    add("flange_time", flange.time, plain);
    add("throat", throatLength, plain);
    add("compressor.enabled", dynamics.compressor, plain);
    add("compressor.threshold", dynamics.thresholdDB, plain);
    add("compressor.ratio", dynamics.ratio, plain);
    add("compressor.attack", dynamics.attackMs, plain);
    add("compressor.release", dynamics.releaseMs, plain);
    add("compressor.makeup", dynamics.makeupDB, plain);
    add("compressor.room_floor", dynamics.floorDB, plain);
    add("gate_db", songGateDB, plain, Holdable::tuning);
    add("limiter_db", dynamics.ceilingDB, plain);
    add("reverb", roomMix, percent);
    add("reverb_time", reverbTime, plain);
    add("reverb_low_cut", reverbLowCut, plain);
    add("pan", pan, percent);
    add("volume", volume, percent);
    add("mute", muted, plain);
}
// Called between two blocks on the audio thread, on the sample where one stage meets the edge of a word.
inline void Lane::enter(int stage, const WordWindow *window, double rate) {
    const Tuning oldPitch = tuning();
    const int old = voice;
    const bool pulsed = pulse;
    if (stage == Holdable::voice) giveBack();
    dropped.swap(holding[stage]);
    holding[stage].clear();
    for (auto *d : dropped) d->drop();
    if (window)
        for (auto &h : window->holds[stage]) {
            h.dial->hold(h.value);
            holding[stage].push_back(h.dial);
        }
    if (stage == Holdable::tuning) {
        aimed = false;
        if (window)
            for (auto &h : window->holds[Holdable::voice])
                if (h.dial == &voice) {
                    aimed = true;
                    aim = int(h.value);
                }
        const Tuning now = tuning();
        if (now == oldPitch) return;
        oldTuning = oldPitch;
        retune.primed = tuningReady && now == nextTuning;
        if (now.shares(oldPitch)) {
            retune.stop();
            joined = false;
        } else retune.start(.05 * rate);
    } else if (stage == Holdable::voice) {
        if (voice == old) return;
        oldVoice = old;
        revoice.primed = voiceReady && voice == nextVoice;
        if (shares(old, voice)) {
            revoice.stop();
            joined = false;
            return;
        }
        revoice.start(((usesCarrier(old) || old == realVocoder) ? .35 : .045) * rate);
        for (auto *d : dropped)
            if (d != &voice && !d->held()) {
                d->keep();
                borrowed.push_back(d);
            }
    } else if (pulse != pulsed) joined = false;
}
// The next edge is a few milliseconds away. Start whatever will sing after it on the same mic.
inline void Lane::expect(int stage, const WordWindow *window) {
    const auto after = [&](auto &dial) {
        if (window)
            for (auto &h : window->holds[dial.stage])
                if (h.dial == &dial) return decltype(dial.written())(h.value);
        return dial.written();
    };
    if (stage == Holdable::tuning) {
        const int target = after(voice);
        nextTuning = {after(tuned) && !tunesChord(target), after(rubberBandTuning),
                      after(addHarmony) && target != rubberChord};
        tuningSoon = retune.ring <= 0 && !nextTuning.shares(tuning());
        return;
    }
    nextVoice = after(voice);
    if (shares(nextVoice, voice)) return;
    if (revoice.ring > 0) {
        revoice.hurry(48000);
        return;
    }
    if (window)
        for (auto &h : window->holds[Holdable::voice])
            if (h.dial != &voice && !h.dial->held()) {
                h.dial->hold(h.value);
                borrowed.push_back(h.dial);
            }
    voiceSoon = true;
}
struct RealCarrierBus {
    static constexpr unsigned maxStems = 8;
    unsigned stemCount = 0;
    uint32_t drumMask = 0;
    bool hasBed = false;
    std::array<Block, maxStems> stemMid{};
    std::array<Block, maxStems> stemSide{};
    Block bedMid{}, bedSide{};

    void clear() {
        stemCount = 0;
        drumMask = 0;
        hasBed = false;
    }

    void mixFor(uint32_t mask, unsigned n, float *midOut, float *sideOut, bool &active) const {
        active = false;
        std::fill_n(midOut, n, 0.f);
        std::fill_n(sideOut, n, 0.f);
        if (stemCount > 0) {
            const uint32_t all = (stemCount >= 32u) ? ~0u : ((1u << stemCount) - 1u);
            uint32_t use = mask & all;
            if (!use) use = all & ~drumMask; // Auto: all melodic (non-drum) stems
            if (!use) use = all;             // Fallback if only drum stem exists
            for (unsigned s = 0; s < stemCount; ++s) {
                if (!(use & (1u << s))) continue;
                for (unsigned i = 0; i < n; ++i) {
                    midOut[i] += stemMid[s][i];
                    sideOut[i] += stemSide[s][i];
                }
                active = true;
            }
            return;
        }
        if (hasBed) {
            std::copy_n(bedMid.data(), n, midOut);
            std::copy_n(bedSide.data(), n, sideOut);
            active = true;
        }
    }
};
struct FourMixer {
    uint64_t frame = 0; // Of the sound card, at the start of this piece of the callback.
    Lane lane[lanes];
    double sourceTime[lanes] = {-1, -1, -1, -1};
    double scoreBar[lanes] = {NAN, NAN, NAN, NAN};
    double albumBar[lanes] = {};
    const VocalKey *clipKey[lanes] = {};
    const BackingLine *clipHarmony[lanes] = {};
    const LeadPitch *clipPitch[lanes] = {};
    const Score *clipScore[lanes] = {};
    double clipTime[lanes] = {}, clipSpeed[lanes] = {};
    double roomBar = NAN;
    double recordedBar = NAN, barStep = 0; // Where the recording is between its own bar lines.
    double rate = 48000, time = 0;
    std::atomic<double> bpm{101}, sync{0};
    std::atomic<unsigned> revision{0};
    unsigned lastRevision = 0;
    static constexpr int maxSamples = 10;
    std::array<std::atomic<const Sample *>, maxSamples> sampleSlots{};
    std::map<std::string, Score> scores;
    std::array<BuilderSound,voicePresetSlots> voicePresets{};
    Score auditionPitch;
    FourMixer() {
        auditionPitch.notes.push_back({0, 1e9, 48}); // C3 for an unscored microphone.
        auditionPitch.compile();
    }
    LiveDynamics limiter;
    DynamicsControls master;
    // Without studio mics, whoever sings or raps stands 6 dB further in front of the music and the robots.
    // The rest gives way for most of it: a loud song has no room left under the output ceiling.
    static constexpr float voicesUp = 1.2589254f, restDown = .6309573f; // +2 and -4 dB
    std::atomic<bool> studioMics{true};
    float restGain() const { return studioMics.load() ? 1.f : restDown; }
    float voiceGain(int voice) const { return (usesCarrier(voice) || voice == realVocoder) ? restGain() : studioMics.load() ? 1.f : voicesUp; }
    // An offline bounce also collects each mic's return, before the shared limiter.
    float *returns[lanes][2]{};
    stage::EarRing *ears = nullptr; // Four, for the game stage.
    float captured[lanes][quantum]{};
    float played = 0; // The power of the backing in the last block.
    void prepare(double hz) {
        rate = hz;
        limiter.prepare(hz);
        for (auto &l : lane)
            l.prepare(hz);
    }
    template <class Transform>
    void renderCaptured(float *left, float *right, unsigned n, Transform transform,
                        unsigned testing, int carrierLane, Block &backingLeft, Block &backingRight,
                        const RealCarrierBus *realCarrier = nullptr) {
        auto rev = revision.load();
        if (rev != lastRevision) {
            time = sync.load();
            lastRevision = rev;
        }
        const double rawBpm = bpm.load();
        const double safeBpm = std::isfinite(rawBpm) && rawBpm > 0 ? rawBpm : 120.;
        double beat = 60 / safeBpm;
        std::fill_n(left, n, 0);
        std::fill_n(right, n, 0);
        Block audition, rawCarrier, carrierSide;
        float arriving[lanes]{}; // The power at each mic in this block. They all hear whoever is singing.
        float sends[lanes]{}; // How much of that power each mic passes on to the speakers.
        for (unsigned j = 0; j < lanes; ++j) {
            if (!lane[j].live.load() || testing & (1u << j)) continue; // A test vocal is not in the room.
            for (unsigned i = 0; i < n; ++i) arriving[j] += captured[j][i] * captured[j][i] / n;
            if (!std::isfinite(arriving[j])) arriving[j] = 0;
            const float sent = lane[j].muted ? 0.f : lane[j].gainNow * lane[j].volume;
            sends[j] = sent * sent;
        }
        for (unsigned j = 0; j < lanes; j++) {
            auto &l = lane[j];
            Block side{};
            const int voice = l.voice.load();
            const bool strictRoom = fullyWet(l.voice.written());
            if (strictRoom && !l.strictRoom) {
                // Drop dry samples already stored by the previous effect.
                l.delay.clear();
                l.echo.clear();
                l.sideEcho.clear();
                l.sideDelay.clear();
                l.tone.clear();
                l.sideRoom.process(nullptr,0,0);
                l.sideFiltered=0;
                l.room.process(nullptr,0,0);
                l.hall.clear();
                l.filtered=0;
                l.clearEffects();
            }
            l.strictRoom = strictRoom;
            l.strict = fullyWet(voice);
            int token = l.token.load();
            if (l.renderedToken != token) {
                l.samplePos = 0;
                l.renderedToken = token;
                if (!std::isfinite(roomBar)) l.effect.deselect();
            }
            const bool playing = std::isfinite(roomBar);
            // An example can keep a stopped mic working. A held word mustn't go on under it.
            if (!playing && l.throws.ringing()) l.throws.cut();
            bool testInput = testing & (1u << j);
            if (!testInput) l.testGain = -1;
            int id = testInput ? -1 : l.sampleID.load();
            bool live = playing && (testInput || l.live.load());
            unsigned auditionFrames = 0;
            float peak = 0;
            const Score *score = l.score.load();
            int leader = l.follows.load();
            unsigned source = (leader >= 0 && leader < int(lanes)) ? unsigned(leader) : j;
            const Score *clip = clipScore[source];
            const bool onClip = score && clip && !score->backingFamily.empty()
                && score->backingFamily == clip->backingFamily;
            if (onClip) score = clip;
            const int version = l.midiVersion.load();
            const VocalPart *vocal = score && version < 0 ? score->voice(version) : nullptr;
            if (score) score = version < 0 ? (vocal ? vocal->score : nullptr) : score->version(version);
            const bool monitor = int(j) == carrierLane && score;
            const float gateDB = l.gateDB.load();
            const bool gateLive = live && !testInput && gateDB > -80;
            if (!gateLive) l.inputGate.reset();
            const float songGateDB = l.songGateDB.load();
            const bool songGateLive = gateLive && songGateDB > -80 && l.dynamics.compressor.load();
            if (!songGateLive) l.songGate.reset();
            if ((!playing && id < 0) ||
                (!monitor && !live && id < 0 && !l.delayOn && !l.pulse && l.roomMix.load() == 0
                 && !l.throws.ringing() && !l.hall.ringing())) {
                if (!playing && id < 0) {
                    l.delay.clear();
                    l.echo.clear();
                    l.sideDelay.clear();
                    l.sideEcho.clear();
                    l.tone.clear();
                    l.filtered = 0;
                    l.sideFiltered = 0;
                }
                l.room.process(nullptr, 0, 0);
                l.sideRoom.process(nullptr, 0, 0);
                if (l.hall.ringing()) l.hall.clear();
                l.hallSend = 0;
                l.panned = l.pan;
                l.effect.deselect();
                l.peak = 0;
                l.wasTuned=false;
                l.pitchActive=false;
                l.shifting=false;
                l.backingHarmony.stop();
                l.harmonyMix.reset();
                l.sourceGain = 0;
                l.plugged = nullptr;
                l.effect.chordSound.clear();
                l.outputGain = l.muted ? 0.f : l.volume * voiceGain(voice);
                l.throws.clear();
                l.clearEffects();
                l.settle();
                continue;
            }
            const VoiceGate::Threshold threshold(gateDB), songThreshold(songGateDB);
            const bool autoOn = l.autoLevel.load(std::memory_order_relaxed);
            const float baseDB = l.baseGainDB.load(std::memory_order_relaxed);
            if (autoOn && !l.wasAutoLevel) l.singing.resetFrom(baseDB);
            l.wasAutoLevel = autoOn;
            l.singing.begin();
            // Part of the compressor: switching Comp off leaves the mic raw (0 dB).
            // Switching Auto-level off holds the mic's calibrated base gain without chasing the singer.
            const bool compOn = l.dynamics.compressor.load();
            const float gainDB = testInput || !compOn ? 0.f : (autoOn ? l.singing.db() : baseDB);
            const float inputGain = std::pow(10.f, gainDB / 20);
            const float gainGlide = -std::expm1(-60.f / rate);
            const unsigned frameStep = std::max(1u, unsigned(.025 * rate));
            l.roomFloor = l.dynamics.floorDB.load() + gainDB;
            float others = 0, rival = 0;
            for (unsigned k = 0; k < lanes; ++k)
                if (k != j) others = std::max(others, arriving[k]), rival = std::max(rival, arriving[k] * sends[k]);
            const Sample *sampleRef = (id >= 0 && id < maxSamples) ? sampleSlots[id].load(std::memory_order_acquire) : nullptr;
            for (unsigned i = 0; i < n; i++) {
                float raw = live ? captured[j][i] : 0;
                float x = std::isfinite(raw) ? raw : 0.f;
                float meter = x; // Keep showing the raw room level with the gate shut.
                if (gateLive) x *= l.inputGate.next(x, threshold);
                if (live && !testInput) {
                    l.singing.add(meter, x, others, played, frameStep, autoOn && compOn, rate, sends[j], rival);
                    l.gainNow = std::abs(inputGain - l.gainNow) < 1.e-4f ? inputGain : l.gainNow + gainGlide * (inputGain - l.gainNow);
                    x *= l.gainNow;
                    if (songGateLive) x *= l.songGate.next(x, songThreshold);
                }
                if (id >= 0) {
                    if (sampleRef) {
                        size_t at = size_t(std::max(0., l.samplePos));
                        if (at < sampleRef->data.size()) {
                            if (id == 0) {
                                x += sampleRef->data[at];
                                meter = x;
                            } else {
                                // Keep the mic feeding its worker while the example plays.
                                audition[i] = meter = sampleRef->data[at];
                                ++auditionFrames;
                            }
                            l.samplePos += sampleRef->rate / rate;
                        } else if (l.token.load() == token) {
                            int expected = id;
                            l.sampleID.compare_exchange_strong(expected, -1);
                        }
                    } else if (l.token.load() == token) {
                        int expected = id;
                        l.sampleID.compare_exchange_strong(expected, -1);
                    }
                }
                l.signal[i] = x;
                peak = std::max(peak, std::abs(meter));
            }
            l.peak = std::max(peak, l.peak.load() * .95f);
            // The stage hears the singer before any tuning or effect.
            if (ears && live && id < 0)
                ears[j].add(l.signal.data(), nullptr, n, roomBar, safeBpm / (240 * rate), testInput ? 1.f : l.gainNow, voice);
            Block backingVoice{};
            const auto *line = version < 0 ? (vocal ? &vocal->harmonies : nullptr) : clipHarmony[source];
            bool tuning = false, charted = false, harmonized = false;
            auto tune = [&](const Lane::Tuning &use, Block &signal, Block &backingVoice) {
                const bool harmonize = use.harmony && line && !line->empty() && (live || id==0);
                const bool rubber = use.rubber, tune = use.tune && (rubber || l.tuner);
                const bool tuneletLead=tune && !rubber;
                const bool runChart=harmonize || (rubber && tune);
                if (tuneletLead && !l.wasTuned) lead_tuner_reset(l.tuner.get());
                const double step=clipSpeed[source]/rate;
                // Aim for what the recording sings when this voice leaves the engine.
                const auto *melody=l.tone.follow.load() && clipPitch[source] && !clipPitch[source]->empty() ? clipPitch[source] : nullptr;
                const double ahead=clipSpeed[source]*Lane::tunerLead(rubber);
                for (unsigned pos=0; (harmonize || tune) && pos<n;) {
                    double at=clipTime[source]+pos*step, end=INFINITY;
                    const auto *tonality=clipKey[source];
                    unsigned key=tonality ? tonality->at(at,end) : 0;
                    // Written tuning notes replace the song's key on this mic.
                    if (const unsigned notes=l.tone.notes.load()) key=notes;
                    unsigned count=n-pos;
                    if (std::isfinite(end) && std::isfinite(at) && step>0) {
                        const double dist = std::ceil((end-at)/step-1e-7);
                        if (std::isfinite(dist))
                            count=unsigned(std::clamp(dist,1.,double(count)));
                    }
                    float sung=NAN;
                    if (melody) {
                        count=std::min(64u,count);
                        sung=melody->at(at+ahead+.5*count*step);
                    }
                    if (runChart) {
                        // With no backing chart the same Rubber Band reader tunes just the lead.
                        static const BackingLine empty;
                        unsigned mask = tune && rubber ? l.scale() : l.harmonyMask.load();
                        l.backingHarmony.render(signal.data()+pos,backingVoice.data()+pos,count,
                                                harmonize ? *line : empty,at,step,key ? key : mask,
                                                l.retuneMs,tune,rubber,sung);
                    }
                    if (tuneletLead) {
                        lead_tuner_follow(l.tuner.get(),sung);
                        lead_tuner_render(l.tuner.get(),key ? key : l.scale(),l.retuneMs,
                                          signal.data()+pos,count);
                    }
                    pos+=count;
                }
                tuning |= tuneletLead;
                charted |= runChart;
                return harmonize;
            };
            const auto lead = l.tuning();
            if (l.retune.ring > 0) {
                Block old, oldBacking{};
                l.retune.split(l.signal, old, n, rate);
                harmonized |= tune(l.oldTuning, old, oldBacking);
                harmonized |= tune(lead, l.signal, backingVoice);
                l.retune.join(l.signal, old, n, rate);
                l.retune.join(backingVoice, oldBacking, n, rate);
                l.retune.advance(n, rate);
            } else {
                if (l.tuningSoon) {
                    Block ahead = l.signal, unheard{};
                    tune(l.nextTuning, ahead, unheard);
                }
                harmonized |= tune(lead, l.signal, backingVoice);
            }
            l.wasTuned=tuning;
            if (!charted) l.backingHarmony.stop();
            bool pitched = false, shifted = false, scored = false, sourced = false, chorded = false;
            PluginVoice *plugged = nullptr;
            auto sing = [&](int voice, Block &signal, Block &side, bool monitor) {
                PluginVoice *plugin = voice == pluginVoice ? l.plugin.load() : nullptr;
                const bool carries = monitor || plugin;
                Block input = signal; // The song's synth leaves the mic itself to the plug-in.
                Pitches keys;
                if (plugin) std::fill_n(rawCarrier.data(), n, 0.f), std::fill_n(carrierSide.data(), n, 0.f);
                const bool strict = fullyWet(voice);
                const auto *patch = namedVoice(voice) ? &voicePresets[firstVoicePreset-voice] : nullptr;
                const Score *notes = score || !patch ? score : &auditionPitch;
                if (live && voice >= 3)
                    transform(j, signal.data(), n);
                const int steps = l.semitones.load();
                const float mix = l.pitchWet.load() * .01f;
                if (voice == pitchShift && steps && mix > 0) {
                    // On the way out only the shifted half still has something to finish.
                    const bool leaving = l.revoice.ring > 0 && voice == l.oldVoice;
                    const unsigned behind = mix < 1 && !leaving ? LivePitch::late(steps) : 0;
                    if (!l.pitchActive) {
                        l.pitch.reset(LivePitch::cushion(steps));
                        l.pitchDry.reset(behind);
                    }
                    Block wet;
                    l.pitch.process(signal.data(), wet.data(), n, steps, l.preserveFormants.load());
                    l.pitchDry.process(signal.data(), n, behind);
                    for (unsigned i = 0; i < n; ++i)
                        signal[i] = (1 - mix) * signal[i] + mix * wet[i];
                    pitched = true;
                }
                if (id <= 0 && voice == 2) {
                    if (!l.shifting)
                        l.shifter.reset();
                    for (unsigned i = 0; i < n; i++)
                        signal[i] = limitVoice(l.shifter.process(signal[i]));
                    shifted = true;
                }
                if (id <= 0 && voice == realVocoder) {
                    Block cMid{}, cSide{};
                    bool hasReal = false;
                    if (realCarrier)
                        realCarrier->mixFor(uint32_t(std::max(0, l.effect.realDials.stems.load())), n,
                                            cMid.data(), cSide.data(), hasReal);
                    l.effect.processRealInstrument(signal.data(), side.data(), n,
                                                   cMid.data(), cSide.data(), hasReal, l.roomFloor);
                    scored = true;
                    return;
                }
                // Preserve this mic after its gate, before the scored effect.
                if (voice == talVocoder || voice == rubberChord)
                    std::copy_n(signal.begin(), n, l.wet.begin());
                const bool preview = !playing;
                const bool vocode = voice != pluginVoice && (id <= 0 || strict) && usesCarrier(voice);
                Block restGate{};
                bool gateRests = false, guideActive = false;
                float guideDetune = 0.5f, guideFormant = 0.5f;
                if ((carries || vocode) && notes && (!preview || id == 0)) {
                    double tempo = l.scoreBpm.load();
                    double start = sourceTime[source] >= 0 ? sourceTime[source] : time;
                    double speed = 1;
                    if (onClip && !preview) {
                        start = clipTime[source];
                        speed = clipSpeed[source];
                    } else if (tempo > 0 && std::isfinite(scoreBar[source])) {
                        if (notes->recordingGrid.bpm > 0) {
                            start = notes->recordingGrid.seconds(albumBar[source]);
                            speed = notes->recordingGrid.secondsPerBar(start) * bpm.load()/240.;
                        } else {
                            start = scoreBar[source]*240./tempo;
                            speed = bpm.load()/tempo;
                        }
                    }
                    if (preview && tempo > 0) speed = bpm.load()/tempo;
                    const double step = speed / rate;
                    if (plugin && !preview && !l.effect.holdNotes.load() && !notes->guide.empty()) {
                        // Direct original-audio guide: drives continuous pitch (MIDI + Detune), continuous
                        // throat (Formant), and 0.33 ms output gating directly from the isolated recording!
                        gateRests = true;
                        constexpr unsigned stride = 16;
                        Score::GuideFrame gf{};
                        for (unsigned i = 0; i < n; i += stride) {
                            notes->guideAt(start + i * step, gf);
                            std::fill_n(restGate.begin() + i, std::min(stride, n - i), gf.gate);
                        }
                        const double noteTime = start + plugin->late() * step;
                        Score::GuideFrame gn{};
                        if (notes->guideAt(noteTime, gn) && std::isfinite(gn.pitch)) {
                            int target = l.pluginGuideNote;
                            if (target < 0 || std::abs(double(gn.pitch) - double(target)) > 0.72)
                                target = std::clamp(int(std::lround(gn.pitch)), 0, 127);
                            l.pluginGuideNote = target;
                            keys.set(size_t(target));
                            const double frac = std::clamp(double(gn.pitch) - double(target), -1.0, 1.0);
                            const double hz = 440.0 * std::pow(2.0, frac / 12.0);
                            guideDetune = float(std::clamp((hz - 415.3047) / (466.1638 - 415.3047), 0.0, 1.0));
                            guideFormant = std::clamp((gn.formant + 12.f) / 24.f, 0.f, 1.f);
                            guideActive = true;
                        } else {
                            l.pluginGuideNote = -1;
                        }
                    } else if (plugin && !preview && !l.effect.holdNotes.load() && !notes->frames.empty()) {
                        // Enforce written rests on scored plug-ins when hold_notes = off (0.33 ms resolution).
                        // Gate the output directly at recording time `start` (0 ms lag vs drums), and pre-arm
                        // the plug-in's MIDI notes ahead by `plugin->late()` so pitch locks behind the closed gate.
                        gateRests = true;
                        constexpr unsigned stride = 16;
                        for (unsigned i = 0; i < n; i += stride) {
                            const auto *f = notes->at(start + i * step, true);
                            const float open = f && f->held.any() ? 1.f : 0.f;
                            std::fill_n(restGate.begin() + i, std::min(stride, n - i), open);
                        }
                        const double noteTime = start + plugin->late() * step;
                        if (const auto *frame = notes->at(noteTime, true); frame && frame->held.any()) {
                            keys = frame->held;
                        } else {
                            const double local = notes->localTime(noteTime);
                            auto next = std::upper_bound(notes->frames.begin(), notes->frames.end(), local,
                                [](double t, const Score::Frame &fr) { return t < fr.start; });
                            while (next != notes->frames.end() && next->held.none()) ++next;
                            if (next != notes->frames.end()) keys = next->held;
                        }
                    } else if (const auto *frame = plugin ? notes->at(start, true) : nullptr) {
                        keys = frame->held;
                    }
                    l.effect.process(plugin ? input.data() : signal.data(), n, start, *notes, vocode ? voice : 0, speed,
                                     preview, carries ? rawCarrier.data() : nullptr,
                                     carries ? carrierSide.data() : nullptr, side.data(), beat, j,
                                     l.roomFloor, patch);
                    scored = true;
                    if (monitor)
                        for (unsigned i = 0; i < n; ++i) {
                            backingLeft[i] = .5f * (rawCarrier[i]-carrierSide[i]);
                            backingRight[i] = .5f * (rawCarrier[i]+carrierSide[i]);
                        }
                } else if (strict) std::fill_n(signal.data(),n,0.f);
                if (plugin) {
                    if (plugin != l.plugged) {
                        plugin->begin(frame);
                        l.pluginGuideNote = -1;
                    }
                    plugged = plugin;
                    plugin->notes(keys);
                    for (int i = 0; i < plugin->info().count; ++i) {
                        const auto &param = plugin->info().parameters[i];
                        if ((param.flags & 2) && param.steps == 0) continue;
                        float val = l.pluginDials[i];
                        if (guideActive) {
                            if (!std::strcmp(param.name, "Detune")) val = guideDetune;
                            else if (!std::strcmp(param.name, "Formant")) val = guideFormant;
                            else if (!std::strcmp(param.name, "Retune Speed")) val = 1.f;
                        }
                        plugin->set(i, val);
                    }
                    Block left, right;
                    for (unsigned i = 0; i < n; ++i) {
                        left[i] = rawCarrier[i] - carrierSide[i];
                        right[i] = rawCarrier[i] + carrierSide[i];
                    }
                    plugin->render(signal.data(), left.data(), right.data(), n, l.talSourceLevel, float(safeBpm),
                                   gateRests ? restGate.data() : nullptr);
                    for (unsigned i = 0; i < n; ++i) {
                        signal[i] = limitVoice(.5f * (left[i] + right[i]));
                        side[i] = .5f * (right[i] - left[i]);
                    }
                }
                if (voice == talVocoder) {
                    const float target = l.talSourceLevel.load();
                    const float step = 1.f / (.005f * rate);
                    for (unsigned i = 0; i < n; ++i) {
                        l.sourceGain += std::clamp(target - l.sourceGain, -step, step);
                        signal[i] += l.sourceGain * l.wet[i];
                    }
                    sourced = true;
                }
                if (voice == rubberChord) {
                    l.effect.chordSound.blend(l.wet.data(), signal.data(), side.data(), n, rate);
                    chorded = true;
                }
            };
            if (l.revoice.ring > 0) {
                Block old, oldSide{};
                l.revoice.split(l.signal, old, n, rate);
                if (!monitor || !usesCarrier(l.oldVoice)) sing(l.oldVoice, old, oldSide, false);
                sing(voice, l.signal, side, monitor);
                l.revoice.join(l.signal, old, n, rate);
                l.revoice.join(side, oldSide, n, rate);
                if (l.revoice.advance(n, rate)) l.giveBack();
            } else {
                if (l.voiceSoon && !(monitor && usesCarrier(l.nextVoice))) {
                    Block ahead = l.signal, unheard{};
                    sing(l.nextVoice, ahead, unheard, false);
                }
                sing(voice, l.signal, side, monitor);
            }
            l.pitchActive = pitched;
            l.shifting = shifted;
            if (!scored) l.effect.deselect();
            if (!sourced) l.sourceGain = 0;
            l.plugged = plugged;
            if (!chorded) l.effect.chordSound.clear();
            // Recorded character examples already contain the voice conversion.
            if (!l.strict) {
                std::copy_n(audition.begin(), auditionFrames, l.signal.begin());
                std::fill_n(side.begin(), auditionFrames, 0.f);
            }
            if (harmonized) l.harmonyMix.add(backingVoice.data(), l.signal.data(), side.data(), n);
            else l.harmonyMix.reset();
            if (l.pulse) {
                const float depth = l.knobs[0] * .01f, width = std::max(.02f, l.knobs[1] * .01f);
                const float blend = l.knobs[2] * .01f;
                const float coeff = 1 - std::exp(-2 * M_PI * (550 + 65 * l.knobs[3]) / rate);
                for (unsigned i = 0; i < n; i++) {
                    float dry = l.signal[i];
                    l.filtered += coeff * (dry - l.filtered);
                    double beats = std::isfinite(roomBar) ? 4 * roomBar : time / beat;
                    double phase = beats + i/(rate*beat);
                    phase -= std::floor(phase);
                    float env = phase < width ? std::sin(M_PI * phase / width) : 0;
                    float wetGain=blend * (1 - depth + depth * env);
                    l.signal[i] = dry * (1 - blend) + wetGain * l.filtered;
                    l.sideFiltered += coeff * (side[i] - l.sideFiltered);
                    side[i] = side[i] * (1 - blend) + wetGain * l.sideFiltered;
                }
            }
            if (!l.joined) {
                l.seam[0].gap = l.lastMid - l.signal[0];
                l.seam[1].gap = l.lastSide - side[0];
                l.joined = true;
            }
            for (unsigned i = 0; i < n && (l.seam[0].gap || l.seam[1].gap); ++i) {
                l.signal[i] += l.seam[0].next();
                side[i] += l.seam[1].next();
            }
            l.lastMid = l.signal[n-1];
            l.lastSide = side[n-1];
            // The throat is part of the voice, so harmonies share it and every effect repeats it.
            l.throat.process(l.signal.data(), n, l.throatLength);
            l.sideThroat.process(side.data(), n, l.throatLength);
            // Everything that repeats the voice from here on repeats it with these.
            l.filter.process(l.signal.data(), side.data(), n, rate);
            l.drive.process(l.signal.data(), side.data(), n, rate);
            l.doubler.process(l.signal.data(), side.data(), n, rate);
            // Note lengths in beats, in the order of the Delay time dial.
            constexpr double division[] = {.125, .25, .5, .75, 1, 2, 1/3., .375, 2/3., 1.5, 3, 4};
            const auto noteLength = [&](float knob) {
                return division[std::clamp(int(knob), 0, int(std::size(division)) - 1)];
            };
            // A pulse written for one word leaves its echo ringing.
            const bool pulsing = l.pulse;
            if (pulsing) {
                l.echoMix = l.knobs[7] * .01f;
                l.echoHeld = l.pulse.held();
            } else if (!l.echoHeld) l.echoMix = 0;
            l.echo.process(l.signal.data(), n, l.echoMix, beat, .28f, pulsing);
            l.sideEcho.process(side.data(), n, l.echoMix, beat, .28f, pulsing);
            l.compressor.processSinger(l.signal.data(), n, l.dynamics, side.data());
            l.tone.filter(l.signal.data(), side.data(), n);
            l.compressor.limitSinger(l.signal.data(), side.data(), n, l.dynamics);
            // A written fade or strike moves the singer and synth together, as a fader would.
            // The limiter comes first so that it can't flatten a strike.
            const auto *part = clipScore[j];
            if (playing && part && part->builder) {
                const auto *live = l.envelope.load();
                const auto &points = live && live->score == part ? live->points : part->builder->envelope;
                BuilderScore::shape(points, l.signal.data(), side.data(), n, clipTime[j], clipSpeed[j] / rate);
            }
            const bool recorded = std::isfinite(recordedBar);
            l.flange.process(l.signal.data(), side.data(), n, rate,
                             recorded ? recordedBar : std::isfinite(roomBar) ? roomBar : time / (4 * beat),
                             recorded ? barStep : 1 / (4 * beat * rate));
            // While a word holds its own echo or reverb, the desk's one gets no input and rings on.
            const bool ownEcho = l.delayOn.held() || l.knobs[4].held() || l.knobs[5].held() || l.knobs[6].held() ||
                l.delayLowCut.held() || l.delayTone.held() || l.delayPan.held() || l.delayHold.held();
            const bool ownRoom = l.roomMix.held() || l.reverbTime.held() || l.reverbLowCut.held();
            if (ownRoom) l.throws.reverb(l.reverbTime, l.reverbLowCut);
            if (ownEcho && l.delayOn && l.knobs[6] > 0)
                l.throws.echo({noteLength(l.knobs[4]), l.knobs[5] * .01f, l.knobs[6] * .01f, ownRoom ? l.roomMix.load() : 0.f,
                               l.delayPan, {l.delayLowCut, l.delayTone, l.delayHold > 0}, l.delayHold}, beat,
                              {{&l.delay, &l.sideDelay}, beat * noteLength(l.knobs[4].written()), l.echoPan});
            else l.throws.close();
            const bool throwing = ownRoom || l.throws.ringing();
            if (throwing) l.throws.repeat(l.signal.data(), side.data(), n, l.expected - l.lag(Holdable::level));
            const float delayMix = l.delayOn.written() ? l.knobs[6].written() * .01f : 0;
            const bool shaped = l.tone.shapesEcho();
            const float echo = shaped ? 0 : delayMix;
            const double seconds = beat * noteLength(l.knobs[4].written());
            const float feedback = l.knobs[5].written() * .01f, reverb = l.roomMix.written();
            const EchoColour colour{l.delayLowCut.written(), l.delayTone.written()};
            const float position = l.delayPan.written();
            if (position == 0 && l.echoPan == 0) {
                l.delay.process(l.signal.data(), n, echo, seconds, feedback, !ownEcho, colour);
                l.sideDelay.process(side.data(), n, echo, seconds, feedback, !ownEcho, colour);
            } else {
                Block repeats{}, across{};
                l.delay.process(l.signal.data(), repeats.data(), n, echo, seconds, feedback, !ownEcho, colour);
                l.sideDelay.process(side.data(), across.data(), n, echo, seconds, feedback, !ownEcho, colour);
                for (unsigned i = 0; i < n; ++i) {
                    l.echoPan += std::clamp(position - l.echoPan, -.001f, .001f);
                    mic_effects::Place(l.echoPan).apply(repeats[i], across[i]);
                    l.signal[i] += repeats[i];
                    side[i] += across[i];
                }
            }
            l.tone.echo(l.signal.data(), side.data(), n, shaped ? delayMix : 0, seconds, feedback, !ownEcho);
            if (throwing) l.throws.join(l.signal.data(), side.data(), n, ownRoom ? l.roomMix.load() : 0.f);
            const float rings = l.reverbTime.written(), lowCut = l.reverbLowCut.written(), hallSend = rings > 0 && !ownRoom ? reverb : 0.f;
            Block feed[2]{};
            const bool wide = hallSend > 0 || l.hallSend > 0;
            for (unsigned i = 0; i < n && wide; ++i) {
                l.hallSend += std::clamp(hallSend - l.hallSend, -1.f / 240, 1.f / 240);
                feed[0][i] = l.hallSend * l.signal[i];
                feed[1][i] = l.hallSend * side[i];
            }
            // A mic that changes rooms lets the old one ring out.
            if (!(rings > 0) || l.room.ringing()) {
                l.room.process(l.signal.data(), n, reverb, !ownRoom && !(rings > 0), lowCut);
                l.sideRoom.process(side.data(), n, reverb, !ownRoom && !(rings > 0), lowCut);
            }
            l.hall.add(feed[0].data(), feed[1].data(), l.signal.data(), side.data(), n, rings, lowCut);
            if (throwing) l.throws.reflect(l.signal.data(), side.data(), n);
            const float target = l.muted ? 0.f : l.volume * voiceGain(voice);
            if (l.outputGain < 0) l.outputGain = target;
            const float gainStep = 1.f / (.015 * rate);
            // A word's volume can be a ramp, which moves a little in every block.
            const mic_effects::Place from(l.panned);
            l.panned = mic_effects::glide(l.panned, l.pan, n, n, gainStep);
            const mic_effects::Place to(l.panned);
            const bool centred = from.across == 0 && to.across == 0;
            const float outputStep = l.volume.held() ? std::min(gainStep, std::abs(target - l.outputGain) / n) : gainStep;
            for (unsigned i = 0; i < n; i++) {
                l.outputGain += std::clamp(target - l.outputGain, -outputStep, outputStep);
                float mid = l.signal[i], width = side[i];
                if (!centred) {
                    const float t = (i + 1.f) / n, before = mid;
                    const float same = from.same + t * (to.same - from.same), across = from.across + t * (to.across - from.across);
                    mid = same * mid + across * width;
                    width = same * width + across * before;
                }
                l.signal[i] = l.outputGain * (mid - width);
                side[i] = l.outputGain * (mid + width);
            }
            // Trim last so nothing can compensate for a quieter test singer.
            // Use the saved setting from the first rehearsal sample.
            const float testTarget = l.testLevel.load();
            if (testInput && l.testGain < 0) l.testGain = testTarget;
            for (unsigned i = 0; i < n; ++i) {
                if (testInput)
                    l.testGain += std::clamp(testTarget - l.testGain, -gainStep, gainStep);
                const float gain = testInput ? l.testGain : 1.f;
                left[i] += gain * l.signal[i];
                right[i] += gain * side[i];
                if (returns[j][0]) {
                    returns[j][0][i] = gain * l.signal[i];
                    returns[j][1][i] = gain * side[i];
                }
            }
        }
        time += n / rate;
    }
};

} // namespace karaoke_four
