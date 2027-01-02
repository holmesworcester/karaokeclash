#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <sys/stat.h>
#include <unordered_map>
#include <vector>

#include "StudioDrums.h"

namespace karaoke_four {

// Compact frame-major Option-B Sines + 3-Way STN (.kfm / legacy .obp v1) binary asset loaded off audio thread.
struct ObpPartials {
    uint32_t sr = 48000;
    uint32_t hop = 256;
    uint32_t nFrames = 0;
    uint32_t nSlots = 0;
    uint32_t nSamples = 0;
    uint32_t flags = 0;
    std::vector<float> freqHz;       // [nFrames * nSlots]
    std::vector<int16_t> ampLQ15;    // [nFrames * nSlots]
    std::vector<int16_t> ampRQ15;    // [nFrames * nSlots]
    std::vector<int16_t> phDiffQ15;  // [nFrames * nSlots], [-pi..pi] mapped to [-32767..32767]
    std::vector<int16_t> transients; // [nSamples * 2] stereo crisp attack/pick residual
    std::vector<int16_t> noise;      // [nSamples * 2] stereo diffuse air/reverb residual
    // Fast per-stem acoustic signature computed once off audio thread for auto-calibrated Seams!
    float centroidHz = 800.f;
    float transientRatio = 0.25f;
    float bassWeight = 0.20f;

