extends Node3D
## One singer's corner of the church. A row of faces sleeps under a carved ledge. When a turn comes, the
## large one shoves against the wall once a beat, breaks out of it and sings, and a good run makes more and
## more faces come through the stone. Heights are counted from the top of the window, which is 1 high.

const Carving := preload("res://themes/grotesque/carving.gd")
const Paint := preload("res://themes/grotesque/paint.gd")
const Head := preload("res://themes/grotesque/head.gd")
const LEADS := ["beast", "fool", "leafman", "horned"]
const REACH := [[0.665, 0.76], [0.640, 0.70], [0.665, 0.76], [0.680, 0.80]]   ## Where each has his mouth in full view: his height and his size.
const CHOIR := [["monk", "pig", "owl", "wildman"], ["fox", "monk", "ram", "pig"], ["wildman", "ram", "monk", "fox"], ["owl", "fox", "pig", "monk"]]
const MOB := ["fox", "wildman", "monk", "pig", "ram", "owl", "monk", "fox"]
const BRIGHT := [1.0, 1.0, 2.4, 1.0]   ## Dark green oak needs more light from the window than the rest.
const SKY := Vector3(-0.36, 0.82, 0.51)
const SLEEP := {wake = 0.0, left = 0.0, right = 0.0, mouth = 0.0, nod = 0.24, yaw = 0.0, tilt = 0.0, gaze = Vector2.ZERO, brow = -0.3, pull = 0.0, breeze = 0.0, glow = 0.0, pop = 0.0}

var lane
var skin: ShaderMaterial
var wall: ShaderMaterial
var flame: ShaderMaterial
var streams: Array[ShaderMaterial] = []
var lead: Head
var choir: Array[Head] = []
var mob: Array[Head] = []
var spouts: Array[Head] = []
var candles: Array[MeshInstance3D] = []
var flames: Array[MeshInstance3D] = []
var shelf: Array[MeshInstance3D] = []
var rubble: Array[MeshInstance3D] = []
var stones: Array[MeshInstance3D] = []   ## The corbel stones that the choir sleeps on.
var walker: MeshInstance3D       ## The candle that somebody carries past.
var walker_flame: MeshInstance3D
var carved: Array[MeshInstance3D] = []   ## All that throws shadows on itself.

var wide := 1.78
var strip := false
var ledge := 0.575
var aside := 0.0                 ## Which way the lead looks when he has a side of the window.
var asleep := [Vector2.ZERO, 0.3]   ## His place and size in the wall, and when he is out of it.
var awake := [Vector2.ZERO, 0.8]
var row: Array[Vector2] = []     ## The same for the choir.
var spread: Array[Vector2] = []
var burn := Vector4.ZERO
var out := 0.0                   ## How far the lead has come out of the wall: 0 to 1, and a little over.
var _out_speed := 0.0
var lines: Array[Rect2] = []     ## Where the words are, counted like everything here.
var rows := PackedVector4Array([Vector4(), Vector4(), Vector4(), Vector4()])   ## The clouds behind them.
var veil := Vector4.ZERO
var shake := 0.0
var joy := 0.0                   ## The whole church sings along.
var hop := 0.0                   ## A hit goes through the lead.
var big := 0.3                   ## The size of the lead between two hits.
var news: Array = []             ## Where stone has just broken, and how hard.
var key_at := Vector3(0, 0.8, 0.42)
var _counted := 0
var _pops := PackedFloat32Array()
var _heard: Array[float] = []    ## The voice a moment ago, for the choir.
var _turn := -1

