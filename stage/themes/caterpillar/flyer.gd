extends RefCounted
## What becomes of a caterpillar that has eaten well: a parcel of brown paper, a butterfly as large as
## the window, and an egg. It begins on a beat and bursts open on a bar line.

const Art := preload("res://themes/caterpillar/art.gd")
const BARS := 2.0           ## How long it flies.
const AWAY := 0.5           ## How long it takes to leave.

var page
var on := false
var spot := Vector2()       ## Where the parcel lies.
var start := 0.0            ## Bars: when it curls up,
var burst := 0.0            ## when it comes out,
var leave := 0.0            ## when it goes,
var over := 0.0             ## and when the egg opens.
var _egg := Vector2()
var _open := false
var _flash := -9.0
var _strips: Array[Dictionary] = []

func _init(page_) -> void:
	page = page_

func begin() -> void:
	var bar: float = page.stage.bar
	on = true
	_open = false
	start = bar
	burst = ceilf(bar + 0.62)
	leave = burst + BARS
	over = leave + AWAY
	var head: Dictionary = page.walker.head
	spot = Vector2(clampf(head.at.x if not head.under else page.wide / 2, 0.45, page.wide - 0.45), 0.79)
	_egg = Vector2(clampf(page.wide * 0.30, 0.42, 1.2), page.FLOOR)
	_strips.clear()

func hides() -> bool:
	return page.stage.bar > start + 0.30

func tick(delta: float) -> void:
	if not on:
		return
	var bar: float = page.stage.bar
	if bar < start - 0.1 or bar > over + 0.5:      # Somebody has moved the song.
		on = false
		page.walker.hatch(0.4)
	elif bar < burst:
		_curl(clampf((bar - start) / 0.30, 0, 1), delta)
	elif not _open:
		_open = true
		_tear()
	elif bar >= over:
		on = false
		page.walker.hatch(_egg.x)
		page.spill(_egg + Vector2(0, -0.05), 9, 0.8)

## The body rolls itself up.
func _curl(t: float, delta: float) -> void:
	var walker = page.walker
	var to := Art.ease(t) * (1.0 - exp(-delta * 26.0))
	for k in walker.rings.size():
		var it: Dictionary = walker.rings[k]
		var a: float = k * 0.62 + 1.2 * page.stage.beat
		it.under = it.under and t < 0.2
		it.at = it.at.lerp(spot + Vector2.from_angle(a) * (0.085 - 0.004 * k), to)
		it.out = 0.0
	walker.head.at = walker.head.at.lerp(spot + Vector2(0, -0.04), to)
	walker.head.under = walker.head.under and t < 0.2

func _tear() -> void:
	var rng: RandomNumberGenerator = page.rng
	for n in 5:
		_strips.append({n = n, way = Vector2(-0.95 + 0.475 * n + rng.randf_range(-0.1, 0.1), rng.randf_range(-1.35, -0.75)), spin = rng.randf_range(-7, 7), at = page.stage.clock})
	page.spill(spot, 34, 2.4)

## A word has landed while there is nobody to eat it.
func cheer() -> void:
	_flash = page.stage.clock
	var from := spot if not _open else Vector2(page.wide / 2 + page.rng.randf_range(-0.6, 0.6), page.rng.randf_range(0.62, 0.85))
	page.spill(from, 6, 1.3)

func paint(canvas: Control) -> void:
	if not on:
		return
	var stage = page.stage
	if stage.bar < burst:
		_parcel(canvas)
		return
	for it in _strips:
		var age: float = stage.clock - it.at
		if age < 1.6:
			var at: Vector2 = spot + it.way * age + Vector2(0, 1.5 * age * age)
			Art.put(canvas, "wrap%d" % it.n, Transform2D(it.spin * age, Vector2(1, 0.35 + 0.65 * absf(cos(age * 6 + it.n))) * page.tall * 0.00075, 0, at * page.tall))
	if stage.bar > leave - 0.25:
		page.clear_plate(_egg.x)
		_nest(canvas)
	_wings(canvas)

## Five strips of wrapping paper, laid round it one after the other, and then something moves in there.
func _parcel(canvas: Control) -> void:
	var stage = page.stage
	var t: float = stage.bar - start
	var each := (burst - start - 0.42) / 5.0
	var late := Art.ease((stage.bar - burst + 0.5) / 0.5)
	var shake := 0.10 * late * sin(stage.beat * TAU * 2) + 0.05 * sin(stage.beat * PI)
	var hit: float = exp(-(stage.clock - _flash) * 8.0)
	var size: Vector2 = Vector2(1.0 + 0.10 * hit + 0.05 * late * sin(stage.beat * TAU * 2), 1.0 - 0.08 * hit + 0.10 * late) * page.tall * 0.00080
	var whole := Transform2D(shake, size, 0, (spot + Vector2(0, -0.02 * stage.pulse * late)) * page.tall)
	if t > 0.22:
		Art.put(canvas, "cocoon", whole * Transform2D(0, Vector2.ONE * Art.spring((t - 0.22) / stage.tempo * 1.6), 0, Vector2.ZERO))
	for n in 5:
		var age: float = (t - 0.10 - n * each) / stage.tempo
		if age > 0:
			var land := Art.ease(age / 0.11)
			var order: int = [2, 0, 4, 1, 3][n]
			var shade: float = [1.0, 0.80, 0.72, 0.92, 1.0][n]
			Art.put(canvas, "wrap%d" % order, whole * Transform2D(lerpf(1.2 if n % 2 else -1.2, 0, land), Vector2.ONE * lerpf(1.9, [0.72, 0.95, 1.0, 0.95, 0.72][order], land), 0, Vector2((order - 2) * 92, lerpf(-420, 0, land))), Color(shade, shade, shade * 0.96))
	_peep(canvas, whole, (stage.bar - burst + 0.60) / stage.tempo)

