#pragma once
#include <algorithm>
#include <array>
#include <cmath>

// Choose the vocal MIDI register from the mic's recent periodic sound. Analysis
// runs beside the wet signal with no lookahead and no extra audio buffering.
class VocalPitch {
    static constexpr int decimation=4, window=320, history=512, hopSize=96;
    std::array<float,history*2> samples{};
    unsigned write=0, phase=0, collected=0, hop=0;
    int singer=-1, candidate=-1;
    unsigned candidateFrames=0, unvoiced=0;
    float rate=0, filter=0, low=0, smooth=0;
    int minLag=0, maxLag=0;

    // Use a mid speaking register until the first reliable vowel in a phrase.
    static constexpr int initialSpeechNote=55;
    int speechNote=initialSpeechNote;
    unsigned quietFrames=0;
    float confidence=0, measured=-1;

    float estimate(int length, int stride) {
        confidence=0;
        const float *recent=samples.data()+write+history-length;
        float energy=0;
        for (int i=0;i<length;++i) energy+=recent[i]*recent[i];
        quietFrames=energy<length*1e-6f ? std::min(unsigned(rate),quietFrames+stride*decimation) : 0;
        if (quietFrames>rate/6) speechNote=initialSpeechNote;
        if (energy<length*1e-8f) return -1;
        std::array<float,192> corr{};
        std::array<float,192> strength{};
        float peak=0;
        for (int lag=minLag-1;lag<=maxLag+1;++lag) {
            const float *past=recent-lag;
            float dot=0, pastEnergy=0;
            for (int i=0;i<length;++i) {
                dot+=recent[i]*past[i];
                pastEnergy+=past[i]*past[i];
            }
            corr[lag]=dot/std::sqrt(std::max(1e-16f,energy*pastEnergy));
        }
        for (int lag=minLag;lag<=maxLag;++lag) {
            const float c=corr[lag], left=corr[lag-1], right=corr[lag+1];
            if (c<=left || c<=right) continue;
            const float delta=.5f*(right-left)/(2*c-left-right);
            strength[lag]=std::min(1.f,c+.25f*(right-left)*delta);
            peak=std::max(peak,strength[lag]);
        }
        // Resolve a strong upper harmonic using the agreement of the whole
        // waveform. Interpolate peaks before comparing non-integral periods.
        for (int lag=minLag;lag<=maxLag;++lag) {
            if (strength[lag]<std::max(.82f,.978f*peak)) continue;
            const float c=corr[lag], left=corr[lag-1], right=corr[lag+1];
            const float period=lag+.5f*(right-left)/(2*c-left-right);
            confidence=strength[lag];
            return 69.f+12.f*std::log2(rate/(decimation*period*440.f));
        }
        return -1;
    }
    void update(float pitch, unsigned step) {
        if (pitch<0) {
            // Keep the register through a consonant but reacquire after a breath.
            unvoiced=std::min(unsigned(rate),unvoiced+step);
            if (unvoiced>rate/6) { singer=-1; measured=-1; }
            candidate=-1;
            candidateFrames=0;
            return;
        }
        unvoiced=0;
        measured=pitch;
        const int note=std::lround(pitch);
        // Require sustained evidence for a large jump. Vibrato either side
        // of the same semitone boundary can still support the new octave.
        if (candidate<0 || std::abs(note-candidate)>1) candidateFrames=0;
        candidate=note;
        candidateFrames=std::min(unsigned(rate),candidateFrames+step);
        if (singer<0) singer=note;
        const float hold=std::abs(note-singer)>=8 ? rate/20 : rate/80;
        if (std::abs(pitch-singer)>.8f && candidateFrames>=hold) singer=note;
        speechNote=singer;
    }
public:
    // Tuning needs the fractional pitch. Keep the last vowel through consonants.
    float pitch() const { return measured; }
    float clarity() const { return confidence; }
    int speechRegister() const { return speechNote; }
    void prepare(float hz) {
        rate=hz;
        filter=1-std::exp(-2.f*3.14159265f*2500.f/hz);
        minLag=std::max(2,int(std::round(hz/(decimation*1050.f))));
        maxLag=std::min(190,int(std::round(hz/(decimation*65.f))));
        reset();
    }
    void reset() {
        samples.fill(0);
        quietFrames=0; confidence=0; measured=-1; speechNote=initialSpeechNote;
        write=phase=collected=hop=0;
        low=smooth=0;
        singer=candidate=-1;
        candidateFrames=unvoiced=0;
    }
    int observe(const float *mic,unsigned count, bool quickAttack=false) {
        for (unsigned i=0;i<count;++i) {
            low+=filter*(mic[i]-low);
            smooth+=filter*(low-smooth);
            if (++phase<decimation) continue;
            phase=0;
            samples[write]=samples[write+history]=smooth;
            write=(write+1)%history;
            collected=std::min(collected+1,unsigned(history));
            // Rubber Band needs an early target for the first vowel. Once
            // locked, use the full window for stable sustained notes.
            const bool acquiring=quickAttack && measured<0;
            const int stride=acquiring ? hopSize/2 : hopSize;
            if (++hop>=unsigned(stride)) {
                hop=0;
                const int length=acquiring ? window/2 : window;
                if (collected>=unsigned(length+maxLag+1))
                    update(estimate(length, stride), stride*decimation);
            }
        }
        return singer;
    }
};
