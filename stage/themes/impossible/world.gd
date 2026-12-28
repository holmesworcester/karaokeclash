extends Node3D
## One singer's window: a pattern that rolls up into a well without a bottom, and one staircase in every size that
## hangs in it. At rest it is flat, with one closed staircase. The count winds it up, and then one falls.

const Ink := preload("res://themes/impossible/ink.gd")
const Plates := preload("res://themes/impossible/plates.gd")
const Animals := preload("res://themes/impossible/animals.gd")
const Stair := preload("res://themes/impossible/stair.gd")
const Lane := preload("res://core/lane.gd")
const TONES := [[0.84, 0.58], [0.05, 0.33]]    ## Of the pattern: facing right or left, by row.
const SMALLER := 0.95          ## From one staircase to the next one inside it, as a logarithm.
const TURNED := TAU / 3        ## And how far that one is turned. What was a wall is a floor there.
const FLAT := 1.8              ## How much larger the pattern is while it is flat.
const LEVELS := 8
const LEAPS := 12
const DEPTH := 7.0             ## How far a flight sinks, in steps.
const GLOBE_SIZE := 4.0        ## Steps from its middle to its rim.
const GLOBE := 8.0             ## Beats from well to globe and back.
## For each mic: which way one falls, how the pattern winds and which way is up.
const WORLDS := [[1, 2, 0.0], [-1, -2, 1.0], [-1, 4, 2.0], [1, -4, 0.0]]

var stage: Node
var lane: Lane
var small := false             ## One of several windows. It shows fewer and larger things.
var around := 9                ## Pairs of tiles in a ring.
var every := 3                 ## Steps between two walkers.
var one := 1.0                 ## The size of a step.
var r0 := 1.0
var mid := Vector2.ZERO        ## The middle of the well.
var room := Rect2()            ## The window.
var way := 1.0
var home := 0.0                ## Which way is up, in the end.
var mu := Vector2.ONE
var shift := Vector2.ZERO      ## Where the pattern lies on its own plane.
var flip := 1.0                ## -1 once the globe has turned it inside out.
var curl := 0.0
var ball := 0.0
var spread := 1.0              ## 1 with one staircase, 0 with all of them.
var depth := 0.0               ## How many staircases one has fallen past.
var here := 0                  ## The one that stays when the others go.
var wide := 0.0
var turn := 0.0
var turn_from := 0.0
var turn_to := 0.0
var turn_at := -99.0
var globe_at := -99.0
var turned_over := false
var mad := 0.0
var surge := 0.0
var glow := 0.0
var sink := Vector4.ZERO
var speed := Vector4.ZERO
var climbed := 0
var climbing := false
var was := Lane.REST
var last_beat := 0.0
var run := -9.0
var wave := -9.0
var lev := PackedVector4Array()    ## Every staircase: its size, the cosine and sine of its turn, and how far it is gone.
var apart := PackedFloat32Array()
var rows := [Vector4(0, 0, -1, -1), Vector4(0, 0, -1, -1), Vector4(0, 0, -1, -1), Vector4(0, 0, -1, -1)]    ## Of words: the middle and half the size.
var counts := []               ## Tiles for the well, for the flat pattern and for the globe.
var spring := 0.0
var called := false            ## The hares are running over to another window, or some are coming.
var away := 0.0
var leaps := 0
var leapt := -9.0             ## The beat of the last one.
var ground := MeshInstance3D.new()
var tiles := MultiMeshInstance3D.new()
var stairs := MultiMeshInstance3D.new()
var walkers := MultiMeshInstance3D.new()
var flyers := MultiMeshInstance3D.new()
var herd := MultiMeshInstance3D.new()    ## Every window draws the same one, and only what is inside.
var back: ShaderMaterial
var field: ShaderMaterial
var walls: ShaderMaterial
var folk: ShaderMaterial
var birds: ShaderMaterial
var flock: ShaderMaterial

