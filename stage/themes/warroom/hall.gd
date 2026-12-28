extends Node3D
## One window's hall: a wall of maps, rows of operators and the chief who conducts them.

const Looks := preload("res://themes/warroom/looks.gd")
const Shapes := preload("res://themes/warroom/shapes.gd")
const PATHS := 48
const RAIL := 0.690   ## How far down the lamps are, as in the shaders.
const FLOCK := 6
const BLOOMS := 18

var made_for := []           ## The window it was built for.
var rect: Rect2
var size: Vector2            ## Of the whole screen.
var wide: float              ## Of the window, in window heights.
var small: bool              ## Not as tall as the screen: fewer people, larger writing.
var rows: Array
var looks := {}
var paths: MultiMesh
var blooms: MultiMesh
var crew: MultiMesh
var board: TextMesh
var time: TextMesh
var routes := {}             ## Word id -> its slots, where its triangles meet and what they were told.
var past := PackedFloat32Array()
var slide := 0.0
var eye := Vector3(0, Looks.EYE, 0)
var lean := 0.0
var joy_age := 99.0          ## Seconds since the paperwork last went up.
var wave := 99.0             ## Seconds since the desks last lit up in a wave.
var reading := 0.0
var sky := 0.125             ## Where the words begin. The triangles meet above.
var now := 0.0               ## How far down the line is that is being sung.
var alert := 0.0
var drawn := 0.0
var key := 0.0
var lit := Vector4.ZERO
var pop := Vector4.ZERO
var pose: Array[float] = [0.1, 0.3, 0.05, 0.05, 0.2, 1.9]  ## Lift, opening and bend of both arms.
var _next := 0
var _next_bloom := 0
var _dice := RandomNumberGenerator.new()

func build(i: int, rect_: Rect2, size_: Vector2, tone: Color, other: Color, seas: Texture2D, font: Font, type: Font) -> void:
	rect = rect_
	size = size_
	wide = rect.size.x / rect.size.y
	small = rect.size.y < size.y * 0.6
	rows = Shapes.FEW if small else Shapes.ROWS
	_dice.seed = 11 + i
	past.resize(Looks.PAST)
	var half := wide / 2 + 0.06
	_stand("wall", Shapes.kept("sheet", [-half, -0.06, half, 1.0]), Looks.WALLS)
	_stand("floor", Shapes.kept("ground", [12.0 * wide]), Looks.FLOOR)
	_stand("desks", Shapes.kept("desks", [wide, rows]), Looks.DESKS)
	_stand("lamps", Shapes.kept("lamps", [font]), Looks.LAMPS)
	board = _write("board", type, Vector2(-wide / 2 + 0.045, 0.728), HORIZONTAL_ALIGNMENT_LEFT)
	time = _write("time", type, Vector2(wide / 2 - 0.045, 0.728), HORIZONTAL_ALIGNMENT_RIGHT)
	crew = _many("crew", Shapes.kept("operator"), Looks.CREW, _seats())
	_people()
	_stand_chief(Shapes.kept("chief"))
	paths = _many("paths", Shapes.kept("path"), Looks.PATHS, PATHS)
	blooms = _many("blooms", Shapes.kept("sheet", [-1, -1, 1, 1]), Looks.BLOOMS, BLOOMS)
	_papers(Shapes.kept("sheet", [-0.5, -0.5, 0.5, 0.5]))
	_flock()
	var sea := Vector4.ZERO
	sea[i] = 1.0
	for pair in [["pane", Vector4(rect.position.x / size.x, rect.position.y / size.y, rect.size.x / size.x, rect.size.y / size.y)],
			["lens", Vector3(Looks.STEP * wide, Looks.STEP, Looks.HORIZON)], ["tone", Vector3(tone.r, tone.g, tone.b)], ["other", Vector3(other.r, other.g, other.b)],
			["which", sea], ["wide", wide], ["seas", seas]]:
		put(pair[0], pair[1])

func _stand(name_: String, mesh: Mesh, code: String) -> void:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	_place(name_, it, code)

func _write(name_: String, font: Font, home: Vector2, way: HorizontalAlignment) -> TextMesh:
	var mesh := TextMesh.new()
	mesh.font = font
	mesh.font_size = 40
	mesh.pixel_size = 0.00115 if small else 0.0008
	mesh.depth = 0
	mesh.horizontal_alignment = way
	_stand(name_, mesh, Looks.BOARD)
	looks[name_].set_shader_parameter("home", home)
	return mesh

