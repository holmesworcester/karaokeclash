# The karaoke library

The Linux desk looks in `$KARAOKE_DATA/Karaoke` (normally `/mnt/storage/holmes-karaoke/Karaoke`). Set `KARAOKE_LIBRARY` to use another folder. A configured path takes precedence over the default. Point it at a local library you trust.

| Folder or file | Contents |
| --- | --- |
| `Arrangements/` | Each UTF-8 `.oke` file is one arrangement, including files in subfolders. |
| `Songs/` | Each recording has a folder containing `song.json`, its recordings, timed lyrics and score. |
| `Sounds/` | Reusable `.sound` files such as [Synth Choir](examples/sounds/Synth%20Choir.sound). |
| `Chants/` | Shared `.chant` files. Each contains one `list` block. Use `import Arps from "Arps.chant"` and `? Chant = Arps` in a performance. |
| `Scores/` | Shared instrument assets, including the soundfont and older score references. |
| `Mixes.json` | Recalled desk mixes, MIDI assignments and named playlists. Playing with the knobs leaves the written arrangement alone. |
| `History/` | Previous editor saves, archived takes, audio used by those takes, favorite and review data, and links between files and playable takes. |

## Working in the folders

Use Compose or any text editor. Creating, renaming, editing or removing a file changes the list automatically. Search matches only the title in the **Source** column. Hover over a row to see its file. The name after ` — ` in `Song — Arrangement.oke` is the arrangement label. The lead in the text determines its source. Files with errors stay visible. Correct the issue in the file and reopen the row. External file changes leave a running performance alone. Edits made in the right-hand Compose editor preview live on the same recording. If the text is invalid, the last good take keeps playing while you correct it.

Saving in Compose writes the file atomically. **Save As** creates a separate file. If someone else changed the file while you were editing, Save refuses to overwrite it. Use Save As to keep both edits. Earlier desk saves are in `History/Edits/Arrangements/<filename>/`, named by content digest. Copy the desired revision back with the `.oke` extension to restore it. External editors need their own undo or backup for changes the desk never saw.

A matching saved take can play from its archived recordings. When you open a changed file or change a sound or chant dependency, the desk prepares a new take. In Compose, mic cues can change without rebuilding the recordings. Temporary playback takes stay out of the file list. Deleting an arrangement removes its row even if a take, session or earlier copy still exists.

## Add a prepared original

Put a finished recording under `Songs/`. Keep the ID stable when renaming its folder. File references are relative to the recording folder. Write the media first and publish `song.json` last. A minimal example with four seconds of synchronized audio at 120 BPM follows.

```json
{
  "id": "signal-demo",
  "artist": "Studio",
  "title": "Signal",
  "seconds": 4,
  "bpm": 120,
  "backing": "backing.wav",
  "drums": "drums.wav",
  "guide": "guide.wav",
  "midi": "score.mid",
  "rows": [[["Start"], [[100, 600]]]]
}
```

Times in each lyric row are milliseconds. Provide the same rows as a separate file with `"lyrics": "lyrics.json"` if preferred. A `downbeats` array specifies measured bar starts in seconds. The desk uses the BPM grid if that array is omitted. A reference to this recording can use `A leads Signal.full` or `A leads playlist-signal-demo.full`. Preparing stems, cues and MIDI from a raw recording is a separate operation.

Existing extracted songs keep their detailed `analysis.json`, reviewed parts and timing alongside the manifest. Older multi-cut originals keep each edition in the manifest and its arranged note lanes in `score.json` when available. Reusable voices are described in [the performance language](PERFORMANCE-LANGUAGE.md).

## Backup and migration

Back up the entire library to a different drive, including History. The first migration hard-links audio where possible to avoid copying large recordings on the same volume. Replace media files atomically to avoid modifying another hard link in place. Links are not independent backups. Text and JSON files are separate copies.

On a machine with the compatible karaoke runtime and plug-ins, set `KARAOKE_LIBRARY` to the copied folder and launch the desk. With an empty cache the desk rebuilds its SQLite playback index from History. The current playhead, unsaved editor and hardware setup belong to the local operator session.

A legacy installation continues to use its old store until a folder library exists. To prepare one from that installation, run the following from the checkout with the desktop runtime installed. Choose a new destination on the data volume. Check the staged folder before moving it into place while the desk is closed.

```sh
runtime=$(cat ~/.config/karaokeclash/runtime)
PYTHONPATH="$runtime/linux-four" /usr/bin/python3 linux-four/migrate_library.py /mnt/storage/holmes-karaoke/Karaoke.next
```

The migration preserves the old sources. It packages the live library, saved editor pieces and named-part examples. Repository examples and unrelated backups do not automatically become arrangements. Copy an additional standalone `.oke` file into Arrangements to use it.
