// Any VST3 effect, native or behind yabridge, without its window.
#pragma once
#include "pluginterfaces/base/ibstream.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivsthostapplication.h"
#include "pluginterfaces/vst/ivstmessage.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <codecvt>
#include <cstring>
#include <dlfcn.h>
#include <locale>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace plugin {
using namespace Steinberg;
using namespace Steinberg::Vst;

inline std::string utf8(const TChar *text) {
    return std::wstring_convert<std::codecvt_utf8_utf16<char16_t>, char16_t>().to_bytes(text);
}
template <class Interface> struct Borrowed : Interface {
    uint32 PLUGIN_API addRef() override { return 1; }
    uint32 PLUGIN_API release() override { return 1; }
    tresult identify(const TUID id, const TUID own, void **out) {
        bool ours = !std::memcmp(id, own, 16) || !std::memcmp(id, FUnknown_iid, 16);
        *out = ours ? static_cast<Interface *>(this) : nullptr;
        return ours ? kResultOk : kNoInterface;
    }
};
struct HostApp : Borrowed<IHostApplication> {
    tresult PLUGIN_API queryInterface(const TUID id, void **out) override { return identify(id, IHostApplication_iid, out); }
    tresult PLUGIN_API getName(String128 name) override {
        constexpr char16_t title[] = u"Karaoke Playground";
        std::copy(std::begin(title), std::end(title), name);
        return kResultOk;
    }
    tresult PLUGIN_API createInstance(TUID, TUID, void **out) override { *out = nullptr; return kNoInterface; }
};
struct Handler : Borrowed<IComponentHandler> {
    tresult PLUGIN_API queryInterface(const TUID id, void **out) override { return identify(id, IComponentHandler_iid, out); }
    tresult PLUGIN_API beginEdit(ParamID) override { return kResultOk; }
    tresult PLUGIN_API performEdit(ParamID, ParamValue) override { return kResultOk; }
    tresult PLUGIN_API endEdit(ParamID) override { return kResultOk; }
    tresult PLUGIN_API restartComponent(int32) override { return kResultOk; }
};
struct Bytes : Borrowed<IBStream> {
    std::vector<char> data;
    size_t at = 0;
    tresult PLUGIN_API queryInterface(const TUID id, void **out) override { return identify(id, IBStream_iid, out); }
    tresult PLUGIN_API read(void *to, int32 n, int32 *got) override {
        n = int32(std::min<size_t>(std::max(n, 0), data.size() - at));
        std::memcpy(to, data.data() + at, n); at += n;
        if (got) *got = n;
        return kResultOk;
    }
    tresult PLUGIN_API write(void *from, int32 n, int32 *put) override {
        if (n < 0) return kInvalidArgument;
        if (at + n > data.size()) data.resize(at + n);
        std::memcpy(data.data() + at, from, n); at += n;
        if (put) *put = n;
        return kResultOk;
    }
    tresult PLUGIN_API seek(int64 pos, int32 mode, int64 *result) override {
        int64 base = mode == kIBSeekCur ? int64(at) : mode == kIBSeekEnd ? int64(data.size()) : 0;
        at = size_t(std::clamp<int64>(base + pos, 0, data.size()));
        if (result) *result = at;
        return kResultOk;
    }
    tresult PLUGIN_API tell(int64 *pos) override { *pos = at; return kResultOk; }
};
struct Queue : Borrowed<IParamValueQueue> {
    ParamID id = 0;
    double value = 0;
    tresult PLUGIN_API queryInterface(const TUID i, void **out) override { return identify(i, IParamValueQueue_iid, out); }
    ParamID PLUGIN_API getParameterId() override { return id; }
    int32 PLUGIN_API getPointCount() override { return 1; }
    tresult PLUGIN_API getPoint(int32 i, int32 &offset, ParamValue &v) override {
        if (i) return kInvalidArgument;
        offset = 0; v = value;
        return kResultOk;
    }
    tresult PLUGIN_API addPoint(int32, ParamValue v, int32 &i) override { value = v; i = 0; return kResultOk; }
};
template <int Max> struct Changes : Borrowed<IParameterChanges> {
    std::array<Queue, Max> list;
    int32 count = 0;
    bool push(ParamID id, double value) {
        if (count == Max) return false;
        list[count].id = id; list[count++].value = value;
        return true;
    }
    tresult PLUGIN_API queryInterface(const TUID id, void **out) override { return identify(id, IParameterChanges_iid, out); }
    int32 PLUGIN_API getParameterCount() override { return count; }
    IParamValueQueue *PLUGIN_API getParameterData(int32 i) override { return i >= 0 && i < count ? &list[i] : nullptr; }
    IParamValueQueue *PLUGIN_API addParameterData(const ParamID &id, int32 &i) override {
        if (count == Max) return nullptr;
        i = count; list[count].id = id;
        return &list[count++];
    }
};
struct Events : Borrowed<IEventList> {
    std::array<Event, 256> list{};
    int32 count = 0;
    tresult PLUGIN_API queryInterface(const TUID id, void **out) override { return identify(id, IEventList_iid, out); }
    int32 PLUGIN_API getEventCount() override { return count; }
    tresult PLUGIN_API getEvent(int32 i, Event &e) override {
        if (i < 0 || i >= count) return kInvalidArgument;
        e = list[i];
        return kResultOk;
    }
    tresult PLUGIN_API addEvent(Event &e) override {
        if (count == int32(list.size())) return kResultFalse;
        list[count++] = e;
        return kResultOk;
    }
};

