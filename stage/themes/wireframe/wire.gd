extends RefCounted
## A thing made of lines. Each solid part leaves out the edges on its far side and hides what is behind it.

const TURNS := 48
var body := PackedVector3Array()    ## Upright cards that fill its solid parts: the middle of the foot, then of the top.
var wide := PackedFloat32Array()    ## Half the width at each of them.
var _always := PackedVector3Array()
var _edges := {}
var _seen := []
var _far: float
var _high: float

## `far` and `high` say where the eye usually is.
func _init(far := 24.0, high := 2.6) -> void:
	_far = far
	_high = high
	_seen.resize(TURNS)

## A line through these points, seen from every side.
func ink(points: Array, closed := false) -> RefCounted:
	for k in points.size() - (0 if closed else 1):
		_always.append(points[k])
		_always.append(points[(k + 1) % points.size()])
	return self

## A mark on a face, seen as long as the face is.
func mark(a: Vector3, b: Vector3, normal: Vector3) -> RefCounted:
	_edge(a, b, normal)
	return self

func bulk(foot: Vector3, top: Vector3, foot_wide: float, top_wide: float) -> RefCounted:
	body.append_array([foot, top])
	wide.append_array([foot_wide, top_wide])
	return self

static func _middle(points: Array) -> Vector3:
	return points.reduce(func(sum, p): return sum + p, Vector3.ZERO) / points.size()

static func _level(points: Array) -> bool:
	return points.all(func(p): return absf(p.y - points[0].y) < 0.01)

## A solid between two rings of corners.
func loft(low: Array, high: Array) -> RefCounted:
	var middle := _middle(low + high)
	if _level(low) and _level(high):
		var half := func(ring_: Array) -> float: return ring_.reduce(func(sum, p): return sum + p.distance_to(_middle(ring_)), 0.0) / ring_.size() * 0.8
		bulk(_middle(low), _middle(high), half.call(low), half.call(high))
	var faces := [low, high]
	for k in low.size():
		var n := (k + 1) % low.size()
		faces.append([low[k], low[n], high[n], high[k]])
	for face in faces:
		var normal := Vector3.ZERO
		for k in face.size():
			normal += face[k].cross(face[(k + 1) % face.size()])
		if normal.dot(face[0] - middle) < 0:
			normal = -normal
		for k in face.size():
			_edge(face[k], face[(k + 1) % face.size()], normal)
	return self

func _edge(a: Vector3, b: Vector3, normal: Vector3) -> void:
	if a.distance_to(b) < 0.01 or normal.length() < 0.0001:
		return
	var pair := [a.snappedf(0.01), b.snappedf(0.01)]
	pair.sort()
	_edges.get_or_add(pair, [a, b]).append(normal)

## What to draw for an eye at this angle around it, counted from its back.
func seen(angle: float) -> PackedVector3Array:
	var turn := posmod(roundi(angle / TAU * TURNS), TURNS)
	if _seen[turn] == null:
		var eye := Vector3(sin(turn * TAU / TURNS) * _far, _high, cos(turn * TAU / TURNS) * _far)
		var points := _always.duplicate()
		for edge in _edges.values():
			for n in range(2, edge.size()):
				if edge[n].dot(eye - edge[0]) > 0:
					points.append(edge[0])
					points.append(edge[1])
					break
		_seen[turn] = points
	return _seen[turn]

static func ring(n: int, r: float, y: float, turn := 0.0, deep := 1.0) -> Array:
	var points := []
	for k in n:
		var a := turn + TAU * k / n
		points.append(Vector3(cos(a) * r, y, sin(a) * r * deep))
	return points

func box(wide: float, tall: float, deep: float, at := Vector3.ZERO, top := 1.0) -> RefCounted:
	var rings := []
	for s in [Vector3(1, 0, 1), Vector3(top, 1, top)]:
		var corners := []
		for c in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
			corners.append(at + Vector3(c.x * wide / 2 * s.x, tall * s.y, c.y * deep / 2 * s.z))
		rings.append(corners)
	return loft(rings[0], rings[1])

## A side view, [z, y] and so on, pushed out from one x to another.
func slab(side: Array, left: float, right: float) -> RefCounted:
	return loft(side.map(func(p): return Vector3(left, p[1], p[0])), side.map(func(p): return Vector3(right, p[1], p[0])))

## A tube that points ahead.
func pipe(at: Vector3, r: float, long: float, sides := 6, end := 1.0) -> RefCounted:
	var rings := []
	for s in 2:
		rings.append(ring(sides, r * (end if s else 1.0), 0).map(func(p): return at + Vector3(p.x, p.z, -long * s)))
	return loft(rings[0], rings[1])