    bool valid() const { return nFrames >= 2 && nSlots > 0 && nSlots <= 64 && !freqHz.empty(); }
};

inline std::shared_ptr<ObpPartials> loadObpPartials(const char *path) {
    if (!path || !*path) return nullptr;
    struct stat st{};
    std::string cacheKey;
    const bool hasStat = (::stat(path, &st) == 0);
    if (hasStat) {
        cacheKey.reserve(std::strlen(path) + 48);
        cacheKey.append(path);
        cacheKey.push_back('|');
        cacheKey.append(std::to_string(st.st_size));
        cacheKey.push_back('|');
        cacheKey.append(std::to_string(st.st_mtim.tv_sec));
        cacheKey.push_back('.');
        cacheKey.append(std::to_string(st.st_mtim.tv_nsec));
    }
    static std::mutex cacheMu;
    static std::unordered_map<std::string, std::shared_ptr<ObpPartials>> cache;
    if (hasStat) {
        std::lock_guard<std::mutex> lock(cacheMu);
        auto it = cache.find(cacheKey);
        if (it != cache.end()) return it->second;
    }
    std::ifstream in(path, std::ios::binary);
    if (!in) return nullptr;
    char magic[4]{};
    uint32_t hdr[7]{};
    in.read(magic, 4);
    in.read(reinterpret_cast<char *>(hdr), sizeof(hdr));
    const bool validMagic = (std::memcmp(magic, "KFM1", 4) == 0 || std::memcmp(magic, "OBP1", 4) == 0);
    if (!in || !validMagic || hdr[0] != 1u) return nullptr;
    auto obp = std::make_shared<ObpPartials>();
    obp->sr = hdr[1];
    obp->hop = hdr[2];
    obp->nFrames = hdr[3];
    obp->nSlots = hdr[4];
    obp->nSamples = hdr[5];
    obp->flags = hdr[6];
    if (obp->sr == 0 || obp->hop == 0 || obp->nFrames < 2 || obp->nSlots == 0 || obp->nSlots > 64)
        return nullptr;

    const size_t ms = static_cast<size_t>(obp->nFrames) * static_cast<size_t>(obp->nSlots);
    obp->freqHz.resize(ms);
    obp->ampLQ15.resize(ms);
    obp->ampRQ15.resize(ms);
    obp->phDiffQ15.resize(ms);
    in.read(reinterpret_cast<char *>(obp->freqHz.data()), static_cast<std::streamsize>(ms * sizeof(float)));
    in.read(reinterpret_cast<char *>(obp->ampLQ15.data()), static_cast<std::streamsize>(ms * sizeof(int16_t)));
    in.read(reinterpret_cast<char *>(obp->ampRQ15.data()), static_cast<std::streamsize>(ms * sizeof(int16_t)));
    in.read(reinterpret_cast<char *>(obp->phDiffQ15.data()), static_cast<std::streamsize>(ms * sizeof(int16_t)));
    if (obp->flags & 1u) {
        const size_t ns2 = static_cast<size_t>(obp->nSamples) * 2ull;
        obp->transients.resize(ns2);
        obp->noise.resize(ns2);
        in.read(reinterpret_cast<char *>(obp->transients.data()), static_cast<std::streamsize>(ns2 * sizeof(int16_t)));
        in.read(reinterpret_cast<char *>(obp->noise.data()), static_cast<std::streamsize>(ns2 * sizeof(int16_t)));
    }
    if (!in) return nullptr;

    // Estimate stem spectral centroid, bass weight, and transient ratio (<0.05 ms offline)
    const uint32_t fStep = std::max<uint32_t>(1u, obp->nFrames / 240u);
    double wSum = 0.0, wfSum = 0.0, bassSum = 0.0;
    for (uint32_t m = 0; m < obp->nFrames; m += fStep) {
        const size_t row = static_cast<size_t>(m) * obp->nSlots;
        for (uint32_t s = 0; s < obp->nSlots; ++s) {
            const float f = obp->freqHz[row + s];
            if (f < 25.f || f > 18000.f) continue;
            const float al = static_cast<float>(obp->ampLQ15[row + s]) * (1.f / 32767.f);
            const float ar = static_cast<float>(obp->ampRQ15[row + s]) * (1.f / 32767.f);
            const double e = static_cast<double>(al * al + ar * ar);
            if (e <= 1e-10) continue;
            wSum += e;
            wfSum += e * static_cast<double>(f);
            if (f < 220.f) bassSum += e;
        }
    }
    if (wSum > 1e-8) {
        obp->centroidHz = std::clamp(static_cast<float>(wfSum / wSum), 100.f, 6000.f);
        obp->bassWeight = std::clamp(static_cast<float>(bassSum / wSum), 0.f, 1.f);
    }
    if (!obp->transients.empty() && !obp->noise.empty()) {
        const size_t n2 = obp->transients.size();
        const size_t sStep = std::max<size_t>(2u, (n2 / 4096u) & ~size_t(1u));
        double te = 0.0, ne = 0.0;
        for (size_t i = 0; i < n2; i += sStep) {
            const float tv = static_cast<float>(obp->transients[i]) * (1.f / 32768.f);
            const float nv = static_cast<float>(obp->noise[i]) * (1.f / 32768.f);
            te += static_cast<double>(tv * tv);
            ne += static_cast<double>(nv * nv);
        }
        const double tr = std::sqrt(te), nr = std::sqrt(ne);
        if (tr + nr > 1e-6) obp->transientRatio = std::clamp(static_cast<float>(tr / (tr + nr)), 0.f, 1.f);
    }
    if (hasStat && obp->valid()) {
        std::lock_guard<std::mutex> lock(cacheMu);
        if (cache.size() >= 48) cache.clear();
        cache.emplace(std::move(cacheKey), obp);
    }
    return obp;
}

// Per-stem MIDI note sequence loaded from `all-parts.mid` / `backing-only.mid` off the audio thread.
struct StemMidiNote {
    int64_t startFrame = 0;
    int64_t endFrame = 0;
    uint8_t pitch = 60;
    float velocity = 0.8f;
};

struct StemMidiScore {
    std::vector<StemMidiNote> notes;  // sorted by startFrame
    bool valid() const { return !notes.empty(); }
};

// Per-stem synth mode selector (all selectable live in the Deck for direct A/B testing):
//   0 = 8-World XY (creative partial-synth morphing, smooth per-sample interpolation)
//   1 = Tone XY (zero-quaver phase-coherent X=Dark/Bright, Y=Smooth/Bite sculpting)
//   2 = Timbre A->B (16-band Bark spectral-envelope + harmonic transfer to target synth/song)
//   3 = MIDI Synth (pure 24-voice polyphonic Juno Subtractive <-> Clean DX7 FM from song MIDI)
//   4 = Direct 24-Parameter Synth Rack (anti-garbage seam-warped DSP + extreme musical engines!)
//   5 = Seams Pad (Codex-style seam-centered extreme style corridors: X=style, Y=lean across seam)
enum StemSynthMode : int {
    kModeWorlds8 = 0,
    kModeToneXY = 1,
    kModeTimbreAB = 2,
    kModeMidiSynth = 3,
    kModeDirect = 4,
    kModeSeams = 5,
};

// Fast 4096-entry linear-interpolated sine table (<-96 dB error, ~10x faster than std::sin).
struct FastSinTable {
    static constexpr int N = 4096;
    std::array<float, N + 1> tbl{};
    FastSinTable() {
        for (int i = 0; i <= N; ++i)
            tbl[i] = std::sin(static_cast<float>(i) * (6.283185307179586f / static_cast<float>(N)));
    }
    inline float sin01(float p) const {
        p -= std::floor(p);
        float idx = p * static_cast<float>(N);
        int i = static_cast<int>(idx);
        float f = idx - static_cast<float>(i);
        return tbl[i] + f * (tbl[i + 1] - tbl[i]);
    }
    inline float cos01(float p) const { return sin01(p + 0.25f); }
};

inline const FastSinTable &sinTable() {
    static const FastSinTable t{};
    return t;
}

// 16 Bark-spaced target timbre profiles (dB relative to mean across 80 Hz .. 11.2 kHz)
// + clean harmonic/dynamic signature for Mode 2 (Timbre A->B).
struct TimbreTargetSpec {
    std::array<float, 16> bandDb;
    float fmBite;     // subtle clean 2:1 FM shimmer on attacks (0..1)
    float drive;      // warm analog saturation (0..1.5)
    float reverb;     // room/hall halo (0..0.42)
    float attackSnap; // transient punch boost/soften (-0.5..+0.6)
};

inline const TimbreTargetSpec &timbreTargetSpec(int targetIdx) {
    // Band centers (Hz): 80, 125, 180, 250, 350, 480, 650, 900, 1250, 1750, 2400, 3300, 4500, 6200, 8400, 11200
    static const std::array<TimbreTargetSpec, 11> specs = {{
        // 0: Warm Juno Pad (lush low-mids, rolled-off glassy highs, gentle hall)
        {{ 8.0f, 11.0f, 12.5f, 12.0f, 10.0f,  8.0f,  6.0f,  4.0f,  1.0f, -2.5f, -6.5f, -10.5f, -14.5f, -18.5f, -22.0f, -25.0f}, 0.05f, 0.35f, 0.28f, -0.30f},
        // 1: DX7 Electric Piano (bell-clear mid/upper presence, crisp attack, clean 2:1 FM sparkle)
        {{-4.0f,  2.0f,  7.0f,  9.5f,  9.0f,  7.5f,  6.5f,  6.0f,  5.5f,  4.5f,  2.5f,  -0.5f,  -4.5f,  -9.5f, -15.5f, -22.0f}, 0.72f, 0.15f, 0.20f,  0.40f},
        // 2: Acid 303 (tight punchy bass + resonant 900-2400 Hz squelch + drive)
        {{ 9.0f, 13.0f, 11.0f,  8.0f,  6.5f,  7.5f,  9.5f, 11.0f,  9.5f,  6.0f,  1.0f,  -5.5f, -12.0f, -18.0f, -24.0f, -30.0f}, 0.10f, 1.25f, 0.10f,  0.45f},
        // 3: Bright Supersaw (wide full-range EDM sawtooth wall, airy top)
        {{ 1.0f,  4.0f,  6.0f,  8.5f,  9.0f,  8.0f,  7.5f,  7.0f,  6.5f,  5.5f,  4.5f,   2.0f,  -1.5f,  -6.0f, -12.0f, -18.0f}, 0.18f, 0.45f, 0.25f,  0.15f},
        // 4: Tight Pluck (crisp mid-high articulation, lean sub, snappy attack)
        {{-6.0f,  0.0f,  5.5f,  8.0f,  8.5f,  8.0f,  7.0f,  6.5f,  5.5f,  4.0f,  2.0f,  -1.0f,  -5.0f, -10.0f, -16.0f, -23.0f}, 0.35f, 0.25f, 0.16f,  0.60f},
        // 5: Hollow M1 Organ (classic 90s house/pop warm woody organ)
        {{ 6.0f, 11.5f, 14.5f, 13.0f, 10.5f,  8.5f,  6.0f,  3.5f,  0.5f, -3.5f, -8.0f, -13.0f, -18.0f, -22.5f, -26.5f, -30.0f}, 0.08f, 0.30f, 0.24f, -0.20f},
        // 6: Sweet Dreams Synth (measured real stem profile)
        {{16.4f, 20.9f, 17.9f, 16.9f, 13.2f, 12.5f,  7.6f,  8.2f,  2.2f, -2.6f, -6.7f, -11.5f, -16.4f, -21.7f, -26.4f, -30.6f}, 0.12f, 0.65f, 0.14f,  0.25f},
        // 7: Blue Monday Synth (measured real New Order choir/synth stem profile)
        {{-9.8f, -9.6f, -7.6f,  2.0f,  1.8f, -2.3f,  8.1f, 13.7f, 17.3f, 13.0f, 13.7f,  10.7f,   3.7f,  -3.8f, -16.9f, -33.9f}, 0.20f, 0.25f, 0.26f,  0.10f},
        // 8: We Found Love Saw (measured real Calvin Harris EDM supersaw stem profile)
        {{-4.3f, -0.7f,  3.4f, 10.2f, 10.5f,  6.3f,  7.7f,  4.8f,  6.9f,  5.5f,  7.2f,  -1.8f,  -5.8f, -10.0f, -16.5f, -23.4f}, 0.15f, 0.50f, 0.24f,  0.20f},
        // 9: Always Forever Fast Synth (measured real Donna Lewis fast synth stem profile)
        {{17.2f, 25.0f, 31.0f, 25.6f, 23.8f, 16.8f,  8.9f,  5.9f,  3.9f,  0.0f, -5.5f, -12.2f, -23.2f, -31.6f, -42.6f, -43.0f}, 0.18f, 0.30f, 0.16f,  0.30f},
        // 10: Wonderwall Guitar (measured real acoustic guitar stem profile)
        {{11.6f, 17.4f, 20.5f, 15.8f,  9.9f,  7.0f,  7.0f,  6.4f,  2.8f,  0.0f, -3.4f, -11.6f, -13.9f, -19.0f, -22.1f, -28.5f}, 0.05f, 0.15f, 0.18f,  0.35f},
    }};
    return specs[static_cast<size_t>(std::clamp(targetIdx, 0, static_cast<int>(specs.size()) - 1))];
}

// Continuous morphable parameter bundle produced by the 8-world 2D XY Transform Pad (Mode 0).
struct PartialSynthParams {
    float fmIndex = 0.f;          // base DX7 FM depth (0..2.0)
    float fmEnvIndex = 0.f;       // transient-triggered FM bite (0..2.5)
    float fmRatio = 2.f;          // musical integer modulator/carrier ratio (1..3)
    float prism = 0.f;            // gentle Harmor shimmer stretch (-0.1..+0.1)
    float unisonMix = 0.f;        // 3-voice stereo unison (0..1)
    float unisonDetuneCents = 0.f;// tamed detune spread in cents (0..16)
    float unisonSpread = 0.f;     // stereo pan spread (0..1)
    float harmOdd = 0.f;          // bandlimited 3rd odd harmonic (0..1)
    float harmEven = 0.f;         // bandlimited 2nd harmonic / shimmer (0..1)
    float subOctave = 0.f;        // 0.5x phase-locked sub-octave <230 Hz (0..0.8)
    float spectralTilt = 0.f;     // -1..+1 brightness tilt
    float envPluck = 0.f;         // freq-dependent staccato pluck (0..1)
    float envSmear = 0.f;         // partial-trajectory pad blur/smear (0..1)
    float transientMix = 1.f;     // STN Transients level (0..1.5)
    float noiseMix = 1.f;         // STN Noise/reverb level (0..1.0)
    float drive = 0.f;            // warm analog soft-clip drive (0..2.5)
    float lpHz = 22000.f;         // causal ZDF 4-pole ladder LP cutoff (Hz)
    float lpRes = 0.f;            // ladder resonance k (0..3.3)
    float lpEnvOct = 0.f;         // transient env -> LP cutoff (octaves)
    float lpLfoOct = 0.f;         // tempo-synced LFO -> LP cutoff (octaves)
    float lpLfoBeats = 4.f;       // LFO cycle in beats
    float hpHz = 25.f;            // 1-pole HP cutoff (Hz)
    float sidechainDepth = 0.f;   // kick-driven sidechain ducking (0..0.85)
    float delayMix = 0.f;         // Codex SeamEcho stereo ping-pong delay mix (0..0.68)
    float delayBeats = 0.75f;     // dotted-8th default
    float delayFeedback = 0.36f;  // Seam-warped feedback (0.2..1.14x, bounded by tanh knee @ unity!)
    bool delayFreeze = false;     // Codex Tail-Only / Freeze catch (stops feeding input, holds loop >= 1.0x)
    float reverbMix = 0.f;        // stereo hall reverb wet mix (0..0.65)
    float reverbDecay = 0.80f;    // comb feedback (0.5..0.92)
    float stereoWidth = 1.f;      // Mid/Side width (0.5..1.60)
    // Phase-2 Extreme Musical Style Axes (pitch-locked & bounded, zero garbage clang/twirl):
    float vowelMix = 0.f;         // Talking Vowel Formant Filterbank wet mix (0..1)
    float vowelPos = 0.f;         // Smooth morph across O -> A -> E -> I -> U (0..1)
    float meowAmt = 0.f;          // Onset-triggered Cat Meow formant talker (M->EE->AAH->OWW + feline inflection!)
    float wavefold = 0.f;         // Frequency-split (>140 Hz) harmonic wavefolder (0..1)
    float shimmerOct = 0.f;       // Phase-locked +12 st octave partial shimmer (0..0.9)
    float shimmerFifth = 0.f;     // Phase-locked +7 st rave power-fifth partial stack (0..0.8)
    float gateAmt = 0.f;          // Tempo-locked 16th trance / syncopated rave chopper (0..1)
    bool gateSyncopated = false;  // false = crisp 16th trance gate, true = syncopated rave/hyperpop pattern
    float tapeWear = 0.f;         // Codex VHS tape wow + warm head-bump LP (0..1)
    float decimator = 0.f;        // Musical chiptune/sampler S&H decimator (0..1)
};

// Codex SeamEcho smooth-knee saturator: linear for small signals (exact unity hold), bounded tanh above!
inline float seamEchoLimit(float x) {
    const float a = std::abs(x);
    if (a <= 0.14f) return x;
    return std::copysign(0.14f + 0.28f * std::tanh((a - 0.14f) / 0.28f), x);
}

// Codex-style seam-warped echo feedback: zoomed-in fine resolution right around unity (param 0.78 -> 1.00x).
inline float seamEchoFeedbackFromParam(float fbParam) {
    const float p = std::clamp(fbParam, 0.f, 1.f);
    // Map p=0.78 -> lean=0.0 (unity 1.00x), p=0 -> lean=-1 (0.22x), p=1 -> lean=+1 (1.14x bounded bloom)
    const float lean = (p <= 0.78f) ? ((p - 0.78f) / 0.78f) : ((p - 0.78f) / 0.22f);
    return 1.0f + lean * (0.045f + std::abs(lean) * (lean < 0.f ? 0.735f : 0.095f));
}

// Seam-warped FM depth safely bounded below Codex's ~1.2 half-power Bessel clang cliff:
//   0.00..0.70 -> clean musical sustained beta 0..0.75 (warm EP -> crisp harpsichord -> bell)
//   0.70..1.00 -> sustained beta saturates gently <= 0.85 (ZERO sustained clang!), while
//                 partial-flux onset envelope punches cleanly up to 1.65 on attacks only!
inline void seamWarpFm(float fmi, float &baseBeta, float &envBeta) {
    const float u = std::clamp(fmi, 0.f, 1.f);
    if (u <= 0.70f) {
        const float t = u / 0.70f;
        baseBeta = 0.72f * std::pow(t, 1.2f);
        envBeta = 0.95f * t;
    } else {
        const float t = (u - 0.70f) / 0.30f;
        baseBeta = 0.72f + 0.13f * std::tanh(1.5f * t);
        envBeta = 0.95f + 0.70f * t;
    }
}

// Auto-calibrated perceptual seam curve Y in [0.26..0.74] for the 5 universal Seams Corridors.
// Mirrors Python `seam_curve_at()` in `stem_wavetable.py` 1-to-1 so the UI glowing ridge matches C++ DSP!
inline float seamCurveAt(int corridor, float x, const ObpPartials *obp) {
    const float u = std::clamp(x, 0.f, 1.f);
    const float cHz = obp ? obp->centroidHz : 800.f;
    const float tr = obp ? obp->transientRatio : 0.25f;
    const float bw = obp ? obp->bassWeight : 0.20f;
    const float brightBias = std::clamp((std::log2(std::max(120.f, cHz) / 700.f)) * 0.04f, -0.08f, 0.08f);
    const float pluckBias = (tr - 0.25f) * 0.10f;
    const float bassBias = (bw - 0.20f) * 0.09f;
    float base = 0.50f;
    switch (std::clamp(corridor, 0, 4)) {
        case 0: // Synth Body: Juno -> Moog Sub -> Acid 303 -> Liquid Acid
            base = 0.52f - 0.05f * u - 0.5f * bassBias + 0.3f * brightBias;
            break;
        case 1: // Pluck & Keys: Tight Pluck -> DX7 EP -> Harpsichord -> Glassy Bell
            base = 0.48f - 0.05f * std::sin(3.14159265f * u) - brightBias - 0.5f * pluckBias;
            break;
        case 2: // Wide & Pad: Lush Hall -> Cathedral Pad -> Trance Supersaw -> Pumping Trance
            base = 0.54f + 0.05f * u + 0.4f * bassBias - 0.3f * pluckBias;
            break;
        case 3: // Voice & Edge: Warm Vowel -> Talking O-A-E-I -> Analog Drive -> Creamy Fold
            base = 0.50f - 0.04f * u + 0.3f * brightBias;
            break;
        case 4: // Rhythm & Space (separate opt-in tool corridor): 16th Gate -> Rave Gate -> Dub Echo -> Freeze
        default:
            base = 0.52f + 0.04f * std::cos(3.14159265f * u);
            break;
    }
    return std::clamp(base, 0.28f, 0.72f);
}

// Synthesize clean, universal, zero-clang, zero-detuning, zero-curly-loop PartialSynthParams along 5 Corridors!
inline PartialSynthParams buildSeamsParams(int corridor, float x, float y, const ObpPartials *obp) {
    const float u = std::clamp(x, 0.f, 1.f);
    const float v = std::clamp(y, 0.f, 1.f);
    const float seam = seamCurveAt(corridor, u, obp);
    const float lean = (v >= seam) ? ((v - seam) / std::max(0.08f, 1.f - seam))
                                   : ((v - seam) / std::max(0.08f, seam));
    const float amt = std::clamp(0.52f + lean * (0.34f + 0.14f * std::abs(lean)), 0.f, 1.f);
    const float ext = std::max(0.f, lean);

    PartialSynthParams p{};
    p.lpHz = 19500.f;
    p.hpHz = 28.f;
    // Clean residual gating: smoothly shed raw dry stem noise as synth morph engages so ANY song becomes a real synth!
    p.transientMix = std::clamp(1.0f - 0.72f * amt, 0.15f, 1.0f);
    p.noiseMix = std::clamp(1.0f - 0.88f * amt, 0.08f, 1.0f);
    p.stereoWidth = 1.0f + 0.24f * amt;

    switch (std::clamp(corridor, 0, 4)) {
        case 0: {
            // Synth Body: Warm Juno (0) -> Moog Sub (0.33) -> Acid 303 (0.67) -> Singing Acid (1.0)
            // Zero delay loops, zero LFO swirl, zero detuning!
            const float wJuno = std::max(0.f, 1.f - u * 2.8f);
            const float wMoog = std::max(0.f, 1.f - std::abs(u - 0.33f) * 2.8f);
            const float wAcid = std::max(0.f, 1.f - std::abs(u - 0.67f) * 2.8f);
            const float wSing = std::max(0.f, (u - 0.62f) / 0.38f);
            p.harmOdd = amt * (0.55f * wJuno + 0.65f * wMoog + 0.92f * wAcid + 0.98f * wSing);
            p.harmEven = amt * (0.35f * wJuno + 0.25f * wMoog);
            p.subOctave = amt * (0.48f * wJuno + 0.82f * wMoog + 0.42f * wAcid + 0.35f * wSing);
            p.unisonMix = amt * (0.32f * wJuno);
            p.unisonDetuneCents = 7.f;
            p.unisonSpread = 0.72f;
            p.drive = amt * (0.65f * wJuno + 1.15f * wMoog + 1.85f * wAcid + 2.35f * wSing);
            const float acidAmt = amt * (wAcid + wSing);
            p.lpHz = (acidAmt > 0.05f) ? (1850.f * std::pow(0.18f, acidAmt))
                                       : (2600.f * std::pow(0.45f, amt * wMoog));
            p.lpRes = amt * (1.15f * wJuno + 1.45f * wMoog + 2.85f * wAcid + 3.25f * wSing);
            p.lpEnvOct = amt * (1.35f * wJuno + 1.80f * wMoog + 2.80f * wAcid + 3.25f * wSing);
            p.envPluck = amt * (0.35f * wAcid + 0.52f * wSing);
            p.hpHz = 42.f;
            p.reverbMix = amt * (0.18f * wJuno + 0.14f * (wAcid + wSing));
            p.reverbDecay = 0.72f;
            break;
        }
        case 1: {
            // Pluck & Keys: Tight Pluck (0) -> Warm DX7 EP (0.35) -> Clean Harpsichord (0.70) -> Glassy Bell (1.0)
            // Strictly ZERO detuned unison, strictly integer 2:1 / 3:1 FM (<1.2 kHz fundamentals), 100% in tune!
            const float wPlk  = std::max(0.f, 1.f - u * 2.5f);
            const float wEp   = std::max(0.f, 1.f - std::abs(u - 0.35f) * 2.7f);
            const float wHarp = std::max(0.f, 1.f - std::abs(u - 0.70f) * 2.7f);
            const float wBell = std::max(0.f, (u - 0.60f) / 0.40f);
            const float fmi = std::clamp(amt * (0.22f * wPlk + 0.52f * wEp + 0.78f * wHarp + 0.92f * wBell), 0.f, 0.95f);
            seamWarpFm(fmi, p.fmIndex, p.fmEnvIndex);
            p.fmRatio = (u < 0.78f) ? 2.0f : 3.0f;
            p.harmEven = amt * (0.28f * wEp + 0.42f * wHarp);
            p.shimmerOct = amt * (0.24f * wHarp + 0.48f * wBell);
            p.spectralTilt = amt * (0.22f * wPlk + 0.32f * wHarp + 0.36f * wBell);
            p.envPluck = amt * (0.82f * wPlk + 0.28f * wEp + 0.56f * wHarp + 0.32f * wBell);
            p.transientMix = std::clamp(0.85f * wPlk + 0.24f * (1.f - wPlk), 0.14f, 0.90f);
            p.lpHz = 3600.f + 12500.f * (0.35f + 0.65f * amt);
            p.lpEnvOct = amt * (2.2f * wPlk);
            p.reverbMix = amt * (0.16f * wPlk + 0.24f * wEp + 0.22f * wHarp + 0.38f * wBell);
            p.reverbDecay = 0.76f + 0.12f * wBell;
            break;
        }
        case 2: {
            // Wide & Pad: Lush Hall (0) -> Silky Cathedral Pad (0.35) -> Huge 5v Supersaw (0.70) -> Pumping Trance (1.0)
            // Zero curly delay loops, chirp-free smear, 8-line FDN Hall, rock-solid pitch center!
            const float wHall = std::max(0.f, 1.f - u * 2.5f);
            const float wPad  = std::max(0.f, 1.f - std::abs(u - 0.35f) * 2.7f);
            const float wSaw  = std::max(0.f, 1.f - std::abs(u - 0.70f) * 2.7f);
            const float wPump = std::max(0.f, (u - 0.60f) / 0.40f);
            p.envSmear = amt * (0.28f * wHall + 0.96f * wPad + 0.18f * wSaw);
            p.unisonMix = amt * (0.25f * wHall + 0.58f * wPad + 0.96f * wSaw + 0.98f * wPump);
            p.unisonDetuneCents = 7.f + 12.f * (wSaw + wPump);
            p.unisonSpread = 0.94f;
            p.harmOdd = amt * (0.38f * wSaw + 0.45f * wPump);
            p.harmEven = amt * (0.35f * wPad + 0.45f * (wSaw + wPump));
            p.shimmerOct = amt * (0.32f * wHall + 0.62f * wPad + 0.48f * (wSaw + wPump));
            p.subOctave = amt * (0.32f * wPad + 0.28f * (wSaw + wPump));
            p.sidechainDepth = amt * (0.35f * wSaw + 0.82f * wPump);
            p.transientMix = std::clamp(0.45f * wHall + 0.06f * wPad + 0.28f * (wSaw + wPump), 0.05f, 0.55f);
            p.noiseMix = std::clamp(0.18f * wHall + 0.06f * (1.f - wHall), 0.05f, 0.25f);
            p.drive = amt * (0.45f * wSaw + 0.65f * wPump);
            p.lpHz = 3200.f * wPad + 9500.f * (1.f - wPad);
            p.lpRes = amt * (0.45f * wPad + 0.75f * (wSaw + wPump));
            p.reverbMix = amt * (0.42f * wHall + 0.62f * wPad + 0.36f * wSaw + 0.40f * wPump);
            p.reverbDecay = 0.82f + 0.10f * wPad;
            break;
        }
        case 3: {
            // Voice & Edge: Warm Vowel (0) -> Talking O-A-E-I (0.35) -> Analog Drive (0.70) -> Creamy Wavefold (1.0)
            // Zero phaser, zero clang, zero curly loops!
            const float wSubV = std::max(0.f, 1.f - u * 2.5f);
            const float wTalk = std::max(0.f, 1.f - std::abs(u - 0.35f) * 2.7f);
            const float wDrv  = std::max(0.f, 1.f - std::abs(u - 0.70f) * 2.7f);
            const float wFold = std::max(0.f, (u - 0.60f) / 0.40f);
            p.harmOdd = amt * (0.45f * wSubV + 0.65f * wTalk + 0.55f * wDrv + 0.40f * wFold);
            p.subOctave = amt * (0.45f * wSubV + 0.40f * wTalk + 0.48f * wDrv + 0.35f * wFold);
            p.drive = amt * (0.65f * wSubV + 1.25f * wTalk + 2.35f * wDrv + 1.45f * wFold);
            p.vowelMix = amt * (0.58f * wSubV + 0.96f * wTalk);
            p.vowelPos = std::clamp(0.10f * wSubV + (0.28f + 0.58f * ext) * wTalk, 0.f, 1.f);
            p.wavefold = amt * (0.25f * wDrv + 0.88f * wFold);
            p.lpHz = 4500.f + 9500.f * (0.3f + 0.7f * ext);
            p.lpEnvOct = amt * (1.2f * wDrv + 1.4f * wFold);
            p.hpHz = 40.f;
            p.reverbMix = amt * 0.16f;
            p.reverbDecay = 0.72f;
            break;
        }
        case 4:
        default: {
            // Rhythm & Space (pure separate tools — ZERO phaser, ZERO detune!):
            // 16th Gate (0) -> Uplifting Rave Gate (0.35) -> Warm Dub Echo (0.70) -> SeamEcho Freeze (1.0)
            const float wG16  = std::max(0.f, 1.f - u * 2.5f);
            const float wGRav = std::max(0.f, 1.f - std::abs(u - 0.35f) * 2.7f);
            const float wDub  = std::max(0.f, 1.f - std::abs(u - 0.70f) * 2.7f);
            const float wFrz  = std::max(0.f, (u - 0.60f) / 0.40f);
            // Keep clean original timbre intact for pure rhythmic/space tool use!
            p.transientMix = 0.90f;
            p.noiseMix = 0.65f;
            p.gateAmt = amt * (0.90f * wG16 + 0.94f * wGRav);
            p.gateSyncopated = (u >= 0.22f && u < 0.55f);
            p.delayMix = amt * (0.14f * (wG16 + wGRav) + 0.56f * wDub + 0.70f * wFrz);
            p.delayFeedback = seamEchoFeedbackFromParam(std::clamp(0.32f + 0.38f * amt * wDub + 0.32f * wFrz * (0.5f + 0.5f * ext), 0.f, 1.f));
            p.delayFreeze = (wFrz > 0.75f && ext > 0.60f);
            p.reverbMix = amt * (0.18f * (wG16 + wGRav) + 0.32f * wDub + 0.46f * wFrz);
            p.reverbDecay = 0.78f + 0.10f * wFrz;
            break;
        }
    }
    return p;
}

// Studio-grade 8-Line Modulated Walsh-Hadamard FDN Stereo Hall Reverb:
// 120 Hz bass-cut HPF, 20 ms pre-delay, 8 mutually prime lengths (28..67 ms), subtle ±3-sample quadrature
// modulation on 4 lines (ZERO metallic comb ringing or detuning!), warm dual-band damping, lush stereo width.
struct StudioHallReverb {
    static constexpr int N = 8;
    static constexpr int kPreLen = 960;  // 20 ms @ 48 kHz
    std::array<std::vector<float>, N> line{};
    std::array<int, N> pos{};
    std::array<float, N> lp{};
    std::vector<float> preL, preR;
    int prePos = 0;
    float hpL = 0.f, hpR = 0.f;
    float modPh = 0.f;

    StudioHallReverb() {
        static constexpr int kLens[N] = {1361, 1607, 1877, 2143, 2411, 2689, 2953, 3217};
        for (int i = 0; i < N; ++i) line[i].assign(static_cast<size_t>(kLens[i]), 0.f);
        preL.assign(kPreLen, 0.f);
        preR.assign(kPreLen, 0.f);
    }

    void reset() {
        for (int i = 0; i < N; ++i) {
            pos[i] = 0;
            lp[i] = 0.f;
            std::fill(line[i].begin(), line[i].end(), 0.f);
        }
        prePos = 0;
        std::fill(preL.begin(), preL.end(), 0.f);
        std::fill(preR.begin(), preR.end(), 0.f);
        hpL = hpR = modPh = 0.f;
    }

