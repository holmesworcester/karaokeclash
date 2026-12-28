extends Control
## One great room of the house. It is painted in units of a 1080th of its height, always as seen from the left
## half of the house. The rooms on the right are its mirror image.

const Lane := preload("res://core/lane.gd")
const Sleeper := preload("res://themes/bedtime/sleeper.gd")
const Lyrics := preload("res://core/lyrics.gd")
const POTS := [["b8232d", "17736f"], ["da9408", "5b2f7c"], ["22803a", "bf441e"], ["2058b4", "ad2e5b"]]   ## Wall and floor.
const THINGS := ["stand", "clock", "curtain", "house", "slippers", "fireplace", "fruit", "bed"]     ## In this order they wake up,
const SPRING := [0.8, 0.5, 0.0, 1.2, 1.1, 0.4, 0.8, 0.35]     ## and so high they jump: what is heavy stays low and lands hard.
const FRUIT := ["pear", "apple", "jug"]
const NEAR := [1.0, 1.0, 0.87, 0.82]      ## How close we stand, by how many lines there are to read.
const SHADOW := Color(0, 0.25, 0, 0.42)
const PANES := [Vector2(-74, -182), Vector2(14, -182), Vector2(-74, -108), Vector2(14, -108)]
const QUIET := ["clock", "horse", "slipper", "snail", "pear", "house"]
const CANDLES := [-190.0, -118.0, 122.0, 194.0]
## Where the snail may be: on which thing, where on it, its turn, in front of the bed or not, and whether it rides along.
const HIDEOUTS := [["fireplace", Vector2(186, -231), 0.0, false, true], ["", Vector2(330, 560), -0.25, false, false], ["bed", Vector2(365, 34), 0.0, true, false], ["stand", Vector2(-60, -204), 0.0, false, true],
	["house", Vector2(88, -256), 0.80, false, true], ["bed", Vector2(-290, 12), 0.0, true, false], ["fireplace", Vector2(150, 62), 0.0, true, false], ["bed", Vector2(40, 38), 0.0, true, false],
	["fireplace", Vector2(-232, -231), 0.0, false, true], ["bed", Vector2(386, -222), 0.0, true, true]]
## Where a star can hang: clear of the curtain, the bars and the other stars. However many are out, they are spread well.
const SKY := [Vector2(249, 300), Vector2(136, 554), Vector2(317, 486), Vector2(136, 404), Vector2(317, 216), Vector2(242, 409), Vector2(218, 503), Vector2(317, 388),
	Vector2(136, 479), Vector2(317, 288), Vector2(255, 234), Vector2(275, 526), Vector2(262, 462), Vector2(302, 436), Vector2(218, 264)]
const HEARTH := 848.0

var stage: Node
var lane: Lane
var sheet: ImageTexture
var cuts: Dictionary
var look := ShaderMaterial.new()
var sleeper := Sleeper.new()
var unit := 1.0
var top := 0.0                   ## How far down the room begins. Above that there is only more wall.
var near := 1.0
var _step := 0.0
var flip := 1.0
var wide := 1920.0
var two := false                 ## A room as wide as the house has a window at either end.
var hour := 0.0
var lamp := 0.0
var fire := 0.5
var awake := 0.0
var dance := 0.0
var fever := 0.0
var woken := 0.0                 ## How many of the things are up.
var words := Rect2()             ## In units.
var reading := 0.0
var stars: Array[Dictionary] = []
var poked := {}                  ## Thing -> when a word last woke it.
var out := [0.0, 0.0, 0.0]       ## How far the fruit has come out on the rug.
var moons := [Vector4(0, 0, 80, 0), Vector4(0, 0, 80, 0)]
var gray := false
var _next := 0
var _next_star := 0
var _click := 0.0
var _since := 99.0               ## Beats since this singer's turn ended.
var page := 0.0                  ## How far a gray page lies over the resting room.
var _numb := 0.0                 ## How far the clock has swollen up.
var _numb_speed := 0.0
var rng := RandomNumberGenerator.new()

