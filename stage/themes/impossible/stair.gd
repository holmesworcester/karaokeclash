extends RefCounted
## A staircase that climbs all the way round and ends where it began. In the round it does not close: its last
## step is far above the first and exactly in front of it, seen from here.

const LONG := 6            ## Steps on each long flight, corner included.
const SHORT := 3
const SHIFT := LONG - SHORT
const STEPS := 2 * (LONG + SHORT)
const DEEP := 4.0          ## Of its walls, in steps.
static var TILT := atan(1 / sqrt(2.0))    ## How far one looks down on it: all three directions look alike from here.
static var RISE := SHIFT * sqrt(2.0) * tan(TILT) / STEPS   ## This, and only this, closes the loop.
static var _mesh: ArrayMesh

## The cell of a step, and the way on from it. Step STEPS is step 0 again, seen from here.
static func cell(k: int) -> Array:
	if k >= STEPS:
		var again := cell(k - STEPS)
		return [again[0] + Vector2i(SHIFT, SHIFT), again[1]]
	if k < LONG:
		return [Vector2i(0, k), 0]
	if k < 2 * LONG:
		return [Vector2i(k - LONG, LONG), 1]
	if k < 2 * LONG + SHORT:
		return [Vector2i(LONG, 3 * LONG - k), 2]
	return [Vector2i(LONG - (k - 2 * LONG - SHORT), SHIFT), 3]

## The middle of a step's top, from the middle of the well.
static func top(k: int) -> Vector3:
	var at: Vector2i = cell(k)[0]
	return Vector3(at.x + 0.5, (k + 1) * RISE, at.y + 0.5) - Vector3(3.0, 1.15, 4.5)

## As one looks at it.
static func view() -> Basis:
	return Basis(Vector3.RIGHT, TILT) * Basis(Vector3.UP, -PI / 4)

static func mesh() -> ArrayMesh:
	if _mesh:
		return _mesh
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for k in STEPS:
		var c := top(k)
		var here: Array = cell(k)
		_face(tool, c, Vector3.RIGHT, Vector3.BACK, Vector3.UP, k, 1.0, 0.0)
		for side: Vector3 in [Vector3.RIGHT, Vector3.BACK]:    # The other two are never seen.
			_face(tool, c + side * 0.5 + Vector3.DOWN * DEEP / 2, Vector3.UP.cross(side), Vector3.DOWN, side, k, DEEP, 2.0 if _inside(here, side) else 1.0)
	_mesh = tool.commit()
	return _mesh

## Whether a wall looks into the well.
static func _inside(here: Array, side: Vector3) -> bool:
	return (here[1] == 0 and side.x > 0) or (here[1] == 3 and side.z > 0)

## UV goes across and down in steps. UV2 is the step and what kind of face this is.
static func _face(tool: SurfaceTool, mid: Vector3, across: Vector3, down: Vector3, out: Vector3, k: int, long: float, kind: float) -> void:
	for corner in [[0, 0], [1, 0], [0, 1], [0, 1], [1, 0], [1, 1]]:
		tool.set_normal(out)
		tool.set_uv(Vector2(corner[0], corner[1] * long))
		tool.set_uv2(Vector2(k, kind))
		tool.add_vertex(mid + across * (corner[0] - 0.5) + down * (corner[1] - 0.5) * long)
