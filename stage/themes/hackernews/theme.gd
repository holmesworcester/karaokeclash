extends "res://core/theme.gd"
## The plainest news page on the web, one window for each mic, zoomed in on the first title, which is the
## line to sing. A pointer clicks the count and drags over the words. Votes climb and climb.

const Titles := preload("res://themes/hackernews/titles.gd")
const Type := preload("res://themes/hackernews/type.gd")
const Page := preload("res://themes/hackernews/window.gd")
const Mark := preload("res://themes/hackernews/mark.gd")

## The page itself, in a pale tint of the mic's color.
const PAPER := """shader_type canvas_item;
uniform vec4 rect[4]; uniform vec4 tone[4]; uniform vec4 heat; uniform vec2 px;
void fragment() {
	vec2 p = UV * px;
	vec3 page = vec3(.9647, .9647, .9373);
	for (int k = 0; k < 4; k++) {
		vec2 f = p - rect[k].xy;
		if (f.x < 0. || f.y < 0. || f.x >= rect[k].z || f.y >= rect[k].w) continue;
		page = mix(page, tone[k].rgb, .27 + .06 * heat[k]);
	}
	COLOR = vec4(page, 1.);
}"""

var titles := Titles.new(face("LinkSans"))
var type := Type.new()
var pages := []
var back: ShaderMaterial

func _ready() -> void:
	big_face = "LinkSansBold"
	handoffs = false
	back = backdrop(PAPER)
	var layer := CanvasLayer.new()
	layer.layer = 2
	add_child(layer)
	for i in 4:
		var it := _page()
		it.stage = stage
		it.type = type
		it.titles = titles
		it.lane = stage.lanes[i]
		it.visible = false
		layer.add_child(it)
		pages.append(it)
	words_on_top()

func _page() -> Control:
	return Page.new()

func arranged() -> void:
	for i in 4:
		pages[i].visible = rects.has(i)
		if rects.has(i):
			pages[i].seat = titles.plan(stage.lanes[i], rects[i])
			pages[i].sit(rects[i])

func new_song() -> void:
	for it in pages:
		it.fresh()

func on_beat(beat: int) -> void:
	for i in rects:
		pages[i].beat(beat)

func landed(lane: Lane, mark: Dictionary) -> void:
	pages[lane.index].voted(mark)

func word_spot(i: int, id: int) -> Vector2:
	var known = titles.spot(i, id)
	return known if known != null else target(i)

func tick(delta: float) -> void:
	var card := title_card()
	for i in rects:
		pages[i].step(delta, titles.plan(stage.lanes[i], rects[i]), card)
		_lead(i, delta)
	_show_page()

## How much of the mic's color the page takes on, from 0 to 1.
func warmth(lane: Lane) -> float:
	return lane.heat

func _show_page() -> void:
	var boxes := []
	var tones := []
	var heat := Vector4.ZERO
	for i in 4:
		var r: Rect2 = rects.get(i, Rect2(-9, -9, 0, 0))
		boxes.append(Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
		tones.append(stage.lanes[i].color)
		heat[i] = warmth(stage.lanes[i])
	for pair in [["rect", boxes], ["tone", tones], ["heat", heat], ["px", stage.size]]:
		back.set_shader_parameter(pair[0], pair[1])

## Where the light is on the row that is sung now, for the pointer.
func _lead(i: int, delta: float) -> void:
	var lane: Lane = stage.lanes[i]
	var page_ = pages[i]
	var seat: Dictionary = page_.seat
	var to: Vector2 = page_.idle_spot()
	var speed := 9.0
	if lane.line and lane.line in lane.shown and lane.to_go > 1.2:   # Waits by the title that is next.
		to = titles.top_of(lane.line, lane, seat.box, titles.lay_out(lane.line, lane, seat.box, seat.px), seat.px)
		to = Vector2(seat.box.position.x - 6 * seat.unit, to.y + 13 * seat.unit)
	elif lane.line and lane.line in lane.shown:
		var lay := titles.lay_out(lane.line, lane, seat.box, seat.px)
		var top := titles.top_of(lane.line, lane, seat.box, lay, seat.px)
		var row := 0
		for r in lay.rows:
			if stage.bar >= lay.tracks[r].time[0]:
				row = r
		to = top + Vector2(Titles.edge(lay.tracks[row], stage.bar), (row + 1.0) * lay.px * titles.lead - 0.16 * lay.px)
		speed = 45.0 if lane.to_go < 1.0 else 14.0
	# On its way to another title it would cross the letters, so it goes and comes back there.
	var far: bool = page_.hand.distance_to(to) > 1.6 * seat.px
	page_.sure = move_toward(page_.sure, 0.0 if far else 1.0, delta * 9.0)
	page_.hand = to if far and page_.sure == 0.0 else page_.hand if far else page_.hand.lerp(to, 1.0 - exp(-delta * speed))

# The words.

## What sung words stand on, and their own color there. Gold would turn brown before white shows on it, so it keeps black letters.
static func selected(color: Color) -> Color:
	return color.darkened(0.05) if color.get_luminance() > 0.68 else Page.deep(color, 0.24)

static func on_selected(color: Color) -> Color:
	return Color.BLACK if color.get_luminance() > 0.68 else Color.WHITE

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane: Lane = stage.lanes[i]
	var seat: Dictionary = pages[i].seat
	for line in lane.shown:
		_paint_under(canvas, lane, line, seat, alpha * Titles.presence(line, lane, stage))
	if canvas == page:
		_paint_hand(canvas, pages[i], (1.0 - stage.takeover.opened(i)) * pages[i].sure)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.BLACK if pair.is_empty() else pair[0].darkened(0.72), lit = on_selected(lane.color if pair.is_empty() else pair[1]), rim = Color.TRANSPARENT, edge = 0.0, pop = 0.0, lift = 0.0, bare = true}
	titles.read(canvas, lane, stage, seat.box, seat.px, look, alpha)

