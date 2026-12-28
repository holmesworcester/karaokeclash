extends "res://core/lyrics.gd"
## Lyrics as text in a terminal: one size for a page, flush left, every letter in a cell of its own. What has
## been sung takes the mic's color and an underline, which curls under a word that landed. The word that is
## being sung is selected, letter by letter.

const FINE := 4          ## Letters are a whole number of quarter cells wide,
const LEAST := 8         ## and never less than this many.
const SURE := 0.4        ## A terminal shows a line or does not: from this alpha on it is there,
const DIM := 0.76        ## and below this one it is dim.
const BURST := "✢✳✶✻✽✻"  ## What becomes of the dot of a beat.
const HANG := 2          ## A row that goes on stands in by this many letters.
const GRAY := Color("a8a8a8")

var small: Font          ## The terminal's own weight,
var signs: Font          ## and the font it takes its signs from.
var cell := Vector2(11, 22)

func _init(face: Font, small_: Font, signs_: Font) -> void:
	super(face)
	small = small_
	signs = signs_
	lead = 1.2

## The width of every letter.
func step(px: int) -> float:
	return roundf(px * 0.6 * FINE / cell.x) * cell.x / FINE

func size_for(quarters: int) -> int:
	return roundi(quarters * cell.x / FINE / 0.6)

func width(text: String, px: int) -> float:
	return text.length() * step(px)

## Time without words takes up whole letters, and the beats of a count have a space behind them.
func _room(line: Dictionary) -> Array:
	var room: Array = super(line).map(func(pair): return pair.map(func(much): return roundf(much / 0.6)))
	room[0][0] = line.beats.size() + 1 if line.beats else 0
	for i in range(1, room.size()):   # A cell for each beat of a rest, and a space behind them.
		var beats := ceili(line.words[i].from * 4 - 0.3) - ceili(line.words[i - 1].to * 4 + 0.2)
		if beats > 0:
			room[i][0] = maxf(room[i][0], beats + 1)
	return room

func _wrap(texts: Array[String], room: Array, limit: float, px: int) -> Array:
	var one := step(px)
	var rows := [[]]
	var x := 0.0 if limit < INF else 1e6   # `fit` may never prefer one row of smaller type.
	for i in texts.size():
		var w := texts[i].length() * one
		var tail: float = room[i][1] * one
		var before: float = room[i][0] * one + (one if i else 0.0)
		if rows[-1] and x + before + w + tail > limit + 0.5:
			rows.append([])
			x = 0.0
			before = HANG * one
		rows[-1].append({i = i, x = x + before, w = w, tail = tail})
		x += before + w + tail
	return rows

## Flush left instead of centred.
func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var lay := super(line, box, most, caps)
	if not lay.has("left"):
		lay.left = true
		var one := step(lay.px)
		for n in lay.places.size():
			lay.places[n].n = n
		for r in lay.rows:
			var mine: Array = lay.places.filter(func(it): return it.row == r)
			var half: float = mine.reduce(func(far, it): return maxf(far, it.x + it.w + it.tail), 0.0)
			for it in mine:
				it.x += half
			var track: Dictionary = lay.tracks[r]
			for k in track.x.size():
				track.x[k] += half
			track.dots = _cells(track.dots, line, mine, one)
			for dot in track.dots:
				dot.x -= 0.12 * lay.px
	return lay

## A beat is a sign like any other, so it has a cell of its own: the last one stands a space before its word, the others
## in front of it. One that would stand on the word before is left out.
func _cells(dots: Array, line: Dictionary, mine: Array, one: float) -> Array:
	var kept := []
	var free := 0.0
	for it in mine:
		var from: float = line.words[it.n].from
		var before: Array = dots.filter(func(dot): return dot.time < from and not kept.has(dot) and not dot.has("cell"))
		for k in before.size():
			before[k].cell = roundf(it.x / one) - 1 - before.size() + k
			if before[k].cell >= free:
				before[k].x = (before[k].cell + 0.5) * one
				kept.append(before[k])
		free = roundf((it.x + it.w + it.tail) / one)
	return kept

## The largest size at which most lines of the page take one row, and none more rows than it has room for.
func _even(lane, box: Rect2, most: int, caps: bool) -> int:
	var key := [lane.pages, Vector2i(box.size), most, caps]
	var known: Array = _sizes.get(lane.index, [])
	if known and known[0] == key:
		return known[1]
	var quarters := int(most * 0.6 * FINE / cell.x)
	while quarters > LEAST:
		var px := size_for(quarters)
		var rows: Array = lane.lines.map(func(line): return _wrap(_texts(line, caps), _room(line), box.size.x, px).size())
		if not rows or rows.max() * px * lead <= box.size.y / lane.rows + 1 and rows.count(1) * 3 >= rows.size() * 2:
			break
		quarters -= 1
	_sizes[lane.index] = [key, size_for(quarters)]
	return size_for(quarters)