func _init(stage_: Node, lane_: Lane, picture: ImageTexture, cuts_: Dictionary, shader: Shader, brushes: Array) -> void:
	stage = stage_
	lane = lane_
	sheet = picture
	cuts = cuts_
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	look.shader = shader
	material = look
	sleeper.room = self
	sleeper.lane = lane
	sleeper.stage = stage
	rng.seed = 7 + lane.index
	var moon: Array = cuts.moon
	for pair in [["ridges", brushes[0]], ["coat", brushes[1]], ["wall", Color(POTS[lane.index][0])], ["boards", Color(POTS[lane.index][1])], ["deep", 0.0 if lane.index == 1 else 1.0],
			["moon_cut", Vector4(moon[0] + moon[4], moon[1] + moon[5], moon[4], moon[5])]]:
		look.set_shader_parameter(pair[0], pair[1])
	new_song()

func new_song() -> void:
	stars.clear()
	_next_star = 0
	for k in 12 if two else 6:
		_hang(-9.0)

func dress(rect: Rect2, mirrored: bool) -> void:
	position = rect.position
	size = rect.size
	flip = -1.0 if mirrored else 1.0
	if two != (size.x > 2.8 * size.y):
		two = not two
		new_song()
	_stand_back()

## We see more of the room from further back. The floor stays where it is.
func _stand_back() -> void:
	unit = size.y / 1080 * near
	top = size.y - 1080 * unit
	wide = size.x / unit

# --- Where things stand.

## How much wider the room is than from close by.
func _spare() -> float:
	return 0.0 if two else wide - 1920

func bed_x() -> float:
	return wide * 0.5 - 330 if two else 720 + 0.22 * _spare()

func lamp_x() -> float:
	return bed_x() - 568 - 0.10 * _spare()

func hearth_x() -> float:
	return bed_x() + 1235 if two else wide - 286 - 0.10 * _spare()

func house_x() -> float:
	return bed_x() + 640 if two else 1276 + 0.45 * _spare()

func foot(thing: String) -> Vector2:
	match thing:
		"stand": return Vector2(lamp_x(), 1010)
		"house": return Vector2(house_x(), 960)
		"fireplace": return Vector2(hearth_x(), HEARTH)
		"bed": return Vector2(bed_x(), 1028)
	return Vector2.ZERO

func feet() -> Vector2:
	return Vector2(bed_x() + 10, 856 + 10 * exp(-fposmod(stage.beat, 1.0) * 8) * sleeper.zest)

## In the window's own coordinates.
func screen(at: Vector2) -> Vector2:
	return Vector2(at.x * unit if flip > 0 else size.x - at.x * unit, top + at.y * unit)

## And back.
func inside(box: Rect2) -> Rect2:
	var it := Rect2((box.position - Vector2(0, top)) / unit, box.size / unit)
	if flip < 0:
		it.position.x = wide - it.end.x
	return it

# --- Time.

func tick(delta: float) -> void:
	_step += (((NEAR[clampi(lane.rows, 0, 3)] if lane.shown else 1.0) - near) * 9 - _step * 6) * delta
	near = clampf(near + _step * delta, 0.7, 1.0)
	_stand_back()
	sleeper.tick(delta)
	var sings: bool = lane.state == Lane.SING
	if sings or lane.count > 0:
		_since = 0.0
	else:
		_since += delta * stage.tempo * 4
	awake = lerpf(awake, 1.0 if sings or lane.count > 0 else 0.5 if lane.state == Lane.READY else 0.0, 1 - exp(-delta * 5))
	# A lamp clicks. It does not fade.
	var on := lane.state != Lane.REST or _since < 2.0
	_click += ((1.0 if on else 0.0) - lamp) * 900 * delta - _click * 34 * delta
	lamp = clampf(lamp + _click * delta, 0, 1.15)
	fire = lerpf(fire, 0.5 + 0.18 * sin(stage.clock * 1.7 + lane.index) + 0.7 * lane.voice.get("voice", 0.0) * awake, 1 - exp(-delta * 8))
	# A word wakes something. After a good line everything dances, also when the singer is in bed already.
	fever = maxf(0.0, fever - delta * 0.30)
	dance = lerpf(dance, clampf((0.12 + 0.03 * minf(lane.streak, 6) if sings else 0.0) + minf(1.0, 1.4 * fever), 0, 1.1), 1 - exp(-delta * 7))
	for k in 3:
		out[k] = lerpf(out[k], 1.0 if up_("fruit") * 3 > k and woken > 0 else 0.0, 1 - exp(-delta * (4.0 - k)))
	_numb_speed += ((1.0 if lane.count > 0 else 0.0) - _numb) * 260 * delta - _numb_speed * 17 * delta
	_numb += _numb_speed * delta
	var turned: bool = lane.state == Lane.REST and not lane.shown and lane.to_go > Lane.NOTICE + 1.5 and fposmod(_since - 20, 32) < 12 and _since > 20
	page = move_toward(page, 1.0 if turned else 0.0, delta * 1.5)
	reading = lerpf(reading, 1.0 if lane.shown else 0.0, 1 - exp(-delta * 4))
	queue_redraw()
	_tell()

