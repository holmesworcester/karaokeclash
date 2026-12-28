#pragma once
#include "LiveDynamics.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>

// A talk box after the robot that opens "Stronger". The singer gives the shape of the mouth and the
// consonants. The note, the level and the tone are the robot's own. It uses only sound that has
// already come in: a new shape every 128 samples, 10 to 20 ms behind the singer.
struct TalkBoxDials {
    float dipDB = 25;       // how far the robot drops before a consonant
    float gapDB = -6;       // where it waits while the singer's mouth is shut
    float holdMs = 350;     // and for how long, before it takes that for the end of the line
    float hissDB = 0;       // s, t, k and breath
    float brightDB = 0;     // above 2 kHz
    float smooth = 1;       // 1: overtones out of step like the record's. 0: a plain buzz
    float wide = 1;         // the two retuned copies
    float scoop = 0;        // a word starts this many semitones off its note and slides to it
};

class TalkBox {
public:
    static constexpr unsigned hop = 128, bands = 31;
    // Up to four notes, the melody first. None is a rest, and a short one is the dip before a consonant.
    struct Notes {
        std::array<float, 4> key{};
        unsigned count = 0;
        bool silent = false; // A real rest. Talking between lines makes no sound at all.
    };
private:
    static constexpr unsigned size = 2048, half = size / 2, order = 60, hissOrder = 24, links = 80, line = 4096;
    using Complex = std::complex<float>;
    static constexpr double pi = 3.141592653589793;

    struct Biquad {
        float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, x = 0, y = 0;
        // Butterworth sections. high: takes the lows away.
        void set(double hz, double rate, bool high, double q = .70710678) {
            const double w = 2 * pi * std::min(hz, .45 * rate) / rate, c = std::cos(w), s = std::sin(w) / (2 * q), a = 1 + s;
            b0 = b2 = float((high ? 1 + c : 1 - c) / 2 / a);
            b1 = high ? -2 * b0 : 2 * b0;
            a1 = float(-2 * c / a);
            a2 = float((1 - s) / a);
        }
        float next(float v) {
            const float out = b0 * v + x;
            x = b1 * v - a1 * out + y;
            y = b2 * v - a2 * out;
            return out;
        }
        void clear() { x = y = 0; }
    };
    struct Follower {
        float value = 1e-10f, up = 0, down = 0;
        void set(double upMs, double downMs, double rate) {
            up = float(-std::expm1(-1000 / (upMs * rate)));
            down = float(-std::expm1(-1000 / (downMs * rate)));
        }
        float next(float v) { return value += (v > value ? up : down) * (v - value); }
    };
    // An all-pole filter as a lattice. It stays stable while its shape glides to the next one.
    template <unsigned N> struct Mouth {
        std::array<float, N> now{}, step{};
        std::array<float, N + 1> memory{};
        float gain = 0, gainStep = 0;
        void glide(const std::array<float, N> &k, float g) {
            for (unsigned i = 0; i < N; ++i) step[i] = (k[i] - now[i]) / hop;
            gainStep = (g - gain) / hop;
        }
        float next(float x) {
            gain += gainStep;
            float f = x * gain;
            for (unsigned i = 0; i < N; ++i) now[i] += step[i];
            for (unsigned i = N; i-- > 0;) {
                f -= now[i] * memory[i];
                memory[i + 1] = memory[i] + now[i] * f;
            }
            return memory[0] = std::abs(f) < 1e-20f ? 0.f : f;
        }
        void hold() { step.fill(0); gainStep = 0; }
        void clear() { memory.fill(0); now.fill(0); hold(); gain = 0; }
    };

