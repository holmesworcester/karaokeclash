extends "res://core/lyrics.gd"
## A line of the song as the title of a story: flush left, two rows at most, every letter on whole dots.
## Whoever sings it selects it, as with a mouse: dark letters on a pale block that follows the voice.

const Ink := preload("res://themes/slashdot/ink.gd")
const SIZES := [34, 32, 30, 28, 26, 24, 22, 20, 18, 16, 14, 12, 11, 10, 9]
const FOOT := 0.80   ## From the top of a row to the line that its letters stand on.

func _init() -> void:
	super(Ink.face(Ink.BOLD))
	lead = 1.0

func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var key := [line.id, line.words.size(), line.words[-1].to, line.beats.size(), Vector2i(box), most]
	if _cache.has(key):
		return _cache[key]
	if _cache.size() > 200:
		_cache.clear()
	var texts := _texts(line, caps)
	var room := _room(line)
	var px: int = SIZES[-1]
	for size in SIZES:
		if size <= most and _fits(texts, room, box, size):
			px = size
			break
	var rows := _wrap(texts, room, box.x, px)
	var narrow := box.x
	while rows.size() == 2 and rows[1].size() == 1 and rows[0].size() > 2:   # No word stays behind alone.
		narrow -= 4
		var other := _wrap(texts, room, narrow, px)
		if other.size() > 2:
			break
		rows = other
	var result := {px = px, places = [], tracks = [], rows = rows.size(), height = rows.size() * px * lead, width = _widest(rows), ascent = font.get_ascent(px)}
	result.places.resize(texts.size())
	for r in rows.size():
		_set_row(result, line, texts, rows[r], r)
	_cache[key] = result
	return result

func _fits(texts: Array[String], room: Array, box: Vector2, px: int) -> bool:
	var rows := _wrap(texts, room, box.x, px)
	return rows.size() <= 2 and rows.size() * px <= box.y and _widest(rows) <= box.x

## Where the words of a row are, and when the light passes them, as in core/lyrics.gd.
func _set_row(set_: Dictionary, line: Dictionary, texts: Array[String], row: Array, r: int) -> void:
	var px: int = set_.px
	var indent: float = row[0].x if r > 0 else 0.0
	for it in row:
		it.x = roundf(it.x - indent)
	var track := {time = PackedFloat64Array(), x = PackedFloat32Array(), dots = []}
	for n in row.size():
		var it: Dictionary = row[n]
		var word: Dictionary = line.words[it.i]
		var chars := PackedFloat32Array()
		for k in texts[it.i].length() + 1:
			chars.append(roundf(width(texts[it.i].substr(0, k), px)))
		set_.places[it.i] = {row = r, x = it.x, w = it.w, tail = it.tail, text = texts[it.i], chars = chars}
		if n == 0:
			var early: float = 0.125
			if it.i == 0:
				early = maxf(line.from - line.beats[0], 0.05) if line.beats else clampf(line.gap, 0.02, 0.25)
			track.time.append(word.from - early)
			track.x.append(0.0 if it.i == 0 and line.beats else it.x - 0.3 * px)
			if it.i == 0:
				_dots(track, line.beats, word.from, it.x, px)
		elif word.from - track.time[-1] >= 0.24:
			var beats := []
			for k in range(ceili(track.time[-1] * 4 + 0.2), ceili(word.from * 4 - 0.3)):
				beats.append(k / 4.0)
			_dots(track, beats, word.from, it.x, px)
		track.time.append(maxf(word.from, track.time[-1] + 0.001))
		track.x.append(it.x)
		var stop: float = word.to
		if it.i + 1 < line.words.size():
			stop = minf(stop, line.words[it.i + 1].from)
			if n + 1 < row.size():
				var far: float = row[n + 1].x - it.x
				stop = minf(stop, word.from + (line.words[it.i + 1].from - word.from) * (it.w + it.tail) / maxf(1.0, far))
		track.time.append(maxf(stop, track.time[-1] + 0.001))
		track.x.append(it.x + it.w + it.tail)
	set_.tracks.append(track)

## The largest type in which nearly all lines of a page fit, in one row or in two.
func _even(lane, box: Rect2, most: int, caps: bool) -> int:
	var key := [lane.pages, Vector2i(box.size), most, caps]
	var known: Array = _sizes.get(lane.index, [])
	if known and known[0] == key:
		return known[1]
	var px: int = SIZES[-1]
	var slot := Vector2(box.size.x, _slot(lane, box, most))
	for size in SIZES:
		if size <= most:
			var bad := 0
			for line in lane.lines:
				bad += int(not _fits(_texts(line, caps), _room(line), slot, size))
			if bad * 8 <= lane.lines.size():
				px = size
				break
	_sizes[lane.index] = [key, px]
	return px

func _slot(lane, box: Rect2, _most: int) -> float:
	return floorf(box.size.y / lane.rows)

func top_of(line: Dictionary, lane, box: Rect2, _lay: Dictionary, most: int) -> Vector2:
	return box.position + Vector2(0, line.row * _slot(lane, box, most))

