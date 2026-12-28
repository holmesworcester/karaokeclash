extends Control
## One singer's window. The chalk horse sleeps in the hill, jumps out of it to sing, and gallops over the downs
## under a great moon. Behind it stands the old story of its color, and who that story sends rides over the sky.

const Lane := preload("res://core/lane.gd")
const Pictures := preload("res://themes/oldmagic/pictures.gd")
const Horse := preload("res://themes/oldmagic/horse.gd")
const Legend := preload("res://themes/oldmagic/legend.gd")
const Hunt := preload("res://themes/oldmagic/hunt.gd")
const Snow := preload("res://themes/oldmagic/snow.gd")
const Thorn := preload("res://themes/oldmagic/thorn.gd")
const FIRE := Color(1.0, 0.80, 0.38)
const APART := 0.4444    ## From stone to stone, in heights of a window. One goes by in a bar.
const STONE := Vector2(320, 240)
const STONES := 0.25     ## Height of a picture of stones, which has room above.
## Where each picture has its mark, from the foot, and how large.
const MARKS := [Vector3(-3, -120, 24), Vector3(-53, -104, 21), Vector3(13, -122, 20), Vector3(4, -92, 30), Vector3(-44, -104, 21), Vector3(0, -112, 30)]
const HUMP := 1.7        ## From one down to the next.
const RIDE := 0.745      ## The ridge, from the top.
const HEADS := [0.86, 0.86, 0.90, 0.72, 0.76, 0.81]   ## How high a rook sits on each kind of stone.
const PERCH := [[-2, -6], [1, 4], [1, -13]]           ## Which stone a rook sits on, and where.
const ROOK := Vector2(120, 88)

var stage: Node
var lane
var ink := Color.WHITE
var unit := 1.0
var tall := 540.0
var up := 0.0            ## How far the horse has risen from the turf.
var big := 0.0           ## How far it has come out of the hill, toward the room.
var run := 0.0           ## How fast the land goes by, 0 to 1.
var way := 0.0           ## How far it has gone, in stones.
var light := 0.0         ## What the voice throws on the hill.
var ring := 0.0          ## A bell note in the sky, 1 and falling.
var moon := 0.0
var stir := 0.0
var _rise := 0.0
var _grow := 1.0
var _leap := -9.0        ## When it jumped, and how high.
var _high := 0.0
var _stomp := -9.0       ## When it came down.
var _blaze := 0.0        ## The marks on the stones burn after a line well sung.
var _counted := 0
var _beat := 0
var _site := 0           ## Where on the way the story stands.
var _called := false     ## It comes by awake, for a singer.
var _drawn := -99        ## The stone that was in the middle when the land was painted.
var _away := 1.0         ## How far the rooks have flown.
var _next_bud := 0
var words := 0.0         ## How far down the words reach, or 0 without any.
var _sky := 0.0          ## The same for the horse, which ducks at once and comes up again slowly.
var _size := 0.0         ## How large it is when it runs, in points of its own.
var _scene := Node2D.new()
var _land := Control.new()
var _marks := Control.new()
var _rooks := Control.new()
var _horse: Horse
var _legend: Legend
var _hunt: Hunt
var _snow: Snow
var _thorn: Thorn
var _dice := RandomNumberGenerator.new()

