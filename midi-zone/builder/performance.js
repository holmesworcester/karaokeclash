// Saved in the same immutable draft as the three singer parts.
export function performanceEditor(load, changed) {
  const el = id => document.getElementById(id);
  const panel = el('desk-controls'), list = el('desk-knobs'), picker = el('desk-target');
  let draft, specs, input, generation = 0;
  const modes = {cc: ['absolute','twos','offset','sign'], note: ['toggle','momentary'], bend: ['absolute']};
  function field(parent, label, node) {
    const wrap = document.createElement('label');
    wrap.append(label, node);
    parent.append(wrap);
    return node;
  }
  function select(values, current, update) {
    const node = document.createElement('select');
    for (const [value, label] of values) node.add(new Option(label, value));
    node.value = current;
    node.onchange = () => update(node.value);
    return node;
  }
  function number(parent, label, value, min, max, update) {
    const n = document.createElement('input');
    Object.assign(n, {type:'number', min, max, value, step:'any'});
    n.onchange = () => {
      if (n.value && n.reportValidity()) { update(n.valueAsNumber); changed(); }
    };
    return field(parent, label, n);
  }
  function button(parent, label, act) {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = label; b.onclick = act; parent.append(b);
  }
  function release() {
    generation++;
    if (input) for (const port of input.inputs.values()) port.onmidimessage = null;
    input = null;
  }
  function setMapping(row, kind, channel = 1, key = 0) {
    if (kind) row.mapping = {source:['*',channel,kind,key],mode:modes[kind][0],min:0,max:1};
    else delete row.mapping;
    changed(); draw();
  }
  async function learn(row) {
    release();
    const token = generation;
    try {
      if (!navigator.requestMIDIAccess) throw Error('Enter the channel and key or CC below.');
      const midi = await navigator.requestMIDIAccess();
      if (token !== generation) return;
      input = midi;
      el('desk-feedback').textContent = input.inputs.size ? 'Move a knob or press a key.' : 'No MIDI input. Enter the assignment manually.';
      for (const port of input.inputs.values()) port.onmidimessage = ({data:[status, key, velocity]}) => {
        const kind = {9:'note',11:'cc',14:'bend'}[status >> 4];
        if (!kind || (kind === 'note' && !velocity)) return;
        release(); setMapping(row,kind,(status & 15)+1,kind === 'bend' ? 0 : key);
        el('desk-feedback').textContent = 'MIDI assignment captured.';
      };
    } catch (err) { el('desk-feedback').textContent = err.message; }
  }
  function draw() {
    if (!draft || !specs) return;
    const rows = draft.performanceControls || [];
    list.replaceChildren(); picker.replaceChildren();
    for (const [id,[caption]] of Object.entries(specs))
      if (!rows.some(r => r.id === id)) picker.add(new Option(caption,id));
    el('desk-add').disabled = !picker.length;
    for (const row of rows) {
      if (!specs[row.id]) continue;
      const [caption,min,max] = specs[row.id];
      const group = document.createElement('fieldset');
      group.className = 'fields';
      const legend = document.createElement('legend'); legend.textContent = caption; group.append(legend);
      number(group,'Start',row.value,min,max,v => row.value = v);
      const m = row.mapping;
      field(group,'MIDI',select([['','Unassigned'],['cc','CC'],['note','Key'],['bend','Pitch bend']],m?.source[2] || '',k => setMapping(row,k)));
      if (m) {
        const port = document.createElement('input');
        port.placeholder = 'Any input';
        port.title = 'Exact input port name shown in the desk MIDI Map';
        port.value = m.source[0] === '*' ? '' : m.source[0];
        port.onchange = () => {m.source[0] = port.value.trim() || '*'; changed();};
        field(group,'Input port',port);
        number(group,'Channel',m.source[1],1,16,v => m.source[1] = Math.round(v));
        if (m.source[2] !== 'bend') number(group,m.source[2] === 'cc' ? 'CC' : 'Key',m.source[3],0,127,v => m.source[3] = Math.round(v));
        field(group,'Mode',select(modes[m.source[2]].map(k => [k,({twos:"Two’s complement",offset:'Binary offset',sign:'Sign/magnitude'})[k] || k]),m.mode,k => {m.mode=k;changed();}));
        for (const k of ['min','max']) number(group,k+' %',100*m[k],0,100,v => m[k]=v/100);
      }
      button(group,'Learn',() => learn(row));
      button(group,'Remove',() => {release(); rows.splice(rows.indexOf(row),1);changed();draw();});
      list.append(group);
    }
  }
  panel.ontoggle = async () => {
    if (!panel.open) { release(); return; }
    try { specs ||= await load(); draw(); } catch (e) {el('desk-feedback').textContent = e.message;}
  };
  el('desk-add').onclick = () => {
    const id = picker.value;
    if (!id) return;
    (draft.performanceControls ||= []).push({id,value:specs[id][3]}); changed(); draw();
  };
  return value => { release(); draft=value; el('desk-feedback').textContent=''; draw(); };
}
