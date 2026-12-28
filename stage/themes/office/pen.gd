extends RefCounted
## One mic's color scheme, and everything that is drawn with it: bevels of two lines, buttons, small letters and icons.

const Type := preload("res://themes/office/type.gd")
const STIPPLE := """
float bayer(vec2 p) {
	ivec2 i = ivec2(mod(p, 4.));
	int m[16] = int[16](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5);
	return (float(m[i.y * 4 + i.x]) + .5) / 16.;
}
"""

var tone: Color
var face: Color      ## The gray of windows and buttons, and its
var light: Color     ## lighter and
var white: Color
var shade: Color     ## darker edges.
var paper: Color
var ink: Color
var deep: Color      ## The dark of this color that white letters stand on.
var weave: ImageTexture   ## Every other point, as on a button that is held down.
var icons := {}

static var _pens := {}
static var _art := {}

static func of(tone_: Color) -> RefCounted:
	if not _pens.has(tone_):
		_pens[tone_] = new(tone_)
	return _pens[tone_]

func _init(tone_: Color) -> void:
	tone = tone_
	face = Color8(192, 192, 192).lerp(tone, 0.17)
	light = Color8(223, 223, 223).lerp(tone, 0.13)
	white = Color.WHITE.lerp(tone, 0.05)
	shade = Color8(128, 128, 128).lerp(tone.darkened(0.4), 0.38)
	paper = Color.WHITE.lerp(tone, 0.105)
	ink = tone.darkened(0.9)
	deep = tone.darkened(0.42)
	var two := Image.create(2, 2, false, Image.FORMAT_RGBA8)
	for k in 4:
		two.set_pixel(k % 2, k / 2, white if (k % 2 + k / 2) % 2 else face)
	weave = ImageTexture.create_from_image(two)
	for name_ in art():
		icons[name_] = ImageTexture.create_from_image(picture(name_))

static func art() -> Dictionary:
	if not _art:
		for block in FileAccess.get_file_as_string("res://themes/office/icons.txt").strip_edges().split("\n\n"):
			var rows := block.split("\n")
			_art[rows[0]] = rows.slice(1)
	return _art

## An icon in sixteen colors, where t is the mic's own.
func picture(name_: String) -> Image:
	var inks := {k = Color.BLACK, K = Color8(128, 128, 128), g = Color8(192, 192, 192), w = Color.WHITE, r = Color.RED, R = Color8(128, 0, 0),
		y = Color.YELLOW, Y = Color8(128, 128, 0), G = Color8(0, 128, 0), b = Color.BLUE, B = Color8(0, 0, 128), t = tone}
	var rows: Array = art()[name_]
	var image := Image.create(rows[0].length(), rows.size(), false, Image.FORMAT_RGBA8)
	for y in rows.size():
		for x in rows[y].length():
			if inks.has(rows[y][x]):
				image.set_pixel(x, y, inks[rows[y][x]])
	return image

## The same icon twice as large, with corners rounded off by looking at the neighbours of every point.
func large(name_: String) -> ImageTexture:
	if not icons.has("large " + name_):
		var from := picture(name_)
		var size := from.get_size()
		var to := Image.create(size.x * 2, size.y * 2, false, Image.FORMAT_RGBA8)
		var at := func(x: int, y: int) -> Color:
			return from.get_pixel(x, y) if x >= 0 and y >= 0 and x < size.x and y < size.y else Color.TRANSPARENT
		for y in size.y:
			for x in size.x:
				var up: Color = at.call(x, y - 1)
				var down: Color = at.call(x, y + 1)
				var left: Color = at.call(x - 1, y)
				var right: Color = at.call(x + 1, y)
				var own: Color = at.call(x, y)
				var clear := up != down and left != right
				to.set_pixel(x * 2, y * 2, left if clear and left == up else own)
				to.set_pixel(x * 2 + 1, y * 2, right if clear and up == right else own)
				to.set_pixel(x * 2, y * 2 + 1, left if clear and left == down else own)
				to.set_pixel(x * 2 + 1, y * 2 + 1, right if clear and down == right else own)
		icons["large " + name_] = ImageTexture.create_from_image(to)
	return icons["large " + name_]

