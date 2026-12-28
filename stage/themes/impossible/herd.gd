extends RefCounted
## The herd that takes a turn from one window to the next: out of the well, down the stairs, over the border, and up
## the stairs over there, where down is another direction. The first hare dives in on the first word.

const World := preload("res://themes/impossible/world.gd")
const Animals := preload("res://themes/impossible/animals.gd")
const Stair := preload("res://themes/impossible/stair.gd")
const MANY := 6
const BEATS := 4.0             ## From the first hop to the first word, with two hops on a beat.
const STOPS := 8               ## A well, three steps down, three steps up and the other well.
const LEAP := 3                ## The stop before the long leap. That one takes two hops.
const STRIDE := 3              ## Steps in a hop.

var hares := World.many(Animals.body(), range(MANY).map(func(_n): return Color.BLACK))
var from: World
var to: World
var start := -99.0
var line := -1                 ## The line it ran for.
var level_out := 0
var level_in := 0
var step_out := 0
var step_in := 0

func busy(beat: float) -> bool:
	return beat >= start and beat < start + (STOPS + MANY) / 2.0

func run(giver: World, taker: World, line_: int, beat: float) -> void:
	stop()
	from = giver
	to = taker
	line = line_
	start = beat
	level_out = from.main()
	level_in = to.main()
	step_out = _nearest(from, level_out, to.mid, Stair.STEPS)
	step_in = _nearest(to, level_in, from.mid, 9)    # The last flight is still on its way up.

static func _nearest(world: World, level: int, goal: Vector2, among: int) -> int:
	var best := 0
	for k in among:
		if world.tread(level, k).distance_to(goal) < world.tread(level, best).distance_to(goal):
			best = k
	return best

## The hares that live in both windows are part of it. They are back as soon as most of it is through.
func _call(gone: float) -> void:
	from.called = gone < 4.0
	to.called = gone < 5.0

func stop() -> void:
	if from:
		_call(INF)
	from = null
	start = -99.0

func step(beat: float) -> void:
	hares.visible_instance_count = MANY if busy(beat) else 0
	if busy(beat):
		_call(beat - start)
		for n in MANY:
			_hop(n, (beat - start) * 2 - n)
	elif from:
		stop()

## Where a stop is, which way is up there, and how large a hare is.
func _stop(k: int) -> Array:
	var world := from if k <= LEAP else to
	var level := level_out if k <= LEAP else level_in
	var angle := world.tilt(level)
	if k == 0 or k == STOPS - 1:
		return [world.mid, angle, 0.0]
	return [world.tread(level, step_out + STRIDE * (LEAP - k) if k <= LEAP else step_in + STRIDE * (k - LEAP - 1)), angle, 1.6 * world.one]

func _hop(n: int, at: float) -> void:
	var k := clampi(floori(at) if at < LEAP + 2 else floori(at) - 1, 0, STOPS - 2)
	var far := k == LEAP
	var u := clampf((at - LEAP) / 2 if far else at - k - int(k > LEAP), 0, 1)
	var t := smoothstep(0.0, 1.0, clampf((u - 0.2) / 0.8, 0, 1)) if far else clampf((u - 0.3) / 0.7, 0, 1)
	var a := _stop(k)
	var b := _stop(k + 1)
	var high := sin(PI * t)
	var angle := lerp_angle(a[1], b[1], t)
	var way: Vector2 = b[0] - a[0]
	var side := 1.0 if way.rotated(-angle).x >= 0 else -1.0
	var size: float = lerpf(a[2], b[2], t) * (1 + 0.5 * high * int(far))
	var nose := (0.6 if far else 0.42) * cos(PI * t) * high
	var place: Vector2 = a[0] + way * t + Vector2(0, high * (0.25 * way.length() if far else 0.6 * size)).rotated(angle)
	var x := Vector2(side * cos(nose), sin(nose)).rotated(angle) * size
	var y := Vector2(-side * sin(nose), cos(nose)).rotated(angle) * size
	hares.set_instance_transform(n, Transform3D(Vector3(x.x, x.y, 0), Vector3(y.x, y.y, 0), Vector3.BACK, Vector3(place.x, place.y, 27 + 0.1 * n)))
	hares.set_instance_custom_data(n, Color(high, 1 - 0.2 * sin(PI * minf(1.0, u * 4)) * int(u < 0.25), 0.05 if n % 3 == 1 else 0.97, 0))
