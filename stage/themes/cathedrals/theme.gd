extends "res://core/theme.gd"
## A real cathedral for each singer, dark until they sing. Its nave never ends, and at the end of it stands its own great
## wall of glass, which lights up from the ground to the great rose, a part on each beat of the count.

const Nave := preload("res://themes/cathedrals/nave.gd")
## Whoever sings alone is in Reims.
const HOUSES := [preload("res://themes/cathedrals/houses/reims.gd"), preload("res://themes/cathedrals/houses/wells.gd"), preload("res://themes/cathedrals/houses/amiens.gd"), preload("res://themes/cathedrals/houses/paris.gd")]
const HORIZON := -0.92                ## In a window that runs from -1 to 1: low, so that the nave towers.
const FOCUS := 2.38                   ## How many half heights a thing is tall that is as far away as it is high.
const NIGHT := Color(0.015, 0.012, 0.03)
## Its accent and its pale glass, for each mic: red, gold, green, blue.
const GLASS := [[Color(1.0, 0.58, 0.12), Color(1.0, 0.86, 0.60)], [Color(0.85, 0.12, 0.08), Color(1.0, 0.95, 0.80)],
	[Color(1.0, 0.72, 0.12), Color(0.92, 1.0, 0.72)], [Color(0.92, 0.14, 0.18), Color(1.0, 0.86, 0.52)]]
## How much paler than the mic a sung word is. Gold stays rich, or it would drown among the words still to come.
const PALER := [0.24, 0.0, 0.10, 0.36]

var text := Lyrics.new(face("Grenze"))
var world: Node3D
var naves := {}         ## Lane -> its stone, its end wall, its halo and how it all moves.
var petals := []        ## Handfuls of colored glass that a good line shakes from the rose.
var over: Control
var light: Control
var shadow: ImageTexture
var ember: GradientTexture2D

func _ready() -> void:
	big_face = "Grenze"
	world = flat_world()
	shadow = _soft_plate()
	ember = _soft_ball()
	over = sheet(5, _over)
	light = sheet(6, _light, true)
	words_on_top()
	for px in [60, 80, 92]:
		text.warm(px, int(px * 0.17))

func arranged() -> void:
	for it in naves.values():
		it.stone.queue_free()
	petals.clear()
	var old := naves
	naves = {}
	for i in rects:
		var house = HOUSES[naves.size() % HOUSES.size()]
		var stone := Nave.new(naves.size(), house)
		world.add_child(stone)
		# Whoever stays on the screen glides on from where they were.
		naves[i] = old.get(i, {travel = 35.0 * i + 9.0, far = house.LONG, open = 0.0, sway = 0.0, ripple = 0.0, reach = house.LONG, blaze = 0.0, age = 9.0,
			glint = 0.0, voice = 0.0, hush = 0.0, wing = [0.0, 0.0, 0.0, 0.0], push = [0.0, 0.0, 0.0, 0.0], sung = 9.0, turn = [0.0, 0.0, 0.0, 0.0],
			speed = [0.0, 0.0, 0.0, 0.0], goal = [0, 0, 0, 0], sparks = [Vector4(), Vector4(), Vector4(), Vector4()], next = 0})
		naves[i].stone = stone
		naves[i].far = clampf(naves[i].far, house.NEAR, house.LONG)
		_dress(i, float(naves.size() - 1))
	ease_off(level)

## What stays the same until the windows change.
func _dress(i: int, place: float) -> void:
	var r: Rect2 = rects[i]
	var size: Vector2 = stage.size
	var mid := r.get_center() / size * 2 - Vector2.ONE
	var stone: Nave = naves[i].stone
	stone.put("pane", Vector4(mid.x, -mid.y, r.size.x / size.x, r.size.y / size.y))
	stone.put("slice", Vector2(place, 1) / rects.size())
	var tones := [stage.lanes[i].color, GLASS[i % 4][0], GLASS[i % 4][1]]
	for k in 3:
		var c: Color = (tones[k] as Color).srgb_to_linear()
		stone.put(["own", "other", "pale"][k], Vector3(c.r, c.g, c.b))
	stone.put("low", 0.22)

func _focal(i: int) -> float:
	return FOCUS * minf(1.0, rects[i].size.aspect() / 1.5)