## Somebody looks out of the parcel.
func _peep(canvas: Control, whole: Transform2D, age: float) -> void:
	if age <= 0:
		return
	var up := Art.spring(age * 1.1)
	var shut: float = 1.0 if age > 0.50 and age < 0.60 else 0.0
	Art.put(canvas, "hole1", whole * Transform2D(0.04, Vector2(1.22, 0.66) * up, 0, Vector2(4, -34)), page.INK[page.lane.index])
	for n in 2:
		var eye := Vector2(-50 + 104 * n, -34)
		Art.put(canvas, page.who + "-eye", whole * Transform2D(0, Vector2(0.62, 0.62 * (1.0 - 0.9 * shut)) * up, 0, eye))
		if not shut:
			Art.put(canvas, page.who + "-pupil", whole * Transform2D(0, Vector2.ONE * 0.62 * up, 0, eye + Vector2(12 * sin(page.stage.beat * PI), -5)))

## How far the wings are open. They hang wide, and are only narrow for the blink before each beat.
func _spread(beat: float) -> float:
	var f := fposmod(beat, 1.0)
	if f < 0.64:
		return 1.0 + 0.05 * exp(-f * 8.0) * sin(f * 30.0) - 0.09 * Art.ease(f / 0.64)
	return lerpf(0.91, 0.60, Art.ease((f - 0.64) / 0.17)) if f < 0.81 else lerpf(0.60, 1.0, Art.ease((f - 0.81) / 0.19))

func _wings(canvas: Control) -> void:
	var stage = page.stage
	var beat: float = stage.beat
	var t: float = stage.bar - burst
	var gone := clampf((stage.bar - leave) / AWAY, 0, 1)
	var grow: float = 0.12 + 0.88 * Art.spring(t / stage.tempo * 0.62)
	var mid := Vector2(page.wide / 2, 0.475)
	var at := spot.lerp(mid, Art.ease(t / 0.45)) + Vector2(0.03 * sin(beat * PI / 4), 0.018 * cos(TAU * beat))
	at += Vector2(0.55 * gone * gone, -1.35 * gone * gone)
	var tilt := 0.05 * sin(beat * PI / 4 + 0.6) + 0.45 * gone
	var spread := _spread(beat if gone == 0 else beat * 2.0)
	var size: float = page.tall * 0.00104 * grow * (1.0 - 0.35 * gone)
	var base := Transform2D(tilt, Vector2.ONE * size, 0, at * page.tall)
	var shine: float = 0.80 + 0.20 * spread + 0.12 * exp(-(stage.clock - _flash) * 7.0)
	var tint := Color(shine, shine, shine)
	var who: String = page.who
	var bank := 0.12 * sin(beat * PI / 4)          # It never flies quite straight, so the two sides differ.
	for which in ["hind", "fore"]:
		for side in [-1, 1]:
			var fold: float = (0.16 if which == "fore" else -0.12) * (1.0 - spread) * 2.0
			var joint := Vector2(side * 10, 34 if which == "hind" else -8)
			Art.put(canvas, "%s-%s" % [who, which], base * Transform2D(-fold * side, Vector2(side * spread * (1.0 + side * bank), 1.0 + 0.05 * (1.0 - spread) - 0.4 * side * bank * (1.0 - spread)), 0, joint), tint)
	for k in range(6, -1, -1):
		var fat: float = [0.34, 0.40, 0.42, 0.38, 0.32, 0.26, 0.20][k]
		Art.put(canvas, "%s-ring%d" % [who, k % 6], base * Transform2D(PI / 2, Vector2(0.27, fat), 0, Vector2(4 * sin(beat * PI + k * 0.6), -20 + k * 44)))
	page.walker.face(canvas, base * Vector2(0, -104), tilt, size * 0.52)

## A small leaf and an egg, for the next one.
func _nest(canvas: Control) -> void:
	var stage = page.stage
	var t: float = (stage.bar - leave + 0.25) / stage.tempo
	var fall := minf(1.0, pow(t / 0.36, 2.0))
	var at := Vector2(_egg.x, lerpf(0.50, _egg.y, fall))
	var bounce := 0.06 * exp(-(t - 0.36) * 6.0) * absf(sin((t - 0.36) * 11.0)) if t > 0.36 else 0.0
	var shake := 0.22 * sin(stage.beat * TAU * 2) * Art.ease((stage.bar - over + 0.4) / 0.4)
	Art.put(canvas, page.who + "-sprig", Transform2D(-0.12, Vector2.ONE * page.tall * 0.00080 * Art.spring(t * 2.0), 0, Vector2(_egg.x + 0.02, page.FLOOR - 0.012) * page.tall))
	Art.put(canvas, "egg", Transform2D(shake, Vector2.ONE * page.tall * 0.00078, 0, (at - Vector2(0, 0.03 + bounce)) * page.tall))