    inline void process(float xL, float xR, float mix, float decay, float &yL, float &yR) {
        // 120 Hz bass-cut so kick/sub bass never muddies the studio hall
        constexpr float hpC = 0.0156f;
        hpL += hpC * (xL - hpL);
        hpR += hpC * (xR - hpR);
        const float inL = xL - hpL;
        const float inR = xR - hpR;

        // 20 ms pre-delay keeps dry attacks crisp in front of the hall
        const float pdL = preL[prePos];
        const float pdR = preR[prePos];
        preL[prePos] = inL;
        preR[prePos] = inR;
        if (++prePos >= kPreLen) prePos = 0;

        // Gentle slow modulation (±2.5 samples @ 0.55 Hz) destroys static metallic comb teeth with zero audible pitch bend!
        modPh += 0.55f / 48000.f;
        if (modPh >= 1.f) modPh -= 1.f;
        const auto &st = sinTable();
        const float mSin = 2.4f * st.sin01(modPh);
        const float mCos = 2.4f * st.cos01(modPh);

        float d[N];
        for (int i = 0; i < N; ++i) {
            const int len = static_cast<int>(line[i].size());
            if (i < 4) {
                const float off = (i == 0) ? mSin : (i == 1) ? -mSin : (i == 2) ? mCos : -mCos;
                float rIdx = static_cast<float>(pos[i]) - 4.f + off;
                if (rIdx < 0.f) rIdx += static_cast<float>(len);
                else if (rIdx >= static_cast<float>(len)) rIdx -= static_cast<float>(len);
                const int i0 = static_cast<int>(rIdx);
                const int i1 = (i0 + 1 == len) ? 0 : (i0 + 1);
                const float frac = rIdx - static_cast<float>(i0);
                d[i] = line[i][i0] + frac * (line[i][i1] - line[i][i0]);
            } else {
                d[i] = line[i][pos[i]];
            }
        }

        // Fast unitary 8x8 Walsh-Hadamard transform (24 adds/subs, scale 1/sqrt(8))
        const float a0 = d[0] + d[1], a1 = d[0] - d[1];
        const float a2 = d[2] + d[3], a3 = d[2] - d[3];
        const float a4 = d[4] + d[5], a5 = d[4] - d[5];
        const float a6 = d[6] + d[7], a7 = d[6] - d[7];

        const float b0 = a0 + a2, b1 = a1 + a3, b2 = a0 - a2, b3 = a1 - a3;
        const float b4 = a4 + a6, b5 = a5 + a7, b6 = a4 - a6, b7 = a5 - a7;

        constexpr float invS8 = 0.35355339f;
        const float h[N] = {
            (b0 + b4) * invS8, (b1 + b5) * invS8, (b2 + b6) * invS8, (b3 + b7) * invS8,
            (b0 - b4) * invS8, (b1 - b5) * invS8, (b2 - b6) * invS8, (b3 - b7) * invS8,
        };

        const float fb = std::clamp(decay, 0.50f, 0.945f);
        // Warm silk high-frequency air damping (~5.2 kHz)
        constexpr float damp = 0.58f;
        const float injL = pdL * 0.36f;
        const float injR = pdR * 0.36f;
        for (int i = 0; i < N; ++i) {
            lp[i] += damp * (h[i] - lp[i]);
            const float inj = (i & 1) ? ((i & 2) ? -injR : injR) : ((i & 2) ? -injL : injL);
            line[i][pos[i]] = fb * lp[i] + inj;
            if (++pos[i] >= static_cast<int>(line[i].size())) pos[i] = 0;
        }

        // Decorrelated stereo tap out of the 8-line tank
        const float revL = 0.42f * (d[0] - d[2] + d[4] - d[6]);
        const float revR = 0.42f * (d[1] - d[3] + d[5] - d[7]);
        yL = (1.f - 0.32f * mix) * xL + mix * revL;
        yR = (1.f - 0.32f * mix) * xR + mix * revR;
    }
};

// 3-band parallel Talking Vowel Formant Filterbank (O -> A -> E -> I -> U) for zero-clang extreme vocalization!
struct VowelFormantBank {
    struct Band {
        float b0 = 0.f, b2 = 0.f, a1 = 0.f, a2 = 0.f;
        float s1L = 0.f, s2L = 0.f, s1R = 0.f, s2R = 0.f;
        void set(float fc, float q, float sr) {
            const float f = std::clamp(fc, 120.f, sr * 0.42f);
            const float w0 = 6.283185307179586f * f / sr;
            const float sw = std::sin(w0), cw = std::cos(w0);
            const float alpha = sw / (2.f * q);
            const float invA0 = 1.f / (1.f + alpha);
            b0 = alpha * invA0;
            b2 = -alpha * invA0;
            a1 = (-2.f * cw) * invA0;
            a2 = (1.f - alpha) * invA0;
        }
        inline void step(float xL, float xR, float &yL, float &yR) {
            yL = b0 * xL + s1L;
            s1L = s2L - a1 * yL;
            s2L = b2 * xL - a2 * yL;
            yR = b0 * xR + s1R;
            s1R = s2R - a1 * yR;
            s2R = b2 * xR - a2 * yR;
        }
        void reset() { s1L = s2L = s1R = s2R = 0.f; }
    };
    std::array<Band, 3> bp{};
    float lowLpL = 0.f, lowLpR = 0.f;
    float lastPos = -1.f;

    void reset() {
        for (auto &b : bp) b.reset();
        lowLpL = lowLpR = 0.f;
        lastPos = -1.f;
    }

    void update(float pos01, float sr) {
        const float p = std::clamp(pos01, 0.f, 1.f);
        if (std::abs(p - lastPos) < 0.004f) return;
        lastPos = p;
        // 5 canonical vowels: O -> A -> E -> I -> U
        static constexpr float fTbl[5][3] = {
            {450.f,  800.f, 2600.f}, // O
            {730.f, 1100.f, 2500.f}, // A
            {530.f, 1840.f, 2480.f}, // E
            {300.f, 2250.f, 2950.f}, // I
            {350.f,  700.f, 2350.f}, // U
        };
        static constexpr float qTbl[3] = {5.5f, 6.8f, 7.8f};
        const float scaled = p * 4.f;
        const int i0 = std::clamp(static_cast<int>(std::floor(scaled)), 0, 3);
        const float frac = scaled - static_cast<float>(i0);
        for (int k = 0; k < 3; ++k) {
            const float fc = fTbl[i0][k] + frac * (fTbl[i0 + 1][k] - fTbl[i0][k]);
            bp[k].set(fc, qTbl[k], sr);
        }
    }

    // Onset-triggered Cat Meow formant trajectory: M (0ms) -> EE (40ms) -> AAH (110ms) -> OWW (250ms)!
    void updateMeow(float ageSec, float sr) {
        lastPos = -2.f;  // force fresh update when switching back to manual vowels
        static constexpr float tPts[4] = {0.00f, 0.042f, 0.115f, 0.260f};
        static constexpr float fTbl[4][3] = {
            {360.f, 2100.f, 3100.f}, // M nasal start
            {540.f, 2480.f, 3450.f}, // EE bright cat peak
            {920.f, 1820.f, 3150.f}, // AAH open mouth
            {450.f,  800.f, 2300.f}, // OWW closing tail
        };
        static constexpr float qTbl[3] = {6.5f, 9.5f, 8.2f};
        const float t = std::clamp(ageSec, 0.f, tPts[3]);
        int seg = 0;
        while (seg < 2 && t > tPts[seg + 1]) ++seg;
        const float u = std::clamp((t - tPts[seg]) / std::max(1e-4f, tPts[seg + 1] - tPts[seg]), 0.f, 1.f);
        for (int k = 0; k < 3; ++k) {
            const float fc = fTbl[seg][k] + u * (fTbl[seg + 1][k] - fTbl[seg][k]);
            bp[k].set(fc, qTbl[k], sr);
        }
    }

    inline void process(float xL, float xR, float mix, float lpCoeff, float &outL, float &outR, bool meowStyle = false) {
        // Keep warm low-mid fundamental body intact (leaner in Cat Meow mode so vocal tract dominates!)
        lowLpL += lpCoeff * (xL - lowLpL);
        lowLpR += lpCoeff * (xR - lowLpR);
        float y0L, y0R, y1L, y1R, y2L, y2R;
        bp[0].step(xL, xR, y0L, y0R);
        bp[1].step(xL, xR, y1L, y1R);
        bp[2].step(xL, xR, y2L, y2R);
        const float lowW = meowStyle ? 0.14f : 0.72f;
        const float fGain = meowStyle ? 3.20f : 2.55f;
        const float vL = lowW * lowLpL + fGain * (1.00f * y0L + 1.05f * y1L + 0.58f * y2L);
        const float vR = lowW * lowLpR + fGain * (1.00f * y0R + 1.05f * y1R + 0.58f * y2R);
        outL = (1.f - mix) * xL + mix * vL;
        outR = (1.f - mix) * xR + mix * vR;
    }
};

struct XyWorldSpec {
    float x, y;
    PartialSynthParams p;
};

inline PartialSynthParams interpolateXyWorlds(float x, float y) {
    static const std::array<XyWorldSpec, 8> worlds = []() {
        std::array<XyWorldSpec, 8> w{};
        // 0: Neutral (0.00, 0.00)
        w[0].x = 0.00f; w[0].y = 0.00f;

        // 1: Juno-84 (0.33, 0.00) — warm hollow analog + sub + subtle chorus (no swirl!)
        w[1].x = 0.33f; w[1].y = 0.00f;
        w[1].p.unisonMix = 0.36f; w[1].p.unisonDetuneCents = 6.5f; w[1].p.unisonSpread = 0.65f;
        w[1].p.harmOdd = 0.45f; w[1].p.subOctave = 0.42f; w[1].p.spectralTilt = -0.18f;
        w[1].p.transientMix = 0.65f; w[1].p.noiseMix = 0.25f;
        w[1].p.drive = 0.65f; w[1].p.lpHz = 2100.f; w[1].p.lpRes = 1.15f; w[1].p.lpEnvOct = 1.2f;
        w[1].p.delayMix = 0.18f; w[1].p.delayBeats = 0.75f; w[1].p.delayFeedback = 0.35f;
        w[1].p.reverbMix = 0.22f; w[1].p.reverbDecay = 0.80f; w[1].p.stereoWidth = 1.18f;

        // 2: Acid 303 (0.67, 0.00) — full TB-303 resonant 4-pole ladder squelch + envelope + 4-beat LFO!
        w[2].x = 0.67f; w[2].y = 0.00f;
        w[2].p.harmOdd = 0.92f; w[2].p.subOctave = 0.34f; w[2].p.envPluck = 0.55f;
        w[2].p.transientMix = 0.60f; w[2].p.noiseMix = 0.06f;
        w[2].p.drive = 2.35f; w[2].p.lpHz = 360.f; w[2].p.lpRes = 3.38f;
        w[2].p.lpEnvOct = 2.90f; w[2].p.lpLfoOct = 2.00f; w[2].p.lpLfoBeats = 4.0f; w[2].p.hpHz = 48.f;
        w[2].p.delayMix = 0.24f; w[2].p.delayBeats = 0.75f; w[2].p.delayFeedback = 0.42f;
        w[2].p.reverbMix = 0.16f; w[2].p.reverbDecay = 0.72f;

        // 3: Razor Pluck (1.00, 0.00) — freq-dependent staccato pluck + clean 2:1 FM attack
        w[3].x = 1.00f; w[3].y = 0.00f;
        w[3].p.fmIndex = 0.12f; w[3].p.fmEnvIndex = 1.15f; w[3].p.fmRatio = 2.0f;
        w[3].p.unisonMix = 0.24f; w[3].p.unisonDetuneCents = 6.f; w[3].p.unisonSpread = 0.55f;
        w[3].p.spectralTilt = 0.22f; w[3].p.envPluck = 0.82f;
        w[3].p.transientMix = 1.15f; w[3].p.noiseMix = 0.10f;
        w[3].p.lpHz = 1400.f; w[3].p.lpRes = 1.15f; w[3].p.lpEnvOct = 2.6f;
        w[3].p.sidechainDepth = 0.35f;
        w[3].p.delayMix = 0.28f; w[3].p.delayBeats = 0.75f; w[3].p.delayFeedback = 0.40f;
        w[3].p.reverbMix = 0.18f; w[3].p.reverbDecay = 0.76f;

        // 4: Ambient Pad (0.00, 1.00) — smooth partial blur + octave shimmer + cathedral hall (tamed detune!)
        w[4].x = 0.00f; w[4].y = 1.00f;
        w[4].p.unisonMix = 0.42f; w[4].p.unisonDetuneCents = 8.f; w[4].p.unisonSpread = 0.78f;
        w[4].p.harmEven = 0.45f; w[4].p.spectralTilt = -0.14f; w[4].p.envSmear = 0.85f;
        w[4].p.transientMix = 0.08f; w[4].p.noiseMix = 0.20f;
        w[4].p.lpHz = 3000.f; w[4].p.lpRes = 0.40f; w[4].p.lpLfoOct = 0.65f; w[4].p.lpLfoBeats = 8.0f; w[4].p.hpHz = 70.f;
        w[4].p.reverbMix = 0.48f; w[4].p.reverbDecay = 0.90f; w[4].p.stereoWidth = 1.32f;

        // 5: Trance Supersaw (0.33, 1.00) — massive wide supersaw unison + octave shimmer + kick-locked pump + hall!
        w[5].x = 0.33f; w[5].y = 1.00f;
        w[5].p.unisonMix = 0.96f; w[5].p.unisonDetuneCents = 22.f; w[5].p.unisonSpread = 0.95f;
        w[5].p.harmEven = 0.55f; w[5].p.spectralTilt = 0.28f;
        w[5].p.transientMix = 0.68f; w[5].p.noiseMix = 0.14f;
        w[5].p.drive = 0.70f; w[5].p.lpHz = 8800.f; w[5].p.lpRes = 0.85f; w[5].p.lpEnvOct = 1.0f;
        w[5].p.sidechainDepth = 0.75f;
        w[5].p.delayMix = 0.24f; w[5].p.delayBeats = 0.75f; w[5].p.delayFeedback = 0.40f;
        w[5].p.reverbMix = 0.38f; w[5].p.reverbDecay = 0.88f; w[5].p.stereoWidth = 1.38f;

        // 6: DX7 FM (0.67, 1.00) — clean musical 3:1 harmonic attack-enveloped FM electric piano/bell!
        w[6].x = 0.67f; w[6].y = 1.00f;
        w[6].p.fmIndex = 0.65f; w[6].p.fmEnvIndex = 1.95f; w[6].p.fmRatio = 3.0f;
        w[6].p.harmEven = 0.22f; w[6].p.spectralTilt = 0.28f; w[6].p.envPluck = 0.25f;
        w[6].p.transientMix = 0.85f; w[6].p.noiseMix = 0.12f;
        w[6].p.lpHz = 13500.f; w[6].p.hpHz = 45.f;
        w[6].p.reverbMix = 0.26f; w[6].p.reverbDecay = 0.82f; w[6].p.stereoWidth = 1.20f;

        // 7: Bell Prism (1.00, 1.00) — musical 3:1 FM sparkle + gentle in-tune prism (0.06, never detuned!)
        w[7].x = 1.00f; w[7].y = 1.00f;
        w[7].p.fmIndex = 0.38f; w[7].p.fmEnvIndex = 1.35f; w[7].p.fmRatio = 3.0f;
        w[7].p.prism = 0.06f;
        w[7].p.unisonMix = 0.32f; w[7].p.unisonDetuneCents = 7.f; w[7].p.unisonSpread = 0.78f;
        w[7].p.harmEven = 0.35f; w[7].p.spectralTilt = 0.30f; w[7].p.envPluck = 0.30f;
        w[7].p.transientMix = 0.88f; w[7].p.noiseMix = 0.10f;
        w[7].p.lpHz = 14500.f; w[7].p.hpHz = 75.f;
        w[7].p.delayMix = 0.24f; w[7].p.delayBeats = 0.75f; w[7].p.delayFeedback = 0.40f;
        w[7].p.reverbMix = 0.38f; w[7].p.reverbDecay = 0.88f; w[7].p.stereoWidth = 1.30f;
        return w;
    }();

    x = std::clamp(x, 0.f, 1.f);
    y = std::clamp(y, 0.f, 1.f);

    float gx = x * 3.f;
    int ix0 = std::clamp(static_cast<int>(std::floor(gx)), 0, 2);
    int ix1 = ix0 + 1;
    float fx = std::clamp(gx - static_cast<float>(ix0), 0.f, 1.f);
    float fy = y;

    const float weights[4] = {
        (1.f - fx) * (1.f - fy),
        fx * (1.f - fy),
        (1.f - fx) * fy,
        fx * fy,
    };
    const int idx[4] = {ix0, ix1, 4 + ix0, 4 + ix1};

    PartialSynthParams out{};
    out.lpHz = 0.f; out.hpHz = 0.f; out.transientMix = 0.f; out.noiseMix = 0.f;
    out.stereoWidth = 0.f; out.fmRatio = 0.f; out.lpLfoBeats = 0.f;
    out.delayBeats = 0.f; out.delayFeedback = 0.f; out.reverbDecay = 0.f;

    float logLp = 0.f, logHp = 0.f, fmW = 0.f;
    for (int k = 0; k < 4; ++k) {
        const float wt = weights[k];
        const auto &p = worlds[idx[k]].p;
        out.fmIndex += wt * p.fmIndex;
        out.fmEnvIndex += wt * p.fmEnvIndex;
        if (p.fmIndex + p.fmEnvIndex > 1e-3f) {
            out.fmRatio += wt * p.fmRatio;
            fmW += wt;
        }
        out.prism += wt * p.prism;
        out.unisonMix += wt * p.unisonMix;
        out.unisonDetuneCents += wt * p.unisonDetuneCents;
        out.unisonSpread += wt * p.unisonSpread;
        out.harmOdd += wt * p.harmOdd;
        out.harmEven += wt * p.harmEven;
        out.subOctave += wt * p.subOctave;
        out.spectralTilt += wt * p.spectralTilt;
        out.envPluck += wt * p.envPluck;
        out.envSmear += wt * p.envSmear;
        out.transientMix += wt * p.transientMix;
        out.noiseMix += wt * p.noiseMix;
        out.drive += wt * p.drive;
        logLp += wt * std::log(std::max(60.f, p.lpHz));
        logHp += wt * std::log(std::max(20.f, p.hpHz));
        out.lpRes += wt * p.lpRes;
        out.lpEnvOct += wt * p.lpEnvOct;
        out.lpLfoOct += wt * p.lpLfoOct;
        out.lpLfoBeats += wt * p.lpLfoBeats;
        out.sidechainDepth += wt * p.sidechainDepth;
        out.delayMix += wt * p.delayMix;
        out.delayBeats += wt * p.delayBeats;
        out.delayFeedback += wt * p.delayFeedback;
        out.reverbMix += wt * p.reverbMix;
        out.reverbDecay += wt * p.reverbDecay;
        out.stereoWidth += wt * p.stereoWidth;
    }
    out.lpHz = std::exp(logLp);
    out.hpHz = std::exp(logHp);
    out.fmRatio = (fmW > 1e-3f) ? (out.fmRatio / fmW) : 2.0f;
    return out;
}

// 16-band stereo Bark-spaced biquad filterbank for zero-quaver phase-coherent Timbre A->B matching.
struct Bark16Bank {
    static constexpr int B = 16;
    struct Biquad {
        float b0 = 0.f, b2 = 0.f, a1 = 0.f, a2 = 0.f;
        float s1L = 0.f, s2L = 0.f, s1R = 0.f, s2R = 0.f;
        void init(float fc, float q, float sr) {
            const float w0 = 6.283185307179586f * fc / sr;
            const float sw = std::sin(w0), cw = std::cos(w0);
            const float alpha = sw / (2.f * q);
            const float invA0 = 1.f / (1.f + alpha);
            b0 = alpha * invA0;
            b2 = -alpha * invA0;
            a1 = (-2.f * cw) * invA0;
            a2 = (1.f - alpha) * invA0;
        }
        inline void step(float xL, float xR, float &yL, float &yR) {
            yL = b0 * xL + s1L;
            s1L = s2L - a1 * yL;
            s2L = b2 * xL - a2 * yL;
            yR = b0 * xR + s1R;
            s1R = s2R - a1 * yR;
            s2R = b2 * xR - a2 * yR;
        }
        void reset() { s1L = s2L = s1R = s2R = 0.f; }
    };
    std::array<Biquad, B> bp{};
    std::array<float, B> srcEnv{};
    std::array<float, B> bandGain{};
    float sumNorm = 1.f;

