extends Node3D
## The polished floor of one window, the two machines that dance on it, and the keys that fly.

const Dancer := preload("res://themes/oldtech/dancer.gd")
const Light := preload("res://themes/oldtech/light.gd")
const Plastic := preload("res://themes/oldtech/plastic.gd")
const TILT := 0.40           ## How far one looks down on it.
const CAPS := 32

var tone: Color
var dancers: Array[Dancer] = []
var discs: Array[MeshInstance3D] = []
var polish: Array[ShaderMaterial] = []
var paint := Light.paint("body")   ## Of the keys that fly.
var caps := MultiMesh.new()
var flying: Array[Dictionary] = []
var shiny := true
var _room := Transform3D.IDENTITY
static var _disc: ArrayMesh

func _init(tone_: Color, i: int, live: SubViewport) -> void:
	tone = tone_
	if not _disc:
		var it := Plastic.new()
		it.turned([[1.0, -0.62], [1.0, -0.09], [0.992, -0.03], [0.975, 0.0], [0.0, 0.0]], Vector3.ZERO, Color.WHITE, {sides = 128})
		_disc = it.done()
	for n in 2:
		polish.append(Light.paint("plinth"))
		discs.append(Light.solid(self, _disc, polish[n]))
		dancers.append(Dancer.new(tone, Vector2(n, i) * live.CELL, live.get_texture()))
		add_child(dancers[n])
		add_child(dancers[n].paper.torn)
	var cap := Plastic.new()
	cap.box(Vector3(0.44, 0.26, 0.42), Vector3.ZERO, Color.WHITE, {r = 0.06, taper = 0.22, steps = 2, gloss = 0.7, foot = true})
	caps.transform_format = MultiMesh.TRANSFORM_3D
	caps.use_colors = true
	caps.mesh = cap.done()
	caps.instance_count = CAPS
	caps.visible_instance_count = 0
	var shower := MultiMeshInstance3D.new()
	shower.multimesh = caps
	shower.material_override = paint
	shower.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	shower.custom_aabb = AABB(Vector3(-20, -10, -20), Vector3(40, 30, 40))
	add_child(shower)
	for it in _looks():
		it.set_shader_parameter("tone", Light.rgb(tone.srgb_to_linear()))
		it.set_shader_parameter("flat_", Basis(Vector3.RIGHT, TILT).inverse())
		it.set_shader_parameter("ground", Vector3(0, cos(TILT), sin(TILT)))

func _looks() -> Array:
	return dancers[0].looks() + dancers[1].looks() + polish + [paint]

func print_on(sheet: Texture2D) -> void:
	for it in _looks():
		it.set_shader_parameter("labels", sheet)

## With mirror images in the floor and every lamp, or only with the light of the screens on it.
func fine(on: bool) -> void:
	shiny = on
	for it in _looks():
		Light.refine(it, on)
	for it in dancers:
		for look in it.mirrors:
			look.next_pass = it.mirrors[look] if on else null

## Where it is, and the studio around it. Everybody sees theirs from the front, wherever that is on
## the screen. `spots` are the floors: where each one is and half its width. `pane` is the window.
func place(at: Vector3, size: float, depth: float, pane: Vector4, spots: PackedVector3Array) -> void:
	var front := Basis.from_euler(Vector3(atan2(at.y, depth - at.z), atan2(-at.x, depth - at.z), 0))
	transform = Transform3D(front * Basis(Vector3.RIGHT, TILT) * Basis.from_scale(Vector3.ONE * size), at)
	_room = Transform3D(front * Basis.from_scale(Vector3.ONE * size), at).affine_inverse()
	for it in _looks():
		it.set_shader_parameter("room", _room)
		it.set_shader_parameter("eye", _room * Vector3(0, 0, depth))
		it.set_shader_parameter("foot", at)
		it.set_shader_parameter("up", front * Vector3(0, cos(TILT), sin(TILT)))
		it.set_shader_parameter("pane", pane)
		it.set_shader_parameter("disc", spots)
	for n in 2:
		discs[n].visible = spots[n].z > 0.1
		discs[n].position = Vector3(spots[n].x, 0, spots[n].y)
		discs[n].scale = Vector3(spots[n].z, 1, spots[n].z)
		polish[n].set_shader_parameter("middle", Vector2(spots[n].x, spots[n].y))
		polish[n].set_shader_parameter("wide", spots[n].z)

## Keys jump out of a keyboard.
func pop(n: int, count: int, speed: float) -> void:
	var from: Vector3 = dancers[n].position
	for k in count:
		if flying.size() >= CAPS:
			flying.pop_front()
		var way := Vector2.from_angle(randf() * TAU) * randf_range(0.25, 1.0)
		flying.append({at = from + Vector3(way.x * 1.6, 0, way.y * 0.8), go = Vector3(way.x * speed * 0.5, speed * randf_range(0.6, 1.1), way.y * speed * 0.4 + 0.8),
			axis = Vector3(randf() - 0.5, randf() - 0.5, randf() - 0.5).normalized(), spin = randf_range(5, 13), age = 0.0, color = [Plastic.OWN, Color(0.92, 0.87, 0.76), Color(0.2, 0.2, 0.22)][k % 3]})

func fly(delta: float) -> void:
	for it in flying:
		it.age += delta
		it.go.y -= Dancer.FALL * 0.62 * delta
		it.at += it.go * delta
		if it.at.y < 0.15 and it.go.y < 0 and it.at.y > -0.6 and it.age < 1.5:
			it.at.y = 0.15
			it.go = Vector3(it.go.x * 0.7, it.go.y * -0.45, it.go.z * 0.7)
			it.spin *= 0.6
	flying = flying.filter(func(it): return it.age < 1.9)
	caps.visible_instance_count = flying.size()
	for k in flying.size():
		var it := flying[k]
		var small := clampf((1.9 - it.age) * 4, 0, 1)
		caps.set_instance_transform(k, Transform3D(Basis(it.axis, it.age * it.spin) * Basis.from_scale(Vector3.ONE * small), it.at))
		caps.set_instance_color(k, Color(it.color, 0.7))

## The cloud behind the words, and how dark it is.
func veil(cloud: Vector4, much: float) -> void:
	for it in _looks():
		it.set_shader_parameter("cloud", cloud)
		it.set_shader_parameter("veil", much)

## `heat` 0 to 1 is how much light there is, `rail` where the moving lamp is.
func shine(heat: float, rail: float, beat: float, now: Dictionary) -> void:
	for it in _looks():
		it.set_shader_parameter("key", 0.72 + 0.42 * heat)
		it.set_shader_parameter("rail", rail)
	for it in dancers:
		it.shine(_room, beat, now)
	for it in polish:
		it.set_shader_parameter("stand", [dancers[0].shadow(), dancers[1].shadow()])
		it.set_shader_parameter("spot", PackedVector2Array([Vector2(dancers[0].position.x, dancers[0].position.z), Vector2(dancers[1].position.x, dancers[1].position.z)]))
		it.set_shader_parameter("glow", PackedVector3Array([_glow(0, now), _glow(1, now)]))
		it.set_shader_parameter("turn", -beat * TAU / 72)
		it.set_shader_parameter("beat", beat)
		it.set_shader_parameter("full", now.full)
		it.set_shader_parameter("level", now.level)
		it.set_shader_parameter("joy", now.joy)

func _glow(n: int, now: Dictionary) -> Vector3:
	return Vector3.ZERO if shiny or not dancers[n].visible else dancers[n].glow() * now.power * 0.22
