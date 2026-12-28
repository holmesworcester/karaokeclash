extends "res://core/lyrics.gd"
## Lyrics as the title of a post: set from the left like a link, and marked as they are sung.

const Arrow := preload("res://themes/singit/arrow.gd")
const LINE := 1.19   ## The site's own distance from line to line.

static var _cloud: Texture2D
var _wide := {}
var _best := {}      ## Lane -> [what it was measured for, the size].

func _init(face: Font) -> void:
	super(face)
	lead = LINE
	gap = 0.05

## A line that is too long for one row takes two of the same size, as a link does, if its place is high enough.
## Every row starts at the same edge.
func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var key := [line.id, line.words.size(), line.words[-1].to, line.beats.size(), Vector2i(box), most]
	if not _wide.has(key):
		if _wide.size() > 200:
			_wide.clear()
		_wide[key] = _widest(_wrap(_texts(line, caps), _room(line), INF, most))
	var room := box
	if _wide[key] > box.x and 2 * most * lead <= box.y + 1:
		room.x = minf(box.x, 0.71 * _wide[key])   # Less than this, and the core prefers one small row.
	var lay := super(line, room, most, caps)
	if room.x < box.x and lay.px < most * 0.9:
		lay = super(line, box, most, caps)
	if lay.has("left"):
		return lay
	lay.left = true
	for r in lay.rows:
		var mine: Array = lay.places.filter(func(it): return it.row == r)
		var end: float = mine[-1].x + mine[-1].w + mine[-1].tail
		var inset: float = 0.3 * lay.px if r > 0 else 0.0 if line.beats else 0.12 * lay.px
		var push: float = end - lay.width / 2 - inset
		for it in mine:
			it.x += push
		for k in lay.tracks[r].x.size():
			lay.tracks[r].x[k] += push
		for dot in lay.tracks[r].dots:
			dot.x += push
	return lay

## Two rows of larger type, or one row of smaller type: whichever is larger, for the whole page.
func _even(lane, box: Rect2, most: int, caps: bool) -> int:
	var key := [lane.pages, lane.lines.size(), Vector2i(box.size), most]
	var known: Array = _best.get(lane.index, [])
	if known and known[0] == key:
		return known[1]
	var sizes: Array = lane.lines.map(func(line): return most * minf(1.0, box.size.x / maxf(1.0, _widest(_wrap(_texts(line, caps), _room(line), INF, most)))))
	sizes.sort()
	var one: float = sizes[sizes.size() / 8] if sizes else float(most)
	var two := minf(most, _slot(lane, box, most) / (2 * lead + 0.2))
	var px := int(two) if two > one * 1.1 else int(clampf(one * 0.99, most * 0.62, most))
	_best[lane.index] = [key, px]
	return px

## The lines close up in the middle, as one long title does.
func top_of(line: Dictionary, lane, box: Rect2, lay: Dictionary, most: int) -> Vector2:
	var slot := _slot(lane, box, most)
	var down: float = 1.0 - float(line.row) / (lane.rows - 1) if lane.rows > 1 else 0.5
	var y: float = box.get_center().y + (line.row - lane.rows / 2.0) * slot + (slot - lay.height) * down
	return Vector2(box.position.x + lay.width / 2, y)

## The page's own color under the lines, soft at the edges, so that nothing behind them disturbs a reader.
## It runs to the right edge of its window.
static func calm(canvas: CanvasItem, box: Rect2, soft: float, tone: Color) -> void:
	var x := box.position.x
	for row in [[0.0, soft, 0.0, 14.0], [soft, box.size.y - 2 * soft, 14.0, 36.0], [box.size.y - soft, soft, 50.0, 14.0]]:
		var y: float = box.position.y + row[0]
		canvas.draw_texture_rect_region(_soft(), Rect2(x, y, soft, row[1]), Rect2(0, row[2], 14, row[3]), tone)
		canvas.draw_texture_rect_region(_soft(), Rect2(x + soft, y, box.size.x - soft, row[1]), Rect2(20, row[2], 20, row[3]), tone)

