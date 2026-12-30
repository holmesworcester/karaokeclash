// A VST3 effect for the desk's tests. It has the awkward parts of real ones: settings with names,
// two controls called Level, a meter, a carrier input, keys, and faults that arrive on request.
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>

using namespace Steinberg;
using namespace Steinberg::Vst;

namespace {
enum { amount, mode, left, right, fault, meter, source, wheel, space, note, algorithm, total };
struct Control { const char *name; int steps; double initial; int flags; const char *names[3]; };
constexpr int automatic = ParameterInfo::kCanAutomate;
const Control controls[total] = {
    {"Amount", 0, .5, automatic, {}},
    {"Mode", 2, 0, automatic | ParameterInfo::kIsList, {"Voice", "Side Chain", "Keys"}},
    {"Level", 0, 1, automatic, {}},
    {"Level", 0, 1, automatic, {}},
    {"Fault", 2, 0, automatic | ParameterInfo::kIsList, {"None", "Stall", "Crash"}},
    // A continuous kIsReadOnly parameter with a non-zero default (like Auto-Tune's Pitch Tracking = 50%):
    // hidden from dials, and the desk must leave its initial value intact instead of writing 0.
    {"Meter", 0, .5, ParameterInfo::kIsReadOnly, {}},
    {"Source", 0, 0, automatic, {}},
    {"MIDI CC 1", 0, 0, automatic, {}},
    // Lists that don't say they are, and only ever describe their present setting.
    {"Space", 0, 0, automatic, {"Hall", "Great Plate", "Hydra"}},
    {"Allow C#", 0, 1, automatic, {"Off", "On", "On"}},
    // A discrete kIsReadOnly mode switch (like Auto-Tune's Modern/Classic Algorithm).
    {"Algorithm", 1, 0, ParameterInfo::kIsReadOnly, {"Modern", "Classic"}},
};
constexpr ParamID firstId = 40;
void copy(String128 out, const std::string &text) {
    size_t i = 0;
    for (; i < text.size() && i < 127; ++i) out[i] = text[i];
    out[i] = 0;
}

struct Voice final : IComponent, IAudioProcessor, IEditController {
    std::atomic<int> uses{1};
    std::atomic<double> value[total];
    double rate = 48000, phase[128]{};
    bool keys[128]{}, sounding = false;
    Voice() { for (int i = 0; i < total; ++i) value[i] = controls[i].initial; }

    tresult PLUGIN_API queryInterface(const TUID id, void **out) override {
        if (!std::memcmp(id, IComponent_iid, 16) || !std::memcmp(id, IPluginBase_iid, 16) || !std::memcmp(id, FUnknown_iid, 16))
            *out = static_cast<IComponent *>(this);
        else if (!std::memcmp(id, IAudioProcessor_iid, 16)) *out = static_cast<IAudioProcessor *>(this);
        else if (!std::memcmp(id, IEditController_iid, 16)) *out = static_cast<IEditController *>(this);
        else { *out = nullptr; return kNoInterface; }
        addRef();
        return kResultOk;
    }
    uint32 PLUGIN_API addRef() override { return uint32(++uses); }
    uint32 PLUGIN_API release() override {
        const int now = --uses;
        if (!now) delete this;
        return uint32(now);
    }
    tresult PLUGIN_API initialize(FUnknown *) override {
        if (std::getenv("VOICE_PLUGIN_HANGS")) for (;;) std::this_thread::sleep_for(std::chrono::seconds(1));
        return kResultOk;
    }
    tresult PLUGIN_API terminate() override { return kResultOk; }