func on_beat(_beat: int) -> void:
	if (lane.state == Lane.REST or lane.state == Lane.READY) and fever < 0.1:
		woken = maxf(0.0, ceilf(woken) - 1.0)       # Good night, one after the other.

func _tell() -> void:
	var own: Color = lane.color
	for pair in [["spot", global_position + Vector2(0, top)], ["unit", unit], ["wide", wide], ["flip", flip], ["own", own], ["two", float(two)],
			["lamp_at", Vector2(lamp_x() + 40 * _hop("stand").z, 655 + 0.2 * _hop("stand").y)], ["lean", 0.4 * _hop("stand").z], ["lamp", lamp],
			["fire_at", Vector2(hearth_x(), 868)], ["fire", fire], ["hour", hour], ["awake", awake], ["moon", moons],
			["words", Vector4(words.get_center().x, words.get_center().y, words.size.x / 2, words.size.y / 2)], ["reading", reading]]:
		look.set_shader_parameter(pair[0], pair[1])

## What a sung word does: one thing after another wakes up, and a star comes out.
func landed(mark: Dictionary) -> void:
	match mark.kind:
		0:
			woken = minf(THINGS.size(), woken + 0.6 + 0.2 * mark.grade)
			_poke()
			_sing_star(0.9)
		1, 2:
			_poke()
			_sing_star(1.35)
		3:
			fever = 0.6 + 0.2 * mark.grade
			sleeper.proud = 0.6 + 0.2 * mark.grade
			woken = THINGS.size()

func _poke() -> void:
	var n := maxi(1, mini(ceili(woken), THINGS.size()))
	_next = (_next + 1) % n
	poked[THINGS[_next]] = stage.clock

## How far a thing is awake.
func up_(thing: String) -> float:
	return clampf(woken - THINGS.find(thing), 0, 1)

## How brightly it shines of its own accord. In a room that has gone dark, each light goes out by itself.
func shine(thing: String) -> float:
	return up_(thing) * lerpf(0.85, 0.35, awake)

func _age(thing: String) -> float:
	return stage.clock - poked.get(thing, -9.0)

## How far the beat of a thing is. Half of them are on the beat and half are off it.
func _beat(thing: String) -> float:
	return stage.beat + (0.5 if THINGS.find(thing) % 2 else 0.0)

## How a thing moves now: sideways, up, and how it leans.
func _hop(thing: String) -> Vector3:
	var spring: float = SPRING[maxi(0, THINGS.find(thing))]
	var live := up_(thing) * dance
	var beat := _beat(thing)
	var f := fposmod(beat, 1.0)
	var age := _age(thing)
	var leap := 4 * (age / 0.36) * (1 - age / 0.36) if age < 0.36 else 0.0
	var jolt := exp(-age * 5) * sin(minf(age, 2.0) * 19)
	var side := 1.0 if posmod(floori(beat), 2) else -1.0
	return Vector3(0, -maxf(4 * f * (1 - f) * 74 * live, 62 * leap) * spring, 0.11 * side * live * sin(PI * f) + 0.09 * jolt)

func _on(thing: String, at: Vector2) -> Transform2D:
	var hop := _hop(thing)
	var land := 0.10 * exp(-fposmod(_beat(thing), 1.0) * 8) * dance * up_(thing) + 0.16 * exp(-absf(_age(thing) - 0.40) * 14)
	return Transform2D(hop.z, Vector2(1 + land, 1 - land), 0, at + Vector2(hop.x, hop.y))

## What a word has just woken stands before a pale paper copy of itself for a moment, cut a little larger.
func _halo(thing: String, name_: String, there: Transform2D) -> void:
	var age := _age(thing)
	if age > 0.5:
		return
	var far := 17 * (1 - smoothstep(0.22, 0.5, age)) * smoothstep(0.0, 0.05, age)
	for k in 8:
		put(name_, there.translated(Vector2.from_angle(TAU * k / 8) * far), 1.0, 1.0, 1.0)

# --- Stars.

