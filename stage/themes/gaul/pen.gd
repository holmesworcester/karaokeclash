extends RefCounted
## Cut-out drawings in one mic's color, brush strokes to join them, dust, stars and big lettering.

const Lyrics := preload("res://core/lyrics.gd")
const INK := Color("17100d")
const FINE := 2.0      ## Points of texture for each unit of a drawing.
static var _sources := {}
static var _plain := {}   ## Drawings without a mic's color, which all four windows share.
const LONG := 14       ## Steps along a limb.
static var _inked: Texture2D
static var _smooth: Texture2D
static var _soft: Texture2D
static var _across := PackedVector2Array()
static var _order := PackedInt32Array()

var on: CanvasItem
var own: Color
var deep: Color
var pale: Color
var dusk: Color        ## Behind the words.
var loud: Font
var coarse := false      ## Dust in fewer pieces, when the graphics chip has other work.
var _looks := {}
var _points := PackedVector2Array()

func _init(color: Color, font: Font) -> void:
	own = color
	deep = color.lerp(Color(0.16, 0.04, 0.16), 0.35)
	pale = color.lerp(Color.WHITE, 0.5)
	dusk = Color(color * color * 0.5, 1.0)
	loud = font
	_points.resize(LONG * 4)
	if _sources.is_empty():
		_weave()
		var home := ProjectSettings.globalize_path("res://themes/gaul/art")
		for file in DirAccess.get_files_at(home):
			if file.ends_with(".svg"):
				_sources[file.get_basename()] = FileAccess.get_file_as_string(home + "/" + file)
	for name_ in _sources:
		_looks[name_] = _drawn(name_)

func _drawn(name_: String) -> Array:
	var text: String = _sources[name_]
	var mine := text.contains("#00f00")
	if not mine and _plain.has(name_):
		return _plain[name_]
	for pair in [["#00f001", own], ["#00f002", deep], ["#00f003", pale]]:
		text = text.replace(pair[0], "#" + pair[1].to_html(false))
	var picture := Image.new()
	picture.load_svg_from_string(text, FINE)
	picture.generate_mipmaps()
	var box := text.get_slice('viewBox="', 1).get_slice('"', 0).split_floats(" ")
	var look := [ImageTexture.create_from_image(picture), Rect2(box[0], box[1], box[2], box[3])]
	if not mine:
		_plain[name_] = look
	return look

static func place(at: Vector2, turn := 0.0, size := Vector2.ONE) -> Transform2D:
	return Transform2D(turn, size, 0.0, at)

func put(name_: String, where: Transform2D, tint := Color.WHITE) -> void:
	on.draw_set_transform_matrix(where)
	on.draw_texture_rect(_looks[name_][0], _looks[name_][1], false, tint)

func ball(where: Transform2D, at: Vector2, r: float, color: Color, ink := 0.0) -> void:
	on.draw_set_transform_matrix(where)
	if ink > 0:
		_dot(at + Vector2(0.4, 0.7) * ink, r + ink, INK)
	_dot(at, r, color)

func _dot(at: Vector2, r: float, color: Color) -> void:
	var half := Vector2.ONE * r * 34 / 32
	on.draw_texture_rect(_looks.dot[0], Rect2(at - half, half * 2), false, color)

## What a figure takes from the light.
func shade(where: Transform2D, half: float) -> void:
	ball(where * place(Vector2(0, 4), 0, Vector2(1, 0.16)), Vector2.ZERO, half, Color(0.2, 0.1, 0.05, 0.38))

## A limb without bones: a curve from a to c that leans toward b, inked on both sides.
func limb(where: Transform2D, a: Vector2, b: Vector2, c: Vector2, widths: Vector3, color: Color, ink := 4.0) -> void:
	_strip(where, a, b, c, widths, ink + 0.5 / where.get_scale().y, 0.0, _inked, color)

## An arm begins with a round shoulder.
func arm(where: Transform2D, a: Vector2, b: Vector2, c: Vector2, widths: Vector3, color: Color, ink := 4.0) -> void:
	ball(where, a, widths.x / 2, color, ink)
	limb(where, a, b, c, widths, color, ink)
	_dot(a, widths.x / 2, color)