func _init(lane_, wide_: float, right: bool, fine: bool) -> void:
	lane = lane_
	wide = wide_
	strip = wide > 2.6
	var oak: bool = lane.index % 2 == 0
	var grain := Carving.grain("oak" if oak else "stone")
	skin = Carving.skin()
	wall = Paint.look(Paint.WALL)
	wall.render_priority = 10   # Drawn last, so that nothing behind a face is ever painted.
	flame = Paint.look(Paint.FLAME)
	streams = [Paint.look(Paint.WATER), Paint.look(Paint.WATER)]
	for look in [skin, wall, flame] + streams:
		for pair in [["tone", Vector3(lane.color.r, lane.color.g, lane.color.b)], ["wide", wide], ["oak", oak], ["grain", grain]]:
			look.set_shader_parameter(pair[0], pair[1])
	_plan(1.0 if right else -1.0, fine)
	wall.set_shader_parameter("ledge", ledge)
	var board := QuadMesh.new()
	board.size = Vector2(wide, 1)
	_quad(board, Vector3(0, 0.5, -0.34), wall)
	var count := ceili(wide / 0.135) + 1
	for k in count:
		shelf.append(_part("rail" if oak else "ledge", Vector3((k - (count - 1) / 2.0) * 0.135, ledge + 0.004, -0.10), 0.135))
	for k in 20:
		rubble.append(_part(("board%d" if oak else "stone%d") % (1 + k % 2), Vector3.ZERO, 0.16, 0.15))
	lead = _head(LEADS[lane.index], asleep[0], asleep[1], 0.02)
	lead.body.set_instance_shader_parameter("weave", 1.9)
	lead.body.lod_bias = 1.3
	for k in 4:
		stones.append(_part("block", Vector3(row[k].x, row[k].y, -0.13), 0.145, 0.55))
		choir.append(_head(CHOIR[lane.index][k], row[k], 0.165, 0.0))
		candles.append(_part("candle", Vector3(row[k].x, ledge - 0.036, 0.0), 0.040))
		flames.append(_flame(0.25))
	walker = _part("candle", Vector3.ZERO, 0.070)
	walker_flame = _flame(0.32)

## A broad window has the lead at one side of the words. Any other has him under them and behind them.
func _plan(way: float, fine: bool) -> void:
	var mid := -way * 0.43
	var spots: Array[Vector2] = []
	var ends := [Vector2(-0.815, 0.125), Vector2(0.815, 0.125)]
	if strip:
		aside = -way * 0.30
		ledge = 0.705
		asleep = [Vector2(way * (wide / 2 - 0.46), 0.55), 0.50]
		awake = [Vector2(way * (wide / 2 - 0.56), 0.56), 0.86]
		for k in 4:
			row.append(Vector2(mid + (k - 1.5) * 0.58, ledge + 0.160))
		spread = row
		ends = [Vector2(mid - 1.23, ledge + 0.115), Vector2(mid + 1.23, ledge + 0.115)]
		for k in 8:
			spots.append(Vector2(mid + (k / 2 - 1.5) * 0.66 + (0.16 if k % 2 else -0.16), 0.46 if k % 2 else 0.17))
	else:
		asleep = [Vector2(0, 0.77), 0.345]
		awake = [Vector2(0, REACH[lane.index][0]), REACH[lane.index][1]]
		row = [Vector2(-0.555, 0.755), Vector2(-0.36, 0.755), Vector2(0.36, 0.755), Vector2(0.555, 0.755)]
		spread = [Vector2(-0.735, 0.865), Vector2(-0.70, 0.67), Vector2(0.70, 0.67), Vector2(0.735, 0.865)]
		spots = [Vector2(-0.62, 0.14), Vector2(0.62, 0.14), Vector2(-0.76, 0.36), Vector2(0.76, 0.36), Vector2(-0.53, 0.38), Vector2(0.53, 0.38), Vector2(-0.36, 0.09), Vector2(0.36, 0.09)]
	for k in (spots.size() if fine else 4):   # In a small window the words would hide the rest.
		mob.append(_head(MOB[(k + lane.index * 3) % MOB.size()], spots[k], 0.17, -0.06))
	_pops.resize(mob.size())
	for k in 2:
		spouts.append(_head("spout", ends[k], 0.20 if strip else 0.17, 0.0))
		var stream := QuadMesh.new()
		stream.subdivide_depth = 20
		_quad(stream, Vector3(ends[k].x, ends[k].y + 0.03, 0.18), streams[k])
		streams[k].set_shader_parameter("throw_", Vector2((0.5 - k) * (0.32 if strip else 0.06), 0.14 if strip else -0.22))

