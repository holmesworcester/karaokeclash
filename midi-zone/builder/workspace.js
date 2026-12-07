import { scrollList } from './scroll-list.js';
// Layout preferences belong to the operator's browser. They never change a saved song.
const el = (id) => document.getElementById(id);
const clamp = (v, min, max) => Math.max(min, Math.min(v, max));
export function preference(name, fallback) {
  try {
    return JSON.parse(localStorage.getItem('builder/' + name)) ?? fallback;
  } catch {
    return fallback;
  }
}
export function remember(name, value) {
  try {
    localStorage.setItem('builder/' + name, JSON.stringify(value));
  } catch {}
}
function drag(handle, begin) {
  handle.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    const move = begin(event);
    handle.setPointerCapture(event.pointerId);
    handle.onpointermove = move;
    handle.onlostpointercapture = () => {
      handle.onpointermove = null;
    };
  });
}

export function prepareWorkspace(report) {
  const panes = document.querySelector('.player-arrangement');
  const stage = panes.querySelector('.stage-column'),
    picks = el('picker');
  const arrange = panes.querySelector('.arrangement-view');
  const narrow = matchMedia('(max-width:859px)');
  const saved = preference('panels', {});
  const sizes = ['--stage', '--picks', '--stage-height', '--list-height', '--arrange-height'];
  for (const key of sizes)
    if (Number.isFinite(saved[key]))
      panes.style.setProperty(key, saved[key] + (key.endsWith('height') ? 'px' : '%'));
  function resize(index) {
    const mobile = narrow.matches;
    const panels = mobile ? [stage, arrange, picks] : [stage, picks, arrange];
    const a = panels[index].getBoundingClientRect(),
      b = panels[index + 1].getBoundingClientRect();
    const total = mobile ? a.height + b.height : a.width + b.width;
    const min = Math.min(mobile ? 150 : 160, total / 2);
    function set(key, value, unit) {
      panes.style.setProperty(key, value + unit);
      saved[key] = value;
    }
    return (delta) => {
      const first = clamp((mobile ? a.height : a.width) + delta, min, total - min);
      if (mobile) {
        const heights = ['--stage-height', '--arrange-height', '--list-height'];
        set(heights[index], first, 'px');
        set(heights[index + 1], total - first, 'px');
      } else {
        const w = panes.clientWidth;
        set(sizes[index], (100 * first) / w, '%');
        if (!index) set(sizes[1], (100 * (total - first)) / w, '%');
      }
      remember('panels', saved);
    };
  }
  panes.querySelectorAll('.divider').forEach((handle, i) => {
    const orient = () => handle.setAttribute('aria-orientation', narrow.matches ? 'horizontal' : 'vertical');
    orient();
    narrow.addEventListener('change', orient);
    drag(handle, (event) => {
      const axis = narrow.matches ? 'clientY' : 'clientX',
        start = event[axis],
        move = resize(i);
      return (next) => move(next[axis] - start);
    });
    handle.onkeydown = (e) => {
      const delta = { ArrowLeft: -24, ArrowRight: 24, ArrowUp: -24, ArrowDown: 24 }[e.key];
      if (delta) {
        e.preventDefault();
        resize(i)(delta);
      }
    };
  });
  const audience = el('karaoke');
  const exit = () => {
    audience.classList.remove('preview-overlay');
    el('preview-audience').focus();
  };
  async function preview() {
    if (document.fullscreenElement === audience) {
      await document.exitFullscreen();
      return;
    }
    if (audience.classList.contains('preview-overlay')) {
      exit();
      return;
    }
    try {
      if (audience.requestFullscreen && document.fullscreenEnabled) await audience.requestFullscreen();
      else {
        audience.classList.add('preview-overlay');
        audience.focus();
      }
    } catch (error) {
      report(error.message);
    }
  }
  audience.ondblclick = preview;
  el('preview-audience').onclick = preview;
  audience.onkeydown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      preview();
    }
    if (e.key === 'Escape' && audience.classList.contains('preview-overlay')) exit();
  };
}