## Where the middle of the rose is, and how many points a metre takes there.
func _rose_spot(i: int) -> Vector3:
	var r: Rect2 = rects[i]
	var metre: float = _focal(i) / (naves[i].far + naves[i].stone.house.DEEP) * r.size.y / 2
	var mid := r.get_center() - Vector2(0, HORIZON * r.size.y / 2 + (naves[i].stone.house.AXIS - naves[i].stone.house.EYE) * metre)
	return Vector3(mid.x, mid.y, metre)

func tick(delta: float) -> void:
	for it in petals:
		it.age += delta / 2.6
	petals = petals.filter(func(it): return it.age < 1)
	for i in rects:
		_move(i, delta)
	over.queue_redraw()
	light.queue_redraw()

func _move(i: int, delta: float) -> void:
	var lane = stage.lanes[i]
	var it: Dictionary = naves[i]
	# One breath to a bar: it leans into the bar line and all but rests before the next.
	var breath := 1.0 + 0.6 * cos(TAU * (stage.bar - 0.10))
	it.travel += delta * (stage.rate * lerpf(2.2, 5.0, lane.heat) * breath + 0.25)
	# The end wall comes up to a singer, and goes back into the dark when nobody sings.
	var goal: float = lerpf(it.stone.house.LONG, it.stone.house.NEAR, [0.0, 0.4, 0.8, 1.0][lane.state])
	it.far = lerpf(it.far, goal, 1 - exp(-delta * (1.1 if goal < it.far else 0.22)))
	var want := [0.0, 0.25, 1.0, 1.0][lane.state] as float
	it.open = lerpf(it.open, want, 1 - exp(-delta * (5.0 if want > it.open else 1.3)))
	it.voice = lerpf(it.voice, lane.voice.get("voice", 0.0), 1 - exp(-delta * 9))
	it.hush = lerpf(it.hush, 0.0 if lane.shown.is_empty() else 0.62, 1 - exp(-delta * 4))
	it.glint *= exp(-delta * 4)
	it.blaze *= exp(-delta * 1.5)
	it.age += delta
	_count(it, lane, delta)
	for k in 4:
		it.sparks[k].z *= exp(-delta * 2.0)
		# Each ring swings past its place and settles, like the hand of a clock.
		var off: float = it.goal[k] * it.stone.house.STEP[k] - it.turn[k]
		it.speed[k] += (off * 60.0 - it.speed[k] * 8.5) * minf(delta, 0.03)
		it.turn[k] += it.speed[k] * minf(delta, 0.03)
	var wide := (it.wing[0] + it.wing[1] + it.wing[2] + it.wing[3]) / 4 as float
	it.sway = lerpf(it.sway, (0.02 + 0.05 * lane.heat) * sin(TAU * stage.bar / 8), 1 - exp(-delta * 3))
	var stone: Nave = it.stone
	stone.thin_out(it.travel, it.far)
	for pair in [["travel", fposmod(it.travel, stone.house.BAY * 48)], ["far", it.far], ["lens", Vector4(_focal(i), rects[i].size.aspect(), HORIZON, 0.010 * sin(stage.clock * 0.13 + i * 2.1))],
			["eye", Vector2(0.9 * sin(stage.clock * 0.11 + i * 1.7), stone.house.EYE + 0.05 * sin(TAU * stage.bar))], ["open", it.open], ["reach", it.reach], ["blaze", it.blaze],
			["shine", wide * (0.20 + 0.75 * it.open) + 1.1 * it.blaze * wide], ["front", it.far + 14 - it.age * 42.0], ["voice", it.voice], ["t", fposmod(stage.clock, 4000.0)],
			["pulse", stage.pulse], ["hush", it.hush], ["spark", it.sparks], ["wing", Vector4(it.wing[0], it.wing[1], it.wing[2], it.wing[3])],
			["turn", Vector4(it.turn[0], it.turn[1], it.turn[2], it.turn[3])], ["glint", it.glint], ["age", it.age], ["spin", it.turn[1]], ["sway", it.sway],
			["ripple", it.ripple * smoothstep(0, 0.35, it.age)], ["metre", _rose_spot(i).z]]:
		stone.put(pair[0], pair[1])

