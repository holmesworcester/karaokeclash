"""Two-screen Ableton-style operator desk: persistent 5-channel dock + Audio Chains / .oke Compose."""
import math
import re

from gi.repository import Gtk, Pango

from chant_choice import ChantChoice
from device_chain import AudioChainsView
from mic_mix import MicMix
from number_field import with_arrows
from oke_compose import OkeComposeView
from stage_effects import StageEffects
from stage_panel import ScreenMenu

VERTICAL = Gtk.Orientation.VERTICAL

TEXT_SCALE_MIN = 0.7
TEXT_SCALE_MAX = 2.0
TEXT_SCALE_STEP = 0.1
_FONT_SIZE_RE = re.compile(r"font-size:(\d+(?:\.\d+)?)px")
_SCREEN_PROVIDERS = {}
_current_text_scale = 1.0


def clamp_text_scale(value):
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 1.0
    if not math.isfinite(numeric):
        return 1.0
    return round(max(TEXT_SCALE_MIN, min(TEXT_SCALE_MAX, numeric)), 2)


def current_text_scale():
    return _current_text_scale


DESK_CSS = """
      #performance-desk, #performance-desk box, #performance-desk stack,
      #performance-desk viewport {background-color:#333637;color:#f0eeea;}
      #performance-desk button, #performance-desk entry, #performance-desk spinbutton,
      #performance-desk combobox, #performance-desk treeview, #performance-desk list,
      #performance-desk list row {background-image:none;background-color:#292c2d;color:#f0eeea;
        border-radius:0;box-shadow:none;text-shadow:none;border-color:#343738;}
      #performance-desk button {min-height:22px;min-width:18px;padding:2px 6px;}
      #performance-desk button:hover {background-color:#44494a;}
      #performance-desk treeview:selected, #performance-desk row:selected,
      #performance-desk button:checked {background-color:#475153;color:#ffffff;}
      #performance-desk label {color:inherit;}
      #performance-desk separator {background:#424647;min-width:1px;min-height:1px;}

      /* Compact small hover tooltips matching the dark operator desk */
      tooltip, tooltip.background {
        background-color:rgba(24,27,28,0.96);color:#e6eae8;
        border:1px solid #4a5052;border-radius:2px;box-shadow:none;padding:0;
      }
      tooltip box {background-color:transparent;padding:2px 6px;}
      tooltip label {color:#e6eae8;font-size:9.5px;text-shadow:none;}

      /* Classy auto-hiding dark overlay scrollbars everywhere on the desk */
      #performance-desk scrollbar, popover.chain-pop scrollbar {
        background-color:transparent;border:0;box-shadow:none;background-image:none;
        -GtkScrollbar-has-backward-stepper:false;-GtkScrollbar-has-forward-stepper:false;}
      #performance-desk scrollbar trough, popover.chain-pop scrollbar trough {
        background-color:transparent;border:0;box-shadow:none;background-image:none;margin:0;padding:0;}
      #performance-desk scrollbar slider, popover.chain-pop scrollbar slider {
        background-color:rgba(255,255,255,0.22);border:0;border-radius:99px;margin:2px;
        min-width:4px;min-height:4px;box-shadow:none;background-image:none;}
      #performance-desk scrollbar slider:hover, popover.chain-pop scrollbar slider:hover {
        background-color:rgba(255,255,255,0.42);}
      #performance-desk scrollbar slider:active, popover.chain-pop scrollbar slider:active {
        background-color:rgba(244,180,109,0.75);}
      #performance-desk scrolledwindow junction, popover.chain-pop scrolledwindow junction {
        background-color:transparent;border:0;}

      /* Top-right pinned corner tools (no global top bar) */
      #performance-desk #desk-transport {background-color:#3b3f40;border-left:1px solid #2b2f30;padding:0 5px;min-height:30px;}
      #performance-desk #desk-transport button {background-color:transparent;border:0;min-height:22px;min-width:24px;padding:0 4px;color:#b4bab8;}
      #performance-desk #desk-transport button:hover {background-color:#4b5152;color:#ffffff;}
      #performance-desk #desk-transport button:checked {background-color:#475153;color:#ffffff;}
      #performance-desk #desk-transport button.midi-map-btn:checked {background-color:#f4b46d;color:#242627;}
      #performance-desk #desk-transport button.loop-toggle:checked {background-color:#f4b46d;color:#242627;}
      #performance-desk #desk-transport button.loop-toggle:checked:hover {background-color:#f8c78d;color:#242627;}
      #performance-desk #desk-transport button.loop-toggle:disabled {color:#6b7271;}
      #performance-desk #desk-transport button.record-btn:checked {background-color:transparent;color:#f0383e;}
      #performance-desk #desk-transport button.record-btn:checked:hover {background-color:#4b5152;color:#ff5a5f;}
      #performance-desk #desk-transport button.studio-btn:checked {background-color:transparent;color:#f2c14e;}
      #performance-desk #desk-transport button.studio-btn:checked:hover {background-color:#4b5152;color:#ffd56b;}

      /* Segmented Playlist / Audio chains toggle */
      #performance-desk #desk-transport .view-switch,
      #performance-desk .lib-search-row .view-switch {background-color:#191b1c;border:1px solid #323637;padding:2px;}
      #performance-desk #desk-transport .view-switch button,
      #performance-desk .lib-search-row .view-switch button {min-height:18px;min-width:24px;padding:0 4px;border:0;background-color:transparent;color:#7e8583;}
      #performance-desk #desk-transport .view-switch button:hover,
      #performance-desk .lib-search-row .view-switch button:hover {background-color:#2d3132;color:#d6dad8;}
      #performance-desk #desk-transport .view-switch button:checked,
      #performance-desk .lib-search-row .view-switch button:checked {background-color:#5a6163;color:#ffffff;}
      #performance-desk #desk-transport .view-switch button:checked:hover,
      #performance-desk .lib-search-row .view-switch button:checked:hover {background-color:#666e70;color:#ffffff;}

      /* Main workspace gutter */
      #performance-desk .workspace-scroll, #performance-desk .workspace-scroll viewport {
        background-color:#17191a;border:0;box-shadow:none;}
      #performance-desk .workspace-main {background-color:#17191a;}
      #performance-desk .chains-stack {background-color:#17191a;}
      #performance-desk .chain-scroll, #performance-desk .chain-scroll viewport,
      #performance-desk .chain-strip {background-color:#2d3031;}
      #performance-desk .chain-strip {padding:2px 6px;}

      /* Ableton-style device modules */
      #performance-desk .chain-dev {background-color:#353839;border:1px solid #222526;}
      #performance-desk .chain-dev.folded {background-color:#393d3e;}
      #performance-desk .chain-dev.folded:hover {background-color:#434849;}
      #performance-desk .chain-dev.bypassed .dev-body {opacity:0.38;}
      #performance-desk .chain-dev.chant-dev.bypassed .dev-body {opacity:1.0;}
      #performance-desk .chain-dev.dragging {opacity:0.42;}
      #performance-desk .chain-dev.drop-before {border-left:2px solid #f4b46d;}
      #performance-desk .chain-dev.drop-after {border-right:2px solid #f4b46d;}
      #performance-desk .dev-head, #performance-desk .dev-head-ev {background-color:#3e4243;}
      #performance-desk .dev-head box, #performance-desk .dev-head spinner {background-color:transparent;}
      #performance-desk .dev-head {min-height:18px;padding:0 5px;border-bottom:1px solid #292c2d;}
      #performance-desk .dev-title {font-size:10.5px;font-weight:600;color:#e8ebe9;}
      #performance-desk .fold-name {font-size:10px;font-weight:500;color:#c9cecb;}
      #performance-desk .chain-dev.bypassed .fold-name {color:#7c8280;}
      #performance-desk .dev-body {background-color:#353839;padding:2px 8px 2px;}
      #performance-desk .dev-opts {background-color:#353839;padding-right:6px;border-right:1px solid #444849;}
      #performance-desk .knob-cap {font-size:9.5px;color:#c5cac8;}
      #performance-desk .knob-cap-mini {font-size:8.5px;color:#b8bfbd;}

      /* Device header micro buttons (reset + hover-only remove + GPU error dot) */
      #performance-desk .dev-head button.dev-icon-btn {min-width:16px;min-height:16px;padding:0 2px;
        background-color:transparent;border:0;color:#9ea5a3;font-size:11px;}
      #performance-desk .dev-head button.dev-icon-btn:hover {background-color:#52585a;color:#ffffff;}
      #performance-desk .dev-head button.dev-close {min-width:15px;min-height:16px;padding:0 2px;
        background-color:transparent;border:0;color:#b4bab8;font-size:11.5px;opacity:0;}
      #performance-desk .chain-dev:hover .dev-head button.dev-close,
      #performance-desk .dev-head button.dev-close:hover {opacity:0.92;}
      #performance-desk .dev-head button.dev-close:hover {background-color:#545a5c;color:#ffffff;}
      #performance-desk .dev-head .gpu-err-dot {min-width:8px;min-height:8px;border-radius:99px;
        background-color:#e05555;border:1px solid #6b2222;}

      /* Inline TAL Vocoder sections */
      #performance-desk .tal-sep {background:#464b4c;min-width:1px;}
      #performance-desk button.tal-pill {min-height:16px;min-width:44px;padding:0 4px;font-size:9px;
        background-color:#292c2d;color:#d6dad8;border:1px solid #424748;}
      #performance-desk button.tal-pill:hover {background-color:#444a4b;color:#ffffff;}
      #performance-desk button.tal-pill:checked {background-color:#f4b46d;color:#17191a;border-color:#815926;}

      /* Inline Chant selector (searchable scrollable list + exposed Bars & Speed pills) */
      #performance-desk .chant-active-badge {font-size:9.5px;color:#f4b46d;font-weight:500;}
      #performance-desk entry.chant-search-inline {background-image:none;background-color:#1a1d1e;color:#f0eeea;
        border:1px solid #3c4041;border-radius:0;box-shadow:none;min-height:20px;padding:0 5px;font-size:10px;}
      #performance-desk entry.chant-search-inline:focus {border-color:#f4b46d;}
      #performance-desk .chant-list-scroll, #performance-desk .chant-list-scroll viewport,
      #performance-desk .chant-list-box {background-color:#202324;}
      #performance-desk .chant-list-scroll {border:1px solid #3a3e3f;}
      #performance-desk button.chant-list-item {background-image:none;background-color:transparent;border:0;
        border-radius:0;box-shadow:none;min-height:17px;padding:1px 5px;font-size:10px;color:#e0e3e1;}
      #performance-desk button.chant-list-item:hover {background-color:#353a3b;color:#ffffff;}
      #performance-desk button.chant-list-item.current {background-color:#424a4b;color:#f4b46d;font-weight:600;}
      #performance-desk .chant-list-sub {color:#8a9290;font-size:9px;}
      #performance-desk button.chant-pill {background-image:none;min-height:17px;min-width:30px;padding:0 4px;
        font-size:9.5px;background-color:#292c2d;color:#d6dad8;border:1px solid #424748;border-radius:0;box-shadow:none;}
      #performance-desk button.chant-pill:hover {background-color:#444a4b;color:#ffffff;}
      #performance-desk button.chant-pill:checked {background-color:#f4b46d;color:#17191a;
        border-color:#815926;font-weight:600;}

      /* Backing Instruments mute pills (lit = audible, dim = muted) */
      #performance-desk button.inst-pill {background-image:none;min-height:20px;min-width:52px;padding:1px 7px;
        font-size:10px;background-color:#222526;color:#747c7a;border:1px solid #383c3d;border-radius:2px;box-shadow:none;}
      #performance-desk button.inst-pill:hover {background-color:#34393a;color:#d6dad8;border-color:#52595b;}
      #performance-desk button.inst-pill:checked {background-color:#f4b46d;color:#17191a;
        border-color:#815926;font-weight:600;}
      #performance-desk button.inst-pill:checked:hover {background-color:#f8c78d;color:#17191a;}

      /* Ableton amber power dot */
      #performance-desk button.pwr-dot {min-width:10px;min-height:10px;padding:0;border-radius:99px;
        background-color:#555a5c;border:1px solid #242627;}
      #performance-desk button.pwr-dot:hover {background-color:#6e7476;}
      #performance-desk button.pwr-dot:checked {background-color:#f4b46d;border-color:#7d5627;}
      #performance-desk button.pwr-dot:checked:hover {background-color:#f8c78d;}

      #performance-desk button.dev-pick {min-height:18px;padding:0 4px;font-size:10.5px;font-weight:600;
        background-color:transparent;border:0;color:#f0eeea;}
      #performance-desk button.dev-pick:hover {background-color:#4f5456;}
      #performance-desk button.dry-pick {min-width:22px;padding:2px 0;background-color:transparent;border:0;}
      #performance-desk button.dry-pick:hover {background-color:#484e50;}
      #performance-desk .dry-caret {font-size:9px;color:#8e9694;}
      #performance-desk button.mini-btn {min-height:19px;padding:1px 5px;font-size:10px;
        background-color:#292c2d;color:#f0eeea;border:0;}
      #performance-desk button.mini-btn:hover {background-color:#464b4c;}
      #performance-desk button.mini-btn:checked {background-color:#475153;color:#ffffff;}
      #performance-desk button.tune-pill {background-image:none;min-height:19px;padding:0 5px;font-size:10px;
        background-color:#292c2d;color:#f0eeea;border:1px solid #424748;border-radius:0;box-shadow:none;}
      #performance-desk button.tune-pill:hover {background-color:#464b4c;}
      #performance-desk button.tune-pill:checked {background-color:#f4b46d;color:#17191a;border-color:#815926;}
      #performance-desk button.tune-pill:disabled {background-color:transparent;color:#757c7a;border-color:#3a3e3f;}
      #performance-desk button.chain-add {min-width:24px;padding:0;background-color:#26292a;
        border:1px dashed #45494a;color:#b4bab8;font-size:14px;}
      #performance-desk button.chain-add:hover {background-color:#3a3f40;color:#ffffff;border-color:#686e70;}

      /* The picture has its own chain, in its own color. */
      #performance-desk .screen-chain {background-color:#22282d;border:1px solid #39454e;padding:3px 6px 3px 2px;}
      .screen-title {color:#7fb4d6;font-size:9.5px;font-weight:700;letter-spacing:1px;}
      #performance-desk button.screen-pill, popover button.screen-pill {background-image:none;background-color:#2c343a;border:1px solid #3c4852;border-radius:3px;
        color:#a9b6bf;font-size:10.5px;padding:0 7px;min-height:19px;min-width:22px;box-shadow:none;text-shadow:none;}
      #performance-desk button.screen-pill:hover, popover button.screen-pill:hover {background-color:#394650;color:#ffffff;}
      #performance-desk button.screen-pill:checked, popover button.screen-pill:checked {background-color:#7fc4ee;border-color:#a9dcf8;color:#10202b;font-weight:600;}
      #performance-desk .screen-main box {background-color:transparent;}
      #performance-desk .screen-label {color:#a9b6bf;font-size:10.5px;}
      #performance-desk .screen-main {padding-top:0;padding-bottom:0;}
      #performance-desk .screen-main button.screen-pill {padding:0 4px;min-height:17px;}
      #performance-desk popover.chain-pop button.chain-menu-item:checked {background-image:none;background-color:#7fc4ee;color:#10202b;}
      popover.chain-pop button.chain-menu-item:checked label {color:#10202b;}

      /* Chain & Audio I/O flat dark popovers */
      popover.chain-pop, popover.chain-pop box, popover.chain-pop viewport {background-color:#242728;color:#f2f2eb;}
      popover.chain-pop button.chain-menu-item {background-color:transparent;border:0;padding:4px 8px;font-size:11.5px;color:#f2f2eb;}
      popover.chain-pop button.chain-menu-item:hover {background-color:#3c4142;}
      popover.chain-pop button.chain-menu-item.current {background-color:#424a4b;}
      popover.chain-pop .menu-sub {color:#9aa2a0;font-size:10.5px;}
      popover.chain-pop entry.chant-search {background-image:none;background-color:#1a1d1e;color:#f0eeea;
        border:1px solid #3c4041;border-radius:0;box-shadow:none;min-height:24px;padding:1px 6px;font-size:11.5px;}
      popover.audio-io-pop {border:1px solid #3c4041;border-radius:0;box-shadow:none;}
      popover.audio-io-pop label {color:#c5cac8;font-size:11px;}
      popover.audio-io-pop separator {background:#383c3d;min-height:1px;}
      popover.audio-io-pop combobox button.combo {background-image:none;background-color:#2d3132;color:#f0eeea;
        border:1px solid #3f4445;border-radius:0;box-shadow:none;min-height:22px;padding:1px 6px;font-size:11px;}
      popover.audio-io-pop combobox button.combo:hover {background-color:#3b4041;}
      popover.audio-io-pop .buf-seg {background-color:#191b1c;border:1px solid #323637;padding:2px;}
      popover.audio-io-pop .buf-seg button {background-image:none;background-color:transparent;border:0;
        border-radius:0;box-shadow:none;color:#8c9391;min-height:20px;padding:0 8px;font-size:11px;}
      popover.audio-io-pop .buf-seg button:hover {background-color:#2d3132;color:#e0e4e2;}
      popover.audio-io-pop .buf-seg button:checked {background-color:#5a6163;color:#ffffff;}

      /* Compose screen (3 columns: sortable SongLibrary | raw read-only .oke | .oke editor) */
      #performance-desk .compose-grid {background-color:#17191a;}
      #performance-desk .compose-col {background-color:#292c2d;}
      #performance-desk .col-bar {background-color:#3b3f40;min-height:30px;padding:0 4px;}
      #performance-desk .col-bar entry {background-color:transparent;color:#f0eeea;padding:0 4px;min-height:28px;}
      #performance-desk .col-title {font-weight:500;color:#f0eeea;}
      #performance-desk .search-ic {color:#b4bab8;}
      #performance-desk button.col-btn {min-height:22px;min-width:24px;padding:0 5px;font-size:11.5px;background-color:transparent;color:#b4bab8;border:0;}
      #performance-desk button.col-btn:hover {background-color:#4b5152;color:#ffffff;}
      #performance-desk button.col-btn.primary {background-color:transparent;color:#d6dad8;}
      #performance-desk button.col-btn.primary:hover {background-color:#4b5152;color:#ffffff;}
      #performance-desk button.col-btn.saved {color:#87f5d1;}

      /* Compact uniform small font in the sortable Song | Artist | BPM list (no boxed rows) */
      #performance-desk .compose-library, #performance-desk .compose-library list,
      #performance-desk .compose-library list row {background-color:#292c2d;color:#f0eeea;border:0;border-radius:0;font-size:11px;}
      #performance-desk .compose-library list row {padding:2px 6px;}
      #performance-desk .compose-library list row:hover {background-color:#383d3e;}
      #performance-desk .compose-library list row:selected {background-color:#424a4b;color:#ffffff;}
      #performance-desk .compose-library list row:selected label {color:#ffffff;}
      #performance-desk .compose-library .detail {font-size:11px;opacity:0.78;}
      #performance-desk .compose-library .arr-star-on {color:#f4b46d;font-size:11px;}
      #performance-desk .compose-library .arr-star-off {color:#6b7371;font-size:11px;}
      #performance-desk .compose-library .arr-tags {color:#8ea5a0;font-size:10.5px;}
      #performance-desk .compose-library list row.import-row {color:#7c8482;background-color:#26292a;}
      #performance-desk .compose-library list row.import-row:hover {background-color:#303435;}
      #performance-desk .compose-library list row.import-row .import-title {color:#858d8b;}
      #performance-desk .compose-library list row.import-row .import-artist {color:#6b7371;}
      #performance-desk .compose-library list row.import-row .import-status {color:#7c8482;font-size:10px;}
      #performance-desk .compose-library list row.import-row.import-failed .import-status {color:#b0746a;}
      #performance-desk .compose-library .lib-search-row {background-color:#3b3f40;min-height:30px;}
      #performance-desk .compose-library .lib-search-row button.lib-add-btn {min-width:26px;min-height:26px;padding:0 5px;
        background-color:transparent;border:0;color:#b4bab8;font-size:14px;}
      #performance-desk .compose-library .lib-search-row button.lib-add-btn:hover {background-color:#4b5152;color:#ffffff;}
      #performance-desk .compose-library entry {min-height:30px;background-color:#3b3f40;border:0;padding:0 6px;font-size:11px;}
      #performance-desk .compose-library treeview header button {min-height:22px;padding:1px 6px;font-size:11px;
        background-color:#323637;color:#c2c7c5;border:0;border-bottom:1px solid #1f2223;}
      #performance-desk .compose-library treeview header button:hover {background-color:#3e4344;color:#ffffff;}

      /* Editor transport, section controls & playhead gutter */
      #performance-desk .editor-transport {background-color:#242627;border-bottom:1px solid #181a1b;padding:2px 5px;}
      #performance-desk .editor-transport button {background-color:transparent;border:0;min-height:22px;min-width:20px;padding:0 3px;color:#b4bab8;}
      #performance-desk .editor-transport button:hover {background-color:#44494a;color:#ffffff;}
      #performance-desk .editor-transport button.hold-btn,
      #performance-desk .editor-transport button.release-btn {font-size:10.5px;padding:0 5px;color:#9da5a3;}
      #performance-desk .editor-transport button.hold-btn.loop-active {color:#f4b46d;}
      #performance-desk .editor-transport button.release-btn.hold-active {background-color:#f4b46d;color:#1d1f20;font-weight:600;}
      #performance-desk .editor-transport button.release-btn.hold-active:hover {background-color:#f8c78d;color:#1d1f20;}
      #performance-desk .editor-transport .section-controls {background-color:transparent;}
      #performance-desk .editor-transport combobox button.combo {min-height:20px;min-width:16px;padding:0 3px;font-size:11px;
        background-color:#2d3031;color:#d6dad8;border:0;}
      #performance-desk .editor-transport combobox button.combo:hover {background-color:#44494a;color:#ffffff;}
      #performance-desk .editor-transport .editor-time {font-size:11px;color:#b4bab8;font-feature-settings:"tnum";}
      #performance-desk .oke-stage {background-color:#212425;}
      #performance-desk .oke-gutter {background-color:#1b1e1f;border-right:1px solid #2e3233;}

      /* Read-only raw .oke view & matching monospace .oke editor */
      #performance-desk .oke-readonly {background-color:#212425;padding:5px 0;}
      #performance-desk .oke-block {background-color:#212425;padding:5px 12px;}
      #performance-desk .oke-block.hovered {background-color:#2d3234;}
      #performance-desk .oke-block-text {font-family:'DejaVu Sans Mono',monospace;font-size:11.5px;color:#d6dad8;}
      #performance-desk textview.oke-editor, #performance-desk textview.oke-editor text {
        background-color:#212425;color:#eef1ed;font-family:'DejaVu Sans Mono',monospace;font-size:11.5px;}
      #performance-desk textview.oke-editor.drop-target {border:1px solid #f4b46d;}

      /* Column 3: Minimal playlist of separate arrangements & inline .oke drawer */
      #performance-desk .pl-sel-bar {background-color:#23282a;border-bottom:1px solid #384143;padding:3px 8px;min-height:28px;}
      #performance-desk .pl-sel-count {font-size:11px;font-weight:600;color:#f4b46d;}
      #performance-desk button.pl-sel-btn {min-height:20px;padding:0 8px;font-size:10.5px;
        background-color:#353b3d;color:#e6eae8;border:0;}
      #performance-desk button.pl-sel-btn:hover {background-color:#464e50;color:#ffffff;}
      #performance-desk button.pl-sel-btn.merge {background-color:#f4b46d;color:#1b1915;font-weight:600;}
      #performance-desk button.pl-sel-btn.merge:hover {background-color:#f8c78d;color:#1b1915;}
      #performance-desk button.pl-sel-btn.merge:disabled {background-color:#343839;color:#6c7371;}
      #performance-desk button.pl-sel-btn.ghost {background-color:transparent;color:#9da5a3;padding:0 5px;}
      #performance-desk button.pl-sel-btn.ghost:hover {background-color:#353b3d;color:#ffffff;}
      #performance-desk .pl-scroll, #performance-desk .pl-scroll viewport,
      #performance-desk .pl-list {background-color:#252829;}
      #performance-desk .pl-card {background-color:#292c2d;border-bottom:1px solid #2e3233;}
      #performance-desk .pl-card.is-playing {background-color:#2d312f;border-left:2px solid #f4b46d;}
      #performance-desk .pl-card.is-checked {background-color:#2b3336;}
      #performance-desk .pl-card.is-playing.is-checked {background-color:#303635;}
      #performance-desk .pl-card.flash-new {background-color:#3d3528;}
      #performance-desk .pl-card.drop-before {border-top:2px solid #f4b46d;}
      #performance-desk .pl-card.drop-after {border-bottom:2px solid #f4b46d;}
      #performance-desk .pl-card.drop-into {border:1px solid #f4b46d;}
      #performance-desk .pl-row {background-color:transparent;min-height:31px;padding:0 6px 0 4px;}
      #performance-desk .pl-row.hovered {background-color:rgba(255,255,255,0.04);}
      #performance-desk .pl-row box {background-color:transparent;}
      #performance-desk .pl-idx {font-family:'DejaVu Sans Mono',monospace;font-size:10px;color:#747c7a;}
      #performance-desk .pl-title {font-size:11.5px;font-weight:500;color:#eef1ed;}
      #performance-desk .pl-card.is-playing .pl-title {font-weight:600;color:#ffffff;}
      #performance-desk .pl-sub {font-size:11px;color:#8a9290;}
      #performance-desk .pl-bpm {font-size:10.5px;color:#868e8c;font-feature-settings:"tnum";}
      #performance-desk .pl-dirty {min-width:5px;min-height:5px;border-radius:99px;background-color:#f4b46d;}
      #performance-desk button.pl-chk {min-width:14px;min-height:14px;padding:0;background-color:#1e2122;
        border:1px solid #5e6665;color:#1b1915;}
      #performance-desk button.pl-chk:hover {border-color:#f4b46d;background-color:#282c2d;}
      #performance-desk button.pl-chk:checked {background-color:#f4b46d;border-color:#f4b46d;color:#1b1915;}
      #performance-desk button.pl-chev {min-width:20px;min-height:20px;padding:0;background-color:transparent;
        border:0;color:#8d9593;}
      #performance-desk button.pl-chev:hover {background-color:#42484a;color:#ffffff;}
      #performance-desk button.pl-chev.expanded {color:#f4b46d;}
      #performance-desk button.pl-rm {min-width:20px;min-height:20px;padding:0;background-color:transparent;
        border:0;color:#8d9593;font-size:12px;opacity:0;}
      #performance-desk .pl-row.hovered button.pl-rm,
      #performance-desk button.pl-rm:hover {opacity:1;}
      #performance-desk button.pl-rm:hover {background-color:#4c3434;color:#ff9f97;}
      #performance-desk .pl-drawer {background-color:#1e2122;border-top:1px solid #323738;}
"""


