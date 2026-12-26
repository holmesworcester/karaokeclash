// A prepared mono vocal on the same recording clock as library.lyric_position.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
struct SingerClock {
    double start, end, bpm, origin, cycle;
    int loop;
    std::vector<double> bars;
    // Negative counts carry eighth notes. Positive counts preserve old snapshots.
    int subdivisions = 1;
    void grid(const double* times, int count) {
        subdivisions = count < 0 ? 8 : 1;
        bars.clear();
        if (!times || count == 0) return;
        const size_t n = count < 0 ? size_t(-(int64_t(count))) : size_t(count);
        if (n < 2) {
            if (n == 1 && std::isfinite(times[0])) bars.push_back(times[0]);
            return;
        }
        for (size_t i = 0; i < n; ++i) {
            if (!std::isfinite(times[i]) || (i > 0 && times[i] <= times[i - 1]))
                return;
        }
        bars.assign(times, times + n);
    }
    double safeBpm() const { return std::isfinite(bpm) && bpm > 0 ? bpm : 120.; }
    double position(double elapsed) const {
        if (!std::isfinite(elapsed)) return 0.;
        double length = end - start;
        if (!std::isfinite(length) || length <= 0)
            return elapsed;
        return loop ? elapsed - length * std::floor(elapsed / length) : std::clamp(elapsed, 0., length);
    }
    double bar(double t) const {
        if (!std::isfinite(t)) return 0.;
        if (bars.size() < 2)
            return (t - origin) * safeBpm() / 240;
        auto i = std::clamp<long>(std::upper_bound(bars.begin(), bars.end(), t) - bars.begin() - 1, 0,
                                  long(bars.size()) - 2);
        const double span = bars[i + 1] - bars[i];
        if (!(span > 0)) return double(i) / subdivisions;
        return (i + (t - bars[i]) / span) / subdivisions;
    }
    double secondsPerBar(double t) const {
        if (!std::isfinite(t) || bars.size() < 2) return 240 / safeBpm();
        auto i = std::clamp<long>(std::upper_bound(bars.begin(), bars.end(), t) - bars.begin() - 1, 0,
                                  long(bars.size()) - 2);
        const double span = bars[i + 1] - bars[i];
        return span > 0 ? span * subdivisions : 240 / safeBpm();
    }
    double seconds(double bar) const {
        if (!std::isfinite(bar)) return origin;
        if (bars.size() < 2)
            return origin + bar * 240 / safeBpm();
        bar *= subdivisions;
        auto i = std::clamp<long>(long(std::floor(bar)), 0, long(bars.size()) - 2);
        return bars[i] + (bar - i) * (bars[i + 1] - bars[i]);
    }
};
struct TestSinger {
    SingerClock lyrics, backing;
    bool same;
    std::vector<int16_t> pcm;
    double position(double t, const SingerClock &backing, bool same) const {
        if (same) {
            if (!lyrics.loop)
                return backing.start + backing.position(t);
            t = backing.position(t) + backing.start - lyrics.start;
        } else {
            double clock = (backing.loop || backing.bars.size() >= 2) ? backing.start + backing.position(t) : t;
            t = lyrics.seconds(backing.bar(clock));
        }
        if (lyrics.cycle > 0)
            return t - lyrics.cycle * std::floor(t / lyrics.cycle);
        return lyrics.start + lyrics.position(t);
    }
    float sample(double seconds, const SingerClock &clock, bool sameTrack) const {
        double offset = position(seconds, clock, sameTrack) * 48000;
        if (offset < 0 || offset >= pcm.size())
            return 0;
        size_t i = size_t(offset);
        double frac = offset - i;
        return ((1 - frac) * pcm[i] + frac * (i + 1 < pcm.size() ? pcm[i + 1] : 0)) / 32768.;
    }
};
