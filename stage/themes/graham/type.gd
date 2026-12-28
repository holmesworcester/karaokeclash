extends RefCounted
## The page's own type at any zoom, and how it breaks into rows. Sizes are in points of the page.
## In a text *stars* make it bold, _lines_ slanted and {braces} a link.

const EM := 64
const SIZE := 13.0    ## Of the type, and
const LEAD := 16.0    ## from one row to the next.
const FOOT := 13.0    ## From the top of a row to where its letters stand.
const LEAN := 0.21
enum { PLAIN, BOLD, SLANT, LINK }

static var _fonts := [_open("LinkSans"), _open("LinkSansBold")]
static var _widths := [{}, {}]

## Letters that stay sharp while the page zooms.
static func _open(name_: String) -> FontFile:
	var font := FontFile.new()
	font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/%s.ttf" % name_))
	font.multichannel_signed_distance_field = true
	font.msdf_pixel_range = 8
	font.msdf_size = EM
	return font

static func wide(text: String, style := PLAIN, size := SIZE) -> float:
	var heavy := int(style == BOLD)
	var known: Dictionary = _widths[heavy]
	if not known.has(text):
		if known.size() > 900:
			known.clear()
		known[text] = _fonts[heavy].get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, EM).x / EM
	return known[text] * size

static func put(canvas: CanvasItem, text: String, at: Vector2, color: Color, style := PLAIN, size := SIZE) -> void:
	var s := size / EM
	canvas.draw_set_transform_matrix(Transform2D(Vector2(s, 0), Vector2(-LEAN * s if style == SLANT else 0.0, s), at))
	canvas.draw_string(_fonts[int(style == BOLD)], Vector2.ZERO, text, HORIZONTAL_ALIGNMENT_LEFT, -1, EM, color)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
	if style == LINK:
		canvas.draw_rect(Rect2(at.x, at.y + 1, wide(text, style, size), 1), color)

## The words of a text, each {text, x, row, style, wide}, in rows no wider than `room`.
static func words(text: String, room: float) -> Array[Dictionary]:
	var result: Array[Dictionary] = []
	var style := PLAIN
	var x := 0.0
	var row := 0
	for chunk in text.split(" "):
		var parts := []   # A chunk has more than one where the style changes inside it.
		for c in chunk:
			var turn := "*_{}".find(c)
			if turn >= 0:
				style = [BOLD, SLANT, LINK, PLAIN][turn] if style == PLAIN else PLAIN
				parts.append(["", style])
			elif not parts:
				parts.append([c, style])
			else:
				parts[-1][0] += c
		parts = parts.filter(func(p): return p[0] != "")
		var long: float = parts.reduce(func(sum, p): return sum + wide(p[0], p[1]), 0.0)
		if x > 0 and x + long > room:
			row += 1
			x = 0.0
		for p in parts:
			result.append({text = p[0], x = x, row = row, style = p[1], wide = wide(p[0], p[1])})
			x += result[-1].wide
		x += wide(" ")
	return result

## The same words, joined to the longest pieces that one style and one row allow.
static func runs(from: Array[Dictionary]) -> Array[Dictionary]:
	var result: Array[Dictionary] = []
	for w in from:
		var last: Dictionary = result[-1] if result else {}
		if last and last.row == w.row and last.style == w.style:
			last.text += (" " if w.x - last.x - last.wide > 1 else "") + w.text
			last.wide = w.x + w.wide - last.x
		else:
			result.append(w.duplicate())
	return result