func _quad(shape: Mesh, at: Vector3, look: Material) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = shape
	it.material_override = look
	it.position = Vector3(at.x, -at.y, at.z)
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	it.extra_cull_margin = 9
	add_child(it)
	return it

func _part(name_: String, at: Vector3, size: float, dull := 0.0) -> MeshInstance3D:
	var it := Carving.piece(self, name_, Vector3(at.x, -at.y, at.z), size, skin)
	it.set_instance_shader_parameter("dull", dull)
	carved.append(it)
	return it

func _head(name_: String, at: Vector2, size: float, z: float) -> Head:
	var it := Head.new(name_, Vector3(at.x, -at.y, z), size, skin)
	add_child(it)
	carved.append(it.body)
	return it

func _flame(size: float) -> MeshInstance3D:
	var shape := QuadMesh.new()
	shape.size = Vector2(size, size)
	var it := _quad(shape, Vector3.ZERO, flame)
	it.set_instance_shader_parameter("seed", fposmod(flames.size() * 0.37, 1.0))
	return it

func tick(stage: Node, delta: float) -> void:
	var into := fposmod(stage.beat, 1.0)
	var hit := exp(-into * 5.0) * minf(1.0, into * 12)       # Down on the beat, then it settles.
	var singing: bool = lane.state == lane.SING and stage.rate > 0
	_heard.append(clampf(lane.voice.get("voice", 0.0) * 1.25, 0, 1))
	if _heard.size() > 9:
		_heard.pop_front()
	var full: bool = singing and lane.streak >= 8
	joy = lerpf(joy, 1.0 if full else 0.0, 1 - exp(-delta * (5 if full else 1.2)))
	hop *= exp(-delta * 7)
	shake *= exp(-delta * 8)
	_read(delta)
	_break(delta, singing, stage.rate > 0)
	_lead(stage, delta, hit, singing)
	_choir(stage, delta, hit, singing)
	_mob(stage, delta, hit, singing)
	_masonry(hit if singing else 0.0)
	_rain(stage, delta)
	_light(stage, delta, hit if singing else 0.0)

## A cloud goes where a line is, and stays there until the line is gone.
func _read(delta: float) -> void:
	for k in 4:
		var on := k < lines.size() and lines[k].size.x > 0
		if on:
			var mid := lines[k].get_center()
			rows[k] = Vector4(mid.x, mid.y, lines[k].size.x / 2, lines[k].size.y * 0.30)
		veil[k] = lerpf(veil[k], 1.0 if on else 0.0, 1 - exp(-delta * 9))
	for look in [skin, wall, flame] + streams:
		look.set_shader_parameter("rows", rows)
		look.set_shader_parameter("veil", veil)

## Four shoves, one on each beat of the count, and then the wall gives way. Later he sinks back into it.
func _break(delta: float, singing: bool, playing: bool) -> void:
	var count: int = lane.count if playing else 0
	var goal := 0.0
	if singing:
		goal = 1.0
	elif count > 0:
		goal = [0.42, 0.33, 0.24, 0.14][count - 1]
	elif lane.state == lane.READY and playing:
		goal = 0.04
	if count != _counted:
		if count > 0:
			shake = 1.0
			_out_speed += 1.1
			news.append([lead.home, 0.5 + 0.12 * (4 - count)])
		elif singing:
			shake = 1.6
			news.append([lead.home, 2.0])
		_counted = count
	var stiff := 170.0 if goal > 0 else 20.0
	var slow := 15.0 if goal > 0 else 8.0
	var steps := ceili(delta / 0.009)
	for k in steps:
		_out_speed += ((goal - out) * stiff - _out_speed * slow) * delta / steps
		out = maxf(0, out + _out_speed * delta / steps)

