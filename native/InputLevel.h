#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <utility>
#include "Squeal.h"

// Brings whoever is singing to one level in real time, as people switch mics or change their
// singing stance. It follows the singer only while the mic has words to sing. At any time it turns down a mic
// that is far too loud, and one that squeals.
// To turn a mic up, a sound has to stand out from the room and from the backing that reaches the
// mic out of the speakers, and nobody may be far louder in another mic. The mic somebody sings into
// hears them loudest of the four. Once they stand well out there, that mic tracks stance changes
// and hands over from a loud singer to a much quieter one within a fraction of a second.
class InputLevel {
    // Test vocals arrive at the same level: SUNG_DB in performance_controls.py.
    static constexpr float sungDB = -20, lowest = -12, highest = 48;
    // Updates run every 25 ms (40 Hz) — longer than two vocal cycles, fast enough for real-time tracking.
    static constexpr float rise = .15f;        // Baseline rise per 25 ms (6 dB/s) when a singer is confirmed.
    static constexpr float closing = .11f;     // Proportional rise per 25 ms when this mic clearly owns the voice.
    static constexpr float maxRise = 3.5f;     // Cap per 25 ms step for smooth vocal riding.
    static constexpr float fall = .5f;         // Baseline turn-down per 25 ms (20 dB/s).
    static constexpr float fallClosing = .35f; // Proportional turn-down per 25 ms for sudden loud singers / lean-ins.
    static constexpr float maxFall = 8.f;
    static constexpr float alphaUp = .50f;     // Fast upward level tracking (~40 ms) for lean-in / loud handoff.
    static constexpr float alphaDown = .16f;   // Responsive downward level tracking (~150 ms) for lean-back / soft stance.
    static constexpr float forget = .99985f;   // ~1.5 dB a minute slow decay on loudest.
    static constexpr unsigned quieter = 8;     // 200 ms of confirmed singing before quiet-singer handover.
    static constexpr unsigned confirm = 2;     // 50 ms minimum before moving from a fresh start.
    static constexpr float over = 4.f;         // +6 dB over the room or the backing for a valid singer.
    static constexpr float well = 10.f;        // +10 dB over the room or the backing for undisputed ownership.
    static constexpr float neighbour = 64.f;   // 18 dB louder in another mic. Preamps differ by 14.
    static constexpr float slowly = 1.00577f;  // +1 dB a second upward drift on room and leak floors.
    static constexpr float holdRoom = 1.00144f; // +0.25 dB/s while someone sings loudly over the room.
    static constexpr float ringDecay = .74f;   // Room reverberation decay per 25 ms (0.30 per 100 ms).
    static constexpr float hot = 12.f;         // Between lines: this far over the singing level is a mic set wrong,
    static constexpr unsigned hotFor = 10;     // once it has lasted 250 ms,
    static constexpr float warm = 6.f;         // and it comes down towards here. The next line settles the rest.
    static constexpr float faint = -20.f;      // A squeal this far under the singing level is not worth a cut.
    static constexpr float cut = 3.f;          // Turn a squeal down by this much per 25 ms until it dies away.
    static constexpr float died = .1f;         // 10 dB softer at the mic, before any gain: the mic was hearing itself.
    static constexpr float deepest = 36.f;     // Still there after this much: it is a person, and the gain goes back.
    static constexpr float margin = 3.f;       // The mic then stays this far under the level where it stopped,
    static constexpr float forgive = .00125f;  // and may come up again by 3 dB a minute, as people move about.
    unsigned heard = 0, counted = 0, low = 0, tooHot = 0;
    float sum = 0, own = 0, others = 0, output = 0, loudest = 0;
    float estDB = sungDB, lowDBSum = 0;
    // The quietest it gets here, and the part of the backing that arrives. The gaps between words show both.
    float room = 1, leak = 1, backing = 0;
    std::array<float, 3> outHist{};
    bool sung = true, cutting = false, spared = false;
    float most = highest;                             // The most gain before this mic squeals.
    float before = 0, was = 0, mostWas = 0, rang = 0; // The last frame's power, and how things were before a cut.
    Squeal squeal;
    std::atomic<float> gain{0}, next{NAN};
    std::atomic<bool> line{false};

    static float ratio(float db) { return std::pow(10.f, db / 10); }

    void hear(float now, bool singer, bool mine) {
        const float nowDB = 10.f * std::log10(std::max(now, 1e-12f));
        loudest = std::max(loudest * forget, now);
        if (now < .01f * loudest) {
            if (!mine) {
                low = 0;
                lowDBSum = 0;
                return;
            }
            lowDBSum += nowDB;
            if (++low < quieter) return;
            // Confirmed much quieter singer on this mic: hand over immediately.
            estDB = lowDBSum / low;
            loudest = ratio(estDB);
            heard = confirm;
            low = 0;
            lowDBSum = 0;
        } else {
            if (now > .015f * loudest) {
                low = 0;
                lowDBSum = 0;
            }
            const float current = gain.load(std::memory_order_relaxed);
            if (!singer && nowDB + current < sungDB) return; // Too quiet to be sure who it was.
            if (heard == 0) {
                estDB = nowDB;
            } else {
                const float alpha = nowDB > estDB ? alphaUp : alphaDown;
                estDB += alpha * (nowDB - estDB);
            }
            if (mine) loudest = std::max(now, std::max(ratio(estDB), loudest * .985f));
            if (heard < confirm) {
                ++heard;
                return;
            }
        }
        const float current = gain.load(std::memory_order_relaxed);
        const float wanted = std::clamp(sungDB - estDB, lowest, most);
        const float missing = wanted - current;
        if (missing > 0) {
            if (!singer) return; // Uncertain source may only turn a mic down, never up.
            const float up = mine ? std::min(maxRise, std::max(rise, closing * missing)) : rise;
            gain.store(current + std::min(missing, up), std::memory_order_relaxed);
        } else if (missing < 0) {
            const float down = std::min(maxFall, std::max(fall, fallClosing * (-missing)));
            gain.store(current - std::min(-missing, down), std::memory_order_relaxed);
        }
    }

