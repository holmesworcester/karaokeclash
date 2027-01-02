extends RefCounted
## Sets lines of words and paints them. Each word keeps its own place, so that it can jump.

const LEAD := 1.12   ## Of the font size, from one row to the next.
const BEAT := 0.62   ## The room that a beat without a word gets, of the font size.
const LONG := 1.75   ## A note this many beats long has a tail.

var font: Font
var gap := 0.0     ## Extra room between words, of the font size.
var lead := LEAD
var _own_lead := 0.0   ## What the theme set, while `lead` makes way for the hand.
static var said = null   ## A test sets this to a Dictionary to hear every word that is not a lyric.
var spots := {}      ## Lane -> line id -> [its layout, its top centre, the line], as last painted.
var _cache := {}
var _sizes := {}      ## Lane -> [what it was measured for, the size].

func _init(face: Font) -> void:
	font = face

func width(text: String, px: int) -> float:
	return font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x

## Rows of words that fill `box` at the largest size that fits, no larger than `most`.
##
## A row is also a ruler. A light runs along it at the song's own speed, and it is never still: over
## the dots of the count, one a beat, through each word for as long as it is sung, along the tail of a
## long note, and over the dots of a rest. So it shows when the next word comes, not only that it came.
func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var key := [line.id, line.words.size(), line.words[-1].to, line.beats.size(), Vector2i(box), most, caps]
	if _cache.has(key):
		return _cache[key]
	if _cache.size() > 200:
		_cache.clear()
	var texts := _texts(line, caps)
	var room := _room(line)
	var px := most
	var rows := []
	# One row is easiest to follow, so it wins unless the type would be much smaller, and always
	# where two would run into the next line.
	var single := _wrap(texts, room, INF, most)
	var small := int(most * minf(1.0, box.x / maxf(1.0, _widest(single))) * 0.99)
	while true:
		rows = _wrap(texts, room, box.x, px)
		if (rows.size() * px * lead <= box.y and _widest(rows) <= box.x) or px <= 14:
			break
		px = maxi(14, int(px * 0.93))
	if rows.size() > 1 and (small >= px * 0.72 or rows.size() * px * lead > box.y):
		px = small
		rows = _wrap(texts, room, box.x + 2, px)
	if rows.size() > 1:
		# The same number of rows in the narrowest column, so no row is left with one word.
		var lo := box.x * 0.4
		var hi := box.x
		for step in 8:
			var mid := (lo + hi) / 2
			var got := _wrap(texts, room, mid, px)
			if got.size() > rows.size() or _widest(got) > mid:
				lo = mid
			else:
				hi = mid
				rows = got
	var places := []
	places.resize(texts.size())
	var tracks := []
	for r in rows.size():
		var half: float = (rows[r][-1].x + rows[r][-1].w + rows[r][-1].tail) / 2
		var track := {time = PackedFloat64Array(), x = PackedFloat32Array(), dots = []}
		for it in rows[r]:
			var word: Dictionary = line.words[it.i]
			var x: float = it.x - half
			var chars := PackedFloat32Array()
			for k in texts[it.i].length() + 1:
				chars.append(width(texts[it.i].substr(0, k), px))
			places[it.i] = {row = r, x = x, w = it.w, tail = it.tail, text = texts[it.i], chars = chars}
			var last: float = track.time[-1] if track.time else -INF
			if not track.time:
				# Into the row: over the count, or a short run-up where there is no room for one.
				var early: float = 0.125
				if it.i == 0:
					early = maxf(line.from - line.beats[0], 0.05) if line.beats else clampf(line.gap, 0.02, 0.25)
				track.time.append(word.from - early)
				track.x.append(x - (it.x if it.i == 0 and line.beats else 0.3 * px))
				if it.i == 0:
					_dots(track, line.beats, word.from, x, px)
			elif word.from - last >= 0.24:
				var beats := []
				for k in range(ceili(last * 4 + 0.2), ceili(word.from * 4 - 0.3)):
					beats.append(k / 4.0)
				_dots(track, beats, word.from, x, px)
			track.time.append(maxf(word.from, track.time[-1] + 0.001))
			track.x.append(x)
			var stop: float = word.to
			if it.i + 1 < line.words.size():
				var next: Dictionary = line.words[it.i + 1]
				stop = minf(stop, next.from)
				if it != rows[r][-1]:
					# One steady run into the next word, across the space as well, without a hop.
					var far: float = rows[r][rows[r].find(it) + 1].x - it.x
					stop = minf(stop, word.from + (next.from - word.from) * (it.w + it.tail) / maxf(1.0, far))
			track.time.append(maxf(stop, track.time[-1] + 0.001))
			track.x.append(x + it.w + it.tail)
		tracks.append(track)
	var result := {px = px, places = places, rows = rows.size(), height = rows.size() * px * lead, tracks = tracks,
		width = _widest(rows), ascent = font.get_ascent(px)}
	_cache[key] = result
	return result

