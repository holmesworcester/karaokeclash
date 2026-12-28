extends RefCounted
## The little pictures of an online shop builder: buttons, titles and the name on top. They are set pixel by pixel in
## the few colors of a GIF, one pixel for one point of the page, and then get soft as the page is zoomed in, as in a browser.

const SOFT := 4       ## How finely they are smoothed.
const BUTTON := Vector2i(67, 21)

const HEAVY := {"ShopTitle": 0.25, "ShopLabel": 0.1}   ## A little more than the type has by itself.

static var _faces := {}

static func _face(name_: String) -> FontFile:
	if not _faces.has(name_):
		var font := FontFile.new()
		font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/%s.ttf" % name_))
		font.antialiasing = TextServer.FONT_ANTIALIASING_GRAY
		font.hinting = TextServer.HINTING_LIGHT
		font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
		font.set_embolden(0, HEAVY[name_])
		_faces[name_] = font
	return _faces[name_]

## The nearest of the 216 colors that every screen had.
static func web(c: Color) -> Color:
	return Color(roundf(c.r * 5) / 5, roundf(c.g * 5) / 5, roundf(c.b * 5) / 5)

static func wide(text: String, px := 18, name_ := "ShopTitle") -> float:
	return _face(name_).get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 96).x * px / 96

## Letters whose feet stand on row `foot`, in a `few` colors or in all. The answer is where the next one would start.
static func _write(to: Image, name_: String, px: int, text: String, x: float, foot: int, ink: Color, few := true) -> float:
	var font := _face(name_)
	var size := Vector2i(px, 0)
	for letter in text:
		var glyph := font.get_glyph_index(px, letter.unicode_at(0), 0)
		font.render_glyph(0, size, glyph)
		var from := font.get_glyph_uv_rect(0, size, glyph)
		var n := font.get_glyph_texture_idx(0, size, glyph)
		if n >= 0:
			var sheet := font.get_texture_image(0, size, n)
			var at := Vector2i(Vector2(roundf(x), foot) + font.get_glyph_offset(0, size, glyph))
			for j in int(from.size.y):
				for i in int(from.size.x):
					var much := sheet.get_pixel(int(from.position.x) + i, int(from.position.y) + j).a
					var spot := at + Vector2i(i, j)
					if much > 0.08 and Rect2i(Vector2i.ZERO, to.get_size()).has_point(spot):
						var mixed := to.get_pixelv(spot).lerp(ink, much)
						to.set_pixelv(spot, ink if much > 0.9 else web(mixed) if few else mixed)
		x += font.get_glyph_advance(0, 96, glyph).x * px / 96   # At the small size it would be rounded.
	return x

static func _finish(it: Image) -> ImageTexture:
	it.resize(it.get_width() * SOFT, it.get_height() * SOFT, Image.INTERPOLATE_CUBIC)
	return ImageTexture.create_from_image(it)

## A title: small capitals on the page's color.
static func title(text: String, ink: Color, ground: Color) -> ImageTexture:
	var it := Image.create(ceili(wide(text)) + 3, 18, false, Image.FORMAT_RGBA8)
	it.fill(ground)
	var paper := it.get_pixel(0, 0)   # As the picture keeps it.
	_write(it, "ShopTitle", 18, text, 0, 13, ink)
	for y in it.get_height():   # What is left of the page is see-through.
		for x in it.get_width():
			if it.get_pixel(x, y) == paper:
				it.set_pixel(x, y, Color(paper, 0))
	return _finish(it)

## The site's name over every page, far apart and so faint that most readers never see it.
static func name_on_top(text: String, ink: Color, ground: Color) -> ImageTexture:
	var it := Image.create(410, 45, false, Image.FORMAT_RGBA8)
	it.fill(Color(ground, 0))
	var gap := (it.get_width() - 2 - wide(text, 49, "ShopLabel")) / (text.length() - 1)
	var x := 0.0
	for letter in text:
		x = _write(it, "ShopLabel", 49, letter, x, 34, ink, false) + gap
	return _finish(it)

static func buttons(labels: Array, face: Color) -> ImageTexture:
	var it := Image.create(BUTTON.x, BUTTON.y * labels.size(), false, Image.FORMAT_RGBA8)
	for n in labels.size():
		_button(it, labels[n], n * BUTTON.y, face)
	return _finish(it)

static func _button(it: Image, label: String, y: int, face: Color) -> void:
	var c := [Color("ffffff"), Color("cccccc"), Color("999999"), Color("666666"), Color("333333")]
	it.fill_rect(Rect2i(0, y, 67, 21), c[4])
	it.fill_rect(Rect2i(3, y + 3, 61, 15), face)
	for box in [[0, 0, 65, 1, 1], [0, 1, 64, 1, 1], [0, 2, 65, 1, 2], [0, 3, 3, 15, 2], [64, 3, 1, 15, 3], [65, 0, 2, 1, 2], [64, 1, 2, 1, 2], [66, 1, 1, 1, 3],
			[65, 2, 1, 1, 3], [0, 18, 2, 1, 2], [2, 18, 63, 1, 3], [0, 19, 1, 1, 2], [1, 19, 2, 1, 3], [0, 20, 2, 1, 3], [1, 0, 1, 1, 0], [2, 1, 1, 1, 0], [1, 2, 1, 1, 1]]:
		it.fill_rect(Rect2i(box[0], y + box[1], box[2], box[3]), c[box[4]])
	_write(it, "ShopLabel", 12, label, 4, y + 14, c[4])
	_write(it, "ShopLabel", 12, label, 5, y + 15, c[0])
