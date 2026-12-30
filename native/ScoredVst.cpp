#include "ScoredVst.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstmessage.h"
#include <atomic>
#include <cmath>
#include <codecvt>
#include <locale>
#include <map>
#include <vector>
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivsthostapplication.h"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>

namespace {
using namespace Steinberg;
using namespace Steinberg::Vst;

// The module owns the host, and the processor reads the preset synchronously.
template <class Interface> class Borrowed : public Interface {
public:
    uint32 PLUGIN_API addRef() override { return 1; }
    uint32 PLUGIN_API release() override { return 1; }
    tresult identify(const TUID id, const TUID own, void **out) {
        if (!std::memcmp(id, own, 16) || !std::memcmp(id, FUnknown_iid, 16)) {
            *out = static_cast<Interface *>(this);
            return kResultOk;
        }
        *out = nullptr;
        return kNoInterface;
    }
};

class Host : public Borrowed<IHostApplication> {
    tresult PLUGIN_API queryInterface(const TUID id, void **out) override {
        return identify(id, IHostApplication_iid, out);
    }
    tresult PLUGIN_API getName(String128 name) override {
        constexpr char16_t title[] = u"Karaoke Playground";
        std::copy(std::begin(title), std::end(title), name);
        return kResultOk;
    }
    tresult PLUGIN_API createInstance(TUID, TUID, void **out) override {
        *out = nullptr;
        return kNoInterface;
    }
};

std::string utf8(const TChar *text) {
    return std::wstring_convert<std::codecvt_utf8_utf16<char16_t>, char16_t>().to_bytes(text);
}

class Setting : public Borrowed<IParamValueQueue>, public Holdable {
    std::atomic<unsigned> &revision;
    float over = 0;
    bool holding = false;
public:
    TalParameter meta{};
    std::atomic<float> target{0};
    float applied = 0;
    Setting(const ParameterInfo &info, bool tal, std::atomic<unsigned> &revision) : revision(revision) {
        stage = voice;
        meta.id = info.id;
        meta.steps = info.stepCount;
        meta.flags = info.flags;
        std::snprintf(meta.name,sizeof(meta.name),"%s",utf8(info.title).c_str());
        applied = info.defaultNormalizedValue;
        meta.initial = applied;
        if (tal && std::strncmp(meta.name,"MIDI CC ",8)!=0) {
            // TAL's startup patch differs from the VST defaults (notably pulse
            // and sub levels). Send the actual dial values in the silent warmup.
            applied = -1;
            if (!std::strcmp(meta.name,"inputmode") || !std::strcmp(meta.name,"sidechain")) {
                meta.initial = 0; // The host switches carrier routing at block boundaries.
                meta.flags |= ParameterInfo::kIsReadOnly;
            }
            // TAL reports both switches as continuous. The four transpose
            // positions start one octave below the incoming key.
            if (!std::strcmp(meta.name,"polymode")) meta.steps = 1;
            if (!std::strcmp(meta.name,"osctranspose")) {
                meta.steps = 3;
                meta.initial = 1.f/3;
            }
            if (!std::strcmp(meta.name,"sawvolume")) meta.initial = .9f;
            if (!std::strcmp(meta.name,"esserintensity") || !std::strcmp(meta.name,"enveloperelease"))
                meta.initial = 0;
        }
        target = meta.initial;
    }
    float stepped(float value) const {
        value=std::clamp(value,0.f,1.f);
        return meta.steps ? std::round(value*meta.steps)/meta.steps : value;
    }
    float load() const { return holding ? over : target.load(); }
    void hold(float value) override { over=stepped(value); keep(); }
    void keep() override { holding=!(meta.flags & ParameterInfo::kIsReadOnly); ++revision; }
    void drop() override { holding=false; ++revision; }
    bool held() const override { return holding; }
    tresult PLUGIN_API queryInterface(const TUID iid, void **out) override {
        return identify(iid, IParamValueQueue_iid, out);
    }
    ParamID PLUGIN_API getParameterId() override { return meta.id; }
    int32 PLUGIN_API getPointCount() override { return 1; }
    tresult PLUGIN_API getPoint(int32 index, int32 &offset, ParamValue &result) override {
        if (index != 0) return kInvalidArgument;
        offset = 0;
        result = applied;
        return kResultOk;
    }
    tresult PLUGIN_API addPoint(int32, ParamValue, int32 &) override { return kNotImplemented; }
};

class Parameters : public Borrowed<IParameterChanges> {
    std::vector<IParamValueQueue *> changed;
    std::atomic<unsigned> revision{1};
    unsigned sent = 0;
public:
    std::vector<std::unique_ptr<Setting>> list;
    Setting *bypass = nullptr, *polyMode = nullptr, *inputMode = nullptr;
    void externalCarrier(bool on) {
        if (inputMode && inputMode->target.exchange(float(on)) != float(on)) ++revision;
    }
    bool load(IEditController *controller, bool tal) {
        for (int i=0;i<controller->getParameterCount();++i) {
            ParameterInfo info{};
            if (controller->getParameterInfo(i,info)!=kResultOk) return false;
            list.push_back(std::make_unique<Setting>(info,tal,revision));
            if (info.flags & ParameterInfo::kIsBypass) bypass=list.back().get();
            if (tal && !std::strcmp(list.back()->meta.name,"polymode")) polyMode=list.back().get();
            if (tal && !std::strcmp(list.back()->meta.name,"inputmode")) inputMode=list.back().get();
        }
        changed.reserve(list.size());
        return !list.empty();
    }
    Setting *at(int i) const { return i>=0 && size_t(i)<list.size() ? list[i].get() : nullptr; }
    void set(int i,float value) {
        auto *param=at(i);
        if (!param || !std::isfinite(value) || (param->meta.flags & ParameterInfo::kIsReadOnly)) return;
        value=param->stepped(value);
        if (param->target.exchange(value)!=value) ++revision;
    }
    // Control-thread edits are collected by the audio thread at the next block.
    IParameterChanges *collect() {
        unsigned current=revision.load();
        if (current==sent) return nullptr;
        sent=current;
        changed.clear();
        for (auto &param:list) {
            float value=param->load();
            if (value!=param->applied) {
                param->applied=value;
                changed.push_back(param.get());
            }
        }
        return changed.empty() ? nullptr : this;
    }
    tresult PLUGIN_API queryInterface(const TUID iid, void **out) override {
        return identify(iid, IParameterChanges_iid, out);
    }
    int32 PLUGIN_API getParameterCount() override { return changed.size(); }
    IParamValueQueue *PLUGIN_API getParameterData(int32 i) override {
        return i>=0 && size_t(i)<changed.size() ? changed[i] : nullptr;
    }
    IParamValueQueue *PLUGIN_API addParameterData(const ParamID &, int32 &) override { return nullptr; }
};

class Notes : public Borrowed<IEventList> {
    std::array<Event,512> events{};
    std::bitset<128> held;
public:
    int32 count=0;
    void update(const std::bitset<128> &keys, unsigned offset) {
        if (held==keys) return;
        auto change=held^keys;
        // Emit note-ons before note-offs so monophonic synths see legato
        // transitions both upward and downward (preserving TAL Mono Portamento).
        for (int pass=0; pass<2; ++pass) {
            const bool wantOn=pass==0;
            for (int k=0;k<128;++k) if (change[k] && keys[k]==wantOn && size_t(count)<events.size()) {
                Event &e=events[count++];
                e={};
                e.sampleOffset=offset;
                if (wantOn) {
                    e.type=Event::kNoteOnEvent; e.noteOn.pitch=k; e.noteOn.velocity=.8f; e.noteOn.noteId=k;
                } else {
                    e.type=Event::kNoteOffEvent; e.noteOff.pitch=k; e.noteOff.noteId=k;
                }
                held[k]=keys[k];
            }
        }
    }
    void retrigger() {
        auto active=held;
        held.reset();
        update(active,0);
    }
    tresult PLUGIN_API queryInterface(const TUID iid, void **out) override {
        return identify(iid,IEventList_iid,out);
    }
    int32 PLUGIN_API getEventCount() override { return count; }
    tresult PLUGIN_API getEvent(int32 i,Event &e) override {
        if (i<0 || i>=count) return kInvalidArgument;
        e=events[i]; return kResultOk;
    }
    tresult PLUGIN_API addEvent(Event &) override { return kNotImplemented; }
};

class Module {
    void *library = nullptr;
    bool (*finish)() = nullptr;
    IPluginFactory *factory = nullptr;
    PClassInfo info{};

public:
    Host host;
    explicit Module(VstKind kind, const char *instrument = nullptr) {
        bool tal=kind==VstKind::Tal;
        const char *name=instrument ? "VST3 instrument" : tal ? "TAL-Vocoder-2" : "Chorale";
        const char *path=std::getenv(tal ? "KARAOKE_TAL_VST3" : "KARAOKE_CHORALE_VST3");
        if (!path) path=tal ? KARAOKE_TAL_PATH : KARAOKE_CHORALE_PATH;
        if (instrument) path=instrument;
        library = dlopen(path, RTLD_NOW | RTLD_LOCAL);
        if (!library) {
            std::fprintf(stderr, "%s: %s\n", name, dlerror());
            return;
        }
        auto entry = reinterpret_cast<bool (*)(void *)>(dlsym(library, "ModuleEntry"));
        auto exitModule = reinterpret_cast<bool (*)()>(dlsym(library, "ModuleExit"));
        auto get = reinterpret_cast<IPluginFactory *(*)()>(dlsym(library, "GetPluginFactory"));
        if (!get || !entry || !exitModule || !entry(library)) return;
        finish = exitModule;
        factory = get();
        if (!factory) return;
        for (int32 index = 0; index < factory->countClasses(); ++index) {
            PClassInfo candidate{};
            if (factory->getClassInfo(index, &candidate) == kResultOk &&
                !std::strcmp(candidate.category, kVstAudioEffectClass) &&
                (instrument || !std::strcmp(candidate.name, name))) {
                info = candidate;
                break;
            }
        }
    }
    ~Module() {
        if (factory) factory->release();
        if (finish) finish();
        if (library) dlclose(library);
    }
    IEditController *controller(IComponent *component) {
        TUID cid;
        IEditController *result=nullptr;
        if (component->getControllerClassId(cid)==kResultOk)
            factory->createInstance(cid,IEditController_iid,reinterpret_cast<void **>(&result));
        return result;
    }
    IComponent *create() {
        IComponent *result = nullptr;
        if (info.name[0])
            factory->createInstance(info.cid, IComponent_iid, reinterpret_cast<void **>(&result));
        return result;
    }
};

std::shared_ptr<Module> module(VstKind kind) {
    if (kind==VstKind::Tal) {
        static const auto tal=std::make_shared<Module>(VstKind::Tal);
        return tal;
    }
    static const auto chorale=std::make_shared<Module>(VstKind::Chorale);
    return chorale;
}

// Only the control thread loads user-selected instruments. Multiple mics share
// the module but each owns its own component, note state and parameters.
std::shared_ptr<Module> instrumentModule(const char *path) {
    static std::map<std::string,std::weak_ptr<Module>> modules;
    auto &cached=modules[path];
    if (auto loaded=cached.lock()) return loaded;
    auto result=std::make_shared<Module>(VstKind::Instrument,path);
    cached=result;
    return result;
}
} // namespace

