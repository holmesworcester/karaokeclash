extends RefCounted
## The comet: a picture bent along the way it has come.

const HEAD := 0.883       ## Where the head is in the picture, from the end of the tail.
const NECK := 0.76       ## Where the tail begins. What is ahead of it keeps its shape.
const PARTS := 22

## Paint it. `spot` answers where the comet was, `d` points of the screen behind its head, and `clear` how clear it is there.
static func paint(canvas: CanvasItem, picture: Texture2D, spot: Callable, long: float, wide: float, color: Color, clear := func(_at): return 1.0) -> void:
	var points := PackedVector2Array()
	var uvs := PackedVector2Array()
	var colors := PackedColorArray()
	var corners := PackedInt32Array()
	for k in PARTS + 1:
		var u := 1.0 - float(k) / PARTS
		var d := (HEAD - maxf(u, NECK)) * wide * 4 + maxf(0, NECK - u) / NECK * long
		var here: Vector2 = spot.call(d)
		var ahead: Vector2 = spot.call(d - wide * 0.15) - here
		var behind: Vector2 = here - spot.call(d + wide * 0.15)
		# In a tight turn it is no wider than the turn allows, or it would fold over itself.
		var room: float = wide * 0.15 / maxf(absf(behind.angle_to(ahead)), 0.01)
		var side: Vector2 = (ahead + behind).normalized().orthogonal() * minf(wide / 2, room * 0.8)
		var seen: float = color.a * smoothstep(0.0, 0.35, u) * clear.call(here)
		for s in 2:
			points.append(here + side * (1 if s == 0 else -1))
			uvs.append(Vector2(u, s))
			colors.append(Color(color, seen))
		if k > 0:
			var n := k * 2
			corners.append_array([n - 2, n - 1, n, n - 1, n + 1, n])
	RenderingServer.canvas_item_add_triangle_array(canvas.get_canvas_item(), corners, points, colors, uvs, PackedInt32Array(), PackedFloat32Array(), picture.get_rid())

## A way from one home to another that leaves and arrives in the direction of flight.
static func way(a: Vector2, b: Vector2, dir: Vector2, bend: float, long: float) -> PackedVector2Array:
	var line := PackedVector2Array([a - dir * long])
	for k in 41:
		line.append(a.bezier_interpolate(a + dir * bend, b - dir * bend, b, k / 40.0))
	line.append(b + dir * long)
	return line

static func length(line: PackedVector2Array) -> float:
	var sum := 0.0
	for k in line.size() - 1:
		sum += line[k].distance_to(line[k + 1])
	return sum

static func along(line: PackedVector2Array, far: float) -> Vector2:
	var left := far
	for k in line.size() - 1:
		var step := line[k].distance_to(line[k + 1])
		if left <= step or k == line.size() - 2:
			return line[k].lerp(line[k + 1], left / maxf(step, 0.001))
		left -= step
	return line[-1]