## One after another they come out, and when the sky is full the oldest makes room.
func _hang(born: float, from := Vector2.INF, large := 1.0) -> void:
	var n := _next_star % (SKY.size() * (2 if two else 1))
	var spot: Vector2 = SKY[n / 2 if two else n] + Vector2.from_angle(rng.randf() * TAU) * 7
	var it := {at = spot, born = born, from = from, large = large * rng.randf_range(0.26, 0.42), turn = rng.randf() * TAU, far = two and n % 2 == 1}
	if n < stars.size():
		stars[n] = it
	else:
		stars.append(it)
	_next_star += 1

func _sing_star(large: float) -> void:
	_hang(stage.clock, sleeper.mouth_at(feet()), large)

func _star(it: Dictionary, flying: bool) -> void:
	var at: Vector2 = it.at
	var moon: Vector4 = moons[1 if it.far else 0]
	var clear := smoothstep(moon.z * 1.0, moon.z * 1.25, at.distance_to(Vector2(moon.x, moon.y))) if moon.w > 0 else 1.0
	if it.far:
		at.x = wide - at.x
	var go: float = (stage.clock - it.born) / 0.75
	if (go < 1.0) != flying:
		return
	var large: float = it.large * (1.0 + 0.8 * exp(-(go - 1) * 5)) * (1 + 0.10 * sin(stage.clock * 2.1 + it.turn * 5))
	var turn: float = it.turn
	if flying:
		var t := 1 - pow(1 - clampf(go, 0, 1), 2.2)
		var mid: Vector2 = (it.from + at) / 2 + Vector2(0, -230)
		at = it.from.lerp(mid, t).lerp(mid.lerp(at, t), t)
		large = lerpf(1.0, it.large * 1.8, t) * smoothstep(0, 0.12, go)
		turn += 5 * t
		clear = 1.0
	put("star", Transform2D(turn, Vector2.ONE * large, 0, at), 1.0, clear, 0.35 * exp(-maxf(0, go - 1) * 4))

# --- Painting.

## A piece of the sheet with its joint at `there`. `shine` is how far it is lit whatever the lamp does.
func put(name_: String, there: Transform2D, shine := 0.0, alpha := 1.0, flash := 0.0) -> void:
	var cut: Array = cuts[name_]
	draw_set_transform_matrix(_world * there)
	draw_texture_rect_region(sheet, Rect2(-cut[4], -cut[5], cut[2], cut[3]), Rect2(cut[0], cut[1], cut[2], cut[3]), Color(shine, 0.125 if gray else 0.0, flash, alpha))

func at_(x: float, y: float, turn := 0.0, large := 1.0) -> Transform2D:
	return Transform2D(turn, Vector2.ONE * large, 0, Vector2(x, y))

## A piece that bends: every row of it is shifted by `shift` of how far down it is, from 0 to 1.
func bend(name_: String, there: Transform2D, shift: Callable, shine := 0.0, rows := 10) -> void:
	var cut: Array = cuts[name_]
	var points := PackedVector2Array()
	var uvs := PackedVector2Array()
	var order := PackedInt32Array()
	for k in rows + 1:
		var t := float(k) / rows
		var off: Vector2 = shift.call(t)
		for s in 2:
			points.append(there * Vector2(cut[2] * s - cut[4] + off.x, cut[3] * t - cut[5] + off.y))
			uvs.append(Vector2(cut[0] + cut[2] * s, cut[1] + cut[3] * t) / sheet.get_size())
		if k < rows:
			order.append_array([2 * k, 2 * k + 1, 2 * k + 2, 2 * k + 1, 2 * k + 3, 2 * k + 2])
	draw_set_transform_matrix(_world)
	RenderingServer.canvas_item_add_triangle_array(get_canvas_item(), order, points, PackedColorArray([Color(shine, 0, 0, 1)]), uvs, PackedInt32Array(), PackedFloat32Array(), sheet.get_rid())

func _shade(x: float, y: float, half: float, tall := 18.0, up := 0.0) -> void:
	draw_set_transform_matrix(_world * Transform2D(0, Vector2(half * (1 - up * 0.004), tall), 0, Vector2(x + 14, y)))
	draw_circle(Vector2.ZERO, 1.0, SHADOW)

var _world := Transform2D.IDENTITY

