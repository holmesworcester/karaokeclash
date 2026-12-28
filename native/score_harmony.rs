// One Tunelet tracker and vocal-tract model per mic, shared by four scored readers.
use tunelet_harmony::{
    ControlEvent, MidiEvent, MultiVoiceMode, PrepareConfig, Processor, ProcessorConfig, SampleRate,
    TimedEvent,
};

// A fricative is one acoustic event even when several scored singers share a vowel.
// Align it with the formant stage, and admit only aperiodic high-band energy.
pub struct Diction {
    delay: Vec<f32>,
    owned: Vec<bool>,
    index: usize,
    highpass: [f32; 5],
    filter: [f32; 2],
    prev: [f32; 2],
    moments: [f32; 4],
    amount: f32,
    smooth: f32,
    dc: [f32; 2],
    dc_step: f32,
    envelope: f32,
}

impl Diction {
    fn new(hz: f32, latency: usize) -> Self {
        let w = 2. * std::f32::consts::PI * 3200. / hz;
        let c = w.cos();
        let a = w.sin() / std::f32::consts::SQRT_2;
        let b = (1. + c) / (2. * (1. + a));
        Self {
            delay: vec![0.; latency],
            owned: vec![false; latency],
            index: 0,
            highpass: [b, -2. * b, b, -2. * c / (1. + a), (1. - a) / (1. + a)],
            filter: [0.; 2],
            prev: [0.; 2],
            moments: [0.; 4],
            amount: 0.,
            smooth: 1. - (-1. / (0.003 * hz)).exp(),
            dc: [0.; 2],
            dc_step: 1. - (-2. * std::f32::consts::PI * 25. / hz).exp(),
            envelope: 0.,
        }
    }

    fn reset(&mut self) {
        self.delay.fill(0.);
        self.owned.fill(false);
        self.filter.fill(0.);
        self.prev.fill(0.);
        self.moments.fill(0.);
        self.dc.fill(0.);
        self.amount = 0.;
        self.envelope = 0.;
    }

    fn process(&mut self, input: f32, mut wet: [f32; 2], backing_gate: Option<bool>) -> [f32; 2] {
        // A consonant admitted at the microphone can arrive after its pitched
        // row has closed. Carry its eligibility on the same delay as its audio.
        let admitted = backing_gate.map_or(true, |on| {
            std::mem::replace(&mut self.owned[self.index], on)
        });
        let x = std::mem::replace(&mut self.delay[self.index], input);
        self.index = (self.index + 1) % self.delay.len();
        let [b0, b1, b2, a1, a2] = self.highpass;
        let high = b0 * x + self.filter[0];
        self.filter = [b1 * x - a1 * high + self.filter[1], b2 * x - a2 * high];
        for (avg, sample) in self.moments.iter_mut().zip([
            x * x,
            high * high,
            high * self.prev[0],
            high * self.prev[1],
        ]) {
            *avg += self.smooth * (sample - *avg);
        }
        self.prev = [high, self.prev[0]];
        let [total, power, lag1, lag2] = self.moments;
        let r1 = lag1 / (power + 1e-10);
        let r2 = lag2 / (power + 1e-10);
        // A pure tone is predictable from two samples, even high above the singer's range.
        let residual = 1. - r1 * r1 - (r2 - r1 * r1).powi(2) / (1. - r1 * r1).max(0.01);
        let hiss = ((power / (total + 1e-10) - 0.3) * 3.).clamp(0., 1.)
            * ((residual - 0.02) * 14.).clamp(0., 1.);
        self.amount += self.smooth * (hiss - self.amount);
        self.envelope = x.abs().max(self.envelope * (1. - self.smooth));
        let consonant = if admitted { high * self.amount } else { 0. };
        for (ch, y) in wet.iter_mut().enumerate() {
            // Remove the formant model's DC offset and fade its silent tail.
            self.dc[ch] += self.dc_step * (*y - self.dc[ch]);
            let voiced = if backing_gate == Some(false) { 0. } else { (*y - self.dc[ch]) * (1. - self.amount) };
            *y = (voiced + consonant) * (self.envelope * 100000.).min(1.);
        }
        wet
    }
}

pub struct Harmony {
    diction: Diction,
    dsp: Processor,
    notes: [i32; 4],
    backing_gate: Option<bool>,
}

