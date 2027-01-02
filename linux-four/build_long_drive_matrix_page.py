#!/usr/bin/env python3
"""Build the Unified Long Drive Real Matrix with Part Selector.

Writes `/mnt/storage/holmes-karaoke/tracks/long-drive-matrix/index.html`, a
live data-driven 2D matrix UI covering all 4 parts of Skrillex — With You,
Friends (Long Drive):
  - Part 1 · Intro (Wonderwall 808)           -> long-drive-sections-gallery (s1)
  - Part 2 · Drop 1 (Piano Vocoder 2D Matrix) -> long-drive-drop1-matrix (+ earlier s2/drop1-piano drawer)
  - Part 3 · Drop 2 (Robot Solo Replacement)  -> long-drive-sections-gallery (s3)
  - Part 4 · Climax Break (2D Matrix)         -> long-drive-sections-gallery (s4)

Zero split state: reads live manifests and saves directly to each part's
canonical `/karaoke/tracks/review-api/<page>` endpoint, so incoming v5 renders
in `long-drive-drop1-matrix/review-manifest.json` appear automatically.
"""
from __future__ import annotations

from pathlib import Path

OUT_DIR = Path("/mnt/storage/holmes-karaoke/tracks/long-drive-matrix")
OUT_HTML = OUT_DIR / "index.html"


HTML_DOC = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Long Drive — Unified Real Matrix &amp; Part Selector</title>
<style>
:root {
  color-scheme: dark;
  --pop: #caf68a;
  --cyan: #7ce8ff;
  --amber: #ffd166;
  --pink: #ff8ec7;
  --violet: #b69cff;
  --sub: #a9adbe;
  --muted: #767b90;
  --line: #2d303c;
  --line-hi: #3f4458;
  --ink: #0e0f14;
  --bg: #101116;
  --surface: #171922;
  --surface-2: #12141b;
  --surface-3: #1e212e;
  --danger: #ff9d8f;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: var(--bg); color: #f3f4f8; font: 14.5px/1.45 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
a { color: var(--cyan); text-underline-offset: 3px; }
button, input, textarea { font: inherit; color: inherit; }

.shell {
  width: min(1540px, 97%);
  margin: 0 auto;
  padding: 18px 0 64px;
}

/* Header */
.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}
.eyebrow {
  font: 700 11.5px/1.3 ui-monospace, SFMono-Regular, Menlo, monospace;
  letter-spacing: .09em;
  text-transform: uppercase;
  color: var(--pop);
}
.nav-links {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.nav-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  background: var(--surface);
  border: 1px solid var(--line);
  color: var(--cyan);
  text-decoration: none;
  font: 600 12px/1.3 ui-monospace, monospace;
  cursor: pointer;
  transition: border-color .15s ease, color .15s ease, background .15s ease;
}
.nav-pill:hover { border-color: var(--cyan); color: #fff; background: var(--surface-3); }
.nav-pill.refresh-btn { color: var(--pop); }
.nav-pill.refresh-btn:hover { border-color: var(--pop); }

.hero {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
h1 {
  margin: 2px 0 4px;
  font-size: clamp(24px, 3.2vw, 34px);
  line-height: 1.08;
  letter-spacing: -.03em;
}
.subtitle {
  margin: 0;
  color: var(--sub);
  font-size: 13.5px;
  max-width: 820px;
}
.sync-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 12px;
  border-radius: 999px;
  background: rgba(202, 246, 138, .08);
  border: 1px solid rgba(202, 246, 138, .3);
  color: var(--pop);
  font: 600 11.5px/1.2 ui-monospace, monospace;
  white-space: nowrap;
}
.sync-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--pop);
  box-shadow: 0 0 8px var(--pop);
}

/* Part Selector Tabs */
.part-tabs {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 18px;
}
@media (max-width: 920px) {
  .part-tabs { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 520px) {
  .part-tabs { grid-template-columns: 1fr; }
}
.part-tab {
  position: relative;
  text-align: left;
  padding: 12px 14px;
  border-radius: 14px;
  background: var(--surface);
  border: 1px solid var(--line);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 5px;
  transition: border-color .16s ease, background .16s ease, transform .12s ease, box-shadow .16s ease;
}
.part-tab:hover {
  border-color: var(--line-hi);
  background: var(--surface-3);
}
.part-tab[aria-selected="true"] {
  background: linear-gradient(180deg, rgba(202, 246, 138, .12) 0%, rgba(23, 25, 34, .98) 100%);
  border-color: rgba(202, 246, 138, .75);
  box-shadow: 0 0 0 1px rgba(202, 246, 138, .22), 0 8px 24px rgba(0, 0, 0, .28);
}
.part-tab-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.part-num {
  font: 700 11px/1.2 ui-monospace, monospace;
  letter-spacing: .07em;
  text-transform: uppercase;
  color: var(--cyan);
}
.part-tab[aria-selected="true"] .part-num { color: var(--pop); }
.part-status {
  font: 700 10.5px/1.2 ui-monospace, monospace;
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--line-hi);
  color: var(--sub);
  background: var(--surface-2);
  white-space: nowrap;
}
.part-status.is-approved {
  color: var(--pop);
  border-color: rgba(202, 246, 138, .55);
  background: rgba(202, 246, 138, .12);
}
.part-status.is-good-enough {
  color: var(--amber);
  border-color: rgba(255, 209, 102, .65);
  background: rgba(255, 209, 102, .14);
}
.part-status.has-notes {
  color: var(--amber);
  border-color: rgba(255, 209, 102, .45);
  background: rgba(255, 209, 102, .09);
}
.part-name {
  font-weight: 700;
  font-size: 15px;
  letter-spacing: -.015em;
  color: #fff;
}
.part-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font: 500 11.5px/1.25 ui-monospace, monospace;
  color: var(--sub);
}

/* Main Workspace: Matrix + Sticky Studio Deck */
.workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 410px;
  gap: 18px;
  align-items: start;
}
@media (max-width: 1180px) {
  .workspace {
    grid-template-columns: 1fr;
  }
  .deck-col {
    order: -1;
    position: sticky;
    top: 10px;
    z-index: 30;
  }
}
@media (min-width: 1181px) {
  .deck-col {
    position: sticky;
    top: 14px;
    max-height: calc(100vh - 28px);
    overflow-y: auto;
  }
}

/* Cards */
.card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 16px 18px;
  margin-bottom: 16px;
}
.card-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.card-title {
  margin: 0;
  font-size: 18px;
  letter-spacing: -.02em;
}
.card-bars {
  font: 600 11.5px/1.3 ui-monospace, monospace;
  color: var(--sub);
}
.card-desc {
  margin: 0 0 12px;
  color: var(--sub);
  font-size: 13px;
}