## One letter after another, and nothing at all while the papers fly.
func tell(line: String, since: float) -> void:
	if board.text != line:
		board.text = line
	looks.board.set_shader_parameter("told", since * 0.6)
	looks.time.set_shader_parameter("told", 9.0 * signf(joy_age - 3))

func tell_time(line: String) -> void:
	if time.text != line:
		time.text = line

func _many(name_: String, mesh: Mesh, code: String, count: int) -> MultiMesh:
	var it := MultiMeshInstance3D.new()
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.use_custom_data = true
	many.mesh = mesh
	many.instance_count = count
	for n in count:
		many.set_instance_custom_data(n, Color(0, 0, 0, 0))
	it.multimesh = many
	_place(name_, it, code)
	return many

## The shaders decide where things are, so nothing may be left out for being out of sight.
func _place(name_: String, it: GeometryInstance3D, code: String) -> void:
	looks[name_] = Looks.paint(code)
	it.material_override = looks[name_]
	it.custom_aabb = AABB(Vector3(-50, -50, -50), Vector3(100, 100, 100))
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(it)

func put(key_: String, value: Variant) -> void:
	for look in looks.values():
		look.set_shader_parameter(key_, value)

func _seats() -> int:
	var all := 0
	for away in rows:
		all += 2 * Shapes.desks_in(away, wide)
	return all

func _people() -> void:
	var n := 0
	for row in rows.size():
		for side in [-1, 1]:
			for k in Shapes.desks_in(rows[row], wide):
				var x: float = side * (Shapes.AISLE + (k + 0.5) * Shapes.DESK) + _dice.randf_range(-0.12, 0.12)
				var there := Vector3(x, Shapes.floor_y(-rows[row]), Shapes.row_z(rows[row], x) + 1.02)
				if _dice.randf() < 0.12:
					there.y = -20  # Somebody is getting coffee.
				crew.set_instance_transform(n, Transform3D(Basis(Vector3.UP, _dice.randf_range(-0.12, 0.12)).scaled(Vector3.ONE * _dice.randf_range(0.96, 1.05)), there))
				crew.set_instance_custom_data(n, Color(_dice.randf(), _dice.randi_range(0, 3), _dice.randf_range(0.45, 1.25), row))
				n += 1

func _stand_chief(mesh: Mesh) -> void:
	var one := _many("chief", mesh, Looks.CREW, 1)
	one.set_instance_transform(0, Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * 1.12), Vector3(0, 0, -5.6)))
	one.set_instance_custom_data(0, Color(0.4, 1, 1, 0))
	looks.chief.set_shader_parameter("boss", 1.0)

func _papers(mesh: Mesh) -> void:
	var many := _many("papers", mesh, Looks.PAPERS, crew.instance_count * (2 if small else 4))
	for n in many.instance_count:
		var seat := crew.get_instance_transform(n % crew.instance_count).origin
		many.set_instance_transform(n, Transform3D(Basis.IDENTITY, seat + Vector3(_dice.randf_range(-0.3, 0.3), 1.75, -0.2)))
		many.set_instance_custom_data(n, Color(_dice.randf_range(-1.6, 1.6), _dice.randf_range(2.6, 5.6), _dice.randf_range(-1.6, 0.8), _dice.randf()))

## Two squadrons, one on each side, each in single file.
func _flock() -> void:
	var many := _many("flock", Shapes.kept("dart"), Looks.FLOCK, FLOCK)
	for n in FLOCK:
		many.set_instance_custom_data(n, Color(1 if n % 2 else -1, n / 2, 0, 0))

## Where a point of the hall is on the screen.
func spot(world: Vector3) -> Vector2:
	var v := world - eye
	var d := -v.z
	var flat := Vector2(v.x, v.y).rotated(lean)
	return rect.position + rect.size * Vector2(0.5 + flat.x / (Looks.STEP * wide * d), Looks.HORIZON - flat.y / (Looks.STEP * d))

## The same for a point of the wall, in window heights.
func on_wall(p: Vector2) -> Vector2:
	return spot(Vector3(p.x * Looks.HIGH, Looks.EYE + (Looks.HORIZON - p.y) * Looks.HIGH, Looks.WALL))

## The other way: which point of the wall is behind this one.
func behind(point: Vector2) -> Vector2:
	return (point - rect.position) / rect.size.y - Vector2(wide / 2, 0)

## Two triangles leave the sea, one in each corner, climb, and meet on the beat.
func launch(id: int, to: Vector2, from_bar: float, to_bar: float, big: float) -> void:
	var slots := []
	for side in [-1, 1]:
		var start := Vector2(side * (wide / 2 - 0.08 - 0.022 * (_next / 2 % 4)), 0.62)
		slots.append(_path(start, start + Vector2(side * 0.02, -0.44), Vector2(lerpf(start.x, to.x, 0.45), minf(to.y, 0.06) - 0.10), to, big))
	routes[id] = {slots = slots, to = to, when = Color(from_bar, to_bar, 0, 0)}
	_tell(routes[id])

