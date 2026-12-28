extends RefCounted
## Builds one solid out of rounded boxes and turned shapes. A shape is worked out once and then stamped.

const OWN := Color(1, 0, 1)      ## Stands for the color of the mic.
const SEAM := -2.0               ## A part with this for its `beat` has a line around its middle.
const LAMP := 100.0              ## A part's `beat` from here on is the number of a lamp.
static var _shapes := {}

var frame := Transform3D.IDENTITY  ## Where the next parts go.
var _points := PackedVector3Array()
var _normals := PackedVector3Array()
var _colors := PackedColorArray()
var _labels := PackedVector2Array()  ## UV: a place on the sheet of labels.
var _beats := PackedVector2Array()   ## UV2: x is a key's place in the ripple or a lamp, y is how high up the part it is.

## `more`: r (how round), gloss, slope (height of the front, of the back's), taper, label (Rect2 on the
## sheet, for the top), beat, turn (a Basis), steps.
func box(size: Vector3, at: Vector3, color: Color, more := {}) -> void:
	var r: float = minf(more.get("r", 0.06), size[size.min_axis_index()] * 0.499)
	_stamp(_box(size, r, more.get("slope", 1.0), more.get("taper", 0.0), more.get("steps", 1), more.get("foot", false)), at, color, more)

## A profile of [radius, height] points, turned around the upright axis.
func turned(profile: Array, at: Vector3, color: Color, more := {}) -> void:
	_stamp(_turned(profile, more.get("sides", 28)), at, color, more)

func _stamp(shape: Array, at: Vector3, color: Color, more: Dictionary) -> void:
	var place := frame * Transform3D(more.get("turn", Basis.IDENTITY), at)
	_points.append_array(place * shape[0])
	_normals.append_array(Transform3D(place.basis, Vector3.ZERO) * shape[1])
	var paint := PackedColorArray()
	paint.resize(shape[0].size())
	paint.fill(Color(color, more.get("gloss", 0.5)))
	_colors.append_array(paint)
	var label: Rect2 = more.get("label", Rect2())
	_labels.append_array(Transform2D(Vector2(label.size.x, 0), Vector2(0, label.size.y), label.position) * shape[2])
	_beats.append_array(Transform2D(0, Vector2(more.get("beat", -1.0), 0)) * shape[3])

func done() -> ArrayMesh:
	var mesh := ArrayMesh.new()
	if _points.is_empty():
		return mesh
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = _points
	parts[Mesh.ARRAY_NORMAL] = _normals
	parts[Mesh.ARRAY_COLOR] = _colors
	parts[Mesh.ARRAY_TEX_UV] = _labels
	parts[Mesh.ARRAY_TEX_UV2] = _beats
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return mesh

## A box whose edges are rounded, so that every one of them catches the light.
static func _box(size: Vector3, r: float, slope: float, taper: float, steps: int, foot: bool) -> Array:
	var name_ := [size, r, slope, taper, steps, foot]
	if _shapes.has(name_):
		return _shapes[name_]
	var half := size / 2
	var shape := _empty()
	for axis in 3:
		for side in [-1.0, 1.0]:
			var u := (axis + 1) % 3
			var v := (axis + 2) % 3
			var across := _stops(half[u], r, steps)
			var up := _stops(half[v], r, steps)
			var grid := []
			for b in up:
				for a in across:
					var p := Vector3.ZERO
					p[axis] = side * half[axis]
					p[u] = a
					p[v] = b
					var core := p.clamp(-half + Vector3.ONE * r, half - Vector3.ONE * r)
					var n := (p - core).normalized()
					var at := core + n * r
					var high := (at.y + half.y) / size.y
					# A wedge: lower at the front than at the back.
					var tall := lerpf(1.0, slope, (at.z + half.z) / size.z)
					var lean := (at.y + half.y) * (slope - 1.0) / size.z
					n = Vector3(n.x, n.y / tall, n.z - n.y * lean / tall)
					# A keycap: narrower at the top than at the foot.
					var thin := 1.0 - taper * high
					n.y += (at.x * n.x + at.z * n.z) * taper / size.y
					var spot := Vector2(at.x / size.x + 0.5, at.z / size.z + 0.5) if axis == 1 and side > 0 else Vector2.ZERO
					grid.append([Vector3(at.x * thin, (at.y + half.y) * tall - half.y, at.z * thin), n.normalized(), spot, Vector2(0, high)])
			var wide := across.size()
			for row in up.size() - 1:
				for col in wide - 1:
					var k := row * wide + col
					if taper > 0.0 and not foot and maxf(grid[k][3].y, maxf(grid[k + wide][3].y, grid[k + 1][3].y)) < 1.01 * r / size.y:
						continue  # Nobody sees the foot of a key, unless it flies.
					_quad(shape, grid[k], grid[k + 1], grid[k + wide + 1], grid[k + wide])
	_shapes[name_] = shape
	return shape

## Where the rows of points run: close together on the round edge, and none between.
static func _stops(half: float, r: float, steps: int) -> Array:
	var stops := []
	for k in range(steps, -1, -1):
		stops.append(-(half - r) - r * tan(PI / 4 * k / steps))
	for k in steps + 1:
		stops.append(half - r + r * tan(PI / 4 * k / steps))
	return stops

static func _turned(profile: Array, sides: int) -> Array:
	var name_ := [profile, sides]
	if _shapes.has(name_):
		return _shapes[name_]
	var shape := _empty()
	var low: float = profile.reduce(func(m, p): return minf(m, p[1]), INF)
	var tall: float = maxf(0.001, profile.reduce(func(m, p): return maxf(m, p[1]), -INF) - low)
	for k in profile.size() - 1:
		var a: Array = profile[k]
		var b: Array = profile[k + 1]
		var out := Vector2(b[1] - a[1], a[0] - b[0]).normalized()
		for side in sides:
			var ring := []
			for pair in [[a, side], [b, side], [b, side + 1], [a, side + 1]]:
				var way := Vector2.from_angle(TAU * pair[1] / sides)
				ring.append([Vector3(way.x * pair[0][0], pair[0][1], way.y * pair[0][0]), Vector3(way.x * out.x, out.y, way.y * out.x), Vector2.ZERO, Vector2(0, (pair[0][1] - low) / tall)])
			_quad(shape, ring[0], ring[1], ring[2], ring[3])
	_shapes[name_] = shape
	return shape

static func _empty() -> Array:
	return [PackedVector3Array(), PackedVector3Array(), PackedVector2Array(), PackedVector2Array()]

static func _quad(shape: Array, a: Array, b: Array, c: Array, d: Array) -> void:
	for three in [[a, b, c], [a, c, d]]:
		var flat: Vector3 = (three[0][0] - three[2][0]).cross(three[0][0] - three[1][0])
		if flat.length_squared() < 1e-14:
			continue
		if flat.dot(three[0][1] + three[1][1] + three[2][1]) < 0:
			three = [three[0], three[2], three[1]]
		for corner in three:
			for k in 4:
				shape[k].append(corner[k])