    static constexpr unsigned block = 256;
    std::array<float, block> levelled{};
    double rate = 48000;
    std::array<Complex, half> work{};
    std::array<Complex, half + 1> spectrum{};
    std::array<float, size> signal{};
    std::array<Complex, half> twiddle{};
    std::array<unsigned, half> reversed{};
    std::array<float, size> window{}, heard{};
    std::array<float, half + 1> power{}, raw{}, shape{}, hissShape{}, toned{}, perHz{}, voiceGain{}, breathGain{};
    std::array<float, half + 1> bandAt{};           // where each bin sits among the bands
    std::array<unsigned, bands + 1> edge{};
    std::array<float, bands> learned{};             // this singer's average mouth
    unsigned length = 900, at = 0, filled = 0, low = 0, murmur = 0, body = 0, lowTop = 0, midTop = 0;
    float previous = 0;

    LiveDynamics leveller;
    DynamicsControls level;
    Biquad bodyHigh, bodyLow, hissHigh, sHigh, sLow, vHigh, vLow, outHigh, outLow, noiseHigh;
    Follower s, v, bodyPower, hissPower;
    float top = -60, most = 0, dip = 0, rel = 0, hissLevel = 0, hissWant = 0, loudestHiss = -8;
    unsigned rest = 0;
    unsigned sung = 0, pause = 0, toneAge = 0;
    bool speaking = false, everSang = false, rested = true, open = false;
    float nearest = -90, shyDB = 0;
    Mouth<order> mouth;
    Mouth<hissOrder> lips;
    float robotGain = 0, robotStep = 0, hissGain = 0, hissStep = 0;

    struct Reed {
        double phase = 0;
        float hz = 0, note = 0, from = 0, to = 0, moved = 1;
        bool slow = false;
    };
    std::array<Reed, 4> reeds;
    unsigned sounding = 0;
    float lastNoise = 0;
    std::array<float, links> cosine{}, stretch{}, k1{}, c1{}, k2{}, c2{}, z1{}, z2{};
    float chainHz = 0;
    unsigned chainCount = 0;
    unsigned seed = 1;
    std::array<float, line> copies{};
    unsigned head = 0;
    // Each copy slides through its delays and jumps back, as the record's detuner does.
    struct Copy {
        float from, to, delay, old = 0, fade = 1, shelf = 0, air = 0;
    };
    std::array<Copy, 2> copy{{{13.4f, 3.6f, 13.4f}, {18.5f, 29.4f, 18.5f}}};

    float random() {
        // Two uniforms are close enough to a bell curve under this much filtering.
        auto next = [&] { seed = seed * 1664525u + 1013904223u; return float(seed >> 8) * (1.f / 16777216.f); };
        return (next() + next() + next() - 1.5f) * 2.f;
    }
    static float db(float power) { return 10 * std::log10(power + 1e-10f); }
    static float amp(float db) { return std::pow(10.f, db / 20); }

    // The spectrum of size real samples in signal, for bins 0 to count, through a transform of half the size.
    void transform(unsigned count) {
        for (unsigned i = 0; i < half; ++i) work[reversed[i]] = {signal[2 * i], signal[2 * i + 1]};
        for (unsigned span = 1; span < half; span *= 2) {
            const unsigned stride = half / span;
            for (unsigned i = 0; i < half; i += 2 * span)
                for (unsigned j = 0; j < span; ++j) {
                    const Complex w = twiddle[j * stride], a = work[i + j], q = work[i + j + span];
                    const Complex b(w.real() * q.real() - w.imag() * q.imag(), w.real() * q.imag() + w.imag() * q.real());
                    work[i + j] = a + b;
                    work[i + j + span] = a - b;
                }
        }
        for (unsigned k = 0; k <= count; ++k) {
            const Complex a = work[k % half], b = std::conj(work[(half - k) % half]);
            const Complex even = .5f * (a + b), odd = .5f * (a - b);
            const Complex w = k < half ? twiddle[k] : Complex(-1, 0);
            const Complex turned(w.real() * odd.real() - w.imag() * odd.imag(), w.real() * odd.imag() + w.imag() * odd.real());
            spectrum[k] = {even.real() + turned.imag(), even.imag() - turned.real()};
        }
    }