struct ScoredVst::Processor {
    VstKind kind;
    const std::shared_ptr<Module> plugin;
    explicit Processor(VstKind kind, const char *path=nullptr)
        : kind(kind), plugin(path ? instrumentModule(path) : module(kind)) {}
    IComponent *component = nullptr;
    IAudioProcessor *audio = nullptr;
    IEditController *controller = nullptr;
    IConnectionPoint *componentPoint = nullptr, *controllerPoint = nullptr;
    bool controllerStarted = false;
    Parameters params;
    Notes notes;
    bool initialized = false, active = false, processing = false;
    std::array<float, blockSize> right{}, synthLeft{}, silence{};
    int channels=2;
    struct Stem {
        std::array<std::array<float,blockSize>,2> samples{};
        std::array<float *,2> channels{};
    };
    std::vector<Stem> stems;
    std::vector<AudioBusBuffers> outputBuses;
    ~Processor() {
        if (processing) audio->setProcessing(false);
        if (active) component->setActive(false);
        if (componentPoint && controllerPoint) {
            componentPoint->disconnect(controllerPoint);
            controllerPoint->disconnect(componentPoint);
        }
        if (controllerPoint) controllerPoint->release();
        if (componentPoint) componentPoint->release();
        if (controllerStarted) controller->terminate();
        if (controller) controller->release();
        if (audio) audio->release();
        if (initialized) component->terminate();
        if (component) component->release();
    }
    bool start(double rate) {
        component = plugin->create();
        if (!component || component->initialize(&plugin->host) != kResultOk) return false;
        initialized = true;
        if (component->queryInterface(IAudioProcessor_iid, reinterpret_cast<void **>(&audio)) != kResultOk)
            return false;
        bool tal=kind==VstKind::Tal;
        const bool synth=kind==VstKind::Instrument;
        if (synth && (component->getBusCount(kAudio,kInput)!=0 ||
                      component->getBusCount(kEvent,kInput)<1)) return false;
        SpeakerArrangement inputs[] = {tal ? SpeakerArr::kStereo : SpeakerArr::kMono, SpeakerArr::kStereo};
        // Chorale's first auxiliary bus is the lead. Its next buses are the
        // separately pitched MIDI voices, in the same order as the held keys.
        std::vector<SpeakerArrangement> outputs(component->getBusCount(kAudio,kOutput),SpeakerArr::kEmpty);
        if (outputs.empty()) return false;
        outputs.front()=SpeakerArr::kStereo;
        outputBuses.resize(outputs.size());
        if (kind==VstKind::Chorale && outputs.size()>=6) {
            stems.resize(4);
            for (unsigned i=0;i<stems.size();++i) {
                outputs[i+2]=SpeakerArr::kStereo;
                auto &stem=stems[i];
                stem.channels={stem.samples[0].data(),stem.samples[1].data()};
                outputBuses[i+2].numChannels=2;
                outputBuses[i+2].channelBuffers32=stem.channels.data();
            }
        }
        if (audio->setBusArrangements(synth ? nullptr : inputs,synth ? 0 : tal ? 2 : 1,
                                     outputs.data(),outputs.size())!=kResultOk) {
            if (!synth) return false;
            outputs.front()=SpeakerArr::kMono;
            if (audio->setBusArrangements(nullptr,0,outputs.data(),outputs.size())!=kResultOk) return false;
            channels=1;
        }
        ProcessSetup setup{kRealtime, kSample32, blockSize, rate};
        if (audio->setupProcessing(setup) != kResultOk) return false;
        if ((!synth && component->activateBus(kAudio, kInput, 0, true) != kResultOk) ||
            (tal && component->activateBus(kAudio, kInput, 1, true) != kResultOk) ||
            component->activateBus(kAudio, kOutput, 0, true) != kResultOk)
            return false;
        for (unsigned i=0;i<stems.size();++i)
            if (component->activateBus(kAudio,kOutput,i+2,true)!=kResultOk) return false;
        if (component->getBusCount(kEvent,kInput)>0 &&
            component->activateBus(kEvent,kInput,0,true)!=kResultOk && synth) return false;
        active = component->setActive(true) == kResultOk;
        processing = active && audio->setProcessing(true) == kResultOk;
        if (!processing) return false;
        if (component->queryInterface(IEditController_iid,reinterpret_cast<void **>(&controller))!=kResultOk) {
            controller=plugin->controller(component);
            if (controller) {
                if (controller->initialize(&plugin->host)!=kResultOk) return false;
                controllerStarted=true;
            }
        }
        if (!controller && !synth) return false;
        // JUCE publishes the parameter list only once the two VST3 components connect.
        if (controllerStarted) {
            component->queryInterface(IConnectionPoint_iid,reinterpret_cast<void **>(&componentPoint));
            controller->queryInterface(IConnectionPoint_iid,reinterpret_cast<void **>(&controllerPoint));
            if (componentPoint && controllerPoint) {
                componentPoint->connect(controllerPoint);
                controllerPoint->connect(componentPoint);
            }
        }
        if (controller && !params.load(controller,tal) && !synth) return false;
        std::array<float,64> mic{}, wet{};
        return render(mic.data(),wet.data(),mic.size());
    }

