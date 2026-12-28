extends Object
## What every page is made of: its typefaces, its small signs, its portraits and its inks.
## Everything is placed in points of the page as it was in 2012, where a post is 540 wide.

const Theme_ := preload("res://core/theme.gd")
enum { HEART, REBLOG, LIST, MAIL, HELP, GEAR, POWER, PERSON, CAMERA, QUOTES, LINK, CHAT, AUDIO, FILM, TAG, PLAY }
const PAPER := Color(1, 1, 1)
const GREY := Color("a8b1ba")      ## Names and notes.
const FAINT := Color("a7a7a7")     ## Tags.
const TEXT := Color("444444")

static var _type := {}
static var _icons: ImageTexture
static var _faces: ImageTexture

## Arial's shapes, regular or bold, and the slab of the name at the top.
static func type(kind: String) -> Font:
	if not _type.has(kind):
		var it := FontVariation.new()
		it.base_font = Theme_.face("Besley" if kind == "logo" else "Arimo")
		it.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): {plain = 400, bold = 700, logo = 860}[kind]}
		_type[kind] = it
	return _type[kind]

static func icons() -> ImageTexture:
	if not _icons:
		var it := Image.new()
		it.load_svg_from_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://themes/tumblr/icons.svg")), 2.0)
		it.generate_mipmaps()
		_icons = ImageTexture.create_from_image(it)
	return _icons

static func faces() -> ImageTexture:
	if not _faces:
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/tumblr/faces.webp"))
		it.generate_mipmaps()
		_faces = ImageTexture.create_from_image(it)
	return _faces

static func icon(canvas: CanvasItem, which: int, mid: Vector2, size: float, tint := Color.WHITE) -> void:
	canvas.draw_texture_rect_region(icons(), Rect2(mid - Vector2.ONE * size / 2, Vector2.ONE * size), Rect2(which % 8 * 128, which / 8 * 128, 128, 128), tint)

static func portrait(canvas: CanvasItem, which: int, box: Rect2, tint := Color.WHITE) -> void:
	canvas.draw_texture_rect_region(faces(), box, Rect2(which % 4 * 128, which / 4 * 128, 128, 128), tint)

## Type, set at `sharp` times its size and printed that much smaller, so that it is crisp on the screen.
static func write(canvas: CanvasItem, text: String, at: Vector2, px: float, ink: Color, sharp: float, kind := "bold", side := HORIZONTAL_ALIGNMENT_LEFT) -> float:
	var font := type(kind)
	var size := maxi(6, roundi(px * sharp))
	var wide := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x
	var shift := 0.0 if side == HORIZONTAL_ALIGNMENT_LEFT else wide if side == HORIZONTAL_ALIGNMENT_RIGHT else wide / 2
	canvas.draw_set_transform(at - Vector2(shift, 0) / sharp, 0, Vector2.ONE / sharp)
	canvas.draw_string(font, Vector2.ZERO, text, HORIZONTAL_ALIGNMENT_LEFT, -1, size, ink)
	canvas.draw_set_transform(Vector2.ZERO)
	return wide / sharp

static func box(color: Color, round_: float, foot := Color.TRANSPARENT) -> StyleBoxFlat:
	var it := StyleBoxFlat.new()
	it.bg_color = color
	it.set_corner_radius_all(roundi(round_))
	it.corner_detail = 8
	if foot.a > 0:
		it.border_width_bottom = 2
		it.border_color = foot
	return it

## 10482 as people wrote it.
static func comma(n: int) -> String:
	var it := str(n)
	for k in range(it.length() - 3, 0, -3):
		it = it.insert(k, ",")
	return it

## The site was one slate blue in several strengths. Here it is the mic's color.
static func inks(tone: Color) -> Dictionary:
	var h := tone.h
	var gold := h > 0.08 and h < 0.2
	var lift := 0.12 if gold else 0.0
	return {
		top = Color.from_hsv(h, 0.82, 0.58 + lift), low = Color.from_hsv(h, 0.84, 0.44 + lift),
		page = Color.from_hsv(h, 0.86, 0.34 + lift), side = Color.from_hsv(h, 0.74, 0.45 + lift),
		pale = tone.lerp(Color.WHITE, 0.72), deep = Color.from_hsv(h, 0.90, 0.10),
		foot = tone.lerp(Color.WHITE, 0.35).darkened(0.18), link = Color.from_hsv(h, 0.90, 0.72 if gold else 0.80),
	}

## A GIF's ramp from its shadows to its light.
static func ramp(tone: Color) -> PackedVector3Array:
	var gold := tone.h > 0.08 and tone.h < 0.2
	var list := PackedVector3Array()
	for c: Color in [Color.from_hsv(tone.h, 0.88, 0.11), Color.from_hsv(tone.h, 0.88, 0.60 if gold else 0.52), tone.lerp(Color.WHITE, 0.10), tone.lerp(Color.WHITE, 0.84)]:
		list.append(Vector3(c.r, c.g, c.b))
	return list
