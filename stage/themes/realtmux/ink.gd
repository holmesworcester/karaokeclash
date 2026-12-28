extends SubViewport
## Every letter the terminal can show, drawn once, each in a cell of its own, and the terminal's colors.

const ACROSS := 32
const ROOM := 2          ## Empty points around each cell, so that no letter leaks into the next.
const BOLD := 1 << 16
const MORE := "─│┌┐└┘├┤┬┴┼╭╮╰╯━╸╌█▉▊▋▌▍▎▏▇▆▅▄▃▂▁░▒▓▐●○❯…·←↑→↓✶✓□■▶⎿✢✻✽✔◼◻⏸⏵▛▜▝▘▖▗▙▟"
const NAMES := {ground = 0, plain = 1, own = 2, pale = 3, deep = 4, dusk = 5, bar = 6, white = 7, faint = 8, added = 9, removed = 10, night = 11, dim = 243, gray = 248}

var baked := Vector2i(11, 22)
var tints: ImageTexture
var _places := {}
var _px := 18
var _regular: Font
var _bold: Font
var _signs: Font
var _easel := Control.new()

func _init(regular: Font, bold: Font, signs: Font) -> void:
	_regular = regular
	_bold = bold
	_signs = signs
	transparent_bg = true
	disable_3d = true
	for code in range(32, 127):
		_places[code] = code - 32
	for k in MORE.length():
		_places[MORE.unicode_at(k)] = 95 + k
	_easel.draw.connect(_draw_all)
	add_child(_easel)

func bake(cell: Vector2) -> void:
	baked = Vector2i(cell.ceil())
	_px = roundi(baked.y * 0.82)
	size = Vector2i(ACROSS, 512 / ACROSS) * (baked + Vector2i.ONE * 2 * ROOM)
	_easel.queue_redraw()
	render_target_update_mode = SubViewport.UPDATE_ONCE

func _draw_all() -> void:
	for code in _places:
		for bold in 2:
			var n: int = _places[code] + 256 * bold
			var at := Vector2(n % ACROSS, n / ACROSS) * Vector2(baked + Vector2i.ONE * 2 * ROOM) + Vector2.ONE * ROOM
			if not _ruled(code, at):
				_letter(code, at, _bold if bold else _regular)

func _letter(code: int, at: Vector2, font: Font) -> void:
	var px := _px
	if not font.has_char(code):
		font = _signs
	var wide := font.get_char_size(code, px).x
	if wide > baked.x * 1.15:   # A sign from another font has to fit into the cell.
		px = int(px * baked.x * 1.15 / wide)
		wide = font.get_char_size(code, px).x
	var up := _regular.get_ascent(_px)
	var down := _regular.get_descent(_px)
	var base := roundf((baked.y + up - down) / 2) - (_px - px) * 0.3
	_easel.draw_char(font, at + Vector2(roundf((baked.x - wide) / 2), base), char(code), px, Color.WHITE)

## Lines and blocks reach the edges of their cell, so terminals draw them themselves.
func _ruled(code: int, at: Vector2) -> bool:
	var w := float(baked.x)
	var h := float(baked.y)
	var thin := maxf(1, roundf(h / 14))
	var mid := Vector2(floorf((w - thin) / 2), floorf((h - thin) / 2))
	var arms: String = {"─": "lr", "│": "ud", "┌": "rd", "┐": "ld", "└": "ru", "┘": "lu", "├": "udr", "┤": "udl", "┬": "lrd", "┴": "lru", "┼": "lrud",
		"⎿": "ur"}.get(char(code), "")
	for arm in arms:
		match arm:
			"l": _box(at, 0, mid.y, mid.x + thin, thin)
			"r": _box(at, mid.x, mid.y, w - mid.x, thin)
			"u": _box(at, mid.x, 0, thin, mid.y + thin)
			"d": _box(at, mid.x, mid.y, thin, h - mid.y)
	if arms:
		return true
	var low := "▁▂▃▄▅▆▇█".find(char(code)) + 1
	if low:
		_box(at, 0, h - roundf(h * low / 8), w, roundf(h * low / 8))
		return true
	var part: String = {"▛": "ul bl ur", "▜": "ul ur br", "▙": "ul bl br", "▟": "ur bl br", "▘": "ul", "▝": "ur", "▖": "bl", "▗": "br"}.get(char(code), "")
	for corner in ["ul", "ur", "bl", "br"]:
		if corner in part:
			_box(at, 0.0 if corner[1] == "l" else floorf(w / 2), 0.0 if corner[0] == "u" else floorf(h / 2), ceilf(w / 2), ceilf(h / 2))
	if part:
		return true
	var left := "▏▎▍▌▋▊▉".find(char(code)) + 1
	if left:
		_box(at, 0, 0, maxf(1, roundf(w * left / 8)), h)
		return true
	match char(code):
		"▐": _box(at, floorf(w / 2), 0, w - floorf(w / 2), h)
		"━": _box(at, 0, mid.y - 1, w, thin + 2)
		"╸": _box(at, 0, mid.y - 1, ceilf(w / 2), thin + 2)
		"╌": _dashes(at, mid.y, thin)
		"░", "▒", "▓": _grit(at, "░▒▓".find(char(code)))
		"╭", "╮", "╰", "╯": _bend(at, "╭╮╰╯".find(char(code)), mid, thin)
		_: return false
	return true