## One stroke of a brush, thin at both ends.
func brush(where: Transform2D, a: Vector2, b: Vector2, c: Vector2, wide: float, color := INK) -> void:
	var soft := 0.6 / where.get_scale().y
	_strip(where, a, b, c, Vector3(wide * 0.1, wide * 1.8, wide * 0.1), soft, soft, _smooth, color)

## Four points across and a few along. The texture between the outer two and the inner two is the edge.
func _strip(where: Transform2D, a: Vector2, b: Vector2, c: Vector2, widths: Vector3, out: float, inn: float, edge: Texture2D, color: Color) -> void:
	var way := (b - a) * 2
	var bend := a - b * 2 + c
	var swell := (widths.y - widths.x)
	var fall := (widths.x - widths.y * 2 + widths.z) / 2
	var heavy := Vector2(0.2, 0.45) * (out - inn)
	for k in LONG:
		var t := k / (LONG - 1.0)
		var spot := a + way * t + bend * t * t
		var side := (way + bend * 2 * t).orthogonal().normalized()
		var half := widths.x / 2 + swell * t + fall * t * t
		var rim := side * (half + out)
		var body := side * maxf(0.0, half - inn)
		_points[k * 4] = spot + rim + heavy
		_points[k * 4 + 1] = spot + body
		_points[k * 4 + 2] = spot - body
		_points[k * 4 + 3] = spot - rim + heavy
	on.draw_set_transform_matrix(where)
	RenderingServer.canvas_item_add_triangle_array(on.get_canvas_item(), _order, _points, PackedColorArray([color]), _across, PackedInt32Array(), PackedFloat32Array(), edge.get_rid())

## The edge of a limb is ink, and the edge of a stroke is nothing at all.
static func _weave() -> void:
	var limb_ := Image.create_empty(32, 4, false, Image.FORMAT_RGBA8)
	var stroke := Image.create_empty(32, 4, false, Image.FORMAT_RGBA8)
	for x in 32:
		var near := minf(x + 0.5, 31.5 - x) / 8
		for y in 4:
			limb_.set_pixel(x, y, Color(INK.lerp(Color.WHITE, clampf((near - 0.94) * 6 + 0.5, 0, 1)), clampf(near * 4, 0, 1)))
			stroke.set_pixel(x, y, Color(1, 1, 1, clampf(near, 0, 1)))
	limb_.generate_mipmaps()
	stroke.generate_mipmaps()
	_inked = ImageTexture.create_from_image(limb_)
	_smooth = ImageTexture.create_from_image(stroke)
	var blot := Image.create_empty(64, 64, false, Image.FORMAT_RGBA8)
	for x in 64:
		for y in 64:
			var out := Vector2(maxf(0, absf(x - 31.5) / 32 - 0.6) / 0.4, maxf(0, absf(y - 31.5) / 32 - 0.5) / 0.5)
			blot.set_pixel(x, y, Color(1, 1, 1, 1 - smoothstep(0.0, 1.0, out.length())))
	_soft = ImageTexture.create_from_image(blot)
	for k in LONG:
		_across.append_array([Vector2(0, 0.5), Vector2(0.25, 0.5), Vector2(0.75, 0.5), Vector2(1, 0.5)])
		if k < LONG - 1:
			for j in 3:
				var n := k * 4 + j
				_order.append_array([n, n + 1, n + 4, n + 1, n + 5, n + 4])

## One soft cloud of the mic's deepest color, without an edge.
func cloud(rect: Rect2, strength: float) -> void:
	on.draw_set_transform_matrix(Transform2D.IDENTITY)
	on.draw_texture_rect(_soft, rect, false, Color(dusk, strength))

## Strokes of ink that burst away from a blow.
func rays(at: Vector2, r: float, t: float, seed_: int) -> void:
	for k in 11:
		var way := Vector2.from_angle(TAU * k / 11 + seed_ * 0.7 + 0.12 * sin(k * 4.7))
		var far := r * (1 + 0.22 * sin(k * 2.9 + seed_))
		brush(Transform2D.IDENTITY, at + way * far * (0.8 + 0.55 * t), at + way * far * (0.95 + 0.6 * t), at + way * far * (1.3 + 0.65 * t), r * 0.075 * (1 - t))