    Bark16Bank() {
        static constexpr float freqs[B] = {
            80.f, 125.f, 180.f, 250.f, 350.f, 480.f, 650.f, 900.f,
            1250.f, 1750.f, 2400.f, 3300.f, 4500.f, 6200.f, 8400.f, 11200.f
        };
        for (int b = 0; b < B; ++b) {
            bp[b].init(freqs[b], 2.25f, 48000.f);
            srcEnv[b] = 1e-4f;
            bandGain[b] = 1.f;
        }
        sumNorm = 0.72f;
    }

    void reset() {
        for (int b = 0; b < B; ++b) {
            bp[b].reset();
            srcEnv[b] = 1e-4f;
            bandGain[b] = 1.f;
        }
    }
};

// Pure 24-voice polyphonic real-time 48 kHz Subtractive (Juno Saw/Pulse) <-> Clean DX7 FM Synth.
// Zero partial-resynthesis quaver; driven directly by song MIDI notes aligned to transport cursor!
class StemMidiSynth {
public:
    static constexpr int maxVoices = 24;
    static constexpr int rate = 48000;

    struct Voice {
        bool active = false;
        int noteIdx = -1;
        uint8_t pitch = 60;
        float freq = 261.63f;
        float vel = 0.8f;
        float ph = 0.f;
        float ph2 = 0.f;
        float modPh = 0.f;
        float env = 0.f;
        float modEnv = 0.f;
        bool releasing = false;
        int64_t endFrame = 0;
        float panL = 0.707f, panR = 0.707f;
    };

    void reset() {
        for (auto &v : voices) v = Voice{};
        ladderL.fill(0.f);
        ladderR.fill(0.f);
        prevCursor = -1.0;
        nextScanIdx = 0;
    }

    // x: 0..1 cutoff/brightness (180 Hz .. 15 kHz)
    // y: 0..1 morph (0 = pure Juno subtractive saw/pulse, 1 = clean 2:1 / 3:1 DX7 FM)
    void renderBlock(
        const StemMidiScore &score,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed,
        float x, float y)
    {
        std::memset(outL, 0, frames * sizeof(float));
        std::memset(outR, 0, frames * sizeof(float));
        if (!score.valid() || speed <= 1e-5) return;

        // Handle seek / loop wrap cleanly
        if (prevCursor < 0.0 || std::abs(startCursor - prevCursor) > 2048.0) {
            for (auto &v : voices) v.active = false;
            const int64_t curF = static_cast<int64_t>(std::floor(startCursor));
            auto it = std::lower_bound(score.notes.begin(), score.notes.end(), curF,
                [](const StemMidiNote &n, int64_t f) { return n.startFrame < f; });
            nextScanIdx = static_cast<size_t>(it - score.notes.begin());
            // Also catch notes already sounding across a seek point (look back up to 24 notes)
            size_t backLo = (nextScanIdx > 24) ? (nextScanIdx - 24) : 0;
            for (size_t k = backLo; k < nextScanIdx; ++k) {
                const auto &n = score.notes[k];
                if (n.startFrame <= curF && n.endFrame > curF + 240) {
                    triggerVoice(static_cast<int>(k), n);
                }
            }
        }

        const auto &st = sinTable();
        const float invSr = 1.f / static_cast<float>(rate);
        const float atkRate = 1.f / (0.005f * rate);
        const float relMul = std::exp(-invSr / (0.14f + 0.16f * (1.f - x)));
        const float modDecMul = std::exp(-invSr / (0.18f + 0.20f * (1.f - y)));
        const float fmRatio = (y > 0.72f) ? 3.0f : 2.0f;
        const float fmDepth = (0.35f + 2.2f * y) * (0.45f + 0.55f * x) / 6.2831853f;
        const float subWeight = std::clamp(1.f - y * 1.15f, 0.f, 1.f);
        const float fmWeight = std::clamp(y * 1.25f, 0.f, 1.f);
        const float detRatio = 1.0032f;  // gentle 5.5-cent stereo warmth

        for (unsigned i = 0; i < frames; ++i) {
            const int64_t curF = static_cast<int64_t>(std::floor(startCursor + i * speed));
            // Trigger notes starting at or before curF
            while (nextScanIdx < score.notes.size() && score.notes[nextScanIdx].startFrame <= curF) {
                const auto &n = score.notes[nextScanIdx];
                if (n.endFrame > curF) {
                    triggerVoice(static_cast<int>(nextScanIdx), n);
                }
                ++nextScanIdx;
            }

            float sumL = 0.f, sumR = 0.f;
            for (auto &v : voices) {
                if (!v.active) continue;
                if (!v.releasing && curF >= v.endFrame) {
                    v.releasing = true;
                }
                if (!v.releasing) {
                    v.env = std::min(1.f, v.env + atkRate);
                } else {
                    v.env *= relMul;
                    if (v.env < 1e-4f) {
                        v.active = false;
                        continue;
                    }
                }
                v.modEnv *= modDecMul;

                const float inc = v.freq * invSr;
                v.ph += inc; if (v.ph >= 1.f) v.ph -= 1.f;
                v.ph2 += inc * detRatio; if (v.ph2 >= 1.f) v.ph2 -= 1.f;
                v.modPh += inc * fmRatio; if (v.modPh >= 1.f) v.modPh -= std::floor(v.modPh);

                float sigL = 0.f, sigR = 0.f;
                if (subWeight > 1e-3f) {
                    // Clean PolyBLEP sawtooth + warm sub-pulse
                    auto blep = [&](float t, float dt) -> float {
                        if (t < dt) { float u = t / dt; return u + u - u * u - 1.f; }
                        if (t > 1.f - dt) { float u = (t - 1.f) / dt; return u * u + u + u + 1.f; }
                        return 0.f;
                    };
                    float saw1 = (2.f * v.ph - 1.f) - blep(v.ph, inc);
                    float saw2 = (2.f * v.ph2 - 1.f) - blep(v.ph2, inc * detRatio);
                    float sq = (v.ph < 0.5f ? 0.45f : -0.45f) + 0.45f * blep(v.ph, inc) - 0.45f * blep(std::fmod(v.ph + 0.5f, 1.f), inc);
                    sigL += subWeight * (0.45f * saw1 + 0.30f * saw2 + 0.25f * sq);
                    sigR += subWeight * (0.30f * saw1 + 0.45f * saw2 + 0.25f * sq);
                }
                if (fmWeight > 1e-3f) {
                    // Clean 2-op DX7 FM voice (musical 2:1 / 3:1 integer ratio, velocity-sensitive attack!)
                    const float idx = fmDepth * (0.18f + 0.82f * v.modEnv) * (0.5f + 0.5f * v.vel);
                    float fm1 = st.sin01(v.ph + idx * st.sin01(v.modPh));
                    float fm2 = st.sin01(v.ph2 + idx * st.sin01(v.modPh + 0.03f));
                    sigL += fmWeight * (0.65f * fm1 + 0.35f * fm2);
                    sigR += fmWeight * (0.35f * fm1 + 0.65f * fm2);
                }
                const float g = v.env * v.vel * 0.22f;
                sumL += g * sigL * v.panL;
                sumR += g * sigR * v.panR;
            }
            outL[i] = sumL;
            outR[i] = sumR;
        }

        // Clean resonant 4-pole ZDF LP filter controlled directly by X (180 Hz .. 15 kHz)
        const float fc = 180.f * std::pow(15000.f / 180.f, std::clamp(x, 0.f, 1.f));
        const float g = std::tan(3.14159265f * fc * invSr);
        const float G = g / (1.f + g);
        const float G2 = G * G, G4 = G2 * G2;
        const float kRes = 0.35f + 1.15f * (1.f - y) * std::sin(3.14159265f * x);
        const float invDen = 1.f / (1.f + kRes * G4);
        const float dcComp = 1.f + 0.45f * kRes;
        auto stepL = [&](float in, std::array<float, 4> &s) -> float {
            float Ssum = G2 * G * s[0] + G2 * s[1] + G * s[2] + s[3];
            float u = (in * dcComp - kRes * Ssum) * invDen;
            u = std::tanh(u * 0.9f) * (1.f / 0.9f);
            for (int stg = 0; stg < 4; ++stg) {
                float v = (u - s[stg]) * G;
                float yv = v + s[stg];
                s[stg] = yv + v;
                u = yv;
            }
            return u;
        };
        for (unsigned i = 0; i < frames; ++i) {
            outL[i] = stepL(outL[i], ladderL);
            outR[i] = stepL(outR[i], ladderR);
        }
        prevCursor = startCursor + frames * speed;
    }

private:
    void triggerVoice(int noteIdx, const StemMidiNote &n) {
        int slot = -1;
        float minEnv = 1e9f;
        for (int i = 0; i < maxVoices; ++i) {
            if (!voices[i].active) { slot = i; break; }
            if (voices[i].releasing && voices[i].env < minEnv) { minEnv = voices[i].env; slot = i; }
        }
        if (slot < 0) {
            for (int i = 0; i < maxVoices; ++i) {
                if (voices[i].env < minEnv) { minEnv = voices[i].env; slot = i; }
            }
        }
        if (slot < 0) slot = 0;
        auto &v = voices[slot];
        v.active = true;
        v.noteIdx = noteIdx;
        v.pitch = n.pitch;
        v.freq = 440.f * std::pow(2.f, (static_cast<float>(n.pitch) - 69.f) / 12.f);
        v.vel = std::clamp(n.velocity, 0.15f, 1.f);
        v.ph = 0.f;
        v.ph2 = 0.17f;
        v.modPh = 0.f;
        v.env = 0.f;
        v.modEnv = 1.f;
        v.releasing = false;
        v.endFrame = n.endFrame;
        // Subtle pitch-based stereo spread (bass centered, upper chords wider)
        const float pan = std::clamp((static_cast<float>(n.pitch) - 60.f) / 36.f, -0.45f, 0.45f);
        const float ang = (pan + 1.f) * 0.78539816f;
        v.panL = std::cos(ang);
        v.panR = std::sin(ang);
    }

    std::array<Voice, maxVoices> voices{};
    std::array<float, 4> ladderL{}, ladderR{};
    double prevCursor = -1.0;
    size_t nextScanIdx = 0;
};

// Lock-free real-time 48 kHz per-stem synth processor supporting all 4 live A/B modes:
//   0 = 8-World XY (smooth per-sample Option-B PartialSynth)
//   1 = Tone XY (zero-quaver phase-coherent Dark<->Bright / Smooth<->Bite)
//   2 = Timbre A->B (16-band Bark spectral-envelope transfer to synth or real song target)
//   3 = MIDI Synth (pure 24-voice polyphonic Juno Saw <-> Clean DX7 FM driven by song MIDI)
class StemPartialSynth {
public:
    static constexpr int rate = 48000;
    static constexpr int maxSlots = 64;
    static constexpr int delayBufLen = 72000;
    static constexpr int tapeBufLen = 2048;
    static constexpr int kNumDirectParams = 24;

    std::atomic<float> targetX{0.f};
    std::atomic<float> targetY{0.f};
    std::atomic<float> targetIntensity{0.f};
    std::atomic<float> targetGain{1.f};
    std::atomic<int> targetMode{kModeWorlds8};
    std::atomic<int> targetTimbre{0};
    // 24 direct normalized parameters [0..1] for kModeDirect (0..15 backwards-compatible!):
    //   0:cutoff   1:res       2:sweep(env) 3:drive     4:fmIndex(seam) 5:fmRatio  6:unison(5v) 7:odd303
    //   8:sub      9:pluck    10:padBlur   11:breathe  12:delay        13:reverb  14:attack    15:width
    //  16:vowel   17:fold     18:shimmer   19:gate     20:lofi         21:echoFb  22:freeze    23:lfo
    std::array<std::atomic<float>, kNumDirectParams> directParams;

    StemPartialSynth() {
        static constexpr float kDefDirect[kNumDirectParams] = {
            1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.25f, 0.0f, 0.0f,
            0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.625f, 0.455f,
            0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.30f, 0.0f, 0.0f,
        };
        for (int i = 0; i < kNumDirectParams; ++i) directParams[i].store(kDefDirect[i], std::memory_order_relaxed);
        delayL.assign(delayBufLen, 0.f);
        delayR.assign(delayBufLen, 0.f);
        tapeBufL.assign(tapeBufLen, 0.f);
        tapeBufR.assign(tapeBufLen, 0.f);
        // Golden-ratio decorrelated initial phases for 4 asymmetric detuned supersaw voices per slot
        for (int s = 0; s < maxSlots; ++s) {
            uPhase[0][s] = std::fmod(s * 0.6180339f + 0.11f, 1.f);
            uPhase[1][s] = std::fmod(s * 0.3819660f + 0.37f, 1.f);
            uPhase[2][s] = std::fmod(s * 0.7548777f + 0.63f, 1.f);
            uPhase[3][s] = std::fmod(s * 0.2451223f + 0.89f, 1.f);
            fifthPhase[s] = std::fmod(s * 0.4142135f, 1.f);
        }
    }

    void reset() {
        phase.fill(0.f); modPhase.fill(0.f); subPhase.fill(0.f); fifthPhase.fill(0.f);
        smAmpL.fill(0.f); smAmpR.fill(0.f);
        prevAL.fill(0.f); prevAR.fill(0.f); prevFreq.fill(0.f); lastFreq.fill(0.f);
        ladderL.fill(0.f); ladderR.fill(0.f);
        hpL = hpR = hsLpL = hsLpR = 0.f;
        wfLoL = wfLoR = wfHiLpL = wfHiLpR = decimHoldL = decimHoldR = decimLpL = decimLpR = 0.f;
        tapeLpL = tapeLpR = echoLpL = echoLpR = 0.f;
        decimPhase = 0.f; tapePos = 0; tapeWowPh1 = tapeWowPh2 = 0.f;
        echoSendCur = 1.f; echoFbCur = 0.36f; gateEnv = 1.f;
        trEnvFast = trEnvMed = fluxAvg = 0.f;
        pluckAgeSec = 10.f; meowAgeSec = 10.f; kickEnv = 0.f; lfoPhase = 0.f;
        dryRms = 0.08f; synRms = 0.08f; autoDryRms = 0.08f; autoWetRms = 0.08f;
        bark.reset();
        vowelBank.reset();
        midiSynth.reset();
        hall.reset();
        delayPos = 0;
        std::fill(delayL.begin(), delayL.end(), 0.f);
        std::fill(delayR.begin(), delayR.end(), 0.f);
        std::fill(tapeBufL.begin(), tapeBufL.end(), 0.f);
        std::fill(tapeBufR.begin(), tapeBufR.end(), 0.f);
        prevPos = -1.0;
    }

