# Writing a performance in `.oke`

## Play the first arrangement

Open Compose with **Tab**. The stacked tracks icon beside search opens **Arrangements**. The record icon opens **Originals**. The center previews the selection and the right editor follows playback.

On a desk with the [folder library](LIBRARY.md), place [Sweet Dreams](examples/sweet-dreams-through.oke) in `Arrangements` and double-click its row. **Sweet Dreams — Arp · Full hook.oke** is already installed on the operator desk. Each file appears once, including files inside subfolders. Changes on disk refresh the browser without interrupting playback. Reopen the row to pick up changes.

To start from the recording, drag **Sweet Dreams** into a new editor. This inserts `A leads SweetDreams.full`. Use the timed lyrics in the center to drag in a quoted phrase for a loop. Press **Play** to start a new draft. Use **Save** or **Save As** to keep the arrangement.

Once a song is loaded, edit the right-hand text while it plays. Compose waits 350 ms after the last keystroke, checks the text and prepares changed recordings in the background. The edit enters on the next beat after preparation. A paused song stays paused at its current position. A change to the loop range can move the playhead if it falls outside that range.

The line below the editor shows progress or the error. Hover for the full message. Keep typing to correct it. The last good take continues, and only the newest edit can replace it. A different backing recording requires pausing and pressing **Play**. Live edits are previews until you save.

- Use the microphone-and-play icon next to mute and solo on each mic row to hear that part’s test vocal. Turn it off to sing live. The test button on **Backing** switches all assigned singers together.
- Blue sings the lead. Red sings Technologic over the arp. When the arp rests, Gold calls and Green answers over bass, pad and piano. Each singer has a separate pane.
- **Full** plays the drum stem with a passage of the original instrumental during the break. **Stripped** plays drums throughout. The lead recording follows the Blue mic in either mix.

### Sing with two mics

Turn on **2 players**, the two-people button in the top bar. Red gets the left half of the screen and plays the featured instrumental part. Blue gets the right half and sings the original vocals. The desk keeps both windows open through rests. Gold and Green disappear from the mixer, effect chains and input controls. On an M4 the usual Red and Blue connections stay in place. With only two automatic capture routes available, Blue uses the second one.

The switch applies to the queue and is remembered across launches. Flip it during a rehearsal to keep your place, tempo and hold. A plain original has one lyric sheet on Blue. Choose a chant on Red if you want words for its instrument.

Write the four-mic score once. Red follows B, fills its rests from the other instruments, rejoins lines split between partners, and prints a unison once. Blue takes complete guest lines in the gaps between the lead's lines. Keep the default for an arrangement like Sweet Dreams. The handoff from the opening chant to the chords is already in the score.

Use only the exceptions a song needs. These are independent examples from different songs.

```oke
// Blue Monday. Choose the pad over the bass while both play.
duo prefer C bars 55..72

// We Found Love. The guest recording on D supplies Blue's words during the splice.
duo lead D

// Just Dance. Stay on the synth lead and let the backing carry the bass.
duo drop C + D
```

Bar ranges include both ends. If the preferred instrument rests, the available part can still play. With **Full** backing the desk keeps omitted instruments audible for their passages. It uses the original separated stems when available. With only a stereo instrumental, it brings back the music after subtracting the drums already playing. Overlapping guest lines and dropped singers use the recorded vocal when available. **Stripped** still selects the drum bed.

For an offline check, pass `--two-player` to `scripts/bounce-oke` or `scripts/oke-mix`. The files use the existing A (Blue) and B (Red) mic letters. Run `mise run test-source-desk` on a Linux desk with the runtime installed to check switching, routing, graph playback and stem returns. `mise run test-stage` checks the themes.

### Tag and star arrangements

Put top-level `status` and `tags` directives anywhere in an `.oke` file to mark approved arrangements and organize them in **Arrangements**:

```oke
status = star
tags = party, duet, 80s
```

- `status = star`, `status = approved` and shorthand `star` all mark the arrangement as starred (`★`) in **Arrangements**. Other status names such as `status = draft` or `status = review` are also accepted.
- `tags = ...` (or repeatable `tag ...` lines) add comma-separated tags.
- In **Arrangements**, click `★` to put starred arrangements first or `Tags` to sort by tag. Search matches only the title in the **Source** column.

### Skip and loop sections on the desk

Open a saved `.oke` arrangement. The section controls appear beside the seek bar above the editor. **Loop** is at the top right, beside the record button, in both the playlist and the audio chains. Use the arrows around the section number to move within the song. The arrows around Play still change songs.

| Control | Action |
| --- | --- |
| **Sections** | Move by changes in the active parts. A chant repeating over one continuous carrier counts as one section. The two sides of a duet share one stop. |
| **◀** and **▶** | Jump backward or forward, wrapping at either end. **Ctrl+Left** and **Ctrl+Right** do the same. Playback stays paused if you were paused. |
| **Section menu** | Jump directly by mic color, MIDI instrument and bar numbers. |
| **Loop** or **Ctrl+L** | Toggle looping on the current passage or holding pattern. Turning it off releases smoothly past the loop end without jumping. |
| **Hold** or **Ctrl+H** | Idempotent loop-on (`transport.loop_on`). Engages looping on the current hold or section; tapping it again never exits the loop. |
| **Release** or **Ctrl+Shift+L** / **Ctrl+Enter** | Idempotent loop-off (`transport.loop_off`). Highlights amber while holding a pattern; tapping it releases smoothly past the loop end, and tapping again never re-engages the loop. |

The desk uses the saved carrier runs, `during` ranges, rests and explicit backing breaks. Joins and departures split overlapping parts at their shared bar boundaries. No headings or reimport are required. A chant change during a rehearsal loop replaces the take immediately, so you can hear the new chant without waiting for a later section.

### Repeat a song indefinitely

Under `A leads`, add `repeat forever` to restart the whole performance until you turn off **Loop** or change songs. To open on a particular passage, use a one-based inclusive bar range instead.

```oke
A leads SweetDreams.full
  repeat bars 16..31 forever
```

The loop uses the recorded downbeats. Every mic, the backing and the lyric panes share the same boundaries. With neither instruction, a playlist version plays through once. The desk controls work in either case.

### Holding-pattern loops

Under `A leads`, add one or more non-overlapping `hold bars A..B` lines (one-based, inclusive, with an optional label) to pause progression in a musical vamp until you deliberately release it:

```oke
A leads SweetDreams.full
  hold bars 1..4 "Intro chant warm-up"
  hold bars 17..20 "Bridge vamp"
```

- **Auto-latch**: A hold starting at bar 1 latches immediately on load; later holds latch automatically as playback enters their measured bar range (preserving pickups into the opening bar).
- **Ableton-style seamless release**: Pressing **Release** (**Ctrl+Shift+L** or **Ctrl+Enter**), toggling **Loop** off (**Ctrl+L**), or triggering the MIDI-mappable `transport.loop_off` control disarms that hold without jumping — playback finishes the current pass and flows straight past the hold’s end bar into the lead singer or next section.
- **Stage-safe idempotent controls**: Unlike a single toggle, `transport.loop_off` (**Release**) never re-engages a loop if tapped twice, and `transport.loop_on` (**Hold**, **Ctrl+H**) never releases a loop if tapped twice (if pressed inside a previously released hold, it re-catches that hold).
- **Re-arming & offline bounce**: Seeking back before a hold (or restarting at bar 1) automatically re-arms it. `bounce-oke` plays straight through holds once by default (`--hold-passes 1`); pass `--hold-passes N` to hear `N` passes of each hold before releasing.

### Sing through each arp break

Search **Arrangements** for **Sweet Dreams** and open **Arp · Full hook**. **Arp · Full hook** starts at the same words each time the arp drops out, then moves forward through the recording. The two fourteen-bar breaks reach the next verse. The later instrumental break has no duet carrier, so it stays clear.

```oke
C + D sing "to the window" ... in GetLow
  carrier "synth bass" + "synth pad" + "piano"
  when arp rests
  align downbeat
```

With `sing` and an open-ended `...`, the two singers alternate whole lyric lines for one continuous run of eligible bars. Each new run starts again at the quoted words. Use `align downbeat` to keep the pickup ahead of the first beat. The importer matches the same number of bars in both recordings, adjusting the whole duet at once with FFmpeg’s `rubberband` filter when tempos differ. Both singers’ cues follow that same timing. The backing, lead and arp keep their own clock.

A line belongs to the run if its midpoint falls before the return. The duet stops at the last sung release or the return, whichever comes first. A pickup into the next line can overlap that release in a shared vocal recording.

For continuous duets with the default robot voices, **Hold notes** starts on for both mics. The vocoder uses the first chord of the passage for a pickup, follows each new attack, and releases when the part ends. Use `hold_notes = off` to change this for either singer.

Jumping to the duet includes the pickup. **Loop** keeps the same number of bars, so an answer that runs to the downbeat can overlap the next call.

### Write a loop

Use one `A leads Title.full` and any number of non-overlapping loops on B, C and D. A, B, C and D map to Blue, Red, Gold and Green. Use a unique title without spaces or a recording ID from MIDI Zone. For finished playlist recordings, use the full `playlist-…` ID. The backing needs a drum stem and guide. Each chant needs a recorded guide, timed words and a vocal note track.

A loop selects the first matching words. Write `"first words" ... "last words"` for a range. Name existing carrier tracks with `carrier` and `+`, and optionally exclude bars with `when arp rests`. A chart declaration names a reviewed local chart for the backing. The example uses `linux-four/sweet-dreams-arp.json`.

For the Teardrop chords, choose the words once. The following part alternates recorded lines between two mic windows.

```oke
C + D loop "to the window" ... "crawl" in get-low-970afa
  carrier = chords
  during = bars 16..107
```

Change `C + D loop` to `C loops` for one singer with all the words. Both forms use the same timing. Without `every`, the desk counts from the nearest source downbeat through the last release, rounding up to a whole bar. This excerpt takes four bars, including a pickup before the first downbeat. The desk fits the recording as a whole to the backing tempo before separating the voices. The singers keep their relative timing, including overlapping releases. Each pass starts on the backing grid. Use `fit off` to keep the original speed.

You can use a vocal MIDI track from A's recording as the carrier. For an a cappella intro, try `carrier = "Backing vocals"`. To add an instrument, use `carrier = "Backing vocals" + piano`. Use the track's unique display name, ignoring case. The track needs notes and can be wordless. The loop still supplies the words and test vocal.

For example, Red can sing a phrase from another recording through the Robot chords in *Doin’ It Right*.

```oke
A leads DoinItRight.lead
B loops "buy it" in technologic-cd4715 every 2 bars
  carrier = robot
```

A note activates the bar containing its midpoint and each full bar it spans. The loop repeats from the first downbeat of each run of eligible bars and stops when the run ends. A part with no playable bars fails import.