static func _soft() -> Texture2D:
	if not _cloud:
		var img := Image.create_empty(64, 64, false, Image.FORMAT_RGBA8)
		for y in 64:
			for x in 64:
				img.set_pixel(x, y, Color(1, 1, 1, smoothstep(0, 14, minf(x, 63 - x)) * smoothstep(0, 14, minf(y, 63 - y))))
		_cloud = ImageTexture.create_from_image(img)
	return _cloud

func paint(canvas: CanvasItem, set_: Dictionary, line: Dictionary, lane, stage, top: Vector2, look: Dictionary) -> void:
	_mark(canvas, set_, line, lane, stage, top, look)
	super(canvas, set_, line, lane, stage, top, look)

## What has been sung is marked, as if somebody drags a mouse along it.
func _mark(canvas: CanvasItem, set_: Dictionary, line: Dictionary, lane, stage, top: Vector2, look: Dictionary) -> void:
	var px: float = set_.px
	var alpha: float = look.get("alpha", 1.0)
	for n in set_.places.size():
		var place: Dictionary = set_.places[n]
		var first: bool = n == 0 or set_.places[n - 1].row != place.row
		if not first:
			continue
		var now := edge(set_.tracks[place.row], stage.bar)
		if now <= place.x or stage.bar < line.words[n].from:
			continue
		var y: float = top.y + place.row * px * lead
		var from: float = top.x + place.x - 0.07 * px
		canvas.draw_rect(Rect2(from, y, top.x + now - from + 0.02 * px, px * lead), fade(look.plate, alpha))
	for n in set_.places.size():
		var mark: Dictionary = lane.marks.get(line.words[n].id, {})
		if not mark:
			continue
		var glow: float = 0.45 * exp(-(stage.clock - mark.at) * 5.0)
		if glow > 0.02:
			var place: Dictionary = set_.places[n]
			var wide: float = clampf(edge(set_.tracks[place.row], stage.bar) - place.x, 0, place.w)
			canvas.draw_rect(Rect2(top.x + place.x, top.y + place.row * px * lead, wide, px * lead), Color(1, 1, 1, glow * alpha))

## Beats without a word are little votes. The light is the edge of what has been marked.
func _guide(canvas: CanvasItem, set_: Dictionary, line: Dictionary, stage, top: Vector2, look: Dictionary) -> void:
	var px: float = set_.px
	var alpha: float = look.get("alpha", 1.0)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
	for r in set_.tracks.size():
		var track: Dictionary = set_.tracks[r]
		var y: float = top.y + (r + 0.5) * px * lead
		var now := edge(track, stage.bar)
		for n in set_.places.size():
			var place: Dictionary = set_.places[n]
			if place.row != r or place.tail <= 0:
				continue
			var a: float = top.x + place.x + place.w + 0.14 * px
			var b: float = top.x + place.x + place.w + place.tail - 0.08 * px
			canvas.draw_line(Vector2(a, y + 0.05 * px), Vector2(b, y + 0.05 * px), fade(look.base, 0.45 * alpha), 0.09 * px)
			if now > place.x + place.w and stage.bar > line.words[n].from:
				canvas.draw_line(Vector2(a, y + 0.05 * px), Vector2(clampf(top.x + now, a, b), y + 0.05 * px), fade(look.lit, alpha), 0.09 * px)
		for dot in track.dots:
			var since: float = (stage.bar - dot.time) / stage.tempo
			var hop: float = exp(-since * 7.0) if since >= 0 else 0.0
			var at := Vector2(top.x + dot.x + 0.08 * px, y + (0.05 - 0.16 * hop) * px)
			Arrow.draw(canvas, at, 0.46 * px * (1.0 + 0.35 * hop), fade(look.dot_lit if since >= 0 else look.dot, alpha))
		if stage.bar > track.time[0] and stage.bar < track.time[-1]:
			var first: Dictionary = set_.places.filter(func(it): return it.row == r)[0]
			var x: float = top.x + (now if track.dots else maxf(now, first.x - 0.07 * px))
			canvas.draw_line(Vector2(x, y - 0.52 * px), Vector2(x, y + 0.60 * px), fade(look.caret, alpha), 0.055 * px)
			canvas.draw_circle(Vector2(x, y + 0.60 * px), 0.085 * px, fade(look.caret, alpha), true, -1.0, true)