func build(stage_: Node, i: int, frame: Rect2, box: Vector4) -> void:
	stage = stage_
	small = frame.size.y < 10.0
	if small:
		around = 7
		every = 6
	lane = stage.lanes[i]
	last_beat = stage.beat
	one = minf(frame.size.y * 0.1, frame.size.x * 0.075)
	r0 = 3.1 * one
	room = frame if small else frame.grow(99)
	mid = Vector2(frame.get_center().x, frame.position.y + 0.43 * frame.size.y)
	way = WORLDS[i][0]
	home = WORLDS[i][2] * TURNED
	turn = home
	turn_to = home
	var turn_ := Vector2(around * _shape("across"), WORLDS[i][1] * _shape("down"))
	mu = TAU * Vector2(turn_.y, turn_.x) / turn_.length_squared()
	back = _plate(ground, Plates.GROUND, box)
	field = _plate(tiles, Plates.FIELD, box)
	walls = _plate(stairs, Plates.STAIRS, box)
	folk = _plate(walkers, Plates.WALKERS, box)
	birds = _plate(flyers, Plates.FLYERS, box)
	flock = _plate(herd, Plates.HERD, box)
	flyers.visible = not small
	_lay(frame)
	_people()
	var sheet := QuadMesh.new()
	sheet.size = frame.size
	sheet.center_offset = Vector3(frame.get_center().x, frame.get_center().y, -40)
	ground.mesh = sheet
	_fixed(frame)

static func _shape(name_: String) -> float:
	Animals.points("tile")
	return Animals.shape[name_]

func _plate(node: GeometryInstance3D, code: String, box: Vector4) -> ShaderMaterial:
	var look := Ink.look(code, lane.color)
	look.set_shader_parameter("box", box)
	look.set_shader_parameter("px", stage.size)
	node.material_override = look
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(node)
	return look

static func many(mesh: Mesh, all: Array) -> MultiMesh:
	var it := MultiMesh.new()
	it.transform_format = MultiMesh.TRANSFORM_3D
	it.use_custom_data = true
	it.mesh = mesh
	it.instance_count = all.size()
	it.custom_aabb = AABB(Vector3(-20, -20, -40), Vector3(40, 40, 75))
	for n in all.size():
		it.set_instance_transform(n, Transform3D.IDENTITY)
		it.set_instance_custom_data(n, all[n])
	return it

## The tiles that the well needs come first, then the rest of the flat pattern, then the far side of the globe.
func _lay(frame: Rect2) -> void:
	var tall: float = mu.y * _shape("down")
	var size := FLAT * r0 * mu.length()
	var inside := ceili(log(r0 / (0.16 * one)) / tall)
	var outside := ceili(log(frame.size.length() * 0.85 / r0) / tall) + 1
	var above := ceili(frame.size.y / _shape("down") / size) + 5
	var beyond := above + ceili(2 * log(2 * GLOBE_SIZE * one / r0) / tall)
	var ring := around / 2
	var half := maxi(ring, ceili(frame.size.x / 2 / _shape("across") / size) + 1)
	var done := {}
	var all := []
	for part in [Rect2i(-ring, -outside, around, outside + inside + 1), Rect2i(-half, -outside, 2 * half + 1, outside + above + 1), Rect2i(-ring, -beyond, around, beyond)]:
		for j in range(part.position.y, part.end.y):
			for i in range(part.position.x, part.end.x):
				if done.has(Vector2i(i, j)):
					continue
				done[Vector2i(i, j)] = true
				for left in 2:
					all.append(Color(i, j, -1 if left else 1, TONES[left][posmod(j, 2)]))
		counts.append(all.size())
	tiles.multimesh = many(Animals.tile(), all)

func _people() -> void:
	var all := []
	for n in LEVELS:
		all.append(Color(n, 0, 0, 0))
	stairs.multimesh = many(Stair.mesh(), all)
	all = []
	for n in LEVELS:
		for k in range(0, Stair.STEPS, every):
			all.append(Color(n, k, 0.05 if k / every % 2 else 0.97, 0))
	walkers.multimesh = many(Animals.body(), all)
	all = []
	for n in LEAPS:
		all.append(Color(-99, 0, 0.97, 0))
	flyers.multimesh = many(Animals.body(), all)

