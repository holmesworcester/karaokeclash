extends RefCounted
## The step book: how each of the four stands, moves and keeps time.

# A pose is a row of numbers. Hips x and drop, lean, chest, head. For each arm: the angle from hanging down (90 is
# straight out, 180 straight up, less than 0 across the body), how far it reaches, which way the elbow goes, the
# wrist, how far the fingers open. For each foot: x, lift, which way the knee goes. Then a jump, how far the whole
# paper bends, and how far it is wrung. The words are on the side of plus x and the partner on the side of minus x.
const SIZE := 24
const LED_BY := [1, 1, 1, 1, 2, 0, 0, 0, 2, 2, 0, 0, 0, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1]     ## 0 with the hands, 1 with the body, 2 after both.
const RISE := [0.0, 0.0, 0, 0, -5, 172, 0.94, -0.6, -12, 0.75, 172, 0.94, -0.6, -12, 0.75, -0.06, 0, -1, 0.06, 0, 1, 0, 0, 0]
const WIDE := [0.0, 0.02, 0, 0, -12, 118, 1.0, 0.1, -14, 1.5, 118, 1.0, 0.1, -14, 1.5, -0.26, 0.05, -0.8, 0.26, 0.05, 0.8, 0, 0, 0]

const POSES := {
	# She with the hat: sweeps, and turns until the skirt flies.
	open = [0.0, 0.07, -4, 8, -12, 102, 1.0, 0.2, -24, 1.4, 98, 1.0, 0.2, -24, 1.4, -0.18, 0, -1, 0.18, 0, 1, 0, 0, 0],
	wrap = [0.0, 0.03, 0, 0, -8, 150, 0.62, -1, 60, 0.8, -38, 0.62, 0.8, 20, 0.8, -0.05, 0, -0.7, 0.05, 0.03, 0.8, 0, 0, 0],
	brim = [0.07, 0.12, 12, -4, 16, 158, 0.66, -1, 50, 0.9, 94, 1.0, 0.0, -14, 1.5, -0.26, 0, -0.9, 0.12, 0, 1, 0, 0.40, 0.2],
	swoon = [0.05, 0.08, -10, -12, -26, 152, 1.0, -0.2, 30, 1.4, 112, 1.0, 0.1, -30, 1.4, -0.14, 0, -1, 0.24, 0, 0.7, 0, -0.75, -0.3],
	reap = [-0.05, 0.25, 24, 18, -34, 138, 1.0, 0.0, -10, 1.4, 44, 1.0, 0.1, -30, 1.4, -0.32, 0, -0.8, 0.20, 0, 1, 0, 0.25, 0.4],
	swallow = [0.03, 0.01, 24, 6, -34, 122, 1.0, 0.1, -20, 1.3, 106, 1.0, 0.1, -12, 1.4, -0.42, 0.40, -0.4, 0.02, 0, 0.4, 0, 0, 0],
	# He in the checked suit: right angles, flat hands, and not one move too many.
	frieze = [0.0, 0.07, 0, 0, -16, 98, 0.78, 1, 80, 0.2, 82, 0.78, -1, -82, 0.2, -0.13, 0, -1, 0.13, 0, 1, 0, 0, 0],
	frame = [0.06, 0.06, 0, -14, 18, 126, 0.72, -1, -8, 1.4, 54, 0.72, 1, -60, 1.4, -0.16, 0, -1, 0.06, 0, 1, 0, 0, 0],
	arrow = [-0.09, 0.17, -14, 4, -18, 46, 1.0, 0.0, 0, 0.1, 124, 1.0, 0.0, 0, 0.1, -0.20, 0, -1, 0.33, 0, 0.4, 0, 0, 0],
	crane = [-0.03, 0.0, -4, 0, 10, 92, 0.66, 1, -74, 1.3, 146, 0.66, -1, 40, 1.3, -0.03, 0, -0.4, 0.17, 0.28, 1, 0, 0, 0],
	puppet = [0.0, 0.13, 8, 16, 30, 76, 0.70, 1, -52, 1.3, 76, 0.70, 1, -52, 1.3, -0.16, 0, -1, 0.16, 0, 1, 0, 0, 0],
	split = [0.0, 0.40, 0, 0, -14, 104, 1.0, 0.1, -72, 1.5, 104, 1.0, 0.1, -72, 1.5, -0.47, 0, 0.2, 0.47, 0, -0.2, 0, 0, 0],
	# The mime: sinks into himself and comes up again like something that grows.
	curl = [0.0, 0.34, 22, 38, 44, 8, 0.82, 0.6, 20, 0.5, 6, 0.80, 0.7, 20, 0.5, -0.12, 0, -1, 0.12, 0, 1, 0, 0.45, 0],
	sprout = [0.0, 0.0, 0, -6, -22, 174, 1.0, -0.1, 0, 1.6, 172, 1.0, -0.1, 0, 1.6, -0.06, 0, -0.5, 0.06, 0, 0.5, 0, -0.20, 0],
	arch = [0.05, 0.10, -14, -18, -34, 168, 1.0, -0.1, 30, 1.5, 148, 1.0, -0.2, 34, 1.5, -0.18, 0, -1, 0.24, 0, 0.8, 0, -1.25, -0.3],
	reed = [-0.06, 0.06, 10, 14, 18, 160, 1.0, 0.0, -20, 1.6, 126, 1.0, 0.0, -20, 1.6, -0.24, 0, -0.8, 0.12, 0, 1, 0, 0.95, 0.2],
	wall = [0.05, 0.13, 6, 8, -14, -66, 0.94, 0.7, -76, 1.4, 96, 0.76, 0.7, -88, 1.4, -0.20, 0, -1, 0.24, 0, 1, 0, 0.15, 0.5],
	floor = [-0.17, 0.455, -24, -6, -14, 38, 0.92, -0.3, 66, 1.2, 122, 1.0, 0.0, -20, 1.5, 0.13, 0, 1, 0.33, 0, 1, 0, 0, 0],
	# She with the red hair: springs, and kicks at the ceiling.
	hips = [0.05, 0.03, 8, -12, 12, 24, 0.52, 1, 62, 0.5, 24, 0.52, 1, 62, 0.5, -0.09, 0, -1, 0.09, 0, 1, 0, 0, 0],
	knee = [-0.02, 0.01, -8, 4, 10, 64, 0.74, 1, 30, 0.6, 112, 1.0, 0.1, -20, 1.4, -0.02, 0, -0.4, 0.13, 0.36, 1, 0, 0, 0],
	kick = [-0.06, 0.0, -22, 6, -8, 104, 1.0, 0.1, -20, 1.5, 158, 1.0, 0.0, -20, 1.5, -0.02, 0, -0.2, 0.42, 0.66, 0.15, 0, -0.30, 0],
	coil = [0.0, 0.27, 6, 12, 12, 48, 0.95, 0.6, 40, 1.0, 48, 0.95, 0.6, 40, 1.0, -0.15, 0, -1, 0.15, 0, 1, 0, 0, 0],
	star = [0.0, 0.0, 0, 0, -16, 128, 1.0, 0.0, 0, 1.6, 128, 1.0, 0.0, 0, 1.6, -0.34, 0.09, -0.4, 0.34, 0.09, 0.4, 0.20, 0, 0],
	lunge = [0.10, 0.20, 16, 4, -24, 146, 1.0, 0.0, -20, 1.4, 88, 1.0, 0.1, -20, 1.5, -0.40, 0, -0.3, 0.24, 0, 1, 0, 0.20, 0],
	# Two together. The left hand holds the partner's.
	away = [0.07, 0.12, 14, 8, -18, 90, 1.0, 0.1, 0, 0.5, 112, 1.0, 0.1, -20, 1.5, -0.04, 0, -0.6, 0.27, 0, 0.8, 0, 0, 0],
	near = [-0.09, 0.03, -10, -6, 12, 90, 0.7, 0.6, 0, 0.5, 164, 1.0, -0.3, 12, 1.4, -0.14, 0, -1, 0.07, 0.03, 1, 0, 0, 0],
	fling = [0.02, 0.01, 8, -16, -12, 90, 1.0, 0.1, 0, 0.5, 70, 1.0, 0.1, -30, 1.5, -0.04, 0, -0.3, 0.44, 0.46, 0.2, 0, 0, 0],
	dip = [0.05, 0.27, 10, 6, -26, 90, 1.0, 0.1, 0, 0.5, 40, 1.0, 0.2, -50, 1.4, -0.16, 0, -1, 0.26, 0, 1, 0, 0, 0],
}

