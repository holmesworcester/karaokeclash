extends "res://core/theme.gd"
## A book of plates about how machines work, with mammoths. All the machines are one: a shaft under the floor joins them.

const Pieces := preload("res://themes/mammoths/pieces.gd")
const Flyer := preload("res://themes/mammoths/flyer.gd")
const Flight := preload("res://themes/mammoths/flight.gd")
const Letters := preload("res://themes/mammoths/letters.gd")
const TYPE := ["MammothParts", 1.06]     ## The lyrics' face, and its size next to Besley's: with ["BesleyBold", 1.0] all is as before.
enum { PRESS, PHONOGRAPH, BOMBE, TREBUCHET }
const PLATES := ["press", "phonograph", "bombe", "trebuchet"]
const FLOOR := [BOMBE, PRESS, PHONOGRAPH, TREBUCHET]     ## Work it out, print it, play it, deliver it.
const STAY := 9.0              ## Seconds at a machine, before a gap without words leads to the next one.
const PATIENCE := 26.0         ## After so long the end of a line will do.
const WALK := 2.4              ## How long the way there is.
const PAPER := Color(0.984, 0.972, 0.940)
const INK := Color(0.10, 0.07, 0.06)
const IDLE := 0.25             ## Turns of the shaft in a second when nobody sings.

static var _inks := {}         ## Color -> the ink that it makes.

var text := Lyrics.new(face(TYPE[0]))
var hand := face("IMFellEnglish")
var easel := CanvasLayer.new()
var plates := {}               ## Lane -> its plates. A wide window has two.
var steps := {}                ## Lane -> [how near we stand to its machines, how fast that changes].
var clouds := {}               ## Lane -> [the rows of its words, how much of each is there].
var alone := -1                ## The lane that has the whole screen, or -1.
var tour := 0.0                ## How far along the floor it stands,
var goal := 0.0                ## where it goes, and
var stay := 0.0                ## for how long.
var late: Array[int] = []      ## Whose new machine waits for the end of a line.
var flight := Flight.new()     ## Who is on the way up, and
var gone: Array[Dictionary] = []       ## who is above the clouds: {color, at} says when they come down.
var last := -1                 ## The window where the latest one came down.
var flyers: Array[Dictionary] = []     ## Mammoths on the way down: {lane, color, x, land, at, body}, places in points.
var spin := 0.0
var rate := IDLE

func _ready() -> void:
	big_face = "BesleyBold"
	if TYPE[0] != big_face:
		face(TYPE[0]).fallbacks = [face(big_face)] as Array[Font]
	var shout := Letters.new(stage)
	stage.crowd.add_child(shout)
	tree_exited.connect(shout.queue_free)
	handoffs = false
	text.gap = 0.13
	easel.layer = 3
	add_child(easel)
	flight.stage = stage
	flight.hand = hand
	flight.veil = _veil
	flight.z_index = 1         # Over all the plates.
	easel.add_child(flight)
	words_on_top()

## Everybody has a machine of their own, and in a wide window a second one works beside it. The trebuchet stands at the
## bottom left, with all of the screen above it, and the codebreaker at the bottom right. Somebody who sings alone has
## all four, on one long floor.
func arranged() -> void:
	var before := {}
	for i in plates:
		before[i] = plates[i].filter(func(it): return it.visible).map(func(it): return it.which)
		for it in plates[i]:
			it.visible = false
	late.clear()
	alone = rects.keys()[0] if rects.size() == 1 else -1
	if alone >= 0:
		for which in FLOOR:
			_plate(alone, which)
		_travel(0.0)
		return
	var order := rects.keys()
	order.sort_custom(func(a, b): return _place(a) < _place(b))
	var left: float = order.map(func(i): return rects[i].position.x).min()
	var thrower: int = order.filter(func(i): return rects[i].position.x < left + 1)[-1]
	var free := [PRESS, PHONOGRAPH]
	for i in order:
		var whole: Rect2 = rects[i]
		var many := 2 if whole.size.x > whole.size.y * 2.6 else 1
		var mine := []
		for n in many:
			mine.append(TREBUCHET if i == thrower and n == 0 else BOMBE if (i == order[-1] and n == many - 1) or free.is_empty() else free.pop_front())
		if before.get(i) and mine[0] not in before[i] and stage.lanes[i].state == Lane.SING:
			mine[0] = before[i][0]         # Nobody's machine changes in the middle of a line.
			late.append(i)
		var part := Vector2(whole.size.x / many, whole.size.y)
		for n in many:
			var it := _plate(i, mine[n])
			var at := whole.position + Vector2(n * part.x, 0)
			it.visible = true
			it.dress(Rect2(at, part), whole, at.x)

