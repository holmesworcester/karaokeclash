#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

// The recorded singer's measured pitch in fractional MIDI notes, every 10 ms of the
// recording clock. NaN where nobody sings.
class LeadPitch {
    std::vector<float> notes;
public:
    static constexpr double perSecond = 100;
    void set(const float *values, int count) {
        notes.assign(values, values + (values ? std::max(0, count) : 0));
    }
    bool empty() const { return notes.empty(); }
    float at(double seconds) const {
        const double place = seconds * perSecond;
        if (!(place >= 0) || place >= double(notes.size())) return NAN;
        const size_t i = size_t(place);
        const float a = notes[i], b = notes[std::min(i + 1, notes.size() - 1)];
        return std::isfinite(a) && std::isfinite(b) ? a + float(place - double(i)) * (b - a) : a;
    }
};
