extends "res://core/theme.gd"
## One casino without an end. Every window glides through the same five halls, each from its own door and in its own light.

const Toon := preload("res://core/toon.gd")
const Halls := preload("res://themes/vegas/halls.gd")
const STEP := 6.4          ## Metres in a bar.
const AHEAD := 4           ## Halls that are there at once.
const FAR := 130.0
const SHOW := 7.0          ## Seconds that a wonder stays.
const REST := 9.0          ## And until there can be another, or it would be none.
const DOORS := [0, 2, 3, 1]  ## Where each mic comes in: slots, cards, court, canal.
const CREAM := Color(1, 0.95, 0.86)
const INK := Color(0.07, 0.01, 0.07)

var text := Lyrics.new(face("Righteous"))
var sign_ := Lyrics.new(face("Limelight"))
var world: Node3D
var panes := {}            ## Lane -> its halls, its materials and how it feels.
var over: Control

func _ready() -> void:
	big_face = "Righteous"
	own = 0.50
	text.gap = 0.17
	world = flat_world(0, 12)
	var air: Environment = world.get_meta("air")
	for level in 7:
		air.set_glow_level(level, 1.0 if level in [1, 2] else 0.0)   # Small rings only, they cost least.
	air.glow_intensity = 0.55
	air.glow_bloom = 0.0
	air.glow_hdr_threshold = 0.95
	air.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	over = sheet(5, _over)
	words_on_top()

static func picture(name_: String) -> ImageTexture:
	var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/vegas/%s.webp" % name_))
	it.generate_mipmaps()
	return ImageTexture.create_from_image(it)

static var _pictures := {}
static var _shaders := {}

## A material for one window. Its shader only draws where the stencil has that window's number.
static func _coat(shader: String, i: int) -> ShaderMaterial:
	var key := shader + str(i)
	if not _shaders.has(key):
		var made := Shader.new()
		var code: String = load("res://themes/vegas/%s.gdshader" % shader).code
		made.code = code.replace("compare_equal, 1;", "compare_equal, %d;" % (i + 1)).replace("compare_always, 1;", "compare_always, %d;" % (i + 1))
		_shaders[key] = made
	var it := ShaderMaterial.new()
	it.shader = _shaders[key]
	for name_ in ["scrolls", "rounds", "glass", "street", "clouds", "symbols", "light"]:
		if not _pictures.has(name_):
			_pictures[name_] = picture(name_)
		it.set_shader_parameter(name_, _pictures[name_])
	return it

func ease_off(to: int) -> void:
	super(to)
	_shimmer(to)
	for it in panes.values():
		for part in it.halls[AHEAD - 1]:
			part.visible = to < 3

## Bloom is for one or two large windows. In small ones the halos of the lamps do.
func _shimmer(level: int) -> void:
	(world.get_meta("air") as Environment).glow_enabled = level < 2 and rects.size() < 3

# The windows

func arranged() -> void:
	for i in panes:
		panes[i].node.queue_free()
	var was := panes
	panes = {}
	_shimmer(stage.governor.level)
	for i in rects:
		panes[i] = _pane(i)
		if was.has(i):
			for key in ["dusk", "power", "pay", "wave", "after", "hush", "swirl", "entry", "sing", "show", "wonder", "prize"]:
				panes[i][key] = was[i][key]

func _pane(i: int) -> Dictionary:
	var node := Node3D.new()
	world.add_child(node)
	var solid := _coat("hall", i)
	var glow := _coat("glow", i)
	var gold := _coat("coin", i)
	var mark := _coat("pane", i)
	mark.render_priority = -1
	glow.render_priority = 1
	_mesh(node, QuadMesh.new(), mark)
	var halls := []
	for k in AHEAD:
		var parts := []            # Its lights and its two halves.
		for look in [glow, solid, solid]:
			parts.append(_mesh(node, null, look))
			parts[-1].sorting_offset = 100 * k + 50 * int(parts.size() > 2)   # What is near first: what it hides costs nothing.
		halls.append(parts)
	var coins := MultiMesh.new()
	coins.transform_format = MultiMesh.TRANSFORM_3D
	coins.mesh = Toon.can(1, 1, 0.22, 12)
	coins.mesh.rings = 0
	coins.instance_count = 120
	var flight := MultiMeshInstance3D.new()
	flight.multimesh = coins
	flight.material_override = gold
	flight.custom_aabb = AABB(Vector3.ONE * -500, Vector3.ONE * 1000)
	node.add_child(flight)
	for k in coins.instance_count:
		coins.set_instance_transform(k, Transform3D(Basis.IDENTITY, Vector3(0, -99, 0)))
	var tone: Color = stage.lanes[i].color
	var other := Color.from_hsv(fposmod(tone.h + (0.47 if tone.h > 0.5 or tone.h < 0.05 else -0.22), 1.0), 0.72, 0.85)
	var looks := [solid, glow, gold, mark]
	for look in looks:
		look.set_shader_parameter("tone", Vector3(tone.r, tone.g, tone.b))
		look.set_shader_parameter("other", Vector3(other.r, other.g, other.b))
	solid.set_shader_parameter("shadow", Vector3(1, 0.78, 0.6) if absf(tone.h - 0.12) < 0.05 else Vector3.ONE)
	return {node = node, halls = halls, looks = looks, coins = coins, flight = flight, last = 0.0, next = 0, tone = tone,
		dusk = 0.0, power = 0.3, pay = 0.0, wave = 0.0, after = 0.0, hush = 0.0, glide = 0.0, swirl = i * 2.0, entry = 0.0,
		sing = 0.0, show = -REST, wonder = 0.0, prize = 0}

