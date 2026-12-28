extends "res://core/lyrics.gd"
## The lyrics in our own capitals. A line that is to come is ruled in pencil on white. What is sung is filled in stroke
## by stroke, and no letter looks like the one before it. The core still decides where every word is and when.

const Kit := preload("res://themes/hunch/kit.gd")
const CAP := 0.74      ## A capital, in the size of the type, and
const SIDE := 0.0555   ## the room at each side of it.

var kit: Kit
var letters: Texture2D
var table: Dictionary

func _init(face: Font, kit_: Kit) -> void:
	super(face)
	kit = kit_
	letters = Kit.picture("letters")
	table = JSON.parse_string(FileAccess.get_file_as_string("res://themes/hunch/letters.json"))

## Text in outline, with its left end on `foot`. The first `done` points of it are filled in.
func write(canvas: CanvasItem, text: String, foot: Vector2, px: float, done: float, lit: int, base: int, alpha: float, seed_: int) -> void:
	var x := 0.0
	for k in text.length():
		var wide := font.get_string_size(text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, 100).x * px / 100.0
		_letter(canvas, text[k], foot + Vector2(x, 0), px, clampf((done - x) / wide, 0, 1), lit, base, alpha, seed_ * 7 + k)
		x += wide

func _letter(canvas: CanvasItem, c: String, foot: Vector2, px: float, done: float, lit: int, base: int, alpha: float, seed_: int) -> void:
	c = c.to_upper()
	c = {"’": "'", "‘": "'", "“": '"', "”": '"', "—": "–", "…": "."}.get(c, c)
	if c == " ":
		return
	if table.joined.has(c):
		var parts: Array = table.joined[c]
		_cell(canvas, parts[0], foot, px, done, lit, base, alpha, seed_)
		_cell(canvas, parts[1], foot + Vector2(parts[2] * px, 0), px, floorf(done), lit, base, alpha, seed_)
	elif table.cells.has(c):
		_cell(canvas, c, foot, px, done, lit, base, alpha, seed_)
	else:   # A letter that nobody has drawn yet comes from a font.
		font.draw_string_outline(canvas.get_canvas_item(), foot, c, HORIZONTAL_ALIGNMENT_LEFT, -1, int(px), int(px * 0.10), Kit.how(0, 1, Kit.LETTER + Kit.SHADOW, alpha))
		font.draw_string(canvas.get_canvas_item(), foot, c, HORIZONTAL_ALIGNMENT_LEFT, -1, int(px), Kit.how(0, 1, Kit.LETTER + (lit if done > 0.5 else base), alpha))

func _cell(canvas: CanvasItem, c: String, foot: Vector2, px: float, done: float, lit: int, base: int, alpha: float, seed_: int) -> void:
	var all: Array = table.cells[c]
	var it: Array = all[posmod(seed_, all.size())]
	var by: float = px / table.em
	var to := Rect2(foot + Vector2(SIDE * px - it[4] * by, -it[5] * by), Vector2(it[2], it[3]) * by)
	var from := Rect2(it[0], it[1], it[2], it[3])
	if done < 1:
		canvas.draw_texture_rect_region(letters, to, from, Kit.how(0, 1, base, alpha))
	canvas.draw_texture_rect_region(letters, to, from, Kit.how(1, done, lit, alpha))

func paint(canvas: CanvasItem, set_: Dictionary, line: Dictionary, lane, stage, top: Vector2, look: Dictionary) -> void:
	var px: float = set_.px
	var alpha: float = look.alpha
	_rule(canvas, set_, top, px, alpha)
	_guide(canvas, set_, line, stage, top, look)
	for i in line.words.size():
		var word: Dictionary = line.words[i]
		var place: Dictionary = set_.places[i]
		var since: float = (stage.bar - word.from) / stage.tempo
		var grow: float = 1.0 + 0.045 / maxf(1.0, place.w / px) * (exp(-since * 7.0) if since > 0 else 0.0)
		var mid := top + Vector2(place.x + place.w / 2, (place.row + 0.5) * px * lead)
		var done: float = edge(set_.tracks[place.row], stage.bar) - place.x if since > 0 else 0.0
		var foot := Vector2(-place.w / 2, 0.37 * px)
		var mark: Dictionary = lane.marks.get(word.id, {})
		canvas.draw_set_transform_matrix(Transform2D(0, Vector2.ONE * grow, 0, mid))
		if mark.get("grade", 0) > 0:   # It is a fact now, so it is underlined.
			var far: float = place.w * clampf((stage.clock - mark.at) / 0.16, 0, 1)
			_bar(canvas, foot + Vector2(0, 0.115 * px), foot + Vector2(far, 0.115 * px + 0.02 * px * sin(i * 2.3)), 0.075 * px, Kit.how(0, 1, look.lit, alpha))
		for k in place.text.length():
			var x: float = place.chars[k]
			_letter(canvas, place.text[k], foot + Vector2(x, 0), px, clampf((done - x) / maxf(1.0, place.chars[k + 1] - x), 0, 1), look.lit, look.base, alpha, absi(word.id) * 5 + k)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## The lines that somebody ruled for the letters to stand on. Nobody rubs them out.
