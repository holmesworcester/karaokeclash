# `.oke` Performance Graphs — Branching Continuous Mixes

This specification extends the `.oke` performance language (see [PERFORMANCE-LANGUAGE.md](PERFORMANCE-LANGUAGE.md)) to express **branching, remerging continuous-mix performance graphs**.

A live karaoke set is rarely a rigid straight line. Different rooms warm up at different speeds, singers discover chants through repetition, and an operator wants to steer energy up, sideways, or down without breaking musical continuity. A performance graph represents a set as a **coherent directed acyclic graph (with bounded mid-song splices)** where paths can **fork** at live decision points and **remerge** cleanly at shared musical landmarks.

---

## Continuous Mix on the desk

Open **Continuous Mix** in Arrangements with an empty queue to play the first named variation, `mainline_classic`, with automatic advance. Adding the graph during another set queues its chapters next and keeps your current advance setting. Each chapter links to its regular arrangement. The desk prepares the next one while the current one plays. **2 players** works across the whole queue, including a change during a hold.

The playback choices below apply to every path through the graph. The [two-mic directives](PERFORMANCE-LANGUAGE.md#sing-with-two-mics) live only in the songs that need them. The graph keeps one set of transitions.

| Song | Red | Blue |
| --- | --- | --- |
| Sweet Dreams | Alternate the opening arp with the pad and piano chant, including both warm-up holds | Enter after the warm-up |
| Blue Monday | Open on synth, move to bass, feature the pad at 55–72 and 209–245 | Keep the long instrumental intro clear |
| Around the World | Switch from mallets to the second chant while the riff rests | Pop lead |
| Pesenka | Move from vibraphone to bass and strings at 21–44 and 75–85 | Cyrillic lead |
| Can't Get You Out of My Head | Keep the bass pulse | Lead and hook |
| Just Dance, Bodak Yellow, 9 to 5 | Keep the primary hook through the bridge and leave the extra response in the backing | Each original lead |
| Rakata | Move from synth to guitar and bass at 37–57 | Original vocal |
| Stronger | Rejoin both robots for the alternating lines and unisons | Main rap with the extra voice on the backing |
| Doin' It Right × Beez | Rejoin the two robot parts | Take the guest verses between the main lines |
| Country Grammar | Stay with the bass chant | Main rap |
| Bitter Sweet Symphony | Carry the strings and leave the lower part on the backing | Original lead |
| Wonderwall | Add the response over guitar and piano at 79–92 | Original lead |
| We Found Love | Follow the synth, bass and returning synth | Switch to the guest passage, then back to Rihanna |
| Somebody That I Used to Know | Hand off from guitar to the second chant at 52–76 | Both lead singers |
| Teardrop | Hand off from harpsichord to the low piano during rests and at 72–80 | Original lead |
| All of the Lights | Keep the horn riff | Trade the lead and rap, leaving the extra shouts on the backing |
| Two Weeks | Feature the bass at 26–40 and 58–86 | Original lead |
| Midnight Sun | Pick up the guitar and bass responses and keep them through bar 99 | Original lead |
| Dreams | Feature the second chant at 37–55 and 90–112 | Original lead |
| Baby | Switch from acoustic guitar to synth and bass at 26–42 | Lead and guest verse |

For another path, choose a variation in the renderer. The two-player segment cache is separate from the four-mic one.

```sh
scripts/oke-mix examples/continuous-mix/continuous-mix.graph.oke build/duo-preview --mix --two-player --variation gotye_arena_epic
```

## 1. Design Principles

1. **Idiomatic `.oke` syntax.** Uses the same two-space indentation, `//` comments, top-level `status`/`tags`, `=` assignments, `->` transitions, `*` default markers (as in `? Harmony = on / off*`), and `import ... from "..."` declarations as single-song `.oke` files.
2. **One unified model for single-file and multi-file authoring.** A mix graph can embed inline `.oke` arrangements inside one self-contained file, reference existing `.oke` arrangement files in the library, reference raw library recordings directly, or compose multiple graph files with `include`. Every form parses into the same `MixGraph` model.
3. **Library-first inference.** BPM, musical key, duration, active mics (`cast`), carried chants, word-level timing, and script/font properties are inferred automatically from the referenced `.oke` arrangement and `Songs/*/song.json` (`analysis.json` / `score.json`). Inline overrides are only needed when authoring drafts or overriding defaults.
4. **Principled musical & human-singer coherence.** Every edge and every fork-to-remerge join is checked against concrete tempo-stretch ratios (including half-time/double-time), Camelot/circle-of-fifths harmonic relationships, chant warm-up history, and stage layout continuity—tailored for a **human singer in their 20s–early 40s** who reliably nails canonical hooks, struggles with fast un-warmed passages or abrupt early transitions, and learns new patterns on the fly through repetition.
5. **Zero-intervention safety.** Every fork declares exactly one `*` default branch. If the operator does not arm an alternate branch before the cue boundary, the mix automatically follows the `*` path.

---

## 2. Syntax Specification

### 2.1 File Header & Metadata

A mix graph `.oke` file starts with optional standard `.oke` metadata (`status`, `tags`, `//` comments) and a `mix` header plus `start` node:

```oke
status = draft
tags = continuous-mix, branching, live

mix "Late Night Continuous Mix"
  start = sweet_dreams
  description = "Loose canonical opening, branching mid-set arp engine, epic closers"
```

### 2.2 Multi-File Composition (`import` and `include`)

Authors can keep everything in one file or split arrangements and sub-graphs across files:

```oke
// Bind external single-song .oke arrangements (resolved relative to this file,
// then under <KARAOKE_LIBRARY>/Arrangements/)
import SweetDreams from "Sweet Dreams — Arp · Full hook.oke"
import BlueMonday from "Blue Monday — Arp · Chant.oke"

// Include modular sub-graph fragments (nodes, forks, variations)
include "closers.oke"
```

Nodes can reference either an imported alias (`use SweetDreams`) or a quoted filename directly (`use "Sweet Dreams — Arp · Full hook.oke"`).

### 2.3 Nodes (`node <id> ["<Label>"]`)

Each node is a playable musical state (a song, an `.oke` arrangement, or a spliced section). A node may supply its musical material in any of three ways—all interoperable in the same graph:

1. **External `.oke` arrangement (multi-file):**
   ```oke
   node sweet_dreams "Sweet Dreams (Arp · Full hook)"
     use "Sweet Dreams — Arp · Full hook.oke"
     role = opener
     difficulty = canonical
     hold = bars 1..16
     teaches = technologic, get-low
   ```
2. **Direct library recording (for songs without a custom `.oke` yet):**
   ```oke
   node atc "Around the World (La La La)"
     song = "around-the-world-9fed42"
     cast = A
     role = opener
     difficulty = canonical
     hold = bars 1..8
   ```
3. **Inline `.oke` arrangement (true single-file):**
   ```oke
   node milkshake_groove "Milkshake Warmup"
     role = opener
     difficulty = canonical
     hold = bars 1..8
     teaches = milkshake
     oke
       A leads milkshake-e60cc3.full
         drums = -10 dB
       B loops "my milkshake" in milkshake-e60cc3 every 4 bars
         carrier = "synth bass"
         align downbeat
   ```
   The indented `oke` block is dedented and validated directly with `oke.parse()`. Active mics (`cast`), lead recording, and loop chants are extracted automatically.

#### Supported Node Properties

| Property | Values / Examples | Inferred? | Purpose |
| --- | --- | --- | --- |
| `use` | `"File.oke"` or `ImportAlias` | — | External `.oke` arrangement file |
| `song` | `"recording-id"` or `"Title"` | From `use`/`oke` lead | Library recording reference |
| `oke` | Indented `.oke` block | — | Inline single-file arrangement |
| `bpm` | `126`, `130.4` | From `analysis.json` / `score.json` | Nominal tempo (BPM) |
| `key` | `"C minor"`, `"E Mixolydian"` | From `analysis.json` / `score.json` | Musical key for harmonic checks |
| `duration` | `294s`, `4:54` | From library metadata | Playback duration |
| `cast` | `A`, `AB`, `ABCD` | From `oke.parse()` (default `A`) | Active mics (`1=full`, `2=versus`, `3-4=quad`) |
| `chants` | `technologic, get-low` | From `.oke` loops & overrides | Chants performed in this node |
| `teaches` | `milkshake, hbfs` | Defaults to `chants` | Chants/motifs this node teaches through repetition |
| `hold` | `bars 1..16`, `8 bars`, `none` | Default `none` | Holding-pattern vamp / warm-up bars |
| `difficulty` | `canonical`, `accessible`, `challenging` | Default `accessible` | Human singer difficulty tier |
| `lyric_pace` | `slow`, `steady`, `dense`, `fast` | From library WPM | Vocal articulation speed |
| `role` | `opener`, `groove`, `bridge`, `peak`, `splice`, `closer` | Default `groove` | Position in the set's emotional arc |
| `stage` | `"title-card"`, `"cyrillic-check"` | Auto-augmented | Stage graphics cues & warnings |
| `notes` | `"Loose opening vamp; let Blue settle"` | — | Operator / singer coaching note |

### 2.4 Edges & Forks (`-> target` and `* -> target`)

Outgoing transitions can be written directly inside a `node` block (convenient for reading top-to-bottom) or in a standalone `fork <from_id>` block (convenient when separating topology from node definitions):

```oke
node kylie "Can't Get You Out of My Head"
  use "Can't Get You Out of My Head (Extended Mix) — Arp · Chant.oke"
  role = groove
  difficulty = canonical
  teaches = hbfs, milkshake, get-low

  * -> just_dance "Keep dance energy: Just Dance"
      feel = ramp
      over = 8 bars
      carry = milkshake
      when = vibe:hyped
      notes = "125 -> 120 BPM smooth ease; bright major lift"

  -> bodak_yellow "Dialed-in swagger: Bodak Yellow"
      feel = cut
      hold = 4 bars
      carry = hbfs, milkshake
      when = vibe:dialed-in
      notes = "Exact 125 BPM tempo lock; A minor -> E minor (1 Camelot step)"

  -> nine_to_five "Playful curveball: 9 to 5"
      feel = loose
      over = 8 bars
      hold = 4 bars
      carry = milkshake
      key_shift = dramatic
      when = vibe:playful
```

#### Fork Rules
- A node with **0 outgoing edges** is a **terminal closer**.
- A node with **1 outgoing edge** is a **linear step** (that edge is implicitly the default even without `*`).
- A node with **2+ outgoing edges** is a **fork** and **must mark exactly one edge with `*`** as the default branch.

#### Edge Properties

| Property | Values / Examples | Meaning |
| --- | --- | --- |
| `feel` | `loose`, `ramp`, `cut`, `sharp`, `splice` | Musical transition feel (default `ramp`) |
| `over` | `4 bars`, `8 bars`, `16 beats` | Ramp or crossfade duration |
| `hold` | `4 bars`, `8 bars` | Transitional holding-pattern bars before target vocal enters |
| `carry` | `milkshake, hbfs` | Chant(s) carried continuously across the seam |
| `when` | `vibe:hyped`, `vibe:dialed-in`, `"room playful"` | Operator / room-energy hint |
| `key_shift` | `smooth`, `relative`, `lift`, `dramatic` | Harmonic shift intent (`dramatic` acknowledges intentional key jump) |
| `tempo_relation` | `direct`, `half_time`, `double_time`, `ramp`, `reset` | Explicit tempo relationship (`reset` acknowledges deliberate breakdown/restart) |
| `return` | `<node_id>` | **Splice only:** node to return to after playing the spliced passage once |
| `at` | `"bridge"`, `bar 49` | Optional cue point where a transition or splice fires |
| `notes` | `"..."` | Operator & singer coaching note |

#### Bounded Mid-Song Splices (`feel = splice`)

Sometimes a mix detours mid-song into a second track's bridge or hook and then **returns** to finish the first track—for example, cutting from *We Found Love* (130.4 BPM) sharply into *Somebody That I Used To Know* (130.4 BPM) for the bridge, then dropping straight back into *We Found Love*'s final chorus.

Naive graphs treat `A -> B -> A` as an infinite cycle. In `.oke` graphs, a `feel = splice` edge declares `return = <source_node>`:

```oke
node we_found_love "We Found Love"
  use "We Found Love — Get Busy · Full hook.oke"

  * -> two_weeks "Straight to intimate closer: Two Weeks"
      feel = ramp
      over = 8 bars

  -> gotye_splice "Mid-song bridge splice: Somebody That I Used To Know"
      feel = splice
      at = "bridge"
      return = we_found_love
      carry = get-low
      key_shift = dramatic
      when = vibe:dialed-in
```

Semantics of `feel = splice`:
- When the operator arms `gotye_splice`, playback detours to `gotye_splice` once, then **returns to `we_found_love` (post-splice state)** and continues along the non-splice exit fork (where the operator picks or defaults to one of `we_found_love`'s exit branches).
- A splice cannot re-trigger itself, keeping the graph **strictly acyclic and finite** while faithfully representing mid-song detours!

### 2.5 Remerge Coherence Contracts (`expect`)

When **2 or more incoming branches** remerge at a node, the join node may declare an `expect` block (and the validator also enforces baseline coherence checks on every remerge automatically):

```oke
node stronger "Stronger (Harder Better duo)"
  use "Stronger — Harder Better duo.oke"
  role = peak
  difficulty = challenging
  hold = bars 1..8
  expect
    max_bpm_ratio = 1.25
    max_camelot = 4
    allow_dramatic_key = true
    require_warmed = hbfs | milkshake
    cast_min = 2
```

Supported `expect` constraints:
- `max_bpm_ratio = <float>` — Maximum effective tempo ratio (accounting for direct, half-time, and double-time) allowed from any incoming branch (e.g. `1.25` = ±25%).
- `max_camelot = <int>` — Maximum Camelot wheel distance allowed unless `allow_dramatic_key = true` and the incoming edge marks `key_shift = dramatic`.
- `allow_dramatic_key = true | false` — Whether incoming edges marked `key_shift = dramatic` may bypass `max_camelot`.
- `require_warmed = a | b` (any-of) or `a, b` (all-of) — Every path reaching this join node must have already warmed up the required chant(s) earlier in the set.
- `cast_min = <int>` / `cast_max = <int>` — Active mic count bounds for incoming branches.

Violation of an explicit `expect` contract on **any** incoming branch is a validation error.

### 2.6 Named Variations (`variation <id> ["<Label>"]`)

A variation pins specific fork choices to define a named, reproducible setlist through the graph:

```oke
variation crowd_classic "Crowd Classic (English -> Just Dance -> Beez -> Two Weeks)"
  description = "Canonical crowd-pleaser arc with loose opening and smooth dance pocket"
  pick milkshake = atc
  pick kylie = just_dance
  pick stronger = doin_it_beez
  pick we_found_love = two_weeks
```

Unspecified forks automatically take their `*` default branch. When picking a `feel = splice` edge (e.g. `pick we_found_love = gotye_splice`), the post-splice exit can be selected with `pick we_found_love@return = <target>` (defaulting to the `*` non-splice exit if omitted).

---

## 3. Coherence & Human-Singer Audit Model

Every metric is grounded in vocal ergonomics, DJ beatmatching physics, and harmonic theory—no unexplained magic constants.

### 3.1 Tempo Continuity (Direct, Half-Time, Double-Time)

For an edge from $B_1$ to $B_2$, compute the minimum musical tempo ratio across direct, double-time, and half-time meters:

$$r = \min\!\left(\frac{\max(B_1, B_2)}{\min(B_1, B_2)},\; \frac{\max(2 B_1, B_2)}{\min(2 B_1, B_2)},\; \frac{\max(B_1, 2 B_2)}{\min(B_1, 2 B_2)}\right), \quad \Delta\% = (r - 1)\times 100$$

For example, *Teardrop* (76.9 BPM) into *Midnight Sun* (150.0 BPM) has a direct ratio of 1.95×, but a **double-time** ratio of $153.8 / 150.0 = 1.025$ (**2.5%**) — a razor-sharp double-time lift!

| Edge Feel | Comfortable (`OK`) | Caution (`WARN`) | Violation (`ERROR`) | Rationale |
| --- | --- | --- | --- | --- |
| `splice` | $\le 6\%$ | — | $> 6\%$ | Mid-song splice out & back demands lock-step pulse (≤1 semitone time-stretch). |
| `cut` / `sharp` | $\le 6\%$ | $6\%\text{–}12\%$ | $> 12\%$ (unless `tempo_relation = reset` or `hold`) | Hard downbeat cut above ~6% feels like a tempo lurch to live singers. |
| `ramp` | $\le 20\%$ (with `over >= 4 bars`) or $\le 12\%$ | $> 20\%$ (or $> 32\%$ without `hold`/`reset`) | — | Rubber Band / natural vocal phrasing handles gradual 15–20% ramps cleanly over 4–8 bars. |
| `loose` | $\le 35\%$ (or `tempo_relation = reset`) | $> 45\%$ without `reset` | — | Holding-pattern vamps and loose bridges let the room reset its internal pulse. |

### 3.2 Harmonic Compatibility (Camelot Wheel & Modal Equivalents)

Keys map onto the 12-position Camelot circle of fifths (`1A–12A` minor, `1B–12B` major; modes map to their shared diatonic pitch collection, e.g. `E Mixolydian` shares all 7 pitch classes with `A major` = `11B`):

- **0 steps — Exact or Relative Major/Minor** (e.g., `Eb minor (2A) <-> Gb major (2B)`, `A minor (8A) <-> C major (8B)`): 100% shared diatonic scale.
- **1 step — Adjacent Fifth** (e.g., `D minor (7A) <-> A minor (8A) <-> E minor (9A)`): differs by 1 accidental; seamless vocal pivot.
- **Parallel Major/Minor** (e.g., `A minor (8A) <-> A major (11B)`): shared tonic center; classic bright/dark lift.
- **2 steps — Energy Lift / Whole-Step Shift** (e.g., `12A -> 2A`): noticeable lift, natural over a ramp or beat break.
- **3+ steps (non-parallel)**: smooth on `loose` transitions or when explicitly annotated `key_shift = dramatic`; emits a **WARN** on unannotated `cut`/`sharp`/`splice` edges.

### 3.3 Human Singer Arc (20s–Early 40s Music Lover)

The auditor simulates a realistic human singer traversing every path from `start`:

1. **Loose Opening, Sharp Late Cuts:**
   - Opening node should be `canonical` or `accessible` (warns if `start` is `challenging`).
   - Early transitions (first step out of `opener`) warn if `feel` is `sharp` or `cut` into a `challenging` song without a `hold` runway.
2. **Learning by Repetition (Chant Warm-Up Tracking):**
   - Each node's `chants` and `teaches` add to the path's `warmed` chant set.
   - Dropping a singer into a `challenging` node or fast lyrical track (`lyric_pace = fast` or measured library `wpm >= 155`) when **none** of its chants have been warmed up earlier AND neither the node nor incoming edge provides a `hold` runway (`>= 4 bars`) raises a **WARN** ("cold drop into fast/challenging material").
   - When the same chant was introduced earlier in a canonical groove (e.g. `hbfs` / `milkshake` in *Blue Monday* and *Can't Get You Out of My Head*), arriving at *Stronger* or *Bodak Yellow* passes cleanly because the singer learned the rhythm on the fly!
3. **Vocal Fatigue Guard:**
   - Three or more consecutive `challenging` (or high-WPM) songs without a canonical/breather track or holding-pattern break emit a **WARN**.
4. **Stage Visual & Cast Continuity:**
   - Active `cast` maps directly to GPU stage layouts: `1` mic = **Full**, `2` mics = **Versus** (split with handoff comets), `3–4` mics = **Quad**.
   - Jumping directly from `1` mic (`Full`) to `3–4` mics (`Quad`) on a `cut`/`sharp` transition without a `hold` runway raises a **WARN** so extra singers aren't blindsided.
   - Library inspection automatically flags **whole-line lyrics** (no word-level highlight) and **non-Latin/Cyrillic scripts** (e.g., *Pesenka*) as stage-readiness notes/warnings.

---

## 4. Live Operator Control Model

On the Linux operator desk, a performance graph compiles into a live state machine layered cleanly on top of `PerformancePlaylist`:

1. **Active Node & Lookahead:** While playing node `u`, the desk displays `u`'s outgoing edges as armable **Next-Branch pads** beside the transport bar. The `*` default branch is pre-armed (highlighted in amber) so zero operator input always produces a complete, coherent show.
2. **Ableton-Style Quantized Arming:**
   - Pressing a branch button (mouse, keyboard shortcut `1`–`5`, or mapped MIDI note/CC pad) **arms** that outgoing edge without interrupting current audio.
   - The desk begins background-preparing the armed target's `.oke` stems/carriers immediately (reusing the existing background preparation path in Compose).
   - If the current node is sitting in a **holding pattern** (`hold = bars A..B` / `repeat bars ... forever`), exiting the hold fires cleanly on the next complete loop barline into the armed branch!
   - If the operator changes their mind before the exit cue window (e.g. switches from `Just Dance` to `9 to 5`), the new arm replaces the pending target; if too late for the outgoing ramp, the desk enters at current tempo and eases across the target's intro/hold (matching [PERFORMANCE-LANGUAGE.md](PERFORMANCE-LANGUAGE.md#choose-the-transition)).
3. **Splice Triggering:** Armed `feel = splice` edges save a single return bookmark on the current node (e.g. *We Found Love* final chorus), play the spliced passage once, and automatically re-arm the parent node's return state before advancing to its exit fork.
4. **MIDI Mapping:** Each fork slot (`branch.1` through `branch.6`, `hold.release`, `splice.arm`) maps cleanly to standard MIDI pads/buttons via the desk's MIDI map, with LED feedback showing `pre-armed (default)`, `armed (operator override)`, and `preparing`.
5. **Session Replay & Playlist Export:** Every resolved variation (or recorded live traversal) exports directly to a standard `PerformancePlaylist` queue JSON (`entries` + `current`), making any branch path immediately playable on the existing desk transport even before native graph-UI controls land.