func top_of(line: Dictionary, lane, box: Rect2, _lay: Dictionary, most: int) -> Vector2:
	return Vector2(box.position.x, box.position.y + roundf(line.row * _slot(lane, box, most) / cell.y * 2) * cell.y / 2)

func paint(canvas: CanvasItem, set_: Dictionary, line: Dictionary, lane, stage, top: Vector2, look: Dictionary) -> void:
	if look.alpha < SURE:
		return
	var px: int = set_.px
	var one := step(px)
	var tall := 2 * one
	var plain: Color = look.base if look.alpha >= DIM else look.base.lerp(Color.BLACK, 0.34)
	var from := {}   # Row -> where its underline begins.
	for n in set_.places.size():
		var place: Dictionary = set_.places[n]
		var at := top + Vector2(place.x, place.row * px * lead)
		var held := roundi(place.tail / one)
		var whole: String = place.text + "~".repeat(held)
		var now := 0
		if stage.bar >= line.words[n].from:
			now = clampi(floori((edge(set_.tracks[place.row], stage.bar) - place.x) / one + 0.5), 0, whole.length())
		var over: bool = now == whole.length() or stage.bar >= set_.tracks[place.row].time[-1]
		if now and not over:
			canvas.draw_rect(Rect2(at, Vector2(now * one, tall)), look.lit)
		for k in whole.length():
			var color: Color = plain if k < place.text.length() else plain.lerp(Color.BLACK, 0.4)
			if over:
				color = look.lit
			elif k < now:
				color = look.rim
			_letter(canvas, font, whole[k], at + Vector2(k * one, 0), px, color)
		if over:
			if place.row in from:
				_under(canvas, Vector2(from[place.row], at.y), at.x, one, look.lit, false)
			_under(canvas, at, at.x + whole.length() * one, one, look.lit, lane.marks.has(line.words[n].id))
			from[place.row] = at.x + whole.length() * one
	for r in set_.tracks.size():
		for dot in set_.tracks[r].dots:
			var since: float = (stage.bar - dot.time) / stage.tempo
			var sign := BURST[mini(int(since * 14), BURST.length() - 1)] if since >= 0 else "·"
			_letter(canvas, font, sign, top + Vector2(dot.x + 0.12 * px - one / 2, r * px * lead), px, look.lit if since >= 0 else plain)

## An underline as terminals draw it: straight, or curled.
func _under(canvas: CanvasItem, from: Vector2, to: float, one: float, color: Color, curled: bool) -> void:
	var thick := maxf(2, roundf(one * 0.1))
	var y := from.y + roundf(one * 1.78)
	if not curled:
		canvas.draw_rect(Rect2(from.x, y - thick / 2, to - from.x, thick), color)
		return
	var line := PackedVector2Array()
	for k in int((to - from.x) / one * 8) + 1:
		line.append(Vector2(from.x + k * one / 8, y - sin(k * PI / 4) * one * 0.11))
	canvas.draw_polyline(line, color, thick, true)

## One letter in its cell. What the terminal's font lacks comes from another one, made to fit.
func _letter(canvas: CanvasItem, face: Font, sign: String, at: Vector2, px: int, color: Color) -> void:
	if sign == " ":
		return
	var one := step(px)
	var code := sign.unicode_at(0)
	var high := font.get_height(px)
	if face.has_char(code):
		canvas.draw_char(face, at + Vector2(0, one - high / 2 + font.get_ascent(px)), sign, px, color)
		return
	var less := int(px * minf(1.0, one / signs.get_char_size(code, px).x))
	canvas.draw_char(signs, at + Vector2((one - signs.get_char_size(code, less).x) / 2, one * 1.12 + signs.get_ascent(less) - signs.get_height(less) / 2), sign, less, color)

## Text in the terminal's own weight, in runs of [text, color]. It answers with its width.
func type(canvas: CanvasItem, runs: Array, at: Vector2, px: int) -> float:
	var x := 0.0
	for run in runs:
		for sign in run[0]:
			_letter(canvas, small, sign, at + Vector2(x, 0), px, run[1])
			x += step(px)
	return x
