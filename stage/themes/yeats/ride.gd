extends RefCounted
## One horse and rider: which picture of the sheet to show, how far they have come, and how much of
## their window has turned from print into paint.

const Lane := preload("res://core/lane.gd")
const STRIDE := 0.73      ## Window heights of sand under one stride. A stride is a beat.
const LEAP := 1.7         ## Beats from sitting back to the first stride.
const PULL_UP := 0.9      ## Seconds.

var frame := 24
var blend := 0.0          ## How much of the next picture shows through, at ease.
var gone := 0.0           ## Window heights ridden.
var speed := 0.0          ## 0 to 1.
var paint := 0.0
var skill := 0.0          ## Grows with every hit.
var host := 0.0           ## Riders that have come along.
var post := 0.0           ## How far the starting post is up.
var post_at := 0.0        ## Where the horse passed it.
var galloping := false
var _beat := 0.0
var _land := INF          ## The beat of the first stride.
var _since := 9.0         ## Seconds since the last note of a turn.

func step(lane: Lane, stage: Node, delta: float) -> void:
	var beats: float = stage.beat - _beat
	_beat = stage.beat
	if absf(beats) > 1.0:
		beats = 0.0
	var due: bool = lane.state == Lane.COUNT or lane.state == Lane.READY
	if due:
		_land = ceilf(lane.line.from * 4 - 0.1)
	var to_land: float = _land - stage.beat
	var leaping := to_land > 0 and to_land < LEAP
	var before := galloping
	galloping = lane.state == Lane.SING and not leaping
	_since = 0.0 if galloping else _since + delta
	var want := 0.0
	blend = 0.0
	if galloping:
		frame = int(fposmod(stage.beat, 1.0) * 24 + 20) % 24
		want = 1.0
	elif leaping:
		var u := 1.0 - to_land / LEAP
		frame = 48 + clampi(int(u * 16), 0, 15)
		want = smoothstep(0.62, 1.0, u)
	elif _since < PULL_UP:
		frame = 48 + clampi(int(15 * (1.0 - _since / PULL_UP)), 0, 15)
	elif due:
		frame = 32 + int(fposmod(stage.beat / 2 + 0.25, 1.0) * 16)       # The hoof comes down on the beat.
	else:
		blend = fposmod(stage.bar / 2, 1.0) * 8
		frame = 24 + int(blend)
		blend = fposmod(blend, 1.0)
	if galloping and not before:
		post_at = gone
	speed = want if want > 0 else speed * exp(-delta * 5)
	gone += beats * STRIDE * speed
	if not galloping:
		post = lerpf(post, 1.0 if due or leaping else 0.0, 1.0 - exp(-delta * 7))
	elif gone - post_at > 3.0:
		post = 0.0
	_warm(lane, delta)

## Print at rest, a first light when it is nearly time, half paint as soon as they sing, all of it
## when they sing well.
func _warm(lane: Lane, delta: float) -> void:
	var want := [0.0, 0.13, 0.24, 0.46 + 0.56 * skill][lane.state] as float
	if want > paint:
		paint = lerpf(paint, want, 1.0 - exp(-delta * 4))
	elif _since > 1.2 or lane.state == Lane.SING:
		paint = maxf(want, paint - delta * 0.28)
	if lane.state == Lane.REST:
		skill *= exp(-delta * 0.3)
		host = maxf(0.0, host - delta * 1.5)

func hit(mark: Dictionary) -> void:
	skill = minf(1.0, skill + [0.024 + 0.008 * mark.grade, 0.02, 0.05, 0.07][mark.kind])
	if mark.kind == 3:
		host = minf(6.0, host + 1.0)

func forget() -> void:
	skill = 0.0
	host = 0.0
