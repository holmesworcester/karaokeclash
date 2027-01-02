"""Build the live data-driven Default Transitions Review Screen.

Writes `/mnt/storage/holmes-karaoke/tracks/default-transitions/index.html`,
which fetches `/karaoke/tracks/continuous-mix-review/review-manifest.json` and
`/karaoke/tracks/review-api/continuous-mix-review` live in the browser (`no-store`)
so all approvals, picks, and per-version comments stay 100% synced with
`continuous-mix-review` and `approval-queue` (zero split state).
"""
from __future__ import annotations

from pathlib import Path

OUT_DIR = Path("/mnt/storage/holmes-karaoke/tracks/default-transitions")
OUT_HTML = OUT_DIR / "index.html"

HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Karaoke Playground 4 · Default Transitions Review (T01–T17 + Forks)</title>
<style>
:root{
  color-scheme:dark;
  --pop:#caf68a;
  --cyan:#7ce8ff;
  --amber:#ffd089;
  --warn:#ffcda7;
  --purple:#d8c4ff;
  --sub:#b8b9c5;
  --muted:#84889c;
  --line:#2b2d38;
  --ink:#0f1014;
  --surface:#171820;
  --card:#121319;
  --inset:#0d0e13;
}
*{box-sizing:border-box}
body{margin:0;background:var(--ink);color:#f3f3f5;font:15px/1.46 system-ui,-apple-system,sans-serif}
main{width:min(1040px,95%);margin:clamp(20px,3.8vw,38px) auto 84px}
.mono,.eyebrow,.time,.num-pill,.ver-badge,.status-pill,.saved-ts{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.07em;color:var(--pop)}
.nav-links{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.nav-btn,.refresh-btn{display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:999px;background:#14161e;border:1px solid var(--line);color:var(--cyan);text-decoration:none;font:600 12px/1.35 ui-monospace,monospace;cursor:pointer;transition:.14s ease}
.nav-btn:hover,.refresh-btn:hover{border-color:var(--cyan);color:#fff}
.refresh-btn{color:#dfe1ea}
h1{font-size:clamp(26px,4.5vw,40px);line-height:1.06;letter-spacing:-.04em;margin:6px 0 8px}
.subtitle{margin:0 0 16px;color:var(--sub);max-width:80ch}
.progress-row{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin:12px 0 16px}
.progress-pill{display:inline-flex;align-items:center;gap:7px;padding:6px 13px;border-radius:999px;background:var(--surface);border:1px solid var(--line);font:600 12.5px/1.35 ui-monospace,monospace;color:#e4e6f0}
.progress-pill.is-approved{background:rgba(202,246,138,.12);border-color:rgba(202,246,138,.55);color:var(--pop)}
.progress-pill.is-good-enough{background:rgba(255,208,137,.12);border-color:rgba(255,208,137,.5);color:var(--amber)}
.progress-pill.is-pending{border-color:rgba(255,205,167,.35);color:var(--warn)}
.progress-pill.all-done{background:rgba(202,246,138,.16);border-color:rgba(202,246,138,.65);color:var(--pop)}
.progress-pill.forks{border-color:rgba(255,208,137,.35);color:var(--amber)}
.progress-pill.notes{border-color:rgba(216,196,255,.35);color:var(--purple)}
.toolbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;margin:14px 0 16px}
.filter-pills{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.pill-btn{border:1px solid var(--line);background:var(--surface);color:#d4d6e0;cursor:pointer;font:600 13px system-ui,sans-serif;padding:7px 13px;border-radius:999px;transition:.14s ease}
.pill-btn:hover{border-color:#4d5166;color:#fff}
.pill-btn[aria-pressed=true]{background:var(--pop);border-color:var(--pop);color:var(--ink)}
.pill-btn.is-fork-filter[aria-pressed=true]{background:var(--amber);border-color:var(--amber);color:var(--ink)}
.search-input{flex:0 1 280px;min-width:200px;background:var(--surface);border:1px solid var(--line);border-radius:11px;color:#f3f3f5;font:13.5px system-ui,sans-serif;padding:8px 12px;outline:none}
.search-input:focus{border-color:var(--cyan)}
.search-input::placeholder{color:#74788b}
.banner-err{background:rgba(255,205,167,.12);border:1px solid rgba(255,205,167,.42);color:var(--warn);padding:12px 15px;border-radius:12px;margin:12px 0;display:none}
.cards-stack{display:flex;flex-direction:column;gap:16px}

/* Mainline & Fork Transition Cards */
.tx-card{background:var(--surface);border:1px solid var(--line);border-radius:18px;padding:clamp(15px,2.8vw,22px);transition:border-color .16s ease,box-shadow .16s ease}
.tx-card.is-done{border-color:rgba(202,246,138,.55);box-shadow:0 0 0 1px rgba(202,246,138,.15)}
.tx-card.is-good-enough{border-color:rgba(255,208,137,.58);box-shadow:0 0 0 1px rgba(255,208,137,.16)}
.tx-card.is-fork-card{border-color:rgba(255,208,137,.35);background:linear-gradient(180deg,rgba(255,208,137,.04),var(--surface) 44%)}
.tx-card.is-fork-card.is-done{border-color:rgba(202,246,138,.55)}
.tx-card.is-fork-card.is-good-enough{border-color:rgba(255,208,137,.65)}
.tx-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap}
.tx-title-col{display:flex;flex-direction:column;gap:5px;flex:1;min-width:240px}
.tx-badges{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.num-pill{font-size:11.5px;font-weight:700;letter-spacing:.06em;padding:2px 8px;border-radius:999px;background:rgba(202,246,138,.13);border:1px solid rgba(202,246,138,.45);color:var(--pop)}
.num-pill.is-fork{background:rgba(255,208,137,.14);border-color:rgba(255,208,137,.5);color:var(--amber)}
.ver-badge{font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;background:#1d202c;border:1px solid #363a4e;color:#d2d5e3}
.ver-badge.is-latest{background:rgba(202,246,138,.14);border-color:rgba(202,246,138,.5);color:var(--pop)}
.ver-badge.is-pick{background:rgba(124,232,255,.15);border-color:rgba(124,232,255,.5);color:var(--cyan)}
.ver-badge.is-done{background:rgba(202,246,138,.16);border-color:rgba(202,246,138,.55);color:var(--pop)}
.ver-badge.is-good-enough{background:rgba(255,208,137,.16);border-color:rgba(255,208,137,.58);color:var(--amber)}
.ver-badge.is-pending{background:rgba(255,205,167,.12);border-color:rgba(255,205,167,.35);color:var(--warn)}
.ver-badge.is-your-turn{background:rgba(124,232,255,.16);border-color:rgba(124,232,255,.65);color:var(--cyan)}
.ver-badge.is-agent-working{background:rgba(216,196,255,.14);border-color:rgba(216,196,255,.5);color:var(--purple)}
.tx-title{margin:0;font-size:clamp(17px,2.5vw,20px);letter-spacing:-.025em;line-height:1.25;color:#f6f7fb}
.tx-bars{font-size:12.5px;color:var(--muted)}
.archive-link{font:600 11.5px ui-monospace,monospace;color:var(--cyan);text-decoration:none;padding:5px 10px;border-radius:8px;border:1px solid #2c3040;background:#13151f;white-space:nowrap}
.archive-link:hover{border-color:var(--cyan);color:#fff}

.active-callout{margin-top:11px;padding:9px 13px;border-radius:0 10px 10px 0;background:var(--card);border-left:3px solid var(--pop);font-size:13.5px;color:#dfe2ec}
.tx-card.is-fork-card .active-callout{border-left-color:var(--amber)}
.active-callout .ac-label{font-weight:700;color:#fff;margin-bottom:2px}
.active-callout .ac-note{color:var(--sub);font-size:13px}

/* Player + Waveform Scrubber */
.player-row{display:flex;align-items:center;gap:10px;margin-top:13px;padding:10px 12px;border-radius:13px;background:var(--card);border:1px solid #242633}
.play-btn{border:0;background:var(--pop);color:var(--ink);width:42px;height:42px;border-radius:50%;display:grid;place-items:center;cursor:pointer;flex:none;transition:transform .1s ease,background .14s ease}
.play-btn:hover{transform:scale(1.04)}
.play-btn.is-playing{background:var(--cyan)}
.play-btn svg{width:19px;height:19px;fill:currentColor}
.skip-btn{border:1px solid #2e3242;background:#161823;color:#cdd0de;cursor:pointer;font:600 11.5px ui-monospace,monospace;padding:6px 8px;border-radius:8px;flex:none}
.skip-btn:hover{border-color:var(--cyan);color:#fff}
.scrub-box{position:relative;flex:1;height:44px;min-width:120px;display:flex;align-items:center}
.scrub-canvas{position:absolute;inset:0;width:100%;height:100%;border-radius:8px;pointer-events:none}
.scrub-range{position:relative;z-index:2;width:100%;height:44px;margin:0;appearance:none;-webkit-appearance:none;background:transparent;cursor:pointer;opacity:.01}
.time{font-size:12px;color:#dfe2ec;min-width:84px;text-align:right;white-space:nowrap}
.audio-err{color:var(--warn);font-size:12.5px;margin-top:6px;display:none}

/* Active Version Comment Box */
.active-comment-box{margin-top:12px;padding:10px 12px;border-radius:12px;background:var(--card);border:1px solid #242736}
.ac-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.ac-title{font:600 11px/1.3 ui-monospace,monospace;letter-spacing:.06em;text-transform:uppercase;color:#9398ae}
.ac-controls{display:flex;gap:8px;align-items:flex-start;flex-wrap:wrap}
.vc-textarea{flex:1;min-width:220px;min-height:42px;max-height:140px;resize:vertical;background:var(--inset);border:1px solid #2b2e3d;border-radius:9px;color:#f3f3f5;font:13.5px/1.4 system-ui,sans-serif;padding:8px 10px;outline:none}
.vc-textarea:focus{border-color:var(--pop)}
.vc-textarea::placeholder{color:#6f7386}
.save-btn{border:1px solid #35394a;background:#171a26;color:#e3e5ef;cursor:pointer;font:600 12.5px system-ui,sans-serif;padding:8px 12px;border-radius:9px;white-space:nowrap}
.save-btn:hover{border-color:var(--cyan);color:#fff}
.save-status{font:600 11.5px ui-monospace,monospace;color:var(--pop);white-space:nowrap}
.save-status.is-err{color:var(--warn)}
.saved-ts{font-size:11px;color:#858a9f}

/* Section Review Bar */
.review-bar{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin-top:12px;padding-top:12px;border-top:1px solid #252836}
.approve-btn{border:1px solid #3a3e4f;background:#151822;color:#e4e6f0;cursor:pointer;font:700 13px system-ui,sans-serif;padding:8px 14px;border-radius:10px;white-space:nowrap;transition:.14s ease}
.approve-btn:hover{border-color:var(--pop);color:#fff}
.approve-btn[aria-pressed=true]{background:rgba(202,246,138,.18);border-color:rgba(202,246,138,.7);color:var(--pop)}
.good-enough-btn{border:1px solid #4a4130;background:#181612;color:#e8dcc2;cursor:pointer;font:700 13px system-ui,sans-serif;padding:8px 13px;border-radius:10px;white-space:nowrap;transition:.14s ease}
.good-enough-btn:hover{border-color:var(--amber);color:#fff}
.good-enough-btn[aria-pressed=true]{background:rgba(255,208,137,.2);border-color:rgba(255,208,137,.78);color:var(--amber)}
.sec-note-input{flex:1;min-width:190px;background:var(--inset);border:1px solid #2a2d3a;border-radius:9px;color:#f3f3f5;font:13.5px system-ui,sans-serif;padding:8px 11px;outline:none}
.sec-note-input:focus{border-color:var(--cyan)}
.sec-note-input::placeholder{color:#727688}

/* Alternates & Versions Drawer */
.alt-drawer-wrap{margin-top:11px}
.alt-toggle-btn{display:inline-flex;align-items:center;gap:8px;border:1px solid #2e3242;background:#13151e;color:#cfd2e0;cursor:pointer;font:600 12.5px ui-monospace,monospace;padding:6px 12px;border-radius:9px;transition:.14s ease}
.alt-toggle-btn:hover{border-color:var(--cyan);color:#fff}
.alt-toggle-btn[aria-expanded=true]{border-color:rgba(124,232,255,.5);color:var(--cyan);background:rgba(124,232,255,.07)}
.alt-drawer{margin-top:10px;padding:12px;border-radius:13px;background:#101218;border:1px solid #252836;display:none;flex-direction:column;gap:10px}
.alt-drawer.is-open{display:flex}
.alt-group-label{font:700 11px/1.3 ui-monospace,monospace;letter-spacing:.07em;text-transform:uppercase;color:#8c91a6;margin-top:2px}
.alt-row{display:flex;flex-direction:column;gap:7px;padding:9px 11px;border-radius:10px;background:#151721;border:1px solid #252938;transition:border-color .14s ease}
.alt-row.is-active{border-color:rgba(202,246,138,.6);background:rgba(202,246,138,.05)}
.alt-row.has-comment{border-color:rgba(124,232,255,.4)}
.alt-row-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.alt-audition-btn{border:1px solid #35394c;background:#1c1f2c;color:#e6e8f2;cursor:pointer;font:600 12px system-ui,sans-serif;padding:5px 10px;border-radius:8px;white-space:nowrap}
.alt-audition-btn:hover{border-color:var(--pop);color:#fff}
.alt-row.is-active .alt-audition-btn{background:var(--pop);border-color:var(--pop);color:var(--ink)}
.alt-pick-btn{border:1px solid rgba(124,232,255,.4);background:rgba(124,232,255,.08);color:var(--cyan);cursor:pointer;font:600 11.5px ui-monospace,monospace;padding:4px 9px;border-radius:7px;white-space:nowrap;margin-left:auto}
.alt-pick-btn:hover{background:rgba(124,232,255,.18);color:#fff}
.alt-pick-btn.is-picked{background:rgba(202,246,138,.15);border-color:rgba(202,246,138,.55);color:var(--pop)}
.alt-label{font-weight:600;font-size:13.5px;color:#eef0f8;flex:1;min-width:180px}
.alt-note{font-size:12.5px;color:var(--muted)}
.alt-comment-row{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.alt-comment-input{flex:1;min-width:190px;background:var(--inset);border:1px solid #2b2e3d;border-radius:8px;color:#f3f3f5;font:13px system-ui,sans-serif;padding:6px 10px;outline:none}
.alt-comment-input:focus{border-color:var(--pop)}

/* Inline Attached Fork Branch Wrapper */
.fork-attach-wrap{margin-top:10px;padding-left:14px;border-left:2px dashed rgba(255,208,137,.45)}
.fork-attach-btn{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;width:100%;text-align:left;border:1px solid rgba(255,208,137,.42);background:rgba(255,208,137,.08);color:var(--amber);cursor:pointer;font:600 13px system-ui,sans-serif;padding:9px 14px;border-radius:12px;transition:.14s ease}
.fork-attach-btn:hover{background:rgba(255,208,137,.15);color:#fff}
.fork-attach-btn[aria-expanded=true]{border-bottom-left-radius:4px;border-bottom-right-radius:4px}
.fork-attach-body{margin-top:8px;display:none}
.fork-attach-body.is-open{display:block}
.empty{background:var(--surface);border:1px dashed var(--line);border-radius:16px;padding:34px;text-align:center;color:var(--sub)}
.footer-note{margin-top:26px;font-size:12.5px;color:var(--muted);padding:4px}
@media (max-width:640px){
  .player-row{flex-wrap:wrap}
  .time{width:100%;text-align:left}
  .fork-attach-wrap{padding-left:8px}
}
</style>
</head>
<body>
<main>
  <div class="topbar">
    <div class="eyebrow">KARAOKE PLAYGROUND 4 &nbsp;/&nbsp; DEFAULT TRANSITIONS REVIEW</div>
    <nav class="nav-links" aria-label="Quick navigation">
      <a class="nav-btn" href="/karaoke/tracks/approval-queue/">← Approval Queue</a>
      <a class="nav-btn" href="/karaoke/tracks/long-drive-matrix/">Long Drive Matrix</a>
      <a class="nav-btn" href="/karaoke/tracks/continuous-mix-review/">Full Mix Archive</a>
      <button type="button" class="refresh-btn" id="refresh-btn">↻ Refresh</button>
    </nav>
  </div>
  <h1>Default Transitions (T01–T17)</h1>
  <p class="subtitle">Review every mainline default transition in exact setlist order — live waveform scrubbing, seamless mid-playback alternate switching, per-version comments, and inline alternate branch transitions (<code>fork01</code>–<code>fork03</code>). 100% live-synced with <code>continuous-mix-review</code> and <code>approval-queue</code>.</p>

  <div class="banner-err" id="error-banner"></div>

  <div class="progress-row">
    <span class="progress-pill" id="pill-your-turn" style="border-color:rgba(124,232,255,.55);color:var(--cyan);cursor:pointer" title="Click to show only items waiting on you">🎯 0 Your Turn</span>
    <span class="progress-pill notes" id="pill-agent-working" style="cursor:pointer" title="Click to show items where the agent is working on your feedback">🛠️ 0 Agent Working</span>
    <span class="progress-pill is-approved" id="pill-approved">0 Approved</span>
    <span class="progress-pill is-good-enough" id="pill-good-enough">0 Good Enough (Revisit)</span>
    <span class="progress-pill is-pending" id="pill-pending">18 Pending / 18</span>
    <span class="progress-pill forks" id="pill-forks">0 / 2 alternate forks cleared</span>
    <span class="progress-pill notes" id="pill-notes">0 comments saved</span>
  </div>

  <div class="toolbar">
    <div class="filter-pills" role="group" aria-label="Transition filter">
      <button type="button" class="pill-btn" data-filter="your-turn" aria-pressed="false" id="btn-filter-your-turn">🎯 Your Turn (Ready for You)</button>
      <button type="button" class="pill-btn" data-filter="agent-working" aria-pressed="false" id="btn-filter-agent-working">🛠️ Agent Working</button>
      <button type="button" class="pill-btn" data-filter="needs-approval" aria-pressed="false" id="btn-filter-not-good">Not Good Enough Yet</button>
      <button type="button" class="pill-btn" data-filter="default" aria-pressed="true">All Default (18)</button>
      <button type="button" class="pill-btn is-fork-filter" data-filter="good-enough" aria-pressed="false">Good Enough (Revisit)</button>
      <button type="button" class="pill-btn is-fork-filter" data-filter="with-forks" aria-pressed="false">With Alternate Forks</button>
      <button type="button" class="pill-btn is-fork-filter" data-filter="forks-only" aria-pressed="false">Alternate Forks Only (1)</button>
    </div>
    <input type="search" class="search-input" id="search-input" placeholder="Search transition, song, or note…" aria-label="Search transitions">
  </div>

  <div class="cards-stack" id="cards-root">
    <div class="empty">Loading live transitions manifest &amp; review state…</div>
  </div>

  <div class="footer-note">
    Live data from <code>/karaoke/tracks/continuous-mix-review/review-manifest.json</code> and <code>/karaoke/tracks/review-api/continuous-mix-review</code>. All approvals, picks, and comments write directly to <code>continuous-mix-review.json</code>.
  </div>
</main>

<script>
const MANIFEST_URL = '/karaoke/tracks/continuous-mix-review/review-manifest.json';
const REVIEW_API = '/karaoke/tracks/review-api/continuous-mix-review';

// Exact mainline setlist order (promoting Teardrop -> All Of The Lights `fork02` right between Two Weeks -> Teardrop `t11` and AOTL -> No Scrubs `t12`!)
const MAINLINE_ORDER = [
  't01', 't02', 't03', 't04', 't05', 't06', 't07', 't08', 't09', 't10',
  't11', 'fork02', 't12', 't13', 't14', 't15', 't16', 't17',
];
const MAINLINE_SET = new Set(MAINLINE_ORDER);
const ALT_FORK_SET = new Set(['fork01']);

// Inline branch attachments: alternate fork transitions shown right under their mainline branch point
const FORK_ATTACHMENTS = {
  t05: { forkId: 'fork01', hint: 'Branch after Around the World → Girls / Be a Man → Teardrop' },
};

function getMainlineAndForks() {
  const byId = Object.fromEntries(manifestItems.map(it => [it.id, it]));
  const defaults = MAINLINE_ORDER.map(id => byId[id]).filter(Boolean);
  const forks = manifestItems.filter(it => ALT_FORK_SET.has(it.id));
  return { byId, defaults, forks };
}

const VALID_FILTERS = new Set(['your-turn', 'agent-working', 'default', 'needs-approval', 'good-enough', 'with-forks', 'forks-only']);
const ICONS = {
  play: '<path d="M7 4v16l13-8z"/>',
  pause: '<path d="M5 4h5v16H5zm9 0h5v16h-5z"/>',
};

let manifestItems = [];
let reviewItems = {};
let activeFilter = 'default';
let searchQuery = '';
const activePlayers = new Set();
const openAltDrawers = new Set();
const openForkDrawers = new Set();
const cardActiveOpt = {}; // secId -> currently selected option key

function fmtTime(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '0:00';
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

function fmtTs(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function esc(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function showError(msg) {
  const b = document.getElementById('error-banner');
  if (!msg) { b.style.display = 'none'; b.textContent = ''; return; }
  b.textContent = msg;
  b.style.display = 'block';
}

function readInitialFilter() {
  let q = new URLSearchParams(window.location.search).get('filter') || '';
  if (q === 'needs-approval-uncommented' || q === 'uncommented') q = 'your-turn';
  return VALID_FILTERS.has(q) ? q : 'default';
}

function setFilter(next, pushUrl = true) {
  if (next === 'needs-approval-uncommented' || next === 'uncommented') next = 'your-turn';
  activeFilter = VALID_FILTERS.has(next) ? next : 'default';
  document.querySelectorAll('.filter-pills .pill-btn').forEach(btn => {
    btn.setAttribute('aria-pressed', String(btn.dataset.filter === activeFilter));
  });
  if (pushUrl) {
    const url = new URL(window.location.href);
    if (activeFilter === 'default') url.searchParams.delete('filter');
    else url.searchParams.set('filter', activeFilter);
    window.history.replaceState(null, '', url.toString());
  }
  if (activeFilter === 'with-forks') {
    Object.values(FORK_ATTACHMENTS).forEach(a => openForkDrawers.add(a.forkId));
  }
  renderAll();
}

function defaultOptionFor(sec) {
  const opts = sec.options || [];
  if (!opts.length) return null;
  const saved = reviewItems[sec.id];
  if (saved && typeof saved.pick === 'string') {
    const picked = opts.find(o => o.key === saved.pick);
    if (picked && picked.latest) return picked;
  }
  return opts.find(o => o.latest) || opts[0];
}

function selectedOptionFor(sec) {
  const opts = sec.options || [];
  const chosenKey = cardActiveOpt[sec.id];
  if (chosenKey) {
    const found = opts.find(o => o.key === chosenKey);
    if (found) return found;
  }
  const def = defaultOptionFor(sec);
  if (def) cardActiveOpt[sec.id] = def.key;
  return def;
}

function resolveStatus(entry) {
  if (!entry || typeof entry !== 'object') return 'pending';
  if (entry.status === 'good_enough' || entry.status === 'approved' || entry.status === 'pending') {
    return entry.status;
  }
  return entry.done ? 'approved' : 'pending';
}

function sectionStatus(secId) {
  return resolveStatus(reviewItems[secId]);
}

function statusBadgeInfo(st) {
  if (st === 'approved') return { cls: 'is-done', text: '✓ Approved' };
  if (st === 'good_enough') return { cls: 'is-good-enough', text: '~ Good enough · revisit later' };
  return { cls: 'is-pending', text: 'Needs Review' };
}

function sectionNote(secId) {
  return (reviewItems[secId] && typeof reviewItems[secId].note === 'string') ? reviewItems[secId].note : '';
}

function sectionUpdatedAt(secId) {
  return (reviewItems[secId] && typeof reviewItems[secId].updatedAt === 'string') ? reviewItems[secId].updatedAt : '';
}

function versionNote(secId, optKey) {
  const entry = reviewItems[`${secId}__${optKey}`];
  return (entry && typeof entry.note === 'string') ? entry.note : '';
}

function versionUpdatedAt(secId, optKey) {
  const entry = reviewItems[`${secId}__${optKey}`];
  return (entry && typeof entry.updatedAt === 'string') ? entry.updatedAt : '';
}

// Who is the blocker for this section?
// - 'approved' / 'good_enough': cleared
// - 'agent': pending AND you already left a comment on one of the latest option(s) (or a fresh section note after latestPublishedAt)
// - 'holmes': pending AND brand-new latest option(s) have ZERO comments yet -> READY FOR YOU!
function blockerState(sec) {
  const st = sectionStatus(sec.id);
  if (st === 'approved' || st === 'good_enough') return st;
  const opts = sec.options || [];
  const latestOpts = opts.filter(o => o.latest);
  const checkOpts = latestOpts.length ? latestOpts : opts.slice(0, 1);
  if (checkOpts.some(o => versionNote(sec.id, o.key).trim())) return 'agent';
  if (sectionNote(sec.id).trim()) {
    if (!checkOpts.length) return 'agent';
    const secTs = sectionUpdatedAt(sec.id);
    const pubTs = sec.latestPublishedAt || '';
    if (secTs && pubTs && secTs > pubTs) return 'agent';
  }
  return 'holmes';
}

function statusBadgeInfoForSection(sec) {
  const b = blockerState(sec);
  if (b === 'approved') return { cls: 'is-done', text: '✓ Approved' };
  if (b === 'good_enough') return { cls: 'is-good-enough', text: '~ Good enough · revisit later' };
  if (b === 'agent') return { cls: 'is-agent-working', text: '🛠️ Agent Working (commented)' };
  return { cls: 'is-your-turn', text: '🎯 Your Turn · Ready to Review' };
}

function hasAnyCommentOnSectionOrActive(sec) {
  return blockerState(sec) === 'agent';
}

function countAlternateComments(sec, excludeKey) {
  return (sec.options || []).filter(o => o.key !== excludeKey && versionNote(sec.id, o.key).trim()).length;
}

function pauseAllExcept(keepAudio) {
  activePlayers.forEach(a => {
    if (a !== keepAudio && !a.paused) a.pause();
  });
}

async function postReview(payload) {
  const res = await fetch(REVIEW_API, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error('HTTP ' + res.status);
  const doc = await res.json();
  if (doc && doc.items) reviewItems = doc.items;
  updateProgressPills();
  return (doc && doc.items && doc.items[payload.id]) || {};
}

// Deterministic decorative waveform bars per option key so canvas scrubber looks crisp immediately
function synthWaveBars(seedStr, count = 110) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < seedStr.length; i++) {
    h ^= seedStr.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  const bars = [];
  for (let i = 0; i < count; i++) {
    h = (Math.imul(h, 1664525) + 1013904223) >>> 0;
    const u = (h >>> 8) / 16777216;
    const env = 0.35 + 0.65 * Math.sin(Math.PI * (i + 0.5) / count);
    const beat = (i % 7 === 0) ? 1.18 : 0.92;
    bars.push(Math.max(12, Math.min(96, Math.round((22 + u * 66) * env * beat))));
  }
  return bars;
}

function updateProgressPills() {
  const { defaults, forks } = getMainlineAndForks();
  const allShown = [...defaults, ...forks];
  const yourTurnAll = allShown.filter(it => blockerState(it) === 'holmes').length;
  const agentWorkingAll = allShown.filter(it => blockerState(it) === 'agent').length;
  const defApproved = defaults.filter(it => sectionStatus(it.id) === 'approved').length;
  const defGood = defaults.filter(it => sectionStatus(it.id) === 'good_enough').length;
  const defPending = defaults.length - defApproved - defGood;
  const forkApproved = forks.filter(it => sectionStatus(it.id) === 'approved').length;
  const forkGood = forks.filter(it => sectionStatus(it.id) === 'good_enough').length;

  const pYT = document.getElementById('pill-your-turn');
  if (pYT) pYT.textContent = `🎯 ${yourTurnAll} Your Turn`;
  const pAW = document.getElementById('pill-agent-working');
  if (pAW) pAW.textContent = `🛠️ ${agentWorkingAll} Agent Working`;
  const bYT = document.getElementById('btn-filter-your-turn');
  if (bYT) bYT.textContent = `🎯 Your Turn (${yourTurnAll})`;
  const bAW = document.getElementById('btn-filter-agent-working');
  if (bAW) bAW.textContent = `🛠️ Agent Working (${agentWorkingAll})`;
  const bNG = document.getElementById('btn-filter-not-good');
  if (bNG) bNG.textContent = `Not Good Enough Yet (${yourTurnAll + agentWorkingAll})`;

  const pApp = document.getElementById('pill-approved');
  pApp.textContent = `${defApproved} Approved`;
  pApp.classList.toggle('all-done', defaults.length > 0 && defApproved === defaults.length);

  document.getElementById('pill-good-enough').textContent = `${defGood} Good Enough (Revisit)`;
  document.getElementById('pill-pending').textContent = `${defPending} Pending / ${defaults.length}`;

  const pFork = document.getElementById('pill-forks');
  const forkCleared = forkApproved + forkGood;
  pFork.textContent = forkGood > 0
    ? `${forkApproved} approved · ${forkGood} good enough / ${forks.length} forks`
    : `${forkApproved} / ${forks.length} alternate forks approved`;
  pFork.classList.toggle('all-done', forks.length > 0 && forkCleared === forks.length && forkGood === 0);

  let noteCount = 0;
  const allowedIds = new Set([...defaults, ...forks].map(it => it.id));
  for (const [k, v] of Object.entries(reviewItems)) {
    const base = k.split('__')[0];
    if (allowedIds.has(base) && v && typeof v.note === 'string' && v.note.trim()) {
      noteCount++;
    }
  }
  document.getElementById('pill-notes').textContent = `${noteCount} comment${noteCount === 1 ? '' : 's'} saved`;
}

function buildTransitionCard(sec, { isFork = false } = {}) {
  const initStatus = sectionStatus(sec.id);
  const initBadge = statusBadgeInfoForSection(sec);
  const card = document.createElement('article');
  card.className = `tx-card${isFork ? ' is-fork-card' : ''}${initStatus === 'approved' ? ' is-done' : ''}${initStatus === 'good_enough' ? ' is-good-enough' : ''}`;
  card.id = `card-${sec.id}`;

  const opts = sec.options || [];
  let currentOpt = selectedOptionFor(sec);
  if (!currentOpt) return card;

  const numLabel = isFork ? sec.id.replace('fork', 'FORK ').toUpperCase() : sec.id.toUpperCase();

  card.innerHTML = `
    <div class="tx-head">
      <div class="tx-title-col">
        <div class="tx-badges">
          <span class="num-pill${isFork ? ' is-fork' : ''}">${esc(numLabel)}</span>
          <span class="ver-badge${currentOpt.latest ? ' is-latest' : ''}" data-active-ver></span>
          <span class="ver-badge is-pick" data-picked-pill style="display:none">Saved Pick</span>
          <span class="ver-badge ${initBadge.cls}" data-state-badge>${esc(initBadge.text)}</span>
        </div>
        <h2 class="tx-title">${esc(sec.title)}</h2>
        <div class="tx-bars">${esc(sec.bars || sec.theme || '')}</div>
      </div>
      <a class="archive-link" href="${esc(sec.url || ('/karaoke/tracks/continuous-mix-review/#' + sec.id))}">Open in Archive ↗</a>
    </div>

    <div class="active-callout">
      <div class="ac-label" data-ac-label></div>
      <div class="ac-note" data-ac-note></div>
    </div>

    <div class="player-row">
      <button type="button" class="play-btn" data-play aria-label="Play"><svg viewBox="0 0 24 24">${ICONS.play}</svg></button>
      <button type="button" class="skip-btn" data-skip="-5" title="Back 5 seconds">-5s</button>
      <button type="button" class="skip-btn" data-skip="5" title="Forward 5 seconds">+5s</button>
      <div class="scrub-box">
        <canvas class="scrub-canvas" data-canvas></canvas>
        <input type="range" class="scrub-range" data-scrub min="0" max="1" step="0.01" value="0" aria-label="Seek audio">
      </div>
      <div class="time" data-time>0:00 / 0:00</div>
    </div>
    <div class="audio-err" data-audio-err></div>

    <div class="active-comment-box">
      <div class="ac-head">
        <span class="ac-title" data-active-comment-title></span>
        <span class="saved-ts" data-active-comment-ts></span>
      </div>
      <div class="ac-controls">
        <textarea class="vc-textarea" data-active-comment-input placeholder="Leave a comment on this active version… (Ctrl/Cmd+Enter or blur to save)"></textarea>
        <button type="button" class="save-btn" data-active-comment-save>Save</button>
        <span class="save-status" data-active-comment-status aria-live="polite"></span>
      </div>
    </div>

    <div class="review-bar">
      <button type="button" class="good-enough-btn" data-good-enough aria-pressed="${initStatus === 'good_enough'}">~ Good enough</button>
      <button type="button" class="approve-btn" data-approve aria-pressed="${initStatus === 'approved'}">✓ Approved</button>
      <input type="text" class="sec-note-input" data-sec-note value="${esc(sectionNote(sec.id))}" placeholder="Overall transition note (optional)…" aria-label="Overall transition note">
      <button type="button" class="save-btn" data-sec-save>Save Note</button>
      <span class="save-status" data-sec-status aria-live="polite">${initStatus !== 'pending' || sectionNote(sec.id).trim() ? 'Saved ✓' : ''}</span>
    </div>

    <div class="alt-drawer-wrap" data-alt-wrap>
      <button type="button" class="alt-toggle-btn" data-alt-toggle aria-expanded="false"></button>
      <div class="alt-drawer" data-alt-drawer></div>
    </div>
  `;

  // Audio player state
  const audio = new Audio();
  audio.preload = 'metadata';
  activePlayers.add(audio);

  const playBtn = card.querySelector('[data-play]');
  const playSvg = playBtn.querySelector('svg');
  const scrub = card.querySelector('[data-scrub]');
  const canvas = card.querySelector('[data-canvas]');
  const timeEl = card.querySelector('[data-time]');
  const errEl = card.querySelector('[data-audio-err]');

  const activeVerBadge = card.querySelector('[data-active-ver]');
  const pickedPill = card.querySelector('[data-picked-pill]');
  const stateBadge = card.querySelector('[data-state-badge]');
  const acLabel = card.querySelector('[data-ac-label]');
  const acNote = card.querySelector('[data-ac-note]');

  const activeCommentTitle = card.querySelector('[data-active-comment-title]');
  const activeCommentTs = card.querySelector('[data-active-comment-ts]');
  const activeCommentInput = card.querySelector('[data-active-comment-input]');
  const activeCommentSave = card.querySelector('[data-active-comment-save]');
  const activeCommentStatus = card.querySelector('[data-active-comment-status]');

  const goodEnoughBtn = card.querySelector('[data-good-enough]');
  const approveBtn = card.querySelector('[data-approve]');
  const secNoteInput = card.querySelector('[data-sec-note]');
  const secSaveBtn = card.querySelector('[data-sec-save]');
  const secStatusEl = card.querySelector('[data-sec-status]');

  const altWrap = card.querySelector('[data-alt-wrap]');
  const altToggle = card.querySelector('[data-alt-toggle]');
  const altDrawer = card.querySelector('[data-alt-drawer]');

  let waveBars = synthWaveBars(currentOpt.id || currentOpt.key);
  let rafId = 0;
  let lastSavedActiveNote = '';
  let lastSavedSecNote = sectionNote(sec.id).trim();
  let curStatus = initStatus;

  function drawWave() {
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(120, Math.round(rect.width * (window.devicePixelRatio || 1)));
    const h = Math.max(40, Math.round(rect.height * (window.devicePixelRatio || 1)));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, w, h);
    const dur = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
    const cur = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
    const frac = dur > 0 ? Math.max(0, Math.min(1, cur / dur)) : 0;
    const n = waveBars.length;
    const step = w / n;
    const bw = Math.max(1.5, step * 0.65);
    const mid = h / 2;
    const activeColor = !audio.paused ? '#7ce8ff' : '#caf68a';
    for (let i = 0; i < n; i++) {
      const barFrac = (i + 0.5) / n;
      const bh = Math.max(4, (waveBars[i] / 100) * (h * 0.84));
      ctx.fillStyle = barFrac <= frac ? activeColor : '#2c3040';
      ctx.fillRect(i * step, mid - bh / 2, bw, bh);
    }
    if (dur > 0) {
      const px = frac * w;
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(Math.max(0, Math.min(w - 2, px - 1)), 2, 2, h - 4);
    }
    timeEl.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;
    if (dur > 0) {
      scrub.max = String(dur);
      scrub.value = String(cur);
    }
  }

  function tick() {
    drawWave();
    if (!audio.paused) {
      rafId = requestAnimationFrame(tick);
    }
  }

  audio.addEventListener('loadedmetadata', () => {
    errEl.style.display = 'none';
    drawWave();
  });
  audio.addEventListener('play', () => {
    pauseAllExcept(audio);
    playBtn.classList.add('is-playing');
    playSvg.innerHTML = ICONS.pause;
    playBtn.setAttribute('aria-label', 'Pause');
    cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(tick);
  });
  audio.addEventListener('pause', () => {
    playBtn.classList.remove('is-playing');
    playSvg.innerHTML = ICONS.play;
    playBtn.setAttribute('aria-label', 'Play');
    cancelAnimationFrame(rafId);
    drawWave();
  });
  audio.addEventListener('ended', () => {
    audio.currentTime = 0;
    drawWave();
  });
  audio.addEventListener('error', () => {
    errEl.textContent = `Could not load audio: ${currentOpt.audio || '(missing src)'}`;
    errEl.style.display = 'block';
  });

  playBtn.onclick = () => {
    if (audio.paused) {
      pauseAllExcept(audio);
      audio.play().catch(e => {
        errEl.textContent = 'Playback blocked: ' + e.message;
        errEl.style.display = 'block';
      });
    } else {
      audio.pause();
    }
  };

  card.querySelectorAll('[data-skip]').forEach(btn => {
    btn.onclick = () => {
      const delta = Number(btn.dataset.skip) || 0;
      const dur = Number.isFinite(audio.duration) ? audio.duration : 0;
      audio.currentTime = Math.max(0, Math.min(dur > 0 ? dur : 9999, (audio.currentTime || 0) + delta));
      drawWave();
    };
  });

  scrub.addEventListener('input', () => {
    const val = Number(scrub.value);
    if (Number.isFinite(val)) {
      audio.currentTime = val;
      drawWave();
    }
  });

  function syncActiveUI(opt, { preservePlayback = false, autoPlay = false } = {}) {
    const wasPlaying = !audio.paused;
    const prevTime = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
    currentOpt = opt;
    cardActiveOpt[sec.id] = opt.key;
    waveBars = synthWaveBars(opt.id || opt.key);

    activeVerBadge.textContent = opt.version || (opt.latest ? 'Latest Default' : 'Alternate');
    activeVerBadge.className = `ver-badge${opt.latest ? ' is-latest' : ''}`;
    const curPick = (reviewItems[sec.id] && reviewItems[sec.id].pick) || '';
    pickedPill.style.display = (curPick === opt.key) ? 'inline-flex' : 'none';
    acLabel.textContent = opt.label || opt.key;
    acNote.textContent = opt.note || '';

    // Active version comment box
    const vn = versionNote(sec.id, opt.key);
    const vts = versionUpdatedAt(sec.id, opt.key);
    activeCommentTitle.textContent = `Comment on active version (${opt.version || opt.key})`;
    activeCommentInput.value = vn;
    lastSavedActiveNote = vn.trim();
    activeCommentStatus.classList.remove('is-err');
    activeCommentStatus.textContent = lastSavedActiveNote ? 'Saved ✓' : '';
    activeCommentTs.textContent = lastSavedActiveNote && vts ? `Updated ${fmtTs(vts)}` : '';

    // Seamless mid-playback switch
    const nextSrc = opt.audio || '';
    if (audio.dataset.loadedSrc !== nextSrc) {
      audio.dataset.loadedSrc = nextSrc;
      errEl.style.display = 'none';
      audio.src = nextSrc;
      audio.load();
      if (preservePlayback && prevTime > 0.05) {
        const onMeta = () => {
          audio.removeEventListener('loadedmetadata', onMeta);
          if (Number.isFinite(audio.duration) && audio.duration > 0.2) {
            audio.currentTime = Math.min(prevTime, Math.max(0, audio.duration - 0.15));
          }
          drawWave();
          if (wasPlaying || autoPlay) {
            pauseAllExcept(audio);
            audio.play().catch(() => {});
          }
        };
        audio.addEventListener('loadedmetadata', onMeta);
      } else if (wasPlaying || autoPlay) {
        pauseAllExcept(audio);
        audio.play().catch(() => {});
      }
    } else if (autoPlay && audio.paused) {
      pauseAllExcept(audio);
      audio.play().catch(() => {});
    }

    // Highlight active alternate row & update toggle count
    altDrawer.querySelectorAll('.alt-row').forEach(row => {
      row.classList.toggle('is-active', row.dataset.optKey === opt.key);
    });
    updateAltToggleLabel();
    drawWave();
  }

  async function saveActiveVersionComment() {
    const val = activeCommentInput.value.trim();
    const itemId = `${sec.id}__${currentOpt.key}`;
    activeCommentStatus.classList.remove('is-err');
    activeCommentStatus.textContent = 'Saving…';
    try {
      const saved = await postReview({
        id: itemId,
        done: Boolean(val),
        pick: currentOpt.key,
        pickLabel: currentOpt.label,
        note: val,
      });
      lastSavedActiveNote = val;
      activeCommentStatus.textContent = val ? 'Saved ✓' : '';
      activeCommentTs.textContent = val && saved.updatedAt ? `Updated ${fmtTs(saved.updatedAt)}` : '';
      // Sync matching drawer input if rendered
      const dInp = altDrawer.querySelector(`[data-alt-input="${CSS.escape(currentOpt.key)}"]`);
      if (dInp) dInp.value = val;
      const dRow = altDrawer.querySelector(`[data-opt-key="${CSS.escape(currentOpt.key)}"]`);
      if (dRow) dRow.classList.toggle('has-comment', Boolean(val));
      const bNow = statusBadgeInfoForSection(sec);
      stateBadge.className = `ver-badge ${bNow.cls}`;
      stateBadge.textContent = bNow.text;
      updateAltToggleLabel();
    } catch (e) {
      activeCommentStatus.classList.add('is-err');
      activeCommentStatus.textContent = 'Failed';
    }
  }

  activeCommentSave.onclick = () => saveActiveVersionComment();
  activeCommentInput.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      saveActiveVersionComment();
    }
  });
  activeCommentInput.addEventListener('blur', () => {
    if (activeCommentInput.value.trim() !== lastSavedActiveNote) saveActiveVersionComment();
  });

  async function saveSectionState(pickOverride = null) {
    const optForPick = pickOverride || currentOpt;
    const val = secNoteInput.value.trim();
    const isDoneVal = curStatus === 'approved' || curStatus === 'good_enough';
    secStatusEl.classList.remove('is-err');
    secStatusEl.textContent = 'Saving…';
    try {
      await postReview({
        id: sec.id,
        done: isDoneVal,
        status: curStatus,
        pick: optForPick.key,
        pickLabel: optForPick.label,
        note: val,
      });
      lastSavedSecNote = val;
      secStatusEl.textContent = 'Saved ✓';
      card.classList.toggle('is-done', curStatus === 'approved');
      card.classList.toggle('is-good-enough', curStatus === 'good_enough');
      goodEnoughBtn.setAttribute('aria-pressed', String(curStatus === 'good_enough'));
      approveBtn.setAttribute('aria-pressed', String(curStatus === 'approved'));
      const bInfo = statusBadgeInfoForSection(sec);
      stateBadge.className = `ver-badge ${bInfo.cls}`;
      stateBadge.textContent = bInfo.text;
      const curPick = (reviewItems[sec.id] && reviewItems[sec.id].pick) || '';
      pickedPill.style.display = (curPick === currentOpt.key) ? 'inline-flex' : 'none';
      const forkToggleBadge = document.querySelector(`[data-fork-toggle-badge="${CSS.escape(sec.id)}"]`);
      if (forkToggleBadge) {
        const isForkOpen = openForkDrawers.has(sec.id);
        forkToggleBadge.className = `ver-badge ${bInfo.cls}`;
        forkToggleBadge.textContent = `${bInfo.text} · ${isForkOpen ? '▾ Hide' : '▸ Expand'}`;
      }
      altDrawer.querySelectorAll('[data-set-pick]').forEach(btn => {
        const isP = btn.dataset.setPick === curPick;
        btn.classList.toggle('is-picked', isP);
        btn.textContent = isP ? '✓ Default Pick' : 'Use as Default Pick';
      });
      if ((activeFilter === 'your-turn' || activeFilter === 'needs-approval') && curStatus !== 'pending') {
        if (!audio.paused) audio.pause();
        const clearedBanner = document.createElement('div');
        clearedBanner.className = 'tx-card';
        clearedBanner.style.cssText = 'padding:10px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px;opacity:.78;border-style:dashed';
        const stTxt = curStatus === 'approved' ? '✓ Approved' : '~ Good enough';
        clearedBanner.innerHTML = `<span class="mono" style="font-size:12.5px;color:var(--sub)"><b>${esc(sec.id.toUpperCase())}</b> cleared (${esc(stTxt)}) — hidden from this list</span><button type="button" class="save-btn" data-undo-clear>Undo</button>`;
        clearedBanner.querySelector('[data-undo-clear]').onclick = async () => {
          curStatus = 'pending';
          await postReview({ id: sec.id, done: false, status: 'pending', pick: optForPick.key, pickLabel: optForPick.label, note: lastSavedSecNote });
          renderAll();
        };
        card.replaceWith(clearedBanner);
      }
    } catch (e) {
      secStatusEl.classList.add('is-err');
      secStatusEl.textContent = 'Failed';
    }
  }

  goodEnoughBtn.onclick = () => {
    curStatus = curStatus === 'good_enough' ? 'pending' : 'good_enough';
    saveSectionState();
  };
  approveBtn.onclick = () => {
    curStatus = curStatus === 'approved' ? 'pending' : 'approved';
    saveSectionState();
  };
  secSaveBtn.onclick = () => saveSectionState();
  secNoteInput.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); saveSectionState(); }
  });
  secNoteInput.addEventListener('blur', () => {
    if (secNoteInput.value.trim() !== lastSavedSecNote) saveSectionState();
  });

  // Alternates & Versions Drawer (collapsed by default)
  const otherCount = Math.max(0, opts.length - 1);
  function updateAltToggleLabel() {
    if (otherCount === 0) {
      altWrap.style.display = 'none';
      return;
    }
    const isOpen = openAltDrawers.has(sec.id);
    const altComments = countAlternateComments(sec, currentOpt.key);
    const badge = altComments > 0 ? ` · ${altComments} commented` : '';
    altToggle.textContent = `${isOpen ? '▾ Hide' : '▸ Show'} alternates & versions (${otherCount}${badge})`;
    altToggle.setAttribute('aria-expanded', String(isOpen));
    altDrawer.classList.toggle('is-open', isOpen);
  }

  function renderAltDrawer() {
    altDrawer.innerHTML = '';
    const latestOpts = opts.filter(o => o.latest);
    const olderOpts = opts.filter(o => !o.latest);
    const groups = [];
    if (latestOpts.length) groups.push({ title: `Latest Options (${latestOpts.length})`, list: latestOpts });
    if (olderOpts.length) groups.push({ title: `Previous Iterations (${olderOpts.length})`, list: olderOpts });

    const curPick = (reviewItems[sec.id] && reviewItems[sec.id].pick) || '';

    groups.forEach(g => {
      const hdr = document.createElement('div');
      hdr.className = 'alt-group-label';
      hdr.textContent = g.title;
      altDrawer.appendChild(hdr);

      g.list.forEach(opt => {
        const vn = versionNote(sec.id, opt.key);
        const isPicked = curPick === opt.key;
        const row = document.createElement('div');
        row.className = `alt-row${opt.key === currentOpt.key ? ' is-active' : ''}${vn.trim() ? ' has-comment' : ''}`;
        row.dataset.optKey = opt.key;
        row.innerHTML = `
          <div class="alt-row-top">
            <button type="button" class="alt-audition-btn" data-audition="${esc(opt.key)}">${opt.key === currentOpt.key ? '● Active' : '▶ Audition'}</button>
            <span class="ver-badge${opt.latest ? ' is-latest' : ''}">${esc(opt.version || opt.key)}</span>
            <span class="alt-label">${esc(opt.label)}</span>
            <button type="button" class="alt-pick-btn${isPicked ? ' is-picked' : ''}" data-set-pick="${esc(opt.key)}">${isPicked ? '✓ Default Pick' : 'Use as Default Pick'}</button>
          </div>
          ${opt.note ? `<div class="alt-note">${esc(opt.note)}</div>` : ''}
          <div class="alt-comment-row">
            <input type="text" class="alt-comment-input" data-alt-input="${esc(opt.key)}" value="${esc(vn)}" placeholder="Comment on ${esc(opt.version || opt.key)}…" aria-label="Comment on ${esc(opt.label)}">
            <button type="button" class="save-btn" data-alt-save="${esc(opt.key)}" style="padding:5px 10px;font-size:12px">Save</button>
            <span class="save-status" data-alt-status="${esc(opt.key)}">${vn.trim() ? 'Saved ✓' : ''}</span>
          </div>
        `;

        row.querySelector('[data-audition]').onclick = () => {
          syncActiveUI(opt, { preservePlayback: true, autoPlay: true });
          altDrawer.querySelectorAll('[data-audition]').forEach(b => {
            b.textContent = b.dataset.audition === opt.key ? '● Active' : '▶ Audition';
          });
        };

        row.querySelector('[data-set-pick]').onclick = () => {
          syncActiveUI(opt, { preservePlayback: true });
          altDrawer.querySelectorAll('[data-audition]').forEach(b => {
            b.textContent = b.dataset.audition === opt.key ? '● Active' : '▶ Audition';
          });
          saveSectionState(opt);
        };

        const inp = row.querySelector('[data-alt-input]');
        const st = row.querySelector('[data-alt-status]');
        let lastAlt = vn.trim();
        async function saveAltComment() {
          const val = inp.value.trim();
          st.classList.remove('is-err');
          st.textContent = 'Saving…';
          try {
            await postReview({
              id: `${sec.id}__${opt.key}`,
              done: Boolean(val),
              pick: opt.key,
              pickLabel: opt.label,
              note: val,
            });
            lastAlt = val;
            st.textContent = val ? 'Saved ✓' : '';
            row.classList.toggle('has-comment', Boolean(val));
            if (opt.key === currentOpt.key) {
              activeCommentInput.value = val;
              lastSavedActiveNote = val;
              activeCommentStatus.textContent = val ? 'Saved ✓' : '';
            }
            updateAltToggleLabel();
          } catch (e) {
            st.classList.add('is-err');
            st.textContent = 'Failed';
          }
        }
        row.querySelector('[data-alt-save]').onclick = () => saveAltComment();
        inp.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); saveAltComment(); } });
        inp.addEventListener('blur', () => { if (inp.value.trim() !== lastAlt) saveAltComment(); });

        altDrawer.appendChild(row);
      });
    });
  }

  altToggle.onclick = () => {
    if (openAltDrawers.has(sec.id)) openAltDrawers.delete(sec.id);
    else {
      openAltDrawers.add(sec.id);
      if (!altDrawer.childElementCount) renderAltDrawer();
    }
    updateAltToggleLabel();
  };

  if (openAltDrawers.has(sec.id)) renderAltDrawer();
  syncActiveUI(currentOpt, { preservePlayback: false });
  new ResizeObserver(drawWave).observe(canvas);
  return card;
}

function matchesSearch(sec) {
  if (!searchQuery) return true;
  const q = searchQuery.toLowerCase();
  const hay = [
    sec.id, sec.title, sec.bars, sec.theme, sectionNote(sec.id),
    ...(sec.options || []).map(o => `${o.label} ${o.version} ${o.note} ${versionNote(sec.id, o.key)}`),
  ].join(' ').toLowerCase();
  return hay.includes(q);
}

function renderAll() {
  pauseAllExcept(null);
  activePlayers.clear();

  const root = document.getElementById('cards-root');
  root.innerHTML = '';

  const { byId, defaults, forks } = getMainlineAndForks();

  updateProgressPills();

  if (activeFilter === 'forks-only') {
    const visibleForks = forks.filter(matchesSearch);
    if (!visibleForks.length) {
      root.innerHTML = '<div class="empty">No alternate fork transitions match the current search.</div>';
      return;
    }
    visibleForks.forEach(fk => root.appendChild(buildTransitionCard(fk, { isFork: true })));
    return;
  }

  if (activeFilter === 'your-turn') {
    const visibleYT = [...defaults, ...forks].filter(sec => blockerState(sec) === 'holmes' && matchesSearch(sec));
    if (!visibleYT.length) {
      root.innerHTML = '<div class="empty">🎉 Nothing waiting on you right now! Everything pending either has your feedback queued for the agent or is marked Good Enough / Approved.</div>';
      return;
    }
    visibleYT.forEach(sec => root.appendChild(buildTransitionCard(sec, { isFork: ALT_FORK_SET.has(sec.id) })));
    return;
  }

  if (activeFilter === 'agent-working') {
    const visibleAW = [...defaults, ...forks].filter(sec => blockerState(sec) === 'agent' && matchesSearch(sec));
    if (!visibleAW.length) {
      root.innerHTML = '<div class="empty">No transitions currently waiting on agent work.</div>';
      return;
    }
    visibleAW.forEach(sec => root.appendChild(buildTransitionCard(sec, { isFork: ALT_FORK_SET.has(sec.id) })));
    return;
  }

  if (activeFilter === 'good-enough') {
    const visibleGood = [...defaults, ...forks].filter(sec => sectionStatus(sec.id) === 'good_enough' && matchesSearch(sec));
    if (!visibleGood.length) {
      root.innerHTML = '<div class="empty">No transitions currently marked "Good enough (revisit)".</div>';
      return;
    }
    visibleGood.forEach(sec => root.appendChild(buildTransitionCard(sec, { isFork: ALT_FORK_SET.has(sec.id) })));
    return;
  }

  const visibleDefaults = defaults.filter(sec => {
    if (!matchesSearch(sec)) {
      // If an attached fork matches search, keep parent visible
      const att = FORK_ATTACHMENTS[sec.id];
      if (!(att && byId[att.forkId] && matchesSearch(byId[att.forkId]))) return false;
    }
    if (activeFilter === 'needs-approval') return sectionStatus(sec.id) === 'pending';
    return true;
  });

  if (!visibleDefaults.length) {
    root.innerHTML = '<div class="empty">No transitions match this filter!</div>';
    return;
  }

  visibleDefaults.forEach(sec => {
    const wrapper = document.createElement('div');
    wrapper.appendChild(buildTransitionCard(sec, { isFork: false }));

    const att = FORK_ATTACHMENTS[sec.id];
    if (att && byId[att.forkId]) {
      const fk = byId[att.forkId];
      const fkWrap = document.createElement('div');
      fkWrap.className = 'fork-attach-wrap';
      const isOpen = openForkDrawers.has(fk.id);
      const fkBadge = statusBadgeInfo(sectionStatus(fk.id));

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'fork-attach-btn';
      btn.setAttribute('aria-expanded', String(isOpen));
      btn.innerHTML = `
        <span>⎇ <b>Alternate Branch Transition:</b> ${esc(fk.title)}</span>
        <span class="ver-badge ${fkBadge.cls}" data-fork-toggle-badge="${esc(fk.id)}">${esc(fkBadge.text)} · ${isOpen ? '▾ Hide' : '▸ Expand'}</span>
      `;

      const body = document.createElement('div');
      body.className = `fork-attach-body${isOpen ? ' is-open' : ''}`;
      if (isOpen) body.appendChild(buildTransitionCard(fk, { isFork: true }));

      btn.onclick = () => {
        const nowOpen = !body.classList.contains('is-open');
        if (nowOpen) {
          openForkDrawers.add(fk.id);
          if (!body.childElementCount) body.appendChild(buildTransitionCard(fk, { isFork: true }));
        } else {
          openForkDrawers.delete(fk.id);
        }
        body.classList.toggle('is-open', nowOpen);
        btn.setAttribute('aria-expanded', String(nowOpen));
        const stSpan = btn.querySelector('.ver-badge');
        if (stSpan) {
          const b = statusBadgeInfo(sectionStatus(fk.id));
          stSpan.className = `ver-badge ${b.cls}`;
          stSpan.textContent = `${b.text} · ${nowOpen ? '▾ Hide' : '▸ Expand'}`;
        }
      };

      fkWrap.appendChild(btn);
      fkWrap.appendChild(body);
      wrapper.appendChild(fkWrap);
    }

    root.appendChild(wrapper);
  });
}

async function loadData() {
  showError('');
  try {
    const [mRes, rRes] = await Promise.all([
      fetch(MANIFEST_URL, { cache: 'no-store' }),
      fetch(REVIEW_API, { cache: 'no-store' }),
    ]);
    if (!mRes.ok) throw new Error(`Manifest HTTP ${mRes.status}`);
    const manifest = await mRes.json();
    manifestItems = Array.isArray(manifest.items) ? manifest.items : [];
    if (rRes.ok) {
      const rDoc = await rRes.json();
      reviewItems = (rDoc && rDoc.items) ? rDoc.items : {};
    } else {
      reviewItems = {};
    }
    renderAll();
  } catch (e) {
    showError(`Failed to load live transitions data: ${e.message}`);
  }
}

// Wire toolbar controls
document.querySelectorAll('.filter-pills .pill-btn').forEach(btn => {
  btn.onclick = () => setFilter(btn.dataset.filter, true);
});
document.getElementById('pill-your-turn').onclick = () => setFilter('your-turn', true);
document.getElementById('pill-agent-working').onclick = () => setFilter('agent-working', true);
document.getElementById('search-input').addEventListener('input', e => {
  searchQuery = e.target.value.trim();
  renderAll();
});
document.getElementById('refresh-btn').onclick = () => loadData();

activeFilter = readInitialFilter();
document.querySelectorAll('.filter-pills .pill-btn').forEach(btn => {
  btn.setAttribute('aria-pressed', String(btn.dataset.filter === activeFilter));
});
if (activeFilter === 'with-forks') {
  Object.values(FORK_ATTACHMENTS).forEach(a => openForkDrawers.add(a.forkId));
}
loadData();
</script>
</body>
</html>
"""


def build() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(HTML_TEMPLATE, encoding="utf-8")
    print(f"Wrote {OUT_HTML} ({len(HTML_TEMPLATE)} bytes)", flush=True)
    return OUT_HTML


if __name__ == "__main__":
    build()
