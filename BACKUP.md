# Backup and recovery

The main purpose of this GitHub repository is to **back up the original work
done on this project, so it can be recovered after a crash**.

## What goes here

- Desk code, tests and documentation.
- `.oke` arrangements (`examples/`) and shared sounds.
- The charts those arrangements use (`linux-four/*.json`). Git ignores these by
  default, so add each one with `git add -f`.

## What stays off GitHub

- Audio: recordings, stems, rendered mixes.
- The chant library (`Chants/chant_library.json`). It holds song lyrics.
- Workflow files (`.github/`).

## Not backed up by this repository

These live only on the desk machine. A disk failure loses them unless they are
copied somewhere else. Paths are under the karaoke data folder
(`KARAOKE_DATA`) unless noted.

| What | Where |
|---|---|
| Chant library | `Karaoke/Chants/` |
| Note transcriptions and charts no arrangement uses | `Karaoke/Scores/` |
| Arrangement history and mixes | `Karaoke/History/`, `Karaoke/Mixes.json` |
| Saved versions | `private/song-builder/versions.sqlite3` and the folders beside it |
| Reviewed singer and harmony parts | `private/playlist-extraction/parts/` |
| Beat and rhythm reviews | `private/midi-zone/reviews/` |
| Songs: audio, stems, lyric timing | `Karaoke/Songs/`, `tracks/` |
| Setlists and desk settings | `~/.config/karaoke-playground-four/` |
| Other private files ignored by git | `linux-four/` in the desk checkout |

The list may not be complete. Much of it is hand-corrected work, not just
data that can be generated again.

## Keeping the backup current

After changing code, an arrangement or a chart:

1. Commit it on the desk's local `main`.
2. Copy the changed files onto a branch made from `origin/main`. Do not push
   local `main` itself: its history is not meant for this public repository.
3. Check that the diff has no audio, lyrics library or `.github/` files.
4. Push to `main`.

Nothing does this automatically.

## Recovering

1. Clone this repository and install the desk as in `README.md`.
2. Copy `examples/arp/*.oke` into `Karaoke/Arrangements/`. Their file names
   differ from the library's, and may need renaming.
3. Copy the charts into `Karaoke/Scores/`.
4. Supply the recordings again. Arrangements refer to recordings by ID, so a
   re-imported song with a new ID needs its arrangement updated.

This recovery has not been rehearsed.