    // The all-pole filter whose curve follows a power spectrum.
    template <unsigned N> double solve(const std::array<float, half + 1> &power, std::array<float, N> &k,
                                       std::array<double, N + 1> &a) {
        for (unsigned i = 0; i <= half; ++i) signal[i] = power[i];
        for (unsigned i = 1; i < half; ++i) signal[size - i] = power[i];
        transform(N);
        std::array<double, N + 1> r;
        for (unsigned i = 0; i <= N; ++i) {
            const double w = 2 * pi * 20 / rate * i;
            r[i] = spectrum[i].real() * std::exp(-.5 * w * w);
        }
        r[0] = r[0] * 1.001 + 1e-12;
        a.fill(0);
        a[0] = 1;
        double left = r[0];
        for (unsigned i = 1; i <= N; ++i) {
            double sum = 0;
            for (unsigned j = 0; j < i; ++j) sum += a[j] * r[i - j];
            const double c = std::clamp(-sum / left, -.9995, .9995);
            k[i - 1] = float(c);
            for (unsigned j = 1; j <= i / 2; ++j) {
                const double x = a[j], y = a[i - j];
                a[j] = x + c * y;
                a[i - j] = y + c * x;
            }
            a[i] = c;
            left *= 1 - c * c;
        }
        return left / r[0];
    }

    // Decibels at each band as a gain for every bin.
    void spread(const std::array<float, bands> &db, std::array<float, half + 1> &gain) const {
        for (unsigned i = 0; i <= half; ++i) {
            const unsigned b = std::min(unsigned(bandAt[i]), bands - 2);
            gain[i] = std::exp2((db[b] + (bandAt[i] - b) * (db[b + 1] - db[b])) * .33219281f);
        }
    }
    void retone(const TalkBoxDials &dials) {
        std::array<float, bands> tone;
        for (unsigned b = 0; b < bands; ++b) {
            const float own = std::clamp(10 * std::log10((learned[b] + 1e-12f) / (usual[b] + 1e-12f)), -12.f, 12.f);
            tone[b] = voiceTone[b] - own + (centre(b) > 2000 ? dials.brightDB : 0.f);
        }
        spread(tone, voiceGain);
        spread(hissTone, breathGain);
    }

    void listen(float roomDB) {
        // The mouth's shape over the last 19 ms, the newest 5 ms fading in.
        signal.fill(0);
        for (unsigned i = 0; i < length; ++i) signal[i] = heard[(at + size - length + i) % size] * window[i];
        transform(half);
        for (unsigned i = 0; i <= half; ++i) power[i] = std::norm(spectrum[i]);
        const float shift = 1 / 1.035f; // a slightly smaller mouth
        for (unsigned i = 0; i <= half; ++i) {
            const float x = i * shift;
            const unsigned j = std::min(unsigned(x), half - 1);
            const float f = x - j;
            raw[i] = (1 - f) * power[j] + f * power[j + 1];
        }
        // Rumble and hum under the voice must not take the level away from the overtones.
        const float under = .5f * (raw[low] + raw[low + 1]);
        for (unsigned i = 0; i < low; ++i) raw[i] = under;
        float loud = 0;
        for (unsigned i = murmur; i < body; ++i) loud = std::max(loud, raw[i]);
        for (unsigned i = 0; i < murmur; ++i) raw[i] = std::min(raw[i], .5f * loud);
        float sum = 1e-12f;
        for (float p : raw) sum += p;
        for (float &p : raw) p *= 1e4f / sum;

        const float now = db(bodyPower.value);
        const float seconds = float(hop / rate);
        top += (now > top ? -std::expm1(-seconds / .004f) : -std::expm1(-seconds / .30f)) * (now - top);
        const bool noisy = most > .35f;
        // Before the lift. A clear voice opens the robot and a quieter one keeps it open, so the others in the
        // speakers don't. Near the room's own level it speaks softly.
        const float own = now - 2 * db(leveller.singerGain());
        nearest += (own > nearest ? 1.f : -std::expm1(-seconds / .3f)) * (own - nearest);
        const bool vowel = now > top - 20 && own > std::max(-75.f, roomDB + (open ? stayDB : openDB)) && !noisy;
        shyDB = -std::clamp((roomDB + softDB - nearest) * 1.5f, 0.f, 15.f);
        sung = vowel ? sung + 1 : 0;
        speaking = vowel || noisy;
        pause = speaking ? 0 : pause + 1;
        if (vowel) {
            open = everSang = true;
            // A raspy voice makes every shape a little different, and without this the robot turns rough.
            const float keep = std::exp(-seconds / .013f) * (sung * hop < 4 * 256 ? .4f : 1.f);
            for (unsigned i = 0; i <= half; ++i) shape[i] = keep * shape[i] + (1 - keep) * raw[i];
            if (sung > 4) {
                const float step = -std::expm1(-seconds / 3.f);
                for (unsigned b = 0; b < bands; ++b) learned[b] += step * (average(raw, b) - learned[b]);
            }
        }
        rel += .36f * ((vowel ? std::clamp(now - top, -12.f, 6.f) : 0.f) - rel);
    }
    float average(const std::array<float, half + 1> &p, unsigned b) const {
        float sum = 0;
        for (unsigned i = edge[b]; i < edge[b + 1]; ++i) sum += p[i];
        return sum / (edge[b + 1] - edge[b]);
    }