func _texts(line: Dictionary, caps: bool) -> Array[String]:
	var texts: Array[String] = []
	for w in line.words:
		texts.append(w.text.to_upper() if caps else w.text)
	return texts

## The room before each word and after it, of the font size. Time without words takes up space.
func _room(line: Dictionary) -> Array:
	var room := []
	for i in line.words.size():
		var w: Dictionary = line.words[i]
		var before: float = BEAT * line.beats.size() + 0.12 if i == 0 else 0.0
		if i > 0:
			var rest: float = (w.from - line.words[i - 1].to) * 4
			before = clampf(rest * BEAT, 0, 2.4) if rest >= 0.5 else 0.0
		room.append([before, clampf(((w.to - w.from) * 4 - 1.0) * 0.42, 0, 2.2) if (w.to - w.from) * 4 >= LONG else 0.0])
	return room

## Beats without a word, where the light will pass them. A word that comes just after a beat would
## touch that beat's dot, so the dots end a little before it, evenly spaced, and the light with them.
func _dots(track: Dictionary, beats: Array, from: float, x: float, px: float) -> void:
	if not beats:
		return
	var t: float = track.time[-1]
	var start: float = track.x[-1]
	var far: float = lerpf(start, x, clampf((beats[-1] - t) / maxf(0.001, from - t), 0, 1))
	far = maxf(start, minf(far, maxf(x - 0.5 * px, (start + x) / 2 - 0.12 * px)))
	for b in beats:
		track.dots.append({time = b, x = lerpf(start, far, clampf((b - t) / maxf(0.001, beats[-1] - t), 0, 1))})
	if beats[-1] > t + 0.001 and beats[-1] < from - 0.001:
		track.time.append(beats[-1])
		track.x.append(far)

## How far each letter reaches above and below the middle of its row: an "a" less than a "P" or a "g".
func ink(text: String, px: int) -> PackedVector2Array:
	var server := TextServerManager.get_primary_interface()
	var size := Vector2i(px, 0)
	var line := font.get_ascent(px) - font.get_height(px) / 2
	var reach := PackedVector2Array()
	for k in text.length():
		reach.append(Vector2(line, line))
		for rid in font.get_rids():
			var glyph := server.font_get_glyph_index(rid, px, text.unicode_at(k), 0)
			if glyph:
				var top: float = line + server.font_get_glyph_offset(rid, size, glyph).y
				reach[k] = Vector2(top, top + server.font_get_glyph_size(rid, size, glyph).y)
				break
	return reach

## Where the light is on a row.
static func edge(track: Dictionary, bar: float) -> float:
	var n: int = track.time.bsearch(bar, false)
	if n == 0:
		return track.x[0]
	if n >= track.time.size():
		return track.x[-1]
	return lerpf(track.x[n - 1], track.x[n], (bar - track.time[n - 1]) / (track.time[n] - track.time[n - 1]))

func _widest(rows: Array) -> float:
	var most := 0.0
	for row in rows:
		most = maxf(most, row[-1].x + row[-1].w + row[-1].tail)
	return most

func _wrap(texts: Array[String], room: Array, limit: float, px: int) -> Array:
	# Some of these faces have hardly any space, and a rim eats into it.
	var space := maxf(width(" ", px) + gap * px, 0.30 * px)
	var rows := [[]]
	var x := 0.0
	for i in texts.size():
		var w := width(texts[i], px)
		var tail: float = room[i][1] * px
		var before: float = room[i][0] * px + (space if i > 0 else 0.0)
		if rows[-1] and x + before + w + tail > limit:
			rows.append([])
			x = 0.0
			before = 0.3 * px
		rows[-1].append({i = i, x = x + before, w = w, tail = tail})
		x += before + w + tail
	return rows

