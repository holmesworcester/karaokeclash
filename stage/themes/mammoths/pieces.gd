extends RefCounted
## Puts the drawn pieces on a sheet: flat ones, long ones that bend, ropes, and what is written by hand.
## Everything is in units: a hundredth of a mammoth's height at the shoulder. A window is 278 high.

const HOME := "res://themes/mammoths/"
const RED := Color(0.70, 0.10, 0.06)     ## The pencil that shows which way a thing moves.
const INK := Color(0.125, 0.085, 0.075)
const CREW := Vector2(192, 210)          ## One frame of the crew, in the picture.
const NONE := Color(0, 0, 0, 1)          ## A tint is [more color, farther back, faded, there].
static var picture: ImageTexture
static var washes: ImageTexture
static var _spots := {}

var on: CanvasItem
var world := Transform2D.IDENTITY

static func open() -> void:
	if picture:
		return
	picture = _load("pieces")
	washes = _load("washes")
	_spots = JSON.parse_string(FileAccess.get_file_as_string(HOME + "art/pieces.json"))

static func _load(name_: String) -> ImageTexture:
	var it := Image.load_from_file(ProjectSettings.globalize_path(HOME + "art/%s.webp" % name_))
	it.generate_mipmaps()
	return ImageTexture.create_from_image(it)

static func place(at: Vector2, turn := 0.0, size := Vector2.ONE) -> Transform2D:
	return Transform2D(turn, size, 0.0, at)

static func far(much := 1.0) -> Color:
	return Color(0, much, 0, 1)

static func lit(much: float) -> Color:
	return Color(clampf(much, 0, 1), 0, 0, 1)

func put(name_: String, where: Transform2D, tint := NONE) -> void:
	var s: Array = _spots[name_]
	on.draw_set_transform_matrix(world * where)
	on.draw_texture_rect_region(picture, Rect2(s[4], s[5], s[2] / s[6], s[3] / s[6]), Rect2(s[0], s[1], s[2], s[3]), tint)

## Part of a piece that repeats along x, from `a` to `b` with its start moved by `slide`.
func tile(name_: String, a: float, b: float, y: float, every: float, slide := 0.0, tint := NONE) -> void:
	var s: Array = _spots[name_]
	var px: float = s[6]
	on.draw_set_transform_matrix(world * place(Vector2(0, y)))
	for k in range(floori((a - slide) / every), ceili((b - slide) / every)):   # Counted: adding up lengths can stand still.
		var start := slide + k * every
		var x := maxf(a, start)
		var long := minf(b, start + every) - x
		var lap := 0.8 * float(x == start and x > a)     # The filter thins the edge of a picture: cover it.
		if long > 0.01:
			on.draw_texture_rect_region(picture, Rect2(x - lap, s[5], long + lap, s[3] / px), Rect2(s[0] + (x - start) * px, s[1], long * px, s[3]), tint)

## A piece drawn straight along y, bent to follow `spine`, whose points are in units of `where`.
func bend(name_: String, where: Transform2D, spine: PackedVector2Array, tint := NONE, from := 0.0) -> void:
	var s: Array = _spots[name_]
	var n := spine.size()
	var points := PackedVector2Array()
	var maps := PackedVector2Array()
	var whole := picture.get_size()
	var half: float = s[2] / s[6] / 2
	var left := Vector2(s[0], 0) / whole
	var right := Vector2(s[0] + s[2], 0) / whole
	var top: float = s[1]
	var end: float = s[5] + s[3] / s[6]
	var y := from
	var first := (spine[1] - spine[0]).normalized()
	_row(points, maps, spine[0] + first * (s[5] - from), first, half, left, right, top / whole.y)
	for k in n:
		var way := (spine[mini(k + 1, n - 1)] - spine[maxi(k - 1, 0)]).normalized()
		if k > 0:
			y += spine[k].distance_to(spine[k - 1])
		_row(points, maps, spine[k], way, half, left, right, (top + (minf(y, end) - s[5]) * s[6]) / whole.y)
	var last := (spine[n - 1] - spine[n - 2]).normalized()
	_row(points, maps, spine[n - 1] + last * maxf(0, end - y), last, half, left, right, (top + s[3]) / whole.y)
	_mesh(where, points, maps, n + 2, 2, tint)

func _row(points: PackedVector2Array, maps: PackedVector2Array, at: Vector2, way: Vector2, half: float, left: Vector2, right: Vector2, v: float) -> void:
	var side := way.orthogonal() * half     # To the right, when the way is down.
	points.append(at - side)
	points.append(at + side)
	maps.append(Vector2(left.x, v))
	maps.append(Vector2(right.x, v))

## A flat piece as a net of points, each moved by `push(point) -> Vector2`.
func net(name_: String, where: Transform2D, rows: int, push: Callable, tint := NONE) -> void:
	var s: Array = _spots[name_]
	var points := PackedVector2Array()
	var maps := PackedVector2Array()
	var whole := picture.get_size()
	const ACROSS := 7
	for r in rows:
		for c in ACROSS:
			var f := Vector2(c / (ACROSS - 1.0), r / (rows - 1.0))
			var p := Vector2(s[4], s[5]) + f * Vector2(s[2], s[3]) / float(s[6])
			points.append(p + push.call(p))
			maps.append((Vector2(s[0], s[1]) + f * Vector2(s[2], s[3])) / whole)
	_mesh(where, points, maps, rows, ACROSS, tint)

