#pragma once
#include "LiveDynamics.h"
#include "LivePitch.h"
#include "RoomReverb.h"
#include "ScoredVoiceEffect.h"
#include "Singer.h"
#include "BackingHarmony.h"
#include "HarmonyMix.h"
#include "VocalDelay.h"
#include "VoiceGate.h"
#include <array>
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
struct Lane {
    Lane() { dynamics.ceilingDB = 0; } // Per-mic limiter bypassed until selected.
    std::atomic<bool> live{false}, tuned{false}, pulse{false}, delayOn{false};
    std::atomic<int> voice{0}, token{0}, sampleID{-1};
    int renderedToken = -1;
    std::atomic<unsigned> mask{0xfff};
    std::atomic<float> peak{0};
    std::array<std::atomic<float>, 8> knobs{};
    std::atomic<const Score *> score{nullptr};
    std::atomic<double> scoreBpm{0};
    std::atomic<int> follows{-1}, midiVersion{0};
    double samplePos = 0;
    std::unique_ptr<LeadTuner, decltype(&lead_tuner_free)> tuner{nullptr, lead_tuner_free};
    std::atomic<float> retuneMs{40};
    std::atomic<unsigned> harmonyMask{0xfff};
    std::atomic<bool> addHarmony{true}, rubberBandTuning{false};
    bool wasTuned=false;
    BackingHarmony backingHarmony;
    HarmonyMix harmonyMix;
    LivePitch pitch{48000};
    std::atomic<int> semitones{3}, pitchWet{100};
    std::atomic<bool> preserveFormants{true};
    bool pitchActive = false;
    TechnologicVoice shifter;
    bool shifting = false, strict = false;
    ScoredVoiceEffect effect;
    VoiceGate inputGate;
    std::atomic<float> gateDB{-80};
    LiveDynamics compressor;
    DynamicsControls dynamics;
    VocalDelay delay, echo, sideDelay, sideEcho;
    Block signal{}, wet{};
    RoomReverb room, sideRoom;
    std::atomic<float> roomMix{0};
    std::atomic<float> talSourceLevel{0};
    std::atomic<float> volume{1};
    std::atomic<float> testLevel{1};
    float testGain = -1;
    float outputGain = -1; // Adopt the saved fader on the first callback.
    float sourceGain = 0;
    float filtered = 0, sideFiltered = 0;
    void prepare(double rate) {
        tuner.reset(lead_tuner_new(rate));
        backingHarmony.prepare(rate);
        harmonyMix.prepare(rate);
        shifter.prepare(rate);
        effect.prepare(rate);
        compressor.prepare(rate);
        inputGate.reset();
        delay.prepare(rate);
        echo.prepare(rate);
        room.prepare(rate);
        sideDelay.prepare(rate);
        sideEcho.prepare(rate);
        sideRoom.prepare(rate);
        filtered = 0;
    }
};
struct FourMixer {
    Lane lane[lanes];
    double sourceTime[lanes] = {-1, -1, -1, -1};
    double scoreBar[lanes] = {NAN, NAN, NAN, NAN};
    double albumBar[lanes] = {};
    const VocalKey *clipKey[lanes] = {};
    const BackingLine *clipHarmony[lanes] = {};
    const Score *clipScore[lanes] = {};
    double clipTime[lanes] = {}, clipSpeed[lanes] = {};
    double roomBar = NAN;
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
    float captured[lanes][quantum]{};
    void prepare(double hz) {
        rate = hz;
        limiter.prepare(hz);
        for (auto &l : lane)
            l.prepare(hz);
    }
    template <class Transform>
    void renderCaptured(float *left, float *right, unsigned n, Transform transform,
                        unsigned testing, int carrierLane, Block &backingLeft, Block &backingRight) {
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
        for (unsigned j = 0; j < lanes; j++) {
            auto &l = lane[j];
            Block side{};
            const int voice = l.voice.load();
            if (fullyWet(voice) && !l.strict) {
                // Drop dry samples already stored by the previous effect.
                l.delay.clear();
                l.echo.clear();
                l.sideEcho.clear();
                l.sideDelay.clear();
                l.sideRoom.process(nullptr,0,0);
                l.sideFiltered=0;
                l.room.process(nullptr,0,0);
                l.filtered=0;
            }
            l.strict = fullyWet(voice);
            int token = l.token.load();
            if (l.renderedToken != token) {
                l.samplePos = 0;
                l.renderedToken = token;
                if (!std::isfinite(roomBar)) l.effect.deselect();
            }
            const bool playing = std::isfinite(roomBar);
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
            const auto *patch = namedVoice(voice) ? &voicePresets[firstVoicePreset-voice] : nullptr;
            if (patch && !score)
                score = &auditionPitch;
            if ((!playing && id < 0) ||
                (!monitor && !live && id < 0 && !l.delayOn && !l.pulse && l.roomMix.load() == 0)) {
                if (!playing && id < 0) {
                    l.delay.clear();
                    l.echo.clear();
                    l.sideDelay.clear();
                    l.sideEcho.clear();
                    l.filtered = 0;
                    l.sideFiltered = 0;
                }
                l.room.process(nullptr, 0, 0);
                l.sideRoom.process(nullptr, 0, 0);
                l.effect.deselect();
                l.peak = 0;
                l.wasTuned=false;
                l.pitchActive=false;
                l.shifting=false;
                l.backingHarmony.stop();
                l.harmonyMix.reset();
                l.sourceGain = 0;
                l.effect.chordSound.clear();
                l.outputGain = l.volume.load();
                continue;
            }
            const VoiceGate::Threshold threshold(gateDB);
            const Sample *sampleRef = (id >= 0 && id < maxSamples) ? sampleSlots[id].load(std::memory_order_acquire) : nullptr;
            for (unsigned i = 0; i < n; i++) {
                float raw = live ? captured[j][i] : 0;
                float x = std::isfinite(raw) ? raw : 0.f;
                float meter = x; // Keep showing the raw room level with the gate shut.
                if (gateLive) x *= l.inputGate.next(x, threshold);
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
            Block backingVoice{};
            const auto *line = version < 0 ? (vocal ? &vocal->harmonies : nullptr) : clipHarmony[source];
            const bool harmonize=voice!=rubberChord && l.addHarmony && line && !line->empty() && (live || id==0);
            const bool rubber=l.rubberBandTuning.load();
            const bool tune=l.tuned && !tunesChord(voice) && (rubber || l.tuner);
            const bool tuneletLead=tune && !rubber;
            const bool runChart=harmonize || (rubber && tune);
            if (!runChart) l.backingHarmony.stop();
            if (tuneletLead && !l.wasTuned) lead_tuner_reset(l.tuner.get());
            double step=clipSpeed[source]/rate;
            for (unsigned pos=0; (harmonize || tune) && pos<n;) {
                double at=clipTime[source]+pos*step, end=INFINITY;
                const auto *tonality=clipKey[source];
                unsigned key=tonality ? tonality->at(at,end) : 0;
                unsigned count=n-pos;
                if (std::isfinite(end) && std::isfinite(at) && step>0) {
                    const double dist = std::ceil((end-at)/step-1e-7);
                    if (std::isfinite(dist))
                        count=unsigned(std::clamp(dist,1.,double(count)));
                }
                if (runChart) {
                    // With no backing chart the same Rubber Band reader tunes just the lead.
                    static const BackingLine empty;
                    unsigned mask = tune && rubber ? l.mask.load() : l.harmonyMask.load();
                    l.backingHarmony.render(l.signal.data()+pos,backingVoice.data()+pos,count,
                                            harmonize ? *line : empty,at,step,key ? key : mask,
                                            l.retuneMs,tune,rubber);
                }
                if (tuneletLead)
                    lead_tuner_render(l.tuner.get(),key ? key : l.mask.load(),l.retuneMs,
                                      l.signal.data()+pos,count);
                pos+=count;
            }
            l.wasTuned=tuneletLead;
            if (live && voice >= 3)
                transform(j, l.signal.data(), n);
            const int steps = l.semitones.load();
            const float mix = l.pitchWet.load() * .01f;
            const bool pitchActive = voice == pitchShift && steps && mix > 0;
            if (pitchActive) {
                if (!l.pitchActive) l.pitch.reset();
                Block wet;
                l.pitch.process(l.signal.data(), wet.data(), n, steps, l.preserveFormants.load());
                for (unsigned i = 0; i < n; ++i)
                    l.signal[i] = (1 - mix) * l.signal[i] + mix * wet[i];
            }
            l.pitchActive = pitchActive;
            bool shift = id <= 0 && voice == 2;
            if (shift) {
                if (!l.shifting)
                    l.shifter.reset();
                for (unsigned i = 0; i < n; i++)
                    l.signal[i] = limitVoice(l.shifter.process(l.signal[i]));
            }
            l.shifting = shift;
            // Preserve this mic after its gate, before the scored effect.
            if (voice == talVocoder || voice == rubberChord)
                std::copy_n(l.signal.begin(), n, l.wet.begin());
            const bool preview = !playing;
            const bool vocode = (id <= 0 || l.strict) && usesCarrier(voice);
            if ((monitor || vocode) && score && (!preview || id == 0)) {
                double tempo = l.scoreBpm.load();
                double start = sourceTime[source] >= 0 ? sourceTime[source] : time;
                double speed = 1;
                if (onClip && !preview) {
                    start = clipTime[source];
                    speed = clipSpeed[source];
                } else if (tempo > 0 && std::isfinite(scoreBar[source])) {
                    if (score->recordingGrid.bpm > 0) {
                        start = score->recordingGrid.seconds(albumBar[source]);
                        speed = score->recordingGrid.secondsPerBar(start) * bpm.load()/240.;
                    } else {
                        start = scoreBar[source]*240./tempo;
                        speed = bpm.load()/tempo;
                    }
                }
                if (preview && tempo > 0) speed = bpm.load()/tempo;
                l.effect.process(l.signal.data(), n, start, *score, vocode ? voice : 0, speed,
                                 preview, monitor ? rawCarrier.data() : nullptr,
                                 monitor ? carrierSide.data() : nullptr, side.data(), beat, j,
                                 l.dynamics.floorDB.load(), patch);
                if (monitor)
                    for (unsigned i = 0; i < n; ++i) {
                        backingLeft[i] = .5f * (rawCarrier[i]-carrierSide[i]);
                        backingRight[i] = .5f * (rawCarrier[i]+carrierSide[i]);
                    }
            } else {
                l.effect.deselect();
                if (l.strict) std::fill_n(l.signal.data(),n,0.f);
            }
            if (voice == talVocoder) {
                const float target = l.talSourceLevel.load();
                const float step = 1.f / (.005f * rate);
                for (unsigned i = 0; i < n; ++i) {
                    l.sourceGain += std::clamp(target - l.sourceGain, -step, step);
                    l.signal[i] += l.sourceGain * l.wet[i];
                }
            } else l.sourceGain = 0;
            if (voice == rubberChord)
                l.effect.chordSound.blend(l.wet.data(), l.signal.data(), side.data(), n, rate);
            else l.effect.chordSound.clear();
            // Recorded character examples already contain the voice conversion.
            if (!l.strict) {
                std::copy_n(audition.begin(), auditionFrames, l.signal.begin());
                std::fill_n(side.begin(), auditionFrames, 0.f);
            }
            if (harmonize) l.harmonyMix.add(backingVoice.data(), l.signal.data(), side.data(), n);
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
            constexpr double division[] = {.125, .25, .5, .75, 1, 2};
            l.echo.process(l.signal.data(), n, l.pulse ? l.knobs[7] * .01f : 0, beat, .28f);
            l.sideEcho.process(side.data(), n, l.pulse ? l.knobs[7] * .01f : 0, beat, .28f);
            l.compressor.processSinger(l.signal.data(), n, l.dynamics, side.data());
            l.delay.process(l.signal.data(), n, l.delayOn ? l.knobs[6] * .01f : 0,
                            beat * division[std::clamp(int(l.knobs[4]), 0, 5)], l.knobs[5] * .01f);
            l.sideDelay.process(side.data(), n, l.delayOn ? l.knobs[6] * .01f : 0,
                            beat * division[std::clamp(int(l.knobs[4]), 0, 5)], l.knobs[5] * .01f);
            l.room.process(l.signal.data(), n, l.roomMix.load());
            l.sideRoom.process(side.data(), n, l.roomMix.load());
            const float target = l.volume.load();
            if (l.outputGain < 0) l.outputGain = target;
            const float gainStep = 1.f / (.015 * rate);
            for (unsigned i = 0; i < n; i++) {
                l.outputGain += std::clamp(target - l.outputGain, -gainStep, gainStep);
                const float mid = l.signal[i], width = side[i];
                l.signal[i] = l.outputGain * (mid - width);
                side[i] = l.outputGain * (mid + width);
            }
            l.compressor.finishMix(l.signal.data(), side.data(), n, l.dynamics, true);
            // Trim after the strip limiter so it can't compensate for a quieter
            // test singer. Use the saved setting from the first rehearsal sample.
            const float testTarget = l.testLevel.load();
            if (testInput && l.testGain < 0) l.testGain = testTarget;
            for (unsigned i = 0; i < n; ++i) {
                if (testInput)
                    l.testGain += std::clamp(testTarget - l.testGain, -gainStep, gainStep);
                const float gain = testInput ? l.testGain : 1.f;
                left[i] += gain * l.signal[i];
                right[i] += gain * side[i];
            }
        }
        time += n / rate;
    }
};

} // namespace karaoke_four