## On each beat of the count a part of the end wall lights up, and a quarter of the nave with it.
func _count(it: Dictionary, lane, delta: float) -> void:
	var goal: float = it.far + 8.0
	if lane.state == Lane.COUNT:
		goal = it.far * (lane.count - 1 + pow(1 - lane.into, 3)) / 4
	elif lane.state == Lane.SING or it.reach < it.far and lane.state == Lane.REST and it.open > 0.05:
		goal = -8.0
	it.reach = lerpf(it.reach, goal, 1 - exp(-delta * 14))
	it.sung = 0.0 if lane.state == Lane.SING else it.sung + delta
	for k in 4:
		var wide: bool = lane.state == Lane.SING or lane.state == Lane.COUNT and 4 - lane.count >= k
		# They come up with weight. They go out one after the other, and never on the light of a good line.
		var stays: bool = it.sung < 2.4 + 0.35 * k and it.wing[k] > 0.5
		var pull := 70.0 if wide else 9.0
		it.push[k] += ((float(wide or stays) - it.wing[k]) * pull - it.push[k] * sqrt(pull) * 1.35) * minf(delta, 0.03)
		it.wing[k] = maxf(0.0, it.wing[k] + it.push[k] * minf(delta, 0.03))

func on_beat(beat: int) -> void:
	if beat % 4 == 0:
		for i in rects:
			if stage.lanes[i].state == Lane.SING:
				_swing(naves[i], [1, -1, -1, 1])

func _swing(it: Dictionary, by: Array) -> void:
	for k in 4:
		it.goal[k] += by[k]

## Light and a twist run from the rose to the eye. The next one waits until the last has gone by.
func _wave(it: Dictionary, bright: float, twist: float) -> void:
	it.blaze = maxf(it.blaze, bright)
	if it.age > 2.4:
		it.age = 0.0
		it.ripple = twist * (-1.0 if it.ripple > 0 else 1.0)

func landed(lane: Lane, mark: Dictionary) -> void:
	var it: Dictionary = naves[lane.index]
	match mark.kind:
		0:
			# A window ahead catches fire, first on one side and then on the other.
			it.next += 1
			var side := 1 if it.next % 2 else -1
			it.sparks[it.next % 4] = Vector4(floorf(it.travel / it.stone.house.BAY) + 4 + it.next % 3, side, 0.5 + 0.25 * mark.grade, 0)
			it.glint = minf(1.0, it.glint + 0.25 * mark.grade)
		1:
			it.voice = minf(1.5, it.voice + 0.6)
		2:
			_wave(it, 0.5, 0.05)
		3:
			_swing(it, [2, -2, -3, 2])
			_wave(it, 0.6 + 0.2 * mark.grade, 0.06 + 0.03 * mark.grade)
			var spot := _rose_spot(lane.index)
			for tone in [lane.color.lerp(Color.WHITE, 0.3), GLASS[lane.index % 4][1]]:
				petals.append({lane = lane.index, at = Vector2(spot.x, spot.y), color = tone, size = spot.z * 9, age = 0.0, turn = randf() * TAU, n = 5 + 3 * mark.grade})

func _box(i: int) -> Rect2:
	var r: Rect2 = rects[i]
	return Rect2(r.position + r.size * Vector2(0.06, 0.035), r.size * Vector2(0.88, 0.535))

func _most(i: int) -> int:
	return int(92 * minf(rects[i].size.y / 540, rects[i].size.x / 960) * (0.95 if rects.size() == 1 else 1.0))

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color(0.96, 0.97, 1.0), lit = lane.color.lerp(Color.WHITE, PALER[i % 4]) if pair.is_empty() else pair[1], rim = NIGHT, edge = 0.19, pop = 0.04, lift = 0.07}
	text.read(canvas, lane, stage, _box(i), _most(i), look, alpha)

static func _soft_ball() -> GradientTexture2D:
	var it := GradientTexture2D.new()
	it.gradient = Gradient.new()
	it.gradient.offsets = PackedFloat32Array([0.0, 0.15, 0.5, 1.0])
	it.gradient.colors = PackedColorArray([Color.WHITE, Color(1, 1, 1, 0.8), Color(1, 1, 1, 0.18), Color(1, 1, 1, 0)])
	it.fill = GradientTexture2D.FILL_RADIAL
	it.fill_from = Vector2(0.5, 0.5)
	it.fill_to = Vector2(1.0, 0.5)
	return it

