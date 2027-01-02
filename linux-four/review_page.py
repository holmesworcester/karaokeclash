"""Reusable generator for Karaoke Playground 4 tailnet review pages.

Follows the standard interactive review page model (waveform scrubber, seamless
mid-playback version switching, progress pill, per-section checkoff) with a
dedicated persisted comment field for EVERY selectable version, backed by
`/karaoke/tracks/review-api/<page>` (`linux-four/track_reviews.py`).
"""
from __future__ import annotations

import html
import json
from pathlib import Path
import subprocess
import tempfile
import time
from typing import Any

import numpy as np

import oke_mix
import track_reviews


def version_review_id(section_id: str, option_key: str) -> str:
    """Return a valid `track_reviews` item slug for a selectable version comment."""
    slug = f"{section_id}__{option_key}".lower()
    if not track_reviews.is_valid_slug(slug):
        raise ValueError(f"Invalid version review slug: {slug!r}")
    return slug


def compute_audio_peaks(audio_path: Path, bins: int = 140) -> tuple[list[int], float]:
    """Decode any audio file via ffmpeg into normalized 0..100 peak bars and duration (s)."""
    with tempfile.TemporaryDirectory(prefix="rev-peaks-") as td:
        wav_p = Path(td) / "a.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(audio_path), "-ar", "16000", "-ac", "1", "-f", "wav", str(wav_p)],
            check=True,
        )
        arr, sr = oke_mix.read_wav_stereo(wav_p) if False else _read_mono_wav(wav_p)
    dur = round(len(arr) / float(sr), 3) if sr > 0 else 0.0
    if len(arr) == 0:
        return [0] * bins, dur
    n = len(arr)
    raw = []
    for i in range(bins):
        i0 = int(i * n / bins)
        i1 = max(i0 + 1, int((i + 1) * n / bins))
        raw.append(float(np.max(np.abs(arr[i0:min(n, i1)]))))
    peak_max = max(raw) if raw else 1.0
    if peak_max < 1e-6:
        return [4] * bins, dur
    scaled = [max(4, min(100, int(round(100.0 * v / peak_max)))) for v in raw]
    return scaled, dur


def _read_mono_wav(path: Path) -> tuple[np.ndarray, int]:
    import wave
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        raw = w.readframes(n)
    data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    return data, sr


def _resolve_public_audio_url(page_slug: str, src: str) -> str:
    """Resolve a relative or site-absolute option `src` to a `/karaoke/tracks/...` URL."""
    s = str(src or "").strip()
    if not s:
        return ""
    if s.startswith(("http://", "https://", "/")):
        return s
    base = Path("/karaoke/tracks") / page_slug
    parts: list[str] = list(base.parts)
    for seg in s.split("/"):
        if not seg or seg == ".":
            continue
        if seg == "..":
            if len(parts) > 1:
                parts.pop()
        else:
            parts.append(seg)
    return "/" + "/".join(p.strip("/") for p in parts if p.strip("/"))