def scaled_desk_css(scale=1.0):
    scale = clamp_text_scale(scale)
    if abs(scale - 1.0) < 1e-6:
        return DESK_CSS, ""
    base = _FONT_SIZE_RE.sub(
        lambda m: f"font-size:{float(m.group(1)) * scale:.2f}px",
        DESK_CSS,
    )
    override = (
        f"#performance-desk {{font-size:{12.0 * scale:.2f}px;}}\n"
        f"popover.chain-pop {{font-size:{11.5 * scale:.2f}px;}}\n"
        f"#performance-desk scale value {{font-size:{9.5 * scale:.2f}px;}}\n"
    )
    return base, override


def apply_text_scale(window, scale=1.0):
    global _current_text_scale
    scale = clamp_text_scale(scale)
    _current_text_scale = scale
    screen = window.get_screen()
    providers = _SCREEN_PROVIDERS.get(screen)
    if providers is None:
        base_provider = Gtk.CssProvider()
        override_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(
            screen, base_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
        )
        Gtk.StyleContext.add_provider_for_screen(
            screen, override_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 3
        )
        providers = (base_provider, override_provider)
        _SCREEN_PROVIDERS[screen] = providers
    base_css, override_css = scaled_desk_css(scale)
    providers[0].load_from_data(base_css.encode("utf-8"))
    providers[1].load_from_data(override_css.encode("utf-8"))
    window.queue_draw()
    return scale


