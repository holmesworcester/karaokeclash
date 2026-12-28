extends RefCounted
## The page's own type at any zoom, and numbers that roll like a counter.

const EM := 64
const CAPS := 0.73   ## How tall a digit is, in em.

var _plain := _open("LinkSans")
var _bold := _open("LinkSansBold")
var _widths := {}

## Letters that stay sharp while the page zooms.
static func _open(name_: String) -> FontFile:
	var font := FontFile.new()
	font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/%s.ttf" % name_))
	font.multichannel_signed_distance_field = true
	font.msdf_pixel_range = 8
	font.msdf_size = EM
	return font

func wide(text: String, px: float, heavy := false) -> float:
	var known: Dictionary = _widths.get_or_add(heavy, {})
	if not known.has(text):
		if known.size() > 600:
			known.clear()
		known[text] = (_bold if heavy else _plain).get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, EM).x / EM
	return known[text] * px

## Text that stands on `at`. The answer is where the next one starts.
func put(canvas: CanvasItem, text: String, at: Vector2, px: float, color: Color, heavy := false, narrow := 1.0) -> float:
	canvas.draw_set_transform(at, 0, Vector2(narrow, 1) * px / EM)
	canvas.draw_string(_bold if heavy else _plain, Vector2.ZERO, text, HORIZONTAL_ALIGNMENT_LEFT, -1, EM, color)
	canvas.draw_set_transform(Vector2.ZERO)
	return at.x + wide(text, px, heavy) * narrow

## How far a number is on its way from one row of nines to the next power of ten.
static func _more(value: float) -> float:
	return smoothstep(0.06, 0.94, fposmod(value, 1.0)) if str(int(value) + 1).length() > str(int(value)).length() else 0.0

func count_wide(value: float, px: float) -> float:
	return (str(int(value)).length() + _more(value)) * wide("0", px)

## A number whose wheels turn. `hop` lifts its digits one after another, in em.
func roll(canvas: CanvasItem, value: float, at: Vector2, px: float, color: Color, hop := 0.0) -> float:
	var digits := str(int(value)).length()
	var step := wide("0", px)
	var turn := fposmod(value, 1.0)
	var more := _more(value)
	_wheel(canvas, 1, at, px, color, more)
	for k in digits:
		var whole := int(value / pow(10, k))
		var here := Vector2(at.x + (digits - 1 - k + more) * step, at.y - hop * px * (1.0 if k % 2 else 0.35))
		var u := smoothstep(0.06, 0.94, turn)
		_wheel(canvas, whole % 10, here - Vector2(0, CAPS * u * px), px, color, 1.0 - u)
		_wheel(canvas, (whole + 1) % 10, here, px, color, u)
		turn = turn if whole % 10 == 9 else 0.0   # Only a 9 takes the next wheel along.
	canvas.draw_set_transform(Vector2.ZERO)
	return at.x + (digits + more) * step

## One side of a wheel. It gets flatter as it turns away, so nothing sticks out of the line.
func _wheel(canvas: CanvasItem, digit: int, at: Vector2, px: float, color: Color, tall: float) -> void:
	if tall > 0.02:
		canvas.draw_set_transform(at, 0, Vector2(1, tall) * px / EM)
		canvas.draw_string(_plain, Vector2.ZERO, str(digit), HORIZONTAL_ALIGNMENT_LEFT, -1, EM, Color(color, color.a * sqrt(tall)))

## The rows that a text takes in this much room.
func wrap(text: String, px: float, room: float) -> Array[String]:
	var rows: Array[String] = [""]
	for word in text.split(" "):
		var longer: String = (rows[-1] + " " + word) if rows[-1] else word
		if rows[-1] and wide(longer, px) > room:
			rows.append(word)
		else:
			rows[-1] = longer
	return rows