- `fade_in = 6 bars` brings a loop in gradually on the Linux desk. The fade must fit inside the first run of eligible bars. Later runs start at full level. Seeking into the opening restores the level at that point.
- `strike = +4 dB over 175 ms` gives each new carrier chord a short accent. Use up to +12 dB over 10 to 5000 ms. Notes struck within 30 ms share one accent.
- `decay = -13 dB over 2800 ms` fades a held chord by 13 dB over 2.8 seconds. It stays at that level until the next chord starts a fresh attack. Choose a drop of up to 60 dB over 10 to 30000 ms. You can use decay alone or combine it with a strike. These controls shape the live mic and test singer before reverb, so the room keeps ringing and the backing stays at its own level.
- Use `align "window" + "wall" on beats 1, 3, 5, 6` for unevenly spaced replies. Count beats from 1 at the start of each loop. Give one increasing beat number per line and one matching word per line. In a two-bar loop in 4/4, the last two accents fall on the first two beats of the second bar. Each pickup moves with its accent at the original singing speed.
- Add `every N bars` to specify the repeat period yourself. For a solo loop with an explicit period, `align downbeat` is the default. The closest source downbeat lines up with each repetition on the backing. A pickup can start before that beat. The guide and highlighted words keep the same offsets in seconds from that beat.
- `align first word` puts the first word on the beat and fits the phrase as one clip. Add `fit off` on its own indented line to keep the original speed. Use a longer period if the words cannot fit. Existing saved takes keep their timing. When importing an older text with no alignment setting, add `align first word` to retain that entrance.
- `C + D loop` alternates the source lines, starting with C. For exact accents, `align "window" + "wall" every 2 beats` places one matching word per line on the backing. Only use that override when each line has exactly one named accent and the lines fill the loop at that spacing. When a held word overlaps a reply in a mono guide, the importer estimates the sustained frequencies from the solo vowel and assigns the remainder to the reply. Some bleed can remain. The caller can hold the vowel until their own next pickup. If necessary the importer shortens its middle while retaining the recorded release.
- `#2` after a quote takes the second match, as in `B loops "watch me" #2 ... "crank dat" in CrankThat every 2 beats`.
- MIDI supplies the notes for robot parts. The desk disables pitch correction on those mics. Omit the blend setting on a new loop to get the default robot sound. The existing `robot 0% vocal` and `wet = 100%` forms use this same default. A written dry blend such as `robot 25% vocal` uses the built-in vocoder at 75% wet. Explicit Song Builder voice presets also keep their selected engine.

#### Put words on a riff

`fit` guesses which syllable goes with which note. Use `place` to say it yourself.

```oke
B loops "yuuu" #3 + "crank dat soulja boy" #2 in CrankThat every 2 beats
  carrier = horns
  place = "yuuu crank dat soul-ja boy"
```

The words go on the carrier's attacks in order, one each. These horns play six notes every two beats, so "Soulja" takes two.

- A hyphen splits a word over several attacks. The desk listens for each syllable near its even share of the word.
- A dot skips an attack, as in `place = "yuuu . dat"`.
- A word you leave out falls between its neighbours.
- `+` joins quotes from one recording into one pass. Each can have its own `#N`.
- The syllables must use up the attacks. If they don't, the error lists the attacks that come back on every pass, in sixteenths.

A quoted `place` pattern needs one singer and a period such as `every 2 beats`. It takes the place of `fit`, `shift`, `warp`, `articulation` and `align`.

For a single recorded word that should follow every change of rhythm, omit the period and use `place = each attack`. The desk groups notes struck within 85 ms into a single chord. The word starts on that chord and shortens if it needs to make room for the next attack. The test recording follows the same cues.

```oke
B loops "meow" in playlist-kitten-meow
  carrier = "synth lead" + "electric guitar"
  place = each attack
```

[We Found Love — Meow Meow Meow](examples/arp/rihanna-we-found-love-meow.oke) opens with ten bars of nothing but “meow”, doubling like a drum build. Then the record starts and Red, Gold and Green meow its riff, six hits a bar: eight bars on one note so the room can learn it, then on the riff’s own notes. They are vocoded, and turn to a scooping talk box for the riser. Blue meows in the build-up and then sings the lead. Make the song with those bars first: `scripts/build-meow-intro`. It reads your local recording, leaves it alone, and plays the record’s first four bars twice. `theme = mochi` swaps in the drawn kittens.

### Sing the parts of one recording

Some songs have more than one voice you can hear. A recording can hold each of them as a named part with its own words, test vocal, notes and harmony. Put any of them on a mic.

```oke
A leads DoinItRight.lead
B sings DoinItRight.robot
  sound = "doin-it-right"
```

| Line | Result |
| --- | --- |
| `A leads Title.full` | Blue sings the recording's whole lyric sheet. |
| `A leads Title.pink` | Blue sings that singer's words. **Test vocal** plays only that singer. |
| `B sings Title.nate` | Red sings another part in a natural voice, on the same clock. |
| `A leads Title.pink + Title.nate` | Blue shows both singers in one window, each in their own color. The other mics stay free. |
| `sound = "doin-it-right"` | The mic goes through a vocoder that plays the part's own notes. |
| `carrier = "synth pad"` | The vocoder plays that backing track in place of the part's own notes. |
| `B + C sing Title.robot` | Two or three singers share one part, each in their own window. |
| `split = lines` | They take turns, one lyric line each. The default is `split = unison`. |
| `elide = 75%` | How long the vocoder's notes ring into the rests after them. At `0%` each is a short hit, at `100%` it holds to the next one. |

Each `sings` line takes a second window for its singer. Join parts with `+` to keep a duet in one window, for one person or two people sharing a mic. Lines they sing together appear once, in the first singer's color. **Test vocal** plays both of them, and **Autoharmony** follows whoever has a harmony at that moment.

To share one part between singers, name their mics together.

```oke
A leads DoinItRight.lead
B + C sing DoinItRight.robot
  sound = "doin-it-right"
  split = lines
  C.volume = 80%
```

With `split = lines`, B takes the first line, C the next, and so on. Each window shows only that singer's lines, and each **Test vocal** sings only those lines. With `split = unison` both have the whole part. Settings go to every singer, and `B.` or `C.` changes one of them. Cues count through all the singers' words together.

Singers can trade lines in the verses and join up in the hooks. Write `split` under a bar.

```oke
B + C sing DoinItRight.robot
  sound = "doin-it-right"
  split = lines
  at bar 17
    split = unison
  at bar 33
    split = lines
```

A line belongs to the bar where its middle falls, so a pickup goes with the line it opens. Each passage of `split = lines` starts again with B.

A vocoder can play something other than the part. Name a track of the backing by its display name, or a chart by its role, and join several with `+`. The part can be one with no notes of its own.

```oke
A leads Title.lead
B sings Title.choir
  carrier = "synth pad"
  at bar 33
    carrier = "synth pad" + bass
```

A chord holds until the track plays its next one, so words can ring over short stabs. If the track is silent through a passage the singer has, the import fails and names the bar. Change the carrier at that bar, or name a second track. A carrier can change at a bar but not on a word. Without a written `sound` or `voice` the mic uses the desk's default vocoder.

Some sounds, such as `"doin-it-right"`, hold a chord until the next one even where the part has rests. Write `elide` when a riff should stay choppy. It works on the part's own notes and on a carrier, and `elide at bar 33 = 100%` changes it from there. The rests are silent, so add a little `reverb` if they sound too bare.

Every part comes from the recording A leads. To borrow words from a different song, write a loop. A loop can quote one of that song's named parts, with `in Title.part`, and `"..."` takes everything the part sings:

```oke
C loops "..." in playlist-gotye-feat-kimbra-somebody-that-i-used-to-know--529d21be0a8631.gotye every 32 bars
  carrier = "electric bass"
```
 A mic that sings a natural part is reserved for the whole song. `lead` is the main singer and `harmony` is the harmony that follows them, unless the recording has a part with that exact name. Use a unique playlist title or the full `playlist-…` ID.

A take with named parts opens with **Autoharmony** on. Each singer is tuned to the song's key and gets the harmony that follows their own part. Giving the harmony to another singer leaves those targets in place, so turn **Harmony** off in the lead mic's **Autotune** box if you want only the live voice. See [three examples](examples/parts).

### Recording timing

Use these settings on the lead to follow its original tempo and recording-specific bars.

```text
A leads SweetDreams.full
  tempo = original
  meter = recorded
```

The full mix establishes the clock. The extracted vocal, backing, timed words and notes share recording seconds. The importer never derives a new pulse from the isolated voice. A desk edition assembled from different passages can still use explicit continuous guide anchors.

`meter = recorded` is the default. A reviewed meter applies only to its marked bars. A regular unreviewed four-count uses 4/4 provisionally. A detected count alone cannot distinguish 3/4 from 6/8. Automatic matching skips unresolved bars and requires compatible meter on both sides. Manually selected passages can trigger a warning with a bar number. Audition both recordings before using `allow cross meter` under a loop that deliberately crosses a meter change. Explicit accent spacing must still fill each pass.

`tempo = original` starts the take at recorded speed, retaining changes within the recording. The room BPM control can still scale the whole performance. Without this setting, measured beats follow the room tempo. Unresolved jumps, drift and sustained count problems use a single speed for the recording to prevent sudden stretches.

Open Beat review to hear the local recording around a warning. The gold lines mark bars, the light lines show the playback beats and the purple ticks show the detector output. Select a start, adjust its time or confirm a meter across a range, and preview before saving. The first and last measured anchors stay fixed. Save applies to new arrangements. Undo restores the preceding timing revision. Reopen the recording or reload the desk library to pick up edits.

On the provisioned Linux desk, `python3 linux-four/timing_library.py` rebuilds the private maps from installed recordings, starting with saved leads. It needs the installed downbeat model, ONNX Runtime, SciPy and FFmpeg. Use `--output DIRECTORY` to stage a comparison. `scripts/serve-timing-review` installs the user service at the desk’s private Tailscale address under `/karaoke/timing/` on port 8444. It requires Tailscale Serve configuration access. Only the desk owner can access the editor and source excerpts.

### Adjust the default robot sound

The desk opens the default robot parts in **TAL Vocoder**. Red starts with the arp patch. Gold and Green use a brighter response patch. **Wet level** controls the vocoded return and **Source vocal** adds the original singer independently.

| Mic | Wet level | Source vocal |
| --- | ---: | ---: |
| Red | 73% | 24% |
| Gold | 71% | 26% |
| Green | 74% | 23% |

For only the vocoded sound, turn **Source vocal** to 0%. Use the mic row in **Audio chains**. The desk remembers unscored voice, TAL patch and level choices locally for that version. The lead keeps its own settings. When TAL is unavailable the desk uses the built-in vocoder at the written blend and retains the TAL settings for later.

### Give a performer a sound

Put mic settings under `leads`, `sings`, `loops`, `loop` or `sing`. Use a reusable `sound` for several singers. In a duet, both singers get the shared settings. A singer's own settings take priority, even if written first.

```oke
sound Choir
  voice = tal
  hold_notes = on
  tal.chorus = 100%
  tal.ess = 40%
  tal.eq[8] = +0.36

C + D sing "to the window" ... in GetLow
  carrier = "synth bass" + "synth pad" + "piano"
  when arp rests
  sound = Choir
  C.tal.wet = 71%
  C.tal.source = 31%
  D.tal.wet = 74%
  D.tal.source = 28%

  at bar 3
    delay = on
    delay.time = 1/8
    C.tal.source = 15%

  at bar 5
    delay = off
```

The first part's initial settings load before the first note so you can check the mic. Later entrances apply their settings at the pickup or downbeat. A simple assignment changes the control immediately. You can adjust it on **Audio chains** until another written change to that control. Moving a dial never edits the arrangement. Reopening a take reapplies its written settings. Unspecified controls keep their usual desk defaults and version recall.

- `at start` uses the actual entrance. `at bar 3` counts bars from one within each continuous run of the part. Under `A leads` it counts from the start of the recording.
- `at "words"` uses the first matching onset and `after "words"` uses the release. Add `#2` for the second match. A duet searches both singers' words. Choose bar cues on an interchangeable chant so a change of words can keep the same sound cues.
- A cue absent in a short run is skipped. A cue missing from every run is an import error. Seeking and looping use the recording clock, independently of the head start on the lyric display. During playback, the desk applies changes on its next control update.
- To reuse the [Synth Choir preset](examples/sounds/Synth%20Choir.sound), put `import SynthChoir from "Synth Choir.sound"` above the parts and `sound = SynthChoir` under a singer. A preset can live beside the arrangement or in the library’s **Sounds** folder. A sibling `.oke` containing a sound still works for older arrangements. Reopening an arrangement after an imported file changes resolves the new settings.