func paint(canvas: CanvasItem, lay: Dictionary, line: Dictionary, _lane, stage, top: Vector2, look: Dictionary) -> void:
	var px: int = lay.px
	if look.alpha < 0.03:
		return
	# Solid colors only, so a line that waits is nearer to the color of its bar.
	var base: Color = look.bar.lerp(look.base, look.alpha)
	var drop := maxi(1, px / 15)
	var id := canvas.get_canvas_item()
	var edges := []
	for r in lay.tracks.size():
		edges.append(roundf(edge(lay.tracks[r], stage.bar)))
	for n in lay.places.size():
		var place: Dictionary = lay.places[n]
		if edges[place.row] < place.x + place.w:
			_print(id, place, px, top + Vector2(drop, drop), look.shade)
	for r in lay.tracks.size():
		_select(canvas, lay, line, stage, r, edges[r], top, look)
	for n in lay.places.size():
		_word(id, lay, lay.places[n], px, edges[lay.places[n].row], stage.bar >= line.words[n].from, top, base, look)
	_marks(canvas, lay, line, stage, edges, top, base, look)

func _print(id: RID, place: Dictionary, px: int, top: Vector2, color: Color) -> void:
	font.draw_string(id, top + Vector2(place.x, place.row * px + roundf(FOOT * px)), place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, color)

## The block behind what has been sung. It gives a kick with every new word, and a word that hit wears
## the dots that ran around a selection.
func _select(canvas: CanvasItem, lay: Dictionary, line: Dictionary, stage, r: int, now: float, top: Vector2, look: Dictionary) -> void:
	var px: int = lay.px
	var y := top.y + r * px
	var from := INF
	var to := 0.0
	for n in lay.places.size():
		var place: Dictionary = lay.places[n]
		if place.row == r and stage.bar >= line.words[n].from:
			from = minf(from, place.x - 1)
			to = place.x + place.w + place.tail + 1
			var since: float = (stage.bar - line.words[n].from) / stage.tempo
			var kick := roundf(px * 0.16 * exp(-since * 9.0))
			if kick > 0:
				Ink.fill(canvas, top.x + place.x - 1, y - kick, minf(now, to) - place.x + 1 + kick, px + 2 * kick, look.block)
	if from == INF:
		return
	Ink.fill(canvas, top.x + from, y, minf(now, to) - from + 1, px, look.block)
	for n in lay.places.size():
		var place: Dictionary = lay.places[n]
		if place.row == r and look.hit.call(line.words[n].id) and now >= place.x + place.w:
			for x in range(posmod(int(stage.clock * 12), 4), int(place.w) + 1, 4):
				Ink.fill(canvas, top.x + place.x + x, y, 2, 1, look.ink)
				Ink.fill(canvas, top.x + place.x + place.w - x, y + px - 1, 2, 1, look.ink)

func _word(id: RID, lay: Dictionary, place: Dictionary, px: int, now: float, begun: bool, top: Vector2, base: Color, look: Dictionary) -> void:
	if not begun or now <= place.x:
		return _print(id, place, px, top, base)
	if now >= place.x + place.w:
		return _print(id, place, px, top, look.ink)
	for k in place.text.length():
		var pos := top + Vector2(place.x + place.chars[k], place.row * px + roundf(FOOT * px))
		if place.x + place.chars[k] < now and place.x + place.chars[k + 1] > now:
			_split(id, pos, place.text.unicode_at(k), px, top.x + now + 1, look.ink, base)
		else:
			font.draw_string(id, pos, place.text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, px, look.ink if place.x + place.chars[k] < now else base)

## The beats of the count and the tails of long notes, in dots and dashes, and the mouse's text pointer.
func _marks(canvas: CanvasItem, lay: Dictionary, line: Dictionary, stage, edges: Array, top: Vector2, base: Color, look: Dictionary) -> void:
	var px: int = lay.px
	for n in lay.places.size():
		var place: Dictionary = lay.places[n]
		var x: float = place.x + place.w + roundf(0.16 * px)
		while x < place.x + place.w + place.tail - 0.2 * px:
			Ink.fill(canvas, top.x + x, top.y + place.row * px + roundf(0.52 * px), roundf(0.2 * px), maxi(2, px / 9), look.ink if x < edges[place.row] and stage.bar > line.words[n].from else base)
			x += roundf(0.34 * px)
	for r in lay.tracks.size():
		var track: Dictionary = lay.tracks[r]
		var y: float = top.y + r * px
		for dot in track.dots:
			var since: float = (stage.bar - dot.time) / stage.tempo
			# A hollow bullet, and a full one once its beat has come.
			var half := roundf(px * (0.11 + (0.12 * exp(-since * 9.0) + 0.03 if since >= 0 else 0.0)))
			var at := Vector2(top.x + dot.x + roundf(0.12 * px) - half, y + roundf(0.52 * px) - half)
			var rim := maxi(1, px / 16)
			Ink.fill(canvas, at.x, at.y, 2 * half + 1, 2 * half + 1, look.base if since >= 0 else base)
			if since < 0:
				Ink.fill(canvas, at.x + rim, at.y + rim, 2 * (half - rim) + 1, 2 * (half - rim) + 1, look.bar)
		if stage.bar > track.time[0] and stage.bar < track.time[-1]:
			var x: float = top.x + edges[r]
			var size := maxi(2, px / 8)
			for up: float in [y - 1, y + px]:
				Ink.fill(canvas, x - size, up, 2 * size + 1, maxi(1, px / 14), look.base)