func _init(stage_: Node, lane_, box: Rect2) -> void:
	stage = stage_
	lane = lane_
	ink = lane.color
	size = box.size
	tall = box.size.y
	unit = minf(tall / 540, size.x / 960 * 1.25)
	clip_contents = true
	mouse_filter = MOUSE_FILTER_IGNORE
	texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_dice.seed = lane.index + 5
	_hunt = Hunt.new(lane, size)
	_legend = Legend.new(lane, tall)
	# Behind the words the horse takes the mic's color, dark enough for white letters.
	_horse = Horse.new(ink.lerp(Color.WHITE, 0.45), ink.lerp(Color.WHITE, 0.93), ink.darkened(maxf(0.0, 1.0 - 0.36 / ink.get_luminance())))
	_thorn = Thorn.new(size, unit, lane.index, ink, Pictures.named("blossom"))
	_snow = Snow.new(size, unit, ink)
	for it in [_scene, _thorn, _snow]:
		add_child(it)
	for it in [_hunt, _land, _horse, _rooks]:
		_scene.add_child(it)
	for it in [_marks, _legend]:
		_land.add_child(it)
	for pair in [[_land, _paint_land], [_marks, _paint_marks], [_rooks, _paint_rooks]]:
		pair[0].mouse_filter = MOUSE_FILTER_IGNORE
		pair[0].draw.connect(pair[1])
	move_to(box.position)
	if lane.state == Lane.SING:
		up = 1.0
		big = 1.0
		run = 1.0
		_grow = 0.4
		_site = -9

func move_to(spot: Vector2) -> void:
	position = spot
	_sky = 0.5 * tall

## Snow or breath, from a place in the scene.
func _puff(kind: int, at: Vector2, go: Vector2, wide: float, pale: float) -> void:
	_snow.send(kind, at, go, wide, ink.lerp(Color.WHITE, pale), stage.clock)

func go_on_from(other: Control) -> void:
	for what in ["up", "big", "run", "way", "light", "moon", "_grow", "_counted", "_site", "_away", "_sky", "_size"]:
		set(what, other.get(what))
	for k in mini(other._thorn.how_many_open(), _thorn.buds.size()):
		_thorn.open(_bud(), stage.clock)

func fresh() -> void:
	_thorn.close()

func ease_off(level: int) -> void:
	_snow.ease_off(level)
	_horse.ease_off(level)

func tick(delta: float) -> void:
	_count()
	_wake(delta)
	_travel(delta)
	_tell(delta)
	_ride(delta)
	_horse.dim(position.y + _sky - 0.02 * tall, position.y + _sky + 0.01 * tall)
	_kick()
	_perch(delta)
	_hunt.tick(stage.rate * delta * run * APART, stage.beat, lane.streak, lane.state == Lane.SING)
	_thorn.breathe(stage.clock, _grow, stir, stage.pulse)
	_snow.tick(stage.clock, way * APART * tall)

func _count() -> void:
	if lane.count == _counted:
		return
	stir = 1.0
	if lane.state == Lane.SING and _counted > 0:
		_jump(0.20)
		_hunt.call_up()
		ring = 1.0
	_counted = lane.count

func _jump(high: float) -> void:
	if _high == 0:  # Not while it is still in the air.
		_leap = stage.clock
		_high = high

## How far through its jump it is. It stays up longer when it goes higher.
func _air() -> float:
	return clampf((stage.clock - _leap) / (0.45 + 1.4 * _high), 0, 1)

## All four hooves come down: the ground shakes and the snow flies.
func _land_again() -> void:
	_stomp = stage.clock
	stir = 1.0
	_throw(210, 7, 1.2 + 2 * _high)
	_throw(690, 7, 1.2 + 2 * _high)
	_high = 0.0

## Snow from under the horse, `x` along its own drawing.
func _throw(x: float, many: int, much: float) -> void:
	for k in many:
		_puff(Snow.SNOW, _horse.transform * Vector2(x + _dice.randf_range(-50, 50), 492), Vector2(_dice.randf_range(-0.75, 0.1), _dice.randf_range(-0.55, -0.1)) * tall * much,
			_dice.randf_range(0.018, 0.05) * tall * much, 0.85)