```oke
import SynthChoir from "Synth Choir.sound"

C + D sing "to the window" ... in GetLow
  sound = SynthChoir
  C.tal.wet = 71%
  C.tal.source = 31%
  D.tal.wet = 74%
  D.tal.source = 28%
```


A named sound with `voice = tal` starts the plug-in from its factory patch. An individual `tal.ess` or EQ change adjusts just that control. TAL's return and source are independent sends. Use `tal.source = 0%` for a completely vocoded voice. The older `wet = 75%` still chooses the built-in blend. A scored voice needs carrier notes. A named singer such as `B sings Title.robot` can supply that part's own notes.

### Shape the instrument while playing

Open **Audio chains** and find a mic playing a scored loop. **TAL Synth** plays its notes, **TAL Vocoder** shapes that sound with the singer, and **Hit & decay** sets how the combined sound fades before reverb. Each panel folds separately. The panels stay together when you move the voice.

| Knob | What to listen for |
| --- | --- |
| Hit | Boost at each new chord. Turn it down to Off to hear the unaccented notes. |
| Hit time | How long the extra punch lasts. |
| Decay | How far the chord fades while a vowel continues. Turn clockwise for a deeper fade. |
| Fade time | How long the fade takes. The next chord starts a fresh attack. |
| Tail | How long TAL takes to close when the singer pauses or a chord ends. To let the last chord ring into a rest, try 400 ms with TAL Vocoder’s Rel knob at 90%. Rel controls how long the vocal bands ring. |

The graph shows one held chord over a bar. Drag a dial vertically, hold Shift for finer changes, or double-click to restore its written value. Changes in **Hit & decay** stay with that mic and version. The desk leaves the `.oke` text intact. Use `strike` and `decay` in the file to share these settings with another desk.

To use an external instrument, click **TAL Synth ▾**. Pick a locally installed Linux x86-64 VST3 instrument or open a trusted `.vst3` bundle or its `.so` module. The desk sends MIDI notes to the instrument, routes its mono or stereo output into TAL and sends the mic to TAL’s sidechain. The host supports instruments with a MIDI input and no audio inputs. It displays the plug-in's exposed controls as normalized knobs. Select **TAL Synth** again to return to the built-in oscillators. Each mic keeps its instrument selection for this session. Opening an arrangement never loads third-party code from a path in the file.

#### Put an effect on a word

Use `on` to hold settings only while certain words are sung. Everything else in the line stays as it was.

```oke
A leads Title.full
  on "mind" #2
    delay.time = 1/8.
    delay.feedback = 45%
    delay.mix = 40%
  on "line", "time" #2, "okay"
    sound = Throw
  on every "lights"
    reverb = 45%
  on "never told" ... "told ya"
    pitch.shift = -5st
```

| Line | Result |
| --- | --- |
| `on "mind"` | The first time this part sings "mind". Quote several words to match a phrase. |
| `on "mind" #2` | The second time. |
| `on "line", "time" #2` | Each of these, with one set of settings. |
| `on every "lights"` | Every time. `every` covers the whole list, so leave out the numbers. In a loop it includes each pass. |
| `on "never told" ... "told ya"` | From one phrase through the end of the next match of the other. |

An echo or reverb on a word is a throw. Only those words feed it, and the tail rings on over the dry singing that follows. Each thrown echo keeps its own time and feedback until it dies away. Seeking, stopping, looping back and changing songs cut the tail. Writing any `delay` setting switches the echo on for that word, and any `pitch` setting switches on `voice = pitch`.

A live singer is never exactly on the recording. The effect starts halfway into the gap before the word, at most half a beat early. It ends halfway into the gap after it, at most one beat late.

At the end of the word each setting goes back to whatever is in force by then, including an `at` cue or a dial you moved in the meantime. The dials don't move during a word. If two `on` blocks cover the same word, the one written later in the file wins for each setting they share. When several singers share a part or a loop, `#2` counts through all their words, and the effect lands on the mic that sings them. People who share one mic, as in `A leads Title.anna + Title.ben`, are matched one at a time, so a phrase is found even while somebody else holds a word over it.

Use `->` to move a setting while the words are sung. It starts at the first value when the effect opens and reaches the second when it ends.

```oke
A leads Title.full
  on "told" #8, "told" #11
    filter.high = 3.4kHz -> 700Hz
    filter.resonance = 24dB
  on "never over"
    volume = 100% -> 20%
```

Cutoffs move evenly in octaves and other settings evenly in their own unit. `->` works with `filter.low`, `filter.high`, `filter.resonance`, `filter.presence`, `drive`, `double`, `flange`, `pan`, `throat` and `volume`, and only under `on`.

Use `delay.hold` to loop a word until another one. It repeats at the same level and brightness each time, and stops where this mic next starts to sing the word you name.

```oke
B sings Title.verse
  on "time", "time" #2
    delay.time = 1/8
    delay.mix = 56%
    delay.hold = until "we"
```

`delay.mix` sets how loud the repeats are. `delay.feedback` has no effect on a held word. If an echo of the same length is already running on the mic, the words still in it stay in the loop. Nothing sung after the held word gets in. Stopping, seeking or changing the song ends the loop.

Any mic setting can go under `on`, with three limits:

- A Voice Changer character can't change on one word.
- A carrier voice such as `vocoder` needs notes, so it works on a `sings` or `loops` part and not on A. If a `sings` part uses one only under `on`, the singer has a natural voice everywhere else.
- Use bar cues on an interchangeable chant.

#### Filter, drive, double, flange and space

These shape the voice itself and where it sits. Each is off until you write it.

```oke
A leads Title.full
  double = 45%
  on every "I need you right now"
    filter.low = 300Hz
    filter.high = 4kHz
    filter.presence = 8dB
    drive = 6dB
    delay.time = 1/4
    delay.tone = 2kHz
```

- **Filter:** `filter.low` takes away everything below a frequency and `filter.high` everything above one, both at 24 dB an octave. `filter.presence` lifts the voice around 2.5 kHz. `filter.resonance` makes the voice ring at the high cut. It needs `filter.high`. The rest of the voice steps back as the ring grows, by 14 dB at `24dB`, so the peak stays within about 3 dB of the dry one.
- **Drive** breaks up the voice, loud words more than soft ones. It follows how loud the mic has been over the last seconds, so a quiet mic breaks up like a loud one.
- **Double** puts a copy of the voice on each side, about 15 ms late and 8 cents flat on the left, 25 ms late and 8 cents sharp on the right. The voice in the middle steps back as the copies grow, so the loudness stays the same. At `45%` the sides sit about 7 dB under the middle. At `100%` only the two copies are left, like two takes panned hard left and right. It works on any voice, including `voice = pitch`.
- **Flange** sweeps through the voice once a bar and is widest on the recording's bar lines, also with `tempo = original`. The percentage is its depth. `flange.time = 1ms` makes it stand still at that delay. Below zero, as in `flange = -40%`, the copy is upside down, which moves the dips.
- **Echo:** `delay.tone` takes the highs out of what you hear of an echo and `delay.low_cut` the lows, both at 12 dB an octave. Every repeat has the same tone. `delay.pan` puts the echo to one side while the voice stays where it is.

- **Reverb:** `reverb.time = 3.5s` moves the voice from the short room to a wide hall that rings that long. `reverb` stays the amount. From 1.5 seconds up it is as loud as in the short room, and a shorter hall is quieter. The highs die away first. `reverb.low_cut = 4kHz` keeps everything below that out of the reverb, at 12 dB an octave, and leaves the voice whole. `reverb.preset = "Stronger robot"` sets all three, after the robot that opens the record. Write `reverb = 30%` under it for more of the same room. `"Short room"` is the other preset, and both are in the mic's **Reverb** box.
- **Pan:** `pan = -40%` moves a mic to the left, with its echo and reverb.

The voice goes through the filter, drive and double, then the compressor and limiter, the flange, the echo, the reverb and the pan. An echo repeats the word with everything that was on it.

#### Mic setting reference

Use the same names under a sound, a part or a cue. A space before a unit is optional. Switches accept `on` and `off`. The importer checks the desk's ranges and reports errors by line.