func _draw() -> void:
	_world = Transform2D(Vector2(unit * flip, 0), Vector2(0, unit), Vector2(0 if flip > 0 else size.x, top))
	draw_set_transform_matrix(_world)
	draw_texture_rect_region(sheet, Rect2(0, -top / unit, wide, 1080 + top / unit), Rect2(0, 0, 8, 8), Color(0, 1, 0, 1))
	for it in stars:
		_star(it, false)
	_window(false)
	if two:
		var here := _world
		_world = here * Transform2D(Vector2(-1, 0), Vector2(0, 1), Vector2(wide, 0))
		_window(true)
		_world = here
		_far_things()
	_hearth()
	_bedside()
	_rug()
	_toy_house()
	_snail(false)
	_fruit()
	_bed()
	_slippers()
	_snail(true)
	for it in stars:
		_star(it, true)
	if page > 0:
		_gray_page()
	draw_set_transform_matrix(Transform2D.IDENTITY)

func _window(other: bool) -> void:
	put("frame", at_(62, 625))
	var beat: float = PI * stage.beat + (1.6 if other else 0.0)
	var live := dance * up_("curtain")
	var gust := 95 * exp(-_age("curtain") * 3) * sin(minf(_age("curtain"), 2.0) * 9)
	var sway := func(t: float) -> Vector2:
		return Vector2((6 * sin(stage.clock * 0.9 + 3 * t) + 60 * live * sin(beat - 2.2 * t) + gust) * t * t + 5 * live * sin(beat), 0)
	bend("curtain", at_(58, 44), sway, shine("curtain"))
	put("swag", Transform2D(0.012 * live * sin(beat), Vector2(1, 1 + 0.05 * live * sin(beat + 1)), 0, Vector2(18, 40)))

func _hearth() -> void:
	var x := hearth_x()
	var there := _on("fireplace", foot("fireplace"))
	var stone := there * Transform2D(0, Vector2(0.94, 0.94), 0, Vector2.ZERO)
	_halo("fireplace", "fireplace", stone)
	put("fireplace", stone, 0.6 * shine("fireplace"))
	var t: float = stage.clock
	var high := 0.55 + 0.55 * fire + 0.5 * exp(-_age("fireplace") * 3)
	for k in 3:
		var lick := 1 + 0.10 * sin(t * (7.1 + k) + k * 2) + 0.07 * sin(t * 13.3 + k)
		var bow := func(d: float) -> Vector2: return Vector2((1 - d) * (1 - d) * (16 * sin(t * (4.3 + k * 0.7) + k * 2 + d * 3) + 8 * sin(t * 9 + k)), 0)
		bend("flame%d" % k, there * Transform2D(0, Vector2(0.86, high * lick * [0.95, 1.0, 1.05][k]), 0, Vector2([-30, 34, 4][k], -16)), bow, 1.0, 6)
	put("logs", there * at_(0, -4), 0.55)
	var shelf := there * Vector2(0, -229)
	for k in 4:
		var foot := shelf + Vector2(CANDLES[k], 0)
		var lit: bool = lane.state == Lane.SING or (lane.count > 0 and lane.count <= 4 - k) or (lane.count == 0 and _since > 0 and _since < 3 + k)
		var fresh: float = exp(-lane.into * 7) if lane.count == 4 - k else 0.0
		put("candle", at_(foot.x, foot.y, there.get_rotation()), 0.75 if lit else 0.0)
		if lit:
			put("drop", Transform2D(0.10 * sin(t * 6 + k * 2), Vector2.ONE * (0.92 + 0.8 * fresh + 0.06 * sin(t * 11 + k * 3)), 0, foot + Vector2(1, -72)), 1.0, 1.0, 0.7 * fresh)
	_alarm(shelf)

## The middle of its face.
func clock_at() -> Vector2:
	return _clock(_on("fireplace", foot("fireplace")) * Vector2(0, -229)) * Vector2(-2, -64)

func clock_size() -> float:
	return 0.84 + 0.44 * _numb

func _ring() -> float:
	return exp(-lane.into * 5) if lane.count > 0 else 0.0

func _clock(shelf: Vector2) -> Transform2D:
	return _on("clock", shelf) * Transform2D(0.10 * _ring() * sin(stage.clock * 70), Vector2.ONE * clock_size(), 0, Vector2(0, -26 * _ring()))

