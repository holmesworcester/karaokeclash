extends RefCounted
## The two typefaces of the site at any zoom: Times for what people write, Arial for the front page.

const EM := 64
enum { SERIF, SERIF_BOLD, SANS, SANS_BOLD }

static var _fonts := ["LiberationSerif", "LiberationSerifBold", "LiberationSans-Regular", "LiberationSansBold"].map(_open)
static var _widths := [{}, {}, {}, {}]

## Letters that stay sharp while the page zooms.
static func _open(name_: String) -> FontFile:
	var font := FontFile.new()
	font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/%s.ttf" % name_))
	font.multichannel_signed_distance_field = true
	font.msdf_pixel_range = 8
	font.msdf_size = EM
	return font

static func wide(text: String, px: float, face := SERIF) -> float:
	var known: Dictionary = _widths[face]
	if not known.has(text):
		if known.size() > 900:
			known.clear()
		known[text] = _fonts[face].get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, EM).x / EM
	return known[text] * px

## Text that stands on `at`. The answer is where the next one starts.
static func put(canvas: CanvasItem, text: String, at: Vector2, px: float, color: Color, face := SERIF) -> float:
	canvas.draw_set_transform(at, 0, Vector2.ONE * px / EM)
	canvas.draw_string(_fonts[face], Vector2.ZERO, text, HORIZONTAL_ALIGNMENT_LEFT, -1, EM, color)
	canvas.draw_set_transform(Vector2.ZERO)
	return at.x + wide(text, px, face)

## The rows that a text takes in this much room.
static func wrap(text: String, px: float, room: float, face := SERIF) -> Array[String]:
	var rows: Array[String] = [""]
	for word in text.split(" "):
		var longer: String = (rows[-1] + " " + word) if rows[-1] else word
		if rows[-1] and wide(longer, px, face) > room:
			rows.append(word)
		else:
			rows[-1] = longer
	return rows

## 1234567 as 1,234,567.
static func grouped(value: int) -> String:
	var text := str(value)
	for k in range(text.length() - 3, 0, -3):
		text = text.insert(k, ",")
	return text
