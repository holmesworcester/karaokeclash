// The recording is the master clock. All mic notes share its seek, pause and resume.
export function createLiveVox(recording, bankRoot) {
  const context = new AudioContext({ sampleRate: 24000 });
  const longSamples = new Map(), active = new Set();
  let notes = [], cursor = 0, shortBank, shortRequest, running = false, generation = 0;
  async function decode(file) {
    const response = await fetch(bankRoot + file);
    if (!response.ok) throw Error('Synth voice samples unavailable.');
    return context.decodeAudioData(await response.arrayBuffer());
  }
  function preload() {
    return shortRequest ??= decode('attacks.flac').then(buffer => shortBank = buffer).catch(error => {
      shortRequest = null;
      throw error;
    });
  }
  function sample(event) {
    if (event[1] - event[0] <= 65536 / 24000) return preload();
    const pitch = event[2];
    if (!longSamples.has(pitch))
      longSamples.set(pitch, decode(pitch + '.flac').catch(error => {
        longSamples.delete(pitch);
        throw error;
      }));
    return longSamples.get(pitch);
  }
  function stop() {
    generation++;
    for (const source of active) source.stop();
    active.clear();
    running = false;
  }
  function update() {
    if (!running || recording.paused || recording.seeking) return;
    const now = recording.currentTime, token = generation;
    while (cursor < notes.length && notes[cursor][0] < now + .35) {
      const e = notes[cursor++];
      if (e[1] <= now) continue;
      sample(e).then(buffer => {
        if (token !== generation || !running || recording.paused) return;
        const time = recording.currentTime, skip = Math.max(0, time - e[0]);
        const duration = e[1] - e[0] - skip;
        if (duration <= 0) return;
        const when = context.currentTime + Math.max(0, e[0] - time);
        const source = context.createBufferSource(), envelope = context.createGain(), pan = context.createStereoPanner();
        source.buffer = buffer;
        const level = e[3] / 110 * recording.volume * Number(!recording.muted);
        envelope.gain.setValueAtTime(skip ? level : 0, when);
        envelope.gain.linearRampToValueAtTime(level, when + Math.min(.002, duration / 3));
        envelope.gain.setValueAtTime(level, when + duration - Math.min(.003, duration / 3));
        envelope.gain.linearRampToValueAtTime(0, when + duration);
        pan.pan.value = (e[4] - 2) * .28;
        source.connect(envelope).connect(pan).connect(context.destination);
        active.add(source);
        source.onended = () => { active.delete(source); source.disconnect(); envelope.disconnect(); pan.disconnect(); };
        source.start(when, (buffer === shortBank ? e[2] * 65536 / 24000 : 0) + skip, duration);
      }).catch(() => {});
    }
  }
  function start() {
    stop();
    cursor = 0;
    while (cursor < notes.length && notes[cursor][1] <= recording.currentTime) cursor++;
    running = true;
    update();
  }
  for (const event of ['pause', 'waiting', 'seeking', 'ended']) recording.addEventListener(event, stop);
  recording.addEventListener('playing', start);
  recording.addEventListener('seeked', () => { if (!recording.paused) start(); });
  recording.addEventListener('timeupdate', update);
  return {
    preload, update, resume: () => context.resume(),
    setScore(events, startTime) {
      notes = events;
      if (recording.paused) stop();
      else start();
      return Promise.all(notes.filter(e => e[1] > startTime && e[0] < startTime + .35).map(sample));
    },
  };
}