    tresult PLUGIN_API getControllerClassId(TUID) override { return kNotImplemented; }
    tresult PLUGIN_API setIoMode(IoMode) override { return kNotImplemented; }
    int32 PLUGIN_API getBusCount(MediaType type, BusDirection way) override {
        return type == kEvent ? way == kInput : way == kInput ? 2 : 1;
    }
    tresult PLUGIN_API getBusInfo(MediaType, BusDirection, int32, BusInfo &) override { return kNotImplemented; }
    tresult PLUGIN_API getRoutingInfo(RoutingInfo &, RoutingInfo &) override { return kNotImplemented; }
    tresult PLUGIN_API activateBus(MediaType, BusDirection, int32, TBool) override { return kResultOk; }
    tresult PLUGIN_API setActive(TBool) override { return kResultOk; }
    tresult PLUGIN_API setState(IBStream *) override { return kResultOk; }
    tresult PLUGIN_API getState(IBStream *) override { return kResultOk; }

    tresult PLUGIN_API setBusArrangements(SpeakerArrangement *, int32, SpeakerArrangement *, int32) override { return kResultOk; }
    tresult PLUGIN_API getBusArrangement(BusDirection, int32, SpeakerArrangement &a) override { a = SpeakerArr::kStereo; return kResultOk; }
    tresult PLUGIN_API canProcessSampleSize(int32) override { return kResultOk; }
    uint32 PLUGIN_API getLatencySamples() override { return 0; }
    tresult PLUGIN_API setupProcessing(ProcessSetup &setup) override { rate = setup.sampleRate; return kResultOk; }
    tresult PLUGIN_API setProcessing(TBool) override { return kResultOk; }
    uint32 PLUGIN_API getTailSamples() override { return 0; }
    tresult PLUGIN_API process(ProcessData &d) override {
        if (d.numSamples != 256) std::abort(); // The desk promises every block is the same size.
        sounding = true;
        const double before = value[fault];
        for (int32 i = 0; i < d.inputParameterChanges->getParameterCount(); ++i) {
            auto *queue = d.inputParameterChanges->getParameterData(i);
            const auto at = int(queue->getParameterId() - firstId);
            int32 offset;
            ParamValue v;
            if (at >= 0 && at < total && queue->getPoint(queue->getPointCount() - 1, offset, v) == kResultOk) value[at] = v;
        }
        if (value[fault] == 1) std::abort();
        if (value[fault] == .5 && before != .5) std::this_thread::sleep_for(std::chrono::seconds(1));
        for (int32 i = 0; d.inputEvents && i < d.inputEvents->getEventCount(); ++i) {
            Event e{};
            d.inputEvents->getEvent(i, e);
            if (e.type == Event::kNoteOnEvent) keys[e.noteOn.pitch] = true;
            if (e.type == Event::kNoteOffEvent) keys[e.noteOff.pitch] = false;
        }
        const int chosen = int(std::lround(value[mode] * 2));
        if (const auto *target = std::getenv("TEST_MONO_TUNER")) {
            int held = 0;
            for (bool key : keys) held += key;
            const bool advanced = std::strcmp(target, "MIDI Perform") == 0;
            if (held > 1 || value[note] != (advanced ? 1 : 0) || value[space] != 0 || chosen != 2) return kResultFalse;
        }
        for (int32 i = 0; i < d.numSamples; ++i) {
            float sung = 0;
            for (int k = 0; k < 128; ++k)
                if (keys[k]) sung += .2f * float(std::sin(phase[k] += 2 * M_PI * 440 * std::pow(2, (k - 69) / 12.) / rate));
            const float preserve = float(2 * value[meter]); // 1.0 when initial .5 is kept; 0 if overwritten to 0.
            const float algo = value[algorithm] >= .5 ? .5f : 1.f;
            for (int c : {0, 1}) {
                const float in = chosen == 0 ? d.inputs[0].channelBuffers32[c][i] : chosen == 1 ? d.inputs[1].channelBuffers32[c][i] : sung;
                d.outputs[0].channelBuffers32[c][i] = in * float(value[amount] * value[left + c]) * preserve * algo;
            }
        }
        return kResultOk;
    }

