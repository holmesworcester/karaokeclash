# Four agents, for real

A tmux window with four Claude Code sessions that work on karaoke software, and one plain tmux popup per singer over them,
with a session in it whose job is to sing. An earlier version with more decorated windows is gone. It is in git before this one.

## What the agents work on
This project. Each pane is the session of an agent that built one of the themes: Harry Clarke (red), this one (gold), the Greek mosaic (green)
and the music player of 2001 (blue). `sessions.json` was put together from their transcripts of 26 and 27 December 2026:
- Word for word: what the agents and the user say, commands, output and changed lines. Long ones are cut (`…`, or at the end of a sentence), local
  paths are shortened, and only a few of the steps are here. The praise for the mosaic and the ink came from the session that directed those agents.
- The agents changed most files with small scripts. Here that looks like `Update(...)`, with the lines as they are in the scripts or in git.
- **Not real: the questions.** These agents worked in the background and could not ask anything. Each question is a choice that really came up, with the
  answer that was really taken; its other options and the jokes are made up. The permission dialogs hold real commands; for Clarke's the caption is ours.

## What it was modeled on
- Four real sessions (Claude Code 2.1.358, tmux 3.6, 174x49 cells) were recorded on 2026-12-27 on a small karaoke project, with `tmux capture-pane -e`.
  Taken over from the recording: the `Ask` and `Bash command` dialogs, their marks and hints, the user's line on gray, the spinner's signs with the light
  that runs through the verb, the footer, and the color numbers: 174 and 216 spinner, 153 choice, 211 error, 244 and 248 gray, 239 dashes, 236 the user's line.
- Not in the recording, so built from memory: the layout of `Update(...)` with its diff, its two background colors, and the row after an answer.
- tmux: borders lit around the active pane, status bar in the colors of the user's own tmux.conf.

## What a real popup looks like

Recorded from tmux itself: one thin border in one color, the title at the left, a solid ground, no shadow, nothing
see-through. It is there at once and gone at once. So nothing grows, fades or glows here.

## What came of it

- `words.gd`: one size for a page, flush left, every sign in a cell of its own, rows that go on stand in by two letters.
  Sung words take the mic's color and an underline, which curls under a word that landed. The word being sung is selected.
  A beat of the count is a dot that opens into an asterisk. A line is there or not; the next one but one is dim.
- `modal.gd`: large while there are words to read, small in between. The status line under the words says what the singer is
  doing, for how long, and how many notes have landed. The asterisk opens with the voice, and a light runs through the word.
- `ways.gd`: the words for it. They are there because they are funny and do not judge: what the mic hears has no say in them.
  All four mics are dealt from one shuffled round, so no two show the same. A word stays for at least 8 seconds and changes
  only where a new line begins, never in the middle of one.
- The popups are titled after songs and singers with the mic's color in their name.
- `ink.gd` draws each letter once into an atlas, as terminals do. `pane.gd` is a grid of cells: letter, color, color behind.
- `agent.gd` plays `sessions.json`: one row a beat, and one more for each word that lands. A finished step stays up long enough
  to read, and a verb of the spinner has at least 12 seconds on show. Under a large window the step at hand starts in the top
  row, where it shows. At rest an agent waits at a question.
- `chant.gd`: the crowd's words are ASCII art over the middle, one sign in each cell and nothing behind them, so that the lyrics
  can be read through them. A word is made of # while it is shouted and thins out afterwards. It is pink: no mic and no lyric is.
- The mark in the small window is a microphone made of block signs, and the program has a name of its own.

## Cue words

The status line is part of the scene and was asked for, so it is not reported to `Lyrics.said`, which listens for praise and
cue words such as "READY?". There are none of those here.