    void speak(const TalkBoxDials &dials, bool scored, bool silent) {
        const float seconds = float(hop / rate);
        if (toneAge++ % 16 == 0) retone(dials);
        // What the buzz will make of this shape, low, middle and top.
        std::array<float, 3> share{1e-12f, 1e-12f, 1e-12f};
        for (unsigned i = 0; i <= half; ++i) {
            toned[i] = shape[i] * voiceGain[i];
            share[i < lowTop ? 0 : i < midTop ? 1 : 2] += toned[i] * perHz[i];
        }
        const float all = share[0] + share[1] + share[2];
        const float lowGain = std::clamp(std::pow(.80f / (share[0] / all), .7f), .06f, 25.f);
        const float topGain = std::clamp(std::pow(topShare / (share[2] / all), .75f), .06f, 25.f);
        for (unsigned i = 0; i < lowTop; ++i) toned[i] *= lowGain;
        for (unsigned i = midTop; i <= half; ++i) toned[i] *= topGain;

        std::array<float, order> k;
        std::array<double, order + 1> a;
        solve<order>(toned, k, a);
        // Its loudness on this note, overtone by overtone.
        double loudness = 1e-12;
        for (unsigned v = 0; v < sounding; ++v) {
            const double hz = reeds[v].hz;
            for (unsigned n = 1; n * hz < 8000; ++n) {
                const double w = 2 * pi * n * hz / rate, c = 2 * std::cos(w);
                double b1 = 0, b2 = 0;
                for (unsigned i = order + 1; i-- > 1;) { const double b0 = a[i] + c * b1 - b2; b2 = b1; b1 = b0; }
                const double re = a[0] + b1 * std::cos(w) - b2, im = b1 * std::sin(w);
                const double f = n * hz / lowCut, cut = f * f * f * f / (1 + f * f * f * f);
                loudness += cut / (n * n) / (re * re + im * im);
            }
        }
        mouth.glide(k, sounding ? float(1 / std::sqrt(loudness * 2 / (pi * pi))) : 0.f);

        // s, t and k: as loud as this singer's are against their vowels.
        if (most > .35f) {
            const float mix = .5f * hop / 256;
            for (unsigned i = 0; i <= half; ++i) hissShape[i] += mix * (raw[i] - hissShape[i]);
            const float over = std::clamp(db(hissPower.value) - top, -30.f, 20.f);
            loudestHiss += (over > loudestHiss ? .05f : .0005f) * (over - loudestHiss);
            hissWant = amp(hissSpread * (over - loudestHiss));
        } else hissWant = 0;

        // Between syllables the robot drops for a moment, then waits on the vowel.
        const float paused = pause * seconds * 1000;
        // The note makes way for a consonant, more for a loud s than a soft t, as on the record. Without this it
        // buzzes on underneath and blurs the word.
        float want = -std::clamp(duckDB + duckSlope * 20 * std::log10(hissWant + 1e-4f), 0.f, duckDB);
        if (pause) want = paused <= 8 ? 0.f : paused <= dials.holdMs ? dials.gapDB : -90.f;
        if (paused > dials.holdMs) open = false;
        rest = scored ? 0 : rest + 1;
        if (rest) want = rest * seconds < .08f ? std::min(want, -dials.dipDB) : -90.f;
        if (!everSang) want = -90;
        const float speed = want < dip ? dials.dipDB * seconds / .007f : (want == 0 && dip < -40 ? 90.f : dials.dipDB) * seconds / .009f;
        dip = want < dip ? std::max(want, dip - speed) : std::min(want, dip + speed);
        const float goal = dip <= -89 ? 0.f : voiceLevel * amp(dip + .15f * rel + shyDB);
        robotStep = (goal - robotGain) / hop;

        if (silent) hissWant = 0;
        hissLevel += -std::expm1(-seconds / (hissWant > hissLevel ? hissInMs * .001f : .010f)) * (std::min(hissWant, 1.3f) - hissLevel);
        if (hissWant > 0) {
            for (unsigned i = 0; i <= half; ++i) toned[i] = hissShape[i] * breathGain[i];
            std::array<float, hissOrder> hk;
            std::array<double, hissOrder + 1> ha;
            const float g = float(std::sqrt(solve<hissOrder>(toned, hk, ha)));
            lips.glide(hk, g);
        } else lips.hold();
        hissStep = (hissLevel * hissVolume * amp(dials.hissDB) - hissGain) / hop;
        most = 0;
    }

