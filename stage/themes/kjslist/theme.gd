extends "res://core/theme.gd"
## Free classifieds for singers, one window for each mic. The line to sing is the title of a posting, a plain blue link.
## The light on it is selected text, and the asking price goes up.

const Rows := preload("res://themes/kjslist/rows.gd")
const Window_ := preload("res://themes/kjslist/window.gd")
const Sheet := preload("res://themes/kjslist/sheet.gd")
const Paint := preload("res://themes/graham/page.gd")   ## How selected text looks in each mic's color.

const COUNT := 0.54   ## The type of the prices that count in, of the titles'.
const PAPER := 0.5    ## What is left of the page around the letters when an effect bends it.
const LINE := 0.05    ## How thick the line under a link is, of the type size, and
const LOW := 0.11     ## how far under the letters' foot.

var rows := Rows.new(face("LiberationSerif"))
var pages: Array[Window_] = []

func _ready() -> void:
	big_face = "LiberationSerifBold"
	handoffs = false
	var layer := CanvasLayer.new()
	layer.layer = -5
	add_child(layer)
	for i in 4:
		var it := Window_.new()
		it.stage = stage
		it.rows = rows
		it.lane = stage.lanes[i]
		it.visible = false
		layer.add_child(it)
		pages.append(it)
	words_on_top()

func arranged() -> void:
	for i in 4:
		pages[i].visible = rects.has(i)
		if rects.has(i):
			pages[i].seat = rows.plan(stage.lanes[i], rects[i])
			pages[i].sit(rects[i])

func new_song() -> void:
	for it in pages:
		it.fresh()

func on_beat(_n: int) -> void:
	for i in rects:
		pages[i].beat()

func landed(lane: Lane, mark: Dictionary) -> void:
	pages[lane.index].landed(mark)

func word_spot(i: int, id: int) -> Vector2:
	var known = rows.spot(i, id)
	return known if known != null else target(i)

func pointer_spot(i: int):
	return pages[i].aim()

func tick(delta: float) -> void:
	var card := title_card()
	for i in rects:
		pages[i].step(delta, rows.plan(stage.lanes[i], rects[i]), card)

# The words.

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane: Lane = stage.lanes[i]
	var seat: Dictionary = pages[i].seat
	for line in lane.shown:
		_paint_under(canvas, lane, line, seat, alpha * Rows.presence(line, lane, stage))
	var look := func(line: Dictionary) -> Dictionary:
		return {base = _link(lane, line), lit = Paint.on_block(_tone(lane, line)), rim = Color.TRANSPARENT, edge = 0.0, pop = 0.0, lift = 0.0, bare = true}
	rows.read(canvas, lane, stage, seat.box, seat.px, look, alpha)

func _tone(lane: Lane, line: Dictionary) -> Color:
	var pair: Array = lane.role_colors(line.role)
	return lane.color if pair.is_empty() else pair[1]

## Links are blue. Only where singers share a window each has a dark shade of their own.
func _link(lane: Lane, line: Dictionary) -> Color:
	var pair: Array = lane.role_colors(line.role)
	return Sheet.LINK if pair.is_empty() else pair[0].darkened(0.65)

## What lies under the letters: the selection, the prices of the count, and the line under the link.
func _paint_under(canvas: Control, lane: Lane, line: Dictionary, seat: Dictionary, alpha: float) -> void:
	var lay := rows.lay_out(line, lane, seat.box, seat.px)
	var top := rows.top_of(line, lane, seat.box, lay, seat.px)
	var tone := _tone(lane, line)
	var lit := Color(Paint.on_block(tone), alpha)
	var px: float = lay.px
	var tall: float = px * rows.lead
	if stage.lens.bends(lane.index):   # An effect can darken the page. The words keep some of the paper around them.
		for place in lay.places:
			rows.font.draw_string_outline(canvas.get_canvas_item(), top + Vector2(place.x, rows.foot(lay, place.row)), place.text,
					HORIZONTAL_ALIGNMENT_LEFT, -1, lay.px, int(px * PAPER), Color(Sheet.tones(lane.color).ground, alpha))
	for r in lay.rows:
		var track: Dictionary = lay.tracks[r]
		var count: int = line.beats.size() if r == 0 else 0
		var from: float = track.x[0] if count else track.x[1]
		var to: float = Rows.edge(track, stage.bar)
		var foot: float = top.y + rows.foot(lay, r)
		if to > from:
			canvas.draw_rect(Rect2(top.x + from, top.y + r * tall, to - from, tall), Color(Paint.block(tone), alpha))
		for n in count:   # Going down: $4, $3, $2, $1.
			var x: float = from + (lay.places[0].x - 0.1 * px - from) * n / count
			rows.font.draw_string(canvas.get_canvas_item(), Vector2(top.x + x, foot), "$%d" % (count - n), HORIZONTAL_ALIGNMENT_LEFT, -1, int(px * COUNT),
					lit if to > x + 0.35 * px else Color(0, 0, 0, alpha))
		for dot in track.dots.slice(count):   # A rest inside a line.
			var x: float = dot.x + 0.12 * px
			canvas.draw_rect(Rect2(top.x + x - 0.1 * px, foot - 0.25 * px, 0.2 * px, 0.06 * px), lit if to > x else Color(0, 0, 0, alpha))
	for n in line.words.size():
		_underline(canvas, lane, line, lay, n, top, lit, Color(_link(lane, line), alpha))

## The line under one word and the space after it. It is thicker under a word that landed.
func _underline(canvas: Control, lane: Lane, line: Dictionary, lay: Dictionary, n: int, top: Vector2, lit: Color, link: Color) -> void:
	var place: Dictionary = lay.places[n]
	var px: float = lay.px
	var end: float = place.x + place.w
	if n + 1 < lay.places.size() and lay.places[n + 1].row == place.row and lay.places[n + 1].x - end < 0.5 * px:
		end = lay.places[n + 1].x
	var cut := clampf(Rows.edge(lay.tracks[place.row], stage.bar), place.x, end)
	var y: float = top.y + rows.foot(lay, place.row) + LOW * px
	var hit: bool = lane.marks.has(line.words[n].id) and stage.bar > line.words[n].from
	if cut > place.x:
		canvas.draw_rect(Rect2(top.x + place.x, y, cut - place.x, LINE * px * (2.0 if hit else 1.0)), lit)
	if cut < end:
		canvas.draw_rect(Rect2(top.x + cut, y, end - cut, LINE * px), link)