func _box(at: Vector2, x: float, y: float, w: float, h: float) -> void:
	_easel.draw_rect(Rect2(at + Vector2(x, y), Vector2(w, h)), Color.WHITE)

func _dashes(at: Vector2, y: float, thin: float) -> void:
	for k in 2:
		_box(at, roundf(baked.x * (0.08 + 0.5 * k)), y, roundf(baked.x * 0.34), thin)

func _grit(at: Vector2, much: int) -> void:
	var dot := maxf(1, roundf(baked.x / 11.0))
	for y in int(baked.y / dot):
		for x in int(ceilf(baked.x / dot)):
			var on: bool = [x % 4 == (y % 2) * 2 and y % 1 == 0, (x + y) % 2 == 0, not (x % 4 == (y % 2) * 2)][much]
			if on:
				_box(at, x * dot, y * dot, minf(dot, baked.x - x * dot), dot)

func _bend(at: Vector2, which: int, mid: Vector2, thin: float) -> void:
	var right := which in [0, 2]
	var under := which in [0, 1]
	var r := minf(mid.x, mid.y)
	var c := mid + Vector2.ONE * thin / 2
	var hub := c + Vector2(r if right else -r, r if under else -r)
	var from: float = [PI, -PI / 2, PI / 2, 0.0][which]
	_easel.draw_arc(at + hub, r, from, from + PI / 2, 12, Color.WHITE, thin, true)
	_box(at, mid.x, hub.y if under else 0.0, thin, baked.y - hub.y if under else hub.y)
	if baked.x - hub.x > 0 and right:
		_box(at, hub.x, mid.y, baked.x - hub.x, thin)
	elif hub.x > 0 and not right:
		_box(at, 0, mid.y, hub.x, thin)

## The colors by number: 16 to 255 are the ones every terminal has, below that are the window's own.
func mix(lanes: Array) -> void:
	var sheet := Image.create(256, lanes.size(), false, Image.FORMAT_RGB8)
	for y in lanes.size():
		var own: Color = lanes[y].color
		for k in range(16, 232):
			var parts := [(k - 16) / 36, (k - 16) / 6 % 6, (k - 16) % 6].map(func(p): return (55 + 40 * p) / 255.0 if p else 0.0)
			sheet.set_pixel(k, y, Color(parts[0], parts[1], parts[2]))
		for k in range(232, 256):
			sheet.set_pixel(k, y, Color.from_rgba8(8 + 10 * (k - 232), 8 + 10 * (k - 232), 8 + 10 * (k - 232)))
		var mine := [own * 0.25, Color(0.87, 0.87, 0.87), own.lerp(Color.WHITE, 0.08), own.lerp(Color.WHITE, 0.45), own * 0.085, own * 0.45, Color("333333"), Color.WHITE, own * 0.16, Color("225c2b"), Color("7a2936"), Color("0c0c0d")]
		for k in mine.size():
			sheet.set_pixel(k, y, Color(mine[k], 1))
	tints = ImageTexture.create_from_image(sheet)

static func style(fg, bg = 0, bold := false) -> int:
	return (NAMES[fg] if fg is String else fg) | (NAMES[bg] if bg is String else bg) << 8 | (BOLD if bold else 0)

## Text and its style in turns, as one row of cells.
func row(runs: Array, cols: int, ground := 0) -> PackedInt32Array:
	var cells := PackedInt32Array()
	cells.resize(cols)
	cells.fill(ground << 24)
	var x := 0
	for k in range(0, runs.size(), 2):
		var how: int = runs[k + 1]
		var behind := how >> 8 & 255
		var rest := (how & 255) << 16 | (behind if behind else ground) << 24 | (256 if how & BOLD else 0)
		for code in (runs[k] as String).to_utf32_buffer().to_int32_array():
			if x >= cols:
				return cells
			cells[x] = rest | int(_places.get(code, 31))
			x += 1
	return cells