    tresult PLUGIN_API setComponentState(IBStream *) override { return kResultOk; }
    bool queried = false;
    int32 PLUGIN_API getParameterCount() override {
        // Model the initial empty list seen when several Advanced instances start together.
        if (const auto *type = std::getenv("TEST_MONO_TUNER"); type && !queried && !std::strcmp(type, "MIDI Perform")) {
            queried = true;
            return 0;
        }
        return total;
    }
    tresult PLUGIN_API getParameterInfo(int32 i, ParameterInfo &info) override {
        info = {};
        info.id = firstId + i;
        copy(info.title, controls[i].name);
        if (const auto *target = std::getenv("TEST_MONO_TUNER")) {
            if (i == mode) copy(info.title, target);
            if (i == note) copy(info.title, "Retune Speed");
            if (i == space) copy(info.title, "Octave Sync");
        }
        info.stepCount = controls[i].steps;
        info.defaultNormalizedValue = controls[i].initial;
        info.flags = controls[i].flags;
        return kResultOk;
    }
    tresult PLUGIN_API getParamStringByValue(ParamID id, ParamValue v, String128 out) override {
        if (const auto *target = std::getenv("TEST_MONO_TUNER"); target && id - firstId == note) {
            copy(out, (v == 1) == (std::strcmp(target, "MIDI Perform") == 0) ? "0" : "400");
            return kResultOk;
        }
        const auto &control = controls[id - firstId];
        if (id - firstId == space || id - firstId == note) return copy(out, control.names[std::lround(value[id - firstId] * 2)]), kResultOk;
        copy(out, control.steps ? control.names[std::lround(v * control.steps)] : std::to_string(int(std::lround(v * 100))) + " %");
        return kResultOk;
    }
    tresult PLUGIN_API getParamValueByString(ParamID id, TChar *text, ParamValue &v) override {
        if (id - firstId == space || id - firstId == note) return kResultFalse;
        std::string plain;
        for (; *text; ++text) plain += char(*text);
        char *end;
        v = std::strtod(plain.c_str(), &end) / 100;
        return end != plain.c_str() ? kResultOk : kResultFalse;
    }
    ParamValue PLUGIN_API normalizedParamToPlain(ParamID, ParamValue v) override { return v; }
    ParamValue PLUGIN_API plainParamToNormalized(ParamID, ParamValue v) override { return v; }
    ParamValue PLUGIN_API getParamNormalized(ParamID id) override { return value[id - firstId]; }
    // As JUCE has it: once sound runs, settings only arrive with the sound.
    tresult PLUGIN_API setParamNormalized(ParamID id, ParamValue v) override {
        if (!sounding) value[id - firstId] = v;
        return kResultOk;
    }
    tresult PLUGIN_API setComponentHandler(IComponentHandler *) override { return kResultOk; }
    IPlugView *PLUGIN_API createView(FIDString) override { std::abort(); } // The desk never opens a window.
};

struct Factory : IPluginFactory {
    tresult PLUGIN_API queryInterface(const TUID, void **out) override { *out = this; return kResultOk; }
    uint32 PLUGIN_API addRef() override { return 1; }
    uint32 PLUGIN_API release() override { return 1; }
    tresult PLUGIN_API getFactoryInfo(PFactoryInfo *) override { return kNotImplemented; }
    int32 PLUGIN_API countClasses() override { return 1; }
    tresult PLUGIN_API getClassInfo(int32, PClassInfo *info) override {
        *info = {};
        std::memcpy(info->cid, "KaraokeTestVoice", 16);
        std::strcpy(info->category, kVstAudioEffectClass);
        std::strcpy(info->name, "Test Voice");
        return kResultOk;
    }
    tresult PLUGIN_API createInstance(FIDString, FIDString, void **out) override {
        *out = static_cast<IComponent *>(new Voice);
        return kResultOk;
    }
} factory;
} // namespace

extern "C" __attribute__((visibility("default"))) bool ModuleEntry(void *) { return true; }
extern "C" __attribute__((visibility("default"))) bool ModuleExit() { return true; }
extern "C" __attribute__((visibility("default"))) IPluginFactory *GetPluginFactory() { return &factory; }