## What lies under the letters: a pale rim, the arrows of the count, and the selection that runs through them.
func _paint_under(canvas: Control, lane: Lane, line: Dictionary, seat: Dictionary, alpha: float) -> void:
	var lay := titles.lay_out(line, lane, seat.box, seat.px)
	var top := titles.top_of(line, lane, seat.box, lay, seat.px)
	var pair: Array = lane.role_colors(line.role)
	var ink := selected(lane.color if pair.is_empty() else pair[1])
	var px: float = lay.px
	var row_tall: float = px * titles.lead
	for soft in [[0.32, 0.30], [0.23, 0.45], [0.14, 0.90]]:
		for place in lay.places:
			titles.font.draw_string_outline(canvas.get_canvas_item(), top + Vector2(place.x, titles.foot(lay, place.row)), place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, lay.px, int(px * soft[0]), Color(1, 1, 1, alpha * soft[1]))
	for r in lay.rows:
		var track: Dictionary = lay.tracks[r]
		var from := INF
		var to: float = Titles.edge(track, stage.bar)
		to += 0.06 * px * smoothstep(0.3 * px, 0.0, track.x[-1] - to)
		for n in lay.places.size():
			var place: Dictionary = lay.places[n]
			if place.row != r:
				continue
			var since: float = (stage.bar - line.words[n].from) / stage.tempo
			if from == INF:
				from = place.x
				if since > 0:
					canvas.draw_rect(Rect2(top + Vector2(from - 0.06 * px, r * row_tall), Vector2(maxf(0.0, to - from) + 0.06 * px, row_tall)), Color(ink, alpha))
			if since > 0 and since < 0.5:   # The selection swells where a word begins.
				var kick := 0.09 * px * exp(-since * 9.0)
				canvas.draw_rect(Rect2(top + Vector2(place.x - 0.06 * px, r * row_tall - kick), Vector2(clampf(to - place.x, 0.0, place.w) + 0.06 * px, row_tall + 2 * kick)), Color(ink, alpha))
		for dot in track.dots:
			_paint_dot(canvas, top + Vector2(dot.x + 0.12 * px, titles.foot(lay, r) - 0.12 * px), dot.time, from, dot.x, px, lane.color, alpha)

## One beat of the count is one vote.
func _paint_dot(canvas: Control, foot: Vector2, time: float, from: float, x: float, px: float, color: Color, alpha: float) -> void:
	var since: float = (stage.bar - time) / stage.tempo
	var hit := exp(-since * 8.0) if since >= 0 else 0.0
	var s := px * 0.054 * (1.0 + 0.45 * hit)
	var tone := Page.ARROW if since < 0 else color.darkened(0.12)
	if x > from:   # Inside the selection.
		tone = Color(1, 1, 1, 0.75) if since >= 0 else Page.ARROW
	foot.y -= 0.18 * px * hit
	Mark.arrow(canvas, foot, s, Color(tone, tone.a * alpha))

func _paint_hand(canvas: Control, it: Control, alpha: float) -> void:
	if alpha <= 0:
		return
	var s: float = it.seat.px / 19.0 * (1.0 - 0.2 * it.press)
	var shape := PackedVector2Array()
	for p in [Vector2(0, 0), Vector2(0, 16), Vector2(3.8, 12.6), Vector2(6.4, 18.4), Vector2(9.2, 17.2), Vector2(6.7, 11.4), Vector2(11.5, 11.2)]:
		shape.append(it.hand + p * s)
	canvas.draw_colored_polygon(shape, Color(1, 1, 1, alpha))
	shape.append(shape[0])
	canvas.draw_polyline(shape, Color(0, 0, 0, alpha), 1.1 * s, true)