func _place(i: int) -> float:
	return rects[i].end.y * 100 + rects[i].end.x

## Along the floor to the next machine, in a gap without words.
func _travel(delta: float) -> void:
	var lane: Lane = stage.lanes[alone]
	stay += delta
	var it: Control = _plate(alone, FLOOR[posmod(int(goal), 4)])
	var free: bool = lane.state != Lane.SING and not it.still and lane.to_go / stage.tempo > WALK + 0.8 and it.since > 1.2
	var over: bool = it.hit >= 0 and it.hits[it.hit].last and it.since > 0.4 and it.since < 0.9
	if goal == tour and ((free and stay > STAY) or (over and stay > PATIENCE)):
		goal = tour + 1
		stay = 0.0
	tour = goal if stay > WALK else goal - 1 + smoothstep(0, WALK, stay) if goal > 0 else 0.0
	var whole: Rect2 = rects[alone]
	for n in FLOOR.size():
		var off := wrapf(n - tour, -2, 2)
		var plate := _plate(alone, FLOOR[n])
		plate.visible = absf(off) < 0.999
		if plate.visible:
			plate.dress(Rect2(whole.position + Vector2(off * whole.size.x, 0), whole.size), whole, n * whole.size.x)

func _plate(i: int, which: int) -> Control:
	for it in plates.get_or_add(i, []):
		if it.which == which:
			return it
	var it: Control = load("res://themes/mammoths/%s.gd" % PLATES[which]).new()
	it.which = which
	it.stage = stage
	it.lane = stage.lanes[i]
	it.hand = hand
	it.type = text
	easel.add_child(it)
	plates[i].append(it)
	return it

func new_song() -> void:
	gone.clear()
	flyers.clear()
	flight.forget()
	for i in plates:
		for it in plates[i]:
			it.forget()

func tick(delta: float) -> void:
	# Whoever sings turns the shaft for everybody, and every word gives it a push.
	var push := 0.0
	var kick := 0.0
	if late.any(func(i): return stage.lanes[i].state != Lane.SING):
		arranged()
	if alone >= 0:
		_travel(delta)
	_float(delta)
	for i in rects:
		var it: Control = plates[i][0]
		push += it.power
		kick += it.power * exp(-it.since * 7.0) + 0.6 * it.glow
	rate = IDLE + 1.05 * sqrt(push) + 0.5 * sqrt(kick)
	spin += delta * rate
	for i in rects:
		_cloud(i, delta)
		_step(i, delta)
		for it in plates[i]:
			if it.visible:
				it.near = steps[i][0]
				it.rows = clouds[i][0]
				it.there = clouds[i][1]
				it.spin = spin
				it.rate = rate
				it.flyers = flyers
				it.chorus = rects.keys().filter(func(k): return k != i).map(func(k): return stage.lanes[k])
				it.tick(delta)
				if it.which == TREBUCHET and it.shot:
					flight.launch(it.shot, it.on_screen(it.shot.at), it.unit, stage.lanes[i].color, it.late)
					it.shot = null
					gone.append({color = stage.lanes[i].color, at = stage.clock + randf_range(5, 8)})
	flight.bar = 1 / stage.tempo
	flight.tick(delta)

## How far a spot on the screen lies behind the words of its window, 0 to 1.
func _veil(spot: Vector2) -> float:
	for i in rects:
		if rects[i].has_point(spot) and clouds.has(i):
			return plates[i][0].behind(spot)
	return 0.0

func landed(lane: Lane, mark: Dictionary) -> void:
	for it in plates[lane.index]:
		if it.visible:
			it.landed(mark)