    bool isIdle() const {
        return targetIntensity.load(std::memory_order_relaxed) <= 1e-4f && curIntensity <= 1e-4f;
    }

    // Main entry point (obp and midiScore may each be null depending on mode & available files).
    void processBlock(
        const ObpPartials *obp,
        const StemMidiScore *midiScore,
        const float *dryL, const float *dryR,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed, double bpm,
        const DrumPattern *drumPat)
    {
        if (frames > 256u) {
            for (unsigned off = 0; off < frames; off += 256u) {
                const unsigned n = std::min(256u, frames - off);
                processBlock(obp, midiScore, dryL + off, dryR + off, outL + off, outR + off,
                             n, startCursor + off * speed, speed, bpm, drumPat);
            }
            return;
        }
        const float tInt = std::clamp(targetIntensity.load(std::memory_order_relaxed), 0.f, 1.f);
        if (tInt <= 1e-4f && curIntensity <= 1e-4f) {
            if (outL != dryL) std::memcpy(outL, dryL, frames * sizeof(float));
            if (outR != dryR) std::memcpy(outR, dryR, frames * sizeof(float));
            return;
        }

        if (prevPos >= 0.0 && std::abs(startCursor - prevPos) > 4096.0) {
            trEnvFast = trEnvMed = 0.f;
            kickEnv = 0.f;
        }

        const int mode = targetMode.load(std::memory_order_relaxed);
        const float tx = std::clamp(targetX.load(std::memory_order_relaxed), 0.f, 1.f);
        const float ty = std::clamp(targetY.load(std::memory_order_relaxed), 0.f, 1.f);
        const float xyAlpha = 1.f - std::exp(-static_cast<float>(frames) / (0.018f * rate));
        curX += xyAlpha * (tx - curX);
        curY += xyAlpha * (ty - curY);

        if (mode == kModeToneXY) {
            processToneXY(obp, dryL, dryR, outL, outR, frames, startCursor, speed, tInt);
        } else if (mode == kModeTimbreAB) {
            processTimbreAB(obp, dryL, dryR, outL, outR, frames, startCursor, speed, tInt);
        } else if (mode == kModeMidiSynth) {
            processMidiSynth(midiScore, dryL, dryR, outL, outR, frames, startCursor, speed, tInt);
        } else if (mode == kModeDirect) {
            const PartialSynthParams dp = buildDirectParams();
            if (obp && obp->valid()) {
                processParamsBlock(*obp, dp, dryL, dryR, outL, outR, frames, startCursor, speed, bpm, drumPat, tInt);
            } else {
                processDirectFxOnly(dp, dryL, dryR, outL, outR, frames, startCursor, speed, bpm, drumPat, tInt);
            }
        } else if (mode == kModeSeams) {
            const int corridor = std::clamp(targetTimbre.load(std::memory_order_relaxed), 0, 4);
            PartialSynthParams sp = buildSeamsParams(corridor, curX, curY, (obp && obp->valid()) ? obp : nullptr);
            // Honor live Freeze button (param 22) even while playing Seams Pad!
            if (directParams[22].load(std::memory_order_relaxed) >= 0.5f) {
                sp.delayFreeze = true;
                sp.delayMix = std::max(sp.delayMix, 0.58f);
                sp.delayFeedback = std::max(sp.delayFeedback, 1.02f);
            }
            if (obp && obp->valid()) {
                processParamsBlock(*obp, sp, dryL, dryR, outL, outR, frames, startCursor, speed, bpm, drumPat, tInt);
            } else {
                processDirectFxOnly(sp, dryL, dryR, outL, outR, frames, startCursor, speed, bpm, drumPat, tInt);
            }
        } else {
            if (obp && obp->valid()) {
                const PartialSynthParams wp = interpolateXyWorlds(curX, curY);
                processParamsBlock(*obp, wp, dryL, dryR, outL, outR, frames, startCursor, speed, bpm, drumPat, tInt);
            } else {
                processToneXY(nullptr, dryL, dryR, outL, outR, frames, startCursor, speed, tInt);
            }
        }
        prevPos = startCursor + frames * speed;
    }

    // Backwards-compatible overload used by existing C++ unit tests
    void processBlock(
        const ObpPartials &obp,
        const float *dryL, const float *dryR,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed, double bpm,
        const DrumPattern *drumPat)
    {
        processBlock(&obp, nullptr, dryL, dryR, outL, outR, frames, startCursor, speed, bpm, drumPat);
    }

private:
    inline void stepReverb(float xL, float xR, float mix, float decay, float &yL, float &yR) {
        hall.process(xL, xR, mix, decay, yL, yR);
    }

    // Liquid 4-pole ZDF TB-303/Moog ladder: keeps resonance peaks crisp & singing, softly bounding only extreme spikes!
    inline float stepLadder(float x, std::array<float, 4> &s, float G, float G2, float G4, float kRes, float invDen, float dcComp) {
        const float Ssum = G2 * G * s[0] + G2 * s[1] + G * s[2] + s[3];
        const float fbRaw = kRes * Ssum;
        const float fbAbs = std::abs(fbRaw);
        const float fb = (fbAbs > 1.45f) ? std::copysign(1.45f + 1.35f * std::tanh((fbAbs - 1.45f) / 1.35f), fbRaw) : fbRaw;
        float u = (x * dcComp - fb) * invDen;
        if (std::abs(u) > 1.15f) u = std::copysign(1.15f + 0.95f * std::tanh((std::abs(u) - 1.15f) / 0.95f), u);
        for (int stg = 0; stg < 4; ++stg) {
            float v = (u - s[stg]) * G;
            float y = v + s[stg];
            s[stg] = y + v;
            u = y;
        }
        return u;
    }

    // Shared post-synth extreme FX chain (Wavefolder, Talking Formants, Diode Ladder, Tape/Decimator,
    // Codex SeamEcho with Freeze, Hall Reverb, Tempo Trance Gate, Sidechain Breathing, K-RMS Auto-Level).
    inline void stepExtremePostChain(
        const PartialSynthParams &p,
        float &yL, float &yR,
        float dryRefL, float dryRefR,
        double cur, float beatSec, int dSamples,
        float trEnvMedCur, float lfo01, float invSr,
        float kickTrigI, bool hasKickPat, float kickRelA,
        float hpC, float driveGain, float invTanhDrive,
        float wfLpC, float vowelLpC, float decimStep, float tapeLpC,
        float &blkDryE, float &blkWetE)
    {
        const auto &st = sinTable();

        // 1. Amplitude-Normalized Frequency-Split (>140 Hz) Harmonic Wavefolder — creamy West-Coast crunch on quiet & loud stems!
        if (p.wavefold > 1e-3f) {
            const float fm = p.wavefold * curIntensity;
            wfLoL += wfLpC * (yL - wfLoL);
            wfLoR += wfLpC * (yR - wfLoR);
            const float hiL = yL - wfLoL, hiR = yR - wfLoR;
            const float rmsScale = std::max(0.065f, autoDryRms * 3.6f);
            const float g = 1.2f + 3.4f * fm;
            const float inL = std::clamp((hiL / rmsScale) * g, -4.2f, 4.2f);
            const float inR = std::clamp((hiR / rmsScale) * g, -4.2f, 4.2f);
            float fL = (std::sin(inL) + 0.25f * std::tanh(1.6f * inL)) * rmsScale * 0.85f;
            float fR = (std::sin(inR) + 0.25f * std::tanh(1.6f * inR)) * rmsScale * 0.85f;
            // Warm ~7.5 kHz anti-fizz polish on folded upper harmonics
            wfHiLpL += 0.52f * (fL - wfHiLpL);
            wfHiLpR += 0.52f * (fR - wfHiLpR);
            yL = wfLoL + (1.f - fm) * hiL + fm * wfHiLpL;
            yR = wfLoR + (1.f - fm) * hiR + fm * wfHiLpR;
        }

        // 2. Warm analog saturation (asymmetric feline glottal buzz in Cat Meow mode for rich upper harmonics!)
        if (p.meowAmt > 1e-3f) {
            const float mg = 1.f + 1.8f * p.meowAmt * curIntensity;
            const float aL = mg * yL, aR = mg * yR;
            yL = std::tanh(aL + 0.32f * aL * aL);
            yR = std::tanh(aR + 0.32f * aR * aR);
        } else if (p.drive > 1e-3f) {
            yL = std::tanh(driveGain * yL) * invTanhDrive;
            yR = std::tanh(driveGain * yR) * invTanhDrive;
        }

        // 3. Talking Vowel Formant Filterbank (manual O->A->E->I->U OR onset-triggered Cat Meow M->EE->AAH->OWW!)
        if (p.vowelMix > 1e-3f || p.meowAmt > 1e-3f) {
            const float vMix = std::clamp(std::max(p.vowelMix, p.meowAmt) * curIntensity, 0.f, 1.f);
            vowelBank.process(yL, yR, vMix, vowelLpC, yL, yR, p.meowAmt > 0.25f);
        }

        // 4. Clean HPF
        if (p.hpHz > 28.f) {
            hpL += hpC * (yL - hpL);
            hpR += hpC * (yR - hpR);
            yL -= hpL;
            yR -= hpR;
        }

        // 5. Diode-saturated 4-pole ZDF resonant LP ladder (attack-locked Sweep + opt-in LFO)
        const float fc = std::clamp(
            p.lpHz * std::pow(2.f, p.lpEnvOct * trEnvMedCur + p.lpLfoOct * lfo01),
            45.f, 21000.f);
        if (fc < 19500.f || p.lpRes > 0.05f) {
            const float g = std::tan(3.14159265f * fc * invSr);
            const float G = g / (1.f + g);
            const float G2 = G * G, G4 = G2 * G2;
            const float kRes = std::clamp(p.lpRes * curIntensity, 0.f, 3.65f);
            const float invDen = 1.f / (1.f + kRes * G4);
            const float dcComp = 1.f + 0.50f * kRes;
            yL = stepLadder(yL, ladderL, G, G2, G4, kRes, invDen, dcComp);
            yR = stepLadder(yR, ladderR, G, G2, G4, kRes, invDen, dcComp);
        }

        // 6. Warm Analog Tape Saturation & Subtle Chorus Wear (NEVER seasick pitch detuning!)
        if (p.tapeWear > 1e-3f) {
            const float tw = p.tapeWear * curIntensity;
            tapeBufL[tapePos] = yL;
            tapeBufR[tapePos] = yR;
            tapeWowPh1 += 0.35f * invSr; if (tapeWowPh1 >= 1.f) tapeWowPh1 -= 1.f;
            tapeWowPh2 += 1.25f * invSr; if (tapeWowPh2 >= 1.f) tapeWowPh2 -= 1.f;
            // Gentle ±22-sample micro-drift (<0.4 ms) -> warm analog stereo shimmer with ZERO out-of-tune pitch bend!
            const float modL = (48.f + (18.f * st.sin01(tapeWowPh1) + 5.f * st.sin01(tapeWowPh2))) * tw;
            const float modR = (48.f + (18.f * st.sin01(tapeWowPh1 + 0.25f) + 5.f * st.sin01(tapeWowPh2 + 0.33f))) * tw;
            auto readTap = [&](const std::vector<float> &buf, float m) -> float {
                float rIdx = static_cast<float>(tapePos) - m;
                while (rIdx < 0.f) rIdx += static_cast<float>(tapeBufLen);
                const int i0 = static_cast<int>(rIdx) % tapeBufLen;
                const int i1 = (i0 + 1) % tapeBufLen;
                const float frac = rIdx - std::floor(rIdx);
                return buf[i0] + frac * (buf[i1] - buf[i0]);
            };
            float wL = readTap(tapeBufL, modL);
            float wR = readTap(tapeBufR, modR);
            tapeLpL += tapeLpC * (wL - tapeLpL);
            tapeLpR += tapeLpC * (wR - tapeLpR);
            yL = (1.f - tw) * yL + tw * std::tanh(tapeLpL * (1.f + 0.72f * tw));
            yR = (1.f - tw) * yR + tw * std::tanh(tapeLpR * (1.f + 0.72f * tw));
            if (++tapePos >= tapeBufLen) tapePos = 0;
        }

        // 7. Musical Chiptune / Sampler Decimator (band-limited S&H + smooth quantization + anti-harsh LP)
        if (p.decimator > 1e-3f) {
            const float dm = p.decimator * curIntensity;
            decimPhase += 1.f;
            if (decimPhase >= decimStep) {
                decimPhase -= decimStep;
                const float levels = 6.f + 42.f * (1.f - dm);
                decimHoldL = std::round(yL * levels) / levels;
                decimHoldR = std::round(yR * levels) / levels;
            }
            // Gentle 8.5 kHz anti-aliasing/anti-harshness polish
            decimLpL += 0.56f * (decimHoldL - decimLpL);
            decimLpR += 0.56f * (decimHoldR - decimLpR);
            yL = (1.f - dm) * yL + dm * decimLpL;
            yR = (1.f - dm) * yR + dm * decimLpR;
        }

        // Accumulate pre-gate / pre-duck RMS for K-weighted/RMS auto-loudness compensation!
        blkDryE += dryRefL * dryRefL + dryRefR * dryRefR;
        blkWetE += yL * yL + yR * yR;
        const float autoGain = std::clamp(autoDryRms / std::max(autoWetRms, 0.012f), 0.45f, 2.05f);
        const float lvlComp = 1.f + (autoGain - 1.f) * std::min(1.f, curIntensity);
        yL *= lvlComp;
        yR *= lvlComp;

        // 8. Tempo-Locked Trance Gate / Uplifting Rave Chopper — BEFORE Delay & Reverb so tails bloom between hits!
        if (p.gateAmt > 1e-3f) {
            const double beatF = std::max(0.0, cur / (beatSec * rate));
            const double step16 = beatF * 4.0;
            const int stepIdx = static_cast<int>(std::floor(step16)) & 15;
            const float stepFrac = static_cast<float>(step16 - std::floor(step16));
            float targetGate = 1.f;
            if (!p.gateSyncopated) {
                const float duty = 0.70f - 0.30f * p.gateAmt;
                targetGate = (stepFrac < duty) ? 1.f : (1.f - 0.90f * p.gateAmt * curIntensity);
            } else {
                // Classic uplifting trance/rave 16-step pattern (driving, euphoric, zero random stutter!)
                static constexpr uint8_t kRavePat[16] = {1, 0, 1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 1, 0};
                const bool on = (kRavePat[stepIdx] != 0) && (stepFrac < 0.74f);
                targetGate = on ? 1.f : (1.f - 0.92f * p.gateAmt * curIntensity);
            }
            // Fast 3 ms punch attack, smooth 10 ms release so gated trance hits breathe cleanly!
            const float gAlpha = (targetGate > gateEnv) ? 0.014f : 0.0055f;
            gateEnv += gAlpha * (targetGate - gateEnv);
            yL *= gateEnv;
            yR *= gateEnv;
        } else {
            gateEnv += 0.02f * (1.f - gateEnv);
        }

        // 9. Codex SeamEcho (stereo channel-swapping ping-pong with smooth tanh knee & Tail-Only Freeze!)
        if (p.delayMix > 1e-3f || p.delayFreeze) {
            int rPos = delayPos - dSamples;
            if (rPos < 0) rPos += delayBufLen;
            // Stereo-swapping tap (L<-R, R<-L) just like Codex echo.js!
            const float dl = delayR[rPos];
            const float dr = delayL[rPos];
            const float targetSend = p.delayFreeze ? 0.f : 1.f;
            const float targetFb = p.delayFreeze ? std::max(1.01f, p.delayFeedback) : p.delayFeedback;
            echoSendCur += 0.003f * (targetSend - echoSendCur);
            echoFbCur += 0.003f * (targetFb - echoFbCur);
            // Warm studio 3.5 kHz LP on ALL delay returns (2.4 kHz when frozen) so repeats sit cleanly in the groove!
            const float dampC = p.delayFreeze ? 0.25f : 0.36f;
            echoLpL += dampC * (dl - echoLpL);
            echoLpR += dampC * (dr - echoLpR);
            delayL[delayPos] = seamEchoLimit(echoFbCur * echoLpL + yL * echoSendCur * 0.56f);
            delayR[delayPos] = seamEchoLimit(echoFbCur * echoLpR + yR * echoSendCur * 0.56f);
            if (++delayPos >= delayBufLen) delayPos = 0;
            const float dMix = std::max(p.delayMix, p.delayFreeze ? 0.72f : 0.f) * curIntensity;
            if (p.delayFreeze) {
                const float liveDry = echoSendCur;
                yL = liveDry * yL + dMix * echoLpL * 1.55f;
                yR = liveDry * yR + dMix * echoLpR * 1.55f;
            } else {
                yL += dMix * echoLpL;
                yR += dMix * echoLpR;
            }
        }

        // 10. Cathedral stereo hall reverb (post-gate so space blooms smoothly between gated hits!)
        if (p.reverbMix > 1e-3f) {
            stepReverb(yL, yR, p.reverbMix * curIntensity, p.reverbDecay, yL, yR);
        }

        // 11. Kick-locked / Tempo-locked Sidechain Breathing
        if (p.sidechainDepth > 1e-3f) {
            if (hasKickPat) {
                if (kickTrigI > 0.f) kickEnv = std::max(kickEnv, kickTrigI);
                if (kickEnv > 1e-4f) {
                    const float duck = 1.f - p.sidechainDepth * curIntensity * kickEnv;
                    yL *= duck; yR *= duck;
                }
            } else {
                const double beatPos = std::fmod(std::max(0.0, cur) / (beatSec * rate), 1.0);
                const float pump = static_cast<float>(std::exp(-beatPos / 0.28));
                const float duck = 1.f - p.sidechainDepth * curIntensity * pump;
                yL *= duck; yR *= duck;
            }
        }
        kickEnv *= kickRelA;

        // 12. Stereo M/S Width + Final Smooth Limiter
        if (std::abs(p.stereoWidth - 1.f) > 1e-3f) {
            const float sw = 1.f + (p.stereoWidth - 1.f) * curIntensity;
            float mid = 0.5f * (yL + yR);
            float side = 0.5f * (yL - yR) * sw;
            yL = mid + side; yR = mid - side;
        }
        if (std::abs(yL) > 0.96f) yL = 0.96f * std::tanh(yL / 0.96f);
        if (std::abs(yR) > 0.96f) yR = 0.96f * std::tanh(yR / 0.96f);
    }

