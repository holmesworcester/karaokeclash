extends Node2D
## Jaws within jaws. One beast sits under the words and sings along, and behind his teeth the next one waits.
## With every line we are swallowed once more. In a rest the last of them sleeps, close by.

const Lane := preload("res://core/lane.gd")
const Beast := preload("res://themes/hellmouth/beast.gd")
const SLOTS := 4
const NEAR := 0.00115    ## A pixel of the beast at depth 0, in heights of the window.
const SING := 0.30       ## How deep the beast sits while he sings,
const WAIT := 0.38       ## while he waits for his turn,
const REST := -0.50      ## and while he sleeps.
const LINE := [[-1.7, -0.95], [-0.7, -0.06], [0.3, 0.628], [1.3, 0.866], [2.4, 0.93]]  ## How high the eyes are, by depth.

var beasts: Array[Beast] = []   ## The nearest one first.
var size: Vector2
var mouth: Vector2        ## Where souls go in and come from.
var home := 1             ## The number of the beast under the words.
var at := 1.5             ## How deep we are.
var speed := 0.0
var low := 0.0            ## 1 when the words are up.
var jaw := 1.0
var last := 1.0           ## The jaw of the one we have just come through.
var lids := 1.0
var gaze := Vector2.ZERO
var roll := 0.0           ## His eyes go round when he has swallowed us.
var awe := 0.0            ## A good line opens them wide.
var blaze := 0.0
var burp := 0.0           ## Lets the souls out again.
var bites: Array[float] = []    ## How long ago each soul was thrown in.
var _sang := false
var _sung := -1

func _init(tone: Color, size_: Vector2) -> void:
	size = size_
	mouth = size * Vector2(0.5, 0.66)
	for n in SLOTS:
		beasts.append(Beast.new(tone))
		add_child(beasts[n].throat)
	for n in range(SLOTS - 1, -1, -1):
		add_child(beasts[n].head)

func bite() -> void:
	bites.append(0.0)

## Down through his throat, to the next one.
func plunge() -> void:
	home += 1
	last = jaw
	jaw = 1.0
	roll = 1.0

func live(stage: Node, lane: Lane, delta: float, look_at: Vector2) -> void:
	var sings: bool = lane.state == Lane.SING and stage.rate > 0
	var voice: float = clampf(lane.voice.get("voice", 0.0) * 1.15, 0, 1)
	var awake: bool = not lane.shown.is_empty() or lane.state != Lane.REST
	var line: int = lane.line.get("id", -1)
	if sings and (not _sang or line != _sung):
		plunge()
	_sang = sings
	_sung = line
	var deep := REST
	if awake:
		deep = SING if sings else WAIT - (0.03 * (4 - lane.count) if lane.count > 0 else 0.0)
	speed += ((home - deep - at) * 90 - speed * 13) * delta
	at += speed * delta
	low = lerpf(low, 1.0 if awake else 0.0, 1 - exp(-delta * 7))
	blaze *= exp(-delta * 2.2)
	burp *= exp(-delta * 1.8)
	awe *= exp(-delta * 1.1)
	roll = maxf(0, roll - delta / 0.9)
	for n in bites.size():
		bites[n] += delta
	bites = bites.filter(func(age): return age < 1.2)
	var breath := sin(stage.clock * 1.5 + lane.index)
	var want := 1.0 + 0.02 * breath
	var lid := 0.94
	match lane.state:
		Lane.READY:
			want = 0.92 - 0.08 * stage.pulse
			lid = 0.30
		Lane.COUNT:
			want = [0.0, 0.36, 0.46, 0.56, 0.66][lane.count] - 0.12 * exp(-lane.into * 7)
			lid = 0.0
		Lane.SING:
			want = lerpf(0.88, 0.50, voice) - 0.05 * stage.pulse
			lid = 0.16 * (1 - voice)
	# Nobody goes in or out through shut teeth.
	var gulp := 0.0
	for age in bites:
		if age < 0.34:
			want = minf(want, 0.50)
		gulp = maxf(gulp, exp(-pow((age - 0.42) / 0.09, 2)))
	want = minf(want, 1.0 - 0.6 * smoothstep(0.15, 0.6, burp)) + 0.3 * gulp
	lid = maxf(lid, 0.62 * gulp)
	if fposmod(stage.clock * 0.27 + lane.index * 0.37, 1.0) < 0.035:
		lid = 1.0
	jaw = lerpf(jaw, minf(want, 1.02), 1 - exp(-delta * 22))
	lids = lerpf(lids, lid * (1 - minf(1, 1.5 * awe)), 1 - exp(-delta * 18))
	gaze = gaze.lerp(look_at, 1 - exp(-delta * 9))
	_hang(stage.clock + lane.index, voice, breath, stage.pulse * lane.heat, gulp)

func _line(depth: float) -> float:
	var n := 1
	while n < LINE.size() - 1 and depth > LINE[n][0]:
		n += 1
	return remap(depth, LINE[n - 1][0], LINE[n][0], LINE[n - 1][1], LINE[n][1])

## How high the eyes of a beast are, under the words or in the middle of the empty window.
func _brow(depth: float) -> float:
	return _line(depth) + lerpf(0.335 - _line(REST), 0.0, low)

func _hang(clock: float, voice: float, breath: float, pulse: float, gulp: float) -> void:
	var from := ceili(at - 1.45)
	var aspect := size.x / size.y
	var wide := 1.1 * clampf(aspect / 2.0, 1, 1.35)
	var seen := 1.0
	for n in SLOTS:
		var it := beasts[n]
		var ahead := from + n - home
		# In a rest the one who has swallowed us is out of sight, and the sleeper is alone.
		var depth := from + n - at - (0.9 * (1 - low) if ahead < 0 else 0.0)
		var on := seen > 0 and depth > -1.5 and depth < 2.4
		it.show(on)
		if not on:
			continue
		it.shut = jaw if ahead == 0 else (1.0 if ahead > 0 else last * smoothstep(-0.65, 0.2, depth))
		it.lids = lids if ahead <= 0 else 0.22
		it.gaze = gaze if ahead <= 0 else Vector2(sin(clock * 1.7), -0.5)
		if ahead == 0 and roll > 0:
			it.gaze = it.gaze.lerp(Vector2.from_angle(TAU * 1.5 * roll), minf(1, roll * 4))
		it.awe = awe if ahead == 0 else 0.0
		it.flat = 0.2 * low
		it.fire = clampf(0.30 + 0.6 * voice + blaze, 0, 1.4) * low * smoothstep(1.2, 0.5, depth) * smoothstep(-0.6, 0.1, depth)
		it.light = seen * smoothstep(2.4, 1.0, depth) * lerpf(1.0, 0.44, smoothstep(0.1, -0.7, depth) * low)
		var scale_ := size.y * NEAR * clampf(aspect / 1.8, 1, 1.12) * pow(0.5, depth - 0.035 * pulse) * (1 + 0.012 * breath * (1 - low))
		var spot := Vector2(size.x / 2, size.y * _brow(depth) - scale_ * it.brow())
		it.place(spot, scale_ * Vector2(wide, 1), 0.10 * gulp if ahead == 0 else 0.0, clock)
		if ahead == 0:
			mouth = spot
		# Nothing shows through a shut mouth.
		var limit := lerpf(0.70, 0.86, low)
		seen = smoothstep(limit, limit - 0.15, it.shut)