def skin(window, scale=1.0):
    window.set_name("performance-desk")
    apply_text_scale(window, scale)


def _cairo_icon(width, height, draw_fn, owner_btn):
    area = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    area.set_size_request(width, height)
    def on_draw(widget, ctx):
        color = owner_btn.get_style_context().get_color(owner_btn.get_state_flags())
        ctx.set_source_rgba(color.red, color.green, color.blue, color.alpha)
        draw_fn(ctx, widget.get_allocated_width(), widget.get_allocated_height())
        return False
    area.connect("draw", on_draw)
    return area


def _draw_playlist_icon(ctx, w, h):
    ctx.rectangle(1, 1.5, w - 2, 2.1)
    ctx.rectangle(1, h / 2 - 1.05, (w - 2) * 0.72, 2.1)
    ctx.rectangle(1, h - 3.6, (w - 2) * 0.88, 2.1)
    ctx.fill()


def _draw_chains_icon(ctx, w, h):
    ctx.set_line_width(1.4)
    for frac in (0.2, 0.5, 0.8):
        x = round(w * frac) + 0.5
        ctx.move_to(x, 1)
        ctx.line_to(x, h - 1)
    ctx.stroke()
    for frac, yfrac in ((0.2, 0.28), (0.5, 0.64), (0.8, 0.4)):
        x = round(w * frac) + 0.5
        ctx.rectangle(x - 1.8, h * yfrac - 1.3, 3.6, 2.6)
    ctx.fill()


