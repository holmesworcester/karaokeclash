const fallback = 'desk-clear';

export function foldVoice(draft, all) {
  let count = 0;
  for (const part of draft.parts) {
    if (!all && (part.voicePreset || draft.micVoices?.[part.mic])) continue;
    part.voicePreset = draft.globalVoice || fallback;
    count++;
  }
  return count;
}

export function voiceControls(catalog, context, dirty) {
  const element = (name) => document.getElementById('song-voice-' + name);
  const global = element('global'), on = element('global-on');
  const track = element('mic'), local = element('part'), status = element('effective');
  const lead = element('lead');
  lead.add(new Option('Natural voice', ''));
  track.add(new Option('Desk default (inherit)', ''));
  local.add(new Option('Use mic preset', ''));
  for (const preset of catalog) {
    for (const select of [global, track, lead, local]) select.add(new Option(preset.label, preset.id));
  }
  function refresh() {
    const {draft, mic, part} = context();
    global.value = draft.globalVoice || fallback;
    on.checked = !!draft.globalVoiceOn;
    track.value = draft.micVoices?.[mic] || '';
    lead.value = draft.micVoices?.[4] || '';
    track.dataset.controlId = 'song.mic.' + mic + '.voice';
    local.dataset.controlId = 'song.mic.' + mic + '.selected-part.voice';
    track.labels[0].firstChild.textContent = 'Mic ' + mic + ' preset';
    local.value = part?.voicePreset || '';
    local.disabled = !part;
    element('hear').disabled = !part;
    const id = on.checked ? global.value : local.value || track.value || fallback;
    const preset = catalog.find((p) => p.id === id);
    status.textContent = (on.checked ? 'Song override' : 'Mic ' + mic) + ' · ' + preset.label
      + ' · ' + preset.engine + '. ' + preset.source;
  }
  function edit(fn) {
    return () => { fn(context()); dirty(); refresh(); };
  }
  on.onchange = edit(({draft}) => { draft.globalVoiceOn = on.checked; });
  global.onchange = edit(({draft}) => { draft.globalVoice = global.value; });
  function setMic(draft, mic, value) {
    draft.micVoices ||= {};
    if (value) draft.micVoices[mic] = value;
    else delete draft.micVoices[mic];
  }
  track.onchange = edit(({draft, mic}) => setMic(draft, mic, track.value));
  lead.onchange = edit(({draft}) => setMic(draft, 4, lead.value));
  local.onchange = edit(({part}) => {
    if (local.value) part.voicePreset = local.value;
    else delete part.voicePreset;
  });
  for (const mode of ['all', 'defaults']) element('fold-' + mode).onclick = () => {
    const n = foldVoice(context().draft, mode === 'all');
    dirty(); refresh();
    status.textContent += ' Copied to ' + n + (n === 1 ? ' part.' : ' parts.');
  };
  return {refresh};
}