def _latest_published_iso(out_dir: Path, options: list[dict[str, Any]]) -> str:
    """Return UTC ISO-8601 mtime of the newest `latest` option's audio file (or '')."""
    from datetime import datetime, timezone
    latest_opts = [o for o in options if o.get("latest")] or options[:1]
    newest = 0.0
    for o in latest_opts:
        src = str(o.get("src") or "").strip()
        if not src or src.startswith(("http://", "https://")):
            continue
        p = (out_dir / src).resolve() if not src.startswith("/") else Path(src)
        try:
            if p.is_file():
                mt = p.stat().st_mtime
                if mt > newest:
                    newest = mt
        except OSError:
            pass
    if newest <= 0:
        return ""
    return datetime.fromtimestamp(newest, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def missing_audio(out_dir: Path, sections: list[dict[str, Any]]) -> list[str]:
    """Every option whose own sound file isn't on disk, seen from the page's folder."""
    return [
        f"{version_review_id(s['id'], o['key'])}: {src or 'no src'}"
        for s in sections for o in s.get("options", [])
        for src in (o.get("src"), *(o[k] for k in ("synthSrc", "recordSrc") if o.get(k)))
        if not str(src or "").startswith(("http://", "https://", "/"))
        and not (src and (out_dir / src).is_file())
    ]


def _both_voices(page_slug: str, option: dict) -> dict:
    """Give the queue's Synth vocals switch both recordings of a version.

    Add `recordSrc` when `src` has synth singers, or `synthSrc` when it has the record's own.
    """
    synth, record = option.get("synthSrc"), option.get("recordSrc")
    if not (synth or record):
        return {}
    return {"synth": _resolve_public_audio_url(page_slug, synth or option["src"]),
            "record": _resolve_public_audio_url(page_slug, record or option["src"])}


def write_review_manifest(
    out_dir: Path,
    *,
    page_slug: str,
    title: str,
    sections: list[dict[str, Any]],
    category: str = "Track Review",
    description: str = "",
) -> Path:
    """Write `review-manifest.json` so the global approval queue discovers this review page.

    Refuses a page with a dead player: the queue repeats these links, so one bad path is silent in two places.
    """
    if missing := missing_audio(out_dir, sections):
        raise ValueError(f"{page_slug} links to sounds that aren't there: " + "; ".join(missing))
    manifest = {
        "page": page_slug,
        "title": title,
        "category": category,
        "description": description,
        "url": f"/karaoke/tracks/{page_slug}/",
        "items": [
            {
                "id": s["id"],
                "title": s["title"],
                "bars": s.get("bars", ""),
                "theme": s.get("theme", ""),
                "kind": s.get("kind", "section"),
                "url": f"/karaoke/tracks/{page_slug}/#{s['id']}",
                "latestPublishedAt": _latest_published_iso(out_dir, s.get("options", [])),
                "options": [
                    {
                        "id": version_review_id(s["id"], o["key"]),
                        "key": o["key"],
                        "label": o["label"],
                        "version": o.get("version", ""),
                        "latest": bool(o.get("latest", False)),
                        "note": o.get("note", ""),
                        "audio": _resolve_public_audio_url(page_slug, o.get("src", "")),
                        **_both_voices(page_slug, o),
                    }
                    for o in s.get("options", [])
                ],
            }
            for s in sections
        ],
    }
    p = out_dir / "review-manifest.json"
    p.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def render_review_html(
    *,
    page_slug: str,
    eyebrow: str,
    title: str,
    intro_html: str,
    footer_html: str,
    sections: list[dict[str, Any]],
    peaks: dict[str, list[int]],
    cache_bust: str | None = None,
) -> str:
    """Render a standalone interactive review HTML page with per-version comment fields.

    Each section dict supports:
      - `id`: valid lowercase slug (`a-z0-9_-`)
      - `title`: section title
      - `bars`: right-aligned timing/bars badge
      - `theme`: optional stage theme badge (e.g. `theme = rio`)
      - `desc`: section description
      - `sync`: bool (default False) — if True, switching selectable versions preserves playhead time
      - `options`: list of dicts:
          - `key`: valid lowercase slug (`a-z0-9_-`)
          - `label`: button label
          - `src`: audio URL/relative path
          - `length`: audio duration in seconds
          - `note`: description shown when selected
          - `peak_key`: key into `peaks` dict (defaults to `f"{section['id']}__{opt['key']}"`)
    """
    if not track_reviews.is_valid_slug(page_slug):
        raise ValueError(f"Invalid review page slug: {page_slug!r}")
    for sec in sections:
        sid = sec["id"]
        if not track_reviews.is_valid_slug(sid):
            raise ValueError(f"Invalid section id: {sid!r}")
        for opt in sec.get("options", []):
            version_review_id(sid, opt["key"])

    cb = cache_bust or str(int(time.time()))
    peaks_json = json.dumps(peaks, separators=(",", ":"))
    sections_json = json.dumps(sections, ensure_ascii=False, separators=(",", ":"))
    esc_title = html.escape(title)
    esc_eyebrow = html.escape(eyebrow)
    esc_slug = html.escape(page_slug)

    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc_title}</title>