    // Generate pure upper-harmonic 2:1 FM sparkle (only sidebands, never fundamental) to layer
    // cleanly over a phase-coherent stem with ZERO comb cancellation or quaver!
    void renderCleanFmHarmonics(
        const ObpPartials &obp,
        float *addL, float *addR,
        unsigned blkN,
        double startCursor, double speed,
        float fmAmt)
    {
        std::memset(addL, 0, blkN * sizeof(float));
        std::memset(addR, 0, blkN * sizeof(float));
        if (fmAmt <= 1e-3f || !obp.valid()) return;

        const auto &st = sinTable();
        const float invSr = 1.f / static_cast<float>(rate);
        const float invHop = 1.f / static_cast<float>(obp.hop);
        const float invQ15 = 1.f / 32767.f;
        const float invBlk = 1.f / static_cast<float>(std::max(1u, blkN));
        const uint32_t S = std::min<uint32_t>(obp.nSlots, maxSlots);
        const uint32_t maxF = obp.nFrames - 1;
        const double fPos = std::max(0.0, startCursor + blkN * speed) * invHop;
        const uint32_t m0 = std::min(maxF, static_cast<uint32_t>(fPos));
        const uint32_t m1 = std::min(maxF, m0 + 1u);
        const float fFrac = std::clamp(static_cast<float>(fPos - static_cast<double>(m0)), 0.f, 1.f);

        const float *rowF0 = obp.freqHz.data() + static_cast<size_t>(m0) * obp.nSlots;
        const float *rowF1 = obp.freqHz.data() + static_cast<size_t>(m1) * obp.nSlots;
        const int16_t *rowAL0 = obp.ampLQ15.data() + static_cast<size_t>(m0) * obp.nSlots;
        const int16_t *rowAL1 = obp.ampLQ15.data() + static_cast<size_t>(m1) * obp.nSlots;
        const int16_t *rowAR0 = obp.ampRQ15.data() + static_cast<size_t>(m0) * obp.nSlots;
        const int16_t *rowAR1 = obp.ampRQ15.data() + static_cast<size_t>(m1) * obp.nSlots;
        const int16_t *rowPD0 = obp.phDiffQ15.data() + static_cast<size_t>(m0) * obp.nSlots;

        const float nyq = 0.45f * rate;
        for (uint32_t s = 0; s < S; ++s) {
            float f0 = rowF0[s], f1 = rowF1[s];
            float fEnd = (f0 > 20.f && f1 > 20.f) ? (f0 + fFrac * (f1 - f0)) : (f0 > 20.f ? f0 : f1);
            float alEnd = (rowAL0[s] + fFrac * (rowAL1[s] - rowAL0[s])) * invQ15;
            float arEnd = (rowAR0[s] + fFrac * (rowAR1[s] - rowAR0[s])) * invQ15;
            if (fEnd > 20.f) lastFreq[s] = fEnd; else fEnd = lastFreq[s];

            float fCur = (prevFreq[s] > 20.f) ? prevFreq[s] : fEnd;
            float alCur = prevAL[s], arCur = prevAR[s];
            prevFreq[s] = fEnd; prevAL[s] = alEnd; prevAR[s] = arEnd;
            if (fEnd < 70.f || fEnd * 3.2f > nyq || (alCur + arCur + alEnd + arEnd) < 4e-4f) continue;

            const float dF = (fEnd - fCur) * invBlk;
            const float dAL = (alEnd - alCur) * invBlk;
            const float dAR = (arEnd - arCur) * invBlk;
            const float pd = static_cast<float>(rowPD0[s]) * (0.5f * invQ15);
            const float fmMask = std::clamp((fEnd - 90.f) / 140.f, 0.f, 1.f) * std::clamp((5500.f - fEnd) / 1500.f, 0.f, 1.f);
            const float gain = fmAmt * fmMask * 0.42f;
            if (gain <= 1e-4f) continue;

            float ph = phase[s];
            for (unsigned i = 0; i < blkN; ++i) {
                fCur += dF; alCur += dAL; arCur += dAR;
                ph += fCur * invSr;
                if (ph >= 1.f) ph -= std::floor(ph);
                // Pure 2nd & 3rd FM sidebands (2f, 3f) — zero fundamental component, so zero beating against dry!
                float s2L = st.cos01(2.f * ph) + 0.55f * st.cos01(3.f * ph);
                float s2R = st.cos01(2.f * (ph + pd)) + 0.55f * st.cos01(3.f * (ph + pd));
                addL[i] += gain * alCur * s2L;
                addR[i] += gain * arCur * s2R;
            }
            phase[s] = ph;
        }
    }

    // MODE 1: Tone XY — Zero-quaver phase-coherent sculpting directly on the clean stem!
    // X: 0 = Dark LP (180 Hz) .. 0.5 = Flat Neutral .. 1 = Crisp Bright Air (+9 dB)
    // Y: 0 = Smooth Lush Pad  .. 0.5 = Clean Dry    .. 1 = Warm Drive + Clean 2:1 FM Bite
    void processToneXY(
        const ObpPartials *obp,
        const float *dryL, const float *dryR,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed,
        float tInt)
    {
        const unsigned blkN = std::min(frames, 256u);
        const float invSr = 1.f / static_cast<float>(rate);
        const float intStep = 1.f / (0.025f * rate);

        // Compute deviation from Neutral center (0.5, 0.5) scaled by intensity
        const float dx = (curX - 0.5f) * 2.f;  // -1 (dark) .. +1 (bright)
        const float dy = (curY - 0.5f) * 2.f;  // -1 (smooth pad) .. +1 (warm drive + FM bite)

        const float effDx = dx * curIntensity;
        const float effDy = dy * curIntensity;
        const float darkAmt = std::max(0.f, -effDx);
        const float brightAmt = std::max(0.f, effDx);
        const float padAmt = std::max(0.f, -effDy);
        const float biteAmt = std::max(0.f, effDy);

        // Clean FM upper-harmonic shimmer when Y > 0.5 (zero fundamental beating!)
        float fmAddL[256], fmAddR[256];
        if (obp && obp->valid() && biteAmt > 0.04f) {
            renderCleanFmHarmonics(*obp, fmAddL, fmAddR, blkN, startCursor, speed, biteAmt * 0.85f);
        } else {
            std::memset(fmAddL, 0, blkN * sizeof(float));
            std::memset(fmAddR, 0, blkN * sizeof(float));
        }

        const float fc = (darkAmt > 1e-3f) ? (18500.f * std::pow(180.f / 18500.f, darkAmt)) : 21000.f;
        const float g = std::tan(3.14159265f * fc * invSr);
        const float G = g / (1.f + g);
        const float G2 = G * G, G4 = G2 * G2;
        const float kRes = std::clamp(0.15f + 1.65f * darkAmt * (0.35f + 0.65f * biteAmt), 0.f, 2.2f);
        const float invDen = 1.f / (1.f + kRes * G4);
        const float dcComp = 1.f + 0.45f * kRes;
        const float hsAlpha = 1.f - std::exp(-6.2831853f * 1800.f * invSr);
        const float hsGain = std::pow(10.f, (8.5f * brightAmt) / 20.f) - 1.f;
        const float driveGain = 1.f + 1.85f * biteAmt;
        const float invTanh = (biteAmt > 1e-3f) ? (1.f / std::tanh(driveGain)) : 1.f;
        const float revMix = 0.42f * padAmt;
        const float revDec = 0.80f + 0.10f * padAmt;

        for (unsigned i = 0; i < blkN; ++i) {
            curIntensity += std::clamp(tInt - curIntensity, -intStep, intStep);
            float yL = dryL[i] + fmAddL[i];
            float yR = dryR[i] + fmAddR[i];

            // Warm saturation on Bite (Y > 0.5)
            if (biteAmt > 1e-3f) {
                yL = std::tanh(driveGain * yL) * invTanh;
                yR = std::tanh(driveGain * yR) * invTanh;
            }
            // Crisp high-shelf air on Bright (X > 0.5)
            hsLpL += hsAlpha * (yL - hsLpL);
            hsLpR += hsAlpha * (yR - hsLpR);
            if (brightAmt > 1e-3f) {
                yL += hsGain * (yL - hsLpL);
                yR += hsGain * (yR - hsLpR);
            }
            // Smooth resonant LP on Dark (X < 0.5)
            if (darkAmt > 1e-3f) {
                yL = stepLadder(yL, ladderL, G, G2, G4, kRes, invDen, dcComp);
                yR = stepLadder(yR, ladderR, G, G2, G4, kRes, invDen, dcComp);
            }
            // Lush smooth hall on Pad (Y < 0.5)
            if (revMix > 1e-3f) {
                stepReverb(yL, yR, revMix, revDec, yL, yR);
            }
            if (std::abs(yL) > 0.96f) yL = 0.96f * std::tanh(yL / 0.96f);
            if (std::abs(yR) > 0.96f) yR = 0.96f * std::tanh(yR / 0.96f);
            outL[i] = yL;
            outR[i] = yR;
        }
    }

    // MODE 2: Timbre A->B — Phase-coherent 16-band Bark spectral-envelope transfer toward Target!
    // Automatically computes Delta = Target_dB[b] - Source_dB[b] so every stem moves predictably toward Target!
    void processTimbreAB(
        const ObpPartials *obp,
        const float *dryL, const float *dryR,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed,
        float tInt)
    {
        const unsigned blkN = std::min(frames, 256u);
        const float invSr = 1.f / static_cast<float>(rate);
        const float intStep = 1.f / (0.025f * rate);
        const auto &tgt = timbreTargetSpec(targetTimbre.load(std::memory_order_relaxed));

        const float dx = (curX - 0.5f) * 2.f;  // brightness trim (-1..+1)
        const float dy = (curY - 0.5f) * 2.f;  // smooth/bite trim (-1..+1)
        const float envAlpha = 1.f - std::exp(-static_cast<float>(blkN) / (0.18f * rate));

        // Update block-rate per-band delta gains from running source envelope vs target profile
        float srcDb[Bark16Bank::B];
        float meanSrcDb = 0.f;
        for (int b = 0; b < Bark16Bank::B; ++b) {
            srcDb[b] = 10.f * std::log10(std::max(bark.srcEnv[b], 1e-9f));
            meanSrcDb += srcDb[b];
        }
        meanSrcDb /= static_cast<float>(Bark16Bank::B);

        const float amt = curIntensity;
        for (int b = 0; b < Bark16Bank::B; ++b) {
            float tiltDb = dx * 5.0f * (static_cast<float>(b) / 7.5f - 1.0f);
            float deltaDb = (tgt.bandDb[b] + tiltDb) - (srcDb[b] - meanSrcDb);
            deltaDb = std::clamp(deltaDb, -14.f, 14.f) * amt;
            float gTarget = std::pow(10.f, deltaDb / 20.f);
            bark.bandGain[b] += 0.25f * (gTarget - bark.bandGain[b]);
        }

        // Optional clean 2:1 FM shimmer for FM-heavy targets (DX7 E.Piano, Pluck, etc.)
        const float fmAmt = std::clamp(tgt.fmBite + 0.45f * dy, 0.f, 1.f) * amt;
        float fmAddL[256], fmAddR[256];
        if (obp && obp->valid() && fmAmt > 0.05f) {
            renderCleanFmHarmonics(*obp, fmAddL, fmAddR, blkN, startCursor, speed, fmAmt);
        } else {
            std::memset(fmAddL, 0, blkN * sizeof(float));
            std::memset(fmAddR, 0, blkN * sizeof(float));
        }

        const float effDrive = std::max(0.f, tgt.drive + 0.85f * std::max(0.f, dy)) * amt;
        const float driveGain = 1.f + effDrive;
        const float invTanh = (effDrive > 1e-3f) ? (1.f / std::tanh(driveGain)) : 1.f;
        const float revMix = std::clamp(tgt.reverb + 0.28f * std::max(0.f, -dy), 0.f, 0.48f) * amt;

        float blkDryE = 0.f, blkWetE = 0.f;
        float bandAcc[Bark16Bank::B]{};
        float tmpL[256], tmpR[256];

        for (unsigned i = 0; i < blkN; ++i) {
            curIntensity += std::clamp(tInt - curIntensity, -intStep, intStep);
            const float xL = dryL[i], xR = dryR[i];
            blkDryE += xL * xL + xR * xR;

            float sumL = 0.f, sumR = 0.f;
            for (int b = 0; b < Bark16Bank::B; ++b) {
                float bL, bR;
                bark.bp[b].step(xL, xR, bL, bR);
                bandAcc[b] += bL * bL + bR * bR;
                const float sign = (b & 1) ? -1.f : 1.f;  // alternating polarity prevents adjacent-band nulls!
                const float g = sign * bark.bandGain[b];
                sumL += g * bL;
                sumR += g * bR;
            }
            sumL = sumL * bark.sumNorm + fmAddL[i];
            sumR = sumR * bark.sumNorm + fmAddR[i];
            blkWetE += sumL * sumL + sumR * sumR;
            tmpL[i] = sumL;
            tmpR[i] = sumR;
        }

        // Update source band envelope ONLY when stem is actively sounding (prevents silence drift!)
        const float blkDryRms = std::sqrt(blkDryE / static_cast<float>(2 * blkN) + 1e-12f);
        if (blkDryRms > 0.008f) {
            for (int b = 0; b < Bark16Bank::B; ++b) {
                float be = bandAcc[b] / static_cast<float>(2 * blkN);
                bark.srcEnv[b] += envAlpha * (be - bark.srcEnv[b]);
            }
        }
        // Smooth RMS loudness matching so A->B morph never jumps in volume
        const float blkWetRms = std::sqrt(blkWetE / static_cast<float>(2 * blkN) + 1e-12f);
        dryRms += 0.08f * (blkDryRms - dryRms);
        synRms += 0.08f * (blkWetRms - synRms);
        const float normG = std::clamp(dryRms / std::max(synRms, 1e-4f), 0.35f, 2.8f);

        for (unsigned i = 0; i < blkN; ++i) {
            float yL = tmpL[i] * normG;
            float yR = tmpR[i] * normG;
            if (effDrive > 1e-3f) {
                yL = std::tanh(driveGain * yL) * invTanh;
                yR = std::tanh(driveGain * yR) * invTanh;
            }
            if (revMix > 1e-3f) {
                stepReverb(yL, yR, revMix, 0.84f, yL, yR);
            }
            // Smooth dry->matched crossfade over first 15% of slider so 0% is exact original
            const float fade = std::clamp(curIntensity * 6.5f, 0.f, 1.f);
            yL = (1.f - fade) * dryL[i] + fade * yL;
            yR = (1.f - fade) * dryR[i] + fade * yR;
            if (std::abs(yL) > 0.96f) yL = 0.96f * std::tanh(yL / 0.96f);
            if (std::abs(yR) > 0.96f) yR = 0.96f * std::tanh(yR / 0.96f);
            outL[i] = yL;
            outR[i] = yR;
        }
    }

