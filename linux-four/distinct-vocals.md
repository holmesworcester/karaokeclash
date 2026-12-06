# Independent vocal parts

Assign a recording to a mic’s Hear or See target. When it has independently scored singers, the vocal part selector offers their lyric colours. Choose a colour to sing that MIDI part or **Arrangement** to use the ordinary MIDI selector. Each of the four mics can make its own choice, including when following another mic. The desk remembers the choice for that recording on that mic.

The audience starts with the parts together. Cyan and amber identify the first two voices on the red, blue, green and gold panes. Words sweep to a lighter shade of their own colour. **Split lyrics** puts those voices in the upper and lower halves. Extra voices share the available space. Changing this switch on one pane saves the view for that song across panes. Both layouts follow the playback position through seeks and loop wraps. The MIDI mapping IDs are `mic.N.vocal_part` and `mic.N.split_vocals`, with N from 1 to 4.

## Extraction

The Add Song worker separates or accepts lead and backing stems and compares timed words with independent stem transcripts, vocal activity and sung MIDI. A different lyric or a delayed answer can become a lead. The same words sung together go to the harmony classifier’s `lead-harmony` part with its `follows` ID. A singer may supply both at different points. For additional isolated singers a local recording can supply `title.voice-alto.wav` and an optional `title.voice-alto.lrc`, substituting a stable name for alto. A primary-only lyric sheet can be supplied as `title.lead.lrc`. Separation bleed and recognition errors can leave words unassigned. The combined guide remains available for review.

`extraction.parts` holds the source stem, MIDI and rows. Each published cut’s `vocalLeads` maps stable singer IDs to timed rows and performed MIDI notes on that cut’s clock. The three-mic builder uses its existing source song, section and voice selections. Selecting a colour selects its words and note timing together. Saved versions retain their source data.

For installed recordings with reviewed singer guides or a reviewed call-and-response chart, run `mise run prepare-vocal-leads`. It prepares charts for *Just Give Me a Reason*, *Stronger* and *Pretty Fly (For a White Guy)* in `$KARAOKE_DATA/private/distinct-vocals`. The command checks paired backings and guide clocks. A changed source invalidates its chart. Different edits need their own alignment.

## Verification

Run `mise run test-vocal-leads` for the native mixer, GTK controls and rendered lyric pixels. Run `mise run test-vocal-leads-library` on the provisioned Linux runner for every sung line of the three reviewed cuts in both layouts, measured microphone returns, and a three-mic builder arrangement. Both tasks build the desk and use Xvfb. They require the Linux runtime or its downloadable archive, Rust/C++ build tools, JACK headers, GTK 3 with Python GI and Cairo, NumPy, SciPy, mido and FFmpeg. The library task also requires the three installed songs and MIDI Zone export under `$KARAOKE_DATA`. Failure evidence goes in `build/evidence/vocal-leads`.
