extends "res://themes/hotornot/cast/guest.gd"
## The fern beside the stage. It has heard everything, and it cannot leave.

var leaf: ShaderMaterial

func build() -> void:
	swing = 0.3
	stand = 0.80
	var clay := paint(Color(0.78, 0.36, 0.20), {gloss = 0.22, PRINT = "c *= .84 + .24 * grain(vec2(atan(at.x, at.z) * 4., at.y * 7.));"})
	var book := Shape.keep("book", func() -> Mesh: return Shape.block(Vector3(0.95, 0.13, 0.6), 0.03))
	for n in 3:
		Shape.solid(self, book, paint([Color(0.93, 0.84, 0.52), Color(0.55, 0.60, 0.66), Color(0.86, 0.86, 0.84)][n]), Vector3([0.05, -0.05, 0.03][n], 0.13 + 0.26 * n, 0), Vector3([1.0, 0.97, 0.93][n], 1, 1), Vector3(0, [0.12, -0.10, 0.05][n], 0))
	Shape.solid(body, Shape.keep("pot", func() -> Mesh: return Shape.turned([Vector2(0, 0), Vector2(0.60, 0), Vector2(0.64, 0.03), Vector2(0.84, 1.08), Vector2(0.94, 1.08), Vector2(0.97, 1.11), Vector2(0.985, 1.30), Vector2(0.95, 1.34), Vector2(0.86, 1.34), Vector2(0.82, 1.24), Vector2(0, 1.24)])), clay)
	leaf = paint(Color(0.24, 0.55, 0.16), {gloss = 0.35, HEAD = "uniform vec3 blow; uniform float lift;", BEND = "float far = UV.x; VERTEX += (blow + vec3(.05 * sin(t + UV.y * 40.), 0., 0.)) * far * far; VERTEX.y += lift * far * (1. - .5 * far);",
		PRINT = "c *= COLOR.rgb;"})
	var fronds := Shape.solid(body, Shape.keep("fern", _fronds), leaf, Vector3(0, 1.26, -0.05))
	fronds.extra_cull_margin = 2.0
	face.position = Vector3(0, 0.84, 0.86)
	face.rotation.x = 0.14
	face.build(tone, Color(0.66, 0.30, 0.17), 0.28, 0.38, 0.52, 0.22, -0.1)

## Each frond is a stalk that rises, bends over and carries two rows of leaves.
func _fronds() -> Mesh:
	var make := SurfaceTool.new()
	make.begin(Mesh.PRIMITIVE_TRIANGLES)
	var dice := RandomNumberGenerator.new()
	dice.seed = 5
	for f in 34:
		var a := TAU * (f * 0.618 + dice.randf() * 0.05)
		var front := maxf(0.0, sin(a))
		var steep := lerpf(0.5, 1.35, float(f) / 33) + 0.35 * front
		var way := Vector3(cos(a) * cos(steep) * 1.35, sin(steep), sin(a) * cos(steep) * 0.6)
		var long := dice.randf_range(1.15, 1.75) * (1.0 - 0.35 * front)
		var shade := dice.randf_range(0.75, 1.2)
		var points := []
		for s in 25:
			var u := s / 24.0
			points.append(way * long * u + Vector3(0, -0.85 * long * u * u * cos(steep) - 0.12 * u * u, 0))
		for s in range(3, 24):
			var u := s / 24.0
			var along: Vector3 = (points[s + 1] - points[s - 1]).normalized()
			var side := along.cross(Vector3(0, 0.45, 1)).normalized()
			var size := 0.30 * sin(PI * pow(u, 0.7)) + 0.03
			for k in [-1, 1]:
				_leaflet(make, points[s], (side * k + along * 0.35).normalized() * size, along * 0.042, u, shade * (0.85 if k < 0 else 1.1), f)
		for s in 24:
			_leaflet(make, points[s], points[s + 1] - points[s], Vector3(0.012, 0.006, 0), s / 24.0, shade * 0.7, f)
	return make.commit()

func _leaflet(make: SurfaceTool, root: Vector3, out: Vector3, half: Vector3, far: float, shade: float, f: int) -> void:
	var n := out.cross(half).normalized()
	if n.z + n.y < 0:
		n = -n
	var mid := root + out * 0.45
	for corner in [[root, 0.7], [mid + half, 1.0], [root + out, 1.25], [root, 0.7], [root + out, 1.25], [mid - half, 0.9]]:
		make.set_normal((n + Vector3(0, 0.3, 0.5)).normalized())
		make.set_uv(Vector2(far, f / 34.0))
		var c: float = shade * corner[1]
		make.set_color(Color(c, c, c * 0.9))
		make.add_vertex(corner[0])

func perform(beat: float, heat: float, voice: float, cheer: float) -> void:
	var t := fposmod(beat, 1.0)
	var side := -1.0 if posmod(floori(beat), 2) else 1.0
	leaf.set_shader_parameter("t", beat * 1.2)
	leaf.set_shader_parameter("blow", Vector3(0.30 * side * exp(-t * 2.6) * cos(t * 8.0) * heat, 0, 0))
	leaf.set_shader_parameter("lift", -0.35 * (1.0 - heat) + 0.16 * heat * exp(-t * 3.0) * cos(t * 9.0) + 0.25 * voice + 0.3 * cheer)