## Each stride throws up snow behind it, and its breath hangs in the cold. Asleep it breathes too, but slowly.
func _kick() -> void:
	var beat := floori(stage.beat if stage.rate > 0 else stage.clock * 1.2)
	if beat == _beat:
		return
	_beat = beat
	var riding := run > 0.6 and big > 0.6
	if riding and _high == 0:
		_throw(210, 3, 0.7)
	if riding or beat % 3 == 0:
		var mouth := _horse.mouth()
		var out := _horse.transform.get_scale().x * 340
		for k in 4:
			_puff(Snow.BREATH, mouth, Vector2(_dice.randf_range(-0.15, 0.45) - 0.55 * run, _dice.randf_range(-0.35, -0.05)) * out, _dice.randf_range(0.07, 0.13) * out, 0.7)

func _wake(delta: float) -> void:
	var goal := 0.0
	match lane.state:
		Lane.READY: goal = 0.05 + 0.07 * stage.pulse
		Lane.COUNT: goal = [0.0, 0.72, 0.5, 0.32, 0.18][lane.count] + 0.1 * stage.pulse
		Lane.SING: goal = 1.0
	if lane.state != Lane.SING and run > 0.5 and lane.to_go < 1.5:
		goal = 1.0
	_rise += ((goal - up) * 130.0 - _rise * 15.0) * minf(delta, 0.03)
	up = clampf(up + _rise * minf(delta, 0.03), 0.0, 1.2)
	var out := 1.0 if goal == 1.0 else 0.0
	big = lerpf(big, out, 1.0 - exp(-delta * (5.5 if out > big else 2.2)))
	if _high > 0 and _air() >= 1.0:
		_land_again()
	var voice := _voice()
	light = lerpf(light, lane.heat * (0.45 + 0.75 * voice) + 0.4 * lane.cheer, 1.0 - exp(-delta * 10.0))
	moon = lerpf(moon, lane.heat, 1.0 - exp(-delta * 1.6))
	ring = maxf(0.0, ring - delta * 0.75)
	stir *= exp(-delta * 2.5)
	_blaze *= exp(-delta * 0.9)
	# The thorn draws back for words, further for a singer, and furthest for a voice.
	var want := 0.98 + 0.03 * sin(stage.clock * 0.6)
	if not lane.shown.is_empty() or lane.state != Lane.REST:
		want = 0.44 - 0.06 * lane.heat - 0.04 * voice
	_grow = lerpf(_grow, want, 1.0 - exp(-delta * (2.6 if want < _grow else 0.7)))

func _voice() -> float:
	return clampf(lane.voice.get("voice", 0.0), 0, 1)

func _going() -> bool:
	return stage.rate > 0 and (lane.state == Lane.SING or (run > 0.5 and lane.to_go < 1.5))

## The land keeps time: a stone goes by the horse on every bar line. At rest it settles between two.
func _travel(delta: float) -> void:
	var go := _going()
	run = move_toward(run, 1.0 if go else 0.0, delta * (2.2 if go else 1.1))
	if run > 0 and stage.rate > 0:
		way += stage.rate * delta * run
	if go:
		way += wrapf(stage.bar + 0.5 - way, -0.5, 0.5) * (1.0 - exp(-delta * 2.5)) * run
	else:
		way = lerpf(way, ceilf(way - 0.08), 1.0 - exp(-delta * 2.2 * (1.0 - run)))
	_land.position = Vector2(size.x / 2 - way * APART * tall, 0.012 * tall * exp(-9.0 * (stage.clock - _stomp)))
	_marks.modulate.a = _blaze * (0.8 + 0.2 * stage.pulse)
	if roundi(way) != _drawn:
		_drawn = roundi(way)
		_land.queue_redraw()
		_marks.queue_redraw()

## How many stones there are from the middle to the edge.
func _reach() -> float:
	return size.x / tall / APART / 2