func _path(a: Vector2, b: Vector2, c: Vector2, d: Vector2, big: float) -> int:
	var slot := _next
	_next = (_next + 1) % PATHS
	for old in routes.keys():
		if slot in routes[old].slots:
			routes.erase(old)
	paths.set_instance_transform(slot, Transform3D(Basis(Vector3(a.x, a.y, b.x), Vector3(b.y, c.x, c.y), Vector3(d.x, d.y, big)), Vector3.ZERO))
	return slot

func _tell(route: Dictionary) -> void:
	for slot in route.slots:
		paths.set_instance_custom_data(slot, route.when)

## Caught: the triangles go, and this is where they met.
func catch_(id: int, bar: float):
	if not routes.has(id):
		return null
	if routes[id].when.a == 0:
		routes[id].when.a = maxf(bar, 0.002)
		_tell(routes[id])
	return routes[id].to

func forget() -> void:
	routes.clear()
	for n in PATHS:
		paths.set_instance_custom_data(n, Color(0, 0, 0, 0))

func bloom(p: Vector2, kind: int, r: float, when: float, life := 1.3) -> void:
	blooms.set_instance_transform(_next_bloom, Transform3D(Basis.from_scale(Vector3.ONE * r), Vector3(p.x, p.y, 0)))
	blooms.set_instance_custom_data(_next_bloom, Color(when, life, kind, _dice.randf()))
	_next_bloom = (_next_bloom + 1) % BLOOMS

## A line went well. The papers only go up for the very best, and not every time.
func rejoice(grade: int) -> void:
	wave = 0.0
	if grade == 3 and joy_age > 7.0:
		joy_age = 0.0

## The voice of the last second, a new moment every fortieth of it.
func listen(voice: float, delta: float) -> void:
	slide += delta * 40.0
	while slide >= 1.0:
		slide -= 1.0
		for n in range(Looks.PAST - 1, 0, -1):
			past[n] = past[n - 1]
		past[0] = voice

func ease_off(level: int) -> void:
	crew.visible_instance_count = -1 if level < 3 else crew.instance_count / 2
	blooms.visible_instance_count = -1 if level < 3 else 6
	paths.visible_instance_count = -1 if level < 4 else PATHS / 2

## One frame of the room: the eye drifts, the lamps count, the chief conducts and everybody nods.
func live(stage, lane, delta: float) -> void:
	joy_age += delta
	wave += delta
	reading = lerpf(reading, 0.0 if lane.shown.is_empty() else 1.0, 1 - exp(-delta * 6.0))
	drawn = minf(1.0, drawn + delta * 0.6)
	alert = lerpf(alert, minf(5.0, maxf(alert, lane.streak / 5.0)) if lane.heat > 0.3 else 0.0, 1 - exp(-delta * 2.0))
	var side := sin(stage.bar * PI / 2)
	eye = Vector3(0.14 * sin(stage.clock * 0.23) + 0.05 * side, Looks.EYE + 0.05 * sin(stage.clock * 0.17) - 0.025 * stage.pulse, 0.12 * sin(stage.clock * 0.13) - 0.22 * lane.heat)
	lean = 0.0035 * side
	_count(stage, lane, delta)
	_conduct(stage, lane, delta)
	for pair in [["bar", stage.bar], ["beat", stage.beat], ["clock", stage.clock], ["pulse", stage.pulse], ["heat", lane.heat], ["eye", eye], ["lean", lean],
			["hist", past], ["slide", slide], ["flash", clampf(1.0 - wave * 0.9, 0, 1) + 0.25 * lane.cheer], ["wave", wave], ["reading", reading], ["nod", _nod(stage) * (0.25 + 0.75 * lane.heat)]]:
		put(pair[0], pair[1])
	for pair in [["drawn", drawn], ["alert", alert], ["going", 1.0 if stage.rate > 0 else 0.0]]:
		looks.wall.set_shader_parameter(pair[0], pair[1])
	for name_ in ["crew", "papers", "flock"]:
		looks[name_].set_shader_parameter("joy_age", joy_age)
	looks.floor.set_shader_parameter("lit", lit)
	looks.blooms.set_shader_parameter("now", now)

## Where the words are, so that it stays calm behind them.
func clear(words: Rect2) -> void:
	var mid := behind(words.get_center())
	var reach := words.size / rect.size.y / 2
	sky = mid.y - reach.y
	put("words", Vector4(mid.x, mid.y, reach.x, reach.y))