func _lead(stage: Node, delta: float, hit: float, singing: bool) -> void:
	var voice: float = _heard[-1]
	var want := SLEEP.merged({wake = lane.heat, yaw = aside + lead.rest, breeze = 0.12}, true)
	if singing:
		var side := sin(stage.bar * PI)
		want.merge({left = 1.0 + 0.1 * voice, right = 1.0 + 0.1 * voice, mouth = maxf(voice, 0.06), nod = 0.20 * hit - 0.10 - 0.12 * voice - 0.10 * lane.cheer,
			yaw = aside + 0.30 * side, tilt = 0.12 * sin(stage.bar * PI + 0.6), gaze = Vector2(-0.35 * side, 0.05), brow = 0.25 + 1.1 * voice,
			pull = 0.3 + 1.1 * voice, breeze = 0.35 + 0.8 * hit + voice, glow = 0.35 + 0.65 * voice, pop = hop}, true)
	elif lane.state == lane.COUNT and stage.rate > 0:
		# Head down for each shove. On the last beat he draws breath.
		var breath: float = lane.into if lane.count == 1 else 0.0
		want.merge({left = 1.0, right = 1.0, nod = 0.02 + 0.26 * shake - 0.30 * breath, yaw = aside + 0.10 * shake * (1 if lane.count % 2 else -1), mouth = 0.35 * breath, brow = 0.8 * shake,
			pull = 0.3 * breath, breeze = 0.7 * shake, glow = 0.35 * breath}, true)
	elif lane.state == lane.READY and stage.rate > 0:
		# One eye first. It looks around for whoever is singing.
		var look := signf(sin(stage.bar * PI))
		want.merge({left = 0.75, right = 0.0 if lane.to_go > 2 else 0.35, nod = 0.12, yaw = aside + 0.16 * look, gaze = Vector2(0.5 * look, 0.0), brow = 0.1}, true)
	elif stage.rate > 0:
		var breath := sin(stage.bar * PI / 2 + lane.index)
		want.merge({mouth = 0.12 * maxf(0, breath), nod = 0.24 + 0.03 * breath}, true)   # He snores.
	var place: Vector2 = asleep[0].lerp(awake[0], out)
	big = lerpf(asleep[1], awake[1], out)
	lead.home = Vector3(place.x, -place.y, lerpf(0.02, 0.10, minf(out, 1)))
	lead.size = big * (1.0 + 0.03 * hit * float(singing) + 0.05 * hop)
	lead.pose(want, delta)

## The choir opens its eyes one by one on the count, each with its candle. The lead shoves it aside.
func _choir(stage: Node, delta: float, hit: float, singing: bool) -> void:
	var up := 4 if singing else 0
	if lane.state == lane.COUNT and stage.rate > 0:
		up = 5 - lane.count
	var aside_ := clampf(out, 0, 1.1)
	for k in 4:
		var it := choir[k]
		var lit := k < up
		var jump := shake if lit and not singing and k == up - 1 else 0.0
		var least := 0.75 if BRIGHT[lane.index] > 1 and k == 3 else 0.0
		burn[k] = lerpf(burn[k], (0.75 + 0.25 * joy) if lit else least, 1 - exp(-delta * (26 if lit else 5)))
		var place := row[k].lerp(spread[k], aside_)
		it.home = Vector3(place.x, -place.y + 0.02 * hit * joy, 0.20 * aside_)
		it.size = 0.165 + 0.012 * aside_ + 0.02 * jump
		stones[k].position = Vector3(place.x, -place.y, lerpf(-0.13, -0.42, aside_))
		var shelf_x := lerpf(row[k].x, spread[k].x, aside_) * (1.0 if strip or k in [0, 3] else lerpf(1.0, 0.90, aside_))
		candles[k].position = Vector3(shelf_x, -ledge + 0.036, 0.04)
		flames[k].position = Vector3(shelf_x, -ledge + 0.106, 0.09)
		flames[k].set_instance_shader_parameter("on", burn[k])
		flames[k].scale = Vector3.ONE * (1.0 + 0.9 * jump + 0.2 * joy * hit)
		var want := SLEEP.merged({yaw = it.rest}, true)
		if lit:
			want = _sing(stage, k, joy, hit, clampf((lead.home.x - it.home.x) * 0.9, -0.55, 0.55))
			want.merge({left = 0.85 + 0.35 * jump, right = 0.85 + 0.35 * jump, nod = want.nod - 0.22 * jump, pop = jump}, true)
		it.pose(want, delta)
	wall.set_shader_parameter("flames", burn)
	wall.set_shader_parameter("lamps", Vector4(flames[0].position.x, flames[1].position.x, flames[2].position.x, flames[3].position.x))