    // Small steps slide, as they do on the record. Leaps don't.
    void tune(const Notes &notes, float scoop) {
        const bool fresh = rested;
        rested = !notes.count;
        if (rested) return; // Rests keep the note, so a dip has no pitch of its own.
        for (unsigned v = 0; v < notes.count; ++v) {
            auto &r = reeds[v];
            if (fresh || v >= sounding) {
                r.to = notes.key[v];
                r.from = r.note = r.to + (v ? 0 : scoop);
                r.moved = v || !scoop ? 1 : -.7f; // It waits 40 ms, then slides.
                r.slow = true;
            } else if (notes.key[v] != r.to) {
                r.from = r.note;
                r.to = notes.key[v];
                r.moved = 0;
                r.slow = v == 0 && std::abs(r.to - r.from) < 2.5f;
            }
        }
        sounding = notes.count;
    }
    void slide(unsigned samples) {
        for (unsigned v = 0; v < sounding; ++v) {
            auto &r = reeds[v];
            r.moved = std::min(1.f, r.moved + samples / float((r.slow ? .055 : .012) * rate));
            const float x = std::max(0.f, r.moved);
            r.note = r.from + (r.to - r.from) * x * x * (3 - 2 * x);
            r.hz = 440 * std::exp2((r.note + .08f - 69) / 12);
        }
    }
    float buzz() {
        double sum = 0;
        for (unsigned v = 0; v < sounding; ++v) {
            auto &r = reeds[v];
            const double d = r.hz / rate;
            r.phase += d;
            if (r.phase >= 1) r.phase -= 1;
            double blep = 0;
            if (r.phase < d) { const double t = r.phase / d; blep = t + t - t * t - 1; }
            else if (r.phase > 1 - d) { const double t = (r.phase - 1) / d; blep = t * t + t + t + 1; }
            sum += 2 * r.phase - 1 - blep;
        }
        return float(sum);
    }
    // Eighty allpass filters hold every upper overtone back by a different few ms, much more on low notes,
    // whose pulses are further apart. Each is a pair of rotations, which can't add energy while the note moves,
    // so a leap down two octaves doesn't pop.
    // It is what makes the record smooth where a plain buzz crackles.
    float scatter(float x, float amount) {
        if (chainCount == 0) {
            chainCount = 32;
            const float hz = std::max(reeds[0].hz, 25.f);
            chainHz = chainHz > 0 ? chainHz + .038f * (hz - chainHz) : hz;
            const float ms = 7.f * std::max(.05f, amount) * std::pow(150 / chainHz, 1.2f);
            for (unsigned i = 0; i < links; ++i) {
                const float k = std::max(1.05f, float(ms * .001 * rate) * stretch[i]), r = (k - 1) / (k + 1);
                k2[i] = r * r;
                k1[i] = -2 * r * cosine[i] / (1 + k2[i]);
                c1[i] = std::sqrt(1 - k1[i] * k1[i]);
                c2[i] = std::sqrt(1 - k2[i] * k2[i]);
            }
        }
        --chainCount;
        for (unsigned i = 0; i < links; ++i) {
            const float y = k2[i] * x + c2[i] * z1[i], f = c2[i] * x - k2[i] * z1[i];
            z1[i] = k1[i] * f + c1[i] * z2[i];
            z2[i] = c1[i] * f - k1[i] * z2[i];
            x = y;
        }
        return x;
    }
    float tap(float ms) const {
        const float d = std::clamp(float(ms * .001 * rate), 2.f, float(line - 4));
        const unsigned whole = unsigned(d);
        const float f = d - whole;
        auto at = [&](unsigned back) { return copies[(head + line - back) % line]; };
        const float a = at(whole - 1), b = at(whole), c = at(whole + 1), e = at(whole + 2);
        return b + .5f * f * (c - a + f * (2 * a - 5 * b + 4 * c - e + f * (3 * (b - c) + e - a)));
    }
    float retuned(Copy &c) {
        const float drift = float(3.47 / rate), direction = c.to < c.from ? -1.f : 1.f;
        c.delay += direction * drift;
        c.old += direction * drift;
        if ((c.to - c.delay) * direction <= 0) { c.old = c.delay; c.delay = c.from; c.fade = 0; }
        c.fade = std::min(1.f, c.fade + float(1 / (.015 * rate)));
        float x = tap(c.delay) * std::sin(c.fade * float(pi / 2));
        if (c.fade < 1) x += tap(c.old) * std::cos(c.fade * float(pi / 2));
        c.shelf += shelfStep * (x - c.shelf);
        c.air += airStep * (x - c.air);
        return .66f * x - .16f * c.shelf + airy * (x - c.air); // Wider at the top, as the record is.
    }
    float shelfStep = .1f, airStep = .5f, murk = 0, murkStep = .02f;

public:
    // Fitted to the opening of "Stronger", where the record's robot is alone, with two very different singers.
    std::array<float, bands> usual{
        92.6459f, 92.6459f, 92.6459f, 92.6459f, 92.6459f, 91.0939f, 74.8294f, 78.6579f,
        85.9877f, 139.5519f, 115.2121f, 109.0029f, 80.7105f, 44.9950f, 25.1468f, 22.2987f,
        22.3865f, 29.5366f, 17.3511f, 12.1616f, 13.3004f, 6.9200f, 10.8305f, 5.9165f,
        3.4282f, 5.0312f, 8.9062f, 7.6674f, 3.3596f, 3.5384f, 3.2346f}; // An average mouth, times 10000.
    std::array<float, bands> voiceTone{
        -40.00f, -39.74f, -35.37f, -28.59f, -19.88f, -11.96f, -4.36f, -5.59f,
        -5.91f, -6.14f, -7.10f, -1.49f, -3.83f, -0.69f, -4.12f, 0.29f,
        -0.21f, 1.43f, 4.95f, 11.07f, 15.73f, 8.97f, -8.07f, -20.43f,
        -20.04f, -22.05f, -30.98f, -21.39f, -28.77f, -29.25f, -17.20f};
    std::array<float, bands> hissTone{
        0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f,
        0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 0.00f, 1.20f, 24.68f,
        24.15f, 13.69f, 15.15f, 19.30f, 22.11f, 12.61f, -0.52f, -6.96f,
        -8.34f, -11.37f, -9.48f, -2.07f, 1.38f, 2.27f, 0.38f};
    float voiceLevel = 0.1107f * .2114f, hissVolume = 0.0679f * .2114f, topShare = 0.0207f, duckDB = 16, duckSlope = .6f, openDB = 3, stayDB = -6, softDB = 6, hissFrom = 4500, lowCut = 200, hissSpread = .8f, hissInMs = 15, airy = .3f, airLow = .82f, airTop = .065f;