## It rings before a turn, and tells the hour of the song.
func _alarm(shelf: Vector2) -> void:
	var ring := _ring()
	var there := _clock(shelf)
	_halo("clock", "clock", there)
	put("bells", there * at_(5 * ring * sin(stage.clock * 95), -3 * ring), shine("clock"))
	put("clock", there, maxf(shine("clock"), 0.9 * clampf(_numb, 0, 1)))
	if _numb < 0.3:
		_hands(there * at_(-2, -64))

## From eight to half past nine in one song: too slow to be seen moving.
func _hands(middle: Transform2D) -> void:
	var time := 8.0 + 1.5 * hour
	put("hour", middle * at_(0, 0, TAU * time / 12))
	put("minute", middle * at_(0, 0, TAU * time))

func _bedside() -> void:
	var x := lamp_x()
	_shade(x, 1012, 108, 16, -_hop("stand").y)
	var there := _on("stand", foot("stand"))
	var base := there * at_(0, -213)
	_halo("stand", "stand", there)
	_halo("stand", "shade", base)
	put("stand", there, shine("stand"))
	put("lamp", base, 0.25 * lamp)
	put("shade", base, clampf(lamp, 0, 1), 1.0, 0.25 * maxf(0, lamp - 1) + 0.12 * clampf(absf(_click) * 0.04, 0, 1))

func _rug() -> void:
	put("rug", at_(bed_x() + 560, 1032))

## The house they all live in. A window is lit while somebody sings behind it.
func _toy_house() -> void:
	var x := house_x()
	_shade(x, 961, 124, 16, -_hop("house").y)
	var there := _on("house", foot("house")) * Transform2D(0, Vector2(0.96, 0.96), 0, Vector2.ZERO)
	_halo("house", "house", there)
	put("house", there, shine("house"))
	for k in 4:
		if stage.theme.rects.has(k):
			var mine: Lane = stage.lanes[k]
			var spot: Vector2 = PANES[k if flip > 0 else k ^ 1]
			put("pane%d" % k, there * at_(spot.x, spot.y), 1.0, 0.16 + 0.84 * mine.heat, 0.25 * mine.heat * stage.pulse + 0.6 * exp(-_age("house") * 5))

## The fruit has legs, and waits behind the bed.
func _fruit() -> void:
	for k in 3:
		if out[k] > 0.02:
			var f := fposmod(stage.beat + 0.5 * (k % 2), 1.0)
			var air := 4 * f * (1 - f) * (12 + 58 * dance) * smoothstep(0, 0.3, out[k])
			var land := 0.12 * exp(-f * 8) * (0.3 + dance)
			var here := Vector2(lerpf(bed_x() + 350, house_x() + 100 + 140 * k, out[k]), lerpf(1000, 1046 + 14 * (k % 2), out[k]))
			_shade(here.x - 14, here.y + 2, 44 - 0.2 * air, 8)
			var hip := at_(here.x, here.y - 27 - air, 0.17 * sin(PI * stage.beat + k) * (0.4 + dance))
			for side in [-1, 1]:
				put("leg", hip * at_(side * 13 - 3, -4, -side * (0.1 + 0.009 * air)), 0.5)
			_halo("fruit", FRUIT[k], hip)
			put(FRUIT[k], hip * Transform2D(0, Vector2(1 + land, 1 - land), 0, Vector2.ZERO), maxf(0.4, shine("fruit")))

func _bed() -> void:
	var x := bed_x()
	var hop := _hop("bed")
	var give := 0.05 * exp(-fposmod(stage.beat, 1.0) * 8) * sleeper.zest
	var there := Transform2D(hop.z * 0.25, Vector2(1, 1), 0, Vector2(x, 1028 + hop.y))
	draw_set_transform_matrix(_world)
	draw_colored_polygon(PackedVector2Array([Vector2(x - 400, 1003), Vector2(x + 440, 993), Vector2(x + 470, 1028), Vector2(x + 400, 1047), Vector2(x - 410, 1043)]), SHADOW)
	put("bed_back", there, 0.2 * lamp)
	var flat := 1 - smoothstep(0.1, 0.85, sleeper.up)
	put("pillow", there * Transform2D(-0.10 * (1 - flat), Vector2(1, 1 - 0.10 * flat), 0, Vector2(-282, -196)), 0.55 * lamp)
	sleeper.paint(feet(), true)
	# The blanket is kicked down to the foot of the bed, and pulled up again.
	var cover := lerpf(0.34, 1.0, flat) + 0.40 * sleeper.hide
	var stir := 0.0
	if lane.state == Lane.READY or lane.count > 2:
		stir = 0.07 * sin(PI * stage.beat * 2) * (1 + lane.heat)
	stir += 0.05 * sin(stage.clock * 26) * sleeper.hide
	var puff := 1 + 0.045 * sin(stage.clock * 1.7 + lane.index) * flat + stir + 0.35 * sin(PI * flat) + 0.55 * sleeper.hide + give
	put("blanket", there * Transform2D(0.03 * stir, Vector2(cover, puff), 0, Vector2(398, -152)), 0.5 * lamp)
	sleeper.paint(feet(), false)
	put("bed_front", there, 0.35 * lamp)

