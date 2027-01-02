# Sound setup

How the room is wired, and what every level should be. The rule: **set each level once, where it enters, and then use only
the Master fader to make the room louder or quieter.**

## Wiring

| From | To | Notes |
|---|---|---|
| Receiver, XLR 1 and 2 | MOTU M4 front inputs 1 and 2 | Red and Gold. These have preamps, so the M4's gain knobs work. |
| Receiver, XLR 3 and 4 | MOTU M4 rear line inputs 3 and 4, through XLR to ¼-inch cables | Green and Blue. No preamp and no knob: the level comes from the receiver alone. |
| M4 outputs 3 and 4 | One speaker, ¼-inch to its line input | The same sound in mono on both. No knob on the M4: the desk's Master fader sets the level. |
| M4 outputs 1 and 2 | A stereo pair, if there is one | Left and right. |

Leave the receiver's own ¼-inch mix output unplugged. The desk needs each mic by itself.

If the speaker has a Mic/Line switch, set it to **Line**. Keep its own volume knob in one place and mark it.

The desk makes these connections by itself, also after the M4 was unplugged. **Audio I/O** shows them, with the switch
**Mono on outputs 3 and 4**.

## Levels

| Where | Set it to | How to check |
|---|---|---|
| Mic into the M4 | Loud singing peaks near **-12 dBFS**, a shout stays below 0 | The M4's own meters. Inputs 1 and 2: turn the M4's knobs. Inputs 3 and 4: turn up the receiver. |
| Mic faders | **100%** | Move one only to put a singer in front or behind. |
| Auto level (**A**) | On | It brings every singer to one level, and turns a squealing mic down. It can't repair a mic that arrives far too quiet: the noise comes up too. |
| Comp, Gate, Limiter on each mic | Their defaults: limiter -1 dB, gate -68 dB. Green and Blue: -76 dB while they arrive quiet | Double-click a dial. |
| Backing fader | **100%** | |
| **Master** fader | Start at **25%** (12 dB down) | Turn it up until the room is loud enough. Its meter shows what leaves the desk. |
| Output ceiling | -1 dBFS | A safety net. If the Master meter stays at the top, turn the Master down. |

The Master comes before the ceiling. Turning it down therefore gives clean sound, where a lower ceiling would squash it.
It stays where you put it from song to song and after a restart, and it changes neither renders nor the balance of a song.
Takes are recorded at the Master's level.

## This room's calibration

`~/.config/karaoke-playground-four/mic-defaults.json` holds what belongs to the room and not to a song. It only sets
levels: where each mic's Auto level starts, each mic's gate, and the Master. It adds no sound of its own, so a singer goes
through a song's effects exactly as the test voice does in a render.

```json
{"gain_db": [28, 26, 47, 42], "gate_db": [-68, -68, -76, -76], "master_volume": 25}
```

The order is Red, Gold, Green, Blue. Measured on 2027-01-01 with one singer:

| Mic | Sung level at the M4 | Loudest peak | Wanted peak |
|---|---|---|---|
| Red | -49 dBFS | -34 | -12 |
| Gold | -46 dBFS | -31 | -12 |
| Blue | -65 dBFS | -48 | -12 |
| Green | -68 dBFS | -50 | -12 |

So every mic arrives 19 to 38 dB too quiet, and Green needs nearly all the gain Auto level has (48 dB). Turn up the M4's
two knobs for Red and Gold. Green and Blue need more from the receiver or a small two-channel preamp. Then measure again
and lower the numbers above.

Green and Blue were plugged in crossed that day (Blue in input 3, Green in input 4). **Audio I/O** undoes it. Anyone who
swaps the two cables must set both back to **Automatic** there.

A song can neither change nor remember a mic's gate. It remembers a limiter or compressor setting only where someone changed it
for that song, so a new calibration reaches every song.

## Balance inside a song

With both faders at 100%, a song's own file decides how the voice sits against the music. A singer comes out of the chain
near -12 dBFS whoever they are. To keep the record's balance, leave `backing` and `drums` at 0 dB and set the voice with
`volume`. Turning the music down in the file makes every singer sound too loud at any Master level. Compare with the
record through `bounce-oke --studio-mics`, which leaves out the 6 dB the desk normally puts singers in front.

## When something is wrong

| You hear or see | Look at |
|---|---|
| The speaker's clip light is on | Master lower. If that doesn't help, the speaker's Mic/Line switch. |
| One voice is harsh or flattened | Its fader is far above 100%, or its limiter is far below -1 dB. |
| Words are cut off | The mic arrives too quiet, so the gate takes it for the room. Raise it at the receiver or the M4. |
| A mic howls | Auto level turns it down within about three seconds and keeps it there. If it comes back, point the mic away from the speaker, then lower its fader. If you have just turned its preamp up, the desk may still be adding gain for the old, quiet signal: turn **A** off and on to start again from the calibrated gain. |
| One mic is missing | Its battery and receiver channel, then the M4's input meter, then **Audio I/O**. |
| No sound after starting the desk from remote desktop | Remote desktop has its own sound server. Start the desk from its service. |