## The story sleeps in the middle while nobody sings, and wakes with the count. Then the horse leaves it behind.
func _tell(delta: float) -> void:
	var rest := not _going() and run < 0.5
	var home := ceili(way - 0.08)
	var there := _site == home if rest else absf(_site - way) < _reach() + 1.3
	_legend.modulate.a = move_toward(_legend.modulate.a, float(there), delta * (3.0 if rest else 9.0))
	_legend.visible = _legend.modulate.a > 0
	if not _legend.visible and (rest or _called):
		_site = home if rest else ceili(way + _reach() + 1.0)
		_drawn = -99
	if rest:
		_called = false
	_legend.position = Vector2(_site * APART, _ridge(_site * APART) + 0.02) * tall
	_legend.tick(5.0 - lane.count if lane.count > 0 else Legend.AWAKE if not rest else 0.0, delta, stage.clock, _voice() * lane.heat)

func hit(mark: Dictionary, from: Vector2) -> void:
	match mark.kind:
		0:
			_send(from)
			_throw(_dice.randf_range(210, 690), 2 + mark.grade, 0.9)
		1:
			ring = maxf(ring, 0.8)
		2:
			_jump(0.16)
		3:
			ring = 1.0
			stir = 1.0
			_blaze = 1.0
			_called = true
			_jump(0.14 + 0.05 * mark.grade)
			for k in 3 + 2 * mark.grade:
				_send(from + Vector2(_dice.randf_range(-0.3, 0.3) * size.x, 0))

## The next bud to open. They open here and there, not in a row.
func _bud() -> int:
	_next_bud = (_next_bud + 37) % _thorn.buds.size()
	return _next_bud

## A spark from a word opens a flower on the thorn, as at Glastonbury in midwinter.
func _send(from: Vector2) -> void:
	if _thorn.buds.is_empty():
		return
	var bud := _bud()
	_thorn.open(bud, stage.clock + 0.5)
	for k in 5:
		_snow.send(Snow.SPARK, from, _thorn.buds[bud].at - from, (13 - 2 * k) * unit, FIRE.lerp(Color.WHITE, 0.6), stage.clock + 0.03 * k)

## The turf under the horse: one hump after another.
func _turf() -> float:
	var x := fposmod(way * APART * 1.45, HUMP) - HUMP / 2
	return 0.040 * (x * x / (HUMP * HUMP / 4))

## How high the ridge is, `s` heights of a window along the way.
func _ridge(s: float) -> float:
	return RIDE + 0.013 * sin(s * 2.1) + 0.006 * sin(s * 4.7 + 1.0)

## It keeps between the lowest line and the ground, so that all of it is seen, and grows into a sky without words.
func _ride(delta: float) -> void:
	_sky = lerpf(_sky, words, 1.0 - exp(-delta * 14.0)) if words > _sky else move_toward(_sky, words, delta * tall * (0.08 if words > 0 else 0.6))
	var foot := minf((0.95 + 0.3 * _turf()) * tall, stage.size.y - position.y)
	var free := foot - _sky - 0.012 * tall
	var most: float = 0.55 + 0.10 * clampf(lane.streak / 16.0, 0, 1) * lane.heat
	var want := minf(most * tall / 340, free * lerpf(1.1, 0.72, clampf(free / tall / 0.4, 0, 1)) / Horse.TALL)
	_size = lerpf(_size, want, 1.0 - exp(-delta * 14.0))
	_horse.reach(smoothstep(0.50, 0.40, _size * 340 / tall))
	var air := _air()
	var high := minf(_high * tall, maxf(0.0, free - Horse.TALL * _size) / 1.12)
	var nap := tall * 0.26 / 340
	var one := lerpf(lerpf(nap, minf(nap, _size), minf(up, 1.0)), _size, big)
	var mid := Vector2(size.x / 2, lerpf(tall * (0.885 + 0.7 * _turf()), foot - Horse.SOLE * one - high * sin(PI * air), big))
	mid.x += 0.05 * tall * big * sin(stage.bar * PI / 2)
	# Its nose goes up first, then its hooves reach for the ground.
	var turn := -1.3 * high / tall * cos(PI * air) * sin(PI * minf(1.0, 6 * minf(air, 1 - air)) / 2)
	var stride: float = (stage.beat if stage.rate > 0 else stage.clock * 0.2) + lane.index * 0.3
	_horse.ride(Transform2D(turn, Vector2(one, one), 0, mid), up, stride, clampf(_voice() * 1.3, 0, 1) * lane.heat)