## Draw the glyphs that a size needs before the size is seen.
func warm(px: int, rim: int) -> void:
	var server := TextServerManager.get_primary_interface()
	for rid in font.get_rids():
		server.font_render_range(rid, Vector2i(px, 0), 32, 126)
		if rim > 0:
			server.font_render_range(rid, Vector2i(px, rim), 32, 126)

## How far through a word the song is, from 0 to 1.
static func through(word: Dictionary, bar: float) -> float:
	return clampf((bar - word.from) / maxf(0.001, word.to - word.from), 0.0, 1.0)

## Paint a set line with its top centre at `top`. `look` holds: base, lit, rim (colors), edge (em),
## halo and halo_edge (a wider rim), pop (how far a word jumps), lift (em), lean (skew), gold (color for a hit word), alpha,
## flash (how white a word starts), comet (a light under the row), steady (nothing is fainter for being further off).
func paint(canvas: CanvasItem, set_: Dictionary, line: Dictionary, lane, stage, top: Vector2, look: Dictionary) -> void:
	var px: int = set_.px
	var rim := int(px * look.get("edge", 0.1))
	var alpha: float = look.get("alpha", 1.0)
	var lean: float = look.get("lean", 0.0)
	var id := canvas.get_canvas_item()
	var world: Transform2D = look.get("world", Transform2D.IDENTITY)
	var moves: Array[Transform2D] = []
	for i in line.words.size():
		var word: Dictionary = line.words[i]
		var place: Dictionary = set_.places[i]
		var since: float = (word.from - stage.bar) / -stage.tempo
		var jump := 0.0
		if since > 0:
			jump = exp(-since * 8.0)
		elif since > -0.07:
			jump = -0.25 * (1.0 + since / 0.07)  # A small crouch before the jump.
		var mark: Dictionary = lane.marks.get(word.id, {})
		var strong: float = 1.0 + 0.25 * mark.get("grade", 0)
		var scale: float = 1.0 + look.get("pop", 0.16) * jump * strong
		var center := top + Vector2(place.x + place.w / 2, (place.row + 0.5) * px * lead - look.get("lift", 0.1) * px * maxf(0, jump) * strong)
		var turn: float = look.get("tilt", 0.0) * jump * (1 if i % 2 else -1)
		moves.append(world * Transform2D(turn, Vector2(scale, scale), lean, center))
	for i in line.words.size():
		var place: Dictionary = set_.places[i]
		canvas.draw_set_transform_matrix(moves[i])
		var pos := Vector2(-place.w / 2, set_.ascent - font.get_height(px) / 2)
		if look.has("tile"):  # Whatever the word is printed on.
			look.tile.call(canvas, line.words[i], place, px, alpha)
		if look.has("halo"):  # A second, wider rim, as on a television caption.
			font.draw_string_outline(id, pos, place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, int(px * look.halo_edge), fade(look.halo, alpha))
		if look.has("shade"):
			var deep: Vector2 = look.get("drop", Vector2(0.05, 0.07)) * px
			font.draw_string_outline(id, pos + deep, place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, rim, fade(look.shade, alpha))
		if rim > 0:
			font.draw_string_outline(id, pos, place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, rim, fade(look.rim, alpha))
	if not look.get("bare", false):
		_guide(canvas, set_, line, stage, top, look)
	for i in line.words.size():
		var word: Dictionary = line.words[i]
		var place: Dictionary = set_.places[i]
		if look.has("roll"):  # A reel on its way to this word: [another text or "", how flat].
			var turn: Array = look.roll.call(i)
			if turn[1] < 1.0:
				canvas.draw_set_transform_matrix(moves[i] * Transform2D(0, Vector2(1, maxf(0.02, turn[1])), 0, Vector2.ZERO))
				var other: String = turn[0] if turn[0] else place.text
				font.draw_string(id, Vector2(-width(other, px) / 2, set_.ascent - font.get_height(px) / 2), other, HORIZONTAL_ALIGNMENT_LEFT, -1, px, fade(look.base, alpha))
				continue
		canvas.draw_set_transform_matrix(moves[i])
		var pos := Vector2(-place.w / 2, set_.ascent - font.get_height(px) / 2)
		var done: float = edge(set_.tracks[place.row], stage.bar) - place.x
		var lit: Color = look.lit
		var mark: Dictionary = lane.marks.get(word.id, {})
		if mark and look.has("gold"):
			lit = lit.lerp(look.gold, 0.35 + 0.2 * mark.grade + (0.25 if mark.tuned else 0.0))
		var since: float = (stage.bar - word.from) / stage.tempo
		if since > 0:
			lit = lit.lerp(Color.WHITE, look.get("flash", 0.8) * exp(-since * 9.0))
		if since <= 0 or done <= 0 or done >= place.w:
			font.draw_string(id, pos, place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, fade(lit if since > 0 and done > 0 else look.base, alpha))
			continue
		for k in place.text.length():
			var at: float = place.chars[k]
			if at < done and place.chars[k + 1] > done:
				_split(id, pos + Vector2(at, 0), place.text.unicode_at(k), px, pos.x + done, fade(lit, alpha), fade(look.base, alpha))
			else:
				font.draw_string(id, pos + Vector2(at, 0), place.text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, px, fade(lit if at < done else look.base, alpha))
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## One letter in two colors, cut where the light is.
func _split(id: RID, pos: Vector2, letter: int, px: int, cut: float, left: Color, right: Color) -> void:
	var server := TextServerManager.get_primary_interface()
	var size := Vector2i(px, 0)
	for rid in font.get_rids():
		var glyph := server.font_get_glyph_index(rid, px, letter, 0)
		if glyph == 0:
			continue
		var whole := Rect2(pos + server.font_get_glyph_offset(rid, size, glyph), server.font_get_glyph_size(rid, size, glyph))
		var from := server.font_get_glyph_uv_rect(rid, size, glyph)
		var part := clampf((cut - whole.position.x) / maxf(0.01, whole.size.x), 0, 1)
		var sheet := server.font_get_glyph_texture_rid(rid, size, glyph)
		if not sheet.is_valid():
			break
		for half in [[0.0, part, left], [part, 1.0, right]]:
			if half[1] > half[0]:
				RenderingServer.canvas_item_add_texture_rect_region(id,
					Rect2(whole.position + Vector2(whole.size.x * half[0], 0), Vector2(whole.size.x * (half[1] - half[0]), whole.size.y)), sheet,
					Rect2(from.position + Vector2(from.size.x * half[0], 0), Vector2(from.size.x * (half[1] - half[0]), from.size.y)), half[2])
		return