#[no_mangle]
pub extern "C" fn score_harmony_new(hz: u32) -> *mut Harmony {
    let rate = match hz {
        48000 => SampleRate::Hz48000,
        44100 => SampleRate::Hz44100,
        _ => return std::ptr::null_mut(),
    };
    let mut cfg = ProcessorConfig::default();
    let voice = &mut cfg.resynthesis;
    voice.mode = MultiVoiceMode::Harmony;
    voice.stereo_output = true;
    voice.formant.enabled = true;
    voice.correction.enabled = false; // MIDI harmony already sets each reader's absolute pitch.
    voice.dry_mix = 0.;
    let dsp = match PrepareConfig::new(rate, 512).and_then(|p| Processor::new(p, cfg)) {
        Ok(dsp) => dsp,
        Err(_) => return std::ptr::null_mut(),
    };
    Box::into_raw(Box::new(Harmony {
        diction: Diction::new(hz as f32, dsp.latency_frames().max(1)),
        dsp,
        notes: [-1; 4],
        backing_gate: None,
    }))
}

#[no_mangle]
pub unsafe extern "C" fn score_harmony_free(ptr: *mut Harmony) {
    if !ptr.is_null() {
        drop(Box::from_raw(ptr));
    }
}

#[no_mangle]
pub unsafe extern "C" fn score_harmony_reset(h: &mut Harmony) {
    h.dsp.reset();
    h.diction.reset();
    h.notes.fill(-1);
}

#[no_mangle]
pub extern "C" fn score_backing_intervals(h: &mut Harmony, intervals: &[i32;4], mask: u32, retune_ms: f32, tune_lead: bool, sung: f32) {
    h.dsp.set_follow(sung.is_finite().then_some(sung));
    h.backing_gate = Some(intervals.iter().any(|&n| n != 128));
    h.dsp.set_backing_intervals(*intervals, mask, retune_ms, tune_lead);
}

#[no_mangle]
pub unsafe extern "C" fn score_harmony_render(
    h: &mut Harmony,
    notes: &[i32; 4],
    levels: &[[f32; 2]; 4],
    glide_ms: f32,
    jumped: bool,
    input_mid: *mut f32,
    side: *mut f32,
    frames: usize,
) {
    if input_mid.is_null() || side.is_null() || frames == 0 {
        return;
    }
    let mid = std::slice::from_raw_parts_mut(input_mid, frames);
    let side = std::slice::from_raw_parts_mut(side, frames);
    let safe_glide = if glide_ms.is_finite() { glide_ms.clamp(0., 240.) } else { 0. };
    let mut cfg = h.dsp.config();
    if cfg.resynthesis.harmony.portamento_ms != safe_glide {
        cfg.resynthesis.harmony.portamento_ms = safe_glide;
        let _ = h.dsp.set_config(cfg);
    }
    h.dsp.set_score_mix(*levels);
    let mut events = [TimedEvent {
        offset: 0,
        event: ControlEvent::Midi(MidiEvent::AllNotesOff),
    }; 8];
    let mut count = 0;
    for (i, &raw_key) in notes.iter().enumerate() {
        let key = if (0..=127).contains(&raw_key) { raw_key } else { -1 };
        if h.notes[i] == key {
            continue;
        }
        let channel = i as u8;
        // On a transport jump, release the displaced key before attacking its
        // replacement. Tunelet then snaps that reader while tied voices,
        // pitch history and the consonant delay continue through the join.
        if jumped && h.notes[i] >= 0 && key >= 0 {
            events[count].event = ControlEvent::Midi(MidiEvent::NoteOff {
                channel,
                note: h.notes[i] as u8,
            });
            count += 1;
        }
        if key >= 0 {
            events[count].event = ControlEvent::Midi(MidiEvent::NoteOn {
                channel,
                note: key as u8,
                velocity: 85,
            });
            count += 1;
        } else if h.notes[i] >= 0 {
            events[count].event = ControlEvent::Midi(MidiEvent::NoteOff {
                channel,
                note: h.notes[i] as u8,
            });
            count += 1;
        }
        h.notes[i] = key;
    }
    let (mut pcm, mut left, mut right) = ([0i16; 512], [0i16; 512], [0i16; 512]);
    let mut offset = 0;
    while offset < frames {
        let chunk = (frames - offset).min(512);
        for i in 0..chunk {
            let x = mid[offset + i];
            let clean = if x.is_finite() { x.clamp(-1., 1.) } else { 0. };
            pcm[i] = (32767. * clean).round() as i16;
        }
        let chunk_events = if offset == 0 { &events[..count] } else { &[] };
        if h.dsp
            .process_planar(
                &pcm[..chunk],
                &mut left[..chunk],
                &mut right[..chunk],
                chunk_events,
            )
            .is_err()
        {
            left[..chunk].fill(0);
            right[..chunk].fill(0);
        }
        for i in 0..chunk {
            let m = mid[offset + i];
            let clean = if m.is_finite() { m } else { 0. };
            let [l, r] = h.diction.process(
                clean,
                [left[i] as f32 / 32768., right[i] as f32 / 32768.],
                h.backing_gate,
            );
            mid[offset + i] = (l + r) * 0.5;
            side[offset + i] = (r - l) * 0.5;
        }
        offset += chunk;
    }
}

