extends "res://themes/slashdot/titles.gd"
## A line of the song as the headline of a story: white on the bar, the first row set in by the round
## corner. What has been sung is selected, and that is the same two colors the other way round.

const STEPS := [60, 56, 53, 50, 48, 46, 44, 42, 40, 38, 36, 34, 33, 32, 31, 30, 29, 28, 27, 26, 25, 24, 22, 20, 18]
const CORNER := 0.42   ## What the corner takes from the first row, of the row's height.
const STAND := 0.80    ## From the top of a row to the line that its letters stand on.

## Letters are a little larger than the rows are apart, as in a tight headline.
static func letter(px: int) -> int:
	return roundi(px * 1.034)

func width(text: String, px: int) -> float:
	return super(text, letter(px))

func _room(line: Dictionary) -> Array:
	var room := super(line)
	room[0][0] += CORNER
	return room

func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var key := [line.id, line.words.size(), line.words[-1].to, line.beats.size(), Vector2i(box), most]
	if _cache.has(key):
		return _cache[key]
	if _cache.size() > 200:
		_cache.clear()
	var texts := _texts(line, caps)
	var room := _room(line)
	var px: int = STEPS[-1]
	for size in STEPS:
		if size <= most and _fits(texts, room, box, size):
			px = size
			break
	var rows := _wrap(texts, room, box.x, px)
	var result := {px = px, places = [], tracks = [], rows = rows.size(), height = rows.size() * px * lead, width = _widest(rows), ascent = font.get_ascent(px)}
	result.places.resize(texts.size())
	for r in rows.size():
		_set_row(result, line, texts, rows[r], r)
	_cache[key] = result
	return result

func _even(lane, box: Rect2, most: int, caps: bool) -> int:
	var key := [lane.pages, Vector2i(box.size), most, caps]
	var known: Array = _sizes.get(lane.index, [])
	if known and known[0] == key:
		return known[1]
	var slot := Vector2(box.size.x, _slot(lane, box, most))
	var px: int = STEPS[-1]
	for size in STEPS:
		var bad: int = lane.lines.reduce(func(sum, line): return sum + int(not _fits(_texts(line, caps), _room(line), slot, size)), 0)
		if size <= most and bad * 8 <= lane.lines.size():
			px = size
			break
	_sizes[lane.index] = [key, px]
	return px

## The bar has a little room above the letters and below them, where the slot has it.
static func air(lay: Dictionary, slot: int) -> int:
	return clampi((slot - 2 - int(lay.height)) / 2, 0, roundi(lay.px * 0.12))

func top_of(line: Dictionary, lane, box: Rect2, lay: Dictionary, most: int) -> Vector2:
	return super(line, lane, box, lay, most) + Vector2(0, air(lay, most))

func paint(canvas: CanvasItem, lay: Dictionary, line: Dictionary, _lane, stage, top: Vector2, look: Dictionary) -> void:
	if look.alpha < 0.5:   # A page of those years was there or it was not.
		return
	var id := canvas.get_canvas_item()
	for r in lay.tracks.size():
		var now := roundf(edge(lay.tracks[r], stage.bar))
		var begun := range(lay.places.size()).filter(func(n): return lay.places[n].row == r and stage.bar >= line.words[n].from)
		if begun:
			var last: Dictionary = lay.places[begun[-1]]
			var from: float = lay.places[begun[0]].x - 1
			Ink.fill(canvas, top.x + from, top.y + r * lay.px, minf(now, last.x + last.w + last.tail) - from + 1, lay.px, look.block)
		for n in lay.places.size():
			if lay.places[n].row == r:
				# Whoever has been to a page finds its link in another color.
				var ink: Color = look.been if look.hit.call(line.words[n].id) else look.ink
				_letters(id, lay.places[n], lay.px, now if n in begun else -INF, top, look.base, ink)
				_tail(canvas, lay.places[n], lay.px, now if n in begun else -INF, top, look.base, ink)
		for dot in lay.tracks[r].dots:
			_bullet(canvas, top + Vector2(dot.x + roundf(0.12 * lay.px) + 1, r * lay.px + roundf(0.52 * lay.px)), roundi(lay.px * 0.13), stage.bar >= dot.time, look)

func _letters(id: RID, place: Dictionary, px: int, now: float, top: Vector2, base: Color, ink: Color) -> void:
	var at := top + Vector2(place.x, place.row * px + roundf(STAND * px))
	if now <= place.x or now >= place.x + place.w:
		font.draw_string(id, at, place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, letter(px), base if now <= place.x else ink)
		return
	for k in place.text.length():
		var pos := at + Vector2(place.chars[k], 0)
		if place.x + place.chars[k] < now and place.x + place.chars[k + 1] > now:
			_split(id, pos, place.text.unicode_at(k), letter(px), top.x + now + 1, ink, base)
		else:
			font.draw_string(id, pos, place.text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, letter(px), ink if place.x + place.chars[k] < now else base)

## A long note is written with dashes.
func _tail(canvas: CanvasItem, place: Dictionary, px: int, now: float, top: Vector2, base: Color, ink: Color) -> void:
	var x: float = place.x + place.w + roundf(0.14 * px)
	while x < place.x + place.w + place.tail - 0.2 * px:
		Ink.fill(canvas, top.x + x, top.y + place.row * px + roundf(0.52 * px), roundf(0.24 * px), maxi(2, px / 12), ink if x < now else base)
		x += roundf(0.36 * px)

## The two bullets of a list: a ring, and a full one for a beat of the count that has come.
func _bullet(canvas: CanvasItem, at: Vector2, half: int, full: bool, look: Dictionary) -> void:
	for ring in [[half, look.base], [half - maxi(1, half / 2), look.bar]]:
		if ring[0] == half or not full:
			for y in range(-ring[0], ring[0] + 1):
				var x := roundf(sqrt((ring[0] + 0.4) ** 2 - y * y))
				Ink.fill(canvas, at.x - x, at.y + y, 2 * x + 1, 1, ring[1])