func _fixed(frame: Rect2) -> void:
	var shape: Dictionary = Animals.shape
	field.set_shader_parameter("mu", mu)
	field.set_shader_parameter("across", Vector2(shape.across, shape.down))
	field.set_shader_parameter("glide", Vector2(shape.glide[0], shape.glide[1]))
	field.set_shader_parameter("r0", r0)
	field.set_shader_parameter("flat_", FLAT)
	field.set_shader_parameter("unit", GLOBE_SIZE * one)
	var tops := PackedVector3Array()
	var quarter := PackedFloat32Array()
	for k in Stair.STEPS + 1:
		tops.append(Stair.top(k))
		quarter.append(Stair.cell(k)[1])
	for look in [walls, folk]:
		look.set_shader_parameter("view_", Stair.view())
	walls.set_shader_parameter("rise", Stair.RISE)
	folk.set_shader_parameter("tops", tops)
	folk.set_shader_parameter("quarter", quarter)
	folk.set_shader_parameter("size", 1.6 if small else 1.15)
	folk.set_shader_parameter("seen", Vector4(0.35, 0.6, 0.85, 1.4) if small else Vector4(0.14, 0.32, 0, 9))
	walls.set_shader_parameter("every", float(every))
	field.set_shader_parameter("dim", float(small))
	back.set_shader_parameter("dim", float(small))
	flock.set_shader_parameter("ground", shape.floor)
	folk.set_shader_parameter("unit", one)
	folk.set_shader_parameter("ground", shape.floor)
	folk.set_shader_parameter("ear_sit", Animals.pairs(shape.ears[0])[0])
	folk.set_shader_parameter("ear_leap", Animals.pairs(shape.ears[1])[0])
	back.set_shader_parameter("unit", GLOBE_SIZE * one)
	back.set_shader_parameter("way", way)
	birds.set_shader_parameter("unit", one)
	birds.set_shader_parameter("way", way)
	for look in [back, field, walls, folk, birds, flock]:
		look.set_shader_parameter("soft", 0.12 * frame.size.y / 10.8)

## Somebody hit a word: the hares leap higher. In a large window one leaps into the well, and is a fox before it is gone.
func leap() -> void:
	spring = 1.0
	if small or absf(stage.beat - leapt) < 1.9:
		return
	leapt = stage.beat
	var side := 0.5 + 0.35 * (leaps % 3)
	flyers.multimesh.set_instance_custom_data(leaps % LEAPS, Color(stage.beat, side if leaps % 2 else -side, 0.05 if leaps % 4 == 1 else 0.97, 0))
	leaps += 1

## A good line turns the whole world over, and a very good one closes it into a globe.
func praise(grade: int) -> void:
	wave = 2.0
	if grade > 1 and globe_at + GLOBE + 16.0 < stage.beat and _free() > GLOBE + 1.5:
		globe_at = ceilf(stage.beat)
		turned_over = false
	elif globe_at + GLOBE < stage.beat:
		_turn_to(turn_to + TURNED)

## Beats until the next count begins.
func _free() -> float:
	for line in lane.lines:
		if line.from > stage.bar + 0.1 and line.entry:
			return (line.beats[0] if line.beats else line.from) * 4 - stage.beat
	return INF

func _turn_to(angle: float) -> void:
	turn_from = turn
	turn_to = angle
	turn_at = stage.beat

## The staircase that one sees best, now and for some beats.
func main() -> int:
	return roundi(depth + 0.3 * way) if spread < 0.1 else here

func _hung(level: int) -> int:
	return clampi(level - here + 3, 0, LEVELS - 1)

func tilt(level: int) -> float:
	return atan2(lev[_hung(level)].z, lev[_hung(level)].y)

## Where a step of a staircase is right now.
func tread(level: int, k: int) -> Vector2:
	k = posmod(k, Stair.STEPS)
	var n := _hung(level)
	var f: int = Stair.cell(k)[1]
	var moved := Vector3([-apart[n], 0, apart[n], 0][f], -sink[f], [0, apart[n], 0, -apart[n]][f])
	var p := Stair.view() * (Stair.top(k) + moved)
	return mid + Vector2(p.x, p.y).rotated(tilt(level)) * lev[n].x

func on_beat() -> void:
	if climbing:
		climbed = (climbed + 1) % Stair.STEPS
	climbing = lane.state == Lane.SING

func step(delta: float) -> void:
	var beats := clampf(stage.beat - last_beat, 0.0, 0.5)
	last_beat = stage.beat
	if globe_at > stage.beat + 1.5:    # The song went back to an earlier bar.
		globe_at = -99.0
	var on: bool = lane.state == Lane.SING
	if lane.state != was:
		if was == Lane.SING:
			here = roundi(depth)
			_turn_to(home - TURNED * here + TAU * roundf((turn_to - home + TURNED * here) / TAU))
		was = lane.state
	mad = lerpf(mad, clampf(0.35 + lane.streak / 24.0, 0, 1) if on else 0.0, 1 - exp(-delta * 1.5))
	surge *= exp(-delta * 1.2)
	spring *= exp(-delta * 2.5)
	glow = lerpf(glow, (0.35 + 0.65 * clampf(lane.voice.get("voice", 0.0) * 1.3, 0, 1)) if on else 0.0, 1 - exp(-delta * 12))
	_globe()
	_fall(beats, on)
	_wind(delta, on)
	_flights(delta)
	_print(delta)