const fields = [
  ['title', 'Song', 160],
  ['artist', 'Artist', 120],
  ['label', 'Section', 110],
  ['length', 'Bars', 65],
  ['fit', 'Length fit', 104],
  ['text', 'Lyrics', 300],
];
export function createChoiceList(choose, targetLength) {
  const box = el('sections'),
    header = el('pick-columns'),
    host = el('picker');
  let order = preference('column-order', []);
  if (!Array.isArray(order)) order = [];
  order = [...new Set([...order, ...fields.map((f) => f[0])])].filter((k) => fields.some((f) => f[0] === k));
  const widths = preference('column-widths', {});
  let rows = [],
    active,
    sort = '',
    direction = 1,
    dragging;
  const compare = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' }).compare;
  function get(r, k) {
    const bars = r.endBar - r.startBar;
    if (k === 'length') return Number.isFinite(bars) ? bars : '';
    if (k === 'fit') {
      const target = targetLength();
      return target && bars ? Math.round((100 * Math.min(bars, target)) / Math.max(bars, target)) + '%' : '—';
    }
    return r[k] || '';
  }
  function size() {
    host.style.setProperty(
      '--columns',
      order.map((k) => clamp(widths[k] || fields.find((f) => f[0] === k)[2], 50, 900) + 'px').join(' '),
    );
  }
  function reorder(key, target) {
    if (key === target || !order.includes(key) || !order.includes(target)) return;
    const to = order.indexOf(target);
    order.splice(order.indexOf(key), 1);
    order.splice(to, 0, key);
    remember('column-order', order);
    drawHeader();
    render();
  }
  function drawHeader() {
    size();
    header.replaceChildren();
    for (const key of order) {
      const label = fields.find((f) => f[0] === key)[1];
      const cell = document.createElement('div'),
        button = document.createElement('button'),
        grip = document.createElement('span');
      cell.className = 'column-heading';
      cell.dataset.field = key;
      button.textContent = label + (sort === key ? (direction === 1 ? ' ↑' : ' ↓') : '');
      button.title = 'Sort by ' + label + ' · drag to move';
      button.draggable = true;
      button.ondragstart = (e) => {
        dragging = key;
        e.dataTransfer.setData('text/plain', key);
      };
      button.ondragend = () => {
        dragging = null;
      };
      cell.ondragover = (e) => {
        if (dragging) e.preventDefault();
      };
      cell.ondrop = (e) => {
        e.preventDefault();
        reorder(dragging, key);
        dragging = null;
      };
      button.onkeydown = (e) => {
        if (e.altKey && ['ArrowLeft', 'ArrowRight'].includes(e.key)) {
          e.preventDefault();
          reorder(key, order[order.indexOf(key) + (e.key === 'ArrowLeft' ? -1 : 1)]);
          header.querySelector('[data-field="' + key + '"] button').focus();
        }
      };
      button.onclick = () => {
        direction = key === sort ? -direction : 1;
        sort = key;
        drawHeader();
        render();
        header.querySelector('[data-field="' + key + '"] button').focus();
      };
      grip.className = 'column-grip';
      grip.setAttribute('role', 'separator');
      grip.tabIndex = 0;
      grip.setAttribute('aria-label', 'Resize ' + label + ' column');
      grip.setAttribute('aria-orientation', 'vertical');
      function width(value) {
        widths[key] = clamp(value, 50, 900);
        size();
        remember('column-widths', widths);
      }
      drag(grip, (e) => {
        const w = cell.offsetWidth,
          x = e.clientX;
        return (next) => width(w + next.clientX - x);
      });
      grip.onkeydown = (e) => {
        if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
          e.preventDefault();
          width(cell.offsetWidth + (e.key === 'ArrowLeft' ? -16 : 16));
        }
      };
      cell.append(button, grip);
      header.append(cell);
    }
  }
  function highlight(source, section) {
    active = { source, section };
    let matched = false;
    for (const button of box.querySelectorAll('.result')) {
      const selected = button.dataset.song === source && button.dataset.section === section;
      button.setAttribute('aria-selected', String(selected));
      button.classList.toggle('selected', selected);
      button.tabIndex = selected ? 0 : -1;
      matched ||= selected;
    }
    if (!matched && box.firstElementChild) box.firstElementChild.tabIndex = 0;
  }
  const listing = scrollList(
    box,
    el('choices-end'),
    (row) => {
      const b = document.createElement('button');
      b.className = 'result';
      b.setAttribute('role', 'option');
      b.dataset.song = row.song;
      b.dataset.section = row.id;
      for (const k of order) {
        const v = document.createElement('span');
        v.textContent = get(row, k);
        v.title = v.textContent;
        b.append(v);
      }
      b.onclick = () => choose(row);
      const selected = row.song === active?.source && row.id === active?.section;
      b.classList.toggle('selected', selected);
      b.setAttribute('aria-selected', String(selected));
      b.tabIndex = selected ? 0 : -1;
      return b;
    },
    box.closest('.list-scroll'),
  );
  function render(preserveDepth = true) {
    const view = [...rows];
    if (sort) view.sort((a, b) => direction * compare(get(a, sort), get(b, sort)));
    listing.reset(view, preserveDepth);
    highlight(active?.source, active?.section);
  }
  box.onkeydown = (e) => {
    const b = e.target.closest('.result');
    if (!b) return;
    if (e.key === 'ArrowDown' && !b.nextElementSibling) listing.append();
    const target = {
      ArrowUp: b.previousElementSibling,
      ArrowDown: b.nextElementSibling,
      Home: box.firstElementChild,
      End: box.lastElementChild,
    }[e.key];
    if (target) {
      e.preventDefault();
      target.focus();
    }
  };
  drawHeader();
  return {
    set(value) {
      rows = value;
      box.closest('.list-scroll').scrollTop = 0;
      render(false);
    },
    render,
    highlight,
  };
}