<style>
:root{{color-scheme:dark;--pop:#caf68a;--cyan:#7ce8ff;--amber:#ffd089;--sub:#b8b9c5;--line:#31323a;--ink:#101114;--surface:#181920}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--ink);color:#f3f3f5;font:15px/1.48 system-ui,sans-serif}}
main{{width:min(940px,94%);margin:clamp(20px,4vw,44px) auto 64px}}
.eyebrow,small,.time,.num,.theme-tag{{font:600 12px/1.4 ui-monospace,monospace;letter-spacing:.06em}}
.topbar{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:6px}}
.back-link{{display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:999px;background:#14161c;border:1px solid var(--line);color:var(--cyan);text-decoration:none;font:600 12px/1.4 ui-monospace,monospace}}
.back-link:hover{{border-color:var(--cyan);color:#fff}}
.eyebrow,.num{{color:var(--pop)}}
.theme-tag{{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;background:rgba(124,232,255,.12);border:1px solid rgba(124,232,255,.35);color:var(--cyan);font-size:11px;letter-spacing:.04em}}
.ver-badge{{display:inline-flex;align-items:center;padding:2px 7px;border-radius:999px;background:#1c1e29;border:1px solid #35394c;color:#cfd2e0;font:600 10.5px/1.25 ui-monospace,monospace;letter-spacing:.04em;flex:none}}
.ver-badge.is-latest{{background:rgba(202,246,138,.14);border-color:rgba(202,246,138,.55);color:var(--pop)}}
.vc-saved-ts{{font:500 11px/1.3 ui-monospace,monospace;color:#82869b;white-space:nowrap}}
.vc-send{{border:1px solid #353949;background:#171a26;color:#dfe1ea;cursor:pointer;font:600 12px system-ui,sans-serif;padding:5px 10px;border-radius:8px;white-space:nowrap}}
.vc-send:hover{{border-color:var(--cyan);color:#fff}}
h1{{font-size:clamp(26px,4.6vw,42px);line-height:1.06;letter-spacing:-.035em;margin:10px 0 10px}}
p{{margin:6px 0;color:var(--sub)}}
a{{color:var(--cyan);text-underline-offset:3px}}
section{{background:var(--surface);border:1px solid var(--line);border-radius:18px;padding:clamp(16px,3vw,24px);margin-bottom:18px;transition:border-color .18s ease,box-shadow .18s ease}}
section.is-done{{border-color:rgba(202,246,138,.55);box-shadow:0 0 0 1px rgba(202,246,138,.16)}}
section.is-good-enough{{border-color:rgba(255,208,137,.58);box-shadow:0 0 0 1px rgba(255,208,137,.16)}}
.progress-row{{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:14px 0 20px}}
.progress-pill{{display:inline-flex;align-items:center;gap:7px;padding:5px 12px;border-radius:999px;background:#14161c;border:1px solid var(--line);font:600 12px/1.4 ui-monospace,monospace;letter-spacing:.04em;color:#dfe1ea}}
.progress-pill.all-done{{border-color:rgba(202,246,138,.55);color:var(--pop);background:rgba(202,246,138,.09)}}
.head{{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}}
h2{{margin:0;letter-spacing:-.025em;font-size:clamp(17px,2.8vw,21px)}}
small{{color:var(--sub);margin-left:auto;letter-spacing:0}}
.controls{{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}}
.group{{display:flex;flex-wrap:wrap;padding:3px;background:#101116;gap:3px;border-radius:11px;border:1px solid #262832}}
.group button{{border:0;color:#c9cad4;background:none;cursor:pointer;font:600 13px system-ui,sans-serif;padding:7px 12px;border-radius:8px;white-space:nowrap}}
.group button:hover{{color:#fff}}
.group button[aria-pressed=true]{{background:var(--pop);color:var(--ink)}}
.note{{background:#121319;border-left:3px solid var(--pop);padding:9px 13px;border-radius:0 10px 10px 0;margin-top:12px;font-size:13.5px;color:#dfe1ea}}
.transport{{display:flex;align-items:center;gap:13px;margin-top:14px}}
.play{{border:0;background:var(--pop);color:var(--ink);width:44px;height:44px;flex:none;border-radius:50%;display:grid;place-items:center;cursor:pointer}}
.play svg{{width:21px;height:21px;fill:currentColor}}
.wave{{height:50px;flex:1;position:relative}}
.wave input,.wave canvas{{width:100%;height:100%;margin:0;position:absolute;inset:0}}
.wave input{{appearance:none;background:transparent;cursor:pointer;opacity:.01}}
.time{{color:#dadce2;font-weight:400;white-space:nowrap}}
[role=alert]{{color:#ffcda7;font-size:13px;margin-top:6px}}
.version-comments{{margin-top:14px;padding-top:12px;border-top:1px solid #262832;display:grid;gap:8px}}
.vc-title{{font:600 11px/1.3 ui-monospace,monospace;letter-spacing:.07em;text-transform:uppercase;color:#8c90a3}}
.vc-row{{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:6px 8px;border-radius:10px;background:#121319;border:1px solid #232530;transition:border-color .15s ease,background .15s ease}}
.vc-row.is-active{{border-color:rgba(202,246,138,.48);background:rgba(202,246,138,.05)}}
.vc-label{{border:0;background:#1d1f29;color:#dfe1ea;cursor:pointer;font:600 12px/1.3 system-ui,sans-serif;padding:5px 10px;border-radius:8px;white-space:nowrap;flex:none}}
.vc-row.is-active .vc-label{{background:var(--pop);color:var(--ink)}}
.vc-input{{flex:1;min-width:190px;background:#0d0e13;border:1px solid #2a2c36;border-radius:8px;color:#f3f3f5;font:13px system-ui,sans-serif;padding:6px 10px;outline:none}}
.vc-input::placeholder{{color:#6e7282}}
.vc-input:focus{{border-color:var(--pop)}}
.vc-status{{font:600 11.5px/1.3 ui-monospace,monospace;color:var(--pop);min-width:60px;text-align:right;white-space:nowrap}}
.vc-status.is-err{{color:#ffcda7}}
.review-bar{{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:12px;padding-top:12px;border-top:1px solid #262832}}
.review-toggle{{border:1px solid #383b47;background:#101116;color:#dfe1ea;cursor:pointer;font:600 13px system-ui,sans-serif;padding:7px 13px;border-radius:10px;white-space:nowrap;transition:background .15s ease,color .15s ease,border-color .15s ease}}
.review-toggle:hover{{border-color:var(--pop);color:#fff}}
.review-toggle[aria-pressed=true]{{background:rgba(202,246,138,.16);border-color:rgba(202,246,138,.65);color:var(--pop)}}
.review-toggle.is-good-enough{{border-color:#4a4130;background:#181612;color:#e8dcc2}}
.review-toggle.is-good-enough:hover{{border-color:var(--amber);color:#fff}}
.review-toggle.is-good-enough[aria-pressed=true]{{background:rgba(255,208,137,.18);border-color:rgba(255,208,137,.75);color:var(--amber)}}
.review-note{{flex:1;min-width:180px;background:#101116;border:1px solid #2a2c36;border-radius:10px;color:#f3f3f5;font:13.5px system-ui,sans-serif;padding:7px 11px;outline:none}}
.review-note::placeholder{{color:#787b8b}}
.review-note:focus{{border-color:var(--pop)}}
.review-status{{font:600 12px/1.4 ui-monospace,monospace;color:var(--pop);min-width:68px;text-align:right;white-space:nowrap}}
.review-status.is-err{{color:#ffcda7}}
footer{{font-size:13px;color:var(--sub);padding:6px 4px}}
</style></head>
<body><main>
<div class="topbar">
  <div class="eyebrow">{esc_eyebrow}</div>
  <a class="back-link" href="/karaoke/tracks/approval-queue/">← Approval Queue</a>
</div>
<h1>{esc_title}</h1>
<p>{intro_html}</p>
<div class="progress-row">
  <span class="progress-pill" id="progress-pill">0 / {len(sections)} sections checked off</span>
  <span class="progress-pill" id="comments-pill">0 version comments saved</span>
</div>
<div id="sections"></div>
<footer>{footer_html}</footer>
</main>
<script>
const peaks = {peaks_json};
const sections = {sections_json};
const cacheBust = '{cb}';
const REVIEW_PAGE = '{esc_slug}';
const REVIEW_API = '/karaoke/tracks/review-api/' + REVIEW_PAGE;
const icons = ['<path d="M7 4v16l13-8z"/>','<path d="M5 4h5v16H5zm9 0h5v16h-5z"/>'];
const fmt = t => Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
const players = [];
const sectionControllers = {{}};
const versionControllers = {{}};

function updateProgress() {{
  const total = sections.length;
  const ctrls = Object.values(sectionControllers);
  const approvedCount = ctrls.filter(c => c.getStatus() === 'approved').length;
  const goodEnoughCount = ctrls.filter(c => c.getStatus() === 'good_enough').length;
  const pill = document.getElementById('progress-pill');
  pill.textContent = goodEnoughCount > 0
    ? `${{approvedCount}} approved · ${{goodEnoughCount}} good enough / ${{total}}`
    : `${{approvedCount}} / ${{total}} sections checked off`;
  pill.classList.toggle('all-done', (approvedCount + goodEnoughCount) === total && total > 0);
  const commentedCount = Object.values(versionControllers).filter(c => c.hasNote()).length;
  const cpill = document.getElementById('comments-pill');
  cpill.textContent = `${{commentedCount}} version comment${{commentedCount === 1 ? '' : 's'}} saved`;
}}

sections.forEach((s, idx) => {{
  const el = document.createElement('section');
  el.id = s.id;
  const numStr = String(idx + 1).padStart(2, '0');
  const optsHtml = s.options.map((o, i) => `<button data-opt="${{o.key}}" aria-pressed="${{i===0}}">${{o.label}}</button>`).join('');
  const themeHtml = s.theme ? `<span class="theme-tag">${{s.theme}}</span>` : '';
  const vcHtml = s.options.map((o, i) => {{
    const badge = o.version
      ? `<span class="ver-badge${{o.latest ? ' is-latest' : ''}}">${{o.version}}</span>`
      : '';
    return `
    <div class="vc-row${{i===0 ? ' is-active' : ''}}" data-vc-opt="${{o.key}}">
      <button type="button" class="vc-label" data-pick-opt="${{o.key}}" title="Select & audition this version">${{o.label}}</button>
      ${{badge}}
      <input type="text" class="vc-input" data-vc-input="${{o.key}}" placeholder="Comment on ${{o.label}}…" aria-label="Comment on ${{o.label}}">
      <button type="button" class="vc-send" data-vc-send="${{o.key}}">Save</button>
      <span class="vc-saved-ts" data-vc-ts="${{o.key}}"></span>
      <span class="vc-status" data-vc-status="${{o.key}}" aria-live="polite"></span>
    </div>`;
  }}).join('');

  el.innerHTML = `
    <div class="head"><span class="num">${{numStr}}</span><h2>${{s.title}}</h2>${{themeHtml}}<small>${{s.bars || ''}}</small></div>
    <p>${{s.desc || ''}}</p>
    <div class="controls">
      <div class="group ver" role="group" aria-label="Selectable versions">${{optsHtml}}</div>
    </div>
    <div class="note"></div>
    <div class="transport">
      <button class="play" aria-label="Play"><svg viewBox="0 0 24 24"></svg></button>
      <div class="wave"><canvas></canvas><input type="range" min="0" max="1" step="0.01" value="0"></div>
      <div class="time"></div>
    </div>
    <div role="alert"></div>
    <div class="version-comments">
      <div class="vc-title">Versions, iterations &amp; per-version comments (click any version to audition · auto-saved on Enter, blur, or Save)</div>
      ${{vcHtml}}
    </div>
    <div class="review-bar">
      <button type="button" class="review-toggle is-good-enough" data-good-enough aria-pressed="false">~ Good enough</button>
      <button type="button" class="review-toggle" data-mark-done aria-pressed="false">☐ Mark done</button>
      <input type="text" class="review-note" placeholder="Overall section summary / pick note (optional)…" aria-label="Overall section notes">
      <span class="review-status" aria-live="polite"></span>
    </div>`;
  document.getElementById('sections').append(el);

  const $ = q => el.querySelector(q);
  const playBtn = $('.play'), seek = $('.wave input'), canvas = $('canvas'), err = $('[role=alert]'), noteEl = $('.note');
  const goodBtn = $('[data-good-enough]'), toggleBtn = $('[data-mark-done]'), noteInput = $('.review-note'), statusEl = $('.review-status');
  const sources = {{}};
  let track = null, curKey = '', curLen = 1, pos = 0;
  let status = 'pending', lastSavedNote = '', saveSeq = 0;

  function activeMeta() {{
    const k = $('.ver button[aria-pressed=true]').dataset.opt;
    return s.options.find(o => o.key === k);
  }}

  function peakKeyFor(opt) {{
    return opt.peak_key || `${{s.id}}__${{opt.key}}`;
  }}

  function draw() {{
    const on = track && !track.paused;
    if (track && track.readyState > 0) pos = track.currentTime;
    const dur = (track && Number.isFinite(track.duration) && track.duration > 0) ? track.duration : curLen;
    seek.max = dur;
    seek.value = Math.min(pos, dur);
    $('.time').textContent = `${{fmt(pos)}} / ${{fmt(dur)}}`;
    playBtn.querySelector('svg').innerHTML = icons[on ? 1 : 0];
    const w = canvas.width = canvas.clientWidth * 2, h = canvas.height = canvas.clientHeight * 2;
    const ctx = canvas.getContext('2d'), vals = peaks[curKey] || [];
    ctx.clearRect(0, 0, w, h);
    for (let j = 0; j < vals.length; j++) {{
      const v = Math.max(4, vals[j] * h / 105), x = w * j / vals.length;
      ctx.fillStyle = (j / vals.length <= pos / Math.max(0.1, dur)) ? '#caf68a' : '#636778';
      ctx.fillRect(x, (h - v) / 2, Math.max(1.5, w / vals.length - 2), v);
    }}
  }}

  function start() {{
    players.forEach(p => {{ if (p !== track) p.pause(); }});
    err.textContent = '';
    const c = track;
    c.play().catch(e => {{ if (track === c && e.name !== 'AbortError') err.textContent = 'Playback paused — click play to retry.'; }});
  }}

  function selectOption(optKey) {{
    const btns = Array.from(el.querySelectorAll('.ver button'));
    const match = btns.find(b => b.dataset.opt === optKey);
    if (!match) return;
    for (const sib of btns) sib.setAttribute('aria-pressed', String(sib === match));
    choose();
  }}

  function choose() {{
    const opt = activeMeta();
    noteEl.textContent = opt.note || '';
    el.querySelectorAll('.vc-row').forEach(r => r.classList.toggle('is-active', r.dataset.vcOpt === opt.key));
    const nextKey = peakKeyFor(opt);
    if (track && curKey === nextKey) return;
    const resume = track && !track.paused;
    const prevPos = (track && track.readyState) ? track.currentTime : pos;
    if (track) track.pause();
    curKey = nextKey;
    curLen = Math.max(0.5, Number(opt.length) || 1);
    if (!sources[nextKey]) {{
      const a = new Audio();
      a.preload = 'metadata';
      const sep = opt.src.includes('?') ? '&' : '?';
      a.src = opt.src + sep + 'v=' + cacheBust;
      sources[nextKey] = a;
      players.push(a);
      for (const ev of ['timeupdate','play','pause','loadedmetadata','seeked','ended'])
        a.addEventListener(ev, () => {{ if (a === track) draw(); }});
      a.onerror = () => {{ if (a === track) err.textContent = 'Could not load ' + opt.src; }};
    }}
    track = sources[nextKey];
    pos = s.sync ? Math.min(prevPos, curLen) : 0;
    try {{ track.currentTime = pos; }} catch (_) {{}}
    draw();
    if (resume) start();
  }}

  function renderReviewState() {{
    el.classList.toggle('is-done', status === 'approved');
    el.classList.toggle('is-good-enough', status === 'good_enough');
    goodBtn.setAttribute('aria-pressed', String(status === 'good_enough'));
    toggleBtn.setAttribute('aria-pressed', String(status === 'approved'));
    toggleBtn.textContent = status === 'approved' ? '✓ Done' : '☐ Mark done';
    updateProgress();
  }}

  async function saveReview() {{
    const seq = ++saveSeq;
    const opt = activeMeta();
    const note = noteInput.value.trim();
    const doneVal = status === 'approved' || status === 'good_enough';
    statusEl.classList.remove('is-err');
    statusEl.textContent = 'Saving…';
    try {{
      const res = await fetch(REVIEW_API, {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ id: s.id, done: doneVal, status, pick: opt.key, pickLabel: opt.label, note }})
      }});
      if (!res.ok) throw new Error('HTTP ' + res.status);
      if (seq === saveSeq) {{
        lastSavedNote = note;
        statusEl.textContent = 'Saved ✓';
      }}
    }} catch (e) {{
      if (seq === saveSeq) {{
        statusEl.classList.add('is-err');
        statusEl.textContent = 'Save failed';
      }}
    }}
  }}

  // Wire dedicated per-version comment fields (saved under `${{s.id}}__${{opt.key}}`)
  s.options.forEach(opt => {{
    const itemId = `${{s.id}}__${{opt.key}}`;
    const vInput = el.querySelector(`[data-vc-input="${{opt.key}}"]`);
    const vStatus = el.querySelector(`[data-vc-status="${{opt.key}}"]`);
    const vSend = el.querySelector(`[data-vc-send="${{opt.key}}"]`);
    const vTs = el.querySelector(`[data-vc-ts="${{opt.key}}"]`);
    const vPickBtn = el.querySelector(`[data-pick-opt="${{opt.key}}"]`);
    let lastVNote = '', vSeq = 0;

    function fmtTs(iso) {{
      if (!iso) return '';
      const d = new Date(iso);
      return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString([], {{ hour: '2-digit', minute: '2-digit' }});
    }}

    async function saveVersionComment() {{
      const seq = ++vSeq;
      const val = vInput.value.trim();
      vStatus.classList.remove('is-err');
      vStatus.textContent = 'Saving…';
      try {{
        const res = await fetch(REVIEW_API, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ id: itemId, done: Boolean(val), pick: opt.key, pickLabel: opt.label, note: val }})
        }});
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const payload = await res.json();
        const saved = (payload && payload.items && payload.items[itemId]) || {{}};
        if (seq === vSeq) {{
          lastVNote = val;
          vStatus.textContent = val ? 'Saved ✓' : '';
          if (vTs) vTs.textContent = val && saved.updatedAt ? fmtTs(saved.updatedAt) : '';
          updateProgress();
        }}
      }} catch (e) {{
        if (seq === vSeq) {{
          vStatus.classList.add('is-err');
          vStatus.textContent = 'Failed';
        }}
      }}
    }}

    vPickBtn.onclick = () => selectOption(opt.key);
    if (vSend) vSend.onclick = () => saveVersionComment();
    vInput.addEventListener('focus', () => selectOption(opt.key));
    vInput.addEventListener('keydown', e => {{
      if (e.key === 'Enter') {{ e.preventDefault(); saveVersionComment(); }}
    }});
    vInput.addEventListener('blur', () => {{
      if (vInput.value.trim() !== lastVNote) saveVersionComment();
    }});

    versionControllers[itemId] = {{
      hasNote: () => Boolean(lastVNote),
      applySaved(item) {{
        if (!item || typeof item !== 'object') return;
        if (typeof item.note === 'string') {{
          vInput.value = item.note;
          lastVNote = item.note.trim();
          if (lastVNote) {{
            vStatus.textContent = 'Saved ✓';
            if (vTs && item.updatedAt) vTs.textContent = fmtTs(item.updatedAt);
          }}
        }}
      }}
    }};
  }});

  goodBtn.onclick = () => {{
    status = status === 'good_enough' ? 'pending' : 'good_enough';
    renderReviewState();
    saveReview();
  }};
  toggleBtn.onclick = () => {{
    status = status === 'approved' ? 'pending' : 'approved';
    renderReviewState();
    saveReview();
  }};
  noteInput.addEventListener('keydown', e => {{
    if (e.key === 'Enter') {{ e.preventDefault(); noteInput.blur(); }}
  }});
  noteInput.addEventListener('blur', () => {{
    if (noteInput.value.trim() !== lastSavedNote) saveReview();
  }});

  el.querySelectorAll('.ver button').forEach(b => b.onclick = () => {{
    selectOption(b.dataset.opt);
    if (status !== 'pending') saveReview();
  }});
  playBtn.onclick = () => track.paused ? start() : track.pause();
  seek.oninput = () => {{ pos = Number(seek.value); track.currentTime = pos; draw(); }};

  sectionControllers[s.id] = {{
    isDone: () => status !== 'pending',
    getStatus: () => status,
    applySaved(item) {{
      if (!item || typeof item !== 'object') return;
      if (typeof item.pick === 'string' && item.pick) selectOption(item.pick);
      if (typeof item.note === 'string') {{
        noteInput.value = item.note;
        lastSavedNote = item.note.trim();
      }}
      if (item.status === 'good_enough' || item.status === 'approved' || item.status === 'pending') {{
        status = item.status;
      }} else {{
        status = item.done ? 'approved' : 'pending';
      }}
      renderReviewState();
      if (status !== 'pending' || lastSavedNote) statusEl.textContent = 'Saved ✓';
    }}
  }};

  choose();
  new ResizeObserver(draw).observe(canvas);
}});

updateProgress();
fetch(REVIEW_API, {{ cache: 'no-store' }})
  .then(r => r.ok ? r.json() : null)
  .then(data => {{
    if (!data || !data.items) return;
    for (const [id, item] of Object.entries(data.items)) {{
      if (sectionControllers[id]) sectionControllers[id].applySaved(item);
      if (versionControllers[id]) versionControllers[id].applySaved(item);
    }}
    updateProgress();
  }})
  .catch(() => {{}});
</script></body></html>
"""