func edge(c: CanvasItem, r: Rect2, upper: Color, lower: Color) -> void:
	c.draw_rect(Rect2(r.position, Vector2(r.size.x, 1)), upper)
	c.draw_rect(Rect2(r.position, Vector2(1, r.size.y)), upper)
	c.draw_rect(Rect2(r.position.x, r.end.y - 1, r.size.x, 1), lower)
	c.draw_rect(Rect2(r.end.x - 1, r.position.y, 1, r.size.y), lower)

## A window or a box that stands out.
func box(c: CanvasItem, r: Rect2) -> void:
	c.draw_rect(r, face)
	edge(c, r, light, Color.BLACK)
	edge(c, r.grow(-1), white, shade)

func button(c: CanvasItem, r: Rect2, down := false) -> void:
	if down:
		c.draw_texture_rect(weave, r, true)
		edge(c, r, Color.BLACK, white)
		edge(c, r.grow(-1), shade, face)
	else:
		c.draw_rect(r, face)
		edge(c, r, white, Color.BLACK)
		edge(c, r.grow(-1), light, shade)

## A field that lies deeper.
func well(c: CanvasItem, r: Rect2, fill: Color) -> void:
	c.draw_rect(r, fill)
	edge(c, r, shade, white)
	edge(c, r.grow(-1), Color.BLACK, light)

func groove(c: CanvasItem, x: float, y: float, wide_: float) -> void:
	c.draw_rect(Rect2(x, y, wide_, 1), shade)
	c.draw_rect(Rect2(x, y + 1, wide_, 1), white)

func say(c: CanvasItem, at: Vector2, text: String, color := Color.BLACK, heavy := false) -> void:
	c.draw_string(Type.bold() if heavy else Type.small(), at + Vector2(0, Type.RISE), text, HORIZONTAL_ALIGNMENT_LEFT, -1, Type.TALL, color)

static func wide(text: String, heavy := false) -> float:
	return (Type.bold() if heavy else Type.small()).get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, Type.TALL).x

## As much of a text as fits.
static func cut(text: String, room: float, heavy := false) -> String:
	if wide(text, heavy) <= room:
		return text
	while text and wide(text + "...", heavy) > room:
		text = text.left(-1)
	return text + "..."

func icon(c: CanvasItem, name_: String, at: Vector2, scale := 1) -> void:
	c.draw_texture_rect(icons[name_], Rect2(at, icons[name_].get_size() * scale), false)

func tool(c: CanvasItem, name_: String, at: Vector2, down := false) -> void:
	button(c, Rect2(at, Vector2(23, 22)), down)
	icon(c, name_, at + Vector2(3, 3) + Vector2.ONE * float(down))

func field(c: CanvasItem, r: Rect2, text: String) -> void:
	well(c, r, paper)
	say(c, r.position + Vector2(4, 5), cut(text, r.size.x - 24))
	var knob := Rect2(r.end.x - 18, r.position.y + 2, 16, r.size.y - 4)
	button(c, knob)
	pointer(c, knob.get_center() - Vector2(0, 1), 1)

## The small black triangle of a scroll bar or a list, up (-1) or down (1).
func pointer(c: CanvasItem, at: Vector2, way: int) -> void:
	for k in 4:
		c.draw_rect(Rect2(floorf(at.x) - k, floorf(at.y) + (2 - k) * way, 2 * k + 1, 1), Color.BLACK)

func scroll(c: CanvasItem, r: Rect2, part: float) -> void:
	c.draw_texture_rect(weave, r, true)
	var knob := Vector2(r.size.x, 16)
	button(c, Rect2(r.position, knob))
	pointer(c, r.position + Vector2(8, 7), -1)
	button(c, Rect2(Vector2(r.position.x, r.end.y - 16), knob))
	pointer(c, Vector2(r.position.x + 8, r.end.y - 9), 1)
	if r.size.y > 64:
		button(c, Rect2(r.position + Vector2(0, 16 + roundf(part * (r.size.y - 32 - 20))), Vector2(r.size.x, 20)))
