extends RefCounted
## Builds one mesh out of many solids, so that a whole car or a kitten is a single draw. Every point also
## carries the number of what it is made of (UV2.x) and one more number for its shader (UV2.y).

var points := PackedVector3Array()
var normals := PackedVector3Array()
var colors := PackedColorArray()
var stuff := PackedVector2Array()
var order := PackedInt32Array()
var paint := Color.WHITE
var made_of := 0
var also := 0.0

func mesh() -> ArrayMesh:
	var it := ArrayMesh.new()
	var lists := []
	lists.resize(Mesh.ARRAY_MAX)
	lists[Mesh.ARRAY_VERTEX] = points
	lists[Mesh.ARRAY_NORMAL] = normals
	lists[Mesh.ARRAY_COLOR] = colors
	lists[Mesh.ARRAY_TEX_UV2] = stuff
	lists[Mesh.ARRAY_INDEX] = order
	it.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, lists)
	return it

func dot(at: Vector3, out: Vector3) -> int:
	points.append(at)
	normals.append(out)
	colors.append(paint)
	stuff.append(Vector2(made_of, also))
	return points.size() - 1

## A net of `wide` by `high` points that were just put down, row by row, from `first` on.
func net(first: int, wide: int, high: int, turned := false) -> void:
	for y in high - 1:
		for x in wide - 1:
			var a := first + y * wide + x
			var b := a + 1
			var c := a + wide
			var d := c + 1
			if turned:
				order.append_array([a, c, b, b, c, d])
			else:
				order.append_array([a, b, c, b, d, c])

## Six nets that make a cube of points, each handed to `bend(on the cube) -> [place, out]`.
func cube(bend: Callable, across: int, up: int, along: int) -> void:
	for side in [[Vector3.RIGHT, Vector3.BACK, Vector3.UP, across, along], [Vector3.RIGHT, Vector3.FORWARD, Vector3.DOWN, across, along],
			[Vector3.FORWARD, Vector3.UP, Vector3.RIGHT, along, up], [Vector3.BACK, Vector3.UP, Vector3.LEFT, along, up],
			[Vector3.RIGHT, Vector3.UP, Vector3.BACK, across, up], [Vector3.LEFT, Vector3.UP, Vector3.FORWARD, across, up]]:
		var first := points.size()
		var w: int = side[3] + 1
		var h: int = side[4] + 1
		for y in h:
			for x in w:
				var got: Array = bend.call(side[2] + side[0] * _even(x, w) + side[1] * _even(y, h))
				dot(got[0], got[1])
		net(first, w, h, (side[0] as Vector3).cross(side[1]).dot(side[2]) > 0)

## From -1 to 1, closer together near the ends, where the edges are round.
static func _even(k: int, n: int) -> float:
	var t := 2.0 * k / (n - 1) - 1.0
	return lerpf(t, sin(t * PI / 2), 0.6)

## A block with round edges: 2 is an egg, 4 a cushion, 12 a crate.
func block(at: Vector3, half: Vector3, round_ := 5.0, turn := Basis.IDENTITY, fine := 8) -> void:
	cube(func(c: Vector3) -> Array:
		var a := c.abs()
		var q := c / pow(pow(a.x, round_) + pow(a.y, round_) + pow(a.z, round_), 1.0 / round_)
		var b := q.abs()
		var out := Vector3(signf(q.x) * pow(b.x, round_ - 1) / half.x, signf(q.y) * pow(b.y, round_ - 1) / half.y, signf(q.z) * pow(b.z, round_ - 1) / half.z)
		return [at + turn * (q * half), (turn * out).normalized()], fine, fine, fine)

## A pipe along a path. `thick` is one radius, or one for each point.
func pipe(path: PackedVector3Array, thick, sides := 8, close := false) -> void:
	var first := points.size()
	var side := Vector3.ZERO
	var n := path.size()
	for k in n:
		var way := (path[(k + 1) % n if close else mini(k + 1, n - 1)] - path[(k - 1 + n) % n if close else maxi(k - 1, 0)]).normalized()
		if side == Vector3.ZERO:
			side = way.cross(Vector3.UP if absf(way.y) < 0.9 else Vector3.RIGHT).normalized()
		side = (side - way * side.dot(way)).normalized()
		var up := way.cross(side)
		var r: float = thick if thick is float else thick[k]
		for s in sides + 1:
			var a := TAU * s / sides
			var out := side * cos(a) + up * sin(a)
			dot(path[k] + out * r, out)
	net(first, sides + 1, n, true)
	if close:
		for s in sides:
			var a := first + (n - 1) * (sides + 1) + s
			order.append_array([a, first + s, a + 1, a + 1, first + s, first + s + 1])

## Turned on a lathe about the x axis. `shape` is a list of (x, radius), and its outside is to the right of the way it
## runs: from the middle of a face outwards, and over a rim from +x to -x.
func turned(shape: PackedVector2Array, sides := 32, at := Vector3.ZERO) -> void:
	for k in shape.size() - 1:   # A crease at every point: metal and tires have them.
		var a := shape[k]
		var b := shape[k + 1]
		var out := Vector2(b.y - a.y, a.x - b.x).normalized()
		var first := points.size()
		for p in [a, b]:
			for s in sides + 1:
				var way := Vector3(0, sin(TAU * s / sides), cos(TAU * s / sides))
				dot(at + Vector3(p.x, 0, 0) + way * p.y, Vector3(out.x, 0, 0) + way * out.y)
		net(first, sides + 1, 2, true)

## A flat plate from four corners, seen from the side where they run against the clock.
func plate(a: Vector3, b: Vector3, c: Vector3, d: Vector3) -> void:
	var out := (b - a).cross(c - a).normalized()
	var first := dot(a, out)
	dot(b, out)
	dot(c, out)
	dot(d, out)
	order.append_array([first, first + 2, first + 1, first, first + 3, first + 2])

## Another set of solids, somewhere else.
func add(other, where: Transform3D) -> void:
	var first := points.size()
	points.append_array(where * other.points)
	normals.append_array(Transform3D(where.basis.orthonormalized(), Vector3.ZERO) * other.normals)
	colors.append_array(other.colors)
	stuff.append_array(other.stuff)
	var flip := where.basis.determinant() < 0
	for k in range(0, other.order.size(), 3):
		if flip:
			order.append_array([first + other.order[k], first + other.order[k + 2], first + other.order[k + 1]])
		else:
			order.append_array([first + other.order[k], first + other.order[k + 1], first + other.order[k + 2]])