## How a small face looks: at the lead, or, the more joy there is, straight ahead with its mouth open.
func _sing(stage: Node, k: int, much: float, hit: float, toward: float) -> Dictionary:
	var way := 1.0 if k % 2 else -1.0
	return SLEEP.merged({wake = 0.75 + 0.25 * much, left = 0.9, right = 0.9, nod = 0.02 + (0.18 * hit - 0.12) * much, yaw = lerpf(toward, 0.18 * sin(stage.bar * PI), much), tilt = 0.16 * much * way * sin(stage.bar * PI),
		gaze = Vector2(toward * 0.7, 0) * (1 - much), brow = 0.2 + 0.5 * much, mouth = much * maxf(_heard[-1 - mini(2 * (k % 4), _heard.size() - 1)], 0.05), breeze = 0.3 * much, glow = 0.9 * much}, true)

## Every hit in a good run brings another face through the wall.
func _mob(stage: Node, delta: float, hit: float, singing: bool) -> void:
	var due: int = clampi(lane.streak - 5, 0, mob.size()) if singing else 0
	for k in mob.size():
		var it := mob[k]
		var was := _pops[k]
		_pops[k] = lerpf(was, 1.0 if k < due else 0.0, 1 - exp(-delta * (11 if k < due else 3)))
		if was < 0.06 and _pops[k] >= 0.06 and k < due:
			news.append([it.home, 0.4])
		it.visible = _pops[k] > 0.02
		if it.visible:
			it.home.z = lerpf(-0.44, -0.10, _pops[k])
			it.size = 0.17 * (0.5 + 0.5 * _pops[k] + 0.35 * sin(PI * _pops[k]) + 0.05 * hit)
			it.pose(_sing(stage, k, 1.0, hit, 0.0), delta)

## The ledge gives way over his head, and broken stones stand up around him.
func _masonry(hit: float) -> void:
	var far := clampf(out, 0, 1.15)
	for k in shelf.size():
		var x := (k - (shelf.size() - 1) / 2.0) * 0.135
		var off: float = x - lead.home.x
		var near := exp(-pow(off / 0.62, 2)) * far
		var way := signf(off + 0.001)
		shelf[k].position = Vector3(x + way * 0.10 * near, -ledge - 0.004 + (0.05 + 0.04 * hit * absf(sin(k * 2.7))) * near, -0.10 + 0.10 * near)
		shelf[k].visible = out < 0.9 or absf(off) > 0.22 * big   # He stands before it.
		shelf[k].rotation.z = -way * (0.34 + 0.16 * sin(k * 5.1)) * near
	for k in rubble.size():
		var it := rubble[k]
		it.visible = far > 0.03
		# Two rings. The stones of the inner one are large, and their inner ends stand up.
		var inner := k % 2 == 0
		var odd := sin(k * 7.7)
		var a := TAU * (k + 0.3 * sin(k * 4.3)) / rubble.size()
		var ray := Vector3(cos(a), sin(a), 0)
		var reach: float = big * ((0.60 if inner else 0.74) + 0.04 * odd)
		it.position = Vector3(lead.home.x, lead.home.y, 0) + ray * reach * lerpf(0.55, 1.0 + 0.04 * hit * absf(odd), far)
		it.position.z = lerpf(-0.50, (-0.10 if inner else -0.20) + 0.05 * hit * absf(odd), far)
		it.basis = Basis(ray.cross(Vector3.BACK), (0.60 if inner else 0.30) * far + 0.12 * odd) * Basis(Vector3.BACK, a + 0.35 * odd) * Basis(Vector3.RIGHT, 0.4 * sin(k * 3.1)) * Basis.from_scale(Vector3.ONE * big * ((0.23 if inner else 0.15) + 0.03 * odd))