static func _mesh(on: Node3D, mesh: Mesh, look: Material) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	it.material_override = look
	it.custom_aabb = AABB(Vector3.ONE * -500, Vector3.ONE * 1000)
	on.add_child(it)
	return it

## Metres since the first bar. Each bar is a slow push and a rest.
func _glide() -> float:
	var on := floorf(stage.bar)
	var part: float = stage.bar - on
	return STEP * (on + lerpf(part, smoothstep(0, 1, part), 0.7))

func tick(delta: float) -> void:
	for i in panes:
		_feel(i, delta)
		_aim(i)
	over.queue_redraw()

## How the hall answers its singer.
func _feel(i: int, delta: float) -> void:
	var it: Dictionary = panes[i]
	var lane = stage.lanes[i]
	var evening := clampf(0.15 + 0.6 * lane.heat + 0.04 * minf(lane.streak, 8), 0, 1) if lane.heat > 0.1 else 0.0
	it.dusk = lerpf(it.dusk, evening, 1 - exp(-delta * 0.9))
	var loud: float = clampf(lane.voice.voice, 0, 1) * lane.heat
	it.power = lerpf(it.power, 0.32 + 0.42 * lane.heat + 0.35 * loud, 1 - exp(-delta * 7))
	var note := clampf((lane.voice.pitch - 45) / 30, 0, 1)
	it.sing = lerpf(it.sing, loud * (0.55 + 0.45 * note), 1 - exp(-delta * 9))
	it.show = maxf(-REST, it.show - delta)
	it.wonder = move_toward(it.wonder, 1.0 if it.show > 0 else 0.0, delta * 0.8)
	it.flight.visible = stage.clock < it.last
	it.swirl += delta * (0.12 + 0.8 * it.dusk + 0.9 * it.pay)
	if lane.state == Lane.SING and lane.line.entry and lane.entry_bar != it.entry and stage.rate > 0:
		it.entry = lane.entry_bar   # The doors open: a light runs down the aisle.
		it.wave = 0.5
		it.after = 0.2
	it.pay *= exp(-delta * 2.6)
	it.after *= exp(-delta * 1.1)
	it.hush = lerpf(it.hush, 1.0 if not lane.shown.is_empty() else 0.0, 1 - exp(-delta * 5))
	if it.wave > 0:
		it.wave += delta * (24 + it.wave * 1.1)
		if it.wave > FAR * 1.4:
			it.wave = 0.0
			it.after = 0.0

func _aim(i: int) -> void:
	var it: Dictionary = panes[i]
	var lane = stage.lanes[i]
	var r: Rect2 = rects[i]
	var size: Vector2 = stage.size
	it.glide = _glide() + Halls.LONG * (DOORS[i] + 0.12)
	var on := floori(it.glide / Halls.LONG)
	var past := fposmod(it.glide, Halls.LONG)
	var halls := Halls.all()
	for k in AHEAD:
		var hall: Array = halls[posmod(on + k, halls.size())]
		var parts: Array = it.halls[k]
		parts[0].mesh = hall[0]
		for n in 2:
			var ahead := Halls.LONG * (k + n / 2.0) - past   # Metres to where this half begins.
			parts[n + 1].mesh = hall[1 if ahead < 20 else 2 if ahead < 70 else 3][n]
			parts[n + 1].visible = ahead > -2 - Halls.LONG / 2
		for part in parts:
			part.position.z = past - k * Halls.LONG
	var long := maxf(minf(r.size.y * 0.95, r.size.x * 0.62), minf(r.size.y * 1.25, r.size.x * 0.33))
	var far := Vector2(r.get_center().x, r.position.y + r.size.y * 0.69)
	var sway: float = stage.bar * TAU / 16
	var box := _box(i)
	var values := {
		layer = i, pane = Vector4(r.get_center().x / size.x, r.get_center().y / size.y, r.size.x / size.x / 2, r.size.y / size.y / 2),
		zoom = Vector2(long, long) * 2 / size,
		aim = Vector2(far.x / size.x * 2 - 1, 1 - far.y / size.y * 2),
		eye = Vector3(0.45 * sin(sway + i), 1.9 + 0.05 * sin(sway * 2), 0),
		turn = Vector2(0.05 * sin(sway + 1 + i), 0.008 * sin(sway + 2)),
		curl = Vector2(1.9 * sin(sway * 1.5 + i * 1.7 + 0.8), 2.0) * it.dusk,
		call = clampf((Lane.NOTICE - lane.to_go) * 0.7, 0, 1) if lane.state == Lane.READY and stage.rate > 0 else 0.0, swirl = it.swirl,
		t = stage.clock, dusk = it.dusk, power = it.power, beat = stage.pulse, pay = it.pay, wave = it.wave, after = it.after,
		sing = it.sing, wonder = smoothstep(0, 1, it.wonder), prize = it.prize, tick = stage.beat,
		run = _run(lane), running = 1.0 if lane.count > 0 else 0.0, glide = it.glide, own = own + 0.24 * (1 - it.dusk), hush = it.hush,
		calm = Vector4(0, (box.get_center().y - r.get_center().y) / r.size.y * 2, 0.95, box.size.y / r.size.y),
	}
	for look in it.looks:
		for key in values:
			look.set_shader_parameter(key, values[key])