def _draw_audio_io_icon(ctx, w, h):
    ctx.move_to(1.5, h * 0.36)
    ctx.line_to(w * 0.31, h * 0.36)
    ctx.line_to(w * 0.54, h * 0.14)
    ctx.line_to(w * 0.54, h * 0.86)
    ctx.line_to(w * 0.31, h * 0.64)
    ctx.line_to(1.5, h * 0.64)
    ctx.close_path()
    ctx.fill()
    ctx.set_line_width(1.4)
    ctx.set_line_cap(1)
    ctx.new_sub_path()
    ctx.arc(w * 0.54, h * 0.5, h * 0.24, -0.75, 0.75)
    ctx.stroke()
    ctx.new_sub_path()
    ctx.arc(w * 0.54, h * 0.5, h * 0.42, -0.82, 0.82)
    ctx.stroke()


def _draw_record_icon(ctx, w, h):
    ctx.arc(w / 2, h / 2, h * .42, 0, 6.2832)
    ctx.fill()


def _draw_plaque_icon(ctx, w, h):
    """A gold record in its frame, with the name plate under it."""
    ctx.set_line_width(1.2)
    ctx.rectangle(.6, .6, w - 1.2, h - 1.2)
    ctx.stroke()
    x, y, r = w / 2, h * .41, h * .27
    ctx.arc(x, y, r, 0, 6.2832)
    ctx.new_sub_path()
    ctx.arc_negative(x, y, r * .3, 6.2832, 0)
    ctx.fill()
    ctx.rectangle(x - w * .2, h * .78, w * .4, 1.3)
    ctx.fill()