## Whoever was thrown comes down again, in some window: a new one each time, and one with a clear sky if there is one.
func _float(delta: float) -> void:
	for it in flyers:
		it.body.step(stage.clock - it.at, delta, stage.clock)
	flyers = flyers.filter(func(it): return it.lane in rects and stage.clock - it.at < it.body.life)
	if gone.is_empty() or stage.clock < gone[0].at or flyers.size() >= 3:
		return
	var best := -1
	var most := -INF
	for i in rects:
		var lane: Lane = stage.lanes[i]
		var taken := flyers.filter(func(it): return it.lane == i).size()
		var clear := 1.0 * randf() - 0.35 * lane.shown.size() - lane.heat - 2.0 * taken - 1.2 * float(i == last)
		if clear > most:
			best = i
			most = clear
	last = best
	var there: Array = plates[best].filter(func(it): return it.visible and it.position.x > rects[best].position.x - 1)
	if there.is_empty():
		return
	var it: Control = there.pick_random()
	var x: float = it.position.x + it.sky.pick_random() * it.size.x
	var land: float = it.ridge(x)
	flyers.append({lane = best, color = gone.pop_front().color, x = x, land = land, at = stage.clock, body = Flyer.new(land / stage.size.y)})

## With more to read the view steps back, so that a mammoth in the air is still below the words. Plates in one window
## go together.
func _step(i: int, delta: float) -> void:
	var lane: Lane = stage.lanes[i]
	var want := 1.0
	for it in plates[i]:
		if it.visible:
			want = minf(want, it.steps[clampi(lane.rows, 0, 3) if lane.shown else 0])
	var now: Array = steps.get_or_add(i, [want, 0.0])
	now[1] += ((want - now[0]) * 9 - now[1] * 6) * delta
	now[0] = clampf(now[0] + now[1] * delta, 0.6, 1.0)

## The bare paper behind the words, a row at a time. It flows to where the next words are.
func _cloud(i: int, delta: float) -> void:
	if not clouds.has(i):
		clouds[i] = [PackedVector4Array([Vector4(), Vector4(), Vector4(), Vector4()]), PackedFloat32Array([0, 0, 0, 0])]
	var want := {}
	for it in text.spots.get(i, {}).values():
		if it[2] in stage.lanes[i].shown:
			var middle: Vector2 = it[1] + Vector2(0, it[0].height / 2) - rects[i].position
			want[int(it[2].row) % 4] = Vector4(middle.x, middle.y, it[0].width / 2, it[0].height * 0.36)
	for k in 4:
		if want.has(k):
			var near: float = 1 - exp(-delta * 9) if clouds[i][1][k] > 0.05 else 1.0
			clouds[i][0][k] = clouds[i][0][k].lerp(want[k], near)
		clouds[i][1][k] = move_toward(clouds[i][1][k], reading(i) if want.has(k) else 0.0, delta * 4)

# --- Words.

func _box(i: int) -> Rect2:
	var r: Rect2 = rects[i]
	return Rect2(r.position + r.size * Vector2(0.05, 0.045), r.size * Vector2(0.90, 0.49))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return _box(i).get_center()

## Dark ink, and the mic's color once it is sung. The rim is bare paper.
func _look(i: int, line: Dictionary) -> Dictionary:
	var pair: Array = stage.lanes[i].role_colors(line.role)
	var tone: Color = stage.lanes[i].color if pair.is_empty() else pair[1]
	return {base = INK, lit = deep(tone), rim = PAPER, dot = tone.lerp(PAPER, 0.55), dot_rim = INK, edge = 0.24, pop = 0.05, lift = 0.05}

## A color as an ink: its own hue at full strength, and as dark as it takes to read it on this paper, 5 to 1.
static func deep(c: Color) -> Color:
	if not _inks.has(c):
		# A dark yellow is olive: gold leans to orange, as in raw sienna.
		var hue := c.ok_hsl_h - 0.045 * exp(-pow((c.ok_hsl_h - 0.21) / 0.05, 2))
		for k in 60:
			_inks[c] = Color.from_ok_hsl(hue, 1.0, 0.65 - 0.006 * k)
			if (_light(PAPER) + 0.05) / (_light(_inks[c]) + 0.05) >= 5.0:
				break
	return _inks[c]

static func _light(c: Color) -> float:
	return c.srgb_to_linear().get_luminance()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var r: Rect2 = rects[i]
	text.read(canvas, stage.lanes[i], stage, _box(i), int(minf(r.size.y * 0.128, r.size.x * 0.062) * TYPE[1]), func(line): return _look(i, line), alpha)