## Where the light of the count is. Each beat it dashes a leg closer and settles.
func _run(lane) -> float:
	if lane.count == 0:
		return 0.0
	var dash := 1.0 - pow(1.0 - minf(1.0, lane.into * 1.6), 3)
	return 62.0 * pow(0.38, 4 - lane.count + dash)

# Hits

func landed(lane: Lane, mark: Dictionary) -> void:
	if not panes.has(lane.index):
		return
	var it: Dictionary = panes[lane.index]
	match mark.kind:
		0:
			it.pay = minf(1.5, it.pay + 0.45 + 0.22 * mark.grade)
			_throw(it, 3 + 2 * mark.grade)
		1:
			it.pay = minf(1.5, it.pay + 0.3)
			_throw(it, 3)
		2:
			it.pay = 1.5
			_throw(it, 16)
		3:
			it.wave = 0.5
			it.after = 0.25 + 0.2 * mark.grade
			_rain(it, 26 * mark.grade)
			if mark.grade > 1 and it.show <= -REST:
				it.show = SHOW
				it.prize = int(mark.id) % 8

func _coin(it: Dictionary, spot: Vector3, size: float, high: float) -> void:
	it.coins.set_instance_transform(it.next, Transform3D(Basis.from_scale(Vector3(size, high, 1)), spot - Vector3(0, 0, it.glide)))
	it.next = (it.next + 1) % it.coins.instance_count
	it.last = spot.y + 2.2

## Coins jump out of machines on both sides, a little way ahead.
func _throw(it: Dictionary, many: int) -> void:
	for k in many:
		_coin(it, Vector3((3.1 if k % 2 else -3.1) + randf_range(-0.2, 0.2), stage.clock + 0.03 * k, -randf_range(3.6, 8.5)), 0.095, 0.95)

## A great line: they pour from the ceiling, down the whole aisle.
func _rain(it: Dictionary, many: int) -> void:
	for k in many:
		var far := randf_range(3.0, 16.0)
		_coin(it, Vector3(randf_range(-1, 1) * (1.5 + far * 0.4), stage.clock + 0.012 * k, -far), randf_range(0.10, 0.17), randf_range(5.0, 8.0))

# Type and signs

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.06, 0.08), rect.size * Vector2(0.88, 0.58))

func target(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, 0.37)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func _sign_spot(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, 0.82)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		# Sung words are bright and full of color, far from white. Gold is so light that it needs nearly all of its own.
		var sung := Color.from_hsv(tone.h, tone.s * (0.95 if absf(tone.h - 0.12) < 0.05 else 0.70), 1)
		return {base = Color.WHITE, lit = sung, rim = tone.darkened(0.95), edge = 0.26, halo = Color(INK, 0.5), halo_edge = 0.42,
			pop = 0.06, lift = 0.10, dot = CREAM, dot_lit = sung}
	text.read(canvas, lane, stage, _box(i), int(84 * _unit(i)), look, alpha)

## A sign with bulbs that chase around it.
func _board(canvas: Control, spot: Vector2, half: Vector2, tone: Color, unit: float, lit: float, alpha: float) -> void:
	var edge := PackedVector2Array()
	for k in 48:
		var way := Vector2.from_angle(TAU * k / 48)
		edge.append(spot + Vector2(signf(way.x) * pow(absf(way.x), 0.62) * half.x, signf(way.y) * pow(absf(way.y), 0.62) * half.y))
	canvas.draw_colored_polygon(edge, Color(tone.darkened(0.78), 0.92 * alpha))
	edge.append(edge[0])
	canvas.draw_polyline(edge, Color(tone, alpha), 7 * unit, true)
	for k in 24:
		var on: bool = k < lit * 24 if lit < 1 else (k + floori(stage.beat * 2)) % 3 == 0
		var bulb := edge[(k * 2 + 36) % 48]
		canvas.draw_circle(bulb, 7.5 * unit, Color(tone.lerp(CREAM, 0.5), (0.3 if on else 0.0) * alpha))
		canvas.draw_circle(bulb, 4.2 * unit, Color(CREAM if on else tone.darkened(0.4), alpha), true, -1, true)

