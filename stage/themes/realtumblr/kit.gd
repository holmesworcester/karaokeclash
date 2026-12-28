extends Object
## What the page is made of: its typefaces, its small signs, its portraits and its inks.
## Everything is placed in points of the page as it was in late 2013, where a post is 540 wide.

const Theme_ := preload("res://core/theme.gd")
enum { HEART, REBLOG, SHARE, PLUS, HOME, MAIL, HELP, GEAR, POWER, SEARCH, POSTS, GRAPH, DRAFT, CLOCK, PERSON, MORE, CAMERA, QUOTES, LINK, CHAT, AUDIO, FILM, PLAY, DOWN }
const PAGE := Color("2c4762")
const SKY := Color("395875")       ## The page's upper edge.
const GREY := Color("a8a8a8")      ## Names, tags, notes and signs.
const TEXT := Color("444444")
const DONE := Color("56bc8a")      ## The arrows, once somebody has pressed them.
const FACES := {plain = "LiberationSans", bold = "LiberationSansBold", slant = "LiberationSansBoldItalic", serif = "GelasioItalic", logo = "Besley"}

static var _type := {}
static var _signs := {}
static var _portraits: ImageTexture

## Arial's shapes, fitted to whole points as screens had them.
static func type(kind: String) -> Font:
	if not _type.has(kind):
		var file := Theme_.face(FACES[kind])
		file.hinting = TextServer.HINTING_NORMAL if kind in ["plain", "bold"] else TextServer.HINTING_LIGHT
		var it := FontVariation.new()
		it.base_font = file
		if kind == "logo":
			it.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): 860}
		_type[kind] = it
	return _type[kind]

## A sign, drawn from its lines at the very size that it has on the screen. `grow` is for one that jumps.
static func icon(canvas: CanvasItem, which: int, mid: Vector2, size: float, tint: Color, sharp: float, grow := 1.0) -> void:
	var px := roundi(size * sharp)
	if not _signs.has(px):
		var it := Image.new()
		it.load_svg_from_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://themes/realtumblr/icons.svg")), px / 64.0)
		_signs[px] = ImageTexture.create_from_image(it)
	var cell := Vector2(_signs[px].get_size()) / Vector2(8, 3)
	var from := ((mid * sharp - cell / 2).round() - cell * (grow - 1.0) / 2) / sharp
	canvas.draw_texture_rect_region(_signs[px], Rect2(from, cell * grow / sharp), Rect2(Vector2(which % 8, which / 8) * cell, cell), tint)

## Twelve portraits on one sheet, their corners cut round.
static func portraits() -> ImageTexture:
	if not _portraits:
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/realtumblr/faces.webp"))
		it.convert(Image.FORMAT_RGBA8)
		for y in it.get_height():
			for x in it.get_width():
				var d := Vector2(absf(x % 128 - 63.5), absf(y % 128 - 63.5)) - Vector2(53.5, 53.5)
				if d.x > 0 and d.y > 0:
					it.set_pixel(x, y, Color(it.get_pixel(x, y), clampf(10.5 - d.length(), 0, 1)))
		it.generate_mipmaps()
		_portraits = ImageTexture.create_from_image(it)
	return _portraits

static func portrait(canvas: CanvasItem, which: int, at: Rect2, tint := Color.WHITE) -> void:
	canvas.draw_texture_rect_region(portraits(), at, Rect2(which % 4 * 128, which / 4 * 128, 128, 128), tint)

static func measure(text: String, px: float, kind := "bold") -> float:
	return type(kind).get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, roundi(px * 4)).x / 4

## Type, set at the size that it has on the screen and on whole points of it, so that it is crisp.
static func write(canvas: CanvasItem, text: String, at: Vector2, px: float, ink: Color, sharp: float, kind := "bold", side := HORIZONTAL_ALIGNMENT_LEFT) -> float:
	var font := type(kind)
	var size := maxi(6, roundi(px * sharp))
	var wide := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	var shift := 0.0 if side == HORIZONTAL_ALIGNMENT_LEFT else wide if side == HORIZONTAL_ALIGNMENT_RIGHT else wide / 2
	canvas.draw_set_transform((at * sharp - Vector2(shift, 0)).round() / sharp, 0, Vector2.ONE / sharp)
	canvas.draw_string(font, Vector2.ZERO, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, ink)
	canvas.draw_set_transform(Vector2.ZERO)
	return wide / sharp

## A paragraph, `wide` at most. Answers how high it is, and without a canvas that is all it does.
static func para(canvas: CanvasItem, text: String, at: Vector2, wide: float, px: float, lead: float, ink: Color, sharp: float, kind := "plain") -> float:
	var rows := [""]
	for word in text.split(" "):
		var longer: String = word if not rows[-1] else rows[-1] + " " + word
		if rows[-1] and measure(longer, px, kind) > wide:
			rows.append(word)
		else:
			rows[-1] = longer
	if canvas:
		for n in rows.size():
			write(canvas, rows[n], at + Vector2(0, (n + 0.5) * lead + px * 0.35), px, ink, sharp, kind)
	return rows.size() * lead

static func box(color: Color, round_: float, shadow := 0) -> StyleBoxFlat:
	var it := StyleBoxFlat.new()
	it.bg_color = color
	it.set_corner_radius_all(roundi(round_))
	it.corner_detail = 6
	if shadow:
		it.shadow_size = shadow
		it.shadow_offset = Vector2(0, 1)
		it.shadow_color = Color(0, 0, 0, 0.30)
	return it

## 10482 as people wrote it.
static func comma(n: int) -> String:
	var it := str(n)
	for k in range(it.length() - 3, 0, -3):
		it = it.insert(k, ",")
	return it

## A GIF's ramp from its shadows to its light. Sets were tinted, and this one in the mic's color.
static func ramp(tone: Color) -> PackedVector3Array:
	var gold := tone.h > 0.08 and tone.h < 0.2
	var list := PackedVector3Array()
	for c: Color in [Color.from_hsv(tone.h, 0.80, 0.08), Color.from_hsv(tone.h, 0.86, 0.56 if gold else 0.46), tone.lerp(Color.WHITE, 0.10), tone.lerp(Color.WHITE, 0.86)]:
		list.append(Vector3(c.r, c.g, c.b))
	return list
