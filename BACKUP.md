# Backup and recovery

The main purpose of this GitHub repository is to **back up the original work
done on this project, so it can be recovered after a crash**.

## What goes here

- Desk code, tests and documentation.
- `.oke` arrangements (`examples/`) and shared sounds.
- The charts those arrangements use (`linux-four/*.json`). Git ignores these by
  default, so add each one with `git add -f`.

## What stays off GitHub

- Audio: recordings, stems, rendered mixes, and takes from the record button.
- The chant library (`Chants/chant_library.json`). It holds song lyrics.
- Workflow files (`.github/`).

## Private backup of hand-made work

`scripts/backup-handmade` copies hand-made work, without audio or video, into a
private git repository on the system drive (`~/karaoke-backup`) and mirrors it
to the other drive (`/mnt/storage/holmes-backup/karaoke-backup.git`). Git keeps
earlier versions. Neither copy is ever pushed to GitHub.

It holds arrangements, the chant library, scores, lyric timing, saved versions,
singer parts, reviews, setlists, desk settings, private files that git ignores,
and every local code branch. It leaves out audio, video, models, files over
20 MB and uncommitted code. Audio stored inside the versions database is left
out too.

**Policy: checking code in backs the work up.** Run
`scripts/install-backup-hook` once per clone; a commit or merge then starts the
backup in the background. After changing songs or arrangements without a commit,
run `scripts/backup-handmade` yourself. Failures are logged in
`~/.local/state/karaoke-backup.log`, and the next commit warns about them.

Both drives are in the same machine. This does not protect against losing the
machine.

To recover, clone either copy. `data/` mirrors the karaoke data folder,
`config/` the desk settings, `checkout/` the ignored files, and `versions/`
holds saved versions as text with their snapshots. Code branches are under
`refs/heads/code/`. Rebuilding the versions database from `versions/` is manual.

## Keeping GitHub current

After changing code, an arrangement or a chart:

1. Commit it on the desk's local `main`.
2. Copy the changed files onto a branch made from `origin/main`. Do not push
   local `main` itself: its history is not meant for this public repository.
3. Check that the diff has no audio, lyrics library or `.github/` files.
4. Push to `main`.

Nothing publishes to GitHub automatically.

## Recovering

1. Clone this repository and install the desk as in `README.md`.
2. Copy `examples/arp/*.oke` and `examples/library/*.oke` into `Karaoke/Arrangements/`. Their file names
   differ from the library's, and may need renaming.
3. Copy the charts into `Karaoke/Scores/`.
4. Supply the recordings again. Arrangements refer to recordings by ID, so a
   re-imported song with a new ID needs its arrangement updated.

This recovery has not been rehearsed.