def _draw_audience_icon(ctx, w, h):
    ctx.set_line_width(1.4)
    ctx.rectangle(1.2, 1.4, w - 2.4, h - 5.2)
    ctx.stroke()
    cx = round(w / 2) + 0.5
    ctx.move_to(cx, h - 3.8)
    ctx.line_to(cx, h - 1.2)
    ctx.move_to(w * 0.3, h - 1.2)
    ctx.line_to(w * 0.7, h - 1.2)
    ctx.stroke()


def _draw_look_icon(ctx, w, h):
    """A four-pointed spark, for the screen's theme."""
    x, y, r = w / 2, h / 2, h / 2 - .4
    ctx.move_to(x, y - r)
    for dx, dy in ((r, 0), (0, r), (-r, 0), (0, -r)):
        ctx.curve_to(x + .12*r*(dx == 0) + .12*dx, y + .12*dy, x + .12*dx, y + .12*dy, x + dx, y + dy)
    ctx.close_path()
    ctx.fill()


def init_channels(desk):
    for i in range(4):
        desk.init_mic_controls(i)
    desk.stage_effects = StageEffects(desk)
    desk.mic_mix = MicMix(desk)
    desk.midi_map.register(desk.ceiling)
    desk.midi_map.discover(desk.dj)
    desk.midi_map.discover(desk.drums)