func _rule(canvas: CanvasItem, set_: Dictionary, top: Vector2, px: float, alpha: float) -> void:
	for r in set_.tracks.size():
		var y: float = top.y + (r + 0.5) * px * lead
		for side in [-0.37, 0.37]:
			var slant := 0.008 * px * sin(r * 3.0 + side * 9.0)
			canvas.draw_line(Vector2(top.x - set_.width / 2 - 0.5 * px, y + side * px - slant), Vector2(top.x + set_.width / 2 + 0.5 * px, y + side * px + slant), Kit.how(1, 0, 0, 0.36 * alpha), maxf(1.0, 0.014 * px))

## The count as steps that are ticked, a long note as a bar that is filled, and under the row the pencil that keeps time.
func _guide(canvas: CanvasItem, set_: Dictionary, line: Dictionary, stage, top: Vector2, look: Dictionary) -> void:
	var px: float = set_.px
	var alpha: float = look.alpha
	for r in set_.tracks.size():
		var track: Dictionary = set_.tracks[r]
		var y: float = top.y + (r + 0.5) * px * lead
		var now := edge(track, stage.bar)
		for n in set_.places.size():
			var place: Dictionary = set_.places[n]
			if place.row != r or place.tail <= 0:
				continue
			var a := Vector2(top.x + place.x + place.w + 0.14 * px, y + 0.04 * px)
			var b := Vector2(top.x + place.x + place.w + place.tail - 0.08 * px, y + 0.03 * px)
			_bar(canvas, a, b, 0.20 * px, Kit.how(0, 1, look.base, alpha))
			if top.x + now > a.x and stage.bar > line.words[n].from:
				_bar(canvas, a, Vector2(minf(top.x + now, b.x), b.y), 0.20 * px, Kit.how(0, 1, look.lit, alpha))
			var high := Vector2(0, 0.10 * px)
			for edge_ in [[a - high, b - high], [b + high, a + high], [a + high, a - high], [b - high, b + high]]:
				var way: Vector2 = (edge_[1] - edge_[0]).normalized() * 0.035 * px
				canvas.draw_line(edge_[0] - way, edge_[1] + way, Kit.how(1, 0, 0, alpha), 0.030 * px)
		for n in track.dots.size():
			_step(canvas, Vector2(top.x + track.dots[n].x + 0.12 * px, y + 0.02 * px), px, (stage.bar - track.dots[n].time) / stage.tempo, n + 1 if r == 0 and n < line.beats.size() else 0, look, alpha)
		if stage.bar > track.time[0] and stage.bar < track.time[-1]:
			var low: float = y + 0.50 * px
			_bar(canvas, Vector2(top.x + track.x[0], low), Vector2(top.x + now, low), 0.022 * px, Kit.how(1, 0, 0, 0.8 * alpha))
			canvas.draw_circle(Vector2(top.x + now, low), 0.060 * px, Kit.how(0, 1, look.lit, alpha))

func _step(canvas: CanvasItem, at: Vector2, px: float, since: float, number: int, look: Dictionary, alpha: float) -> void:
	canvas.draw_circle(at, 0.165 * px, Kit.how(0, 1, look.base, alpha))
	canvas.draw_arc(at, 0.165 * px, -2.0, 4.6, 26, Kit.how(1, 0, 0, alpha), 0.024 * px)
	if number:
		kit.lay(canvas, "step %d" % number, at, 0.0046 * px, Kit.how(1, 0, 0, alpha))
	if since > 0:
		kit.lay(canvas, "tick %d" % (number % 3), at + Vector2(0.06, -0.06) * px, 0.0042 * px * (1.0 + 0.5 * exp(-since * 10.0)), Kit.how(0, clampf(since / 0.09, 0, 1), look.lit, alpha))

func _bar(canvas: CanvasItem, a: Vector2, b: Vector2, thick: float, color: Color) -> void:
	canvas.draw_line(a, b, color, thick)