func _kind(n: int) -> int:
	return [0, 1, 3, 2, 1, 5, 4, 1][posmod(n + lane.index * 3, 8)]

## Where the foot of a stone is, or nothing if the story stands there.
func _foot(n: int) -> Vector2:
	var s := (n + 0.5) * APART
	return Vector2(s, _ridge(s) + 0.016) * tall if absf(n + 0.5 - _site) > 1.2 else Vector2.INF

func _stones() -> Array:
	return range(floori(_drawn - _reach() - 1), ceili(_drawn + _reach() + 1)).filter(func(n): return _foot(n) != Vector2.INF)

func _paint_land() -> void:
	var one := STONES * tall / STONE.y
	for n in _stones():
		_land.draw_texture_rect_region(Pictures.named("stones"), Rect2(_foot(n) - Vector2(STONE.x / 2, STONE.y) * one, STONE * one), Pictures.cell(_kind(n), 6, STONE), ink.lerp(Color.WHITE, 0.42))

## A cup with two rings, as cut in the rocks of the north.
func _paint_marks() -> void:
	var one := STONES * tall / STONE.y
	for n in _stones():
		var mark: Vector3 = MARKS[_kind(n)] * one
		var at := _foot(n) + Vector2(mark.x, mark.y)
		_marks.draw_texture_rect(Pictures.glow(), Rect2(at - Vector2.ONE * mark.z * 4, Vector2.ONE * mark.z * 8), false, Color(FIRE, 0.4))
		_marks.draw_circle(at, mark.z * 0.2, FIRE.lightened(0.5), true, -1, true)
		for r in [0.55, 1.0]:
			_marks.draw_arc(at, mark.z * r, 0.5, TAU - 0.1, 32, FIRE.lightened(0.5), mark.z * 0.2, true)

## The rooks sit on the stones until something moves.
func _perch(delta: float) -> void:
	var before := _away
	if lane.count > 0 or run > 0.3:
		_away = move_toward(_away, 1.0, delta * 0.8)
	elif _legend.modulate.a == 1.0 and lane.to_go > 1.5:
		_away = move_toward(_away, 0.0, delta * 0.45)
	_rooks.visible = _away < 1.0
	if _away != before or (_away == 0 and stage.rate > 0):
		_rooks.queue_redraw()

func _paint_rooks() -> void:
	for k in PERCH.size():
		var n: int = roundi(way) + PERCH[k][0]
		var foot := _foot(n)
		if foot == Vector2.INF:
			continue
		var side := -1 if k % 2 else 1
		var go := _away * _away * 0.6 + _away * 0.4
		var at := _land.position + foot + Vector2(PERCH[k][1] * unit, -STONES * HEADS[_kind(n)] * tall)
		at += Vector2(side * go * size.x * 0.75, (-0.35 - 0.2 * k) * go * tall * 0.75 - 12 * unit * sin(PI * _away))
		var frame := 0
		if _away > 0.01:
			frame = 1 + posmod(floori((stage.clock * 3.4 + k * 0.37) * 7), 7)
		else:
			at.y -= 2.5 * unit * maxf(0.0, sin(TAU * (stage.beat * 0.5 + k * 0.37)))
		var wide := ROOK * 0.55 * unit
		_rooks.draw_set_transform(at, 0, Vector2(side, 1))
		_rooks.draw_texture_rect_region(Pictures.named("rooks"), Rect2(-wide.x * 0.45, -wide.y * (0.60 if frame == 0 else 0.5), wide.x, wide.y), Pictures.cell(frame, 8, ROOK), ink.lerp(Color.WHITE, 0.4))
	_rooks.draw_set_transform(Vector2.ZERO)