    static float centre(unsigned b) { return 98.f * std::pow(12906.f / 98.f, float(b) / (bands - 1)); }
    const std::array<float, bands> &singer() const { return learned; }

    void prepare(double sampleRate) {
        rate = sampleRate;
        length = std::min(size, unsigned(900 * rate / 48000));
        const unsigned rise = length * 3 / 4, fall = length - rise;
        for (unsigned i = 0; i < length; ++i) {
            const double x = i < rise ? .5 * i / rise : .5 + .5 * (i - rise) / fall;
            window[i] = float(.5 - .5 * std::cos(2 * pi * x));
        }
        for (unsigned i = 0; i < half; ++i) twiddle[i] = Complex(float(std::cos(2 * pi * i / size)), float(-std::sin(2 * pi * i / size)));
        for (unsigned i = 0, j = 0; i < half; ++i) {
            reversed[i] = j;
            unsigned bit = half / 2;
            for (; j & bit; bit /= 2) j ^= bit;
            j ^= bit;
        }
        const double step = rate / size;
        auto bin = [&](double f) { return std::min(half, unsigned(std::ceil(f / step))); };
        low = bin(190);
        murmur = bin(280);
        body = bin(800);
        lowTop = bin(1400);
        midTop = bin(3500);
        for (unsigned i = 0; i <= half; ++i) {
            const double f = std::max(step, i * step);
            bandAt[i] = float(std::clamp(std::log(f / 98) / std::log(12906. / 98) * (bands - 1), 0., bands - 1.));
            perHz[i] = float(f < 60 || f > 8500 ? 0 : 1e4 / (f * f));
        }
        const double ratio = std::pow(12906. / 98, .5 / (bands - 1));
        for (unsigned b = 0; b < bands; ++b) edge[b] = std::max(b ? edge[b - 1] + 1 : 1u, bin(centre(b) / ratio));
        edge[bands] = std::max(edge[bands - 1] + 1, bin(centre(bands - 1) * ratio));

        level.thresholdDB = -24;
        level.ratio = 20;
        level.maxLiftDB = 18;
        level.attackMs = 4;
        level.releaseMs = 180;
        bodyHigh.set(150, rate, true);
        bodyLow.set(3500, rate, false);
        hissHigh.set(hissFrom, rate, true);
        sHigh.set(2500, rate, true);
        sLow.set(12000, rate, false);
        vHigh.set(120, rate, true);
        vLow.set(1000, rate, false);
        outHigh.set(lowCut, rate, true);
        outLow.set(8500, rate, false, 1);
        noiseHigh.set(1000, rate, true);
        s.set(1, 8, rate);
        v.set(1, 8, rate);
        bodyPower.set(5, 5, rate);
        hissPower.set(3, 3, rate);
        shelfStep = float(-std::expm1(-2 * pi * 1100 / rate));
        airStep = float(-std::expm1(-2 * pi * 5000 / rate));
        murkStep = float(-std::expm1(-2 * pi * 200 / rate));
        // Fixed, so every take and every test sounds the same.
        unsigned draw = 5;
        auto uniform = [&] { draw = draw * 1664525u + 1013904223u; return (draw >> 8) / 16777216.; };
        for (unsigned i = 0; i < links; ++i) {
            cosine[i] = float(std::cos(2 * pi * 800 * std::pow(9000. / 800, (i + .1 + .8 * uniform()) / links) / rate));
            stretch[i] = float(.6 + .8 * uniform());
        }
        learned = usual;
        reset();
    }

