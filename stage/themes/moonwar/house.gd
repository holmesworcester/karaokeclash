extends Node2D
## An old manor with a pigeon tower. Its lamps count the singer in, the shutters fly open and the chimneys smoke with the voice.

const Lane := preload("res://core/lane.gd")
const Unicorn := preload("res://themes/moonwar/unicorn.gd")
const Needle := preload("res://themes/moonwar/needle.gd")
const FOOT := 893.0         ## In points of the picture, as everything here.
## Place and size of each window, the beat of the count that lights it, and whether it has shutters.
const LAMPS := [[303, 160, 34, 52, 0, 0], [224, 428, 48, 36, 0, 0], [84, 536, 32, 42, 0, 0], [172, 534, 46, 44, 0, 0], [286, 534, 32, 38, 0, 0], [492, 550, 28, 40, 0, 0],
	[598, 788, 18, 40, 1, 0], [802, 774, 44, 65, 1, 0], [804, 686, 24, 36, 1, 0], [874, 812, 38, 72, 1, 0],
	[1055, 646, 44, 70, 2, 1], [1158, 650, 44, 72, 2, 1], [1282, 657, 44, 72, 2, 1], [1405, 666, 44, 70, 2, 1],
	[1059, 772, 40, 74, 3, 1], [1180, 772, 38, 72, 3, 1], [1294, 776, 40, 25, 3, 0], [1062, 562, 18, 20, 3, 0], [1409, 586, 17, 22, 3, 0]]
const CHIMNEYS := [Vector2(697, 452), Vector2(927, 380), Vector2(1436, 430)]
const PANE := Rect2(962, 158, 56, 92)
const SHUTTER := Rect2(924, 162, 30, 94)

var art: Dictionary
var lit := [Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO]  ## Springs: one for each beat of the count.
var alight := 0.0           ## The whole front, after a good line.
var voice := 0.0
var clock := 0.0
var dim := Callable()       ## How far a place is from the words, from 0 to 1.
var puffs: Array[Dictionary] = []
var smoke := Node2D.new()
var panes := Node2D.new()
var shutters := Node2D.new()
var glow := Node2D.new()
var _turn := 0

func _init(art_: Dictionary, print_: ShaderMaterial, add: CanvasItemMaterial) -> void:
	art = art_
	var front := Node2D.new()
	front.draw.connect(func():
		# A white line around it, as in a woodcut, keeps the roofs apart from whatever goes by behind.
		for off in [Vector2(-4, 0), Vector2(4, 0), Vector2(0, -4), Vector2(3, -3), Vector2(-3, -3)]:
			front.draw_texture(art.house, off, Color(1, 0, 0, 0.8))
		front.draw_texture(art.house, Vector2.ZERO, Color(0.04, alight * 0.8, 0)))
	for it in [smoke, front, shutters]:
		it.material = print_
	glow.material = add
	smoke.draw.connect(_smoke)
	panes.draw.connect(_panes)
	shutters.draw.connect(_shutters)
	glow.draw.connect(_glow)
	for it in [smoke, front, panes, shutters, glow]:
		add_child(it)

func tick(lane: Lane, delta: float, clock_: float) -> void:
	clock = clock_
	voice = lerpf(voice, lane.voice.get("voice", 0.0) * lane.heat, 1 - exp(-delta * 9))
	alight *= exp(-delta * 1.1)
	for k in 4:
		var on := 0.0
		match lane.state:
			Lane.READY: on = 0.30 if k == 0 else 0.0
			Lane.COUNT: on = 1.0 if k <= 4 - lane.count else 0.0
			Lane.SING: on = 1.0
		# In the evening they go out one after the other.
		lit[k] = Unicorn.spring(lit[k], on, 16.0 if on > 0.5 else 2.2 - 0.4 * k, 0.42 if on > 0.5 else 1.0, delta)
	for it in puffs:
		it.at += Vector2(26 + 14 * sin(clock * 0.5 + it.seed), -it.rush) * delta
		it.rush = lerpf(it.rush, 34.0, 1 - exp(-delta * 1.2))
	puffs = puffs.filter(func(it): return clock - it.born < it.last)
	for it in get_children():
		it.queue_redraw()

