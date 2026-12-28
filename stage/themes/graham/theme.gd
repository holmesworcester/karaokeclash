extends "res://core/theme.gd"
## A plain old essay page with its column of odd little buttons, one window for each mic. The sentence to sing is a sentence of the
## essay, and the light on it is selected text.

const Rows := preload("res://themes/graham/rows.gd")
const Page := preload("res://themes/graham/page.gd")

const MARK := 0.54   ## The type of a footnote's number, of the words'.
const PAPER := 0.5   ## What is left of the page around them when an effect bends it.

var rows := Rows.new(face("LinkSans"))
var pages: Array[Page] = []

func _ready() -> void:
	big_face = "ShopLabel"
	handoffs = false
	rows.lead = 1.17
	var layer := CanvasLayer.new()
	layer.layer = -5
	add_child(layer)
	for i in 4:
		var it := Page.new()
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
			pages[i].sit(rects[i])

func new_song() -> void:
	for it in pages:
		it.fresh()

func on_beat(n: int) -> void:
	for i in rects:
		pages[i].beat(n)

func landed(lane: Lane, mark: Dictionary) -> void:
	pages[lane.index].landed(mark)

func word_spot(i: int, id: int) -> Vector2:
	var known = rows.spot(i, id)
	return known if known != null else target(i)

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
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.BLACK if pair.is_empty() else pair[0].darkened(0.72), lit = Page.on_block(_tone(lane, line)), rim = Color.TRANSPARENT, edge = 0.0, pop = 0.0, lift = 0.0, bare = true}
	rows.read(canvas, lane, stage, seat.box, seat.px, look, alpha)

func _tone(lane: Lane, line: Dictionary) -> Color:
	var pair: Array = lane.role_colors(line.role)
	return lane.color if pair.is_empty() else pair[1]

## What lies under the letters: the selection, the numbers of the count, and a line under each word that landed.
func _paint_under(canvas: Control, lane: Lane, line: Dictionary, seat: Dictionary, alpha: float) -> void:
	var lay := rows.lay_out(line, lane, seat.box, seat.px)
	var top := rows.top_of(line, lane, seat.box, lay, seat.px)
	var tone := _tone(lane, line)
	var px: float = lay.px
	var tall: float = px * rows.lead
	if stage.lens.bends(lane.index):   # An effect can darken the page. The words keep some of the paper around them.
		for place in lay.places:
			rows.font.draw_string_outline(canvas.get_canvas_item(), top + Vector2(place.x, rows.foot(lay, place.row)), place.text,
					HORIZONTAL_ALIGNMENT_LEFT, -1, px, int(px * PAPER), Color(Page.ground(lane.color), alpha))
	for r in lay.rows:
		var track: Dictionary = lay.tracks[r]
		var counted: bool = r == 0 and not line.beats.is_empty()
		var from: float = track.x[0] if counted else track.x[1]
		var to: float = Rows.edge(track, stage.bar)
		var foot: float = top.y + rows.foot(lay, r)
		if to > from:
			canvas.draw_rect(Rect2(top.x + from, top.y + r * tall, to - from, tall), Color(Page.block(tone), alpha))
			if to < track.x[-1] - 1:
				_paint_beam(canvas, Vector2(top.x + to, top.y + (r + 0.5) * tall), tall, alpha)
		var count: int = line.beats.size() if counted else 0
		for n in count:   # One beat of the count is one footnote.
			var x: float = from + (lay.places[0].x - 0.1 * px - from) * n / count
			rows.font.draw_string(canvas.get_canvas_item(), Vector2(top.x + x, foot), "[%d]" % (count - n), HORIZONTAL_ALIGNMENT_LEFT, -1, int(px * MARK),
					Color(Page.on_block(tone) if to > x + 0.4 * px else Page.LINK, alpha))
		for dot in track.dots.slice(count):
			var x: float = dot.x + 0.12 * px
			canvas.draw_circle(Vector2(top.x + x, foot - 0.07 * px), 0.07 * px, Color(Page.on_block(tone) if to > x else Page.LINK, alpha))
	for n in line.words.size():
		var place: Dictionary = lay.places[n]
		if lane.marks.has(line.words[n].id) and stage.bar > line.words[n].from:
			var wide := clampf(Rows.edge(lay.tracks[place.row], stage.bar) - place.x, 0.0, place.w)
			canvas.draw_rect(Rect2(top.x + place.x, top.y + rows.foot(lay, place.row) + 0.075 * px, wide, 0.07 * px), Color(Page.on_block(tone), alpha))

## The pointer over text, at the end of the selection. It lies under the letters.
func _paint_beam(canvas: Control, mid: Vector2, tall: float, alpha: float) -> void:
	var thick := maxf(1.0, 0.045 * tall)
	var high := 0.62 * tall
	for y in [-high, high]:
		for side in [-1.0, 1.0]:
			canvas.draw_line(mid + Vector2(side * thick * 0.5, y), mid + Vector2(side * 0.16 * tall, y * 1.06), Color(0, 0, 0, alpha), thick)
	canvas.draw_line(mid - Vector2(0, high), mid + Vector2(0, high), Color(0, 0, 0, alpha), thick)
