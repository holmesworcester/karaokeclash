extends Object
## Meshes that the contestants are made of.

static var _kept := {}

## Meshes are made once and shared.
static func keep(name: String, make: Callable) -> Mesh:
	if not _kept.has(name):
		_kept[name] = make.call()
	return _kept[name]

static func solid(home: Node3D, mesh: Mesh, look: Material, at := Vector3.ZERO, scale := Vector3.ONE, turn := Vector3.ZERO) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	it.material_override = look
	it.transform = Transform3D(Basis.from_euler(turn) * Basis.from_scale(scale), at)
	home.add_child(it)
	return it

static func ball(r := 1.0) -> Mesh:
	return keep("ball%f" % r, func() -> Mesh:
		var m := SphereMesh.new()
		m.radius = r
		m.height = 2 * r
		m.radial_segments = 48
		m.rings = 24
		return m)

static func donut(inner: float, outer: float) -> Mesh:
	return keep("donut%f-%f" % [inner, outer], func() -> Mesh:
		var m := TorusMesh.new()
		m.inner_radius = inner
		m.outer_radius = outer
		m.rings = 48
		m.ring_segments = 14
		return m)

static func rod(top: float, bottom: float, tall: float, sides := 24) -> Mesh:
	return keep("rod%f-%f-%f-%d" % [top, bottom, tall, sides], func() -> Mesh:
		var m := CylinderMesh.new()
		m.top_radius = top
		m.bottom_radius = bottom
		m.height = tall
		m.radial_segments = sides
		return m)

## Turned on a lathe: a profile of (radius, height), from the foot up. Corners stay sharp.
static func turned(profile: Array, sides := 56) -> ArrayMesh:
	var make := SurfaceTool.new()
	make.begin(Mesh.PRIMITIVE_TRIANGLES)
	var ways := []
	for k in profile.size() - 1:
		var way: Vector2 = (profile[k + 1] - profile[k]).normalized()
		ways.append(Vector2(way.y, -way.x))
	for k in ways.size():
		var low: Vector2 = ways[k]
		var high: Vector2 = ways[k]
		if k > 0 and ways[k].dot(ways[k - 1]) > 0.88:
			low = (ways[k] + ways[k - 1]).normalized()
		if k + 1 < ways.size() and ways[k].dot(ways[k + 1]) > 0.88:
			high = (ways[k] + ways[k + 1]).normalized()
		for s in sides:
			var a := TAU * s / sides
			var b := TAU * (s + 1) / sides
			var put := func(angle: float, p: Vector2, n: Vector2) -> void:
				make.set_normal(Vector3(sin(angle) * n.x, n.y, cos(angle) * n.x))
				make.set_uv(Vector2(angle / TAU, p.y))
				make.add_vertex(Vector3(sin(angle) * p.x, p.y, cos(angle) * p.x))
			var foot: Vector2 = profile[k]
			var head: Vector2 = profile[k + 1]
			for corner in [[a, foot, low], [a, head, high], [b, head, high], [a, foot, low], [b, head, high], [b, foot, low]]:
				put.call(corner[0], corner[1], corner[2])
	return make.commit()

## A box with round edges. `half` is half its size.
static func block(half: Vector3, r: float) -> ArrayMesh:
	var make := SurfaceTool.new()
	make.begin(Mesh.PRIMITIVE_TRIANGLES)
	for side in 6:
		var out := Vector3.ZERO
		out[side / 2] = 1.0 if side % 2 == 0 else -1.0
		var across := Vector3(out.y + out.z, 0, -out.x) if side / 2 != 1 else Vector3.RIGHT
		var up := across.cross(-out)
		var wide := absf(across.dot(half))
		var tall := absf(up.dot(half))
		var xs := _steps(wide, r)
		var ys := _steps(tall, r)
		var put := func(x: float, y: float) -> void:
			var p: Vector3 = out * absf(out.dot(half)) + across * x + up * y
			var core := p.clamp(-half + Vector3.ONE * r, half - Vector3.ONE * r)
			var n := (p - core).normalized()
			make.set_normal(n)
			make.set_uv(Vector2(x / wide, -y / tall) * 0.5 + Vector2(0.5, 0.5))
			make.add_vertex(core + n * r)
		for i in xs.size() - 1:
			for j in ys.size() - 1:
				for c in [[0, 0], [0, 1], [1, 1], [0, 0], [1, 1], [1, 0]]:
					put.call(xs[i + c[0]], ys[j + c[1]])
	return make.commit()

static func _steps(half: float, r: float) -> Array:
	var steps := []
	for k in 5:
		steps.append(-half + r * k / 4.0)
	for k in 5:
		steps.append(half - r * (4 - k) / 4.0)
	return steps

## A curved, tapered strand, from a list of points.
static func strand(make: SurfaceTool, points: Array, r: float, shade: Color, sides := 4) -> void:
	for k in points.size() - 1:
		var way: Vector3 = (points[k + 1] - points[k]).normalized()
		var x := way.cross(Vector3(0.3, 0.2, 1)).normalized()
		var y := way.cross(x)
		for s in sides:
			for c in [[0, 0], [0, 1], [1, 1], [0, 0], [1, 1], [1, 0]]:
				var a: float = TAU * (s + c[0]) / sides
				var n: Vector3 = x * cos(a) + y * sin(a)
				var u: float = float(k + c[1]) / (points.size() - 1)
				make.set_normal(n)
				make.set_color(shade)
				make.set_uv(Vector2(0, u))
				make.add_vertex(points[k + c[1]] + n * r * (1.0 - u * u * 0.96))