## One falls faster on the beat and slower between two.
func _fall(beats: float, on: bool) -> void:
	var pace := (0.10 + 0.12 * mad + 0.10 * surge) * way * (1 - spread) if on else 0.0
	var a: float = stage.beat - beats
	var by: float = pace * (beats + 0.8 * (sin(TAU * stage.beat) - sin(TAU * a)) / TAU)
	depth += by
	if spread < 0.02:
		here = roundi(depth)
	var before := turn
	var u := clampf((stage.beat - turn_at) / 4.0, 0, 1)
	turn = lerpf(turn_from, turn_to, smoothstep(0.0, 1.0, u) - 0.06 * sin(PI * minf(1.0, u * 4)) * (1 - u)) if u < 1 else turn_to
	shift += Vector2(by * SMALLER, turn - before)
	# The pattern repeats, so there is no need to go far.
	var p := Vector2(shift.x * mu.x + shift.y * mu.y, shift.y * mu.x - shift.x * mu.y) / mu.length_squared()
	var over := Vector2(_shape("across") * roundf(p.x / _shape("across")), _shape("down") * 2 * roundf(p.y / _shape("down") / 2))
	shift -= Vector2(mu.x * over.x - mu.y * over.y, mu.x * over.y + mu.y * over.x)

## Flat at rest, a quarter further round with every beat of the count, and a well while somebody sings.
func _wind(delta: float, on: bool) -> void:
	var want := 0.0
	match lane.state:
		Lane.READY: want = 0.06
		Lane.COUNT: want = 1.0 - 0.2 * lane.count
		Lane.SING: want = 1.02
	if ball > 0:
		want = 1.02
	curl = minf(1.0, lerpf(curl, want, 1 - exp(-delta * (7.0 if want > curl else 2.0))))
	spread = move_toward(lerpf(spread, 0.0 if on and ball == 0.0 else 1.0, 1 - exp(-delta * 3.5)), 0.0 if on and ball == 0.0 else 1.0, delta * 0.2)

## Eight beats: the far edges close behind the world, the globe turns over, and it opens again from its other end.
func _globe() -> void:
	var u: float = stage.beat - globe_at
	ball = 0.0
	wide = 0.0
	var spin := 0.0
	if u >= 0 and u < GLOBE:
		ball = (smoothstep(0.0, 2.0, u) * smoothstep(GLOBE, GLOBE - 2.0, u) + 0.001) / (GLOBE_SIZE * one)
		wide = 1.5 * smoothstep(0.0, 1.5, u) * smoothstep(GLOBE, GLOBE - 1.5, u) - 0.8 * smoothstep(1.7, 2.6, u) * smoothstep(GLOBE - 1.7, GLOBE - 2.6, u)
		if small:
			wide *= 0.4
		if u < GLOBE - 2:
			var v := clampf((u - 2.0) / 4.0, 0, 1)
			spin = PI * (v + 0.6 * sin(TAU * 4 * v) / (TAU * 4))
		elif not turned_over:
			turned_over = true
			flip = -flip
			shift = Vector2(2 * log(2.0 / (ball * r0)) - shift.x, PI - shift.y)
	field.set_shader_parameter("spin", Basis(Vector3.RIGHT, spin))
	field.set_shader_parameter("layer", -1.0 if u > 1.6 and u < GLOBE - 1.6 else -30.0)

## Before a turn the four flights sink away. Each beat of the count brings one back, and with the last the way is closed.
func _flights(delta: float) -> void:
	var open := 0
	if lane.state == Lane.READY:
		open = clampi(ceili((stage.bar - lane.line.beats[0] + 0.5) * 12), 0, lane.line.beats.size())
	elif lane.state == Lane.COUNT:
		open = lane.count - 1 - int(lane.into > 0.75)
	for f in 4:
		var want := DEPTH if f >= 4 - open else 0.0
		speed[f] += ((want - sink[f]) * 190.0 - speed[f] * (13.0 if want == 0.0 else 24.0)) * minf(delta, 0.02)
		sink[f] += speed[f] * minf(delta, 0.02)