    // Each mic works its shapes out at a different moment, so four never land in one callback.
    void reset(unsigned lane = 0) {
        leveller.prepare(float(rate));
        for (auto *f : {&bodyHigh, &bodyLow, &hissHigh, &sHigh, &sLow, &vHigh, &vLow, &outHigh, &outLow, &noiseHigh}) f->clear();
        for (auto *f : {&s, &v, &bodyPower, &hissPower}) f->value = 1e-10f;
        heard.fill(0);
        copies.fill(0);
        z1.fill(0);
        z2.fill(0);
        chainHz = 0;
        mouth.clear();
        lips.clear();
        shape.fill(1e4f / half);
        hissShape.fill(1e4f / half);
        for (auto &c : copy) { c.delay = c.from; c.fade = 1; c.shelf = c.air = 0; }
        top = -60;
        dip = -90;
        rel = robotGain = robotStep = hissGain = hissStep = hissLevel = most = previous = 0;
        reeds = {};
        sounding = 0;
        murk = lastNoise = 0;
        at = sung = pause = rest = head = chainCount = toneAge = 0;
        filled = lane * hop / 4 % hop;
        seed = 1;
        speaking = everSang = open = false;
        rested = true;
        nearest = -90;
    }

    // One stretch of the mic on the same notes.
    void process(const float *mic, float *mid, float *side, unsigned n, const Notes &notes, const TalkBoxDials &dials, float roomDB = -60) {
        level.floorDB = roomDB - 12; // The quiet end of a singer's words is lifted too.
        tune(notes, dials.scoop);
        for (unsigned i = 0; i < n; ++i) {
            if (i % block == 0) {
                const unsigned count = std::min(block, n - i);
                std::copy_n(mic + i, count, levelled.begin());
                leveller.processSinger(levelled.data(), count, level);
            }
            const float x = levelled[i % block];
            heard[at] = x - .97f * previous;
            previous = x;
            at = (at + 1) % size;
            const float b = bodyLow.next(bodyHigh.next(x)), h = hissHigh.next(x);
            bodyPower.next(b * b);
            hissPower.next(h * h);
            const float hi = sLow.next(sHigh.next(x)), lo = vLow.next(vHigh.next(x));
            s.next(hi * hi);
            v.next(lo * lo);
            if (filled % 8 == 7) {
                const float hiDB = db(s.value), loDB = db(v.value);
                most = std::max(most, std::clamp((hiDB - loDB + 4) / 6, 0.f, 1.f) * std::clamp((hiDB + 47) / 8, 0.f, 1.f));
            }

            if (filled % 8 == 0) slide(8);
            if (++filled == hop) {
                filled = 0;
                listen(roomDB);
                speak(dials, notes.count > 0, notes.silent);
            }
            const float noise = random();
            // Breath between the overtones, as on the record. It is much of what makes that robot sound spacious.
            // It comes in puffs, one a cycle: a steady hiss would sit on top of the voice instead of in it.
            murk += murkStep * (noise - murk);
            const float tone = buzz(), open = .5f + .5f * std::cos(float(2 * pi * reeds[0].phase));
            const float breathing = open * open * (airLow * murk + airTop * (noise - .9f * lastNoise));
            const float carrier = scatter(tone + breathing, dials.smooth);
            lastNoise = noise;
            robotGain += robotStep;
            hissGain += hissStep;
            const float voice = outLow.next(outHigh.next(mouth.next(carrier))) * robotGain;
            const float breath = noiseHigh.next(lips.next(random())) * hissGain;
            const float dry = voice + breath;
            head = (head + 1) % line;
            copies[head] = dry;
            const float left = retuned(copy[0]) * dials.wide, right = retuned(copy[1]) * dials.wide;
            mid[i] = dry + .5f * (left + right);
            side[i] = .5f * (right - left);
        }
    }
};