    // Nobody has words here, so nobody is followed, but the mic is open all the same.
    void rest(float now) {
        const float nowDB = 10.f * std::log10(std::max(now, 1e-12f)), current = gain.load(std::memory_order_relaxed);
        tooHot = nowDB + current > sungDB + hot ? tooHot + 1 : 0;
        if (tooHot < hotFor) return;
        const float over = nowDB + current - (sungDB + warm);
        gain.store(std::max(lowest, current - std::min(maxFall, std::max(fall, fallClosing * over))),
                   std::memory_order_relaxed);
        estDB = nowDB;
    }

    // Turn a mic that seems to squeal down, and watch what its own input does.
    void quell(bool squeals) {
        const float current = gain.load(std::memory_order_relaxed);
        most = std::min(highest, most + forgive);
        float next = std::min(current, most);
        if (cutting) {
            if (own < died * rang) {
                next = most = std::max(lowest, current - margin);
                cutting = false;
            } else if (was - current >= deepest || current <= lowest) {
                next = was, most = mostWas;
                cutting = false, spared = true;
            } else if (own > .8f * before) { // Already dying away needs no further cut.
                next = std::max(lowest, current - cut);
            }
        } else if (squeals && !spared) {
            cutting = true;
            was = current, mostWas = most, rang = own;
            next = std::max(lowest, current - cut);
        } else if (!squeals) {
            spared = false;
        }
        if (next != current) gain.store(next, std::memory_order_relaxed);
        before = own;
    }

    void fresh() {
        loudest = ratio(estDB);
        heard = low = tooHot = 0;
        lowDBSum = 0;
        most = highest;
        cutting = spared = false;
    }

public:
    // The desk starts each mic where its last singer left it.
    void start(float db) { next.store(std::clamp(db, lowest, highest)); }
    float db() const {
        const float db = next.load();
        return std::isnan(db) ? gain.load() : db;
    }
    // Whether this mic has words to sing right now.
    void follow(bool on) { line.store(on); }

    // Called on the audio thread when switching auto-level back on, starting cleanly from `db`.
    void resetFrom(float db) {
        const float clamped = std::clamp(db, lowest, highest);
        gain.store(clamped, std::memory_order_relaxed);
        estDB = sungDB - clamped;
        fresh();
    }

    // Called by the audio thread before each block.
    void begin() {
        const float db = next.exchange(NAN);
        if (std::isnan(db)) return;
        gain.store(db);
        estDB = sungDB - db;
        fresh();
    }

    // One sample, before and after the gate, beside the power in the loudest other mic and in the backing.
    // `rival` is the most any other mic sends to the speakers, next to this one's `sends` per unit of power here:
    // everyone hears a squeal, and only the mic that feeds it is turned down.
    // Room noise and speaker leak keep learning even while `track` is false, so switching auto-level on
    // mid-song locks onto the singer immediately.
    void add(float raw, float sample, float other, float played, unsigned step, bool track, float rate,
             float sends, float rival) {
        squeal.add(raw);
        own += raw * raw;
        sum += sample * sample;
        others += other;
        output += played;
        sung &= line.load(std::memory_order_relaxed);
        if (++counted < step) return;
        own /= counted;
        others /= counted;
        output /= counted;
        // Sound takes a moment to cross the room, so only a steady backing shows how much arrives.
        const float steady = std::min({output, outHist[0], outHist[1], outHist[2]});
        const float prevOutput = outHist[0];
        outHist[2] = outHist[1];
        outHist[1] = outHist[0];
        outHist[0] = output;
        if (steady > 1e-6f) leak = std::max(1e-9f, std::min(leak * slowly, own / steady));
        // Hold the previous 25 ms backing power un-decayed to cover acoustic transit delay, then ring out.
        backing = std::max({output, prevOutput, backing * ringDecay});
        room = std::max(1e-9f, std::min(room * (own > over * room ? holdRoom : slowly), own));
        const float floor = std::max(room, leak * backing);
        // With no words on the screen, a second of even sound is suspect too.
        bool squeals = squeal.ringing(rate);
        if (sung) squeal.rest();
        else squeals |= squeal.droning(10.f * std::log10(std::max(own, 1e-12f)));
        if (track) {
            // Nothing at all comes through a shut gate.
            if (sum > 0 && !cutting) {
                if (sung)
                    hear(sum / counted, own > over * floor && own * neighbour > others, own > well * floor && own > others);
                else
                    rest(sum / counted);
            }
            const float loud = own * ratio(gain.load(std::memory_order_relaxed));
            quell(squeals && sum > 0 && own > well * floor && loud > ratio(sungDB + faint) && 2 * own * sends >= rival);
        }
        own = sum = others = output = 0;
        counted = 0;
        sung = true;
    }
};
