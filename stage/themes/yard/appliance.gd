extends RefCounted
## The object of devotion: a kitchen blender grown to lawn size, going far harder than
## anything should, with thick shake heaving in it and coming over the top.

const ART := {base = Vector2(240, 160), jar = Vector2(260, 300), lid = Vector2(210, 60)}
const INK := Color(0.23, 0.08, 0.20)
const FLAVORS := [Color(0.98, 0.33, 0.57), Color(0.98, 0.68, 0.14), Color(0.24, 0.74, 0.47), Color(0.33, 0.48, 0.97)]

var pictures := {}

func _init() -> void:
	for name_ in ART:
		var image := Image.new()
		image.load_svg_from_string(FileAccess.get_file_as_string("res://themes/liquefy/art/%s.svg" % name_), 2.0)
		image.generate_mipmaps()
		pictures[name_] = ImageTexture.create_from_image(image)

## Where it stands on the lawn.
static func spot(rect: Rect2, u: float) -> Vector2:
	return Vector2(rect.position.x + rect.size.x * 0.5, rect.end.y - 104 * u)

## Bigger in a window that is tall for its width, where there is sky to spare.
func _size(rect: Rect2, u: float) -> float:
	return u * 0.58 * clampf(rect.size.y / (540 * u), 1.0, 1.5)

func mouth(rect: Rect2, u: float) -> Vector2:
	return spot(rect, u) - Vector2(0, 430 * _size(rect, u))

## Violent: it jumps on every beat and never stops rattling in between.
func _body(stage, rect: Rect2, u: float, e: float) -> Transform2D:
	var t: float = stage.clock
	var at := spot(rect, u) + Vector2(sin(t * 57.0) * 9 + sin(t * 23.0) * 6, sin(t * 71.0) * 3) * u * e
	at.y -= absf(sin(PI * stage.beat)) * 30 * e * e * u
	return Transform2D(0.085 * e * sin(stage.beat * PI) + 0.03 * e * sin(t * 31.0), at)

func _jar(stage, rect: Rect2, u: float, e: float) -> Transform2D:
	return _body(stage, rect, u, e) * Transform2D(0.02 * e * sin(stage.clock * 43.0), Vector2(0, -146 * _size(rect, u)))

func _part(canvas: CanvasItem, name_: String, at: Vector2, pivot: Vector2, scale: float, turn := 0.0, tint := Color.WHITE) -> void:
	canvas.draw_set_transform(at, turn, Vector2.ONE * scale)
	canvas.draw_texture_rect(pictures[name_], Rect2(-pivot, ART[name_]), false, tint)
	canvas.draw_set_transform(Vector2.ZERO)

func paint_base(canvas: CanvasItem, stage, lane, rect: Rect2, u: float, e: float) -> void:
	var s := _size(rect, u)
	var body := _body(stage, rect, u, e)
	var foot := spot(rect, u)
	canvas.draw_set_transform(foot, 0, Vector2(1, 0.2))
	canvas.draw_circle(Vector2.ZERO, 150 * s, Color(0.1, 0.05, 0.1, 0.35))
	canvas.draw_set_transform(Vector2.ZERO)
	var jar := _jar(stage, rect, u, e)
	canvas.draw_set_transform_matrix(jar)
	canvas.draw_colored_polygon(PackedVector2Array([Vector2(-62, -2) * s, Vector2(-90, -268) * s, Vector2(90, -268) * s, Vector2(62, -2) * s]), Color(1, 1, 1, 0.22))
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
	_part(canvas, "base", body.origin, Vector2(120, 156), s, body.get_rotation(), lane.color.lerp(Color.WHITE, 0.55))

func paint_within(goo, stage, lane, rect: Rect2, u: float, e: float) -> void:
	var s := _size(rect, u)
	var color: Color = FLAVORS[lane.index]
	var t: float = stage.clock
	var half := func(h: float) -> float: return 58.0 + 26.0 * h / 266.0
	var tops := []
	for n in 17:
		var f := n / 16.0 * 2.0 - 1.0
		var h: float = 214 - 70 * e * (1.0 - f * f) + 24 * e * sin(t * 9.0 + f * 3.4) + 10 * sin(t * 15.0 - f * 7.0)
		tops.append(Vector2(f * half.call(h), -h) * s)
	goo.place(_jar(stage, rect, u, e))
	for n in 16:
		var left: float = (n / 8.0 - 1.0) * half.call(0.0) * s
		var right: float = ((n + 1) / 8.0 - 1.0) * half.call(0.0) * s
		goo.body(PackedVector2Array([Vector2(left, 0), tops[n], tops[n + 1], Vector2(right, 0)]), color)
	for n in tops.size():
		goo.blob(tops[n] + Vector2(0, 7 * s), (16 + 7 * sin(n * 2.7 + t * 8.0)) * s, color)
	for n in 7:
		goo.blob(tops[2 + n * 2] + Vector2(0, (-4 - 7 * sin(t * 11.0 + n)) * s), (11 + 5 * (n % 3)) * s, color.lerp(Color.WHITE, 0.6))
	goo.place()

func paint_glass(canvas: CanvasItem, stage, rect: Rect2, u: float, e: float) -> void:
	var s := _size(rect, u)
	var jar := _jar(stage, rect, u, e)
	_part(canvas, "jar", jar.origin, Vector2(120, 294), s, jar.get_rotation())
	var hop := maxf(0.0, sin(stage.beat * TAU)) * 60 * e * e
	_part(canvas, "lid", jar * (Vector2(0, -282 - hop) * s), Vector2(105, 40), s * 0.94, jar.get_rotation() + 0.3 * e * sin(stage.clock * 19.0))

## Over the lip, down the glass, onto the lawn; and every few bars, straight up.
func paint_without(goo, stage, lane, rect: Rect2, u: float, e: float) -> void:
	var s := _size(rect, u)
	var color: Color = FLAVORS[lane.index]
	var jar := _jar(stage, rect, u, e)
	var foot := spot(rect, u)
	for n in 9:
		goo.blob(jar * (Vector2(-88 + n * 22, -262 + 7 * sin(n * 2.3 + stage.bar * 3.0)) * s), (17 + 11 * absf(sin(n * 1.7))) * s, color)
	for n in 3:
		var age: float = fposmod(stage.bar * (0.55 + 0.13 * n) + n * 0.37 + lane.index * 0.2, 1.0)
		goo.drip(jar * (Vector2(-78 + n * 74, -262) * s), (150 + 60 * n) * s, (22 + 5 * (n % 2)) * s, age, color)
	for n in 11:
		goo.blob(foot + Vector2((n - 5) * 30, 4 + 5 * sin(n * 2.0)) * s, (27 - absf(n - 5) * 2.6) * s, color)
	var up: float = fposmod(stage.bar + lane.index * 0.5, 4.0)
	if up < 1.0:   # The eruption.
		var from := mouth(rect, u)
		var much := 1.0 - smoothstep(0.7, 1.0, up)
		for n in 40:
			var f := fposmod(up * 3.0 + n * 0.025, 1.0)
			var way := Vector2((n % 9 - 4) * 52 * f, -200 * f + 320 * f * f)
			goo.blob(from + way * u, (27 - 15 * f) * u * much, color)