## The dots, the tails of long notes, and the light itself.
func _guide(canvas: CanvasItem, set_: Dictionary, line: Dictionary, stage, top: Vector2, look: Dictionary) -> void:
	var px: float = set_.px
	var alpha: float = look.get("alpha", 1.0)
	var world: Transform2D = look.get("world", Transform2D.IDENTITY)
	var rest: Color = look.get("dot", look.base)
	var lit: Color = look.get("dot_lit", look.lit)
	var dark: Color = look.get("dot_rim", look.rim)
	var faint: bool = not look.get("steady", false)
	for r in set_.tracks.size():
		var track: Dictionary = set_.tracks[r]
		var y: float = top.y + (r + 0.5) * px * lead + 0.03 * px
		var now := edge(track, stage.bar)
		canvas.draw_set_transform_matrix(world)
		for n in set_.places.size():
			var place: Dictionary = set_.places[n]
			if place.row != r or place.tail <= 0:
				continue
			var a: float = place.x + place.w + 0.14 * px
			var b: float = place.x + place.w + place.tail - 0.06 * px
			canvas.draw_line(Vector2(top.x + a - 0.05 * px, y), Vector2(top.x + b + 0.05 * px, y), fade(dark, alpha), 0.26 * px)
			canvas.draw_line(Vector2(top.x + a, y), Vector2(top.x + b, y), fade(rest, alpha * (0.55 if faint else 1.0)), 0.14 * px)
			if now > a and stage.bar > line.words[n].from:
				canvas.draw_line(Vector2(top.x + a, y), Vector2(top.x + minf(now, b), y), fade(lit, alpha), 0.14 * px)
		for dot in track.dots:
			var since: float = (stage.bar - dot.time) / stage.tempo
			var grow := 1.0 + (0.9 * exp(-since * 9) if since >= 0 else 0.0)
			var at := Vector2(top.x + dot.x + 0.12 * px, y)
			canvas.draw_circle(at, 0.185 * px * grow, fade(dark, alpha))
			canvas.draw_circle(at, 0.125 * px * grow, fade(lit.lerp(Color.WHITE, 0.7 * exp(-maxf(0, since) * 9)) if since >= 0 else rest, alpha * (0.8 if since < 0 and faint else 1.0)))
		if stage.bar > track.time[0] and stage.bar < track.time[-1] and look.get("comet", true):
			# A comet under the row, so the eye has one thing to follow from the count to the last word.
			var low: float = y + 0.56 * px
			var long := 0.95 * px
			var head := Vector2(top.x + now, low)
			var thin := 0.045 * px
			canvas.draw_polygon(PackedVector2Array([head + Vector2(-long, 0), head + Vector2(0, -thin * 1.6), head + Vector2(0, thin * 1.6)]),
				PackedColorArray([fade(lit, 0), fade(lit, alpha), fade(lit, alpha)]))
			canvas.draw_circle(head, 0.115 * px, fade(dark, alpha))
			canvas.draw_circle(head, 0.08 * px, fade(Color.WHITE, alpha))
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## In two columns most lines wrap, and the hand can only follow them if it fits between the rows.
func _make_way(hand: bool) -> void:
	if _own_lead == 0:
		_own_lead = lead
	var want := maxf(_own_lead, 1.85) if hand else _own_lead
	if want != lead:
		lead = want
		_cache.clear()