## Folded up, each in their own way.
const RESTS := [
	[-0.05, 0.30, 24, 30, 30, 6, 0.80, 0.5, 20, 0.2, -10, 0.74, 0.6, 30, 0.2, -0.045, 0, 1, 0.055, 0, 1, 0, 0, 0],
	[0.0, 0.29, 10, 18, 26, 26, 0.70, 1, 24, 0.4, 22, 0.66, 1, 24, 0.4, -0.13, 0, -1, 0.13, 0, 1, 0, 0, 0],
	[0.0, 0.34, 24, 34, 40, 4, 0.80, 0.6, 20, 0.3, 2, 0.78, 0.7, 20, 0.3, -0.10, 0, -1, 0.10, 0, 1, 0, 0.30, 0],
	[-0.05, 0.285, 22, 28, 34, 4, 0.80, 0.5, 20, 0.1, -8, 0.72, 0.6, 30, 0.1, -0.045, 0, 1, 0.055, 0, 1, 0, 0, 0]]

## How they keep time: beats to a pose, then in parts of a pose the wind-up, the way there, how far past it they go,
## how fast that dies down, and how hard they tick on the half beat.
const TIMING := [
	{beats = 1, wind = 0.10, way = 0.24, past = 0.12, calm = 6.0, tick = 0.0},
	{beats = 1, wind = 0.0, way = 0.10, past = 0.05, calm = 16.0, tick = 1.0},
	{beats = 2, wind = 0.0, way = 0.66, past = 0.03, calm = 5.0, tick = 0.0},
	{beats = 1, wind = 0.13, way = 0.17, past = 0.17, calm = 8.0, tick = 0.0}]