## A puff of dust: it swells at once, drifts apart and shrinks to nothing.
func puff(at: Vector2, r: float, t: float, seed_: int, clouds := 3) -> void:
	if t <= 0 or t >= 1 or r < 2:
		return
	var grow := 1.0 - pow(1.0 - t, 3)
	if coarse:
		clouds = 1
	for k in clouds:
		var way := Vector2.from_angle(k * TAU / clouds + seed_ * 1.7) * Vector2(1.3, 0.7)
		var size := r * (0.75 + 0.2 * sin(seed_ * 3.1 + k * 2.3)) * (0.5 + 0.5 * grow) * minf(1.0, (1.0 - t) * 2.0) / 50
		var turn := 0.5 * sin(seed_ * 2.3 + k * 1.9) + 0.4 * t
		put("puff", place(at + way * r * (0.2 + 0.8 * grow) * (0.0 if clouds == 1 else 1.0) - Vector2(0, r * 0.5 * t), turn, Vector2(-size if (k + seed_) % 2 else size, size)))

func star(at: Vector2, r: float, turn: float, color: Color, points := 5, inner := 0.5) -> void:
	for pass_ in 2:
		var shape := PackedVector2Array()
		for k in points * 2:
			var far := (r if k % 2 == 0 else r * inner) * (1.0 + (0.24 * sin(k * 7.3) if points > 5 else 0.0))
			shape.append(at + Vector2.from_angle(turn + PI * k / points) * (far + (0.0 if pass_ else r * (0.16 if points > 5 else 0.34))))
		on.draw_set_transform_matrix(Transform2D.IDENTITY)
		on.draw_colored_polygon(shape, INK if pass_ == 0 else color)
		shape.append(shape[0])
		on.draw_polyline(shape, INK if pass_ == 0 else color, 1.0, true)

## A sound, drawn. The letters land one after the other, each a little larger than the last.
func sound(text: String, at: Vector2, px: float, age: float, life: float, color: Color, lean: float, wait := 0.018) -> void:
	if Lyrics.said != null:
		Lyrics.said[text] = true
	var id := on.get_canvas_item()
	var out := clampf((life - age) / 0.12, 0, 1)
	var size := int(px)
	var wide := 0.0
	var low := (loud.get_ascent(size) - loud.get_descent(size)) / 2
	var spots := PackedFloat32Array()
	var bare := PackedFloat32Array()
	for k in text.length():
		bare.append(loud.get_string_size(text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, size).x)
		var w := bare[k] * _swell(k, text.length()) + px * 0.03
		spots.append(wide + w / 2)
		wide += w
	for pass_ in 3:
		for k in text.length():
			var t := clampf((age - k * wait) / 0.13, 0, 1)
			if t <= 0:
				continue
			var land := 1.0 + 1.1 * pow(1.0 - t, 2) - 0.12 * sin(PI * t)
			var u := spots[k] / wide - 0.5
			var spot := at + Vector2(spots[k] - wide / 2, (u * u * 0.9 + 0.09 * sin(k * 2.7)) * px).rotated(lean)
			spot.x += sin(age * 70 + k * 2) * px * 0.05 * exp(-age * 9)
			on.draw_set_transform_matrix(Transform2D(lean + u * 0.45 + 0.09 * sin(k * 4.1), Vector2.ONE * _swell(k, text.length()) * land * (0.4 + 0.6 * out), 0, spot))
			var pos := Vector2(-bare[k] / 2, low)
			if pass_ == 0:
				loud.draw_string_outline(id, pos + Vector2(0.03, 0.05) * px, text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, size, int(px * 0.42), Color(Color.WHITE, out))
			elif pass_ == 1:
				loud.draw_string_outline(id, pos + Vector2(0.03, 0.05) * px, text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, size, int(px * 0.24), Color(INK, out))
			else:
				loud.draw_string(id, pos, text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, size, Color(color, out))
	on.draw_set_transform_matrix(Transform2D.IDENTITY)

static func _swell(k: int, count: int) -> float:
	return lerpf(0.86, 1.22, k / maxf(1.0, count - 1.0))