## Every line this window has up, each in its own row of `box`. `look` is a Callable(line) that
## answers with a look for `paint`. A line appears, waits, is sung and leaves without moving.
func read(canvas: CanvasItem, lane, stage, box: Rect2, most: int, look: Callable, alpha := 1.0, caps := false) -> void:
	# A full-height column has room for bigger type and a second line. fit() still bounds both.
	if stage.cast.size() == 2:
		most = roundi(most * 1.25)
	_make_way(stage.cast.size() == 2 and stage.pointer.on)
	var seen := {}
	for line in lane.shown:
		var lay := lay_out(line, lane, box, most, caps)
		var wear: Dictionary = look.call(line)
		wear.alpha = alpha * wear.get("alpha", 1.0) * presence(line, lane, stage, wear.get("steady", false))
		wear.comet = wear.get("comet", true) and not stage.pointer.follows(lane, line)   # One thing to follow is enough.
		var top := top_of(line, lane, box, lay, most)
		paint(canvas, lay, line, lane, stage, top, wear)
		var shadow_text: String = line.get("shadow", "")
		if shadow_text != "":
			_paint_shadow(canvas, shadow_text, lay, line, stage, top, box, wear)
		seen[line.id] = [lay, top, line]
		tell(canvas, lane, stage, line, lay, top, wear.alpha)
	spots[lane.index] = seen

## Draw a grouped secondary-language shadow line directly below its primary line,
## matching the theme's horizontal alignment, thick rim and horizontal wipe.
func _paint_shadow(canvas: CanvasItem, text: String, set_: Dictionary, line: Dictionary, stage, top: Vector2, box: Rect2, look: Dictionary) -> void:
	var px := clampi(int(set_.px * 0.62), 14, 38)
	var w := width(text, px)
	while px > 12 and w > box.size.x * 0.96:
		px = maxi(12, int(px * 0.92))
		w = width(text, px)
	var alpha: float = look.get("alpha", 1.0) * 0.96
	var world: Transform2D = look.get("world", Transform2D.IDENTITY)
	var id := canvas.get_canvas_item()
	var left_x: float = top.x - w / 2.0
	if top.x < box.get_center().x - 1.0:
		left_x = top.x - float(set_.width) / 2.0
	elif top.x > box.get_center().x + 1.0:
		left_x = top.x + float(set_.width) / 2.0 - w
	left_x = clampf(left_x, box.position.x, maxf(box.position.x, box.end.x - w))
	var pos := Vector2(left_x, top.y + float(set_.height) + font.get_ascent(px) + maxf(2.0, float(set_.px) * 0.06))
	var frac := clampf((stage.bar - line.from) / maxf(0.001, line.to - line.from), 0.0, 1.0)
	var rim := maxi(2, int(px * look.get("edge", 0.22)))
	canvas.draw_set_transform_matrix(world)
	font.draw_string_outline(id, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, rim, fade(look.rim, alpha))
	if frac <= 0.0 or frac >= 1.0:
		font.draw_string(id, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, fade(look.lit if frac >= 1.0 else look.base, alpha))
	else:
		var cut := pos.x + w * frac
		for k in text.length():
			var x := width(text.substr(0, k), px)
			var nx := width(text.substr(0, k + 1), px)
			if pos.x + x < cut and pos.x + nx > cut:
				_split(id, pos + Vector2(x, 0), text.unicode_at(k), px, cut, fade(look.lit, alpha), fade(look.base, alpha))
			else:
				font.draw_string(id, pos + Vector2(x, 0), text[k], HORIZONTAL_ALIGNMENT_LEFT, -1, px, fade(look.lit if pos.x + x < cut else look.base, alpha))
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## A line was just painted. The hand goes there, and a test writes it down.
func tell(canvas: Node, lane, stage, line: Dictionary, lay: Dictionary, top: Vector2, alpha: float) -> void:
	if stage.pointer.on:
		if not lay.has("ink"):
			lay.ink = lay.places.map(func(place): return ink(place.text, lay.px))
		stage.pointer.saw(canvas, lane, line, lay, top, alpha)
	if stage.witness:
		stage.witness.saw(canvas, lane, line, lay, top, alpha)