func _print(delta: float) -> void:
	var beat := fposmod(stage.beat, 1.0)
	var hop := clampf((beat - 0.34) / 0.66, 0, 1) if climbing else 0.0
	var pulse: float = stage.pulse
	var twist := (0.05 + 0.09 * mad + 0.25 * surge) * sin(PI * stage.beat / 4) * (1.0 - spread) * way
	lev.clear()
	var ways := PackedFloat32Array()
	var hot := PackedFloat32Array()
	apart.clear()
	var gone := 1.05 if small else 1.25
	away = lerpf(away, float(called), 1 - exp(-delta * 8))
	run += delta * 26.0
	wave -= delta * 3.0
	for n in LEVELS:
		var k := here - 3 + n
		var out := (here - k) * (1 + 2.5 * spread) + (depth - here) * (1 - spread)
		var size := exp(SMALLER * out + wide)
		var angle := turn + TURNED * k + twist * SMALLER * out
		lev.append(Vector4(size * one, cos(angle), sin(angle), smoothstep(-3.6, -1.6, out) + smoothstep(gone, gone * 1.5, out + wide * float(small))))
		apart.append((9.0 if small else 3.2) * pow(maxf(0.0, out - 0.25), 2.0) * (1 - spread))
		ways.append(-1.0 if posmod(k, 2) else 1.0)
		hot.append(smoothstep(0.5, 0.0, absf(out * SMALLER - wave)) + 0.3 * pulse * lane.heat)
	for look in [walls, folk]:
		look.set_shader_parameter("lev", lev)
		look.set_shader_parameter("sink", sink)
		look.set_shader_parameter("apart", apart)
		look.set_shader_parameter("way", ways)
		look.set_shader_parameter("climbed", float(climbed))
		look.set_shader_parameter("hop", hop)
	walls.set_shader_parameter("hot", hot)
	walls.set_shader_parameter("deep", lerpf(Stair.DEEP, 1.4, minf(1.0, ball * GLOBE_SIZE * one)))
	walls.set_shader_parameter("glow", maxf(glow, lane.heat * 0.6))
	walls.set_shader_parameter("run", run)
	folk.set_shader_parameter("away", away)
	folk.set_shader_parameter("inside", Vector4(room.get_center().x, room.get_center().y, room.size.x / 2, room.size.y / 2))
	folk.set_shader_parameter("land", exp(-beat * 7.0) * cos(beat * 16.0) if climbing or lane.count > 0 else 0.0)
	folk.set_shader_parameter("crouch", smoothstep(0.12, 0.3, beat) * smoothstep(0.42, 0.34, beat) if climbing else 0.0)
	folk.set_shader_parameter("asleep", 1.0 - minf(1.0, lane.heat * 2.2))
	folk.set_shader_parameter("ear_up", 1.0 - smoothstep(0.15, 0.45, lane.heat))
	folk.set_shader_parameter("cheer", maxf(lane.cheer, spring))
	birds.set_shader_parameter("now", stage.beat)
	field.set_shader_parameter("shift", shift)
	field.set_shader_parameter("flip", flip)
	field.set_shader_parameter("well", mid + Vector2(0, 0.5 * one * minf(1.0, ball * GLOBE_SIZE * one)))
	field.set_shader_parameter("curl", maxf(0.02, curl))
	field.set_shader_parameter("twist", twist)
	field.set_shader_parameter("ball", ball)
	field.set_shader_parameter("tide", stage.beat * TAU / 16)
	field.set_shader_parameter("mad", mad)
	field.set_shader_parameter("awake", clampf(0.45 + lane.heat * 0.55, 0, 1))
	field.set_shader_parameter("breath", 0.25 * pulse * lane.heat * (1 - mad))
	field.set_shader_parameter("wave", wave)
	field.set_shader_parameter("glow", glow)
	ground.visible = ball > 0 or curl < 1.0
	tiles.multimesh.visible_instance_count = counts[2] if ball > 0 else counts[0] if curl == 1.0 else counts[1]
	back.set_shader_parameter("tide", stage.beat * TAU / 16)
	back.set_shader_parameter("well", mid + Vector2(0, 0.5 * one))
	for look in [walls, folk, birds]:
		look.set_shader_parameter("well", mid)
	for look in [back, field, walls, folk, birds, flock]:
		look.set_shader_parameter("rows", rows)