/* Filter Bar */
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
  align-items: center;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--surface-2);
  border: 1px solid #242733;
  margin-bottom: 14px;
}
.filter-group {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}
.filter-lbl {
  font: 700 10.5px/1.2 ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: .07em;
  color: var(--muted);
  margin-right: 4px;
}
.fpill {
  border: 1px solid #2c3040;
  background: #161822;
  color: #c8ccdc;
  border-radius: 999px;
  padding: 4px 10px;
  font: 600 12px/1.25 system-ui, sans-serif;
  cursor: pointer;
  transition: all .14s ease;
  white-space: nowrap;
}
.fpill:hover { border-color: var(--cyan); color: #fff; }
.fpill[aria-pressed="true"] {
  background: var(--pop);
  border-color: var(--pop);
  color: var(--ink);
}

/* Real 2D Matrix Table */
.matrix-wrap {
  overflow-x: auto;
  border-radius: 12px;
  border: 1px solid #262936;
  background: var(--surface-2);
}
table.matrix {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  min-width: 640px;
}
table.matrix th, table.matrix td {
  border-right: 1px solid #232633;
  border-bottom: 1px solid #232633;
  padding: 6px;
  vertical-align: middle;
}
table.matrix tr:last-child td { border-bottom: 0; }
table.matrix th:last-child, table.matrix td:last-child { border-right: 0; }

table.matrix thead th {
  background: #141620;
  text-align: center;
  font: 700 11px/1.25 ui-monospace, monospace;
  letter-spacing: .04em;
  color: #cfd3e4;
  padding: 8px 6px;
}
table.matrix thead tr.eng-row th {
  font-size: 11.5px;
  padding: 9px 8px;
  border-bottom: 1px solid #2c3040;
}
th.eng-v2e { color: var(--pop) !important; background: rgba(202, 246, 138, .07) !important; }
th.eng-clean { color: var(--cyan) !important; background: rgba(124, 232, 255, .07) !important; }
th.eng-at { color: var(--amber) !important; background: rgba(255, 209, 102, .07) !important; }
th.eng-combo { color: var(--violet) !important; background: rgba(182, 156, 255, .07) !important; }
th.eng-orig { color: #b7bccf !important; background: rgba(255, 255, 255, .03) !important; }

th.corner-th, td.row-th {
  position: sticky;
  left: 0;
  z-index: 4;
  text-align: left !important;
  min-width: 225px;
  max-width: 280px;
  background: #151722;
  padding: 10px 12px !important;
  border-right: 2px solid #2e3244 !important;
}
table.matrix thead th.corner-th { z-index: 6; background: #141620; }
.row-head-top {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  margin-bottom: 3px;
}
.row-title {
  font-weight: 700;
  font-size: 13.5px;
  color: #fff;
  line-height: 1.25;
}
.row-sub {
  font-size: 11.5px;
  color: var(--sub);
  line-height: 1.3;
}
.row-note-preview {
  margin-top: 5px;
  font-size: 11.5px;
  color: var(--amber);
  background: rgba(255, 209, 102, .08);
  border-left: 2px solid var(--amber);
  padding: 3px 7px;
  border-radius: 0 6px 6px 0;
  line-height: 1.3;
  word-break: break-word;
}
.tag {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  border-radius: 999px;
  font: 700 10px/1.3 ui-monospace, monospace;
  letter-spacing: .04em;
  border: 1px solid #35394c;
  background: #1b1e2b;
  color: #cfd3e4;
}
.tag.star { border-color: rgba(202, 246, 138, .55); color: var(--pop); background: rgba(202, 246, 138, .12); }
.tag.v5 { border-color: rgba(124, 232, 255, .6); color: var(--cyan); background: rgba(124, 232, 255, .14); }
.tag.cut { border-color: rgba(255, 157, 143, .5); color: var(--danger); background: rgba(255, 157, 143, .1); }
.tag.done { border-color: rgba(202, 246, 138, .65); color: var(--pop); background: rgba(202, 246, 138, .18); }
.tag.good-enough { border-color: rgba(255, 209, 102, .65); color: var(--amber); background: rgba(255, 209, 102, .15); }

/* Starred Top Pick Banner */
.top-pick-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 14px;
  margin-bottom: 14px;
  border-radius: 13px;
  background: linear-gradient(90deg, rgba(202, 246, 138, .14) 0%, rgba(124, 232, 255, .07) 100%);
  border: 1px solid rgba(202, 246, 138, .65);
  box-shadow: 0 6px 20px rgba(0, 0, 0, .25);
}
.top-pick-info { display: flex; flex-direction: column; gap: 3px; min-width: 220px; flex: 1; }
.top-pick-kicker {
  font: 700 10.5px/1.2 ui-monospace, monospace;
  letter-spacing: .08em;
  text-transform: uppercase;
  color: var(--pop);
}
.top-pick-title { font-weight: 700; font-size: 14.5px; color: #fff; }
.top-pick-quote { font-size: 12px; color: var(--amber); }
.top-pick-play {
  border: 0;
  background: var(--pop);
  color: var(--ink);
  font: 700 13px/1.2 system-ui, sans-serif;
  padding: 9px 15px;
  border-radius: 10px;
  cursor: pointer;
  white-space: nowrap;
  transition: transform .1s ease, filter .14s ease;
}
.top-pick-play:hover { filter: brightness(1.06); transform: translateY(-1px); }
.cell-btn.is-top-pick:not(.is-selected) {
  border-color: rgba(202, 246, 138, .85);
  background: rgba(202, 246, 138, .14);
  box-shadow: inset 0 0 0 1px rgba(202, 246, 138, .28);
}

/* Matrix Cell Button */
td.cell-td {
  text-align: center;
  min-width: 92px;
  padding: 5px;
}
td.cell-td.is-empty {
  background: rgba(255, 255, 255, .012);
  color: #393d4f;
  font: 600 11px ui-monospace, monospace;
}
.cell-btn {
  width: 100%;
  min-height: 54px;
  border-radius: 10px;
  border: 1px solid #2b2f3f;
  background: #181b26;
  color: #d8dce8;
  padding: 6px 7px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  transition: transform .1s ease, border-color .14s ease, background .14s ease, box-shadow .14s ease;
  position: relative;
}
.cell-btn:hover {
  border-color: var(--cyan);
  background: #202435;
  color: #fff;
  transform: translateY(-1px);
}
.cell-btn.is-selected {
  background: var(--pop);
  border-color: var(--pop);
  color: var(--ink);
  box-shadow: 0 0 0 2px rgba(202, 246, 138, .35), 0 6px 16px rgba(0, 0, 0, .35);
}
.cell-btn.is-playing:not(.is-selected) {
  border-color: var(--pop);
}
.cell-btn.has-done:not(.is-selected) {
  border-color: rgba(202, 246, 138, .48);
  background: rgba(202, 246, 138, .08);
}
.cell-btn.has-good-enough:not(.is-selected) {
  border-color: rgba(255, 209, 102, .62);
  background: rgba(255, 209, 102, .10);
}
.cell-btn.has-comment:not(.is-selected) {
  border-color: rgba(255, 209, 102, .5);
}
.cell-main {
  font-weight: 700;
  font-size: 12px;
  line-height: 1.2;
  display: flex;
  align-items: center;
  gap: 4px;
}
.cell-sub {
  font: 500 10.5px/1.15 ui-monospace, monospace;
  opacity: .8;
}
.cell-badges {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  line-height: 1;
}
.badge-dot {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 1px 5px;
  border-radius: 999px;
  font: 700 10px/1.25 ui-monospace, monospace;
}
.badge-play { background: rgba(14, 15, 20, .2); color: var(--ink); }
.badge-msg { background: rgba(255, 209, 102, .22); color: var(--amber); }
.cell-btn.is-selected .badge-msg { background: rgba(14, 15, 20, .18); color: var(--ink); }
.badge-ok { background: rgba(202, 246, 138, .22); color: var(--pop); }
.cell-btn.is-selected .badge-ok { background: rgba(14, 15, 20, .18); color: var(--ink); }
.badge-ge { background: rgba(255, 209, 102, .24); color: var(--amber); }
.cell-btn.is-selected .badge-ge { background: rgba(14, 15, 20, .18); color: var(--ink); }

/* Simple Structured Grid (Intro / Drop 2) */
.option-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 10px;
}
.option-grid .cell-btn {
  min-height: 76px;
  align-items: flex-start;
  text-align: left;
  padding: 10px 12px;
}
.option-grid .cell-main { font-size: 13px; }
.option-grid .cell-sub { white-space: normal; opacity: .78; }

/* Collapsible Drawers */
.drawer-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 14px;
  border-radius: 12px;
  border: 1px dashed #383c4e;
  background: var(--surface-2);
  color: #d6daf0;
  cursor: pointer;
  font-weight: 700;
  font-size: 13.5px;
  margin-top: 12px;
  transition: border-color .15s ease, background .15s ease;
}
.drawer-toggle:hover { border-color: var(--cyan); background: #191c28; }
.drawer-body { margin-top: 12px; }
.drawer-body[hidden] { display: none; }

/* Sticky Studio Player & Review Deck */
.deck {
  background: linear-gradient(180deg, #1b1e29 0%, #151721 100%);
  border: 1px solid #35394c;
  border-radius: 18px;
  padding: 16px;
  box-shadow: 0 14px 36px rgba(0, 0, 0, .42);
}
.deck-eyebrow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.deck-part-tag {
  font: 700 10.5px/1.2 ui-monospace, monospace;
  letter-spacing: .07em;
  text-transform: uppercase;
  color: var(--pop);
}
.deck-api-tag {
  font: 600 10.5px/1.2 ui-monospace, monospace;
  color: var(--muted);
}
.deck-title {
  margin: 0 0 6px;
  font-size: 16.5px;
  line-height: 1.25;
  letter-spacing: -.015em;
  color: #fff;
}
.deck-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 10px;
}
.deck-note {
  background: #10121a;
  border-left: 3px solid var(--pop);
  padding: 8px 11px;
  border-radius: 0 10px 10px 0;
  font-size: 12.5px;
  color: #d6daea;
  margin-bottom: 12px;
  max-height: 92px;
  overflow-y: auto;
}

/* Waveform & Transport */
.wave-box {
  position: relative;
  height: 62px;
  border-radius: 12px;
  background: #0d0e14;
  border: 1px solid #282c3a;
  overflow: hidden;
  cursor: pointer;
  margin-bottom: 10px;
  user-select: none;
  touch-action: none;
}
.wave-box canvas {
  width: 100%;
  height: 100%;
  display: block;
}
.wave-time-overlay {
  position: absolute;
  right: 8px;
  top: 5px;
  font: 600 11px/1.2 ui-monospace, monospace;
  color: #e4e7f2;
  background: rgba(14, 15, 20, .78);
  padding: 2px 6px;
  border-radius: 6px;
  pointer-events: none;
}
.wave-solo-marker {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: rgba(124, 232, 255, .7);
  pointer-events: none;
}
.wave-solo-marker::after {
  content: "Solo 0:24";
  position: absolute;
  top: 4px;
  left: 4px;
  font: 700 9.5px/1 ui-monospace, monospace;
  color: var(--cyan);
  background: rgba(14, 15, 20, .82);
  padding: 2px 4px;
  border-radius: 4px;
  white-space: nowrap;
}

.transport-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.play-btn {
  border: 0;
  background: var(--pop);
  color: var(--ink);
  width: 44px;
  height: 44px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  cursor: pointer;
  flex: none;
  transition: transform .1s ease, filter .14s ease;
}
.play-btn:hover { filter: brightness(1.06); transform: scale(1.03); }
.play-btn svg { width: 20px; height: 20px; fill: currentColor; }
.tbtn {
  border: 1px solid #323648;
  background: #141620;
  color: #dfe3f2;
  border-radius: 9px;
  padding: 7px 10px;
  font: 600 12px/1.2 ui-monospace, monospace;
  cursor: pointer;
  transition: all .14s ease;
}
.tbtn:hover { border-color: var(--cyan); color: #fff; }
.tbtn[aria-pressed="true"] {
  background: rgba(124, 232, 255, .16);
  border-color: var(--cyan);
  color: var(--cyan);
}
.tbtn.solo-btn {
  border-color: rgba(124, 232, 255, .45);
  color: var(--cyan);
  flex: 1;
  text-align: center;
}
.audio-err {
  color: var(--danger);
  font-size: 12px;
  margin-bottom: 8px;
  display: none;
}

/* Review Form inside Deck */
.rev-block {
  padding-top: 11px;
  margin-top: 11px;
  border-top: 1px solid #282c3b;
}
.rev-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.rev-lbl {
  font: 700 10.5px/1.2 ui-monospace, monospace;
  letter-spacing: .07em;
  text-transform: uppercase;
  color: var(--sub);
}
.save-status {
  font: 600 11px/1.2 ui-monospace, monospace;
  color: var(--pop);
}
.save-status.is-err { color: var(--danger); }
textarea.rev-input {
  width: 100%;
  min-height: 64px;
  resize: vertical;
  background: #0d0f15;
  border: 1px solid #2b2f3f;
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 13px;
  line-height: 1.4;
  color: #f4f5fa;
  outline: none;
}
textarea.rev-input:focus { border-color: var(--pop); }
textarea.rev-input::placeholder { color: #666b80; }
.rev-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}
.act-btn {
  border: 1px solid #35394c;
  background: #141722;
  color: #e3e6f2;
  border-radius: 9px;
  padding: 7px 11px;
  font: 600 12.5px/1.2 system-ui, sans-serif;
  cursor: pointer;
  transition: all .14s ease;
}
.act-btn:hover { border-color: var(--pop); color: #fff; }
.act-btn[aria-pressed="true"] {
  background: rgba(202, 246, 138, .17);
  border-color: rgba(202, 246, 138, .75);
  color: var(--pop);
}
.act-btn.good-enough-btn:hover {
  border-color: var(--amber);
  color: var(--amber);
}
.act-btn.good-enough-btn[aria-pressed="true"] {
  background: rgba(255, 209, 102, .18);
  border-color: rgba(255, 209, 102, .8);
  color: var(--amber);
}
.act-btn.save-now {
  margin-left: auto;
  border-color: #2f3344;
  color: var(--cyan);
  font-size: 12px;
}
.act-btn.save-now:hover { border-color: var(--cyan); }

/* Earlier explorations sub-table */
.sub-section-title {
  font: 700 12.5px/1.3 ui-monospace, monospace;
  color: var(--cyan);
  margin: 12px 0 6px;
}
.empty-msg {
  padding: 18px;
  text-align: center;
  color: var(--sub);
  font-size: 13px;
}

.kbd-hint {
  margin-top: 10px;
  font: 500 11px/1.3 ui-monospace, monospace;
  color: var(--muted);
  display: flex;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
</head>
<body>
<div class="shell">
  <div class="topbar">
    <div class="eyebrow">KARAOKE PLAYGROUND 4 &nbsp;/&nbsp; SKRILLEX — WITH YOU, FRIENDS (LONG DRIVE)</div>
    <div class="nav-links">
      <a class="nav-pill" href="/karaoke/tracks/default-transitions/">Default Transitions</a>
      <a class="nav-pill" href="/karaoke/tracks/continuous-mix-review/">Continuous Mix</a>
      <a class="nav-pill" href="/karaoke/tracks/approval-queue/">← Approval Queue</a>
      <button class="nav-pill refresh-btn" id="refresh-btn" type="button">↻ Refresh Live Data</button>
    </div>
  </div>

  <div class="hero">
    <div>
      <h1>Long Drive — Unified Real Matrix</h1>
      <p class="subtitle">
        All 4 parts of <b>With You, Friends (Long Drive)</b> in one live 2D matrix with seamless mid-playback cell switching, waveform scrubbing, and zero split state — every comment &amp; approval syncs directly with the canonical review APIs and auto-picks up new Drop 1 renders.
      </p>
    </div>
    <div class="sync-pill" id="sync-pill"><span class="sync-dot"></span><span id="sync-text">Loading live manifests…</span></div>
  </div>

  <div class="part-tabs" role="tablist" aria-label="Long Drive Song Parts" id="part-tabs"></div>

  <div class="workspace">
    <div class="matrix-col" id="matrix-col">
      <div class="card"><div class="empty-msg">Loading Long Drive matrices…</div></div>
    </div>

    <aside class="deck-col" aria-label="Audio Player and Cell Review">
      <div class="deck" id="deck">
        <div class="deck-eyebrow">
          <span class="deck-part-tag" id="deck-part-tag">READY</span>
          <span class="deck-api-tag" id="deck-api-tag"></span>
        </div>
        <h2 class="deck-title" id="deck-title">Click any matrix cell to audition</h2>
        <div class="deck-pills" id="deck-pills"></div>
        <div class="deck-note" id="deck-note">Select any cell in the matrix on the left. Switching cells within the same part preserves your exact playback timestamp seamlessly.</div>

        <div class="wave-box" id="wave-box" role="slider" aria-label="Audio scrubber" tabindex="0">
          <canvas id="wave-canvas"></canvas>
          <div class="wave-solo-marker" id="wave-solo-marker" style="display:none"></div>
          <div class="wave-time-overlay" id="wave-time">0:00 / 0:00</div>
        </div>

        <div class="audio-err" id="audio-err"></div>

        <div class="transport-row">
          <button class="play-btn" id="play-btn" type="button" aria-label="Play or pause">
            <svg id="play-icon" viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>
          </button>
          <button class="tbtn" id="back5-btn" type="button">-5s</button>
          <button class="tbtn" id="fwd5-btn" type="button">+5s</button>
          <button class="tbtn" id="loop-btn" type="button" aria-pressed="false">Loop</button>
          <button class="tbtn solo-btn" id="solo-btn" type="button" style="display:none">⏭ Solo Breakdown (0:24)</button>
        </div>

        <div class="rev-block">
          <div class="rev-head">
            <span class="rev-lbl" id="cell-comment-lbl">Cell Comment</span>
            <span class="save-status" id="cell-save-status"></span>
          </div>
          <textarea class="rev-input" id="cell-note-input" placeholder="Leave feedback specific to this exact cell (auto-saves)…"></textarea>
          <div class="rev-actions">
            <button class="act-btn" id="cell-done-btn" type="button" aria-pressed="false">Mark Cell Checked</button>
            <button class="act-btn good-enough-btn" id="cell-ge-btn" type="button" aria-pressed="false">~ Good enough</button>
            <button class="act-btn save-now" id="cell-save-btn" type="button">Save</button>
          </div>
        </div>

        <div class="rev-block">
          <div class="rev-head">
            <span class="rev-lbl" id="row-comment-lbl">Part / Row Overall Note</span>
            <span class="save-status" id="row-save-status"></span>
          </div>
          <textarea class="rev-input" id="row-note-input" placeholder="Overall decision or note for this row / song part (auto-saves)…"></textarea>
          <div class="rev-actions">
            <button class="act-btn" id="row-done-btn" type="button" aria-pressed="false">Mark Part Approved</button>
            <button class="act-btn good-enough-btn" id="row-ge-btn" type="button" aria-pressed="false">~ Good enough (Revisit)</button>
            <button class="act-btn save-now" id="row-save-btn" type="button">Save</button>
          </div>
        </div>

        <div class="kbd-hint">
          <span>Space: Play/Pause · ←/→: ±5s</span>
          <span id="cell-id-hint"></span>
        </div>
      </div>
    </aside>
  </div>
</div>

<script>
(() => {
  'use strict';

  const PARTS = [
    { id: 'intro',  num: 'Part 1', name: 'Intro · Wonderwall 808',        bars: 'Bars 1–17 · 0:00–0:34',   page: 'long-drive-sections-gallery', primaryRow: 's1' },
    { id: 'drop1',  num: 'Part 2', name: 'Drop 1 · Piano Vocoder Matrix', bars: 'Bars 58–76 · 1:54–2:32',  page: 'long-drive-drop1-matrix',     primaryRow: null },
    { id: 'drop2',  num: 'Part 3', name: 'Drop 2 · Robot Solo',           bars: 'Bars 77–92 · 2:32–3:04',  page: 'long-drive-sections-gallery', primaryRow: 's3' },
    { id: 'climax', num: 'Part 4', name: 'Climax · Gapless HBFS/Get Low', bars: 'Bars 144–161 · 4:46–5:22',page: 'long-drive-sections-gallery', primaryRow: 's4' },
  ];

  // Verified HTTP 200 shipped Wonderwall 808 intro clips
  const SHIPPED_INTRO_EXTRAS = [
    {
      key: 'shipped_mix',
      label: 'Shipped Full Mix (Wonderwall 808)',
      shortLabel: 'Shipped Full Mix',
      sub: 'long-drive-wonderwall-808',
      note: 'Full shipped Long Drive × Wonderwall 808 intro bounce from /karaoke/tracks/long-drive-wonderwall-808/shipped-long-drive-wonderwall-808.mp3.',
      audio: '/karaoke/tracks/long-drive-wonderwall-808/shipped-long-drive-wonderwall-808.mp3',
    },
    {
      key: 'shipped_chops',
      label: 'Shipped Wonderwall 808 Chops Solo',
      shortLabel: 'Chops Solo',
      sub: 'Isolated 808 chops',
      note: 'Isolated Wonderwall 808 vocal chops stem soloed cleanly.',
      audio: '/karaoke/tracks/long-drive-wonderwall-808/shipped-wonderwall-808-chops-solo.mp3',
    },
    {
      key: 'shipped_backing',
      label: 'Shipped Backing Intro Only',
      shortLabel: 'Backing Only',
      sub: 'Instrumental intro',
      note: 'Shipped Long Drive backing intro alone without chops.',
      audio: '/karaoke/tracks/long-drive-wonderwall-808/shipped-backing-intro-only.mp3',
    },
    {
      key: 'shipped_orig',
      label: 'Shipped Original Long Drive Ref',
      shortLabel: 'Shipped Orig Ref',
      sub: 'Reference',
      note: 'Original Skrillex Long Drive reference from the Wonderwall-808 bundle.',
      audio: '/karaoke/tracks/long-drive-wonderwall-808/shipped-original-long-drive-ref.mp3',
    },
  ];

  // Climax Break 2D Matrix Coordinates (Part 4)
  const CLIMAX_COLS = [
    { key: 'full',       label: 'Full Backing',             sub: 'All stems active' },
    { key: 'strip_syn',  label: 'Synth Chords Stripped',    sub: 'Piano + Drums + Bass' },
    { key: 'ultra',      label: 'Ultra-Stripped',           sub: 'Piano + Drums ONLY' },
    { key: 'both_out',   label: 'Piano + Synths Pulled',    sub: 'Drums + Bass ONLY' },
  ];
  const CLIMAX_ROWS = [
    {
      id: 'hbfs_piano',
      title: 'HBFS · Both on Piano Riff',
      sub: 'Gold (L) & Green (R) riding Skrillex sparkling piano riff',
      cells: { full: 'bpiano' },
    },
    {
      id: 'hbfs_pulse',
      title: 'HBFS · Both on Backing Pulse / Wall',
      sub: 'Quarter-note G → A → Bm chord stabs & wide HBFS choir wall',
      cells: { full: 'bpulse', strip_syn: 'stripwall', ultra: 'minwall' },
    },
    {
      id: 'hbfs_split',
      title: 'HBFS · Split L/R (Piano + Pulse)',
      sub: 'Gold = Piano (L) + Green = Backing Pulse (R)',
      star: true,
      cells: { full: 'split', strip_syn: 'stripsplit' },
    },
    {
      id: 'gl_hbfs',
      title: 'Get Low (High Piano) + HBFS (Pulse)',
      sub: 'Get Low takes high A4–A5 piano riff while HBFS pumps chords',
      cells: { full: 'glpiano', both_out: 'glboth' },
    },
    {
      id: 'climax_orig',
      title: 'Original Skrillex Reference',
      sub: 'Unmodified Climax Break reference mix',
      cells: { full: 'orig' },
    },
  ];

  const state = {
    part: 'drop1',
    manifests: {},   // page -> manifest json
    reviews: {},     // page -> { page, items: {} }
    filters: { engine: 'all', mode: 'all' },
    showCut: false,
    showEarlier: false,
    selected: null,  // { page, rowId, optKey, cellId, label, rowTitle, note, audio, pills[], partId }
    playing: false,
    loop: false,
    peaksCache: new Map(), // audioUrl -> Float32Array(160)
    lastSelectedByPart: {},
  };

  // Single shared audio element for crisp seamless switching
  const audio = new Audio();
  audio.preload = 'auto';
  audio.crossOrigin = 'anonymous';
  let audioCtx = null;
  let rafId = null;
  let draggingWave = false;
  let pendingSwitch = 0;

  // Debounce timers
  let cellSaveTimer = null;
  let rowSaveTimer = null;

  // DOM refs
  const $tabs = document.getElementById('part-tabs');
  const $matrixCol = document.getElementById('matrix-col');
  const $syncText = document.getElementById('sync-text');
  const $refreshBtn = document.getElementById('refresh-btn');
  const $deckPartTag = document.getElementById('deck-part-tag');
  const $deckApiTag = document.getElementById('deck-api-tag');
  const $deckTitle = document.getElementById('deck-title');
  const $deckPills = document.getElementById('deck-pills');
  const $deckNote = document.getElementById('deck-note');
  const $waveBox = document.getElementById('wave-box');
  const $waveCanvas = document.getElementById('wave-canvas');
  const $waveSoloMarker = document.getElementById('wave-solo-marker');
  const $waveTime = document.getElementById('wave-time');
  const $audioErr = document.getElementById('audio-err');
  const $playBtn = document.getElementById('play-btn');
  const $playIcon = document.getElementById('play-icon');
  const $back5Btn = document.getElementById('back5-btn');
  const $fwd5Btn = document.getElementById('fwd5-btn');
  const $loopBtn = document.getElementById('loop-btn');
  const $soloBtn = document.getElementById('solo-btn');
  const $cellCommentLbl = document.getElementById('cell-comment-lbl');
  const $cellSaveStatus = document.getElementById('cell-save-status');
  const $cellNoteInput = document.getElementById('cell-note-input');
  const $cellDoneBtn = document.getElementById('cell-done-btn');
  const $cellGeBtn = document.getElementById('cell-ge-btn');
  const $cellSaveBtn = document.getElementById('cell-save-btn');
  const $rowCommentLbl = document.getElementById('row-comment-lbl');
  const $rowSaveStatus = document.getElementById('row-save-status');
  const $rowNoteInput = document.getElementById('row-note-input');
  const $rowDoneBtn = document.getElementById('row-done-btn');
  const $rowGeBtn = document.getElementById('row-ge-btn');
  const $rowSaveBtn = document.getElementById('row-save-btn');
  const $cellIdHint = document.getElementById('cell-id-hint');

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function fmtTime(sec) {
    if (!Number.isFinite(sec) || sec < 0) return '0:00';
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  function isValidSlug(s) {
    return typeof s === 'string' && /^[a-z0-9][a-z0-9_-]{0,63}$/.test(s);
  }

  function getReviewEntry(page, id) {
    const doc = state.reviews[page];
    if (!doc || !doc.items) return null;
    return doc.items[id] || null;
  }

  function entryStatus(entry) {
    if (!entry) return 'pending';
    if (entry.status === 'good_enough' || entry.status === 'approved' || entry.status === 'pending') {
      return entry.status;
    }
    return entry.done ? 'approved' : 'pending';
  }

  function hasText(v) {
    return typeof v === 'string' && v.trim().length > 0;
  }

  async function saveReview(page, payload, statusEl) {
    if (!isValidSlug(page) || !isValidSlug(payload.id)) {
      if (statusEl) { statusEl.textContent = 'Invalid ID'; statusEl.className = 'save-status is-err'; }
      return;
    }
    if (statusEl) { statusEl.textContent = 'Saving…'; statusEl.className = 'save-status'; }
    try {
      const resp = await fetch(`/karaoke/tracks/review-api/${encodeURIComponent(page)}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const updated = await resp.json();
      state.reviews[page] = updated;
      if (statusEl) { statusEl.textContent = 'Saved ✓'; statusEl.className = 'save-status'; }
      renderPartTabs();
      renderActiveMatrix();
      syncDeckReviewUI();
    } catch (err) {
      if (statusEl) { statusEl.textContent = 'Save failed'; statusEl.className = 'save-status is-err'; }
      console.error('Review save failed:', err);
    }
  }

  // Parse Drop 1 matrix option key into structured { engine, engineLabel, engineCls, mode, modeLabel, order }
  function parseDrop1Key(key, optLabel) {
    const k = String(key || '').toLowerCase();
    if (k === 'orig') {
      return {
        engine: 'orig', engineLabel: 'Orig Ref', engineCls: 'eng-orig', engOrder: 90,
        mode: 'orig', modeLabel: 'Orig', modeShort: 'Ref', modeOrder: 90,
      };
    }

    const MODE_DEFS = [
      { suffix: '_piano_duck',      mode: 'piano_duck', label: '+Piano +Duck', short: '+P+Duck', order: 4 },
      { suffix: '_piano_solo_duck', mode: 'piano_duck', label: '+Piano +Duck', short: '+P+Duck', order: 4 },
      { suffix: '_pure_duck',       mode: 'pure_duck',  label: 'Solo Duck ★',  short: 'Duck ★',  order: 2 },
      { suffix: '_solo_duck',       mode: 'pure_duck',  label: 'Solo Duck ★',  short: 'Duck ★',  order: 2 },
      { suffix: '_duck',            mode: 'pure_duck',  label: 'Solo Duck ★',  short: 'Duck ★',  order: 2 },
      { suffix: '_piano',           mode: 'piano',      label: '+Piano',       short: '+Piano',  order: 3 },
      { suffix: '_pure',            mode: 'pure',       label: 'Pure',         short: 'Pure',    order: 1 },
    ];

    let engRaw = k;
    let modeObj = { mode: 'other', label: key, short: key, order: 50 };
    for (const m of MODE_DEFS) {
      if (k.endsWith(m.suffix)) {
        engRaw = k.slice(0, -m.suffix.length);
        modeObj = m;
        break;
      }
    }

    const ENGINE_MAP = {
      v5_real2_v2e:   { engine: 'v5_real2', label: 'v5 Real 2-Singer (v2e) ★', cls: 'eng-v2e',   order: 1, isV5: true },
      v5_real2_clean: { engine: 'v5_clean', label: 'v5 Clean Low-Harm ★',      cls: 'eng-clean', order: 2, isV5: true },
      v5_clean:       { engine: 'v5_clean', label: 'v5 Clean Low-Harm ★',      cls: 'eng-clean', order: 2, isV5: true },
      v2e_clean:      { engine: 'v5_clean', label: 'v5 Clean Low-Harm ★',      cls: 'eng-clean', order: 2, isV5: true },
      v2e_low:        { engine: 'v5_clean', label: 'v5 Clean Low-Harm ★',      cls: 'eng-clean', order: 2, isV5: true },
      lowchorus:      { engine: 'v5_clean', label: 'v5 Clean Low-Harm ★',      cls: 'eng-clean', order: 2, isV5: true },
      clean_v2e:      { engine: 'v5_clean', label: 'v5 Clean Low-Harm ★',      cls: 'eng-clean', order: 2, isV5: true },
      clean:          { engine: 'v5_clean', label: 'v5 Clean Low-Harm ★',      cls: 'eng-clean', order: 2, isV5: true },
      v2e:            { engine: 'v2e',      label: 'Real Piano (v2e)',          cls: 'eng-v2e',   order: 3, isV5: false },
      at:             { engine: 'at',       label: 'AutoTune (at)',             cls: 'eng-at',    order: 4, isV5: false },
      at_synth:       { engine: 'at',       label: 'AutoTune (at)',             cls: 'eng-at',    order: 4, isV5: false },
      combo:          { engine: 'combo',    label: 'Combo (v2e + AT)',          cls: 'eng-combo', order: 5, isV5: false },
    };

    const eDef = ENGINE_MAP[engRaw] || {
      engine: engRaw || 'other',
      label: engRaw ? engRaw.replace(/_/g, ' ').toUpperCase() : (optLabel || key),
      cls: 'eng-clean',
      order: engRaw.startsWith('v5') ? 2 : 10,
      isV5: engRaw.startsWith('v5'),
    };

    return {
      engine: eDef.engine,
      engineLabel: eDef.label,
      engineCls: eDef.cls,
      engOrder: eDef.order,
      isV5: Boolean(eDef.isV5),
      mode: modeObj.mode,
      modeLabel: modeObj.label,
      modeShort: modeObj.short,
      modeOrder: modeObj.order,
    };
  }

  function isCutOptionKey(key, label = '') {
    const k = String(key || '').toLowerCase();
    const s = `${k} ${label || ''}`.toLowerCase();
    return s.includes('sq_velvet') || s.includes('square_velvet') || s.includes('square-velvet')
      || s.includes('velvet square') || s.includes('v2a_') || k === 'v2a'
      || k.startsWith('cg_') || s.includes('country_grammar') || s.includes('country grammar')
      || k.startsWith('at_') || k === 'at' || s.includes('at_synth')
      || k.startsWith('combo_');
  }

  function isRowCut(row, reviewEntry) {
    const idLow = String(row.id || '').toLowerCase();
    const titleLow = String(row.title || '').toLowerCase();
    if (idLow.startsWith('cg_') || idLow.includes('country_grammar') || titleLow.includes('country grammar')
      || idLow.startsWith('hbfs') || titleLow.includes('hbfs')
      || idLow.includes('sq_velvet') || idLow.includes('square_velvet') || titleLow.includes('sq velvet') || titleLow.includes('square-velvet')) {
      return true;
    }
    const n = (reviewEntry && reviewEntry.note || '').toLowerCase();
    if (n.includes('cut this branch') || n.includes('cut branch') || n.includes('cut all cg')) return true;
    return false;
  }

  function getPartStats(part) {
    if (part.id === 'drop1') {
      const m = state.manifests['long-drive-drop1-matrix'];
      const items = (m && m.items) || [];
      let comments = 0;
      let approvedRows = 0;
      let goodEnoughRows = 0;
      let activeRows = 0;
      const rev = state.reviews['long-drive-drop1-matrix']?.items || {};
      for (const row of items) {
        const re = rev[row.id];
        if (!isRowCut(row, re)) {
          activeRows++;
          const st = entryStatus(re);
          if (st === 'approved') approvedRows++;
          else if (st === 'good_enough') goodEnoughRows++;
        }
        if (re && hasText(re.note)) comments++;
        for (const opt of (row.options || [])) {
          const ce = rev[opt.id];
          if (ce && hasText(ce.note)) comments++;
        }
      }
      // Check starred top pick cell in drop1-piano too
      const topRev = getReviewEntry('long-drive-drop1-piano', 'matrix__gl_uncut12_v2e_pure');
      const topSt = entryStatus(topRev);
      let status = 'pending';
      let badge = `${activeRows + 1} active`;
      if (approvedRows > 0) {
        status = 'approved';
        badge = `✓ ${approvedRows}/${activeRows} approved`;
      } else if (goodEnoughRows > 0 || topSt === 'good_enough') {
        status = 'good_enough';
        badge = `~ Good enough`;
      }
      return {
        status,
        approved: status === 'approved',
        badge,
        comments,
        metaLeft: `${activeRows + 1} active rows`,
      };
    }
    const page = part.page;
    const m = state.manifests[page];
    const row = m?.items?.find(it => it.id === part.primaryRow);
    const rev = state.reviews[page]?.items || {};
    const re = rev[part.primaryRow];
    const st = entryStatus(re);
    let comments = (re && hasText(re.note)) ? 1 : 0;
    const prefix = part.primaryRow + '__';
    for (const [k, v] of Object.entries(rev)) {
      if (k.startsWith(prefix) && hasText(v && v.note)) comments++;
    }
    const optCount = (row?.options?.length || 0) + (part.id === 'intro' ? SHIPPED_INTRO_EXTRAS.length : 0);
    return {
      status: st,
      approved: st === 'approved',
      badge: st === 'approved' ? '✓ Approved' : (st === 'good_enough' ? '~ Good enough' : 'Needs Review'),
      comments,
      metaLeft: `${optCount} options`,
    };
  }

  function renderPartTabs() {
    $tabs.innerHTML = PARTS.map(p => {
      const st = getPartStats(p);
      const sel = p.id === state.part;
      const stCls = st.status === 'approved'
        ? 'is-approved'
        : (st.status === 'good_enough' ? 'is-good-enough' : (st.comments > 0 ? 'has-notes' : ''));
      return `
        <button class="part-tab" type="button" role="tab" aria-selected="${sel}" data-part="${p.id}">
          <div class="part-tab-top">
            <span class="part-num">${esc(p.num)}</span>
            <span class="part-status ${stCls}">${esc(st.badge)}</span>
          </div>
          <div class="part-name">${esc(p.name)}</div>
          <div class="part-meta">
            <span>${esc(p.bars)}</span>
            <span>${st.comments ? `💬 ${st.comments}` : esc(st.metaLeft)}</span>
          </div>
        </button>
      `;
    }).join('');
    $tabs.querySelectorAll('.part-tab').forEach(btn => {
      btn.addEventListener('click', () => switchPart(btn.dataset.part));
    });
  }

  function switchPart(partId, pushUrl = true) {
    if (!PARTS.some(p => p.id === partId)) partId = 'drop1';
    const changed = state.part !== partId;
    state.part = partId;
    if (pushUrl) {
      const u = new URL(location.href);
      u.searchParams.set('part', partId);
      history.replaceState(null, '', u.toString());
    }
    if (changed && !audio.paused) {
      audio.pause();
      updatePlayIcon();
    }
    renderPartTabs();
    renderActiveMatrix();

    // Auto-select previous cell for this part or best default cell
    const savedCell = state.lastSelectedByPart[partId];
    if (savedCell) {
      selectCell(savedCell, { autoplay: false, keepTime: false });
    } else {
      const firstBtn = $matrixCol.querySelector('.cell-btn[data-cell-json]');
      if (firstBtn) {
        try {
          selectCell(JSON.parse(firstBtn.dataset.cellJson), { autoplay: false, keepTime: false });
        } catch (_) {}
      }
    }
  }

  function renderCellButton(cell, extraClass = '') {
    const rev = getReviewEntry(cell.page, cell.cellId);
    const st = entryStatus(rev);
    const hasMsg = Boolean(rev && hasText(rev.note));
    const hasDone = st === 'approved';
    const hasGE = st === 'good_enough';
    const isSel = Boolean(state.selected && state.selected.page === cell.page && state.selected.cellId === cell.cellId);
    const isPlay = isSel && !audio.paused;
    const cls = [
      'cell-btn',
      extraClass,
      isSel ? 'is-selected' : '',
      isPlay ? 'is-playing' : '',
      hasDone ? 'has-done' : '',
      hasGE ? 'has-good-enough' : '',
      hasMsg ? 'has-comment' : '',
    ].filter(Boolean).join(' ');

    const badges = [];
    if (isPlay) badges.push('<span class="badge-dot badge-play">▶</span>');
    else if (isSel) badges.push('<span class="badge-dot badge-play">●</span>');
    if (hasMsg) badges.push('<span class="badge-dot badge-msg" title="Has saved comment">💬</span>');
    if (hasDone) badges.push('<span class="badge-dot badge-ok" title="Checked / Approved">✓</span>');
    else if (hasGE) badges.push('<span class="badge-dot badge-ge" title="Good enough (revisit later)">~</span>');

    return `
      <button type="button" class="${cls}" data-cell-json="${esc(JSON.stringify(cell))}" title="${esc(cell.label)}">
        <div class="cell-main">${esc(cell.shortLabel || cell.label)}</div>
        ${cell.sub ? `<div class="cell-sub">${esc(cell.sub)}</div>` : ''}
        ${badges.length ? `<div class="cell-badges">${badges.join('')}</div>` : ''}
      </button>
    `;
  }

  function wireCellButtons(container) {
    container.querySelectorAll('.cell-btn[data-cell-json]').forEach(btn => {
      btn.addEventListener('click', () => {
        try {
          const cell = JSON.parse(btn.dataset.cellJson);
          const samePart = state.selected && state.selected.partId === cell.partId && state.selected.audio !== cell.audio;
          selectCell(cell, { autoplay: true, keepTime: samePart });
        } catch (err) {
          console.error('Bad cell payload:', err);
        }
      });
    });
  }

  // ---------------- PART 1: INTRO ----------------
  function renderIntro() {
    const page = 'long-drive-sections-gallery';
    const row = state.manifests[page]?.items?.find(it => it.id === 's1');
    const revRow = getReviewEntry(page, 's1');
    if (!row) {
      $matrixCol.innerHTML = `<div class="card"><div class="empty-msg">Intro manifest (<code>long-drive-sections-gallery</code>) not loaded.</div></div>`;
      return;
    }

    const mainCells = (row.options || []).map(o => ({
      partId: 'intro',
      page,
      rowId: 's1',
      rowTitle: row.title,
      optKey: o.key,
      cellId: o.id || `s1__${o.key}`,
      label: o.label,
      shortLabel: o.key === 'ww808' ? 'Wonderwall 808 + Clean Lead ★' : o.label,
      sub: o.version || (o.key === 'orig' ? 'Original Skrillex Ref' : ''),
      note: o.note || '',
      audio: o.audio,
      pills: ['Intro · Bars 1–17', o.key === 'ww808' ? 'Approved ★' : 'Reference'],
    }));

    const shippedCells = SHIPPED_INTRO_EXTRAS.map(x => ({
      partId: 'intro',
      page,
      rowId: 's1',
      rowTitle: row.title,
      optKey: x.key,
      cellId: `s1__${x.key}`,
      label: x.label,
      shortLabel: x.shortLabel,
      sub: x.sub,
      note: x.note,
      audio: x.audio,
      pills: ['Intro · Shipped Bundle', x.sub],
    }));

    $matrixCol.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Part 1 · Intro — Wonderwall 808 &amp; Clean Lead</h2>
          <span class="card-bars">${esc(row.bars || 'Bars 1–17 · 0:00–0:34')}</span>
        </div>
        <p class="card-desc">Persisted live to <code>long-drive-sections-gallery</code> (<code>s1</code>). Click any option to switch seamlessly mid-playback.</p>
        ${revRow && hasText(revRow.note) ? `<div class="row-note-preview" style="margin-bottom:12px">Saved Intro note: "${esc(revRow.note)}"</div>` : ''}
        <div class="sub-section-title">Primary Intro Options (s1)</div>
        <div class="option-grid">
          ${mainCells.map(c => renderCellButton(c)).join('')}
        </div>
        <div class="sub-section-title" style="margin-top:16px">Shipped Wonderwall-808 Reference Stems (Verified HTTP 200)</div>
        <div class="option-grid">
          ${shippedCells.map(c => renderCellButton(c)).join('')}
        </div>
      </div>
    `;
    wireCellButtons($matrixCol);
  }

  // Build the pinned Starred Top Pick row (Get Low 12-Bar Uncut v2e from long-drive-drop1-piano!)
  function buildStarredTopPickRow() {
    const pianoManifest = state.manifests['long-drive-drop1-piano'];
    const matrixItem = pianoManifest?.items?.find(it => it.id === 'matrix');
    if (!matrixItem) return null;
    const opts = [];
    const mapping = [
      { srcKey: 'gl_uncut12_v2e_pure',            colKey: 'v2e_pure',       isTopPick: true },
      { srcKey: 'gl_uncut12_v2e_piano',           colKey: 'v2e_piano',      isTopPick: false },
      { srcKey: 'gl_uncut12_v2e_piano_solo_duck', colKey: 'v2e_piano_duck', isTopPick: false },
    ];
    for (const m of mapping) {
      const found = (matrixItem.options || []).find(o => o.key === m.srcKey);
      if (found) {
        opts.push({
          ...found,
          _colKey: m.colKey,
          _isTopPick: m.isTopPick,
          _page: 'long-drive-drop1-piano',
          _rowId: 'matrix',
        });
      }
    }
    if (!opts.length) return null;
    return {
      id: 'gl_uncut12_starred',
      _page: 'long-drive-drop1-piano',
      _rowId: 'matrix',
      _isStarredRow: true,
      title: "★ Get Low 12-Bar Uncut ('3-6-9 → Window') — Starred Top Pick (Real Vocal v2e)",
      theme: "Holmes's ★ Top Pick · Synced live to long-drive-drop1-piano (matrix__gl_uncut12_v2e_pure)",
      options: opts,
    };
  }

  // ---------------- PART 2: DROP 1 REAL 2D MATRIX ----------------
  function renderDrop1() {
    const page = 'long-drive-drop1-matrix';
    const manifest = state.manifests[page];
    const items = manifest?.items || [];
    if (!items.length) {
      $matrixCol.innerHTML = `<div class="card"><div class="empty-msg">Drop 1 matrix manifest (<code>long-drive-drop1-matrix</code>) not loaded.</div></div>`;
      return;
    }

    const starredRow = buildStarredTopPickRow();

    // Dynamically discover all (engine, mode) columns across active + cut rows in the manifest!
    const colMap = new Map();
    const engSet = new Map();
    const modeSet = new Map();
    let cutColCount = 0;

    const activeRows = [];
    const cutRows = [];
    if (starredRow) activeRows.push(starredRow);
    for (const row of items) {
      const revRow = getReviewEntry(page, row.id);
      if (isRowCut(row, revRow)) cutRows.push(row);
      else activeRows.push(row);
    }

    const scanRows = [...activeRows, ...cutRows];
    for (const row of scanRows) {
      const rowIsCut = !row._isStarredRow && isRowCut(row, getReviewEntry(page, row.id));
      for (const opt of (row.options || [])) {
        const keyForCol = opt._colKey || opt.key;
        const parsed = parseDrop1Key(keyForCol, opt.label);
        const isCutCol = isCutOptionKey(keyForCol, opt.label);
        const colId = `${parsed.engine}::${parsed.mode}`;
        if (!colMap.has(colId)) {
          colMap.set(colId, { colId, ...parsed, isCutCol, hasActiveCell: !rowIsCut && !isCutCol, optKeys: new Set([keyForCol]) });
          if (isCutCol) cutColCount++;
        } else {
          const entry = colMap.get(colId);
          entry.optKeys.add(keyForCol);
          if (!rowIsCut && !isCutCol) entry.hasActiveCell = true;
        }
        if (!isCutCol && !rowIsCut && !engSet.has(parsed.engine)) {
          engSet.set(parsed.engine, { id: parsed.engine, label: parsed.engineLabel, cls: parsed.engineCls, order: parsed.engOrder });
        }
        if (!isCutCol && !rowIsCut && parsed.mode !== 'orig' && !modeSet.has(parsed.mode)) {
          modeSet.set(parsed.mode, { id: parsed.mode, label: parsed.modeLabel, order: parsed.modeOrder });
        }
      }
    }

    const allEngines = Array.from(engSet.values()).sort((a, b) => a.order - b.order || a.label.localeCompare(b.label));
    const allModes = Array.from(modeSet.values()).sort((a, b) => a.order - b.order || a.label.localeCompare(b.label));

    // Active table columns: ONLY active non-cut engines (v5 Real 2-Singer, v5 Clean Low-Harm, Real Piano v2e, Orig Ref)
    // Cut columns (AutoTune, Combo, Square-Velvet) appear inside the Cut/Archived table when expanded!
    const visibleCols = Array.from(colMap.values())
      .filter(c => {
        if (c.isCutCol || !c.hasActiveCell) return false;
        if (c.engine === 'orig') return (state.filters.engine === 'all' || state.filters.engine === 'v5_only') && state.filters.mode === 'all';
        if (state.filters.engine === 'v5_only') {
          if (!c.isV5) return false;
        } else if (state.filters.engine !== 'all' && c.engine !== state.filters.engine) {
          return false;
        }
        if (state.filters.mode !== 'all' && c.mode !== state.filters.mode) return false;
        return true;
      })
      .sort((a, b) => a.engOrder - b.engOrder || a.engineLabel.localeCompare(b.engineLabel) || a.modeOrder - b.modeOrder);

    const cutVisibleCols = Array.from(colMap.values())
      .sort((a, b) => a.engOrder - b.engOrder || a.engineLabel.localeCompare(b.engineLabel) || a.modeOrder - b.modeOrder);

    function groupHeaderCols(colsList) {
      const groups = [];
      for (const c of colsList) {
        const last = groups[groups.length - 1];
        if (last && last.engine === c.engine) last.cols.push(c);
        else groups.push({ engine: c.engine, label: c.engineLabel, cls: c.engineCls, cols: [c] });
      }
      return groups;
    }

    function renderMatrixRows(rowsList, colsList, isCutList = false) {
      return rowsList.map(row => {
        const rowPage = row._page || page;
        const rowId = row._rowId || row.id;
        const revRow = row._isStarredRow
          ? getReviewEntry('long-drive-drop1-piano', 'matrix__gl_uncut12_v2e_pure')
          : getReviewEntry(rowPage, rowId);
        const byCol = new Map();
        for (const opt of (row.options || [])) {
          const keyForCol = opt._colKey || opt.key;
          const parsed = parseDrop1Key(keyForCol, opt.label);
          byCol.set(`${parsed.engine}::${parsed.mode}`, { opt, parsed });
        }

        const tags = [];
        const low = `${row.id} ${row.title}`.toLowerCase();
        if (row._isStarredRow) tags.push('<span class="tag star">★ TOP PICK</span>');
        if (low.includes('v5') || (row.options || []).some(o => o.latest && !row._isStarredRow)) tags.push('<span class="tag v5">NEW v5</span>');
        if (!row._isStarredRow && (low.includes('get low') || low.includes('gl_'))) tags.push('<span class="tag star">Get Low ★</span>');
        else if (low.includes('hbfs')) tags.push('<span class="tag cut">HBFS (Cut)</span>');
        if (isCutList && !low.includes('hbfs')) tags.push('<span class="tag cut">Cut Branch</span>');
        if (!row._isStarredRow) {
          const rst = entryStatus(revRow);
          if (rst === 'approved') tags.push('<span class="tag done">✓ Approved</span>');
          else if (rst === 'good_enough') tags.push('<span class="tag good-enough">~ Good enough</span>');
        }

        const cleanTitle = row.title.replace(/^\d+\s*·\s*/, '');
        const tds = colsList.map(col => {
          const hit = byCol.get(col.colId);
          if (!hit) return `<td class="cell-td is-empty">—</td>`;
          const { opt, parsed } = hit;
          const cellPage = opt._page || rowPage;
          const cellRowId = opt._rowId || rowId;
          const isStarCell = Boolean(opt._isTopPick);
          const cell = {
            partId: 'drop1',
            page: cellPage,
            rowId: cellRowId,
            rowTitle: cleanTitle,
            optKey: opt.key,
            cellId: opt.id || `${cellRowId}__${opt.key}`,
            label: row._isStarredRow ? opt.label : `${cleanTitle} × ${opt.label}`,
            shortLabel: isStarCell ? '★ Pure' : parsed.modeShort,
            sub: isStarCell ? 'TOP PICK' : (parsed.engine === 'orig' ? 'Skrillex' : (parsed.isV5 || (opt.latest && !row._isStarredRow) ? 'v5 ★' : '')),
            note: opt.note || '',
            audio: opt.audio,
            pills: [isStarCell ? '★ Top Pick' : cleanTitle.split(':')[0].trim(), parsed.engineLabel, parsed.modeLabel],
          };
          return `<td class="cell-td">${renderCellButton(cell, isStarCell ? 'is-top-pick' : '')}</td>`;
        }).join('');

        return `
          <tr>
            <td class="row-th">
              <div class="row-head-top">${tags.join('')}</div>
              <div class="row-title">${esc(cleanTitle)}</div>
              ${row.theme ? `<div class="row-sub">${esc(row.theme)}</div>` : ''}
              ${revRow && hasText(revRow.note) ? `<div class="row-note-preview">💬 ${esc(revRow.note)}</div>` : ''}
            </td>
            ${tds}
          </tr>
        `;
      }).join('');
    }

    function buildTable(rowsList, colsList, isCutList = false) {
      if (!colsList.length) {
        return `<div class="empty-msg">No columns match the current Engine + Mode filters.</div>`;
      }
      const headerGroups = groupHeaderCols(colsList);
      return `
        <div class="matrix-wrap">
          <table class="matrix">
            <thead>
              <tr class="eng-row">
                <th class="corner-th" rowspan="2">Chant / Arrangement<br><span style="font-weight:500;color:var(--muted)">Rows × (Engine · Piano/Duck)</span></th>
                ${headerGroups.map(g => `<th class="${esc(g.cls)}" colspan="${g.cols.length}">${esc(g.label)}</th>`).join('')}
              </tr>
              <tr>
                ${colsList.map(c => `<th class="${esc(c.engineCls)}">${esc(c.modeLabel)}</th>`).join('')}
              </tr>
            </thead>
            <tbody>
              ${renderMatrixRows(rowsList, colsList, isCutList)}
            </tbody>
          </table>
        </div>
      `;
    }

    // Starred Top Pick Banner (gl_uncut12 × v2e Pure from long-drive-drop1-piano!)
    let topPickBannerHtml = '';
    let topPickCellPayload = null;
    if (starredRow) {
      const topOpt = starredRow.options.find(o => o._isTopPick) || starredRow.options[0];
      const topRev = getReviewEntry('long-drive-drop1-piano', topOpt.id);
      topPickCellPayload = {
        partId: 'drop1',
        page: 'long-drive-drop1-piano',
        rowId: 'matrix',
        rowTitle: starredRow.title,
        optKey: topOpt.key,
        cellId: topOpt.id,
        label: topOpt.label,
        shortLabel: '★ Pure',
        sub: 'TOP PICK',
        note: topOpt.note || '',
        audio: topOpt.audio,
        pills: ['★ Top Pick', 'Get Low 12-Bar Uncut', 'Real Piano (v2e)', 'Pure'],
      };
      topPickBannerHtml = `
        <div class="top-pick-banner">
          <div class="top-pick-info">
            <span class="top-pick-kicker">★ Holmes's Starred Top Pick · Drop 1 Contender #1</span>
            <span class="top-pick-title">Get Low 12-Bar Uncut ('3-6-9 → Window') × Real-Piano-Carrier (v2e Pure)</span>
            ${topRev && hasText(topRev.note) ? `<span class="top-pick-quote">💬 "${esc(topRev.note)}"</span>` : ''}
          </div>
          <button type="button" class="top-pick-play" id="play-top-pick-btn">▶ Play Starred Top Pick</button>
        </div>
      `;
    }

    // Build Earlier Drop 1 Explorations Drawer (s2 Gallery + long-drive-drop1-piano)
    const s2Row = state.manifests['long-drive-sections-gallery']?.items?.find(it => it.id === 's2');
    const pianoItems = state.manifests['long-drive-drop1-piano']?.items || [];
    const earlierCount = (s2Row?.options?.length || 0) + pianoItems.reduce((a, it) => a + (it.options?.length || 0), 0);

    let earlierHtml = '';
    if (state.showEarlier) {
      const blocks = [];
      if (s2Row) {
        const s2Cells = (s2Row.options || []).map(o => ({
          partId: 'drop1',
          page: 'long-drive-sections-gallery',
          rowId: 's2',
          rowTitle: s2Row.title,
          optKey: o.key,
          cellId: o.id || `s2__${o.key}`,
          label: o.label,
          shortLabel: o.label.length > 42 ? o.label.slice(0, 41) + '…' : o.label,
          sub: o.version || '',
          note: o.note || '',
          audio: o.audio,
          pills: ['Earlier Gallery (s2)', o.version || o.key],
        }));
        blocks.push(`
          <div class="sub-section-title">Long Drive Sections Gallery · s2 (Drop 1 v1→v13 Explorations)</div>
          <div class="option-grid">${s2Cells.map(c => renderCellButton(c)).join('')}</div>
        `);
      }
      for (const pItem of pianoItems) {
        const pCells = (pItem.options || []).map(o => ({
          partId: 'drop1',
          page: 'long-drive-drop1-piano',
          rowId: pItem.id,
          rowTitle: pItem.title,
          optKey: o.key,
          cellId: o.id || `${pItem.id}__${o.key}`,
          label: o.label,
          shortLabel: o.label.length > 44 ? o.label.slice(0, 43) + '…' : o.label,
          sub: o.version || o.key,
          note: o.note || '',
          audio: o.audio,
          pills: ['Drop 1 Piano Archive', pItem.id],
        }));
        blocks.push(`
          <div class="sub-section-title">Drop 1 Piano Archive · ${esc(pItem.title)}</div>
          <div class="option-grid">${pCells.map(c => renderCellButton(c)).join('')}</div>
        `);
      }
      earlierHtml = blocks.join('');
    }

    const hasV5 = allEngines.some(e => e.id.startsWith('v5_'));
    const enginePills = [
      `<button type="button" class="fpill" data-fkind="engine" data-fval="all" aria-pressed="${state.filters.engine === 'all'}">All Active Real Piano</button>`,
      ...(hasV5 ? [`<button type="button" class="fpill" data-fkind="engine" data-fval="v5_only" aria-pressed="${state.filters.engine === 'v5_only'}">v5 Latest Only ★</button>`] : []),
      ...allEngines.filter(e => e.id !== 'orig').map(e =>
        `<button type="button" class="fpill" data-fkind="engine" data-fval="${esc(e.id)}" aria-pressed="${state.filters.engine === e.id}">${esc(e.label)}</button>`
      ),
    ].join('');

    const modePills = [
      `<button type="button" class="fpill" data-fkind="mode" data-fval="all" aria-pressed="${state.filters.mode === 'all'}">All Modes</button>`,
      ...allModes.map(m =>
        `<button type="button" class="fpill" data-fkind="mode" data-fval="${esc(m.id)}" aria-pressed="${state.filters.mode === m.id}">${esc(m.label)}</button>`
      ),
    ].join('');

    // Cut/Archived matrix rows include cut rows (HBFS, Country Grammar) AND cut engine columns (AutoTune, Combo, Square-Velvet) on active rows!
    const cutOnlyCols = cutVisibleCols.filter(c => c.isCutCol || c.engine === 'orig');

    $matrixCol.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Part 2 · Drop 1 — Real 2D Piano Vocoder Matrix</h2>
          <span class="card-bars">Bars 58–76 · 1:54–2:32 · Live from <code>long-drive-drop1-matrix</code> + Starred Top Pick</span>
        </div>
        <p class="card-desc">
          Laser-focused on the active <b>Get Low × Real-Piano-Carrier</b> winners (★ Starred Top Pick + new <b>v5 Real 2-Singer Undistorted Get Low</b> &amp; <b>Clean Low-Harmonic</b>). Click any cell to switch audio seamlessly at your exact playhead timestamp!
        </p>

        ${topPickBannerHtml}

        <div class="filter-bar">
          <div class="filter-group"><span class="filter-lbl">Engine</span>${enginePills}</div>
          <div class="filter-group"><span class="filter-lbl">Mode</span>${modePills}</div>
        </div>

        ${buildTable(activeRows, visibleCols, false)}

        ${(cutRows.length || cutColCount) ? `
          <button type="button" class="drawer-toggle" id="toggle-cut-btn" aria-expanded="${state.showCut}">
            <span>${state.showCut ? '▾ Hide' : '▸ Show'} Cut / Archived Branches (HBFS, Country Grammar, AutoTune, Combo, Square-Velvet · comments preserved)</span>
            <span class="tag cut">Cut</span>
          </button>
          <div class="drawer-body" id="cut-drawer" ${state.showCut ? '' : 'hidden'}>
            ${cutRows.length ? `<div class="sub-section-title">Cut Chant Branches (HBFS on Drop 1 &amp; Country Grammar)</div>${buildTable(cutRows, cutVisibleCols, true)}` : ''}
            ${cutOnlyCols.length > 1 ? `<div class="sub-section-title" style="margin-top:16px">Cut Engine Columns on Get Low (AutoTune, Combo, Square-Velvet)</div>${buildTable(activeRows.filter(r => !r._isStarredRow), cutOnlyCols, true)}` : ''}
          </div>
        ` : ''}

        <button type="button" class="drawer-toggle" id="toggle-earlier-btn" aria-expanded="${state.showEarlier}">
          <span>${state.showEarlier ? '▾ Hide' : '▸ Show'} Earlier Drop 1 Explorations (s2 Gallery &amp; Piano Iterations · ${earlierCount} clips)</span>
          <span class="tag">Archive</span>
        </button>
        <div class="drawer-body" id="earlier-drawer" ${state.showEarlier ? '' : 'hidden'}>
          ${earlierHtml}
        </div>
      </div>
    `;

    wireCellButtons($matrixCol);
    const playTopBtn = document.getElementById('play-top-pick-btn');
    if (playTopBtn && topPickCellPayload) {
      playTopBtn.addEventListener('click', () => {
        const samePart = state.selected && state.selected.partId === 'drop1' && state.selected.audio !== topPickCellPayload.audio;
        selectCell(topPickCellPayload, { autoplay: true, keepTime: samePart });
      });
    }
    $matrixCol.querySelectorAll('.fpill').forEach(btn => {
      btn.addEventListener('click', () => {
        state.filters[btn.dataset.fkind] = btn.dataset.fval;
        renderDrop1();
      });
    });
    const cutBtn = document.getElementById('toggle-cut-btn');
    if (cutBtn) {
      cutBtn.addEventListener('click', () => {
        state.showCut = !state.showCut;
        renderDrop1();
      });
    }
    const earlierBtn = document.getElementById('toggle-earlier-btn');
    if (earlierBtn) {
      earlierBtn.addEventListener('click', () => {
        state.showEarlier = !state.showEarlier;
        renderDrop1();
      });
    }
  }

  // ---------------- PART 3: DROP 2 ROBOT SOLO ----------------
  function renderDrop2() {
    const page = 'long-drive-sections-gallery';
    const row = state.manifests[page]?.items?.find(it => it.id === 's3');
    const revRow = getReviewEntry(page, 's3');
    if (!row) {
      $matrixCol.innerHTML = `<div class="card"><div class="empty-msg">Drop 2 manifest (<code>s3</code>) not loaded.</div></div>`;
      return;
    }
    const shortMap = {
      sl: '2-Singer Single Ladies ★',
      gucci: 'Gucci / Louis',
      meow: 'Meow Meow',
      pure: 'Solo-Free Bed',
      orig: 'Original Skrillex Ref',
    };
    const cells = (row.options || []).map(o => ({
      partId: 'drop2',
      page,
      rowId: 's3',
      rowTitle: row.title,
      optKey: o.key,
      cellId: o.id || `s3__${o.key}`,
      label: o.label,
      shortLabel: shortMap[o.key] || o.label,
      sub: o.version || (o.key === 'sl' ? 'Approved ★' : ''),
      note: o.note || '',
      audio: o.audio,
      pills: ['Drop 2 · Bars 77–92', o.key === 'sl' ? 'Approved ★' : (o.version || 'Option')],
    }));

    $matrixCol.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Part 3 · Drop 2 — Robot Solo Replacement</h2>
          <span class="card-bars">${esc(row.bars || 'Bars 77–92 · 2:32–3:04')}</span>
        </div>
        <p class="card-desc">Persisted live to <code>long-drive-sections-gallery</code> (<code>s3</code>). Switch mid-playback across all 5 robot-solo replacements &amp; references.</p>
        ${revRow && hasText(revRow.note) ? `<div class="row-note-preview" style="margin-bottom:12px">Saved Drop 2 note: "${esc(revRow.note)}"</div>` : ''}
        <div class="option-grid">
          ${cells.map(c => renderCellButton(c)).join('')}
        </div>
      </div>
    `;
    wireCellButtons($matrixCol);
  }

  // ---------------- PART 4: CLIMAX BREAK 2D MATRIX ----------------
  function renderClimax() {
    const page = 'long-drive-sections-gallery';
    const row = state.manifests[page]?.items?.find(it => it.id === 's4');
    const revRow = getReviewEntry(page, 's4');
    if (!row) {
      $matrixCol.innerHTML = `<div class="card"><div class="empty-msg">Climax Break manifest (<code>s4</code>) not loaded.</div></div>`;
      return;
    }

    const optByKey = new Map();
    for (const o of (row.options || [])) optByKey.set(o.key, o);
    const usedKeys = new Set();

    const rowsHtml = CLIMAX_ROWS.map(r => {
      const tds = CLIMAX_COLS.map(col => {
        const key = r.cells[col.key];
        if (!key || !optByKey.has(key)) return `<td class="cell-td is-empty">—</td>`;
        usedKeys.add(key);
        const o = optByKey.get(key);
        const cell = {
          partId: 'climax',
          page,
          rowId: 's4',
          rowTitle: row.title,
          optKey: o.key,
          cellId: o.id || `s4__${o.key}`,
          label: o.label,
          shortLabel: o.key === 'split' ? 'Split L/R ★' : (o.version || o.key.toUpperCase()),
          sub: col.label.split(' ')[0],
          note: o.note || '',
          audio: o.audio,
          pills: ['Climax · Bars 144–161', r.title, col.label],
        };
        return `<td class="cell-td">${renderCellButton(cell)}</td>`;
      }).join('');

      return `
        <tr>
          <td class="row-th">
            <div class="row-head-top">
              ${r.star ? '<span class="tag star">Top Pick ★</span>' : ''}
            </div>
            <div class="row-title">${esc(r.title)}</div>
            <div class="row-sub">${esc(r.sub)}</div>
          </td>
          ${tds}
        </tr>
      `;
    }).join('');

    const extras = (row.options || []).filter(o => !usedKeys.has(o.key));
    const extrasHtml = extras.length ? `
      <div class="sub-section-title" style="margin-top:16px">Additional Climax Options</div>
      <div class="option-grid">
        ${extras.map(o => renderCellButton({
          partId: 'climax', page, rowId: 's4', rowTitle: row.title, optKey: o.key,
          cellId: o.id || `s4__${o.key}`, label: o.label, shortLabel: o.label,
          sub: o.version || '', note: o.note || '', audio: o.audio,
          pills: ['Climax · Bars 144–161', o.version || o.key],
        })).join('')}
      </div>
    ` : '';

    $matrixCol.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Part 4 · Climax Break — 2D Voice Role × Backing Density Matrix</h2>
          <span class="card-bars">${esc(row.bars || 'Bars 144–161 · 4:46–5:22')}</span>
        </div>
        <p class="card-desc">Persisted live to <code>long-drive-sections-gallery</code> (<code>s4</code>). Rows = Chant / Voice Role, Columns = Backing Density.</p>
        ${revRow && hasText(revRow.note) ? `<div class="row-note-preview" style="margin-bottom:12px">Saved Climax note: "${esc(revRow.note)}"</div>` : ''}
        <div class="matrix-wrap">
          <table class="matrix">
            <thead>
              <tr class="eng-row">
                <th class="corner-th">Chant / Voice Role</th>
                ${CLIMAX_COLS.map((c, idx) => `<th class="${idx === 0 ? 'eng-v2e' : idx === 1 ? 'eng-clean' : idx === 2 ? 'eng-at' : 'eng-combo'}">${esc(c.label)}<br><span style="font-weight:500;font-size:10px;opacity:.8">${esc(c.sub)}</span></th>`).join('')}
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
        ${extrasHtml}
      </div>
    `;
    wireCellButtons($matrixCol);
  }

  function renderActiveMatrix() {
    if (state.part === 'intro') renderIntro();
    else if (state.part === 'drop1') renderDrop1();
    else if (state.part === 'drop2') renderDrop2();
    else renderClimax();
  }

  // ---------------- PLAYER & WAVEFORM ----------------
  function selectCell(cell, { autoplay = true, keepTime = false } = {}) {
    const prevTime = keepTime && Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
    const wasPlaying = !audio.paused;
    const sameAudio = state.selected && state.selected.audio === cell.audio;

    state.selected = cell;
    state.lastSelectedByPart[cell.partId] = cell;

    // Update deck info
    const partObj = PARTS.find(p => p.id === cell.partId);
    $deckPartTag.textContent = partObj ? `${partObj.num} · ${partObj.name}` : cell.partId.toUpperCase();
    $deckApiTag.textContent = cell.page;
    $deckTitle.textContent = cell.label;
    $deckPills.innerHTML = (cell.pills || []).map(p => `<span class="tag">${esc(p)}</span>`).join('');
    $deckNote.textContent = cell.note || 'Audition this option and leave per-cell notes below.';
    $soloBtn.style.display = cell.partId === 'drop1' ? '' : 'none';
    $cellIdHint.textContent = cell.cellId;
    $audioErr.style.display = 'none';

    syncDeckReviewUI();
    renderActiveMatrix();

    if (!sameAudio) {
      const switchToken = ++pendingSwitch;
      audio.src = cell.audio;
      audio.loop = state.loop;
      loadWaveformPeaks(cell.audio);

      const onReady = () => {
        if (switchToken !== pendingSwitch) return;
        if (keepTime && prevTime > 0 && Number.isFinite(audio.duration) && prevTime < audio.duration - 0.15) {
          try { audio.currentTime = prevTime; } catch (_) {}
        }
        updateTimeAndSoloMarker();
        drawWaveform();
        if (autoplay || wasPlaying) {
          audio.play().catch(err => showAudioErr(err));
        }
      };
      audio.addEventListener('loadedmetadata', onReady, { once: true });
      audio.load();
    } else if (autoplay) {
      if (audio.paused) audio.play().catch(err => showAudioErr(err));
      else audio.pause();
    }
    updatePlayIcon();
    drawWaveform();
  }

  function showAudioErr(err) {
    $audioErr.textContent = `Playback error: ${err && err.message ? err.message : 'Unable to play clip'}`;
    $audioErr.style.display = 'block';
    updatePlayIcon();
  }

  function syncDeckReviewUI() {
    const sel = state.selected;
    if (!sel) return;
    const cellRev = getReviewEntry(sel.page, sel.cellId);
    const rowRev = getReviewEntry(sel.page, sel.rowId);
    const cellSt = entryStatus(cellRev);
    const rowSt = entryStatus(rowRev);

    $cellCommentLbl.textContent = `Cell Comment (${sel.optKey})`;
    if (document.activeElement !== $cellNoteInput) {
      $cellNoteInput.value = (cellRev && cellRev.note) || '';
    }
    const cellApproved = cellSt === 'approved';
    const cellGE = cellSt === 'good_enough';
    $cellDoneBtn.setAttribute('aria-pressed', String(cellApproved));
    $cellDoneBtn.textContent = cellApproved ? '✓ Cell Checked' : 'Mark Cell Checked';
    $cellGeBtn.setAttribute('aria-pressed', String(cellGE));
    $cellGeBtn.textContent = cellGE ? '~ Good enough ✓' : '~ Good enough';

    const isDrop1 = sel.partId === 'drop1' && sel.page === 'long-drive-drop1-matrix';
    $rowCommentLbl.textContent = isDrop1 ? `Row Note (${sel.rowId})` : `Part Overall Note (${sel.rowId})`;
    if (document.activeElement !== $rowNoteInput) {
      $rowNoteInput.value = (rowRev && rowRev.note) || '';
    }
    const rowApproved = rowSt === 'approved';
    const rowGE = rowSt === 'good_enough';
    $rowDoneBtn.setAttribute('aria-pressed', String(rowApproved));
    $rowDoneBtn.textContent = rowApproved
      ? (isDrop1 ? '✓ Row Approved' : '✓ Part Approved')
      : (isDrop1 ? 'Mark Row Approved' : 'Mark Part Approved');
    $rowGeBtn.setAttribute('aria-pressed', String(rowGE));
    $rowGeBtn.textContent = rowGE ? '~ Good enough (Revisit) ✓' : '~ Good enough (Revisit)';
  }

  function updatePlayIcon() {
    const playing = !audio.paused && !audio.ended;
    $playIcon.innerHTML = playing
      ? '<path d="M6 5h4v14H6zm8 0h4v14h-4z"/>'
      : '<path d="M8 5v14l11-7z"/>';
    // Update playing indicator in active matrix without full re-render flicker
    $matrixCol.querySelectorAll('.cell-btn.is-selected').forEach(btn => {
      btn.classList.toggle('is-playing', playing);
      const badge = btn.querySelector('.badge-play');
      if (badge) badge.textContent = playing ? '▶' : '●';
    });
  }

  function updateTimeAndSoloMarker() {
    const cur = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
    const dur = Number.isFinite(audio.duration) ? audio.duration : 0;
    $waveTime.textContent = `${fmtTime(cur)} / ${fmtTime(dur)}`;
    if (state.selected && state.selected.partId === 'drop1' && dur > 25) {
      $waveSoloMarker.style.display = 'block';
      $waveSoloMarker.style.left = `${(24 / dur) * 100}%`;
    } else {
      $waveSoloMarker.style.display = 'none';
    }
  }

  async function loadWaveformPeaks(url) {
    if (!url || state.peaksCache.has(url)) {
      drawWaveform();
      return;
    }
    // Store deterministic placeholder immediately while real audio decodes
    state.peaksCache.set(url, null);
    try {
      const resp = await fetch(url);
      if (!resp.ok) return;
      const buf = await resp.arrayBuffer();
      if (!audioCtx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return;
        audioCtx = new AC();
      }
      const decoded = await audioCtx.decodeAudioData(buf.slice(0));
      const ch = decoded.getChannelData(0);
      const bins = 150;
      const peaks = new Float32Array(bins);
      let maxV = 0.001;
      for (let i = 0; i < bins; i++) {
        const start = Math.floor((i * ch.length) / bins);
        const end = Math.max(start + 1, Math.floor(((i + 1) * ch.length) / bins));
        const step = Math.max(1, Math.floor((end - start) / 400));
        let pk = 0;
        for (let j = start; j < end; j += step) {
          const v = Math.abs(ch[j]);
          if (v > pk) pk = v;
        }
        peaks[i] = pk;
        if (pk > maxV) maxV = pk;
      }
      for (let i = 0; i < bins; i++) peaks[i] = Math.max(0.08, peaks[i] / maxV);
      state.peaksCache.set(url, peaks);
      if (state.selected && state.selected.audio === url) drawWaveform();
    } catch (_) {
      // Fallback silhouette bars stay drawn cleanly
    }
  }

  function drawWaveform() {
    const rect = $waveBox.getBoundingClientRect();
    const w = Math.max(120, Math.round(rect.width));
    const h = Math.max(40, Math.round(rect.height));
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if ($waveCanvas.width !== w * dpr || $waveCanvas.height !== h * dpr) {
      $waveCanvas.width = w * dpr;
      $waveCanvas.height = h * dpr;
    }
    const ctx = $waveCanvas.getContext('2d');
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);

    const dur = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
    const frac = dur > 0 ? Math.max(0, Math.min(1, audio.currentTime / dur)) : 0;

    const url = state.selected?.audio;
    const peaks = url ? state.peaksCache.get(url) : null;
    const bins = peaks ? peaks.length : 120;
    const barW = w / bins;
    const midY = h / 2;

    for (let i = 0; i < bins; i++) {
      const p = peaks
        ? peaks[i]
        : (0.22 + 0.55 * Math.abs(Math.sin(i * 0.31 + 0.7) * Math.cos(i * 0.13)));
      const bh = Math.max(3, p * (h - 14));
      const x = i * barW;
      const played = (i + 0.5) / bins <= frac;
      ctx.fillStyle = played ? '#caf68a' : '#353a4d';
      ctx.fillRect(x + 0.6, midY - bh / 2, Math.max(1.2, barW - 1.4), bh);
    }

    // Playhead line
    if (dur > 0) {
      const px = frac * w;
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(px - 1, 0, 2, h);
    }
    ctx.restore();
  }

  function tickLoop() {
    updateTimeAndSoloMarker();
    drawWaveform();
    if (!audio.paused) {
      rafId = requestAnimationFrame(tickLoop);
    } else {
      rafId = null;
    }
  }

  function seekToClientX(clientX) {
    const dur = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
    if (!dur) return;
    const rect = $waveBox.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    audio.currentTime = frac * dur;
    updateTimeAndSoloMarker();
    drawWaveform();
  }

  // Audio events
  audio.addEventListener('play', () => {
    updatePlayIcon();
    if (!rafId) rafId = requestAnimationFrame(tickLoop);
  });
  audio.addEventListener('pause', () => {
    updatePlayIcon();
    drawWaveform();
  });
  audio.addEventListener('ended', () => {
    updatePlayIcon();
    drawWaveform();
  });
  audio.addEventListener('loadedmetadata', () => {
    updateTimeAndSoloMarker();
    drawWaveform();
  });
  audio.addEventListener('error', () => {
    showAudioErr(new Error('Audio clip could not be loaded'));
  });

  // Scrubber mouse/pointer interactions
  $waveBox.addEventListener('pointerdown', e => {
    draggingWave = true;
    $waveBox.setPointerCapture(e.pointerId);
    seekToClientX(e.clientX);
  });
  $waveBox.addEventListener('pointermove', e => {
    if (draggingWave) seekToClientX(e.clientX);
  });
  $waveBox.addEventListener('pointerup', e => {
    draggingWave = false;
    try { $waveBox.releasePointerCapture(e.pointerId); } catch (_) {}
  });

  // Transport controls
  $playBtn.addEventListener('click', () => {
    if (!state.selected) return;
    if (audio.paused) audio.play().catch(err => showAudioErr(err));
    else audio.pause();
  });
  $back5Btn.addEventListener('click', () => {
    audio.currentTime = Math.max(0, (audio.currentTime || 0) - 5);
    updateTimeAndSoloMarker(); drawWaveform();
  });
  $fwd5Btn.addEventListener('click', () => {
    const dur = Number.isFinite(audio.duration) ? audio.duration : 999;
    audio.currentTime = Math.min(dur, (audio.currentTime || 0) + 5);
    updateTimeAndSoloMarker(); drawWaveform();
  });
  $loopBtn.addEventListener('click', () => {
    state.loop = !state.loop;
    audio.loop = state.loop;
    $loopBtn.setAttribute('aria-pressed', String(state.loop));
  });
  $soloBtn.addEventListener('click', () => {
    if (!state.selected) return;
    const target = 24.0;
    if (Number.isFinite(audio.duration) && audio.duration > target) {
      audio.currentTime = target;
    } else {
      audio.currentTime = target;
    }
    if (audio.paused) audio.play().catch(err => showAudioErr(err));
    updateTimeAndSoloMarker(); drawWaveform();
  });

  // Review save handlers (3-state status: pending | good_enough | approved)
  function commitCellReview({ toggleStatus = null } = {}) {
    const sel = state.selected;
    if (!sel) return;
    const existing = getReviewEntry(sel.page, sel.cellId);
    const curSt = entryStatus(existing);
    const note = $cellNoteInput.value;
    let status = curSt;
    if (toggleStatus) {
      status = curSt === toggleStatus ? 'pending' : toggleStatus;
    } else if (curSt === 'pending' && hasText(note)) {
      status = 'approved';
    }
    const done = status === 'approved' || status === 'good_enough';
    saveReview(sel.page, {
      id: sel.cellId,
      done,
      status,
      pick: sel.optKey,
      pickLabel: sel.label,
      note,
    }, $cellSaveStatus);
  }

  function commitRowReview({ toggleStatus = null } = {}) {
    const sel = state.selected;
    if (!sel) return;
    const existing = getReviewEntry(sel.page, sel.rowId);
    const curSt = entryStatus(existing);
    const note = $rowNoteInput.value;
    let status = curSt;
    if (toggleStatus) {
      status = curSt === toggleStatus ? 'pending' : toggleStatus;
    }
    const done = status === 'approved' || status === 'good_enough';
    saveReview(sel.page, {
      id: sel.rowId,
      done,
      status,
      pick: sel.optKey,
      pickLabel: sel.label,
      note,
    }, $rowSaveStatus);
  }

  $cellNoteInput.addEventListener('input', () => {
    clearTimeout(cellSaveTimer);
    $cellSaveStatus.textContent = 'Editing…';
    cellSaveTimer = setTimeout(() => commitCellReview(), 650);
  });
  $cellNoteInput.addEventListener('blur', () => {
    clearTimeout(cellSaveTimer);
    commitCellReview();
  });
  $cellSaveBtn.addEventListener('click', () => { clearTimeout(cellSaveTimer); commitCellReview(); });
  $cellDoneBtn.addEventListener('click', () => { clearTimeout(cellSaveTimer); commitCellReview({ toggleStatus: 'approved' }); });
  $cellGeBtn.addEventListener('click', () => { clearTimeout(cellSaveTimer); commitCellReview({ toggleStatus: 'good_enough' }); });

  $rowNoteInput.addEventListener('input', () => {
    clearTimeout(rowSaveTimer);
    $rowSaveStatus.textContent = 'Editing…';
    rowSaveTimer = setTimeout(() => commitRowReview(), 650);
  });
  $rowNoteInput.addEventListener('blur', () => {
    clearTimeout(rowSaveTimer);
    commitRowReview();
  });
  $rowSaveBtn.addEventListener('click', () => { clearTimeout(rowSaveTimer); commitRowReview(); });
  $rowDoneBtn.addEventListener('click', () => { clearTimeout(rowSaveTimer); commitRowReview({ toggleStatus: 'approved' }); });
  $rowGeBtn.addEventListener('click', () => { clearTimeout(rowSaveTimer); commitRowReview({ toggleStatus: 'good_enough' }); });

  // Keyboard shortcuts
  document.addEventListener('keydown', e => {
    const tag = (e.target && e.target.tagName) || '';
    if (tag === 'TEXTAREA' || tag === 'INPUT') return;
    if (e.code === 'Space') {
      e.preventDefault();
      if (state.selected) {
        if (audio.paused) audio.play().catch(err => showAudioErr(err));
        else audio.pause();
      }
    } else if (e.code === 'ArrowLeft') {
      e.preventDefault();
      $back5Btn.click();
    } else if (e.code === 'ArrowRight') {
      e.preventDefault();
      $fwd5Btn.click();
    }
  });

  window.addEventListener('resize', () => drawWaveform());
  window.addEventListener('popstate', () => {
    const p = new URL(location.href).searchParams.get('part') || 'drop1';
    switchPart(p, false);
  });

  // Fetch all live manifests + review API states
  async function loadAllData() {
    $syncText.textContent = 'Syncing live manifests & reviews…';
    const sources = [
      'long-drive-sections-gallery',
      'long-drive-drop1-matrix',
      'long-drive-drop1-piano',
    ];
    try {
      await Promise.all(sources.flatMap(slug => [
        fetch(`/karaoke/tracks/${slug}/review-manifest.json`, { cache: 'no-store' })
          .then(r => r.ok ? r.json() : null)
          .then(d => { if (d) state.manifests[slug] = d; }),
        fetch(`/karaoke/tracks/review-api/${slug}`, { cache: 'no-store' })
          .then(r => r.ok ? r.json() : { page: slug, items: {} })
          .then(d => { state.reviews[slug] = d || { page: slug, items: {} }; }),
      ]));
      const d1Rows = state.manifests['long-drive-drop1-matrix']?.items?.length || 0;
      const d1Opts = (state.manifests['long-drive-drop1-matrix']?.items || []).reduce((a, r) => a + (r.options?.length || 0), 0);
      $syncText.textContent = `Live synced · Drop 1: ${d1Rows} rows / ${d1Opts} cells`;
    } catch (err) {
      $syncText.textContent = 'Partial load (check console)';
      console.error('Load error:', err);
    }

    const urlPart = new URL(location.href).searchParams.get('part') || state.part || 'drop1';
    switchPart(urlPart, false);
  }

  $refreshBtn.addEventListener('click', () => loadAllData());
  loadAllData();
})();
</script>
</body>
</html>
"""


def build() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(HTML_DOC, encoding="utf-8")
    print(f"Wrote {OUT_HTML} ({len(HTML_DOC):,} bytes)")
    return OUT_HTML


if __name__ == "__main__":
    build()