def arrange(desk, outer, header):
    init_channels(desk)
    desk.midi_map.toggle.get_style_context().add_class("midi-map-btn")

    # Segmented Playlist / Audio chains screen switcher (Tab also toggles)
    view_switch = Gtk.Box(spacing=2, valign=Gtk.Align.CENTER)
    view_switch.get_style_context().add_class("view-switch")
    tab_compose = desk.tab_compose = Gtk.ToggleButton()
    tab_compose.set_name("desk.view.compose")
    tab_compose.get_accessible().set_name("Playlist")
    tab_compose.set_tooltip_text("Playlist — Browse songs, manage the queue, and edit .oke arrangements (Tab)")
    tab_compose.add(_cairo_icon(15, 13, _draw_playlist_icon, tab_compose))
    tab_audio = desk.tab_audio = Gtk.ToggleButton()
    tab_audio.set_name("desk.view.audio")
    tab_audio.get_accessible().set_name("Audio chains")
    tab_audio.set_tooltip_text("Audio chains — Shape backing, mic effects, voices, and screen controls (Tab)")
    tab_audio.add(_cairo_icon(15, 13, _draw_chains_icon, tab_audio))
    view_switch.pack_start(tab_compose, False, False, 0)
    view_switch.pack_start(tab_audio, False, False, 0)

    record = desk.record_button = Gtk.ToggleButton()
    record.set_name("desk.record")
    record.get_accessible().set_name("Record")
    record.get_style_context().add_class("record-btn")
    record.set_tooltip_text("Record every play as its own take")
    record.add(_cairo_icon(15, 13, _draw_record_icon, record))
    record.connect("toggled", lambda button: desk.takes.set_active(button.get_active()))

    studio = desk.mic_mix.studio
    studio.get_accessible().set_name("Emulate studio mics")
    studio.get_style_context().add_class("studio-btn")
    studio.set_tooltip_text("Emulate studio mics — Keep each song's original mix instead of lifting vocals above the backing")
    studio.add(_cairo_icon(15, 17, _draw_plaque_icon, studio))
    desk.midi_map.register(studio)

    def toggle_midi(button):
        import plugin_controls
        if button.get_active() and not plugin_controls.antares_path():
            desk.info = "Force MIDI needs Auto-Tune Advanced or Pro in the Windows VST3 folder"
            button.set_active(False)
            return
        if button.get_active() != desk.force_midi:
            desk.force_midi = button.get_active()
            desk.reload_performance()

    desk.force_midi = False
    force = desk.force_midi_button = Gtk.ToggleButton(label="Force MIDI")
    force.set_name("desk.force_midi")
    force.set_tooltip_text("Sing the vocoder and Talk Box parts through Antares Auto-Tune, one voice per pitch")
    force.connect("toggled", toggle_midi)

    fill = desk.repeat_button = Gtk.ToggleButton(label="Fill repeats")
    fill.set_name("desk.repeat_fill")
    fill.set_tooltip_text("Fill missing instrument MIDI from matching passages in this song. "
                          "The count covers the source score before mic assignments. "
                          "May fill intentional rests. Turn off for the original score.")
    fill.connect("toggled", desk.toggle_repeat_fill)
    desk.midi_map.register(fill)

    duo = desk.duo_button = Gtk.ToggleButton(label="2 players")
    duo.set_name("desk.two_player")
    duo.set_tooltip_text("Two players — Red plays the instruments and Blue sings the vocals")
    duo.set_active(desk.two_player)
    duo.connect("toggled", desk.toggle_two_player)

    audio_io = desk.audio_io_button = Gtk.Button()
    audio_io.set_name("desk.audio_io")
    audio_io.get_accessible().set_name("Audio I/O")
    audio_io.set_tooltip_text("Audio I/O — Route mic inputs, stereo outputs, and the GPU character buffer")
    audio_io.add(_cairo_icon(15, 13, _draw_audio_io_icon, audio_io))
    audio_io.connect("clicked", lambda _: desk.devices())

    audience_btn = desk.audience_button = Gtk.ToggleButton()
    audience_btn.set_name("desk.audience")
    audience_btn.get_accessible().set_name("Audience window")
    audience_btn.set_tooltip_text("Audience window — Show or hide the singers' screen window")
    audience_btn.add(_cairo_icon(15, 13, _draw_audience_icon, audience_btn))
    syncing_stage = False

    def toggle_audience(btn):
        if syncing_stage:
            return
        if btn.get_active():
            desk.show_stage()
        else:
            desk.stage.hide()

    def sync_audience(*_):
        nonlocal syncing_stage
        syncing_stage = True
        try:
            audience_btn.set_active(desk.stage.get_visible())
        finally:
            syncing_stage = False

    audience_btn.connect("toggled", toggle_audience)
    desk.stage.connect("show", sync_audience)
    desk.stage.connect("hide", sync_audience)

    look = desk.look_button = Gtk.Button()
    look.set_name("desk.look")
    look.get_accessible().set_name("Theme and windows")
    look.set_tooltip_text("Theme and windows — Pick the screen theme, windows, callouts, and pointer")
    look.add(_cairo_icon(15, 13, _draw_look_icon, look))
    look.connect("clicked", lambda w: desk.screen_menu.open(w))
    desk.screen_menu = ScreenMenu(desk, look)

    header.set_name("desk-transport")
    header.set_border_width(0)
    desk.now = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=28)
    desk.chant_choice = ChantChoice(desk)

    # Playback transport buttons (Prev / Play / Next), time, scrubber, and section controls above the .oke editor.
    editor_transport = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    editor_transport.set_name("editor-transport")
    editor_transport.get_style_context().add_class("editor-transport")
    for child in list(header.get_children()):
        header.remove(child)
        editor_transport.pack_start(child, False, False, 0)
    desk.time.get_style_context().add_class("editor-time")
    desk.seek.set_size_request(48, -1)
    editor_transport.pack_start(desk.time, False, False, 3)
    editor_transport.pack_start(desk.seek, True, True, 2)
    editor_transport.pack_end(desk.sections, False, False, 0)

    # Pinned top-right corner tools (record, loop, BPM + desk icons + Playlist/Chains toggle) — zero global top bar!
    header.set_spacing(3)
    header.set_halign(Gtk.Align.END)
    header.set_valign(Gtk.Align.START)
    for widget in (
        record,
        desk.sections.loop,
        with_arrows(desk.tempo, ""),
        desk.midi_map.toggle,
        studio,
        duo,
        force,
        fill,
        audio_io,
        audience_btn,
        look,
        view_switch,
    ):
        header.pack_start(widget, False, False, 1)
    desk.corner_tools = header

    desk.midi_map.bar.pack_end(desk.midi_map.status, False, False, 4)
    desk.midi_map.status.show()
    learn = Gtk.ScrolledWindow()
    learn.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
    learn.set_propagate_natural_height(True)
    learn.set_no_show_all(True)
    learn.add(desk.midi_map.bar)
    desk.midi_map.bar.connect("notify::visible", lambda w, _: learn.set_visible(w.get_visible()))
    outer.pack_start(learn, False, False, 0)

    # Main workspace fills 100% of the window height, with corner_tools overlaid cleanly at top-right.
    desk.chains_view = AudioChainsView(desk)
    desk.compose_view = OkeComposeView(desk, editor_transport)
    stack = desk.screen_stack = Gtk.Stack()
    stack.set_transition_type(Gtk.StackTransitionType.NONE)
    stack.add_named(desk.chains_view, "audio")
    stack.add_named(desk.compose_view, "compose")

    workspace = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=1)
    workspace.get_style_context().add_class("workspace-main")
    workspace.pack_start(desk.mic_mix, False, False, 0)
    workspace.pack_start(stack, True, True, 0)

    workspace_scroll = desk.workspace_scroll = Gtk.ScrolledWindow()
    workspace_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    workspace_scroll.set_overlay_scrolling(True)
    workspace_scroll.set_min_content_width(480)
    workspace_scroll.set_min_content_height(320)
    workspace_scroll.get_style_context().add_class("workspace-scroll")
    workspace_scroll.add(workspace)

    overlay = Gtk.Overlay()
    overlay.add(workspace_scroll)
    overlay.add_overlay(header)
    overlay.set_overlay_pass_through(header, False)
    def _reserve_corners(_w, rect):
        desk.compose_view.reserve_corner_width(rect.width)
        desk.chains_view.backing_chain.reserve_corner_width(rect.width)

    header.connect("size-allocate", _reserve_corners)
    outer.pack_start(overlay, True, True, 0)

    switching = False

    def set_screen(name):
        nonlocal switching
        if name not in ("audio", "compose"):
            return
        switching = True
        try:
            desk.current_screen = name
            stack.set_visible_child_name(name)
            tab_audio.set_active(name == "audio")
            tab_compose.set_active(name == "compose")
        finally:
            switching = False

    def on_tab_click(btn, target):
        if switching:
            return
        set_screen(target)

    tab_compose.connect("toggled", on_tab_click, "compose")
    tab_audio.connect("toggled", on_tab_click, "audio")
    desk.set_screen = set_screen
    set_screen("audio")
    desk.window.connect("show", lambda w: w.set_focus(None))