    // MODE 3: MIDI Synth — Pure 24-voice polyphonic Juno Saw <-> Clean DX7 FM from song MIDI!
    void processMidiSynth(
        const StemMidiScore *midiScore,
        const float *dryL, const float *dryR,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed,
        float tInt)
    {
        const unsigned blkN = std::min(frames, 256u);
        const float intStep = 1.f / (0.025f * rate);
        if (!midiScore || !midiScore->valid()) {
            // Graceful fallback to Tone XY if this stem has no MIDI notes
            processToneXY(nullptr, dryL, dryR, outL, outR, frames, startCursor, speed, tInt);
            return;
        }
        float synL[256], synR[256];
        midiSynth.renderBlock(*midiScore, synL, synR, blkN, startCursor, speed, curX, curY);

        // RMS-match synth level to the stem's musical loudness
        float dE = 0.f, sE = 0.f;
        for (unsigned i = 0; i < blkN; ++i) {
            dE += dryL[i] * dryL[i] + dryR[i] * dryR[i];
            sE += synL[i] * synL[i] + synR[i] * synR[i];
        }
        const float dR = std::sqrt(dE / static_cast<float>(2 * blkN) + 1e-12f);
        const float sR = std::sqrt(sE / static_cast<float>(2 * blkN) + 1e-12f);
        if (dR > 0.008f) dryRms += 0.04f * (dR - dryRms);
        if (sR > 0.005f) synRms += 0.06f * (sR - synRms);
        const float matchG = std::clamp(dryRms / std::max(synRms, 0.02f), 0.35f, 3.0f);

        for (unsigned i = 0; i < blkN; ++i) {
            curIntensity += std::clamp(tInt - curIntensity, -intStep, intStep);
            const float w = curIntensity;
            float yL = (1.f - w) * dryL[i] + w * (synL[i] * matchG);
            float yR = (1.f - w) * dryR[i] + w * (synR[i] * matchG);
            if (std::abs(yL) > 0.96f) yL = 0.96f * std::tanh(yL / 0.96f);
            if (std::abs(yR) > 0.96f) yR = 0.96f * std::tanh(yR / 0.96f);
            outL[i] = yL;
            outR[i] = yR;
        }
    }

    PartialSynthParams buildDirectParams() const {
        auto rd = [&](int k) { return std::clamp(directParams[size_t(k)].load(std::memory_order_relaxed), 0.f, 1.f); };
        PartialSynthParams p{};
        const float cut = rd(0);
        const float res = rd(1);
        const float swp = rd(2);
        const float drv = rd(3);
        const float fmi = rd(4);
        const float fmr = rd(5);
        const float uni = rd(6);
        const float odd = rd(7);
        const float sub = rd(8);
        const float plk = rd(9);
        const float pad = rd(10);
        const float brt = rd(11);
        const float dly = rd(12);
        const float rev = rd(13);
        const float atk = rd(14);
        const float wid = rd(15);
        const float vow = rd(16);
        const float fld = rd(17);
        const float shm = rd(18);
        const float gat = rd(19);
        const float lof = rd(20);
        const float efb = rd(21);
        const float frz = rd(22);
        const float lfo = rd(23);

        p.lpHz = 120.f * std::pow(20000.f / 120.f, cut);
        p.lpRes = res * 3.45f;
        // Decoupled! Sweep = partial-flux onset envelope squelch; LFO = opt-in tempo motion (zero involuntary swirls!)
        p.lpEnvOct = swp * 3.35f;
        p.lpLfoOct = lfo * 2.20f;
        p.lpLfoBeats = 4.0f;
        p.hpHz = (res > 0.35f || pad > 0.35f || vow > 0.1f) ? 44.f : 25.f;
        p.drive = drv * 2.75f;
        // Seam-warped FM safely below Codex's ~1.2 Bessel clang cliff (zero sustained clang!)
        seamWarpFm(fmi, p.fmIndex, p.fmEnvIndex);
        static constexpr float kRatios[5] = {1.0f, 2.0f, 3.0f, 3.5f, 4.0f};
        p.fmRatio = kRatios[std::clamp(static_cast<int>(std::lround(fmr * 4.f)), 0, 4)];
        p.unisonMix = uni;
        p.unisonDetuneCents = 4.f + 16.f * uni;
        p.unisonSpread = 0.65f + 0.32f * uni;
        p.harmOdd = odd;
        p.harmEven = 0.38f * uni + 0.28f * pad;
        p.subOctave = sub * 0.80f;
        p.envPluck = plk;
        p.envSmear = pad;
        p.sidechainDepth = brt * 0.88f;
        p.delayMix = dly * 0.62f;
        p.delayBeats = 0.75f;
        p.delayFeedback = seamEchoFeedbackFromParam(efb);
        p.delayFreeze = (frz >= 0.5f);
        p.reverbMix = rev * 0.68f;
        p.reverbDecay = 0.74f + 0.20f * rev;
        // Clean residual gating: shed raw dry stem noise as synth morph engages so ANY song becomes a true synth!
        const float synthDepth = std::clamp(
            std::max({fmi, uni, odd, pad, plk, res, vow, fld, shm}),
            0.f, 1.f);
        p.transientMix = atk * 1.60f * (1.f - 0.55f * synthDepth * (1.f - std::max(0.f, (atk - 0.625f) * 2.6f)));
        p.noiseMix = std::clamp(1.f - 0.88f * synthDepth, 0.06f, 1.f);
        p.stereoWidth = 0.50f + 1.10f * wid;
        if (vow > 0.02f) {
            if (vow >= 0.84f) {
                // Top zone (84..100%) = Onset-triggered Cat Meow formant talker (M -> EE -> AAH -> OWW)!
                p.meowAmt = std::clamp(0.55f + (vow - 0.84f) * 2.85f, 0.f, 1.f);
                p.vowelMix = 0.96f;
                p.hpHz = std::max(p.hpHz, 185.f);
                p.harmOdd = std::max(p.harmOdd, 0.82f);
                p.harmEven = std::max(p.harmEven, 0.72f);
                p.transientMix = std::min(p.transientMix, 0.16f);
                p.noiseMix = std::min(p.noiseMix, 0.06f);
            } else {
                p.vowelMix = std::clamp((vow - 0.02f) * 14.0f, 0.f, 0.96f);
                p.vowelPos = std::clamp((vow - 0.02f) / 0.82f, 0.f, 1.f);
            }
        }
        p.wavefold = fld;
        // Pure +12 st octave shimmer (100% consonant on every chord, zero parallel-fifth dissonance!)
        p.shimmerOct = std::clamp(shm * 0.95f, 0.f, 0.95f);
        p.shimmerFifth = 0.f;
        if (gat > 0.02f) {
            p.gateSyncopated = (gat >= 0.52f);
            p.gateAmt = p.gateSyncopated ? std::clamp(0.45f + (gat - 0.52f) * 1.15f, 0.f, 1.f)
                                         : std::clamp(gat * 1.95f, 0.f, 1.f);
        }
        if (lof > 0.02f) {
            p.tapeWear = std::clamp(lof * 2.15f, 0.f, 1.f);
            p.decimator = std::clamp((lof - 0.45f) * 1.82f, 0.f, 1.f);
        }
        return p;
    }

    // Fallback for kModeDirect & kModeSeams when a stem has no `.kfm` (still gets the full extreme FX chain!)
    void processDirectFxOnly(
        const PartialSynthParams &p,
        const float *dryL, const float *dryR,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed, double bpm,
        const DrumPattern *drumPat,
        float tInt)
    {
        const unsigned blkN = std::min(frames, 256u);
        const float invSr = 1.f / static_cast<float>(rate);
        const float intStep = 1.f / (0.025f * rate);
        const float effBpm = (std::isfinite(bpm) && bpm >= 40.0 && bpm <= 240.0) ? static_cast<float>(bpm) : 120.f;
        const float beatSec = 60.f / effBpm;
        const int dSamples = std::clamp(static_cast<int>(std::lround(p.delayBeats * beatSec * rate)), 64, delayBufLen - 2);
        const float lfoInc = invSr / std::max(0.10f, p.lpLfoBeats * beatSec);
        const float kickRelA = std::exp(-invSr / 0.135f);
        const float hpC = std::clamp(6.2831853f * p.hpHz * invSr, 0.0005f, 0.5f);
        const float driveGain = 1.f + p.drive;
        const float invTanhDrive = (p.drive > 1e-3f) ? (1.f / std::tanh(driveGain)) : 1.f;
        const float wfLpC = std::clamp(6.2831853f * 140.f * invSr, 0.001f, 0.25f);
        const float vowelLpC = std::clamp(6.2831853f * 230.f * invSr, 0.001f, 0.25f);
        const float decimStep = 1.f + 11.5f * p.decimator;
        const float tapeLpC = std::clamp(6.2831853f * (15000.f * std::pow(0.26f, p.tapeWear)) * invSr, 0.02f, 0.95f);
        const auto &st = sinTable();

        if (p.vowelMix > 1e-3f) {
            vowelBank.update(std::clamp(p.vowelPos + 0.18f * trEnvMed, 0.f, 1.f), static_cast<float>(rate));
        }

        float blkDryE = 0.f, blkWetE = 0.f;
        for (unsigned i = 0; i < blkN; ++i) {
            curIntensity += std::clamp(tInt - curIntensity, -intStep, intStep);
            const double cur = std::max(0.0, startCursor + i * speed);
            lfoPhase += lfoInc;
            if (lfoPhase >= 1.f) lfoPhase -= 1.f;
            const float lfo01 = 0.5f * (1.f - st.cos01(lfoPhase));
            float yL = dryL[i], yR = dryR[i];
            stepExtremePostChain(
                p, yL, yR, dryL[i], dryR[i], cur, beatSec, dSamples,
                trEnvMed, lfo01, invSr, 0.f, false, kickRelA,
                hpC, driveGain, invTanhDrive, wfLpC, vowelLpC, decimStep, tapeLpC,
                blkDryE, blkWetE);
            outL[i] = (1.f - curIntensity) * dryL[i] + curIntensity * yL;
            outR[i] = (1.f - curIntensity) * dryR[i] + curIntensity * yR;
        }
        (void)drumPat;
        const float blkDryR = std::sqrt(blkDryE / static_cast<float>(2 * blkN) + 1e-12f);
        const float blkWetR = std::sqrt(blkWetE / static_cast<float>(2 * blkN) + 1e-12f);
        if (blkDryR > 0.008f && !p.delayFreeze) {
            autoDryRms += 0.05f * (blkDryR - autoDryRms);
            autoWetRms += 0.05f * (blkWetR - autoWetRms);
        }
    }