func _mesh(where: Transform2D, points: PackedVector2Array, maps: PackedVector2Array, rows: int, across: int, tint: Color) -> void:
	var order := PackedInt32Array()
	for r in rows - 1:
		for c in across - 1:
			var k := r * across + c
			order.append_array([k, k + 1, k + across, k + 1, k + across + 1, k + across])
	on.draw_set_transform_matrix(world * where)
	RenderingServer.canvas_item_add_triangle_array(on.get_canvas_item(), order, points, PackedColorArray([tint]), maps, PackedInt32Array(), PackedFloat32Array(), picture.get_rid())

## A rope, or anything else that repeats along a line: `slide` moves the picture along it.
func line(name_: String, points: PackedVector2Array, every: float, slide := 0.0, wide := 1.0, tint := NONE, thin := 1.0) -> void:
	var s: Array = _spots[name_]
	var px: float = s[6]
	var whole := picture.get_size()
	var half: float = s[2] / px / 2 * wide
	var left: float = s[0] / whole.x
	var right: float = (s[0] + s[2]) / whole.x
	var long := 0.0
	for k in range(1, points.size()):
		long += points[k].distance_to(points[k - 1])
	var gone := 0.0
	on.draw_set_transform_matrix(world)
	for k in range(1, points.size()):
		var a := points[k - 1]
		var b := points[k]
		var far_ := a.distance_to(b)
		if far_ < 0.001:
			continue
		var way := (b - a) / far_
		var before := (points[k - 1] - points[k - 2]).normalized() if k > 1 else way
		var after := (points[k + 1] - points[k]).normalized() if k + 1 < points.size() else way
		var side_a := (before + way).normalized().orthogonal() * half
		var side_b := (way + after).normalized().orthogonal() * half
		for n in range(floori((gone - slide) / every), ceili((gone + far_ - slide) / every)):
			var start := slide + n * every - gone
			var t := maxf(0, start)
			var step := minf(far_, start + every) - t
			var from := t - start
			if step <= 0.001:
				continue
			var u := t / far_
			var v := (t + step) / far_
			var wa := lerpf(1.0, thin, (gone + t) / long)
			var wb := lerpf(1.0, thin, (gone + t + step) / long)
			var top: float = (s[1] + from * px) / whole.y
			var low: float = (s[1] + (from + step) * px) / whole.y
			var p := a.lerp(b, u)
			var q := a.lerp(b, v)
			var sp := side_a.lerp(side_b, u) * wa
			var sq := side_a.lerp(side_b, v) * wb
			on.draw_primitive(PackedVector2Array([p - sp, p + sp, q + sq, q - sq]), PackedColorArray([tint, tint, tint, tint]),
				PackedVector2Array([Vector2(left, top), Vector2(right, top), Vector2(right, low), Vector2(left, low)]), picture)
		gone += far_

## A strip of paper `wide` units long, from its left end.
func slip(at: Vector2, wide: float) -> void:
	var s: Array = _spots.slip
	var px: float = s[6]
	const END := 8.0
	on.draw_set_transform_matrix(world * place(at))
	var from: float = s[2] / px - END
	for it in [[0.0, END, 0.0, END], [END, wide - 2 * END, END, from - END], [wide - END, END, from, END]]:
		on.draw_texture_rect_region(picture, Rect2(it[0], s[5], it[1], s[3] / px), Rect2(s[0] + it[2] * px, s[1], it[3] * px, s[3]), NONE)

func crew(frame: int, where: Transform2D, tint := NONE) -> void:
	var s: Array = _spots.crew
	on.draw_set_transform_matrix(world * where)
	on.draw_texture_rect_region(picture, Rect2(-16, -32, 32, 35), Rect2(Vector2(s[0], s[1]) + Vector2(frame % 9, frame / 9) * CREW, CREW), tint)

## Red pencil: an arrow that draws itself from 0 to 1.
func arrow(points: PackedVector2Array, drawn: float, alpha: float, wide := 1.5) -> void:
	alpha *= smoothstep(0.15, 0.4, drawn)     # A head without a shaft is only a stray mark.
	if alpha <= 0.01:
		return
	var many := maxi(2, ceili(drawn * (points.size() - 1)) + 1)
	var part := points.slice(0, many)
	var color := Color(RED, alpha)
	on.draw_set_transform_matrix(world)
	on.draw_polyline(part, color, wide, true)
	var tip := part[many - 1]
	var way := (tip - part[maxi(0, many - 3)]).normalized()
	for side in [-1, 1]:
		on.draw_line(tip + way * 1.0, tip - way.rotated(side * 0.55) * 8.0, color, wide, true)

## Red pencil round something.
func circle(at: Vector2, radii: Vector2, drawn: float, alpha: float) -> void:
	var points := PackedVector2Array()
	for k in int(30 * drawn) + 2:
		points.append(at + Vector2.from_angle(-1.9 + k * TAU / 28) * radii * (1 + 0.003 * k))
	on.draw_set_transform_matrix(world)
	on.draw_polyline(points, Color(RED, alpha), 1.5, true)

## A line of ink.
func stroke(points: PackedVector2Array, wide: float, alpha := 1.0) -> void:
	on.draw_set_transform_matrix(world)
	on.draw_polyline(points, Color(INK, alpha), wide, true)

func long(font: Font, words: String, high: float) -> float:
	var px := _points(high)
	return font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / world.get_scale().y

func _points(high: float) -> int:
	return maxi(6, roundi(high * world.get_scale().y))

## Small lettering, from its left end. It is not a lyric, a cue or praise.
func write(font: Font, words: String, at: Vector2, high: float, color := INK, mirrored := false) -> void:
	on.draw_set_transform_matrix(Transform2D(0, Vector2(-1 if mirrored else 1, 1), 0, world * at))
	on.draw_string(font, Vector2.ZERO, words, HORIZONTAL_ALIGNMENT_LEFT, -1, _points(high), color)
