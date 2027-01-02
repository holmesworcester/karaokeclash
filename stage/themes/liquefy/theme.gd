extends "res://core/theme.gd"
## A diner counter of blenders past all reason, thick with shake, with the words on a little menu board among them.

const Blenders := preload("res://themes/liquefy/blenders.gd")
const Goo := preload("res://themes/liquefy/goo.gd")
const CREAM := Color(1.0, 0.96, 0.92)
const INK := Color(0.23, 0.08, 0.20)

var text := Lyrics.new(face("LeagueSpartan"))
var script_ := Lyrics.new(face("GrandHotel"))
var blenders := Blenders.new()
var back: ShaderMaterial
var counters: Control
var boards: Control
var bases: Control
var within: Goo
var glass: Control
var without: Goo
var tops: Control
var top: Control

func _ready() -> void:
	big_face = "AlfaSlabOne"
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float beat;
void fragment() {
	vec2 p = UV * px / px.y;
	// Big soft rounds and candy stripes, all pale.
	float stripe = smoothstep(.45, .5, abs(fract((p.x + p.y * .35) * 5. - beat * .06) - .5) * 2. * .5 + .22);
	vec3 c = vec3(mix(.66, .76, stripe));
	vec2 g = p * 7.; g.x += .5 * mod(floor(g.y), 2.);
	vec2 f = fract(g) - .5;
	c += .12 * smoothstep(.17, .13, length(f));
	c *= 1. - .25 * pow(length(UV - .5) * 1.25, 2.4);
	COLOR = vec4(c, 1.);
}""")
	counters = sheet(2, _counter)
	boards = sheet(3, _boards)
	bases = sheet(4, blenders.paint_bases)
	within = Goo.new(5, blenders.paint_within)
	add_child(within)
	glass = sheet(6, blenders.paint_glass)
	without = Goo.new(7, func(goo) -> void:
		blenders.paint_without(goo, stage)
		goo.place()
		goo.fly())
	add_child(without)
	tops = sheet(8, func(canvas: Control) -> void: blenders.paint_top(canvas, stage))
	top = sheet(11, _title)
	words_on_top()

func new_song() -> void:
	blenders.forget()

func tick(delta: float) -> void:
	blenders.step(delta, stage)
	back.set_shader_parameter("px", stage.size)
	back.set_shader_parameter("beat", stage.beat)
	var units := {}
	for i in rects:
		units[i] = _unit(i)
	blenders.pose(stage, rects, units)
	within.update(stage.size, stage.clock)
	without.update(stage.size, stage.clock)
	for it in [counters, boards, bases, glass, tops, top]:
		it.queue_redraw()

func _unit(i: int) -> float:
	return minf(rects[i].size.x / 960, rects[i].size.y / 540)

func _board(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	var u := _unit(i)
	var wide := minf(rect.size.x * 0.88, 880 * u)
	var tall := minf(rect.size.y * 0.55, maxf(300 * u, rect.size.y * 0.45))
	return Rect2(rect.get_center().x - wide / 2, rect.position.y + rect.size.y * 0.08, wide, tall)

func _box(i: int) -> Rect2:
	var board := _board(i)
	return Rect2(board.position + board.size * Vector2(0.04, 0.05), board.size * Vector2(0.92, 0.90))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return _box(i).get_center()

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not rects.has(i):
		return
	var u := _unit(i)
	var k := lane.streak % Blenders.FRONT
	var mouth := blenders.mouth(rects[i], u, k)
	match mark.kind:
		0:
			blenders.lob(i, k)
			without.throw(mouth, Blenders.flavor(i, k), u, 9 + 3 * mark.grade)
		1:
			without.throw(mouth, Blenders.flavor(i, k).lerp(Color.WHITE, 0.45), u, 8)
		2:
			blenders.lob(i, k)
		3:
			for n in Blenders.FRONT:
				without.throw(blenders.mouth(rects[i], u, n), Blenders.flavor(i, n), u, 26, 1.6)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var u := _unit(i)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color.lerp(Color.WHITE, 0.15) if pair.is_empty() else pair[1]
		return {base = CREAM if pair.is_empty() else pair[0].lightened(0.3), lit = tone, rim = INK, edge = 0.2, shade = Color(0, 0, 0, 0.45),
			pop = 0.14, lift = 0.12, tilt = 0.04, flash = 0.5}
	text.read(canvas, lane, stage, _box(i), int(88 * u), look, alpha, true)

## The diner counter: chrome edge, ribbed front in the mic's color, checkered floor.
func _counter(canvas: Control) -> void:
	for i in rects:
		var rect: Rect2 = rects[i]
		var u := _unit(i)
		var tone: Color = stage.lanes[i].color
		var x := rect.position.x
		var w := rect.size.x
		var y := Blenders.counter(rect, u)
		canvas.draw_rect(Rect2(x, y, w, rect.end.y - y), tone.lerp(Color.WHITE, 0.25))
		for k in int(w / (34 * u)) + 1:
			canvas.draw_rect(Rect2(x + k * 34 * u, y + 26 * u, minf(14 * u, w - k * 34 * u), rect.end.y - y - 26 * u), tone.lerp(Color.WHITE, 0.05))
		canvas.draw_rect(Rect2(x, y, w, 24 * u), Color(0.95, 0.96, 1.0))
		canvas.draw_rect(Rect2(x, y + 15 * u, w, 9 * u), Color(0.62, 0.62, 0.74))
		canvas.draw_rect(Rect2(x, y - 3 * u, w, 4 * u), INK)
		var size := 32 * u
		for row in 2:
			for k in int(w / size) + 1:
				var light := (k + row) % 2 == 0
				canvas.draw_rect(Rect2(x + k * size, rect.end.y - (2 - row) * 18 * u, minf(size, w - k * size), 18 * u), CREAM if light else Color(0.45, 0.14, 0.34))
	var roomiest := -1
	for i in rects:
		if roomiest < 0 or rects[i].get_area() > rects[roomiest].get_area():
			roomiest = i
	if roomiest >= 0:
		_plaque(canvas, roomiest)

## A brass plate on one counter, from a charity for blenders: a joke on the makers of the 3D program.
## It is screwed to the counter, so the shake runs down over it.
func _plaque(canvas: Control, i: int) -> void:
	var rect: Rect2 = rects[i]
	var u := _unit(i)
	var plate := Rect2(rect.position.x + rect.size.x * 0.34 - 220 * u, Blenders.counter(rect, u) + 22 * u, 440 * u, 66 * u)
	var brass := StyleBoxFlat.new()
	brass.bg_color = Color(0.93, 0.74, 0.34)
	brass.set_corner_radius_all(int(9 * u))
	brass.set_border_width_all(int(4 * u))
	brass.border_color = Color(0.55, 0.36, 0.12)
	brass.shadow_color = Color(INK, 0.4)
	brass.shadow_size = int(6 * u)
	canvas.draw_style_box(brass, plate)
	for x in [plate.position.x + 15 * u, plate.end.x - 15 * u]:
		var screw := Vector2(x, plate.get_center().y)
		canvas.draw_circle(screw, 5 * u, Color(0.55, 0.36, 0.12))
		canvas.draw_line(screw + Vector2(-3, -3) * u, screw + Vector2(3, 3) * u, Color(1.0, 0.9, 0.6), 1.5 * u)
	var mid := plate.get_center()
	_engrave(canvas, "THE BLENDER FOUNDATION", mid - Vector2(0, 14 * u), int(29 * u))
	_engrave(canvas, "Helping empty blenders since 1952", mid + Vector2(0, 13 * u), int(20 * u))

## Scenery, not a word said to anybody, so it does not go through `say` and stays when callouts are off.
func _engrave(canvas: Control, words: String, mid: Vector2, px: int) -> void:
	var font: Font = text.font
	var at := mid + Vector2(-font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / 2, (font.get_ascent(px) - font.get_descent(px)) / 2)
	canvas.draw_string(font, at, words, HORIZONTAL_ALIGNMENT_LEFT, -1, px, INK)

## The menu board: plum felt in the mic's color, in a candy frame with scallops.
func _boards(canvas: Control) -> void:
	for i in rects:
		var u := _unit(i)
		var board := _board(i)
		var tone: Color = stage.lanes[i].color
		var felt := tone.darkened(0.62).lerp(Color(0.25, 0.05, 0.2), 0.25)
		var n := int(board.size.x / (44 * u))
		for k in n + 1:   # An awning's edge along the top.
			canvas.draw_circle(Vector2(board.position.x + k * board.size.x / n, board.position.y - 8 * u), 22 * u, Color(1.0, 0.72, 0.84) if k % 2 else CREAM)
		var frame := StyleBoxFlat.new()
		frame.bg_color = felt
		frame.set_corner_radius_all(int(26 * u))
		frame.set_border_width_all(int(12 * u))
		frame.border_color = tone.lerp(Color.WHITE, 0.6)
		frame.shadow_color = Color(INK, 0.35)
		frame.shadow_size = int(14 * u)
		canvas.draw_style_box(frame, board.grow(8 * u))

func _title(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2 - Vector2(0, 110 * u)
	var box := StyleBoxFlat.new()
	box.bg_color = Color(0.45, 0.10, 0.32, card)
	box.set_corner_radius_all(int(50 * u))
	box.set_border_width_all(int(16 * u))
	box.border_color = Color(1.0, 0.75, 0.87, card)
	canvas.draw_style_box(box, Rect2(mid - Vector2(660, 200) * u, Vector2(1320, 400) * u))
	var title: String = stage.song.title.to_upper()
	var px := int(130 * u)
	while px > 30 and text.width(title, px) > 1180 * u:
		px = int(px * 0.92)
	text.say(canvas, title, mid - Vector2(0, 30 * u), px, Color(1, 1, 1, card), Color(INK, card), int(px * 0.16))
	text.say(canvas, stage.song.artist.to_upper(), mid + Vector2(0, 100 * u), int(48 * u), Color(CREAM, 0.9 * card))