| Control | Settings and examples |
| --- | --- |
| Output | `volume = -3dB` or `volume = 80%` (0–200%), `mute = on`, `pan = -40%` (-100% is left), `reverb = 20%` (0–65% or `off`), `reverb.time = 3.5s` (up to 5s, or `off` for the short room), `reverb.low_cut = 4kHz` (or `off`), `reverb.preset = "Stronger robot"`, `width = 90%`, `lead = 70%`, `hold_notes = on` |
| Voice | `voice = dry`, `autotune`, `autoharmony`, `vocoder`, `hold`, `tal`, `talkbox`, `pitch`, `chord` (Rubber Band), `chord.tunelet` or `chord.chorale`. Also accepts a desk preset ID or a quoted Voice Changer name. |
| Tuning | `engine = tunelet` or `rubberband`, `retune = 40ms`, `harmony_level = -4dB`, `harmony_pan = -30%`, `harmony_width = 60%`. `autoharmony = off` keeps tuning. `autotune = off` selects dry. |
| Pitch shift | `pitch.shift = -3st`, `pitch.wet = 70%`, `pitch.formants = on`. The shifted voice comes out about 12 ms after the singer, or 22 ms when it is more than four semitones down. With `pitch.wet` below 100% the dry voice waits for it, so the two sound together. |
| Chord Tune | `chord.sound = "Warm choir"`, `chord.wet = 90%`, `chord.voices = 3`, `chord.tone = +2dB`, `chord.detune = 5ct`, `chord.drive = 4dB`, `chord.formants = on` |
| Classic vocoder | `vocoder.preset = "Tight speech"`, `vocoder.wet = 90%`, `vocoder.consonants = 60%`, `vocoder.attack = 5ms`, `vocoder.release = 40ms`, `vocoder.formant = -2st`, `vocoder.harmonics = 50%`, `vocoder.glide = 20ms` |
| TAL levels | `tal.wet`, `tal.source`, `tal.output`, `tal.mod`, `tal.carrier`, `tal.ess`, `tal.release`, `tal.harmonics`, `tal.chorus`, `tal.compand`, `tal.pulse`, `tal.saw`, `tal.noise`, `tal.sub`, `tal.sub_octave`, `tal.portamento` and `tal.unknown` take percentages. For a clean, friendly synth without internal filterbank distortion, keep `tal.carrier` around `35–42%`, `tal.mod` `30–36%`, oscillator levels `40–52%`, and `tal.release` `18–25%`, making up loudness at `tal.output` or `volume`. `tal.chorus` acts as an on/off switch at `50%` and smears chord pitch when on; prefer mic `pan` and `delay.pingpong` for clean stereo width. |
| TAL tone | `tal.eq[1]` through `tal.eq[11]`, `tal.pulse_fine`, `tal.saw_fine` and `tal.tune` take −1 to +1. `tal.pulse_tune` and `tal.saw_tune` take −12st to +12st or a raw percentage. |
| TAL switches | `tal.voices = mono` or `poly`, `tal.sync = on`, `tal.bypass = off`, `tal.transpose = -1`, `0`, `+1` or `+2` octaves. Avoid `tal.transpose = -1` on close-voiced chords (`C3-E3-G3`), which drops them into muddy low harmonics. |
| Talk box | `talkbox.consonants = -3dB`, `talkbox.treble = +2dB` (both -12 to 12dB), `talkbox.smooth = 60%`, `talkbox.double = 50%`, `talkbox.dips = 120%`, `talkbox.scoop = -2st`. See [Sing through the talk box](#sing-through-the-talk-box). |
| Plug-in | `plugin = "Test Voice"` with `voice = plugin`, then the plug-in's own controls, such as `plugin.lpc_order = 60%`. `plugin.source = 20%` adds the dry mic. See [Sing through a plug-in](#sing-through-a-plug-in). |
| Throat | `throat = 4st` (-12 to 12st). Right is a longer throat, so the voice is bigger and deeper; left is shorter and smaller. The note stays. It adds 21 ms. It works under `on`, and `throat = 0st -> 5st` moves while the words are sung. |
| Filter | `filter.low = 300Hz`, `filter.high = 4kHz` (20Hz–20kHz or `off`), `filter.resonance = 24dB` (0–24dB), `filter.presence = 8dB` (0–12dB) |
| Drive, double, flange | `drive = 6dB` (0–24dB), `double = 45%`, `flange = 50%` (-100–100%), `flange.time = 1ms` (0–5ms). All accept `off`. |
| Dynamics | `gate = -60dB`, `limiter = -3dB` (both accept `off`), `compressor = on`, `compressor.threshold = -14dB`, `compressor.ratio = 4:1`, `compressor.attack = 8ms`, `compressor.release = 100ms`, `compressor.makeup = 12dB`, `compressor.room_floor = -66dB` |
| Pulse | `pulse = on`, `pulse.depth = 80%`, `pulse.length = 50%`, `pulse.blend = 90%`, `pulse.tone = 45%`, `pulse.echo = 60%` |
| One word | `on "mind" #2` holds the settings under it [while those words are sung](#put-an-effect-on-a-word). |
| Delay | `delay = on`, `delay.feedback = 30%`, `delay.mix = 20%`, `delay.low_cut = 1kHz`, `delay.tone = 2kHz` (or `off`), `delay.pan = 80%` (-100% is left), `delay.hold = until "word"` under `on`, `delay.time = 1/8`. Time accepts `1/32`, `1/16`, `1/8`, `1/8.`, `1/4`, `1/2`, `1/8t`, `1/16.`, `1/4t`, `1/4.`, `1/2.` and `1/1`, in that order on the dial. A dot makes a note half as long again and `t` is a triplet. An echo longer than four seconds plays at half its length. |
| Delay | `delay = on`, `delay.feedback = 30%`, `delay.mix = 20%`, `delay.time = 1/8`. Time accepts `1/32`, `1/16`, `1/8`, `1/8.`, `1/4` and `1/2`. |
| Echo tone | `delay.pingpong = on` bounces repeats left and right. `delay.highpass = 300Hz` and `delay.lowpass = 2200Hz` thin and darken them. |
| Voice filter | `highpass = 180Hz`, `lowpass = 600Hz`, 24 dB per octave, `off` to clear. Cutoffs glide, so steps written at successive bars sound like a sweep. |
| Fixed notes | `tune.notes = G` or `tune.notes = G D`. With `voice = autotune`, the voice lands only on these notes instead of the song's key. |
| Follow the record | `tune.follow = on`. With `voice = autotune`, the voice takes the recorded singer's exact pitch instead of the song's key: slides, runs and vibrato. Needs a [measured recording](#follow-the-recorded-singer). |

A written `gate` hears the singer after Auto level, where everyone sings near -20 dB. `gate = -25dB` therefore closes tightly between
words with any mic in any room. The mic's own Gate dial still comes first. Test vocals skip both, so check a tight gate with `bounce-oke --live`.

The voice filter, echo tone and fixed notes have no dial on the desk. Follow is the **Force to tune** button in the mic's **Autotune** box. All of them last while the arrangement is loaded. They can't change on one word: under `on "word"`, use `filter.low`, `filter.high`, `delay.low_cut`, `delay.tone` and `delay.pan` instead. Fade a voice by writing `volume` at successive bars. See [Baby again..](examples/originals/fred-again-baby-again.oke).

#### Follow the recorded singer

Autotune lands on the nearest note of the key. That flattens a singer who slides and wavers between the notes. `tune.follow = on` tunes the mic to what the singer on the record does at that moment. See [Song to the Siren](examples/originals/this-mortal-coil-song-to-the-siren.oke).

- The singer keeps their own octave.
- The pitch is exact at any `retune`. In long rests, when the key takes over, `retune` applies again.
- With `voice = autoharmony` the written harmonies sit on the recorded note, even if the live singer is on a wrong one.
- `engine = tunelet` follows most closely, about 33 ms after the mic. `rubberband` answers in about 12 ms and is a little less exact. Both read ahead, so the pitch stays with the recording.
- A phrase holds its last note for up to 1.5 seconds for a late singer, and offers its first note half a second early. In longer rests the key takes over.

**Add song** and the playlist importer measure each new recording. This needs the [analysis environment](linux-four/extraction.md#scripted-song-analysis-environment) and adds about 15 seconds. Without the environment, or where nobody sings, the import finishes and **Force to tune** stays gray. To measure one recording again, name it and its song folder in the library:

```sh
PYTHONPATH="$PWD/linux-four:$KARAOKE_RUNTIME/linux-four" /usr/bin/python3 linux-four/lead_pitch.py \
  "$KARAOKE_DATA/private/playlist-extraction/recordings/RECORDING" "$KARAOKE_DATA/Karaoke/Songs/SONG"
```

To measure every vocal in the library that has no pitch yet, run it with `--library`. An interrupted run carries on where it stopped, and the library changes only at the end:

```sh
PYTHONPATH="$PWD/linux-four:$KARAOKE_RUNTIME/linux-four" nice -n 19 /usr/bin/python3 linux-four/lead_pitch.py --library --workers 3
```

It saves the pitch as `leadPitch` in each `analysis.json`, or beside each edition in an older `song.json`. A saved arrangement keeps the vocal it was saved with, so that one is measured too, into `Karaoke/History/Pitch`. Where two people sing together, the pitch is the louder one's. A mic that sings another [named part](#sing-the-parts-of-a-recording) stays on the key.

Solo, test inputs, hardware routing, calibration and each mic’s automatic level remain local to the desk. Ramps between cues, custom live sliders and recording knob movements remain outside the current importer.

### Sing through the talk box

`voice = talkbox` is a robot after the one that opens “Stronger”. The part's notes set the pitch, up to four at once. The singer gives the words. It comes out 10 to 20 ms after them. The note drops under each s, t and k, more for a louder one, so the words stay clear.

```oke
sound Robot
  voice = talkbox
  // The robot's level is already even, so don't compress it. Makeup sets how loud it is.
  compressor.ratio = 1:1
  compressor.makeup = 6dB

B sings Title.robot
  sound = Robot
  // These words start two semitones low and slide up to the note.
  on every "harder, better, faster, stronger"
    talkbox.scoop = -2st
```

Every setting starts where it sounds like the record.

| Setting | What it does |
| --- | --- |
| `talkbox.consonants` | How loud the s, t and k are, against the note. |
| `talkbox.treble` | The robot's own top end, above 2 kHz. |
| `talkbox.smooth` | At 0% the robot buzzes and crackles. |
| `talkbox.double` | The two copies beside the robot, one a little sharp and one a little flat. 0% is a single voice. |
| `talkbox.dips` | The short drop before each word that starts with a consonant. The desk knows those words from the part, so the singer can run them together. At 0% the robot never lets go. |
| `talkbox.scoop` | How far off its note such a word starts. Best on chosen words. |

It is as loud for a quiet singer as for a loud one. A clear voice opens it and a quieter one keeps it open, so sing the first word out. A sound no louder than the room comes out much softer, so music in an empty mic stays far under a singer. In a rest longer than about a third of a second it is silent, whatever the singer says. Leave `compressor` on, since it also holds the automatic level that brings a quiet singer up to where the robot can hear them.

To hear a recorded take through it, play the raw file into the mic itself. `--input` skips the gate and the automatic level, so use `--live`:

```bash
scripts/bounce-oke "Stronger — One robot.oke" out --mic B --live B=Red.wav
```

A render sounds like the desk with **Emulate studio mics** off, so the singers stand out from the music. Add `--studio-mics` to set a song's volumes or compare its mix with the record.

### Dress the singers' screen

Use `theme_extra = on` or `theme_extra = off` to set the theme’s own switch for a performance. For example, `theme = kittens` with `theme_extra = on` opens **Kitten chorus** with **Diamonds** enabled. The song leaves your saved switch setting intact. The kittens work on any song: leave `theme_extra` off and there are no diamonds. In a song where nobody sings "meow", they hop to the words.

The [singers' screen](README.md#the-singers-screen) takes its theme and effects from the same file. Settings above the first singer are for the whole screen, or for every mic. Under a singer they are for that mic.

```text
theme = robots
panes = auto
callouts = off
pointer = on

A leads Stronger.lead
  fx = shake 40%
  at bar 17
    theme = fighter
    fx = echo + pixel 30%
  on "harder", "stronger" #2
    fx.big = on
  on every "over"
    fx.glitch = 0% -> 100%

B sings Stronger.robot
  look = theme
  hits = off

crowd "Hey! . Hey! ." every 2 bars
  during = bars 17..24, 49..56
crowd chants "Get Low" #2 every 4 bars
```

| Setting | What it does |
| --- | --- |
| `theme` | `classic`, `fighter`, `casino`, `dance`, `gameshow`, `flight`, `robots`, `conquest`, `moonwar`, `comet`, `azure`, `gaul`, `oldmagic`, `clarke`, `yeats`, `klimt`, `impossible`, `schiele`, `mosaic`, `rio`, `hellmouth`, `grotesque`, `cathedrals`, `vegas`, `hifi`, `oldtech`, `wireframe`, `ducks` or `warroom`. `plain` is the desk's own lyrics and `auto` picks one for each song. It can change `at bar`, not on one word. |
| `panes` | `auto`, `1`, `2`, `3` or `4` windows. Auto closes the window of a singer who has a long rest. A singer who is due within four bars always has a window, even above the number. |
| `callouts` | `on` or `off` for the theme's praise and cue words, such as "PERFECT!!" and "READY?". `auto` leaves it to the theme. |
| `pointer` | `on` for an old white mouse hand that follows the lead singer's words and clicks them, or `off`. `auto` leaves it to the theme. |
| `fx` | `off`, or any of `big`, `burst`, `shake`, `glitch`, `echo`, `pixel` and `mirror`, joined with `+`. A percentage after a name sets how much. `fx` replaces every effect; `fx.shake = 40%` changes one. |
| `look` | `homer` plays the Homer commercial above this mic's words. `auto` plays it whenever the mic has Homer's voice. `theme` never does. |
| `hits` | `off` stops marking this singer's words. |
| `window` | `off` hides this singer's window. |
| `crowd "…"` | Words for the whole room, very large and in the look of the theme, over the middle of the screen. Each word takes a beat and a dot is a beat of rest. `every` takes bars or beats. |
| `crowd chants "…"` | A chant from the library with its own timing. `#2` is the second one with that name. |
| `during` | The bars in which the crowd shouts. Leave it out for the whole song. |

A choice made on the desk replaces the one in the file until the file's next cue. Turn off **Songs may choose their theme** to ignore `theme`, `panes`, `callouts` and `pointer` in every file. The words of an effect are found the way they are for [an effect on the voice](#put-an-effect-on-a-word), and both can stand under the same `on`.

### Sing through a plug-in

Any VST3 effect on the computer can be a mic's voice. Pick it from the voice menu in **Audio chains**, or name it in the file:

```oke
sound Robot
  voice = plugin
  plugin = "My Vocoder"
  plugin.shift = 45%
  plugin.mode = "Talk Box"
  plugin.source = 10%

B sings Title.robot
  sound = Robot
  on "never"
    plugin.shift = 80%
```

- `plugin` is the plug-in's file name without `.vst3`. A file can't give a path. A mic uses one plug-in for the whole arrangement.
- Each control has the plug-in's own name in lower case, with `_` for spaces and signs. **LPC Order** is `plugin.lpc_order` and **Allow C#** is `plugin.allow_c_sharp`. A second control with the same name ends in `_2`, and so does one called Source. A wrong name lists the right ones.
- A value is a share of the control's range, `on`, `off`, or the plug-in's own text in quotes. A `sound` with `voice = plugin` starts from the plug-in's own settings.
- The mic is the main input. The part's carrier goes to the sidechain and its notes arrive as MIDI. A part without notes sends only the mic.
- Every control is a dial in **Audio chains** and can be mapped to MIDI. The plug-in's window never opens.

Each plug-in runs in a process of its own, so its sound is one sound card block late, 5.3 ms at 256 frames, plus any delay of its own. The desk never waits for it. If it stalls or crashes, that mic goes dry and the desk starts it again. After three restarts in a minute it stays off. A plug-in that is missing or won't start leaves the singer dry, and the status line says why.

For Windows plug-ins, run `scripts/install-plugin-bridge FOLDER` on an x86-64 computer with Ubuntu 26.04. It puts Wine and yabridge in that folder, about 3 GB, without root. Copy a `.vst3` into the folder it prints, or run a vendor's installer with `scripts/install-plugin-bridge --run SETUP.exe` while no mic is on a Windows plug-in. When a plug-in has a Linux build too, the desk uses that one. Windows plug-ins can read your files, as any program you run can, so install only ones you trust. Four bridged plug-ins take 8 of the 15 realtime processes the system allows each user, so don't run a second desk full of them beside the first.

`mise run test-plugin-bridge` checks the bridge with three free plug-ins: TAL-Vocoder-2, Graillon 3 and Valhalla Supermassive. Add them with `scripts/install-plugin-bridge --test-plugins`. It also starts every other Windows plug-in in the folder and checks that it keeps up.

### Switch chants on the desk

Each microphone has a **Chant** module in **Audio chains** beside its Gate, Compressor, Voice, Reverb, and Limiter settings. When open, it displays a searchable, scrollable chants list (press **Enter** in the search field when a single match remains to select it) alongside exposed **bar multiple** (`1/4`, `1/2`, `1`, `2`, `3`, `4`, `6`, `8`, `12`, `16`, `32`, or `Full`) and **speed multiple** (`1/4×`, `1/2×`, `3/4×`, `1×`, `1.5×`, `2×`, or `4×`) buttons; whatever setting is automatically picked is directly selected on those buttons, and switching chants resets both to default. Like the other live microphone pipeline settings, mic chant selections are for on-the-fly experimentation and are not saved back into the song or `.oke` file.

- While paused, switching chants or bar multiples changes the whole take, including earlier cues.
- During playback, the mic finishes the passes already cued and enters cleanly on the next complete pass. Seeking or activating a loop promotes the new chant across the whole song immediately.
- Use the module's amber power dot to bypass a chant and return that mic to the song's default lyrics without changing the carrier, other mics, or transport.
- For two-singer chants (such as call-and-response hooks like *Get Low* or *Crank That*), a compact **Part** selector (`Call` / `Response`, `Lead` / `Reply`) appears beside Speed. The first mic defaults to the first part; when a second mic picks the same chant, it automatically selects the next untaken singer part and copies the first mic's Bars & Speed so the two singers stay locked together.
- Reopening a saved `.oke` arrangement restores its opening chant on any mic declared with `$Chant`.
- To save a specific opening choice, add `chant = "Get Low" every 4 bars at 1x` under a loop. Use a unique chant title or library ID and numeric bar and speed multiples from the desk. This sets the opening lyrics and test recording for the entire mic. A shared loop gives each of its mics the same chant. The saved version archives the guide and timing. Live changes still last only for the session.

#### Importing chants: start at the first chorus and keep going

When importing a song into the chants library, do **not** isolate or restrict it to a single selected lyric line. Use the following starting rule:

1. Start at the **downbeat of the song's first chorus** (preserving any natural leading pickup words into beat 1, without trailing orphan words from the preceding bar).
2. **Keep going continuously forward** from that first-chorus downbeat across a steady, regularized 4/4 bar grid (caching 16 bars in `chant_library.json` and extending on demand to the full installed recording when `32` or `Full` is selected) so every bar multiple (`1/4`, `1/2`, `1`, `2`, `4`, `8`, `16`, `32`, `Full`) loops cleanly without mid-chant speed jumps, locked to the backing song's downbeats.
3. Verify the opening downbeat alignment, readable lyrics, and extracted vocal guide energy across slow, mid-tempo, and fast backing songs before adding the chant to `linux-four/chant_library.json`.

The current `.oke` importer also supports an arrangement-local picker on a dedicated mic. Give each choice a different recording title and its own repeat period. For example, the [Titanium arrangement](examples/arp/david-guetta-feat-sia-titanium.oke) uses this loop.

```oke
list Arps
  "gucci gucci" ... "even bother" in playlist-kreayshawn-gucci-gucci--489d11f3371c04 every 3 bars
  "my milkshake" ... "to charge" in milkshake-e60cc3 fills 4 bars

? Chant = Arps

B loops $Chant
  carrier = "synth lead"
  align downbeat
  overflow = fit_period
  wet = 100%
```

The picker uses `align downbeat` and counts complete periods in active carrier bars. A shorter phrase leaves a rest. If a phrase would run past its next pickup, lengthen the period or specify `overflow = fit_period` to speed up the entire phrase without changing its pitch. The test recording and displayed words follow the same timing. Changing chants keeps the [robot sound](#adjust-the-default-robot-sound).

Use `fills` in place of `every` when the words should lock to the backing's bars and never rest:

```text
  "work it harder" #7 ... "never over" in studio-stronger-daft-punk-full-40a567 fills 4 bars
  "my milkshake" ... "to charge" in milkshake-e60cc3 fills 4 bars
```

A filling chant anchors its main bar on the downbeat nearest its opening words and meets the backing on every bar line, so it keeps the backing's tempo even when that drifts. When a phrase opens with pickup words at the tail of the preceding bar (such as `"my"` leading into `"milkshake"` on beat 1), the interpreter keeps that initial tail in its natural position at bar 1's tempo before the main downbeat without splicing across the bar line, and ends the final bar at the phrase's natural release before the next pass's pickup. Each pass runs straight into the next: if a final syllable holds past the next pass's pickup, the outgoing pass trims cleanly at the incoming pickup, and a pickup that would precede `0 s` clips cleanly at the start without shifting the downbeat. If a passage ends partway through, the singer performs as many bars as fit and never begins a pickup for a pass that will not run. The voice opens the robot sound, so a rest in the chant also silences the carrier. Use `fills` over a riff that has to keep going. The phrase must begin on a downbeat or pick up into one (within half a bar before the downbeat).

Put `#7` after the opening words to use their seventh occurrence. Repeats in a recording can differ in length and in how cleanly the voice was separated.

Use `during = bars 53..60` under a loop to restrict it to those carrier bars. This range counts from **one**, includes both ends and counts an initial partial bar. In Titanium, Gold and Green trade calls over a different carrier in that window. Each accent follows the measured bar, leaving room for the other singer's held vowel.

For playlist backings, `meter = 4/4` groups the detected beats in fours, interpolating missing beats and following the performed timing. `lyrics = off` leaves Blue silent for an instrumental such as Inspector Norse. For a recording with corrected cues, the importer reads `editions/<recording-id>.json` beside the Song Builder database. It checks the recording ID, revision and timed rows and saves them with the version. Without a correction it uses the library's original cues.

### Keep the backing and lead continuous

Under `A leads`, set `drums` and `guide` gains in dB. In the arp examples, `drums = -10 dB` and `backing = full -16 dB` keep the original accompaniment under the robot mics, with the drums 6 dB louder. **Stripped** keeps only the drums under the singers. Either of the two can be the louder one. The isolated lead plays continuously on Blue when test vocals are on.

For a rhythm section alone, add `bass = -13 dB` next to `drums = -10 dB`. **Full** plays the two recordings together with the original bass timing, even while the singers rest. **Stripped** plays just the drums. The song folder needs an isolated `bass.wv`, `bass.flac` or `bass.wav`. Omit `backing = full` and `backing bars` because the original accompaniment already includes bass.

#### Choose what stays in the backing

Whatever a robot sings comes out of the record, or the audience hears both and the robot seems to do nothing. Everything else stays:

- The record's **bassline and piano** always stay, even under a robot bass.
- **Secondary synths** stay when they help. Decide song by song, and say why in the chart.
- The record's own robot or singer never plays under the person singing that part.

```oke
A leads BitterSweetSymphony.full
  drums = 0 dB
  backing = full 0 dB
  // The Beez robots are the strings, so the record's own strings (the file called other) stay out.
  backing.mute = other
```

`backing.mute` names the separated files in the song folder: `bass`, `guitar`, `piano` and `other`. The names come from the software that split the record, so listen first: Sweet Dreams has its synth arp in `guitar`. Use `backing.mute = off` at a bar to bring everything back.

| The chart says | The desk plays |
| --- | --- |
| `drums = …` alone | The drums, nothing else |
| `drums = …` and `bass = …` | The drums and the bass |
| `backing = full …` | Every instrument except the muted ones |
| `backing = full …`, and a part that has its own backing (`parts/…-backing.wv`) | That prepared backing. Mutes don't apply, because the separated files still hold the voice that was taken out |
| `backing bars A..B` | The song's finished mix in those bars, the drums elsewhere |

The older Sweet Dreams file uses three optional instructions for a sparse drum stem and unreliable line edits. Its `backing bars` and `continuous guide` anchors still count from **zero**. Choose either a full accompaniment or selected backing bars.

- `meow bars 75..88` writes every lead word that starts in those bars as a meow, the longer the word the longer the meow: `meow`, `meeooww`, `meeeeeooooowwwww`. Add `voice = autotune` and `tune.follow = on` there to sing them on the recorded notes.
- `fill bars 83..102 from bars 75..82` plays the instrumental, drums and bass of the second range over the first, repeating as needed. Bar numbers count from one. It fills a break in the recording with that song's own beat.
- `backing bars 121..128` crossfades to the original instrumental for those bars, inclusive. Bar numbers index the local recording’s grid starting at zero. This needs a synchronized `backing.wav` alongside the drums.
- `continuous guide 149.690s at bar 121 to 195.670s at bar 145` pairs two times in the clean vocal with backing downbeats. Repeat this instruction for each continuous passage in an extended or rearranged edition. Each pair sets one tempo ratio. Only the last passage continues beyond its second anchor to the end. It reads `clean-vocal.wav` and `guide-timing.json` under `chants-lbd/sources/<Title_with_underscores>` in the data directory. Line breaks only control the display.
- `interpolate cue "I travel" #3` gives the third matching line in the final passage the average word times of the matching lines on either side. All three lines must have identical words. This changes only the cue.

Run `mise run test-song-builder-desk` to exercise the import, saved sources, karaoke lines, test vocals and native output with a private fixture. The task builds the engine and runs GTK under Xvfb. It uses the Linux runtime, FFmpeg, NumPy and the desk build dependencies installed in the Song builder CI job. Failure logs go to `build/evidence/song-builder/desk-test.log`.

## Wider language proposal

**Design only.** The examples from here on describe the proposed language. Use [Sweet Dreams](examples/sweet-dreams.oke) or the [arp arrangements](examples/arp) as templates for the current importer.

Write a medley in the order you want to hear it. Use lyrics to find the music, even when nobody will sing those words. A singer can keep repeating a chant while the melody underneath it changes.

### Sweet Dreams in the proposed language

```text
track arp = chart "sweet-dreams-arp"

B loops "buy it" ... "quick erase it" every 4 bars
  carrier = arp
  when = arp plays
  warp = natural
  anchor = downbeat
  wet = 100%

C + D loop "to the window" ... "to the wall to the wall" every 2 bars
  split = lines
  carrier = "synth bass" + "synth pad" + "piano"
  when = arp rests and carrier plays
  warp = natural
  anchor = "window", "wall" every 2 beats
  wet = 100%

A leads SweetDreams.full
  autotune = off
  drums = -10 dB
  guide = +3 dB
  backing = bars 122..129
```

Gold sings the lead without automatic tuning. The take keeps its Technologic and Get Low source pins. On a new library, add `in Technologic` and `in GetLow` before `every` to specify those recordings explicitly. Red starts a fresh four-bar pattern each time the arp returns. Blue and Green trade lines when the arp rests and at least one of their instruments plays. No new pass starts in the eight-bar instrumental break. Red’s pickup for the returning arp comes just before its downbeat. The three robot voices start fully wet. The clean lead and its corrected cues come from the [pinned edition](#recording-editions-and-migration).

The proposed language counts bars and beats from **one**. Here `122..129` covers exactly the same eight bars as today's `121..128`.

## One backing, continuous singing

B sings through a bass synth. The synth supplies the notes and B’s voice shapes the sound. We call that MIDI instrument the *carrier*.

```text
track bass = "Bass"
track synth = "Synth"

B loops "my milkshake" every 4 bars
  carrier = bass

// Porch Light
A leads "leave the porch light on" ... "front door"

// The Station
D leads "meet me at the station" ... "morning"
  lyrics = "leave the porch light on" ...

  at beat 3
    B.carrier = synth

play break after "morning"
  at end
    stop B
```

The titles and excerpts are illustrative. Both backings have a Bass track and the second has a Synth track. A track role only needs a binding where it is used.

| Moment | Backing and lead | What happens to B |
| --- | --- | --- |
| A starts | A’s recording supplies the music and words. | B sings two words, then waits for the rest of each four-bar cycle. |
| D takes over | The music cuts to *The Station*. D sings the words from *Porch Light*. | The new bass takes over at its current position. B keeps the same words, timing and place in the loop. |
| Beat three of D’s passage | The backing continues. | B now controls the synth. Even mid-vowel, the voice continues without a new attack. |
| Break | D finishes. The backing plays its instrumental break. | B continues through the break and stops at its end. |

Delete `lyrics` and D sings *The Station*. Delete the beat-three change and B stays on bass. Delete the `//` comments and the performance is identical.

## What advances time

There is one backing at a time. A through D are logical performers assigned to mics for the performance. Any of them can supply the backing. No mic is reserved for the lead.

| Write | Meaning |
| --- | --- |
| `A leads "…"` | Use A’s selected recording for the backing and cue A with its words. |
| `lyrics = "…"` under a lead | Replace only the lead’s words and vocal rhythm for this passage. |
| `play "…"` | Use the same music without assigning the original lead words to anyone. |
| `B sings "…"` | Have B sing the selected words once over the backing. |
| `B loops "…"` | Keep repeating B’s words while the backing advances. |
| `stop B` | End B’s independent part. Other performers continue. |

Here `"…"` stands for a lyric selection. **Only `leads` and `play` advance the backing.** They run in sequence. Other instructions take effect at the current position. At the top of a file that is the beginning of the first passage. After a passage it is the start of the next one.

### What persists

- **Declarations** such as `song`, named ranges, `track`, `import`, `list`, `mood`, `ensemble` and `?` can appear in any order. They take no time. Importing a definition starts no music.
- **Independent parts** started at the top level or at a cue persist across backing changes. A `sings` part ends after one pass. A `loops` part runs until stopped, replaced or given an ending.
- **Passage settings** such as `lyrics` and `ensemble` belong to that passage. Adjacent passages can keep the same ensemble running. Tempo, transposition and effect changes follow their own persistence rules below.
- **Cues** under a passage or part act at the named position. A change to an independent part, such as `B.carrier = synth`, stays with it. At the end of the final passage, suppress new entrances and let sounding words release.

Use two spaces for each level of indentation. Assign settings with `=`, ramp them with `->` and use verbs for actions. Lines starting with `//` are comments. For groups, `lead`, `loop` and `sing` have the same meanings as `leads`, `loops` and `sings`.

### One set of words for arranging, another for singing

```text
A leads "leave the porch light on" ... "front door"
  lyrics = "meet me at the station" ...

  at "porch light"
    B.carrier = arp

  at A."station"
    lead.reverb -> 20% over 1 beat
```

Assume B’s loop is already running and the backing provides the arp role. The first cue follows the backing’s original words, even though A never sings them. The second follows A’s replacement words. The backing determines the length, meter, pitched parts and harmonic reference. A shorter replacement leaves a rest. If it runs long, finish the last word already underway when the backing cuts.

To sing **across** two backing changes, start an independent vocal once and sequence the music underneath it.

```text
A sings "meet me at the station" ...

play "leave the porch light on" ... "front door"
play break after "front door"
play "the summer is over" ... end
```

The singer gets ordinary word cues, pickups, holds and rests throughout. A change of recording has no special cue.

## Find music by its words

Search the complete timed word sheet of every recording in the shared library. A match is a range of words with a source recording, vocal line and timing. It works even if the words have no section label or belong to several sections.

| Expression | Selection |
| --- | --- |
| `"my milkshake"` | Select exactly these words, including the final release. |
| `"porch light" ... "front door"` | Both matches and everything between them in one recording. |
| `"porch light ... front door"` | The same range inside one pair of quotes. |
| `"porch light" ...` | From the match onward, within the available time. |
| `... "front door"` | From the start of the current source range through the match. |
| `"porch light" ... end` | Explicitly select through the end of that recording. |
| `...` | Continue the current source from its current position. |
| `hook = "porch light" ... "front door"` | Name the range for reuse as `A leads hook` or `B loops hook`. |

For a backing, an open end runs to the end of the recording. For replacement lyrics it runs until that backing passage ends or the words run out. For an independent voice it runs until its source ends or an explicit limit intervenes. **The next written backing line doesn't shorten the preceding line.** Give a range an endpoint when you want to cut away early.

### Recording names are optional

These alternatives select the same phrase when there is one matching recording.

```text
"my milkshake"
"my milkshake" in Milkshake
"my milkshake" in Milkshake.teaser
```

For repeated references, declare a recording once. Use a unique title, a title with `by "Artist"` or an exact catalog ID such as `song tech = id "technologic-cd4715"`.

```text
song mk = "Milkshake"
hook = mk:"my milkshake" ... "charge"

B loops hook every 4 bars
  carrier = bass
```

`mk:full` and `mk:teaser` select published cuts. `Milkshake.full` remains a shortcut for a uniquely resolved recording. `mk:bars 5..8` selects four complete source bars. A qualifier applies to the entire range. An unknown or ambiguous explicit title, ID, alias or cut is an error. Show matching IDs for a title collision.

Resolve both ends on one continuous word sheet. Search the current recording first for a complete match, then the library. For a continuation, search forward from the current source position. Within a recording use the first complete occurrence unless the author gives a number, as in `"porch light" #2`. If several recordings remain equally good, suggest a stable match by recording ID and position, show the alternatives and let the author qualify the selection. On an edit, reuse the [pinned match](#save-and-replay-a-take) unless the author changes that selection, its qualifier or its dependencies.

An unqualified `at "word"` searches the original words of the current backing passage. A qualified cue such as `at B."word"` follows that performer’s next matching sung occurrence. Muted words can still locate the backing.

### When nobody sings

Labels are useful for material you cannot identify by its own words. Each line below is a separate example.

```text
play intro from "leave the porch light on"
play break after "porch light"
play between "porch light" and "front door"
play outro
```

`from` selects the recording. `after` selects its next labeled break. `between` uses the interval from the first phrase’s release to the next phrase’s entrance, including anything the backing does in between. An unqualified label uses the current recording. A breath or gap in a transcript alone does not establish a break. Labels like `chorus 2` remain optional shortcuts where available.

## Select words and place the backing

A quote identifies the same words in every role. Decide independently where the backing cuts and when the voice sounds.

- For `leads` and `play`, use the musical bars of the selected phrase by default. A pickup into bar 17 can sound over the outgoing backing while the new music starts at bar 17. A release over the closing barline adds no extra bar of music.
- For `loops`, `sings` and replacement `lyrics`, use the selected words with their recorded pickups, pauses and releases. A backing cut alone never truncates a word.
- Prefer the edition’s reviewed phrase origin, then the surrounding rhythmic pattern. If neither establishes a pickup or tail, use the containing bar at that edge. Preserve the word’s signed offset from the chosen barline. No elapsed-time threshold decides whether a word belongs.

### Explicit edits

| Write | Result |
| --- | --- |
| `A leads @"meet me" ... "morning"` | Start the backing exactly at the first word. Keep the usual closing barline. |
| `A leads "meet me" ... "morning"@` | End the backing at the last word’s release. |
| `play [ "meet me" ... "morning" ]` | Include the complete bars containing the pickup and tail. |
| `"leave the" \| "porch light"` | Place the second fragment on the next barline. |

Use `| "meet me" ... "morning" |` to trim or pad a vocal to its musical barlines. Brackets include the surrounding bars and retain their rests. Neither form adds unselected words. Put a recording qualifier before the edit, as in `pl:[ "porch light" ]` for a declared `pl`. A standalone `@return` names a timeline position.

## Fit a phrase into a loop

```text
B loops "my milkshake" ... "charge" every 4 bars
  only = "my milkshake"
  carrier = bass
```

The full selection supplies the timing. Sing the two selected words and rest through everything else. Remove `only` to hear the whole range at its original positions with matching off. If you already know the period and need just those words, `B loops "my milkshake" every 4 bars` is enough.

- **Content.** Use `only` to keep matches or `mute` to silence them. Search within the selection, including words between the endpoints. A comma separates several phrases. Match every occurrence unless qualified with `#2` or another number. Use one kind of mask per part. A missing match is an error.
- **Placement.** Keep the original word positions against the measured bars. A mask leaves rests in the cues and test recording. Resolve anchors and turns on the complete selection before masking. The mask preserves source placement. Optional Fit and automatic shift can then recompute future, uncued events using the audible words.
- **Period.** This is the distance from one pass to the next. Changing it changes the wait between passes. It does not stretch the words.

### How to infer a period

1. Use an explicit `every` value. The author can specify a musical duration such as `every 3 bars` or `every 5 beats`.
2. Otherwise use a reviewed loop for the same recording, range and vocal part when available.
3. Look for a local cycle. Compare successive statements of the phrase, their positions in the bars and the repeating accompaniment. A candidate should explain adjacent passes of the pattern, including its rests. A later chorus with the same text supplies no such evidence by itself.
4. If the evidence is inconclusive, use the measured bars spanned by the phrase as a provisional period. Expose the inferred period as an editable value. A short fragment alone cannot tell us how long the author wants to wait.

A pickup for pass two can sound during pass one. Reserve the lead-in required by the earliest pickup before the first downbeat, including when starting from the beginning. Keep both cue intervals where they overlap. A scheduled stop suppresses the pickup of a pass that will never start. A live stop lets an already audible word release.

### Set an ending

```text
B loops "my milkshake" every 4 bars for 8 bars
  carrier = synth
```

B gets two passes over eight bars. Alternatives to `for 8 bars` include `x2`, `until lead ends`, `until @return` and `until stopped`. Use `until lead ends` for the current lead passage. An ending limits new entrances. Changing or stopping one part leaves every other part alone.

### When a phrase runs long

Evaluate each performer separately, including pickups across the seam. A barline, another singer’s entrance or the end of a line on screen is never by itself a reason to cut audio.

| Setting | How to handle a conflict |
| --- | --- |
| `overflow = preserve` (default) | Keep attacks and releases. If needed, shorten only the steady middle of a held vowel and report the adjustment. If the words still cannot fit, identify the conflicting entrances. |
| `overflow = error` | Require the full delivery unchanged and report the conflict. |
| `overflow = trim` | Explicitly allow cutting the outgoing voice at the same singer’s next entrance or a scheduled stop. |
| `overflow = fit_period` | Explicitly allow speeding up the phrase as a unit to fit the period. Keep the pass origin fixed. |

Check conflicts after assigning turns and applying the requested timing. Show the words, performer and musical positions involved. A longer period, a second singer or a different excerpt may solve the problem. Never discard a selected word or move a hard anchor silently.

## Change the music under a voice

```text
B loops "my milkshake" every 4 bars
  carrier = bass

C loops Technologic.main
  carrier = synth from "leave the porch light on" loop

A leads "leave the porch light on" ... "front door"
D leads "meet me at the station" ... "morning"
```

B follows each backing’s bass. C keeps repeating the same synth excerpt across the cut. Both vocal loops keep their own phase.

| Assignment | What happens at the cue |
| --- | --- |
| `B.carrier = bass` | Join the current backing’s bass at its present position. Follow that role on future backings. |
| `B.carrier = bass + chords` | Control both groups with one voice. |
| `B.carrier = synth from "porch light" loop` | Repeat a specific instrumental selection independently of the backing. |
| `B.carrier = next.bass aligned` | Enter early at the position that will meet the upcoming backing at its entrance. |
| `B.carrier = next.bass from start` | Start the upcoming selection now, from its beginning. |
| `B.words = "my milkshake"` | Replace just the words at the scheduled position, keeping the assigned instrument. |

An explicit source stays attached to its own material. For `next.bass`, that source is the upcoming backing. Without `loop` it plays once and rests at its end. A following role that has no notes rests while its vocal clock keeps running. A missing track never silently turns into a different instrument. Reassign a role such as `B.carrier = synth` to resume following.

A carrier change can replace the entire melody during a vowel. Keep the live vocal envelope, current word, phase, performer and sound settings. Replacing the words starts the new vocal selection at its entrance. Replacing the entire part with a new `B loops` starts a new loop.

### Give tracks useful names

```text
track bass = "Bass"
track arp = fastest 16ths
track chords = remaining
```

Resolve these definitions against each backing. Reserve explicitly selected tracks first. A rhythmic description asks for a matching repeated subdivision in the actual MIDI. Choose among matches by how consistently the requested figure occurs over the passage. Save the chosen tracks with the take. If no track plays that figure, leave the role unfilled.

`remaining` collects the eligible pitched tracks left over. A simpler arrangement might use just `synth` and `track rest = remaining`. Exclude drums and ordinary backing audio. A performer can control several tracks together without duplicating the underlying backing.

### Decide when to sing

Three decisions are independent. The loop clock determines **where the singer is** in the phrase. Carrier notes determine **what pitches sound**. A `when` condition determines **when to start or stop singing**.

| Instruction | If the arp goes silent and returns |
| --- | --- |
| `carrier = arp` alone | Keep the chant and its cues running. Resume the arp at the current word and pitch. |
| Add `when = arp plays` | Stop scheduling new words during the rest. Start a fresh pass when the arp returns. |
| On the duet, use `when = arp rests and carrier plays` | Start a pass only in a run of bars with duet notes and no arp. Stay silent when both groups rest. |

Evaluate each condition on the backing’s bar grid. For a named role or the part’s combined `carrier`, a sounding note counts in the bar containing its midpoint and every complete bar it spans. This keeps a note that anticipates the next downbeat from stealing a bar. A missing role is a resolution error. A resolved track can have no notes in a passage.

At the first downbeat of each eligible run, begin the pattern with its natural pickup, which may fall in the preceding bar. Repeat from that origin until the run ends. Keep releases and omit pickups for passes outside the run. A backing cut inside a continuous eligible run keeps its phase. Check the actual vocal intervals for conflicts even when the bars assigned to two parts are disjoint.

## Reuse chants and timing preferences

A file can provide a curated list of options. Each entry is a lyric selection, a named range or a reviewed library cut. For example, **chants.oke** could contain the following.

```text
list HipHop
  fit = 40%
  shift = auto

  "my milkshake" ... "charge" every 4 bars
    only = "my milkshake"
  GetLow.teaser
    fit = off
    shift = 0
  Technologic.main

list Favorites
  include HipHop
  "leave the porch light on" ... "front door"
```

Import the list and set preferences for this performance.

```text
import HipHop from "chants.oke"
  fit = 60%

? Chant = HipHop
  change = next loop

B loops $Chant
  carrier = arp
  articulation = 80%
```

`?` declares a choice and `$` uses it. The first entry is the default. Mark a different default with a trailing `*`, as in `? Harmony = on / off*`. When several loops use the same choice, each switches at its own boundary. An explicit `change = next loop of B` gives them one common boundary.

**Honor the cues already on screen.** For a change of words, turns or singers, find the first requested boundary that preserves every instruction already shown or sung. Check the outgoing cue and the incoming pickup for every affected singer. If the pickup would be late or would change a cue already given, try the next boundary. The actual cue schedule supplies the lead time. A sound-only change can still happen on the next beat.

Resolve each setting separately. The first explicit value wins.

1. Live adjustment
2. Part in this performance
3. Override on the import
4. Selected entry
5. Source list default
6. Language default

Here `GetLow.teaser` gets 60% fit from the import and keeps its zero shift. `off` is an explicit value. `inherit` removes an override. Included entries retain their source defaults. Ranking can reorder suggestions within a list without changing its membership, authored default or current selection.

### Timing a chant

Use one timing calculation for the cues and the rehearsal recording. First place the selected material, then optionally fit it to the carrier.

| Setting | Placement |
| --- | --- |
| `warp = tempo` (default) | Map source bar positions through the performance tempo, including ramps. |
| `warp = natural` | Keep elapsed time within each anchored phrase. Schedule each new anchor against the backing, so small differences in tempo do not accumulate. |
| `anchor = auto` (default) | Infer the origin from the source grid and the pickup or local pattern. |
| `anchor = downbeat` | Align the source phrase’s downbeat with the start of each pass. Keep the signed pickup. |
| `anchor = "window", "wall" every 2 beats` | Place one matching accent per line at successive two-beat intervals starting on the downbeat. Either word can recur. Require an unambiguous match on each line. |
| `rate = 1x`, `1/2x`, `2x` | Set the pace around the anchors. A double rate halves the inferred period. Explicit periods and anchor spacing stay fixed. |

For the duet, four lines occupy two bars of 4/4. The first “window” lands on beat one, the echo on beat three. The two “wall” accents follow in the next bar. Their lead-in syllables start earlier. With natural timing, normal rate and Fit off, the singer delivers each line at the original pace.

### What the matcher optimizes

Use the same matcher for a directly quoted phrase and a list entry. Compare the **audible** vocal selection with the carrier active at each point on the performance clock. Omitted words are rests. Held vowels can cover many notes.

| Setting | Meaning |
| --- | --- |
| `shift = 0`, `shift = +1/16`, `shift = -1 beat` | Move the whole phrase including its anchors by zero, a sixteenth note later or a beat earlier. |
| `shift = auto` | Compare whole-phrase offsets before moving individual syllables. |
| `articulation = 0%` | Prioritize coverage, the share of sounding carrier time supplied with voice. |
| `articulation = 100%` | Prioritize matching distinct vocal attacks to distinct carrier attacks. |
| `fit = 0%` or `fit = off` | Keep the internal phrasing at the chosen warp, rate and shift. |
| `fit = 100%` | Use the full proposed adjustment for eligible events. |

Start with normal rate, zero shift and Fit off. The percentages in the examples are authored preferences. Intermediate articulation values blend the two objectives. With no articulation preference, optimize coverage first, then use attack agreement to break ties. If the carrier is silent, keep the phrase where it is.

1. **Find the phase.** For `shift = auto`, compare the original placement with offsets suggested by actual vocal and carrier entrances, releases and repeating subdivisions. Evaluate them over the same passage, including the wrap. Prefer less displacement when results tie.
2. **Find an alignment.** Match vocal events to the carrier in order. Allow unmatched attacks on either side. Use each phrase’s own syllable spacing and the local carrier rhythm to judge displacement. Preserve articulation order, breaths, marked rests and holds. Prefer less distortion of the recorded rhythm among equally good matches. Keep the original when there is no improvement.
3. **Apply Fit.** Move each eligible event the requested fraction of the distance from its placed position to its matched target. At 50%, a word moves halfway. Keep shifted anchors and the period fixed. With Fit off and zero shift, matching leaves the placed phrase intact.
4. **Adapt.** When words, carrier, tempo, rate or beat grid change, reconsider future events. Preserve audible attacks and cues already given. Apply a new whole-loop offset only at the next eligible pass. Switching carrier alone never starts a fresh vocal pass.

For singability, compare the result with the source. How much faster must this performer articulate the words? Which breaths disappear? Evaluate each person’s actual assignments, including across the seam. Difficulty can inform suggestions. An explicitly selected fast passage remains playable at its recorded pace.

## Tempo and transposition

Backing changes normally cut directly at their written position. The tempo can change gradually on either side. The performance has a single musical clock. Count in measured bars and beats and convert to elapsed time through the tempo in force at each position.

```text
A leads "leave the porch light on" ... "front door"

play break after "front door"
  at start
    tempo -> next over break ease-in-out

D leads "meet me at the station" ... "morning"
  transpose = +2
```

The tempo reaches the upcoming recording’s entrance tempo at the end of the break. D’s backing starts two semitones above its recorded pitch. A running chant keeps its place through both changes.

### Choose the transition

- `tempo = 118` sets the room tempo in beats per minute. `tempo = hold` keeps the current value. `tempo = original` takes the current backing’s recorded tempo.
- `tempo -> next over 8 bars` gives an explicit span. A range such as `from "porch light" to "front door"` can also bound a ramp. `next` is the next distinct backing recording, skipping intervening passages of the same one.
- With no tempo instruction, start at the first recording’s own tempo. Prefer an available instrumental transition ending at the cut, then a complete outgoing repeat that ends there. Use a span only if its destination is known before it begins. Explicit instructions take precedence.
- With a late choice or no suitable outgoing span, enter at the current tempo. Ease toward the new tempo across the next available complete intro or repeated passage. Hold until one is available or the author sets a tempo. Never compress an intended gradual change into the last instant.
- Keep a scheduled entrance at its musical position through a ramp. In 4/4, assigning `next.bass aligned` at the last bar’s third beat reads the upcoming bass two beats before its entrance. It reaches that entrance with the backing even as the seconds per beat change. If the source lacks that lead-in, rest for the missing portion.

Count bars and beats from one. `at beat 3` is the third beat of the first bar of the passage. A verified meter defines the beats and written subdivisions. Where only downbeats are available, use the desk’s four equal clock beats per measured bar and sixteen steps per bar as an explicit fallback. Detector counts alone do not establish meter. In the fallback, `at beat 3` means halfway through the bar. Mark that meter as unverified and warn before matching its tempo to a verified meter. For irregular material use a word cue or a fraction such as `at 1/2 bar` for the midpoint.

### One transpose setting

`transpose = +2` sets an offset in semitones from the recorded pitches. A later `transpose = +4` sets four semitones total. Apply the offset once to pitched backing material, carriers, tuning targets and harmonies. Leave drums, word timing and the live singer’s untreated voice alone.

A new backing recording starts at its own pitch unless its entrance specifies an offset or `transpose = hold`. A different passage of the same recording retains the offset. A fixed carrier keeps its own source pitches under the shared offset. Matching unrelated chord progressions is a separate arranging decision.

An entrance setting applies at the cut. A request made under an `at` cue or during playback defaults to the next bar. Use `change = next beat` or `change = next loop of B` to choose another point. A boundary already reached at the request time counts. An early pickup sounds under the offset in force when it sounds. If the backing changes before a pending offset takes effect, discard that request with its source.

## Assign performers without changing the music

### Trade a part between singers

```text
B + C loop $Chant
  carrier = arp
  split = lines
```

B starts, C takes the next line, then B takes the next. Both use one continuous clock and one carrier level. Turns continue across repetitions, so a one-line loop alternates on each pass. A fresh start resets the order.

| Setting | Who sings |
| --- | --- |
| `split = unison` | Everyone sings the same words. This is the default for a shared single line of music. |
| `split = lines` | Alternate the source lyric lines in written performer order. |
| `split = phrases` | Alternate at the recording’s marked phrase boundaries. Report missing boundaries. |
| `split = bars` | Alternate by musical bar. A pickup belongs to its phrase’s entrance bar. A held word stays with the singer who started it. |
| `split = voices` | Assign independently timed source voices in order. This is the default for a lead with distinct source voices. |

Each singer gets ordinary cues for their own turns, including pickups and overlapping releases. In Sweet Dreams, Blue holds “window” under Green’s echo until Blue’s next entrance. For Test vocals, use separate recordings where available. With a shared mono recording, estimate the overlapping voices and flag uncertain separation. Never promise a clean split or gate the caller at the reply.

### Reuse an ensemble

An ensemble names support slots. In this example the names count the lead plus the support singers. The backing provides `synth`, `arp`, `bass` and `chords`. `$Chant` is the choice above.

```text
ensemble Two(p1)
  p1 loops $Chant
    carrier = synth

ensemble Three(p1, p2)
  p1 loops $Chant
    carrier = arp
  p2 loops GetLow.teaser
    carrier = bass + chords

ensemble Four(p1, p2, p3)
  p1 loops $Chant
    carrier = arp
  p2 loops GetLow.teaser
    carrier = bass
  p3 loops Technologic.main
    carrier = chords

? People = Two / Three / Four
  change = next bar

A leads "leave the porch light on" ... "front door"
  ensemble = $People

play break after "front door"
  ensemble = $People

D leads "meet me at the station" ... "morning"
  ensemble = $People
  at beat 3
    p1.carrier = synth
```

Bind slots once and keep the same singer on a continuing part whenever possible. Check the lead, independent parts, explicit bindings and already cued words before filling free slots in A–D order. With Three, B and C continue across the break and D’s entrance even though A becomes free. Write `ensemble = Three(B, C)` to specify those performers. A cue can address a slot such as `p1` or a performer such as `B`.

Keep an unchanged slot’s words, loop phase and envelope across a change of carrier. Switching Four to Two during A’s passage keeps B singing and lets C and D release. Omitting `ensemble` on the next passage ends only the parts the ensemble owns. Use an independent loop for a chant that must continue regardless of the selected ensemble.

If the singers cannot cover a choice, identify the actual conflicting turns. Do not steal a performer mid-word or silently select a smaller group. At playback keep the last playable choice.

### Share the lead

```text
? Lead = A / A + D / A + C + D
  change = next passage

$Lead leads "meet me at the station" ... "morning"
```

For `split = voices`, assign distinct source voices in the order written. An explicit assignment such as `D takes voice 2` inside the passage takes priority. When there are more voices than performers, give each remaining line to the first performer free for its duration. When all are busy, preserve the primary line and omit conflicting secondary lines. Shared lines cue the assigned voices together. Extra performers double voices in order. These are proposed defaults for recordings with independently timed vocal parts.

For a single lyric sheet, hand off within the existing passage.

```text
A leads "leave the porch light on" ... "front door"
  at "porch light"
    lead.singer = D
  at "front door"
    lead.singer = A + D
```

D takes over from the indicated word. Both sing the final phrase. The backing plays once. Use `split = lines` under a shared lead to trade lines automatically.

Check the combined lead and accompaniment assignments. If a duet needs a performer already occupied by an independent chant, choose an arrangement that frees them or explicitly stop that part. Group size alone does not decide who sings.

## Change the sound

Save moods by musical role in **moods.oke**. `lead` follows the current lead performer. `instruments` targets the voices controlling MIDI. `backing` refers to the recording itself.

```text
mood Clean
  lead.reverb = 8%
  instruments.reverb = 12%
  instruments.wet = 85%

mood Huge
  lead.reverb = 35%
  instruments.reverb = 45%
  instruments.wet = 100%

list Club
  Clean
  Huge
```

```text
import Club from "moods.oke"

? Mood = Club
  change = next beat
  transition = 2 beats

? Harmony = on / off
  change = next bar

B loops Technologic.main
  carrier = synth
  sound = "Desk default"
  volume = -4 dB

A leads "leave the porch light on" ... "front door"
  mood = $Mood
  autoharmony = $Harmony

  at "porch light"
    mood -> Huge over 2 bars
    A.harmony_level = +3dB

play break after "front door"
  at start
    instruments.reverb -> 15% over break ease-out
    B.volume -> -8dB over 2 beats linear
```

**When to begin** and **how long to take** are independent. Choosing a mood here starts on the next beat and takes two beats. The written cue at “porch light” starts there and uses its own two-bar duration. Switch discrete properties at the boundary. Interpolate continuous ones with `linear`, `ease-in`, `ease-out`, `ease-in-out` or `step`. A mood touches only its listed properties. A change to the lead performer carries the current lead sound with it.

For a carrier part, `sound` selects the vocoder preset and `wet` controls the blend. The default built-in robot uses MIDI for pitch and leaves vocal pitch correction off. At `wet = 100%` the voice shapes the carrier with no direct vocal mixed in. `wet = 75%` corresponds to today’s `robot 25% vocal`. Keep independent plug-in controls, such as TAL’s source and wet levels, as separate parameters.

Inside a part, `volume = -4 dB` sets its initial output gain. Accept units with or without a space. Use `B.volume = -4dB` to set it later and `->` for a ramp from the current value. A later change takes over the affected property from its value at that instant, whether written or live. For simultaneous changes, a performer or part overrides a group. At equal specificity, later written instructions win and a live choice wins a tie. Use the desk’s units and ranges for volume and saveable effects.

Use `at "word"` for its onset, `after "word"` for its release or `at @return` for a named position. `at bar 3` is local to the passage. Within a loop, `at loop.bar 3` repeats every pass and `at loop 3 bar 1` happens once. Durations can use musical spans, seconds or milliseconds.

Autoharmony adds written harmony voices where a chart exists. With no chart the lead stays tuned. `autoharmony = off` retains automatic tuning. `autotune = off` disables both. Apply these settings to a lead or to an individual such as `D.autoharmony = off`. Harmony level, pan and width can change over time. Write automation in the document directly or with an LLM. Recording knob movements is outside the proposal.

## Recording editions and migration

A **recording edition** supplies the audio, bar grid, timed lyrics and any corrections needed to play that particular recording. A **performance** chooses what to sing, when to change backing, which instruments to use and how to mix them. Two versions of one song can share the same corrected edition.

In Sweet Dreams the edition pairs the continuous studio vocal with the extended backing. Each pair of anchors sets the tempo ratio for that passage. Interpolate intermediate beats and let the recording run across gaps in the lyric sheet. Preserve repeated passages, the final continuation and the silence after the vocal ends. Correcting the third “I travel” cue within the final continuous passage moves only the display. Choosing the full instrumental during the break is an arrangement decision and stays in the performance.

### Migrate without moving the music

Keep old files and saved takes readable with their original timing rules. Convert explicitly to the new syntax and retain the old version. Count the same grid from one, including a partial first bar. A change in numbering never shifts the recording or renumbers lyric occurrences.

| Current Sweet Dreams file | Proposed location and one-based values |
| --- | --- |
| `backing bars 121..128` | Performance setting `backing = bars 122..129`, inclusive |
| `continuous guide` anchors at 15 and 32 | Edition anchors at 16 and 33 |
| 41 and 50 | 42 and 51 |
| 54 and 80 | 55 and 81 |
| 84 and 94 | 85 and 95 |
| 121 and 145 | 122 and 146 |
| `interpolate cue "I travel" #3` | Edition cue correction at the third match within the final passage |

Keep the source times in seconds unchanged. Store the edition corrections before removing any instructions from the performance. Preserve the legacy part starts with explicit `when` conditions. The current importer also clips the end of a partial pass at the end of a run. Use `overflow = trim` to retain that cut when migrating. The proposed example instead lets the last word release. Compare the new cue times, microphone assignments, stem transitions and sound settings with the saved take. Report any difference before replacing a binding.

## Save and replay a take

Save the editable text, including comments, alongside the resolved performance. A **pin** records which library material a selection used. Keep its exact recording and edition revisions, corrections, matched words, bar grid and track IDs. Save the imported definitions, performer assignments, loop origins and periods, fitted times, choices and automation. Keep personal mic calibration and room assignments separate.

Editing a lyric selection resolves that selection again and recomputes its dependent timing. Changing a recording alias updates every reference to it. Unrelated pins survive both edits. A new library match or a changed list affects a saved take only on explicit refresh. Report missing material at the responsible line and preserve the last playable version.

For a take with live choices, retain the requested and effective times of accepted changes, including deferred entrances and interrupted ramps. Seeking restores the cues, loop phases, active carriers, pending changes and exact effect values at that instant. A live voice resumes from the current mic input.

### Checks for the first implementation

| Exercise | Expected result |
| --- | --- |
| Search a word outside all labeled sections, then one in overlapping sections. | Both are addressable. The same words resolve on replay. |
| Change just the replacement lyric in the two-backing example. | The lead cues change. The backing range and its beat-three event stay put. |
| Run two four-bar passes with a pickup before the first downbeat and a release across the seam. | Both pickups sound, overlapping cue intervals survive and no third pickup appears. A word mask leaves the period and turn order intact. |
| Resolve a plain quote, add a second matching recording and edit a different chant. | The original pin survives. A new ambiguous search exposes its candidates. A misspelled qualifier fails. |
| Start a backing on a phrase with a pickup into bar 17. Repeat with brackets, then an exact start. | The normal cut is on 17. Brackets include the pickup bar. An exact start cuts at the first syllable. |
| Migrate the [Sweet Dreams example](examples/sweet-dreams.oke). | All five pairs of edition anchors retain their timestamps. Gold stays untuned. Red, Blue and Green start fully wet. The eight-bar break brings in the instrumental. Only the pickup for the returning arp enters before its downbeat. |
| Rehearse the first Blue and Green exchange. | Blue starts before the downbeat, holds through Green’s entrance and finishes by Blue’s next attack. Both cue intervals and both releases survive. |
| Put a long phrase on a short period with no sustained middle to shorten. | Identify the collision on that singer. No automatic compression or missing syllable. |
| Silence a carrier for one bar in a four-bar chant, then repeat with an explicit play condition. | The first chant keeps its position. The guarded chant starts a fresh pass on the return. |
| Select a short chant that recurs in a distant chorus. | The intervening song is never used as a period solely because the words recur. |
| Cut to a different backing mid-word with one following and one fixed carrier. | The following instrument changes immediately. The fixed source continues. Neither voice retriggers. |
| Use a fast original, then change Fit and toggle it off. | The untouched phrase survives even with close attacks. A half fit moves an eligible attack halfway to its target. |
| Override only Fit on an import and then live. | Removing the live override restores the import’s Fit. The selected entry’s shift survives. |
| Ease tempo under an early carrier, then repeat with a late choice. | The early carrier meets the downbeat. The late choice preserves the entrance and starts at the current tempo. |
| Schedule transposition on B’s loop while C repeats at a different period. | B’s boundary alone determines the change. The recording entrance stays scheduled. |
| Trade lead words on a single lyric sheet. | The backing plays once and each word stays at its original position. |
| Switch the four-person arrangement to two during B’s chant. | B keeps the same word and phase on the new carrier. C and D finish their last words. |
| Switch leads across a break with Three selected. | B and C keep their roles, words and loop phases through the break and D’s entrance. |
| Request a replacement after its pickup was due or its predecessor was cued. | Wait for a safe pass. Seeking across the request reproduces its pending and applied states. |
| Change mood during a written ramp and seek into the new transition. | The new ramp starts from the interrupted value. Replay restores that value and all active roles. |