struct Parameter { ParamID id; std::string name, units; int steps, flags; double initial; };

inline std::string modulePath(std::string path) {
    while (path.size() > 1 && path.back() == '/') path.pop_back();
    if (path.size() < 5 || path.substr(path.size() - 5) != ".vst3") return path;
    auto name = path.substr(path.rfind('/') + 1);
    return path + "/Contents/x86_64-linux/" + name.substr(0, name.size() - 5) + ".so";
}

class Effect {
    void *library = nullptr;
    bool (*finish)() = nullptr;
    IPluginFactory *factory = nullptr;
    HostApp host;
    Handler handler;
    IConnectionPoint *componentPoint = nullptr, *controllerPoint = nullptr;
    bool initialized = false, controllerStarted = false, active = false, processing = false;
    std::vector<AudioBusBuffers> ins, outs;
    std::vector<float *> inPointers, outPointers;
    std::vector<float> silence, spill;
    [[noreturn]] void fail(const std::string &why) { throw std::runtime_error(name + ": " + why); }
    std::string ask(ParamID id, double value) const {
        String128 text{};
        return controller->getParamStringByValue(id, value, text) == kResultOk ? utf8(text) : "";
    }
public:
    static constexpr int sideBus = 1;
    std::string name = "plug-in";
    IComponent *component = nullptr;
    IAudioProcessor *audio = nullptr;
    IEditController *controller = nullptr;
    std::vector<Parameter> parameters;
    std::map<ParamID, std::vector<std::string>> learned; // What some controls show, from one end to the other.
    Changes<512> changes, outputChanges;
    Events events;
    int block = 0, inputs = 0, outputs = 0;
    bool sidechain = false, midi = false;
    ProcessContext context{};