func _over(canvas: Control) -> void:
	for i in rects:
		_cue(canvas, i)
	_seams(canvas)
	var card := title_card()
	if card > 0:
		_title(canvas, card)

## The number of the count, ringed by bulbs. One more side of the ring is lit on each beat.
func _cue(canvas: Control, i: int) -> void:
	var lane = stage.lanes[i]
	if stage.rate <= 0 or lane.count == 0:
		return
	var unit := _unit(i)
	var spot := _sign_spot(i)
	var hit := exp(-lane.into * 7.0)
	_board(canvas, spot, Vector2(76, 62) * unit * (1 + 0.16 * hit), lane.color, unit * 1.1, (5 - lane.count) / 4.0 * 0.999, 1)
	sign_.say(canvas, str(lane.count), spot, int(86 * unit), CREAM.lerp(lane.color.lightened(0.6), 1 - hit), INK, int(10 * unit), Vector2.ONE * (1 + 0.5 * hit))

## Dark mullions between the windows.
func _seams(canvas: Control) -> void:
	var wide: float = stage.size.y / 1080 * 8
	for r: Rect2 in rects.values():
		if r.position.x > 0:
			canvas.draw_rect(Rect2(r.position.x - wide / 2, r.position.y, wide, r.size.y), INK)
		if r.position.y > 0:
			canvas.draw_rect(Rect2(r.position.x, r.position.y - wide / 2, r.size.x, wide), INK)

func _title(canvas: Control, card: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	var name_: String = stage.song.title.to_upper()
	var tone: Color = panes.values()[0].tone if panes else CREAM
	var px := int(120 * u)
	while px > 30 and sign_.width(name_, px) > stage.size.x * 0.66:
		px = int(px * 0.92)
	var half := Vector2(maxf(sign_.width(name_, px), text.width(stage.song.artist, int(46 * u))) / 2 + 120 * u, px * 0.75 + 62 * u)
	_board(canvas, mid, half, tone, u * 1.7, 1, card)
	sign_.say(canvas, name_, mid - Vector2(0, 30 * u if stage.song.artist else 0.0), px, Color(CREAM, card), Color(INK, card), int(px * 0.1))
	text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.62), int(46 * u), Color(tone.lerp(Color.WHITE, 0.55), card))

## A chip tossed from one singer to the next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var unit: float = stage.size.y / 1080
	var go := t * t * t
	b = _under(b)
	var spot := _under(a).lerp(b, go) - Vector2(0, 120 * unit * sin(PI * go))
	var tone := from.lerp(to, go)
	var r := 40 * unit
	if after > 0:
		canvas.draw_arc(b, r * (1 + 2.6 * after), 0, TAU, 48, Color(to, 1 - after), 8 * unit * (1 - after), true)
		return
	var alpha := 1 - 0.85 * _behind(spot, 40 * unit)
	canvas.draw_set_transform(spot, 0.4, Vector2(1, maxf(0.12, absf(cos(t * 13)))))
	canvas.draw_circle(Vector2.ZERO, r, Color(tone.darkened(0.25), alpha), true, -1, true)
	for k in 8:
		canvas.draw_arc(Vector2.ZERO, r * 0.86, t * 6 + k * PI / 4, t * 6 + k * PI / 4 + 0.36, 5, Color(CREAM, alpha), r * 0.25)
	canvas.draw_circle(Vector2.ZERO, r * 0.66, Color(CREAM, alpha), true, -1, true)
	canvas.draw_circle(Vector2.ZERO, r * 0.58, Color(tone, alpha), true, -1, true)
	canvas.draw_set_transform(Vector2.ZERO)

## How far a point is behind the words of any window, from 0 to 1.
func _behind(spot: Vector2, soft: float) -> float:
	var most := 0.0
	for i in rects:
		var box := _box(i).grow(soft)
		var deep := (box.size / 2 - (spot - box.get_center()).abs()) / soft
		most = maxf(most, clampf(minf(deep.x, deep.y), 0, 1))
	return most

## Below the words of the window that a point is in, beside the sign with the count.
func _under(spot: Vector2) -> Vector2:
	for i in rects:
		if rects[i].has_point(spot):
			return _sign_spot(i) - Vector2(170 * _unit(i), 0)
	return spot
