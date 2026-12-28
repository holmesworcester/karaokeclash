extends RefCounted
## How a legionary leaves when his line is over: first a gag, then a flight. A short one stays below the words.

const Pen := preload("res://themes/gaul/pen.gd")
const Cast := preload("res://themes/gaul/cast.gd")
## For each hero: after a good line, a better one and the best.
const PLAN := [["nail", "over", "coin"], ["flag", "balloon", "over"], ["over", "run", "bowl"], ["run", "flag", "whirl"]]
const GAG := 0.32          ## Seconds before he takes off.
const MIDDLE := 70.0       ## Of a legionary, above the ground.

## Where he is during the gag, how he is turned and how far he is pulled out of shape.
static func pose(kind: String, p: float, base: Vector2, home: Vector2) -> Array:
	match kind:
		"nail":  # Three taps, and he is in the ground up to his chin.
			var sunk := (floorf(p * 3) + smoothstep(0.0, 0.5, fposmod(p * 3, 1.0))) / 3 if p < 1 else 1.0
			return [base + Vector2(0, MIDDLE * 0.55 * sunk), 0.0, Vector2(1 + 0.4 * sunk, 1 - 0.62 * sunk)]
		"coin":  # Flat as a pancake, and tossed like one.
			var flat := smoothstep(0.0, 0.25, p)
			return [base + Vector2(0, MIDDLE * 0.7 * flat - 170 * sin(PI * p)), PI * 2 * smoothstep(0.2, 1.0, p), Vector2(1 + 0.7 * flat, 1 - 0.78 * flat)]
		"flag":  # Blown out straight, like washing in a gale.
			var out := smoothstep(0.0, 0.3, p)
			return [base + Vector2(46 * out, -34 * out + 7 * sin(p * 40)), -PI / 2 * out + 0.12 * sin(p * 34), Vector2(1 - 0.15 * out, 1 + 0.35 * out)]
		"balloon":  # Filled with air until he lifts.
			return [base + Vector2(0, -58 * p * p), 0.12 * sin(p * 20), Vector2(1 + 1.0 * p, 1 + 0.6 * p) * (1 + 0.05 * sin(p * 38))]
		"bowl":
			return [base + Vector2(250 * p * p, 22), 11 * p, Vector2(0.86, 0.7)]
		"run":  # Straight up first.
			return [base + Vector2(0, -92 * sin(PI * minf(1.0, p * 1.25))), 0.0, Vector2(1, 1 + 0.25 * sin(PI * p))]
		"whirl":  # Round and round by the crest.
			var turn := 0.3 + TAU * 1.5 * p
			return [base.lerp(home + Vector2(cos(turn) * 190, -128 + sin(turn) * 34), smoothstep(0.0, 0.2, p)), turn + PI / 2, Vector2(0.9, 1.15)]
	return [base, 0.0, Vector2.ONE]

static func lasts(kind: String) -> float:
	return 0.0 if kind == "over" else GAG

## Where the goose has to hold on.
static func held(it: Dictionary, age: float, base: Vector2, home: Vector2):
	return pose("whirl", age / GAG, base, home)[0] if it.kind == "whirl" and age < GAG else null

static func fly(pen: Pen, world: Transform2D, it: Dictionary, age: float, base: Vector2, home: Vector2, wide: float, size: float) -> void:
	var wait := lasts(it.kind)
	var how := {bare = true, wave = age * 26, fear = 1.0, look = Vector2(0.4, 0.4), step = sin(age * 30)}
	if it.kind in ["nail", "bowl"]:
		how.press = 0.8
	if age < wait:
		var now := pose(it.kind, age / wait, base, home)
		if it.kind == "run":
			how.run = age * 40
		_man(pen, world, now, size, true, how)
		return
	var end := pose(it.kind, 1.0, base, home)
	var t := minf(1.0, (age - wait) / (it.life - wait))
	if it.kind == "run" and not it.big:
		how.run = age * 34
		for k in 3:
			pen.puff(world * (base + Vector2(pow(maxf(0, t - 0.08 * k), 1.5) * 900 - 14, MIDDLE - 8)), 26 * world.get_scale().y, fposmod(t * 3 + k * 0.33, 1.0), k, 1)
		_man(pen, world, [base + Vector2(pow(t, 1.5) * 900, -9 * absf(sin(age * 30))), 0.16, Vector2.ONE], size, false, how)
		return
	var goal := Vector2(wide * (0.84 + 0.08 * sin(it.seed * 2.1)), -150 - 12 * cos(it.seed * 3.3))
	var top := Vector2(-0.35 * wide, -640) if it.big else Vector2((end[0].x + goal.x) / 2, -270)
	var path := func(u: float) -> Vector2: return end[0].lerp(top, u).lerp(top.lerp(goal, u), u)
	for k in 9:
		var old := 0.15 + 0.85 * (k + 1) / 10.0
		if old < t:
			pen.puff(world * path.call(old), lerpf(40, 9, old) * world.get_scale().y, clampf((t - old) * 2.6, 0.02, 0.99), k, 1)
	if t >= 1:
		var shine: float = (age - it.life) / 0.5
		pen.star(world * goal, 30 * sin(PI * minf(1, shine)) * world.get_scale().y, shine * 1.5, Color.WHITE, 4, 0.26)
		return
	var near := lerpf(1.0, 0.08, pow(t, 0.9))
	if it.big:  # Past the reader's nose.
		near = 1 + 1.4 * sin(PI * minf(1, t / 0.62)) if t < 0.31 else lerpf(0.08, 2.4, pow((1 - t) / 0.69, 1.5))
	var keeps: float = 1 - t if it.kind in ["balloon", "coin"] else 1 - smoothstep(0.0, 0.3, t)
	var spot: Vector2 = path.call(t)
	if it.kind == "balloon":  # And lets it all out again.
		spot += Vector2(sin(age * 23) * 44, cos(age * 19) * 26) * (1 - t)
	_man(pen, world, [spot, end[1] + (age - wait) * 7, Vector2.ONE.lerp(end[2], keeps) * near], size, true, how)

static func _man(pen: Pen, world: Transform2D, now: Array, size: float, turned: bool, how: Dictionary) -> void:
	var span: Vector2 = now[2] * size
	Cast.soldier(pen, world * Pen.place(now[0], now[1], Vector2(-span.x if turned else span.x, span.y)) * Pen.place(Vector2(0, MIDDLE / size)), how)

## The cohort, in a fan toward the reader and off the page.
static func scatter(pen: Pen, world: Transform2D, spots: Array, t: float) -> void:
	if t <= 0 or t >= 1:
		return
	for k in spots.size():
		var way := Vector2.from_angle(lerpf(-0.45, -2.6, (k + 0.5) / spots.size())) * Vector2(780, 650)
		var large := 0.4 + 1.0 * t
		pen.put("recruit", world * Pen.place(spots[k] + Vector2(0, -50) + way * t + Vector2(0, 420 * t * t), (k % 2 * 2 - 1) * (5.0 + k) * t, Vector2(-large, large)) * Pen.place(Vector2(0, 120)))