func _rain(stage: Node, delta: float) -> void:
	var on: float = lane.heat
	var beat := exp(-fposmod(stage.beat, 1.0) * 4.0) * on
	for k in 2:
		spouts[k].pose(SLEEP.merged({wake = 0.8 * on, left = 0.8 * on, right = 0.8 * on, mouth = 0.25 + 0.6 * beat, nod = 0.10 - 0.20 * beat, yaw = 0.7 * (0.5 - k), brow = beat}, true), delta)
		streams[k].set_shader_parameter("beat", stage.beat)
		streams[k].set_shader_parameter("flow", 0.22 + 0.78 * on)

## The carried candle goes past the whole row while nobody sings here, and swings from side to side
## before whoever does, so that the shadows on his face never rest.
func _light(stage: Node, delta: float, hit: float) -> void:
	var on := clampf(out, 0, 1)
	var x := lerpf(sin(stage.bar * PI / 4 + lane.index * 1.6) * minf(0.70, wide * 0.40), lead.home.x + sin(stage.bar * PI / 2) * lerpf(0.36, 0.68, on), on)
	key_at.x = lerpf(key_at.x, x, 1 - exp(-delta * 5))
	# It dips below the chin on its way across, so it never stands before a mouth.
	var under := exp(-pow((key_at.x - lead.home.x) / lerpf(0.21, 0.52, on), 4))
	key_at.y = 0.91 + 0.015 * sin(stage.clock * 1.3) - 0.02 * hit + 0.20 * under
	key_at.z = lerpf(0.42, 0.78, on)
	walker.position = Vector3(key_at.x, -key_at.y - 0.055, key_at.z)
	walker.rotation.z = clampf((x - key_at.x) * 1.2, -0.25, 0.25)
	walker_flame.position = Vector3(key_at.x, -key_at.y + 0.054, key_at.z)
	walker_flame.set_instance_shader_parameter("on", 0.8 * (1 - on))   # Out of the wall he needs no candle before him, only its light.
	walker.visible = on < 0.5
	var flicker := 1.0 + 0.05 * sin(stage.clock * 11.0) + 0.04 * sin(stage.clock * 17.3 + 1)
	var warm := Color(1.0, 0.76, 0.46).lerp(lane.color, 0.12)
	warm = warm.lerp(Color.WHITE, 0.55 * clampf(1.0 - absf(lane.color.h - warm.h) * 14.0, 0, 1))   # Pale stone stands out from a golden wall.
	var leak := clampf(on * (0.30 + 0.30 * hit + 0.25 * lane.cheer + 0.15 * joy) + 0.45 * minf(shake, 1) * float(out > 0.02), 0, 1)
	var spots := PackedVector4Array([Vector4(lead.home.x, -lead.home.y, lead.size * 0.58, 0)])
	for it in choir + spouts:
		spots.append(Vector4(it.home.x, -it.home.y, it.size * 0.52, 0))
	for pair in [["key_at", Vector3(key_at.x, key_at.y - 0.08, key_at.z)], ["key", (0.62 + 0.62 * lane.heat + 0.9 * on + 0.12 * hit + 0.4 * lane.cheer) * flicker], ["glass", (0.62 + 0.46 * lane.heat + 0.2 * joy) * lerpf(BRIGHT[lane.index], 1, 0.6 * on)], ["leak", leak],
			["key_tone", Vector3(warm.r, warm.g, warm.b) * 1.5], ["home", global_position], ["tall", scale.x], ["t", stage.clock], ["flicker", flicker], ["heads", spots],
			["burst", Vector4(lead.home.x, -lead.home.y, big * 0.66 * clampf(out * 1.2 - 0.2, 0, 1), 0)], ["crack", 1.25 * sqrt(on)], ["turn", stage.bar * PI / 4]]:
		for look in [skin, wall, flame] + streams:
			look.set_shader_parameter(pair[0], pair[1])
	# A quarter of the shadows in each frame, and all in the first. The candle is slow.
	var first := _turn < 0
	_turn = (_turn + 1) % 4
	for k in carved.size():
		if first or k % 4 == _turn or carved[k] == lead.body:
			Carving.shade(carved[k], (walker_flame.global_position - carved[k].global_position).normalized(), true)
			Carving.shade(carved[k], SKY, false)