## Eight beats each: [pose, to the other side, turned from, turned to]. A turn of 1 goes once around.
const PHRASES := [
	[[["open", 0, 0, 0], ["wrap", 0, 0, 0.5], ["open", 0, 0.5, 1], ["brim", 0, 0, 0], ["swoon", 0, 0, 0], ["reap", 0, 0, 0], ["wrap", 0, 0, 1], ["swallow", 0, 0, 0]],
		[["brim", 1, 0, 0], ["reap", 0, 0, 0], ["swallow", 0, 0, 0], ["wrap", 0, 0, 1], ["open", 0, 0, 0], ["swoon", 0, 0, 0], ["wrap", 1, 0, -0.5], ["open", 1, -0.5, -1]]],
	[[["frieze", 0, 0, 0], ["frieze", 1, 0, 0], ["frame", 0, 0, 0], ["arrow", 0, 0, 0], ["crane", 0, 0, 0], ["puppet", 0, 0, 0], ["split", 0, 0, 0], ["arrow", 1, 0, 0]],
		[["arrow", 0, 0, 0], ["frame", 1, 0, 0], ["puppet", 0, 0, 0], ["crane", 1, 0, 0], ["frieze", 0, 0, 0], ["frieze", 1, 0.5, 0.5], ["frieze", 0, 0, 0], ["split", 0, 0, 0]]],
	[[["curl", 0, 0, 0], ["sprout", 0, 0, 1], ["arch", 0, 0, 0], ["floor", 0, 0, 0]],
		[["wall", 0, 0, 0], ["reed", 0, 0, 0], ["curl", 0, 0, 0], ["sprout", 0, 0, -1]],
		[["floor", 0, 0, 0], ["arch", 0, 0, 0], ["wall", 0, 0, 0], ["reed", 0, 0, 0]]],
	[[["knee", 0, 0, 0], ["kick", 0, 0, 0], ["knee", 1, 0, 0], ["kick", 1, 0, 0], ["coil", 0, 0, 0], ["star", 0, 0, 0], ["lunge", 0, 0, 0], ["hips", 0, 0, 1]],
		[["coil", 0, 0, 0], ["star", 0, 0, 1], ["hips", 0, 0, 0], ["kick", 0, 0, 0], ["lunge", 0, 0, 0], ["knee", 0, 0, 0], ["kick", 0, 0, 0], ["lunge", 1, 0, 0]]]]
const DUET := [["away", 0, 0, 0], ["near", 0, 0, 0], ["away", 0, 0, 0], ["fling", 0, 0, 0], ["dip", 0, 0, 0], ["near", 0, 0, 0], ["wrap", 0, 0, 1], ["open", 0, 0, 0]]
const HELD := 6       ## So many beats of it hand in hand.

static func turned(p: Array) -> Array:
	return [-p[0], p[1], -p[2], -p[3], -p[4], p[10], p[11], p[12], p[13], p[14], p[5], p[6], p[7], p[8], p[9], -p[18], p[19], -p[20], -p[15], p[16], -p[17], p[21], -p[22], -p[23]]

## What dancer `kind` does in their `n`th pose: [pose, turned from, turned to, hand in hand].
static func at(kind: int, n: int, paired: bool) -> Array:
	var each: int = TIMING[kind].beats
	var many := 8 / each
	var phrase := floori(n / float(many))
	var k := posmod(n, many)
	var two := paired and posmod(phrase, 2) == 0
	var book: Array = PHRASES[kind]
	var step: Array = DUET[k * each] if two else book[posmod(phrase + int(paired) * (phrase / 2), book.size())][k]
	var p: Array = POSES[step[0]]
	return [turned(p) if step[1] else p, step[2], step[3], two and k * each < HELD]

## How far from the last pose to this one, `f` parts of a pose after setting out.
static func way(kind: int, f: float) -> float:
	var it: Dictionary = TIMING[kind]
	if f < it.wind:
		return -0.11 * sin(PI * f / it.wind)
	var u: float = (f - it.wind) / it.way
	if u < 1.0:
		return (1.0 + it.past) * u * u * (3 - 2 * u)
	var after: float = f - it.wind - it.way
	return 1.0 + it.past * exp(-after * it.calm) * cos(after * 18.0)
