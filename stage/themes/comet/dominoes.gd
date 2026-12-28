extends RefCounted
## A long line of dominoes on a quay. It falls word by word, and what lies there at the end of the line is a comet.

const Ages := preload("res://themes/comet/ages.gd")
const TALL := 0.064          ## A piece, in heights of the window,
const HALF := 0.019
const THICK := 0.011
const STEP := 0.040          ## and the way from one to the next.
const LEAN := 6.0            ## So many are falling at a time.
const FACES := [Rect2(0.34, 0, 0.31, 1), Rect2(0, 0, 0.31, 1), Rect2(0.70, 0.1, 0.25, 0.8)]   ## Black, bright, edge.

var wide := 0.0
var spots: Array[Vector4] = []          ## Where each stands on the ground, and which way it falls.
var order: Array = []                   ## From the farthest to the nearest.
var down: PackedFloat32Array = []       ## How far each has fallen.
var _points: PackedVector2Array = []
var _uvs: PackedVector2Array = []
var _colors: PackedColorArray = []
var _corners: PackedInt32Array = []

func _init(wide_: float) -> void:
	wide = wide_
	var line := _figure()
	var left := 0.0
	for k in line.size() - 1:
		var way := line[k + 1] - line[k]
		while left < way.length():
			var dir := way.normalized()
			spots.append(Vector4(line[k].x + dir.x * left, line[k].y + dir.y * left, dir.x, dir.y))
			left += STEP
		left -= way.length()
	order = range(spots.size())
	order.sort_custom(func(a, b): return spots[a].y - a * 0.0001 > spots[b].y - b * 0.0001)
	down.resize(spots.size())
	down.fill(-1.0)
	_points.resize(spots.size() * 12)
	_uvs.resize(spots.size() * 12)
	_colors.resize(spots.size() * 12)
	for n in spots.size() * 3:
		_corners.append_array([n * 4, n * 4 + 1, n * 4 + 2, n * 4, n * 4 + 2, n * 4 + 3])

## The line on the ground: along the upper edge of the tail, round the star, back below, and through the middle to its heart.
func _figure() -> PackedVector2Array:
	var line := PackedVector2Array()
	var heart := Vector2(wide - 0.27, 0.28)
	var strand := func(x: float, from: float, to: float) -> Vector2:
		var u := (x - 0.06) / (heart.x - 0.21)
		return Vector2(x, lerpf(from, to, u) + 0.022 * sin(x * 8.0) * (1.0 - u))
	for k in 25:
		line.append(strand.call(lerpf(0.06, heart.x - 0.15, k / 24.0), 0.56, 0.46))
	for k in 9:
		line.append(heart + Vector2(0.19, 0.30) * Vector2.from_angle(PI * (4 - k) / 5) * (1.0 if k % 2 == 0 else 0.42))
	for k in 25:
		line.append(strand.call(lerpf(heart.x - 0.15, 0.06, k / 24.0), 0.0, 0.10))
	for k in 25:
		line.append(strand.call(lerpf(0.05, heart.x, k / 24.0), 0.28, 0.28))
	return line

## `front`: how much of the line has fallen, `up`: how much of the last figure stands again, both 0 to 1.
func fall(front: float, up: float) -> void:
	var all := spots.size() + LEAN
	for place in order.size():
		var n: int = order[place]
		var now := maxf(clampf((front * all - n) / LEAN, 0, 1), clampf((n - up * all) / LEAN, 0, 1))
		if now != down[n]:
			down[n] = now
			_shape(place, n, now)

## A place in the window for a place on the ground and a height over it. One looks from above, and a little from the right.
static func _seen(x: float, z: float, y: float) -> Vector2:
	return Vector2(x + 0.30 * (z - 0.27), -0.02 - 0.35 * z - 0.93 * y)

func _shape(place: int, n: int, now: float) -> void:
	var it := spots[n]
	var turn := now * now * 1.33
	var up := Vector3(it.z * sin(turn), it.w * sin(turn), cos(turn)) * TALL       # Along x, z and y.
	var front := Vector3(it.z * cos(turn), it.w * cos(turn), -sin(turn))
	var side := Vector3(-it.w, it.z, 0) * HALF
	var foot := Vector3(it.x, it.y, 0) + (Vector3(it.z, it.w, 0) - front) * THICK * 0.5
	var ahead := front.x * 0.30 - front.y + front.z * 0.376 > 0
	var near := side if side.x * 0.30 - side.y > 0 else -side
	var face := foot + (front * THICK if ahead else Vector3.ZERO)
	var lit := Color(0, 1.0 + 0.15 * now, 0.5 * sin(PI * now) + 0.22 * now)
	_quad(place * 3, [foot + near, foot + near + front * THICK, foot + near + front * THICK + up, foot + near + up], FACES[2], Color(0, 0.55, 0.3 * sin(PI * now)))
	_quad(place * 3 + 1, [face - side, face + side, face + side + up, face - side + up], FACES[1 if now > 0.35 else 0], lit)
	_quad(place * 3 + 2, [foot + up - side, foot + up + side, foot + up + side + front * THICK, foot + up - side + front * THICK], FACES[2], lit)

func _quad(n: int, corners: Array, face: Rect2, color: Color) -> void:
	for k in 4:
		_points[n * 4 + k] = _seen(corners[k].x, corners[k].y, corners[k].z)
		_uvs[n * 4 + k] = face.position + face.size * [Vector2(0, 1), Vector2(1, 1), Vector2(1, 0), Vector2(0, 0)][k]
		_colors[n * 4 + k] = color

## Paint quay and pieces, on a floor at `floor_`, in a scene `tall` high.
func paint(canvas: CanvasItem, floor_: float, tall: float, role: float) -> void:
	canvas.draw_set_transform(Vector2(0, floor_), 0, Vector2(tall, tall))
	canvas.draw_texture_rect(Ages.picture("1605-quay"), Rect2(-0.05, -0.235, wide + 0.1, 0.30), false, Color(role, 1.0, 0))
	var colors := _colors
	if role > 0:
		colors = _colors.duplicate()
		for k in colors.size():
			colors[k].r = role
	RenderingServer.canvas_item_add_triangle_array(canvas.get_canvas_item(), _corners, _points, colors, _uvs, PackedInt32Array(), PackedFloat32Array(), Ages.picture("1605-domino").get_rid())
	canvas.draw_set_transform(Vector2.ZERO)
