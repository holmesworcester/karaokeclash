extends Object
## The figures that a camera burns into the corner of a print, and the same ones for its self-timer.

const PARTS := {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}
## Where each bar runs in a cell one high: from, to.
const BARS := {a = [0.0, 0.0, 0.5, 0.0], b = [0.5, 0.0, 0.5, 0.5], c = [0.5, 0.5, 0.5, 1.0], d = [0.0, 1.0, 0.5, 1.0], e = [0.0, 0.5, 0.0, 1.0], f = [0.0, 0.0, 0.0, 0.5], g = [0.0, 0.5, 0.5, 0.5]}
const STEP := 0.80

static func width(text: String, tall: float) -> float:
	var x := 0.0
	for c in text:
		x += _room(c)
	return x * tall

static func _room(c: String) -> float:
	return 0.32 if c == "'" else 0.45 if c in " :" else STEP

## `at` is the top left corner. `grow` makes every bar fatter, for a rim under the others.
static func draw(on: CanvasItem, text: String, at: Vector2, tall: float, color: Color, thick := 0.12, grow := 0.0) -> void:
	for c in text:
		if c == "'":
			_bar(on, at, tall, [0.10, 0.0, 0.10, 0.28], color, thick, grow)
		elif c == ":":
			for y in [0.3, 0.7]:
				_bar(on, at, tall, [0.12, y, 0.12, y + 0.12], color, thick, grow)
		else:
			for part in PARTS.get(c, ""):
				_bar(on, at, tall, BARS[part], color, thick, grow)
		at.x += _room(c) * tall

static func _bar(on: CanvasItem, at: Vector2, tall: float, ends: Array, color: Color, thick: float, grow: float) -> void:
	var a := Vector2(ends[0], ends[1])
	var b := Vector2(ends[2], ends[3])
	var way := (b - a).normalized()
	a += way * (0.022 - grow)
	b -= way * (0.022 - grow)
	var side := way.orthogonal() * (thick / 2 + grow)
	var tip := way * minf(thick / 2 + grow * 0.6, a.distance_to(b) * 0.4)
	var shape := PackedVector2Array()
	for p: Vector2 in [a, a + tip + side, b - tip + side, b, b - tip - side, a + tip - side]:
		shape.append(at + Vector2(p.x + 0.12 * (1.0 - p.y), p.y) * tall)
	on.draw_colored_polygon(shape, color)
