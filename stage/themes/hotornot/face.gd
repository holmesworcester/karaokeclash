extends Node3D
## Stick-on eyes from a craft shop and a pair of plastic lips. The pupils are loose, so they swing with
## whatever the face is stuck on, and like all eyes of 2001 they are red in the flash.

const Shape := preload("res://themes/hotornot/shape.gd")
const Look := preload("res://themes/hotornot/look.gd")
const LIPS := {HEAD = "uniform vec2 open = vec2(.4, .1);", BEND = """
	float a = atan(VERTEX.z, VERTEX.x);
	vec2 ring = vec2(cos(a), sin(a));
	vec3 off = VERTEX - vec3(ring.x, 0., ring.y);
	float fat = 1. - .45 * abs(ring.x);
	float bow = ring.y > 0. ? .05 * smoothstep(.30, .0, abs(ring.x)) * smoothstep(-.02, .10, off.z) : 0.;
	VERTEX = vec3(ring * open - vec2(0., bow), 0.) + vec3(off.x, off.z, off.y) * fat * .55;
	NORMAL = vec3(NORMAL.x, NORMAL.z, NORMAL.y);
	at = VERTEX;
""", PRINT = """
	float seam = at.y + .012 - .014 * cos(at.x * 22.) * smoothstep(.2, .0, abs(at.x));
	c *= 1. - .85 * smoothstep(.013, .004, abs(seam)) * smoothstep(.09, .05, open.y);
"""}

var eyes := []         ## Each {all, pupil, lid, at, speed, r}.
var lips: MeshInstance3D
var inside: MeshInstance3D
var tongue: MeshInstance3D
var teeth: MeshInstance3D
var wide := 0.3        ## Half the mouth.
var top := 0.0         ## From the middle of the eyes up to the lids, and
var foot := 0.0        ## down to the lower lip of a mouth that is wide open.
var open := 0.0
var droop := 0.2       ## How far the lids hang when awake.
var red: ShaderMaterial
var _blink := 0.0

## `apart` is half the distance between the eyes, `low` how far the mouth is below them.
func build(tone: Color, lid: Color, r: float, apart: float, low: float, wide_: float, droop_: float) -> void:
	wide = wide_
	top = r * 1.3
	foot = -low - 0.32
	droop = droop_
	var white := Look.make(Color(0.96, 0.96, 0.93), tone, {gloss = 0.95})
	var black := Look.make(Color(0.02, 0.02, 0.025), tone, {gloss = 0.97})
	red = Look.make(Color(0.9, 0.10, 0.05), tone, {gloss = 0.0})
	var skin := Look.make(lid, tone, {gloss = 0.45})
	for s in [-1, 1]:
		var all := Node3D.new()
		var size := r * (1.0 if s < 0 else 1.1)
		all.position = Vector3(s * apart, 0, 0)
		all.scale = Vector3(size, size, size * 0.55)
		add_child(all)
		Shape.solid(all, Shape.ball(), white)
		Shape.solid(all, Shape.donut(0.94, 1.06), black, Vector3.ZERO, Vector3.ONE, Vector3(PI / 2, 0, 0))
		var pupil := Node3D.new()
		all.add_child(pupil)
		Shape.solid(pupil, Shape.ball(), black, Vector3.ZERO, Vector3(0.52, 0.52, 0.12))
		Shape.solid(pupil, Shape.ball(), red, Vector3(0, 0, 0.09), Vector3(0.30, 0.30, 0.045))
		var glint := Shape.solid(all, Shape.ball(), Look.make(Color.WHITE, tone, {glow = 1.0}), Vector3(0.24, 0.30, 0.99), Vector3(0.11, 0.11, 0.03))
		var lid_ := Shape.solid(all, Shape.keep("lid", func() -> Mesh:
			var m := SphereMesh.new()
			m.radius = 1.15
			m.height = 1.15
			m.is_hemisphere = true
			m.radial_segments = 48
			return m), skin)
		Shape.solid(lid_, Shape.donut(1.12, 1.19), black)
		for k in 5:
			var way: float = 0.36 * (k - 2) + 0.12 * s
			Shape.solid(lid_, Shape.rod(0.0, 0.045, 0.34, 8), black, Vector3(sin(way) * 1.30, 0.03, cos(way) * 1.30), Vector3.ONE, Vector3(PI / 2 - 0.25, way, 0))
		eyes.append({pupil = pupil, glint = glint, lid = lid_, at = Vector2(0, -0.4), speed = Vector2.ZERO})
	var paint := Look.make(Color(0.95, 0.09, 0.18), tone, LIPS.merged({gloss = 0.9}))
	var ring := Shape.keep("lips", func() -> Mesh:
		var m := TorusMesh.new()
		m.inner_radius = 0.84
		m.outer_radius = 1.16
		m.rings = 120
		m.ring_segments = 16
		return m)
	lips = Shape.solid(self, ring, paint, Vector3(0, -low, 0.03))
	lips.extra_cull_margin = 2.0
	inside = Shape.solid(self, Shape.ball(), Look.make(Color(0.10, 0.015, 0.03), tone, {gloss = 0.1}), Vector3(0, -low, 0))
	tongue = Shape.solid(self, Shape.ball(), Look.make(Color(0.85, 0.25, 0.30), tone, {gloss = 0.7}), Vector3(0, -low, 0.03))
	teeth = Shape.solid(self, Shape.ball(), white, Vector3(0, -low, 0.03))

## `shut` makes the eyes sleepy, `voice` opens the mouth, `jolt` shakes the pupils, `flash` lights them up.
func act(delta: float, shut: float, voice: float, jolt: Vector2, flash: float, gaze: Vector2) -> void:
	open = lerpf(open, voice, 1.0 - exp(-delta * 26.0))
	_blink -= delta
	if _blink < -3.4:
		_blink = 0.16
	var closed := maxf(shut * 0.50, 1.0 if _blink > 0.0 else 0.0)
	for n in 2:
		var eye: Dictionary = eyes[n]
		var pull: Vector2 = (gaze * 0.36 - eye.at) * 150.0 - eye.speed * 6.0
		eye.speed += pull * delta + jolt * (1.0 if n else 0.8)
		eye.at += eye.speed * delta
		if eye.at.length() > 0.44:
			var out: Vector2 = eye.at.normalized()
			eye.at = out * 0.44
			eye.speed -= 1.5 * out * maxf(0.0, eye.speed.dot(out))
		eye.pupil.position = Vector3(eye.at.x, eye.at.y, sqrt(1.0 - eye.at.length_squared()) - 0.03)
		eye.pupil.rotation = Vector3(-eye.at.y, eye.at.x, 0)
		var down := maxf(closed, droop * (0.75 + 0.5 * n))
		eye.lid.rotation.x = lerpf(-0.45, 1.45, down)
		eye.glint.visible = down < 0.4
	red.set_shader_parameter("tint", Color(0.02, 0.0, 0.0).lerp(Color(0.95, 0.08, 0.04), minf(1.0, flash * 2.5)))
	red.set_shader_parameter("glow", 1.2 * flash)
	var gap := 0.035 + 0.21 * open
	var w := wide * (1.0 - 0.10 * open)
	lips.material_override.set_shader_parameter("open", Vector2(w, gap))
	inside.scale = Vector3(w * 0.96, gap * 0.95, 0.03)
	tongue.scale = Vector3(w * 0.55, gap * 0.42, 0.03)
	tongue.position.y = inside.position.y - gap * 0.5
	teeth.scale = Vector3(w * 0.62, gap * 0.26, 0.02)
	teeth.position.y = inside.position.y + gap * 0.66
	teeth.visible = open > 0.12