    bool render(float *mic, float *wet, unsigned frames, Processor *synth=nullptr) {
        // In TAL's external carrier mode the instrument goes to main and
        // the singer to the auxiliary input. Never mix the dry synth into the desk.
        float *main[] = {mic, mic}, *aux[] = {silence.data(),silence.data()};
        if (synth) {
            if (!synth->render(nullptr,synthLeft.data(),frames)) return false;
            main[0]=synthLeft.data();
            main[1]=synth->channels==1 ? main[0] : synth->right.data();
            aux[0]=aux[1]=mic;
        }
        params.externalCarrier(synth!=nullptr);
        float *stereo[] = {wet, right.data()};
        AudioBusBuffers in[2];
        auto &out=outputBuses.front();
        for (auto &bus:outputBuses) bus.silenceFlags=0;
        out.numChannels = channels;
        in[0].channelBuffers32 = main;
        in[1].numChannels=2;
        in[1].channelBuffers32=aux;
        out.channelBuffers32 = stereo;
        ProcessData data;
        data.numSamples = frames;
        in[0].numChannels=kind==VstKind::Tal ? 2 : 1;
        data.numInputs=kind==VstKind::Instrument ? 0 : kind==VstKind::Tal ? 2 : 1;
        data.numOutputs = int32(outputBuses.size());
        data.inputs = data.numInputs ? in : nullptr;
        data.outputs = outputBuses.data();
        const float previousMode=params.polyMode ? params.polyMode->applied : 0;
        data.inputParameterChanges = params.collect();
        data.inputEvents = &notes;
        bool ok=audio->process(data)==kResultOk;
        notes.count=0;
        // Switching polyphony clears TAL's synth after it reads this block's
        // MIDI. Re-assert held keys on the next block, including a single sustained note.
        if (params.polyMode && params.polyMode->applied!=previousMode) notes.retrigger();
        // A host bypass returns the dry mic. This strip is a wet-only return.
        if (params.bypass && params.bypass->applied>=.5f) return false;
        return ok;
    }
};