// Chorale mutes its MIDI readers on unvoiced audio. Share the desk's aligned
// consonant detector without sending any voiced samples through Tunelet.
#[no_mangle]
pub extern "C" fn score_diction_new(hz: u32, latency: u32) -> *mut Diction {
    Box::into_raw(Box::new(Diction::new(hz as f32, latency.max(1) as usize)))
}

#[no_mangle]
pub unsafe extern "C" fn score_diction_free(ptr: *mut Diction) {
    if !ptr.is_null() {
        drop(Box::from_raw(ptr));
    }
}

#[no_mangle]
pub extern "C" fn score_diction_reset(diction: &mut Diction) {
    diction.reset();
}

#[no_mangle]
pub unsafe extern "C" fn score_diction_process(
    diction: &mut Diction,
    mic: *const f32,
    mid: *mut f32,
    side: *mut f32,
    frames: usize,
) {
    for i in 0..frames {
        let m = *mid.add(i);
        let s = *side.add(i);
        let [l, r] = diction.process(*mic.add(i), [m - s, m + s], None);
        *mid.add(i) = (l + r) * 0.5;
        *side.add(i) = (r - l) * 0.5;
    }
}

// The lead uses Tunelet's single choir reader. Its retune control is the
// half-life of the pitch correction after a new target has been detected.
#[no_mangle]
pub extern "C" fn lead_tuner_new(hz: u32) -> *mut Processor {
    let rate = match hz {
        48000 => SampleRate::Hz48000,
        44100 => SampleRate::Hz44100,
        _ => return std::ptr::null_mut(),
    };
    let cfg = ProcessorConfig::default();
    match PrepareConfig::new(rate, 512).and_then(|p| Processor::new(p, cfg)) {
        Ok(dsp) => Box::into_raw(Box::new(dsp)),
        Err(_) => std::ptr::null_mut(),
    }
}

#[no_mangle]
pub unsafe extern "C" fn lead_tuner_free(ptr: *mut Processor) {
    if !ptr.is_null() {
        drop(Box::from_raw(ptr));
    }
}

#[no_mangle]
pub extern "C" fn lead_tuner_reset(dsp: &mut Processor) {
    dsp.reset();
}

// Tune to a recorded singer's pitch, a fractional MIDI note, instead of a scale.
// NaN puts the scale back in charge.
#[no_mangle]
pub extern "C" fn lead_tuner_follow(dsp: &mut Processor, note: f32) {
    dsp.set_follow(note.is_finite().then_some(note));
}

#[no_mangle]
pub unsafe extern "C" fn lead_tuner_render(dsp: &mut Processor, mask: u32, ms: f32,
                                            input: *mut f32, frames: usize) {
    if input.is_null() || frames == 0 {
        return;
    }
    let safe_ms = if ms.is_finite() { ms.clamp(0., 400.) } else { 40. };
    let mut cfg = dsp.config();
    let scale = tunelet_harmony::NoteMask::new(std::array::from_fn(|i| mask & (1 << i) != 0));
    let control = &mut cfg.resynthesis.correction;
    if control.notes != scale || control.retune_ms != safe_ms {
        control.notes = scale;
        control.retune_ms = safe_ms;
        let _ = dsp.set_config(cfg);
    }
    let signal = std::slice::from_raw_parts_mut(input, frames);
    let mut pcm = [0i16; 512];
    let mut offset = 0;
    while offset < frames {
        let chunk = (frames - offset).min(512);
        for i in 0..chunk {
            let x = signal[offset + i];
            let clean = if x.is_finite() { x.clamp(-1., 1.) } else { 0. };
            pcm[i] = (32767. * clean).round() as i16;
        }
        if dsp.process_mono_in_place(&mut pcm[..chunk], &[]).is_ok() {
            for i in 0..chunk {
                signal[offset + i] = pcm[i] as f32 / 32768.;
            }
        }
        offset += chunk;
    }
}
