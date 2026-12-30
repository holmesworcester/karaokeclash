#pragma once
#include "PluginHost.h"
#include "PluginLink.h"
#include <cctype>
#include <chrono>
#include <cstdlib>
#include <memory>
#include <thread>

// Target Notes chooses a single pitch. Keep a separate processor on each
// held pitch so moving one part never retriggers the others.
class MidiChoir {
    static constexpr unsigned n = PluginLink::block, ring = PluginLink::ring;
    struct Part {
        std::unique_ptr<plugin::Effect> fx;
        int pitch = -1;
        float gain = 0;
        std::array<float, ring> envelope{};
    };
    std::vector<Part> parts;
    std::bitset<128> held;
    unsigned latency = 0;
    uint64_t frame = 0;

    static void configure(plugin::Effect &fx) {
        // Under load, Advanced can publish its controls just after initialization.
        // Wait on the setup thread only. Never start a voice with unknown settings.
        for (int retry = 0; fx.parameters.empty() && retry < 50; ++retry) {
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
            fx.list();
        }
        if (fx.parameters.empty()) throw std::runtime_error("Auto-Tune returned no controls. Check activation");
        bool target = false, fast = false;
        for (size_t i = 0; i < fx.parameters.size(); ++i) {
            const auto &p = fx.parameters[i];
            if (p.flags & Steinberg::Vst::ParameterInfo::kIsReadOnly) continue;
            std::string key;
            for (unsigned char c : p.name)
                if (std::isalnum(c)) key += char(std::tolower(c));
            if (key == "midiperform" || key == "targetnotes" || key == "miditargetnotes" ||
                    key == "targetnotesviamidi") {
                fx.set(i, 1);
                target = true;
            } else if (key == "retunespeed" || key == "retunespeedms") {
                // Advanced 1.0 displays 400 ms at normalized 0 and 0 ms at 1.
                const auto lo = fx.display(i, 0), hi = fx.display(i, 1);
                char *a, *b;
                const double first = std::strtod(lo.c_str(), &a), last = std::strtod(hi.c_str(), &b);
                if (a != lo.c_str() && b != hi.c_str() && first != last && std::min(first, last) == 0) {
                    fx.set(i, first < last ? 0 : 1);
                    fast = true;
                }
            } else if (key == "octavesync" || key == "octaves" || key == "alloctaves" || key == "midioctaves") {
                fx.set(i, 0);
            }
        }
        if (!fx.midi || !target || !fast)
            throw std::runtime_error("Auto-Tune needs MIDI input, Target Notes and Retune Speed");
    }

public:
    MidiChoir(const char *path, double rate, unsigned voices) : parts(voices) {
        for (auto &part : parts) {
            part.fx = std::make_unique<plugin::Effect>(path, rate, n);
            configure(*part.fx);
            latency = part.fx->audio->getLatencySamples();
            if (latency > ring / 2) throw std::runtime_error("Auto-Tune latency exceeds the desk buffer");
        }
    }
    plugin::Effect &first() { return *parts.front().fx; }

    void note(const Steinberg::Vst::Event &e) {
        if (e.type == Steinberg::Vst::Event::kNoteOnEvent) held.set(e.noteOn.pitch);
        else held.reset(e.noteOff.pitch);
    }

    // Changes at the same sample are a chord, including releases.
    void route(unsigned offset) {
        auto pending = held;
        for (auto &part : parts) {
            if (part.pitch < 0) continue;
            if (held[part.pitch]) pending.reset(part.pitch);
            else {
                Steinberg::Vst::Event off{};
                off.type = Steinberg::Vst::Event::kNoteOffEvent;
                off.sampleOffset = offset;
                off.noteOff.pitch = off.noteOff.noteId = part.pitch;
                part.fx->events.addEvent(off);
                part.pitch = -1;
            }
        }
        for (auto &part : parts) {
            if (part.pitch >= 0 || pending.none()) continue;
            int key = 127;
            while (!pending[key]) --key;
            pending.reset(key);
            Steinberg::Vst::Event on{};
            on.type = Steinberg::Vst::Event::kNoteOnEvent;
            on.sampleOffset = offset;
            on.noteOn.pitch = on.noteOn.noteId = part.pitch = key;
            on.noteOn.velocity = .8f;
            part.fx->events.addEvent(on);
        }
    }

    void envelope(unsigned begin, unsigned end) {
        const float level = 1.f / std::sqrt(float(std::clamp<size_t>(held.count(), 1, parts.size())));
        for (auto &part : parts) {
            const float target = part.pitch < 0 ? 0.f : level;
            for (unsigned i = begin; i < end; ++i) {
                part.gain += std::clamp(target - part.gain, -.01f, .01f);
                part.envelope[(frame + i + latency) % ring] = part.gain;
            }
        }
    }

    bool render(const float *mic, const float *const *carrier, float *left, float *right, double tempo) {
        std::fill_n(left, n, 0.f);
        std::fill_n(right, n, 0.f);
        std::array<float, n> a, b;
        for (auto &part : parts) {
            part.fx->context.tempo = tempo;
            if (!part.fx->render(mic, carrier, a.data(), b.data(), n)) return false;
            for (unsigned i = 0; i < n; ++i) {
                float gain = part.envelope[(frame + i) % ring];
                left[i] += gain * a[i];
                right[i] += gain * b[i];
            }
        }
        frame += n;
        return true;
    }
};