static func _soft_plate() -> ImageTexture:
	var it := Image.create(64, 64, false, Image.FORMAT_RGBA8)
	for y in 64:
		for x in 64:
			var d := Vector2(absf(x - 31.5), absf(y - 31.5)) / 32
			it.set_pixel(x, y, Color(1, 1, 1, (1 - smoothstep(0.62, 1.0, d.x)) * (1 - smoothstep(0.35, 1.0, d.y))))
	return ImageTexture.create_from_image(it)

func _light(canvas: Control) -> void:
	for it in petals:
		var fade := sin(PI * sqrt(it.age))
		for k in it.n:
			var way := Vector2.from_angle(it.turn + TAU * k / it.n) * (0.6 + 0.4 * sin(k * 2.7)) * Vector2(1, 0.6)
			var at: Vector2 = it.at + way * it.size * (1.35 - pow(1 - it.age, 3)) + Vector2(sin(it.age * 5 + k), it.age * it.age * 3.0) * it.size * 0.35
			if not rects[it.lane].grow(-0.07 * it.size).has_point(at):
				continue
			var spin: float = it.turn + k + it.age * 4
			canvas.draw_set_transform(at, spin * 0.4, Vector2(0.3 + 0.7 * absf(cos(spin)), 1))
			var s: float = it.size * 0.045 * (1 + 0.4 * sin(k * 5.1))
			# Each splinter has a bright and a deep half, like cut glass.
			for side in [-1, 1]:
				canvas.draw_colored_polygon(PackedVector2Array([Vector2(0, -s * 1.5), Vector2(s * side, s * 0.2), Vector2(0, s * 1.5)]), Color(it.color.darkened(0.15 + 0.2 * side), 0.8 * fade))
	canvas.draw_set_transform(Vector2.ZERO)

## A light that one singer's window sends to the next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var side := (b - a).orthogonal() * 0.10
	var go := t * t * (3 - 2 * t)
	var u: float = stage.size.y / 1080
	var glow := func(at: Vector2, r: float, color: Color) -> void:
		canvas.draw_texture_rect(ember, Rect2(at - Vector2(r, r), Vector2(r, r) * 2), false, color)
	for k in 12 if after <= 0 else 0:
		var on := maxf(0, go - k * 0.022)
		glow.call(a.lerp(b, on) + side * sin(PI * on), (54 - 3.4 * k) * u, Color(from.lerp(to, on).lerp(Color.WHITE, 0.5 if k == 0 else 0.0), 0.7 * (1 - k / 12.0)))
	if after > 0:
		glow.call(b, (60 + 260 * after) * u, Color(to, 0.5 * (1 - after)))

func _over(canvas: Control) -> void:
	var u: float = stage.size.y / 1080
	# Lead between the windows, with a thread of each singer's light along it.
	if rects.size() > 1:
		for i in rects:
			var r: Rect2 = rects[i]
			var glow := Color(stage.lanes[i].color, 0.45 + 0.5 * stage.lanes[i].heat)
			canvas.draw_rect(r.grow(-4 * u), glow, false, 2.5 * u)
			canvas.draw_rect(r, NIGHT, false, 7 * u)
	var card := title_card()
	if card > 0:
		var mid: Vector2 = stage.size * Vector2(0.5, 0.33)
		var px := int(150 * u)
		while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.84:
			px = int(px * 0.92)
		canvas.draw_texture_rect(shadow, Rect2(mid - Vector2(stage.size.x * 0.5, px * 1.3), Vector2(stage.size.x, px * 3.4)), false, Color(NIGHT, 0.8 * card))
		text.say(canvas, stage.song.title, mid, px, Color(1, 0.97, 0.88, card), Color(NIGHT, card), int(px * 0.17))
		text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.95), int(58 * u), Color(1, 0.84, 0.5, card), Color(NIGHT, card), int(10 * u))

func ease_off(to: int) -> void:
	super(to)
	for it in naves.values():
		it.stone.get_node("halo").visible = to < 3