func puff(strong: float) -> void:
	_turn += 1
	if puffs.size() < 14:
		puffs.append({at = CHIMNEYS[_turn % 3], born = clock, last = 2.6 + 2.2 * strong, rush = 90 + 170 * strong, big = 0.5 + 0.7 * strong, seed = _turn * 1.7})

func _smoke() -> void:
	for it in puffs:
		var age: float = (clock - it.born) / it.last
		var big: float = it.big * (0.22 + 1.0 * sqrt(age))
		smoke.draw_set_transform(it.at, 0.5 * sin(it.seed) + age * 0.9 * cos(it.seed), Vector2(big, big))
		smoke.draw_texture_rect_region(art.smoke, Rect2(-128, -150, 256, 256), Rect2(256 * (int(it.seed) % 2), 0, 256, 256), Color(0.15 + 0.5 * age, 0.35, 0, minf(1.0, age * 12) * pow(1 - age, 0.7)))
	smoke.draw_set_transform(Vector2.ZERO)

func _level(k: int) -> float:
	return clampf(lit[k].x, 0, 1.2) * (0.80 + 0.25 * voice + 0.4 * alight)

func _panes() -> void:
	for it in LAMPS:
		var on := _level(it[4])
		if on > 0.02:
			var c := Color(1.0, 0.80, 0.42).lerp(Color(1, 0.95, 0.80), clampf(on - 0.7, 0, 1)) * minf(1.05, 0.35 + 0.7 * on)
			c.a = clampf(on * 2.5, 0, 1)
			panes.draw_texture_rect_region(art.yard, Rect2(it[0], it[1], it[2], it[3]), PANE, c.darkened(0.45 * (1 - dim.call(self, Vector2(it[0], it[1])))))

func _shutters() -> void:
	for it in LAMPS:
		if it[5]:
			var angle: float = PI * clampf(lit[it[4]].x, 0, 1.12)
			_leaf(Vector2(it[0] - 1, it[1] - 2), it[2] / 2.0 + 1, it[3] + 4, angle)
			_leaf(Vector2(it[0] + it[2] + 1, it[1] - 2), -it[2] / 2.0 - 1, it[3] + 4, angle)

## One leaf on its hinge. The edge that swings toward us looks taller.
func _leaf(hinge: Vector2, wide: float, high: float, angle: float) -> void:
	var near := sin(minf(angle, PI)) * 0.14 * high
	var x := wide * cos(angle)
	var tint := Color(0.06, 0.25 + 0.5 * sin(minf(angle, PI)), 0)
	var uv := Rect2(SHUTTER.position / art.yard.get_size(), SHUTTER.size / art.yard.get_size())
	shutters.draw_polygon(PackedVector2Array([hinge, hinge + Vector2(x, -near), hinge + Vector2(x, high + near), hinge + Vector2(0, high)]), PackedColorArray([tint, tint, tint, tint]),
		PackedVector2Array([uv.position, uv.position + Vector2(uv.size.x, 0), uv.end, uv.position + Vector2(0, uv.size.y)]), art.yard)

func _glow() -> void:
	for it in LAMPS:
		var on := _level(it[4])
		if on > 0.02:
			var mid := Vector2(it[0] + it[2] / 2.0, it[1] + it[3] / 2.0)
			var r: float = it[3] * (1.15 + 0.9 * alight)
			glow.draw_texture_rect(art.shine, Rect2(mid - Vector2(r, r), Vector2(r, r) * 2), false, Color(1.0, 0.66, 0.30, on * (0.40 + 0.35 * alight) * dim.call(self, mid)))
	# What falls out of the door and the lower windows lies on the grass.
	var spill := _level(3) * (0.16 + 0.22 * alight)
	glow.draw_texture_rect(art.shine, Rect2(560, 820, 1000, 170), false, Color(1.0, 0.72, 0.38, spill))