    explicit Effect(const std::string &path, double rate, int frames) : block(frames) {
        auto file = modulePath(path);
        library = dlopen(file.c_str(), RTLD_NOW | RTLD_LOCAL);
        if (!library) fail(dlerror());
        auto entry = reinterpret_cast<bool (*)(void *)>(dlsym(library, "ModuleEntry"));
        auto leave = reinterpret_cast<bool (*)()>(dlsym(library, "ModuleExit"));
        auto get = reinterpret_cast<IPluginFactory *(*)()>(dlsym(library, "GetPluginFactory"));
        if (!entry || !leave || !get || !entry(library)) fail("not a VST3 module");
        finish = leave;
        factory = get();
        if (!factory) fail("the bridge did not start");
        PClassInfo info{};
        for (int32 i = 0; i < factory->countClasses(); ++i)
            if (factory->getClassInfo(i, &info) == kResultOk && !std::strcmp(info.category, kVstAudioEffectClass)) break;
            else info = {};
        if (!info.name[0]) fail("no audio effect in this module");
        name = info.name;
        factory->createInstance(info.cid, IComponent_iid, reinterpret_cast<void **>(&component));
        if (!component || component->initialize(&host) != kResultOk) fail("will not start");
        initialized = true;
        if (component->queryInterface(IAudioProcessor_iid, reinterpret_cast<void **>(&audio)) != kResultOk) fail("has no audio");
        if (component->queryInterface(IEditController_iid, reinterpret_cast<void **>(&controller)) != kResultOk) {
            TUID cid;
            if (component->getControllerClassId(cid) == kResultOk)
                factory->createInstance(cid, IEditController_iid, reinterpret_cast<void **>(&controller));
            if (controller) controllerStarted = controller->initialize(&host) == kResultOk;
        }
        if (!controller) fail("has no parameters");
        controller->setComponentHandler(&handler);
        if (controllerStarted) {
            component->queryInterface(IConnectionPoint_iid, reinterpret_cast<void **>(&componentPoint));
            controller->queryInterface(IConnectionPoint_iid, reinterpret_cast<void **>(&controllerPoint));
            if (componentPoint && controllerPoint) {
                componentPoint->connect(controllerPoint);
                controllerPoint->connect(componentPoint);
            }
        }
        inputs = component->getBusCount(kAudio, kInput);
        outputs = component->getBusCount(kAudio, kOutput);
        sidechain = inputs > sideBus;
        midi = component->getBusCount(kEvent, kInput) > 0;
        if (!inputs || !outputs) fail("is not an effect");
        std::vector<SpeakerArrangement> in(inputs, SpeakerArr::kEmpty), out(outputs, SpeakerArr::kEmpty);
        for (int i = 0; i < std::min(inputs, 2); ++i) in[i] = SpeakerArr::kStereo;
        out[0] = SpeakerArr::kStereo;
        if (audio->setBusArrangements(in.data(), inputs, out.data(), outputs) != kResultOk && sidechain) {
            in[1] = SpeakerArr::kMono;
            audio->setBusArrangements(in.data(), inputs, out.data(), outputs);
        }
        size_t channels = 0;
        auto lay = [&](std::vector<AudioBusBuffers> &buses, BusDirection d, int count) {
            buses.resize(count);
            for (int i = 0; i < count; ++i) {
                SpeakerArrangement a = 0;
                audio->getBusArrangement(d, i, a);
                buses[i].numChannels = SpeakerArr::getChannelCount(a);
                channels += buses[i].numChannels;
            }
        };
        lay(ins, kInput, inputs);
        lay(outs, kOutput, outputs);
        if (ins[0].numChannels < 1 || outs[0].numChannels < 1) fail("has no main input or output");
        silence.assign(block, 0.f);
        inPointers.assign(channels, silence.data());
        outPointers.assign(channels, nullptr);
        spill.assign(block * channels, 0.f);
        ProcessSetup setup{kRealtime, kSample32, block, rate};
        if (audio->setupProcessing(setup) != kResultOk) fail("refuses this sample rate");
        for (int i = 0; i < inputs; ++i) component->activateBus(kAudio, kInput, i, i <= sideBus);
        for (int i = 0; i < outputs; ++i) component->activateBus(kAudio, kOutput, i, i == 0);
        if (midi) component->activateBus(kEvent, kInput, 0, true);
        active = component->setActive(true) == kResultOk;
        if (active) audio->setProcessing(true);
        if (!active) fail("will not play");
        processing = true;
        context.sampleRate = rate;
        context.tempo = 120;
        context.timeSigNumerator = context.timeSigDenominator = 4;
        context.state = ProcessContext::kPlaying | ProcessContext::kTempoValid | ProcessContext::kTimeSigValid;
        list();
    }
    ~Effect() {
        if (processing) audio->setProcessing(false);
        if (active) component->setActive(false);
        if (componentPoint && controllerPoint) {
            componentPoint->disconnect(controllerPoint);
            controllerPoint->disconnect(componentPoint);
        }
        if (controller) controller->setComponentHandler(nullptr);
        if (controllerPoint) controllerPoint->release();
        if (componentPoint) componentPoint->release();
        if (controllerStarted) controller->terminate();
        if (controller) controller->release();
        if (audio) audio->release();
        if (initialized) component->terminate();
        if (component) component->release();
        if (factory) factory->release();
        if (finish) finish();
        if (library) dlclose(library);
    }
    void list() {
        parameters.clear();
        for (int32 i = 0; i < controller->getParameterCount(); ++i) {
            ParameterInfo p{};
            if (controller->getParameterInfo(i, p) == kResultOk)
                parameters.push_back({p.id, utf8(p.title), utf8(p.units), p.stepCount, p.flags, p.defaultNormalizedValue});
        }
    }
    int index(const std::string &want) const {
        for (size_t i = 0; i < parameters.size(); ++i) if (parameters[i].name == want) return int(i);
        return -1;
    }
    // Some plug-ins only put their present setting into words, whatever value they are asked about, and take no
    // other from here once sound runs. Turn those controls through their range first, and remember the words.
    static constexpr int turns = 1000; // As fine as a dial moves.
    void learn() {
        for (size_t i = 0; i < parameters.size(); ++i) {
            const auto id = parameters[i].id;
            if (parameters[i].name.empty() || parameters[i].steps > 0 || ask(id, 0) != ask(id, 1)) continue;
            const auto now = controller->getParamNormalized(id);
            const auto words = [&](double value) { controller->setParamNormalized(id, value); return ask(id, value); };
            if (words(0) != words(.5) || words(.5) != words(1)) {
                auto &all = learned[id];
                for (int turn = 0; turn <= turns; ++turn) all.push_back(words(double(turn) / turns));
            }
            // One control's words can hang on what another last said, or on what it said before that.
            words(now);
            words(now);
        }
    }
    std::string display(int i, double value) const {
        const auto known = learned.find(parameters[i].id);
        return known == learned.end() ? ask(parameters[i].id, value)
            : known->second[size_t(std::lround(std::clamp(value, 0., 1.) * turns))];
    }
    // The value it shows as this text, such as TalkBox or 48.
    std::string value(int i, const std::string &text) const {
        const auto plain = [](std::string s) {
            s.erase(std::remove_if(s.begin(), s.end(), [](unsigned char c) { return std::isspace(c); }), s.end());
            std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return char(std::tolower(c)); });
            return s;
        };
        const auto &p = parameters[i];
        const auto wanted = plain(text);
        ParamValue found = -1;
        if (p.steps <= 0 && !learned.count(p.id)) {
            auto wide = std::wstring_convert<std::codecvt_utf8_utf16<char16_t>, char16_t>().from_bytes(text);
            if (controller->getParamValueByString(p.id, wide.data(), found) == kResultOk && found >= 0 && found <= 1)
                return std::to_string(found);
        }
        // Go through its range. One without steps can still be a list, so stop in the middle of the right stretch.
        const int steps = p.steps > 0 ? std::min(p.steps, turns) : turns;
        int first = -1, last = -1;
        for (int step = 0; step <= steps && (first < 0 || last == step - 1); ++step)
            if (plain(display(i, double(step) / steps)) == wanted) last = step, first = first < 0 ? step : first;
        return first < 0 ? "" : std::to_string(double(p.steps > 0 ? first : (first + last) / 2) / steps);
    }
    std::vector<char> save() const {
        Bytes s;
        return component->getState(&s) == kResultOk ? s.data : std::vector<char>{};
    }
    bool restore(const std::vector<char> &data) {
        Bytes s;
        s.data = data;
        if (component->setState(&s) != kResultOk) return false;
        s.at = 0;
        controller->setComponentState(&s);
        return true;
    }
    // Set one in both halves; the audio half takes it with the next block.
    void set(int i, double value) {
        controller->setParamNormalized(parameters[i].id, value);
        changes.push(parameters[i].id, value);
    }
    bool render(const float *mic, const float *const *carrier, float *left, float *right, int frames) {
        size_t at = 0;
        for (int b = 0; b < inputs; ++b) {
            ins[b].silenceFlags = 0;
            ins[b].channelBuffers32 = inPointers.data() + at;
            for (int c = 0; c < ins[b].numChannels; ++c)
                inPointers[at++] = const_cast<float *>(b == 0 ? mic : b == sideBus ? carrier[std::min(c, 1)] : silence.data());
        }
        for (int b = 0; b < outputs; ++b) {
            outs[b].silenceFlags = 0;
            outs[b].channelBuffers32 = outPointers.data() + at;
            for (int c = 0; c < outs[b].numChannels; ++c, ++at)
                outPointers[at] = b == 0 && c == 0 ? left : b == 0 && c == 1 ? right : spill.data() + at * block;
        }
        ProcessData d;
        d.processMode = kRealtime; d.symbolicSampleSize = kSample32;
        d.numSamples = frames; d.numInputs = inputs; d.numOutputs = outputs;
        d.inputs = ins.data(); d.outputs = outs.data();
        d.inputParameterChanges = &changes; d.outputParameterChanges = &outputChanges;
        d.inputEvents = &events; d.processContext = &context;
        outputChanges.count = 0;
        bool ok = audio->process(d) == kResultOk;
        changes.count = events.count = 0;
        context.projectTimeSamples += frames;
        if (ok && outs[0].numChannels == 1) std::copy_n(left, frames, right);
        return ok;
    }
};
} // namespace plugin