func _slippers() -> void:
	for k in 2:
		var tap := _hop("slippers")
		var f := fposmod(stage.beat * 0.5 + 0.5 * k, 1.0)
		var up := (0.3 + dance) * up_("slippers") * maxf(0, sin(TAU * f))
		var x := bed_x() - 130 + k * 142
		_shade(x + 40, 1060 + 10 * k, 66, 9, 0)
		var there := at_(x, 1052 + 10 * k + tap.y * 0.8, -0.7 * up + tap.z * 1.5)
		_halo("slippers", "slipper", there)
		put("slipper", there, shine("slippers"))

## What only a room as wide as the house has.
func _far_things() -> void:
	var x := 620.0
	_shade(x, 948, 220, 18)
	var rock := 0.03 * sin(stage.clock * 1.1) + 0.13 * dance * sin(PI * stage.beat)
	put("horse", Transform2D(rock, Vector2(x + rock * 210, 946)))
	x = wide - 610
	_shade(x, 940, 112, 14)
	put("tall_clock", Transform2D(_hop("clock").z * 0.5, Vector2(x, 938 + _hop("clock").y * 0.5)))
	put("bob", at_(x, 938 - 262, 0.20 * sin(PI * stage.beat)))
	_hands(at_(x, 938 - 388))

## A quiet page between two bright ones: one thing alone, in gray, that nods good night.
func _gray_page() -> void:
	var go := page * page * (3 - 2 * page)
	var x := wide * (1 - go) * 1.12
	var bow := 190 * sin(PI * go)
	var edge := PackedVector2Array()
	for k in 13:
		edge.append(Vector2(x - bow * sin(PI * k / 12.0), lerpf(-top / unit, 1080, k / 12.0)))
	for deep in [46.0, 0.0]:
		var shape := PackedVector2Array([Vector2(wide * 1.4, 1080), Vector2(wide * 1.4, -top / unit)])
		for p in edge:
			shape.append(p - Vector2(deep, 0))
		draw_set_transform_matrix(_world)
		draw_colored_polygon(shape, Color(0, 0.25, 0, 0.35) if deep else Color(0, 0.6, 0, 1))
	var name_: String = QUIET[posmod(floori((_since - 20) / 32) + lane.index, QUIET.size())]
	var spot := Vector2(x + wide * 0.5, 800)
	draw_set_transform_matrix(_world * Transform2D(0, Vector2(330, 46), 0, spot + Vector2(20, 4)))
	draw_circle(Vector2.ZERO, 1.0, Color(0, 0.25, 0, 0.30))
	var nod := 0.09 * exp(-pow(fposmod(_since - 20, 32) - 7, 2) * 0.6)
	gray = true
	var cut: Array = cuts[name_]
	var large := clampf(330.0 / cut[3], 1.3, 2.8)
	var here := Transform2D(nod, Vector2.ONE * large, 0, spot - Vector2(large * (cut[2] / 2.0 - cut[4]), 0))
	put(name_, here)
	if name_ == "clock":
		put("bells", here)
		_hands(here * at_(-2, -64))
	gray = false

## Somewhere else after every page.
func _snail(front: bool) -> void:
	var turn := maxi(0, lane.focus) / maxi(1, lane.rows)
	var spot: Array = HIDEOUTS[posmod(turn * 7 + lane.index * 3, HIDEOUTS.size())]
	if spot[3] != front:
		return
	var there := _on(spot[0], foot(spot[0])) if spot[4] else Transform2D(0, foot(spot[0]))
	var crawl: float = 7 * sin(stage.clock * 0.35)
	put("snail", there * Transform2D(spot[2], Vector2(0.62 + 0.03 * sin(stage.clock * 1.4), 0.62), 0, spot[1] + Vector2.from_angle(spot[2]) * crawl), 0.25)