ScoredVst::ScoredVst(VstKind kind) : kind(kind) {}
ScoredVst::~ScoredVst() = default;
bool ScoredVst::ready() const {
    return processor != nullptr;
}
void ScoredVst::prepare(double rate) {
    auto next = std::make_unique<Processor>(kind);
    processor = next->start(rate) ? std::move(next) : nullptr;
}
bool ScoredVst::loadInstrument(const char *path, double rate) {
    if (kind!=VstKind::Instrument) return false;
    auto next=std::make_unique<Processor>(kind,path);
    if (!next->start(rate)) return false;
    processor=std::move(next);
    return true;
}
bool ScoredVst::render(float *mic, float *wet, unsigned frames, float *side, ScoredVst *instrument) {
    if (!processor || frames>blockSize ||
        !processor->render(mic,wet,frames,instrument ? instrument->processor.get() : nullptr)) return false;
    if (side) for (unsigned i=0;i<frames;++i) {
        side[i]=.5f*(processor->right[i]-wet[i]);
        wet[i]+=side[i];
    }
    return true;
}

const float *ScoredVst::voiceStem(unsigned voice,unsigned channel) const {
    if (!processor || voice>=processor->stems.size() || channel>1) return nullptr;
    return processor->stems[voice].samples[channel].data();
}

