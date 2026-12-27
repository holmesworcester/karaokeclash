// Linux VST3 test instrument. A MIDI note turns on a sine, and the host's
// sole parameter moves the sine an octave. The test measures it through TAL.
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include <cmath>
#include <cstring>

using namespace Steinberg;
using namespace Steinberg::Vst;

class Tone final : public IComponent, public IAudioProcessor, public IEditController {
    uint32 refs=1;
    int pitch=-1;
    double phase=0, octave=0;
public:
    uint32 addRef() override { return ++refs; }
    uint32 release() override {
        uint32 left=--refs;
        if (!left) delete this;
        return left;
    }
    tresult queryInterface(const TUID id, void **out) override {
        if (!memcmp(id,IAudioProcessor_iid,16)) *out=static_cast<IAudioProcessor *>(this);
        else if (!memcmp(id,IEditController_iid,16)) *out=static_cast<IEditController *>(this);
        else if (!memcmp(id,IComponent_iid,16) || !memcmp(id,FUnknown_iid,16)) *out=static_cast<IComponent *>(this);
        else { *out=nullptr; return kNoInterface; }
        addRef();
        return kResultOk;
    }
    tresult initialize(FUnknown *) override { return kResultOk; }
    tresult terminate() override { return kResultOk; }
    tresult getControllerClassId(TUID) override { return kResultFalse; }
    tresult setIoMode(IoMode) override { return kResultOk; }
    int32 getBusCount(MediaType t, BusDirection d) override {
        return (t==kAudio && d==kOutput) || (t==kEvent && d==kInput);
    }
    tresult getBusInfo(MediaType,BusDirection,int32,BusInfo &) override { return kNotImplemented; }
    tresult getRoutingInfo(RoutingInfo &,RoutingInfo &) override { return kNotImplemented; }
    tresult activateBus(MediaType t,BusDirection d,int32 i,TBool) override {
        return getBusCount(t,d)==1 && i==0 ? kResultOk : kResultFalse;
    }
    tresult setActive(TBool) override { return kResultOk; }
    tresult setState(IBStream *) override { return kNotImplemented; }
    tresult getState(IBStream *) override { return kNotImplemented; }
    tresult setBusArrangements(SpeakerArrangement *,int32 n,SpeakerArrangement *out,int32 m) override {
        return n==0 && m==1 && *out==SpeakerArr::kStereo ? kResultOk : kResultFalse;
    }
    tresult getBusArrangement(BusDirection,int32,SpeakerArrangement &) override { return kNotImplemented; }
    tresult canProcessSampleSize(int32 size) override { return size==kSample32 ? kResultOk : kResultFalse; }
    uint32 getLatencySamples() override { return 0; }
    uint32 getTailSamples() override { return 0; }
    tresult setupProcessing(ProcessSetup &s) override { return s.sampleRate==48000 ? kResultOk : kResultFalse; }
    tresult setProcessing(TBool) override { return kResultOk; }
    tresult process(ProcessData &data) override {
        if (data.numInputs || data.numOutputs!=1 || !data.inputEvents) return kResultFalse;
        if (auto *changes=data.inputParameterChanges) {
            auto *queue=changes->getParameterData(0);
            int32 offset;
            if (queue && queue->getParameterId()==51) queue->getPoint(0,offset,octave);
        }
        auto *events=data.inputEvents;
        int index=0;
        Event e{};
        for (int i=0;i<data.numSamples;i++) {
            while (index<events->getEventCount() && events->getEvent(index,e)==kResultOk && e.sampleOffset<=i) {
                if (e.type==Event::kNoteOnEvent) pitch=e.noteOn.pitch;
                if (e.type==Event::kNoteOffEvent && e.noteOff.pitch==pitch) pitch=-1;
                ++index;
            }
            phase+=2*M_PI*440*std::exp2((pitch-69)/12.+octave)/48000;
            auto **out=data.outputs->channelBuffers32;
            out[0][i]=out[1][i]=pitch<0 ? 0 : .2*std::sin(phase);
        }
        return kResultOk;
    }
    tresult setComponentState(IBStream *) override { return kNotImplemented; }
    int32 getParameterCount() override { return 1; }
    tresult getParameterInfo(int32 i,ParameterInfo &info) override {
        if (i) return kInvalidArgument;
        info={};
        info.id=51;
        memcpy(info.title,u"Octave",sizeof(u"Octave"));
        return kResultOk;
    }
    tresult getParamStringByValue(ParamID,ParamValue,String128) override { return kNotImplemented; }
    tresult getParamValueByString(ParamID,TChar *,ParamValue &) override { return kNotImplemented; }
    ParamValue normalizedParamToPlain(ParamID,ParamValue v) override { return v; }
    ParamValue plainParamToNormalized(ParamID,ParamValue v) override { return v; }
    ParamValue getParamNormalized(ParamID) override { return octave; }
    tresult setParamNormalized(ParamID,ParamValue v) override { octave=v; return kResultOk; }
    tresult setComponentHandler(IComponentHandler *) override { return kResultOk; }
    IPlugView *createView(FIDString) override { return nullptr; }
};

class Factory final : public IPluginFactory {
public:
    tresult queryInterface(const TUID,void **) override { return kNoInterface; }
    uint32 addRef() override { return 1; }
    uint32 release() override { return 1; }
    tresult getFactoryInfo(PFactoryInfo *) override { return kNotImplemented; }
    int32 countClasses() override { return 1; }
    tresult getClassInfo(int32,PClassInfo *info) override {
        strcpy(info->category,kVstAudioEffectClass);
        strcpy(info->name,"Carrier test");
        return kResultOk;
    }
    tresult createInstance(FIDString,FIDString id,void **obj) override {
        if (memcmp(id,IComponent_iid,16)) return kNoInterface;
        *obj=static_cast<IComponent *>(new Tone);
        return kResultOk;
    }
};
extern "C" bool ModuleEntry(void *) { return true; }
extern "C" bool ModuleExit() { return true; }
extern "C" IPluginFactory *GetPluginFactory() { static Factory factory; return &factory; }