func lay_out(line: Dictionary, lane, box: Rect2, most: int, caps := false) -> Dictionary:
	var h := _slot(lane, box, most) * (0.62 if line.get("shadow", "") != "" else 1.0)
	return fit(line, Vector2(box.size.x, h), _even(lane, box, most, caps), caps)

## One size for every line of a page, so that nothing grows or shrinks between lines. A few very
## long ones may still be smaller.
func _even(lane, box: Rect2, most: int, caps: bool) -> int:
	var key := [lane.pages, Vector2i(box.size), most, caps]
	var known: Array = _sizes.get(lane.index, [])
	if known and known[0] == key:
		return known[1]
	var sizes := []
	for line in lane.lines:
		sizes.append(most * minf(1.0, box.size.x / maxf(1.0, _widest(_wrap(_texts(line, caps), _room(line), INF, most)))))
	sizes.sort()
	var px := clampi(int(sizes[sizes.size() / 8] * 0.99) if sizes else most, int(most * 0.76), most)
	_sizes[lane.index] = [key, px]
	return px

func _slot(lane, box: Rect2, most: int) -> float:
	return minf(box.size.y / lane.rows, most * lead * 2.2)

func top_of(line: Dictionary, lane, box: Rect2, lay: Dictionary, most: int) -> Vector2:
	var slot := _slot(lane, box, most)
	var lift: float = float(lay.px) * 0.30 if line.get("shadow", "") != "" else 0.0
	return Vector2(box.get_center().x, box.get_center().y + (line.row - lane.rows / 2.0 + 0.5) * slot - float(lay.height) / 2.0 - lift)

## How much of a line to show.
static func presence(line: Dictionary, lane, stage, steady := false) -> float:
	var come := clampf((stage.bar - line.at) / stage.tempo / 0.2, 0, 1) if stage.rate > 0 else 1.0
	var go := clampf((line.until - stage.bar) / 0.06, 0, 1)
	if steady:
		return come * go
	var near := clampf(1.0 - (line.from - stage.bar - 0.25) * 3, 0, 1)
	# Bright now, then the next one, then the one after: the order needs no reading.
	var turn: int = lane.shown.find(line) - (0 if lane.shown[0].id == lane.line.get("id") else 1)
	return come * go * lerpf(0.84 if turn <= 1 else 0.68, 1.0, 1.0 if turn <= 0 else near)

## Where a word is, or null.
func spot(i: int, id: int):
	for seen in spots.get(i, {}).values():
		for n in seen[2].words.size():
			if seen[2].words[n].id == id:
				var place: Dictionary = seen[0].places[n]
				return seen[1] + Vector2(place.x + place.w / 2, (place.row + 0.5) * seen[0].px * lead)
	return null

static func fade(c: Color, alpha: float) -> Color:
	return Color(c.r, c.g, c.b, c.a * alpha)

## One piece of text, centred.
func say(canvas: CanvasItem, text: String, at: Vector2, px: int, fill: Color, rim := Color.TRANSPARENT, edge := 0, move := Vector2.ONE, turn := 0.0, lean := 0.0) -> void:
	if said != null:
		said[text] = true
	var id := canvas.get_canvas_item()
	canvas.draw_set_transform_matrix(Transform2D(turn, move, lean, at))
	var pos := Vector2(-width(text, px) / 2, (font.get_ascent(px) - font.get_descent(px)) / 2)
	if edge > 0:
		font.draw_string_outline(id, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, edge, rim)
	font.draw_string(id, pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, fill)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