int ScoredVst::parameterCount() const { return processor ? processor->params.list.size() : 0; }
const TalParameter *ScoredVst::parameter(int i) const {
    auto *p=processor ? processor->params.at(i) : nullptr;
    return p ? &p->meta : nullptr;
}
const char *ScoredVst::display(int i,float value) const {
    auto *p=parameter(i);
    String128 label{};
    if (!p || processor->controller->getParamStringByValue(p->id,value,label)!=kResultOk) return "";
    thread_local std::string result;
    result=utf8(label);
    return result.c_str();
}
void ScoredVst::setParameter(int i,float value) { if (processor) processor->params.set(i,value); }
Holdable *ScoredVst::dial(int i) const { return processor ? processor->params.at(i) : nullptr; }
void ScoredVst::notes(const std::bitset<128> &keys,unsigned offset) {
    if (processor) processor->notes.update(keys,offset);
}

int ScoredVst::parameterIndex(const char *name) const {
    for (int i=0;i<parameterCount();++i)
        if (!std::strcmp(parameter(i)->name,name)) return i;
    return -1;
}
bool ScoredVst::polyphonic() const {
    auto *mode=processor ? processor->params.polyMode : nullptr;
    return mode && mode->load() >= .5f;
}
unsigned ScoredVst::latency() const {
    return processor ? processor->audio->getLatencySamples() : 0;
}
