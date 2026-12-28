extends "res://core/lyrics.gd"
## Spells karaoke lyrics directly out of real 5x7 Minecraft Redstone Lamp pixel bitmaps inside
## each bay's `cols x rows` lamp framebuffer (`lamp_vp`), where every pixel of every glyph maps
## 1-to-1 to whole 16x16 Minecraft Redstone Lamp blocks in `wall.gdshader`.
##
## Channel encoding in `lamp_vp`:
##   R = unsung bright-white lit Redstone Lamp ON
##   G = sung mic-colored / golden lit Redstone Lamp ON
##   B = hit-gold / active Redstone Dust runner / beat-lamp spark
##   A (with RGB=0) = switched-OFF dark Redstone Lamp moat around glyphs for crisp contrast

const UNLIT_MOAT := Color(0.0, 0.0, 0.0, 1.0)
const LAMP_WHITE := Color(1.0, 0.0, 0.0, 1.0)
const LAMP_SUNG  := Color(0.0, 1.0, 0.0, 1.0)
const LAMP_GOLD  := Color(0.0, 1.0, 1.0, 1.0)
const LAMP_DUST  := Color(0.0, 0.0, 1.0, 1.0)

## Authentic 5x7 Redstone ROM bitmap font (5 columns x 7 rows per glyph, guaranteed open counters!).
const GLYPHS := {
	"A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
	"B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
	"C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
	"D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
	"E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
	"F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
	"G": ["01111", "10000", "10000", "10111", "10001", "10001", "01110"],
	"H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
	"I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
	"J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
	"K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
	"L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
	"M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
	"N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
	"O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
	"P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
	"Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
	"R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
	"S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
	"T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
	"U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
	"V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
	"W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
	"X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
	"Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
	"Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
	"0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
	"1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
	"2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
	"3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
	"4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
	"5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
	"6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
	"7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
	"8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
	"9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
	"!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
	"?": ["01110", "10001", "00001", "00110", "00100", "00000", "00100"],
	".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
	",": ["00000", "00000", "00000", "00000", "00100", "00100", "01000"],
	"'": ["00100", "00100", "00100", "00000", "00000", "00000", "00000"],
	"’": ["00100", "00100", "00100", "00000", "00000", "00000", "00000"],
	"-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
	":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
	"(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
	")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
	"&": ["01100", "10010", "01100", "10101", "10010", "10010", "01101"],
}

var vp_scale := 4.0  ## SubViewport pixels per 1 Redstone Lamp block.

func _init(face: Font) -> void:
	super(face)
	gap = 0.24
	lead = 1.45

## Consistent 5x7 monospaced character width so `fit()` layouts align cleanly with our 5x7 lamp ROM!
func width(text: String, px: int) -> float:
	if text.is_empty():
		return 0.0
	var pitch := float(px) * 6.0 / 7.0
	return float(text.length()) * pitch - float(px) * 1.0 / 7.0

## Paint the bay's active lines into the SubViewport lamp mask using pure 5x7 Redstone Lamp pixels!
func paint_mask(canvas: Control, lane, stage, box: Rect2, most: int, alpha: float) -> void:
	if alpha <= 0.01:
		return
	var look := func(_line: Dictionary) -> Dictionary:
		return {alpha = alpha}
	var saved = stage.witness
	stage.witness = null
	read(canvas, lane, stage, box, most, look, alpha, true)
	stage.witness = saved

## Draw a single 5x7 bitmap character at lamp-snapped top-left `(gx, gy)` with `lamp_mult` lamps per dot.
func draw_glyph(canvas: CanvasItem, ch: String, gx: float, gy: float, lamp_mult: float, fill: Color, moat: Color) -> void:
	var rows: Array = GLYPHS.get(ch.to_upper(), GLYPHS["?"])
	var s := vp_scale * lamp_mult
	# 1-lamp dark unlit moat behind the glyph's lit pixels first!
	for ry in 7:
		var row_str: String = rows[ry]
		for rx in 5:
			if row_str[rx] == "1":
				var r := Rect2(gx + rx * s, gy + ry * s, s, s)
				canvas.draw_rect(r.grow(vp_scale), moat)
	# Now paint the crisp lit Redstone Lamp pixels!
	for ry in 7:
		var row_str: String = rows[ry]
		for rx in 5:
			if row_str[rx] == "1":
				var r := Rect2(gx + rx * s, gy + ry * s, s, s)
				canvas.draw_rect(r, fill)

