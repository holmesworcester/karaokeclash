extends Object
## A pushpin with a round glass head, a heart, and nothing else.

const HEAD := """<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
<defs><radialGradient id="a" cx="0.38" cy="0.32" r="0.75"><stop offset="0" stop-color="#ffffff"/><stop offset="0.45" stop-color="#dedede"/><stop offset="0.85" stop-color="#8f8f8f"/><stop offset="1" stop-color="#6b6b6b"/></radialGradient></defs>
<circle cx="64" cy="64" r="60" fill="url(#a)"/></svg>"""
const SHADE := """<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
<defs><radialGradient id="a"><stop offset="0" stop-color="#000" stop-opacity="1"/><stop offset="0.5" stop-color="#000" stop-opacity="0.75"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient></defs>
<circle cx="32" cy="32" r="32" fill="url(#a)"/></svg>"""
const HEART := """<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
<path d="M64 118 C20 82 6 62 6 40 C6 21 20 10 35 10 C48 10 58 17 64 29 C70 17 80 10 93 10 C108 10 122 21 122 40 C122 62 108 82 64 118 Z" fill="#ffffff"/></svg>"""

static var _pictures := {}

static func _picture(name_: String, svg: String) -> ImageTexture:
	if not _pictures.has(name_):
		var picture := Image.new()
		picture.load_svg_from_string(svg)
		picture.generate_mipmaps()
		_pictures[name_] = ImageTexture.create_from_image(picture)
	return _pictures[name_]

## `far` is 1 while it is still in the hand and 0 in the wall.
static func paint(canvas: CanvasItem, at: Vector2, r: float, tone: Color, far := 0.0, number := "", font: Font = null, alpha := 1.0) -> void:
	if far >= 1:
		return
	alpha *= 1.0 - far * far
	var shade := at + Vector2(0.45, 0.75) * r * (1.0 + 4.0 * far)
	var wide := r * (1.45 + 0.6 * far)
	canvas.draw_texture_rect(_picture("shade", SHADE), Rect2(shade - Vector2.ONE * wide, Vector2.ONE * wide * 2), false, Color(1, 1, 1, 0.55 * alpha))
	var up := at + Vector2(0.6, -1.0) * r * 3.0 * far
	var size := r * (1.0 + 1.3 * far)
	canvas.draw_circle(up, size * 1.03, Color(tone.lerp(Color.BLACK, 0.55), alpha), true, -1, true)
	canvas.draw_texture_rect(_picture("head", HEAD), Rect2(up - Vector2.ONE * size, Vector2.ONE * size * 2), false, Color(tone.lightened(0.10), alpha))
	canvas.draw_circle(up + Vector2(-0.34, -0.40) * size, size * 0.17, Color(1, 1, 1, 0.85 * alpha), true, -1, true)
	if number:
		var px := int(size * 1.35)
		var w := font.get_string_size(number, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x
		var spot := up + Vector2(-w / 2, (font.get_ascent(px) - font.get_descent(px)) / 2)
		canvas.draw_string_outline(font, spot, number, HORIZONTAL_ALIGNMENT_LEFT, -1, px, int(px * 0.22), Color(tone.lerp(Color.BLACK, 0.75), alpha))
		canvas.draw_string(font, spot, number, HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color(1, 1, 1, alpha))

static func heart(canvas: CanvasItem, at: Vector2, r: float, color: Color) -> void:
	canvas.draw_texture_rect(_picture("heart", HEART), Rect2(at - Vector2.ONE * r, Vector2.ONE * r * 2), false, color)

## The buttons that the site shows over a photo under the mouse. `corner` is the pin's, `unit` one point of the page.
static func buttons(canvas: CanvasItem, corner: Vector2, unit: float, font: Font, tone: Color, alpha: float) -> void:
	var px := int(11 * unit)
	var x := 6.0
	for word: String in ["Repin", "Like", "Comment"]:
		var wide := font.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / unit + 16
		if word == "Comment":
			x = 222.0 - 6 - wide
		var box := Rect2(corner + Vector2(x, 6) * unit, Vector2(wide, 23) * unit)
		var on := word == "Repin"
		var style := StyleBoxFlat.new()
		style.bg_color = Color(tone.darkened(0.12) if on else Color("f6f3f3"), alpha)
		style.border_color = Color(tone.darkened(0.45) if on else Color("bbbbbb"), alpha)
		style.set_border_width_all(maxi(1, int(unit)))
		style.set_corner_radius_all(int(3 * unit))
		canvas.draw_style_box(style, box)
		canvas.draw_string(font, box.position + Vector2(8, 15.3) * unit, word, HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color(Color.WHITE if on else Color("524d4d"), alpha))
		x += wide + 4
