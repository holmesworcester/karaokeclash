# Blue vocal picker mockups

These are three layouts of one standalone song page. Open `?layout=list` for the full-width center list, or compare `?layout=pane` and `?layout=timeline`. Play the loop while searching or auditioning vocal sections. The page holds edits and approvals in memory for the comparison.

In the center list, tap a mic’s lyrics to target that singer. Click a row or use the list’s arrow keys to audition on the same beat. Switching mics preserves each audition. Keep and Revert apply to the selected mic. Longest match sorts by consecutive matching bars containing the selected original bar, with fit score breaking ties. Click another column to sort by fit, artist, song, or section. Click an active header to reverse it.

The fixture uses printed bars 67–70 of Eiffel 65’s *Blue (Da Ba Dee)* from its saved “Three vocal donors · Matched phrases · Singer pace” version. The four-bar loop uses its recorded beat, recorded or MIDI vocals, and one rendered option on each mic. The surrounding MIDI and pattern context comes from the same recording. The picker offers six rendered sections per mic from five donor songs. Its length and coverage estimates apply to the audition passage.

The **Lead** switch in the Karaoke header sets the layout for the version being edited. Shared leaves three accompaniment panes, Duet leaves two and Trio leaves one. The mockup remembers the choice in this browser for that version. Blue’s excerpt has one lead lyric part, so additional lead panes show a rest.

## Reproduce on the private library runner

The Framework needs the MIDI Zone recording, its saved version and source snapshots, the source stems, the same SoundFont, FFmpeg, Python with the builder’s MIDI/PCM dependencies, Node/npm, Chrome and Mise. `CHROME_BIN` selects a different Chromium binary. `KARAOKE_MIDI_ZONE` and `MOCKUP_DB` override the private zone and SQLite paths.

- Run `mise run test-song-page-mockups` to assemble the site, serve it on loopback and exercise the layouts at phone and desktop sizes. The scheduled and manually dispatched library task includes this check.
- To prepare a private static site, run `scripts/build-song-page-mockups /path/to/private/output`. The exporter opens the version database read-only. Keep the generated sung words and rendered audio on the tailnet.
- Set `MOCKUP_BASE` to a served mockup URL ending in a slash to test that copy. Screenshot evidence goes in `build/evidence/song-builder/picker-mockups`, or in `MOCKUP_EVIDENCE` when supplied.