## The eye follows from line to line, and the flowers make way there.
func follow(y: float, delta: float) -> void:
	now = lerpf(now, y, 1 - exp(-delta * 9.0))

## A nod goes down on the beat, and up a little before the next one.
func _nod(stage) -> float:
	if stage.rate <= 0:
		return 0.0
	var into := fposmod(stage.beat, 1.0)
	return 0.30 * exp(-into * 4.0) * minf(1.0, into * 9.0) - 0.07 * smoothstep(0.75, 1.0, into)

## Four lamps, one on each beat, and then both keys turn.
func _count(stage, lane, delta: float) -> void:
	var n: int = 4 - lane.count
	var since: float = lane.since_entry(stage.bar, stage.rate)
	var going := since >= 0 and since < 0.5
	for k in 4:
		var on := 0.0
		if lane.count > 0 and k <= n:
			on = 1.0 if k == n else 0.62
		elif going:
			on = 1.0 - since * 1.6
		lit[k] = lerpf(lit[k], on, 1 - exp(-delta * (40.0 if on > lit[k] else 9.0)))
		var hit := 0.55 * exp(-lane.into * 7.0) if lane.count > 0 and k == n else (0.35 * exp(-since * 7.0) if going else 0.0)
		if lane.count > 0 and k == n + 1:
			hit = -0.12 * smoothstep(0.6, 1.0, lane.into)  # The next one draws back first.
		pop[k] = hit
	var turn := 0.0
	if lane.count > 0:
		turn = 0.10 * (n + minf(1.0, lane.into * 6.0)) - (0.12 * smoothstep(0.6, 1.0, lane.into) if lane.count == 1 else 0.0)
	elif lane.heat > 0.9:
		turn = 1.0
	key = lerpf(key, turn, 1 - exp(-delta * 22.0))
	for pair in [["lit", lit], ["pop", pop], ["key", key], ["ready", 1.0 if lane.count > 0 or going else (0.35 if lane.state == 1 else 0.0)]]:
		looks.lamps.set_shader_parameter(pair[0], pair[1])

## Coffee at rest. Arms up for the count, one step a beat, and then the song is conducted.
func _conduct(stage, lane, delta: float) -> void:
	var swing := sin(stage.beat * PI)
	var want := [0.12, 0.30 + 0.05 * sin(stage.clock * 0.7), 0.06, 0.10, 0.25, 1.75]
	if lane.state == 0 and fposmod(stage.bar, 6.0) > 4.8:
		want[1] = 0.95   # A sip.
		want[5] = 2.15
	var quick := 7.0
	if joy_age < 1.8:
		want = [2.8, 2.8, 0.42 + 0.14 * swing, 0.42 - 0.14 * swing, 0.2, 0.2]
		quick = 14.0
	elif lane.count > 0:
		var up: float = 1.0 + 0.42 * (4 - lane.count) - 0.35 * exp(-lane.into * 6.0)
		want = [up, up, 0.45, 0.45, 0.9, 0.9]
		quick = 18.0
	elif lane.state == 3:
		var loud: float = 0.35 + 0.65 * past[0]
		var down := exp(-fposmod(stage.beat, 1.0) * 3.5)
		var odd := posmod(floori(stage.beat), 2) == 0
		want = [1.75 - (0.75 if odd else 0.2) * down * loud, 1.75 - (0.2 if odd else 0.75) * down * loud, 0.35 + 0.4 * loud, 0.35 + 0.4 * loud, 0.75, 0.75]
		quick = 16.0
	elif lane.state == 1:
		want = [0.7, 0.7, 0.2, 0.2, 1.5, 1.5]
	for k in 6:
		pose[k] = lerpf(pose[k], want[k], 1 - exp(-delta * quick))
	looks.chief.set_shader_parameter("arms", Vector4(pose[0], pose[1], pose[2], pose[3]))
	looks.chief.set_shader_parameter("bends", Vector4(pose[4], pose[5], 0, 0))
	looks.chief.set_shader_parameter("mug", 1.0 if lane.state == 0 and joy_age > 2.0 else 0.0)
	looks.chief.set_shader_parameter("joy_age", 99.0)
	var hop: float = absf(swing) * (0.22 if joy_age < 1.8 else 0.05 * lane.heat) if stage.rate > 0 else 0.0
	looks.chief.set_shader_parameter("climb", Vector3(0, hop + 0.8 - (RAIL + 0.145 - Looks.HORIZON) * Looks.STEP * 5.6, 0))