## Override `paint()` so every lyric character is spelled out directly in crisp 5x7 Redstone Lamp blocks!
func paint(canvas: CanvasItem, set_: Dictionary, line: Dictionary, lane, stage, top: Vector2, look: Dictionary) -> void:
	var px: int = set_.px
	var alpha: float = look.get("alpha", 1.0)
	# Choose integer Redstone Lamp scale per glyph pixel (1 lamp = 5x7, 2 lamps = 10x14!).
	var lamp_mult: float = 2.0 if float(px) >= vp_scale * 12.5 else 1.0
	var s := vp_scale * lamp_mult
	var glyph_h := 7.0 * s
	var step_x := 6.0 * s

	# 1) Draw dark unlit moat + beat dots / long-note tails / Redstone Dust runner first.
	_guide(canvas, set_, line, stage, top, look)

	# 2) Pass 1: draw 1-lamp unlit dark Redstone Lamp moat around every active letter pixel.
	for i in line.words.size():
		var place: Dictionary = set_.places[i]
		var txt: String = place.text
		var row_y := floorf((top.y + (place.row + 0.5) * px * lead - glyph_h * 0.5) / vp_scale) * vp_scale
		var word_w := float(txt.length()) * step_x - s
		var word_x := floorf((top.x + place.x + (place.w - word_w) * 0.5) / vp_scale) * vp_scale
		for k in txt.length():
			var ch := txt[k]
			if ch == " ":
				continue
			var rows: Array = GLYPHS.get(ch.to_upper(), GLYPHS["?"])
			var gx := word_x + k * step_x
			for ry in 7:
				var row_str: String = rows[ry]
				for rx in 5:
					if row_str[rx] == "1":
						canvas.draw_rect(Rect2(gx + rx * s, row_y + ry * s, s, s).grow(vp_scale), fade(UNLIT_MOAT, alpha))

	# 3) Pass 2: light each Redstone Lamp pixel column-by-column as the karaoke sweep advances!
	for i in line.words.size():
		var word: Dictionary = line.words[i]
		var place: Dictionary = set_.places[i]
		var txt: String = place.text
		var row_y := floorf((top.y + (place.row + 0.5) * px * lead - glyph_h * 0.5) / vp_scale) * vp_scale
		var word_w := float(txt.length()) * step_x - s
		var word_x := floorf((top.x + place.x + (place.w - word_w) * 0.5) / vp_scale) * vp_scale
		var sweep_x := top.x + edge(set_.tracks[place.row], stage.bar)
		var since: float = (stage.bar - word.from) / stage.tempo
		var mark: Dictionary = lane.marks.get(word.id, {})
		var sung_col := LAMP_GOLD if mark else LAMP_SUNG
		for k in txt.length():
			var ch := txt[k]
			if ch == " ":
				continue
			var rows: Array = GLYPHS.get(ch.to_upper(), GLYPHS["?"])
			var gx := word_x + k * step_x
			for ry in 7:
				var row_str: String = rows[ry]
				for rx in 5:
					if row_str[rx] == "1":
						var lx := gx + rx * s
						var lit := since > 0.0 and (lx + s * 0.5) <= sweep_x
						var col := sung_col if lit else LAMP_WHITE
						canvas.draw_rect(Rect2(lx, row_y + ry * s, s, s), fade(col, alpha))

## Square Minecraft Redstone Lamp beat dots, segmented long-note lamp bars, and stepped Redstone Dust runner!
func _guide(canvas: CanvasItem, set_: Dictionary, line: Dictionary, stage, top: Vector2, look: Dictionary) -> void:
	var px: float = set_.px
	var alpha: float = look.get("alpha", 1.0)
	var step := vp_scale
	var lamp_mult: float = 2.0 if px >= step * 12.5 else 1.0
	var s := step * lamp_mult
	for r in set_.tracks.size():
		var track: Dictionary = set_.tracks[r]
		var y: float = floorf((top.y + (r + 0.5) * px * lead) / step) * step
		var now := edge(track, stage.bar)
		# Long-note tails: chunky horizontal bar of Redstone Lamps lighting up lamp-by-lamp!
		for n in set_.places.size():
			var place: Dictionary = set_.places[n]
			if place.row != r or place.tail <= 0:
				continue
			var a: float = place.x + place.w + 0.14 * px
			var b: float = place.x + place.w + place.tail - 0.06 * px
			var cell_w := maxf(s * 2.0, floorf((0.24 * px) / step) * step)
			var count := maxi(1, int((b - a) / cell_w))
			var h := s * 2.0
			for k in count:
				var cx := floorf((top.x + a + k * cell_w) / step) * step
				var on: bool = now > a + (k + 0.25) * cell_w and stage.bar > float(line.words[n].from)
				var rect := Rect2(cx, y - h * 0.5, maxf(s, cell_w - step), h)
				canvas.draw_rect(rect.grow(step), fade(UNLIT_MOAT, alpha))
				canvas.draw_rect(rect, fade(LAMP_SUNG if on else LAMP_WHITE, alpha))
		# Beat count dots: chunky 2x2 (or 3x3) Redstone Lamp blocks!
		for dot in track.dots:
			var since: float = (stage.bar - dot.time) / stage.tempo
			var at := Vector2(floorf((top.x + dot.x + 0.12 * px) / step) * step, y)
			var ds := s * 2.0
			var sq := Rect2(at - Vector2(ds, ds) * 0.5, Vector2(ds, ds))
			canvas.draw_rect(sq.grow(step), fade(UNLIT_MOAT, alpha))
			canvas.draw_rect(sq, fade(LAMP_GOLD if since >= 0 else LAMP_WHITE, alpha))
		# Active row runner: stepped crimson Redstone Dust blocks racing right beneath the row!
		if stage.bar > track.time[0] and stage.bar < track.time[-1]:
			var low: float = floorf((y + 4.5 * s) / step) * step
			var head_x := floorf((top.x + now) / step) * step
			for k in 7:
				var bx := head_x - k * step
				var sq := Rect2(bx, low, step, step * lamp_mult)
				canvas.draw_rect(sq.grow(step), fade(UNLIT_MOAT, alpha))
				canvas.draw_rect(sq, fade(LAMP_GOLD if k == 0 else LAMP_DUST, alpha))