    // Shared high-power per-sample PartialSynth + 5-Voice Asymmetric Supersaw + Shimmer/5th + Extreme Post Chain
    // (used by Modes 0, 4, and 5!)
    void processParamsBlock(
        const ObpPartials &obp,
        const PartialSynthParams &p,
        const float *dryL, const float *dryR,
        float *outL, float *outR,
        unsigned frames,
        double startCursor, double speed, double bpm,
        const DrumPattern *drumPat,
        float tInt)
    {
        const auto &st = sinTable();
        const float invSr = 1.f / static_cast<float>(rate);
        const float invHop = 1.f / static_cast<float>(obp.hop);
        const uint32_t S = std::min<uint32_t>(obp.nSlots, maxSlots);
        const uint32_t maxF = obp.nFrames - 1;
        const unsigned blkN = std::min(frames, 256u);
        const float invBlk = 1.f / static_cast<float>(std::max(1u, blkN));

        const bool hasKickPat = drumPat && !drumPat->hits.empty();
        float kickTrig[256];
        std::memset(kickTrig, 0, blkN * sizeof(float));
        if (hasKickPat && p.sidechainDepth > 1e-3f && speed > 1e-4) {
            const int64_t lo = static_cast<int64_t>(std::floor(startCursor));
            const int64_t hi = static_cast<int64_t>(std::floor(startCursor + blkN * speed));
            auto it = std::lower_bound(drumPat->hits.begin(), drumPat->hits.end(), lo,
                [](const DrumHitEvent &ev, int64_t f) { return ev.frame < f; });
            while (it != drumPat->hits.end() && it->frame <= hi) {
                if (it->voice == 0) {
                    int idx = std::clamp(static_cast<int>((it->frame - startCursor) / speed), 0, static_cast<int>(blkN) - 1);
                    kickTrig[idx] = std::max(kickTrig[idx], std::clamp(it->velocity, 0.3f, 1.f));
                }
                ++it;
            }
        }

        // Sample end-of-block target frame and ramp smoothly from previous block's values (ZERO 5.3 ms steps!)
        const double endCursor = std::max(0.0, startCursor + blkN * speed);
        const double fPos = endCursor * invHop;
        const uint32_t m0 = std::min(maxF, static_cast<uint32_t>(fPos));
        const uint32_t m1 = std::min(maxF, m0 + 1u);
        const float fFrac = std::clamp(static_cast<float>(fPos - static_cast<double>(m0)), 0.f, 1.f);

        const float *rowF0 = obp.freqHz.data() + static_cast<size_t>(m0) * obp.nSlots;
        const float *rowF1 = obp.freqHz.data() + static_cast<size_t>(m1) * obp.nSlots;
        const int16_t *rowAL0 = obp.ampLQ15.data() + static_cast<size_t>(m0) * obp.nSlots;
        const int16_t *rowAL1 = obp.ampLQ15.data() + static_cast<size_t>(m1) * obp.nSlots;
        const int16_t *rowAR0 = obp.ampRQ15.data() + static_cast<size_t>(m0) * obp.nSlots;
        const int16_t *rowAR1 = obp.ampRQ15.data() + static_cast<size_t>(m1) * obp.nSlots;
        const int16_t *rowPD0 = obp.phDiffQ15.data() + static_cast<size_t>(m0) * obp.nSlots;

        const float blockDt = static_cast<float>(blkN) * invSr;
        const float smAtkA = std::exp(-blockDt / 0.110f);
        const float smRelA = std::exp(-blockDt / 0.440f);
        const float invQ15 = 1.f / 32767.f;

        uint8_t actSlots[maxSlots];
        float slotF[maxSlots], slotDF[maxSlots], slotAL[maxSlots], slotDAL[maxSlots], slotAR[maxSlots], slotDAR[maxSlots];
        float slotPhDiff[maxSlots], slotFmMask[maxSlots], slotBassTaper[maxSlots], slotSubMask[maxSlots], slotFifthMask[maxSlots];
        int nAct = 0;

        const float nyq = 0.47f * rate;
        // Anti-clang & anti-detune upper frequency rolloff for FM: protect stretched upper guitar/piano overtones > 1.4 kHz!
        const float fmMaxF = std::min(1650.f, nyq / std::max(2.2f, p.fmRatio + 2.5f));
        float blockFlux = 0.f;
        float blockAmpSum = 0.f;

        for (uint32_t s = 0; s < S; ++s) {
            float f0 = rowF0[s], f1 = rowF1[s];
            float fEnd = (f0 > 15.f && f1 > 15.f) ? (f0 + fFrac * (f1 - f0)) : (f0 > 15.f ? f0 : f1);
            float rawAL = (static_cast<float>(rowAL0[s]) + fFrac * (static_cast<float>(rowAL1[s]) - static_cast<float>(rowAL0[s]))) * invQ15;
            float rawAR = (static_cast<float>(rowAR0[s]) + fFrac * (static_cast<float>(rowAR1[s]) - static_cast<float>(rowAR0[s]))) * invQ15;

            // True partial-flux onset detector: fires crisp envelopes on EVERY note attack across ANY song!
            const float curA = rawAL + rawAR;
            const float prevA = prevAL[s] + prevAR[s];
            blockAmpSum += curA;
            if (curA > prevA) blockFlux += (curA - prevA);

            // Chirp-free slot jump detection (mirrors synth_engine.py `_smear_trajectories`): reset smear on reused slot!
            const bool slotJump = (fEnd > 20.f) && (lastFreq[s] > 20.f)
                                && (std::abs(fEnd - lastFreq[s]) > std::max(40.f, 0.06f * lastFreq[s]));
            if (fEnd > 20.f) lastFreq[s] = fEnd;
            else fEnd = lastFreq[s];

            if (p.envSmear > 1e-3f) {
                if (slotJump) { smAmpL[s] = 0.f; smAmpR[s] = 0.f; }
                smAmpL[s] = (rawAL > smAmpL[s]) ? (smAtkA * smAmpL[s] + (1.f - smAtkA) * rawAL)
                                                : (smRelA * smAmpL[s] + (1.f - smRelA) * rawAL);
                smAmpR[s] = (rawAR > smAmpR[s]) ? (smAtkA * smAmpR[s] + (1.f - smAtkA) * rawAR)
                                                : (smRelA * smAmpR[s] + (1.f - smRelA) * rawAR);
                rawAL = rawAL + p.envSmear * (smAmpL[s] - rawAL);
                rawAR = rawAR + p.envSmear * (smAmpR[s] - rawAR);
            } else {
                smAmpL[s] = rawAL;
                smAmpR[s] = rawAR;
            }

            if (std::abs(p.prism) > 1e-3f && fEnd > 20.f) {
                fEnd = std::clamp(fEnd * std::pow(fEnd / 350.f, p.prism), 25.f, nyq);
            }
            if (std::abs(p.spectralTilt) > 1e-3f && fEnd > 20.f) {
                float oct = std::log2(std::max(35.f, fEnd) / 700.f);
                float g = std::pow(2.f, std::clamp(oct * p.spectralTilt * 0.7f, -2.f, 2.f));
                rawAL *= g; rawAR *= g;
            }

            // EXACT PITCH LOCK: only ramp frequency across true continuous tracks (<= 3.5% = half-semitone, matching MQ linker)
            // and NEVER glide from a silent/reused slot (eliminates Oasis guitar chord-change detuning!)
            const bool continuous = (prevA > 4e-4f) && (prevFreq[s] > 20.f) && (std::abs(fEnd - prevFreq[s]) < 0.035f * fEnd);
            float fStart = continuous ? prevFreq[s] : fEnd;
            float alStart = prevAL[s], arStart = prevAR[s];
            if (!continuous && curA > 4e-4f) {
                // Phase-sync modulator cleanly on new note birth
                modPhase[s] = std::fmod(phase[s] * p.fmRatio, 1.f);
            }
            prevFreq[s] = fEnd; prevAL[s] = rawAL; prevAR[s] = rawAR;

            if (fEnd < 25.f || fEnd >= nyq || (alStart + arStart + rawAL + rawAR) < 2e-4f) continue;

            actSlots[nAct] = static_cast<uint8_t>(s);
            slotF[nAct] = fStart;
            slotDF[nAct] = (fEnd - fStart) * invBlk;
            slotAL[nAct] = alStart;
            slotDAL[nAct] = (rawAL - alStart) * invBlk;
            slotAR[nAct] = arStart;
            slotDAR[nAct] = (rawAR - arStart) * invBlk;
            slotPhDiff[nAct] = static_cast<float>(rowPD0[s]) * (0.5f * invQ15);
            // Clean fundamental-focused FM mask (90..1200 Hz, smooth rolloff by 1650 Hz -> ZERO guitar clang/detune!)
            slotFmMask[nAct] = std::clamp((fmMaxF - fEnd) / (0.35f * fmMaxF + 80.f), 0.f, 1.f)
                             * std::clamp((fEnd - 90.f) / 60.f, 0.f, 1.f);
            // Rock-solid pitch center: NEVER detune unison below 200 Hz (smooth taper 200..340 Hz)
            slotBassTaper[nAct] = std::clamp((fEnd - 200.f) / 140.f, 0.f, 1.f);
            slotSubMask[nAct] = std::clamp((240.f - fEnd) / 60.f, 0.f, 1.f);
            slotFifthMask[nAct] = 0.f;
            ++nAct;
        }
        // Normalize partial-flux onset spike cleanly against running stem energy (works on synths, pads, AND guitars!)
        fluxAvg += 0.04f * (blockAmpSum - fluxAvg);
        const float fluxOnset = std::clamp((blockFlux / std::max(0.03f, fluxAvg * 0.35f) - 0.35f) * 1.35f, 0.f, 1.f);
        if (fluxOnset > 0.38f && pluckAgeSec > 0.065f) pluckAgeSec = 0.f;
        if (fluxOnset > 0.30f && meowAgeSec > 0.135f) meowAgeSec = 0.f;

        const bool hasFm = (p.fmIndex + p.fmEnvIndex) > 1e-3f;
        const bool hasUni = (p.unisonMix > 1e-3f) && (p.unisonDetuneCents > 0.2f);
        const bool hasOdd = p.harmOdd > 1e-3f;
        const bool hasEven = (p.harmEven + p.shimmerOct) > 1e-3f;
        const bool hasSub = p.subOctave > 1e-3f;
        const bool hasFifth = p.shimmerFifth > 1e-3f;
        // 5-voice asymmetric supersaw detune ratios (-1.0, -0.46, 0, +0.46, +1.0) -> ZERO periodic comb twirl!
        const float uRatios[4] = {
            std::pow(2.f, -1.00f * p.unisonDetuneCents / 1200.f),
            std::pow(2.f, -0.46f * p.unisonDetuneCents / 1200.f),
            std::pow(2.f,  0.46f * p.unisonDetuneCents / 1200.f),
            std::pow(2.f,  1.00f * p.unisonDetuneCents / 1200.f),
        };
        const float sp = p.unisonSpread;
        const float uPanL[4] = {0.5f + 0.44f * sp, 0.5f + 0.18f * sp, 0.5f - 0.18f * sp, 0.5f - 0.44f * sp};
        const float uPanR[4] = {1.f - uPanL[0], 1.f - uPanL[1], 1.f - uPanL[2], 1.f - uPanL[3]};

        const float effBpm = (std::isfinite(bpm) && bpm >= 40.0 && bpm <= 240.0) ? static_cast<float>(bpm) : 120.f;
        const float beatSec = 60.f / effBpm;
        const int dSamples = std::clamp(static_cast<int>(std::lround(p.delayBeats * beatSec * rate)), 64, delayBufLen - 2);
        const float lfoInc = invSr / std::max(0.10f, p.lpLfoBeats * beatSec);
        const float intStep = 1.f / (0.025f * rate);
        const float kickRelA = std::exp(-invSr / 0.135f);
        const float trFastA = std::exp(-invSr / 0.028f);
        const float trMedA = std::exp(-invSr / 0.135f);
        const float hpC = std::clamp(6.2831853f * p.hpHz * invSr, 0.0005f, 0.5f);
        const bool hasStn = !obp.transients.empty() && !obp.noise.empty();
        const float driveGain = 1.f + p.drive;
        const float invTanhDrive = (p.drive > 1e-3f) ? (1.f / std::tanh(driveGain)) : 1.f;
        const float fmRadToRev = 1.f / 6.283185307179586f;
        const float wfLpC = std::clamp(6.2831853f * 140.f * invSr, 0.001f, 0.25f);
        const float vowelLpC = std::clamp(6.2831853f * 230.f * invSr, 0.001f, 0.25f);
        const float decimStep = 1.f + 11.5f * p.decimator;
        const float tapeLpC = std::clamp(6.2831853f * (15000.f * std::pow(0.26f, p.tapeWear)) * invSr, 0.02f, 0.95f);

        if (p.meowAmt > 1e-3f) {
            vowelBank.updateMeow(meowAgeSec, static_cast<float>(rate));
        } else if (p.vowelMix > 1e-3f) {
            vowelBank.update(std::clamp(p.vowelPos + 0.22f * trEnvMed, 0.f, 1.f), static_cast<float>(rate));
        }

        float blkDryE = 0.f, blkWetE = 0.f;
        for (unsigned i = 0; i < blkN; ++i) {
            curIntensity += std::clamp(tInt - curIntensity, -intStep, intStep);
            const double cur = std::max(0.0, startCursor + i * speed);
            const int64_t ci = static_cast<int64_t>(cur);

            float trL = 0.f, trR = 0.f, noL = 0.f, noR = 0.f;
            if (hasStn && ci >= 0 && static_cast<uint32_t>(ci) < obp.nSamples) {
                const size_t idx2 = static_cast<size_t>(ci) * 2ull;
                trL = static_cast<float>(obp.transients[idx2]) * (1.f / 32768.f);
                trR = static_cast<float>(obp.transients[idx2 + 1]) * (1.f / 32768.f);
                noL = static_cast<float>(obp.noise[idx2]) * (1.f / 32768.f);
                noR = static_cast<float>(obp.noise[idx2 + 1]) * (1.f / 32768.f);
            }

            const float trMag = std::min(1.f, (std::abs(trL) + std::abs(trR)) * 3.8f);
            const float onsetSig = (i < 16u) ? std::max(fluxOnset, trMag * 0.65f) : (trMag * 0.65f);
            trEnvFast = std::max(onsetSig, trEnvFast * trFastA);
            trEnvMed = std::max(onsetSig, trEnvMed * trMedA);
            if (trMag > 0.28f && pluckAgeSec > 0.065f) pluckAgeSec = 0.f;
            if (trMag > 0.26f && meowAgeSec > 0.135f) meowAgeSec = 0.f;
            pluckAgeSec += invSr;
            meowAgeSec += invSr;
            // Smooth 16-sample Cat Meow formant sweep (M -> EE -> AAH -> OWW!)
            if (p.meowAmt > 1e-3f && (i & 15u) == 0u) {
                vowelBank.updateMeow(meowAgeSec, static_cast<float>(rate));
            }
            // Expressive feline pitch scoop per note (-0.8 st -> +0.4 st -> 0 -> -0.55 st sigh), 100% in key!
            float meowPitchMul = 1.f;
            float meowEnv = 1.f;
            if (p.meowAmt > 1e-3f) {
                float semi = 0.f;
                if (meowAgeSec < 0.048f) {
                    const float u = meowAgeSec / 0.048f;
                    semi = -0.85f + 1.30f * u;
                } else if (meowAgeSec < 0.130f) {
                    const float u = (meowAgeSec - 0.048f) / 0.082f;
                    semi = 0.45f * (1.f - u);
                } else if (meowAgeSec < 0.300f) {
                    const float u = (meowAgeSec - 0.130f) / 0.170f;
                    semi = -0.60f * u;
                } else {
                    semi = -0.60f;
                }
                // Gentle expressive feline vocal vibrato (5.8 Hz, ±14 cents) on sustained meow tails!
                if (meowAgeSec > 0.085f) {
                    const float vibW = std::min(1.f, (meowAgeSec - 0.085f) / 0.09f);
                    semi += 0.14f * vibW * st.sin01(meowAgeSec * 5.8f);
                }
                meowPitchMul = std::pow(2.f, (semi * p.meowAmt * curIntensity) / 12.f);
                // Soft vocal onset ("m-EE...") + gentle tail fade
                meowEnv = (1.f - std::exp(-meowAgeSec / 0.016f)) * (0.45f + 0.55f * std::exp(-meowAgeSec / 0.24f));
            }

            float yL = 0.f, yR = 0.f;
            const float curFm = (p.fmIndex + p.fmEnvIndex * trEnvFast) * curIntensity;
            const float odd3G = 0.44f * p.harmOdd * curIntensity;
            const float odd5G = 0.20f * p.harmOdd * curIntensity;
            const float evenGain = (0.42f * p.harmEven + 0.62f * p.shimmerOct) * curIntensity;
            for (int k = 0; k < nAct; ++k) {
                const uint8_t s = actSlots[k];
                slotF[k] += slotDF[k];
                slotAL[k] += slotDAL[k];
                slotAR[k] += slotDAR[k];
                float f = slotF[k];
                // In Cat Meow mode, lift deep bass fundamentals (<245 Hz) up +12 st cleanly into cat vocal register!
                if (p.meowAmt > 0.35f && f < 245.f) f *= 2.f;
                const float inc = f * meowPitchMul * invSr;
                float ph = phase[s] + inc;
                if (ph >= 1.f) ph -= std::floor(ph);
                phase[s] = ph;

                float al = slotAL[k] * meowEnv, ar = slotAR[k] * meowEnv;
                if (p.envPluck > 1e-3f) {
                    const float tau = std::clamp(0.18f / (1.f + f * 0.00075f), 0.025f, 0.20f);
                    const float pGate = std::exp(-pluckAgeSec / tau);
                    const float g = (1.f - p.envPluck * curIntensity) + (p.envPluck * curIntensity) * pGate;
                    al *= g; ar *= g;
                }

                float phL = ph;
                float phR = ph + slotPhDiff[k];
                float oL, oR;
                if (hasFm) {
                    float mp = modPhase[s] + inc * p.fmRatio;
                    if (mp >= 1.f) mp -= std::floor(mp);
                    modPhase[s] = mp;
                    const float fi = curFm * slotFmMask[k] * fmRadToRev;
                    oL = st.cos01(phL + fi * st.sin01(mp));
                    oR = st.cos01(phR + fi * st.sin01(mp + slotPhDiff[k] * p.fmRatio));
                } else {
                    oL = st.cos01(phL);
                    oR = st.cos01(phR);
                }

                // True analog hollow square/303 enrichment: BOTH 3rd and 5th bandlimited harmonics!
                if (hasOdd) {
                    if (f * 3.f < nyq) {
                        oL += odd3G * st.cos01(3.f * phL);
                        oR += odd3G * st.cos01(3.f * phR);
                    }
                    if (f * 5.f < nyq) {
                        oL += odd5G * st.cos01(5.f * phL);
                        oR += odd5G * st.cos01(5.f * phR);
                    }
                }
                if (hasEven && f * 2.f < nyq) {
                    oL += evenGain * st.cos01(2.f * phL);
                    oR += evenGain * st.cos01(2.f * phR + 0.06f * p.shimmerOct);
                }

                float sL = al * oL;
                float sR = ar * oR;

                if (hasUni) {
                    const float bt = slotBassTaper[k];
                    if (bt > 0.02f) {
                        // Full-harmonic 5-voice asymmetric supersaw (>200 Hz) with rock-solid pitch-locked center!
                        const float um = p.unisonMix * curIntensity;
                        const float am = 0.5f * (al + ar) * um * bt * 0.36f;
                        const bool uAdd2 = hasEven && (f * 2.1f < nyq);
                        const bool uAdd3 = hasOdd && (f * 3.1f < nyq);
                        float accL = 0.f, accR = 0.f;
                        for (int uv = 0; uv < 4; ++uv) {
                            float up = uPhase[uv][s] + inc * uRatios[uv];
                            if (up >= 1.f) up -= std::floor(up);
                            uPhase[uv][s] = up;
                            float sv = st.cos01(up);
                            if (uAdd2) sv += evenGain * 0.65f * st.cos01(2.f * up);
                            if (uAdd3) sv += odd3G * 0.65f * st.cos01(3.f * up);
                            accL += uPanL[uv] * sv;
                            accR += uPanR[uv] * sv;
                        }
                        sL = sL * (1.f - 0.24f * um * bt) + am * accL;
                        sR = sR * (1.f - 0.24f * um * bt) + am * accR;
                    }
                }
                if (hasFifth && slotFifthMask[k] > 0.02f && f * 1.5f < nyq) {
                    float fp = fifthPhase[s] + 1.4983071f * inc;
                    if (fp >= 1.f) fp -= std::floor(fp);
                    fifthPhase[s] = fp;
                    const float fg = p.shimmerFifth * curIntensity * slotFifthMask[k] * 0.46f * (0.5f * (al + ar));
                    sL += fg * st.cos01(fp);
                    sR += fg * st.cos01(fp + 0.14f);
                }
                if (hasSub && slotSubMask[k] > 0.02f) {
                    float sp = subPhase[s] + 0.5f * inc;
                    if (sp >= 1.f) sp -= std::floor(sp);
                    subPhase[s] = sp;
                    const float subS = p.subOctave * curIntensity * slotSubMask[k] * 0.5f * (al + ar) * st.cos01(sp);
                    sL += subS; sR += subS;
                }
                yL += sL;
                yR += sR;
            }

            yL += p.transientMix * trL + p.noiseMix * noL;
            yR += p.transientMix * trR + p.noiseMix * noR;

            lfoPhase += lfoInc;
            if (lfoPhase >= 1.f) lfoPhase -= 1.f;
            const float lfo01 = 0.5f * (1.f - st.cos01(lfoPhase));

            stepExtremePostChain(
                p, yL, yR, dryL[i], dryR[i], cur, beatSec, dSamples,
                trEnvMed, lfo01, invSr, kickTrig[i], hasKickPat, kickRelA,
                hpC, driveGain, invTanhDrive, wfLpC, vowelLpC, decimStep, tapeLpC,
                blkDryE, blkWetE);

            // Fast phase-safe crossfade out of dry over first 15% of intensity (no 50/50 comb swirling!)
            const float dryFade = std::clamp(curIntensity * 6.5f, 0.f, 1.f);
            outL[i] = (1.f - dryFade) * dryL[i] + dryFade * yL;
            outR[i] = (1.f - dryFade) * dryR[i] + dryFade * yR;
        }

        // Update pre-gate / pre-duck K-RMS auto-loudness followers smoothly on active audio
        const float blkDryR = std::sqrt(blkDryE / static_cast<float>(2 * blkN) + 1e-12f);
        const float blkWetR = std::sqrt(blkWetE / static_cast<float>(2 * blkN) + 1e-12f);
        if (blkDryR > 0.008f && !p.delayFreeze) {
            autoDryRms += 0.05f * (blkDryR - autoDryRms);
            autoWetRms += 0.05f * (blkWetR - autoWetRms);
        }
    }

    float curX = 0.f, curY = 0.f, curIntensity = 0.f;
    double prevPos = -1.0;
    std::array<float, maxSlots> phase{}, modPhase{}, subPhase{}, fifthPhase{};
    std::array<std::array<float, maxSlots>, 4> uPhase{};
    std::array<float, maxSlots> smAmpL{}, smAmpR{}, prevAL{}, prevAR{}, prevFreq{}, lastFreq{};
    std::array<float, 4> ladderL{}, ladderR{};
    float hpL = 0.f, hpR = 0.f, hsLpL = 0.f, hsLpR = 0.f;
    float wfLoL = 0.f, wfLoR = 0.f, wfHiLpL = 0.f, wfHiLpR = 0.f, decimHoldL = 0.f, decimHoldR = 0.f, decimLpL = 0.f, decimLpR = 0.f;
    float tapeLpL = 0.f, tapeLpR = 0.f, echoLpL = 0.f, echoLpR = 0.f;
    float decimPhase = 0.f, tapeWowPh1 = 0.f, tapeWowPh2 = 0.f;
    float echoSendCur = 1.f, echoFbCur = 0.36f, gateEnv = 1.f;
    float trEnvFast = 0.f, trEnvMed = 0.f, fluxAvg = 0.f, pluckAgeSec = 10.f, meowAgeSec = 10.f, kickEnv = 0.f, lfoPhase = 0.f;
    float dryRms = 0.08f, synRms = 0.08f, autoDryRms = 0.08f, autoWetRms = 0.08f;
    Bark16Bank bark{};
    VowelFormantBank vowelBank{};
    StemMidiSynth midiSynth{};
    StudioHallReverb hall{};
    std::vector<float> delayL, delayR;
    int delayPos = 0;
    std::vector<float> tapeBufL, tapeBufR;
    int tapePos = 0;
};

}  // namespace karaoke_four
