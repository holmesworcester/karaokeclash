extends "res://core/lyrics.gd"
## Words as a karaoke disc draws them: square lamps for the beats, a row of blocks for a long note,
## and a small square that hops along under the word.

var _ink := {}      ## [size, letter] -> where its ink starts, and how far it is to the next letter.

## Between two letters there is always the same number of points. A typeface rounds each letter's own
## margins to whole points, and at this size that shows.
func _letter(letter: String, px: int) -> Vector2:
	var key := [px, letter]
	if _ink.has(key):
		return _ink[key]
	var between := maxi(2, roundi(px * 0.12))
	var it := Vector2(0, ceilf(font.get_string_size(letter, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x))
	if letter == " ":
		it.y = ceilf(px * 0.28)
	else:
		var server := TextServerManager.get_primary_interface()
		for rid in font.get_rids():
			var glyph := server.font_get_glyph_index(rid, px, letter.unicode_at(0), 0)
			if glyph:
				var size := Vector2i(px, 0)
				server.font_render_glyph(rid, size, glyph)
				it = Vector2(roundf(server.font_get_glyph_offset(rid, size, glyph).x) + 1, roundf(server.font_get_glyph_size(rid, size, glyph).x) - 2 + between)
				break
	_ink[key] = it
	return it

func width(text: String, px: int) -> float:
	var sum := 0.0
	for letter in text:
		sum += _letter(letter, px).y
	return sum

var _fitting := false
var _set_at := {}

## Two rows of large type, never one of small type: across a room size is what counts.
func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var key := [line.id, line.words.size(), line.words[-1].to, line.beats.size(), Vector2i(box), most, caps]
	if _set_at.has(key):
		return _set_at[key]
	if _set_at.size() > 200:
		_set_at.clear()
	var texts := _texts(line, caps)
	var room := _room(line)
	var px := most
	while px > 8:
		var rows := _wrap(texts, room, box.x, px)
		if rows.size() * px * lead <= box.y and _widest(rows) <= box.x:
			break
		px -= 1
	_fitting = px > 8
	_set_at[key] = super(line, box, px, caps)
	_fitting = false
	return _set_at[key]

func _wrap(texts: Array[String], room: Array, limit: float, px: int) -> Array:
	var rows := super(texts, room, limit, px)
	if _fitting and limit == INF:
		rows[-1][-1].x += 10000.0
	return rows

func _even(lane, box: Rect2, most: int, caps: bool) -> int:
	return most if box.size.x < 260 else super(lane, box, most, caps)

## Letters one by one from `at`, the left end of their foot. With a rim it paints only the rim.
func _ink_in(canvas: CanvasItem, text: String, at: Vector2, px: int, tint: Color, rim := 0) -> void:
	var id := canvas.get_canvas_item()
	for letter in text:
		var it := _letter(letter, px)
		if letter != " ":
			var pen := at - Vector2(it.x, 0)
			if rim:
				font.draw_char_outline(id, pen, letter.unicode_at(0), px, rim, tint)
			else:
				font.draw_char(id, pen, letter.unicode_at(0), px, tint)
		at.x += it.y

func say(canvas: CanvasItem, text: String, at: Vector2, px: int, fill: Color, rim := Color.TRANSPARENT, edge_ := 0, _move := Vector2.ONE, _turn := 0.0, _lean := 0.0) -> void:
	if said != null:
		said[text] = true
	var pos := (at + Vector2(-width(text, px) / 2, (font.get_ascent(px) - font.get_descent(px)) / 2)).round()
	if edge_ > 0:
		_ink_in(canvas, text, pos, px, rim, edge_)
	_ink_in(canvas, text, pos, px, fill)

## A disc has no glass: a line is there or it is not. And no word moves, it only changes color.
func paint(canvas: CanvasItem, set_: Dictionary, line: Dictionary, _lane, stage, top: Vector2, look: Dictionary) -> void:
	if look.alpha < 0.5:
		return
	look.alpha = 1.0
	var px: int = set_.px
	var spots_ := []
	for place in set_.places:
		spots_.append(Vector2(top.x + place.x, top.y + (place.row + 0.5) * px * lead - font.get_height(px) / 2 + set_.ascent).round())
	for i in spots_.size():
		_ink_in(canvas, set_.places[i].text, spots_[i] + (look.drop * px).round(), px, look.shade, int(px * look.edge))
	for i in spots_.size():
		_ink_in(canvas, set_.places[i].text, spots_[i], px, look.rim, int(px * look.edge))
	_guide(canvas, set_, line, stage, top, look)
	for i in spots_.size():
		var place: Dictionary = set_.places[i]
		var since: float = (stage.bar - line.words[i].from) / stage.tempo
		var done: float = edge(set_.tracks[place.row], stage.bar) - place.x if since > 0 else 0.0
		var lit: Color = look.lit.lerp(Color.WHITE, 0.8 * exp(-maxf(0, since) * 9.0))
		for k in place.text.length():
			var at: Vector2 = spots_[i] + Vector2(place.chars[k], 0)
			if place.chars[k] < done and place.chars[k + 1] > done:
				_split(canvas.get_canvas_item(), at - Vector2(_letter(place.text[k], px).x, 0), place.text.unicode_at(k), px, spots_[i].x + roundf(done), lit, look.base)
			else:
				_ink_in(canvas, place.text[k], at, px, lit if place.chars[k] < done else look.base)

func _guide(canvas: CanvasItem, set_: Dictionary, line: Dictionary, stage, top: Vector2, look: Dictionary) -> void:
	var px: float = set_.px
	var alpha: float = look.get("alpha", 1.0)
	for r in set_.tracks.size():
		var track: Dictionary = set_.tracks[r]
		var y := roundf(top.y + (r + 0.5) * px * lead)
		var now := edge(track, stage.bar)
		for n in set_.places.size():
			var place: Dictionary = set_.places[n]
			if place.row != r or place.tail <= 0:
				continue
			var from: float = place.x + place.w + 0.14 * px
			var many := maxi(1, int((place.tail - 0.2 * px) / 4))
			for k in many:
				var on: bool = now > from + k * 4 + 2 and stage.bar > line.words[n].from
				_lamp(canvas, Vector2(roundf(top.x + from) + k * 4, y - 1), 3, look.lit if on else look.base, look.rim, alpha)
		for dot in track.dots:
			var since: float = (stage.bar - dot.time) / stage.tempo
			var tone: Color = look.lit.lerp(Color.WHITE, 0.7 * exp(-since * 9)) if since >= 0 else look.base
			var size := maxf(4, roundf(0.34 * px)) + (2 if since >= 0 and since < 0.1 else 0)
			_lamp(canvas, Vector2(roundf(top.x + dot.x - 0.02 * px - size / 2), y - roundf(size / 2)), size, tone, look.rim, alpha)
		if stage.bar > track.time[0] and stage.bar < track.time[-1]:
			var hop := absf(sin(PI * stage.beat))
			_lamp(canvas, Vector2(roundf(top.x + now) - 1, roundf(y + 0.56 * px - hop)), 3, Color.WHITE, look.rim, alpha)

func _lamp(canvas: CanvasItem, at: Vector2, size: float, tone: Color, rim: Color, alpha: float) -> void:
	canvas.draw_rect(Rect2(at - Vector2.ONE, Vector2(size + 3, size + 3)), fade(rim, alpha))
	canvas.draw_rect(Rect2(at, Vector2(size, size)), fade(tone, alpha))
