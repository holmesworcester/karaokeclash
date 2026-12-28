extends "res://core/theme.gd"
## Harry Clarke's ink, with each mic's color as glass behind the lines. The glass lights up for whoever sings.

const Pane := preload("res://themes/clarke/pane.gd")
const INK := Pane.INK
const FALL := 0.6                     ## Seconds a flower falls.

var text := Lyrics.new(face("Almendra"))
var home := CanvasLayer.new()
var panes := {}
var over: Control
var buds: Array[Dictionary] = []      ## Flowers on their way from a word to the garden.

func _ready() -> void:
	big_face = "Almendra"
	text.gap = 0.03
	home.layer = 1
	add_child(home)
	over = sheet(5, _over)
	words_on_top()
	for px in [60, 80]:
		text.warm(px, int(px * 0.2))

func arranged() -> void:
	for it in panes.values():
		it.queue_free()
	panes.clear()
	for i in rects:
		panes[i] = Pane.new(stage.lanes[i], stage, rects[i])
		home.add_child(panes[i])

func new_song() -> void:
	for it in panes.values():
		it.got = 0
		it.bloom = 0.0

func tick(delta: float) -> void:
	for bud in buds:
		bud.age += delta
		if bud.age >= FALL and panes.has(bud.lane):
			panes[bud.lane].planted(bud.bed)
	buds = buds.filter(func(bud): return bud.age < FALL)
	for i in panes:
		panes[i].step(delta, _light(i))
	over.queue_redraw()

## Where the song is on a window's words, for the eyes to follow.
func _light(i: int):
	for seen in text.spots.get(i, {}).values():
		if seen[2].id != stage.lanes[i].line.get("id"):
			continue
		for r in seen[0].tracks.size():
			var track: Dictionary = seen[0].tracks[r]
			if stage.bar < track.time[-1]:
				return seen[1] + Vector2(Lyrics.edge(track, stage.bar), (r + 0.5) * seen[0].px * text.lead)
	return null

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not panes.has(i):
		return
	var pane: Pane = panes[i]
	var unit: float = rects[i].size.y / 540
	if mark.kind == 3:
		return pane.praise()
	var k := (pane.got + buds.size()) % pane.KINDS.size()
	# It falls from under the words, so that it crosses none of them.
	buds.append({lane = i, from = Vector2(word_spot(i, mark.id).x, _box(i).end.y), to = pane.position + pane.bed(k), size = (13 + 3 * mark.get("grade", 1)) * unit, tone = lane.color.lerp(Color.WHITE, 0.45), bed = k, age = 0.0})
	if buds.size() > 48:
		buds.pop_front()

func _box(i: int) -> Rect2:
	var room: Rect2 = panes[i].page()
	room.position += rects[i].position
	return room

func target(i: int) -> Vector2:
	return rects[i].position + panes[i].face()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color(0.98, 0.985, 1), lit = _sung(lane.color if pair.is_empty() else pair[1]), rim = INK, edge = 0.26, pop = 0.02, lift = 0.09}
	text.read(canvas, lane, stage, _box(i), int(minf(rect.size.y * 0.165, rect.size.x * 0.085)), look, alpha)

## Rich beside the white of the words to come, and pale enough on its own dark glass. Blue needs the most help.
func _sung(color: Color) -> Color:
	return color.lerp(Color.WHITE, clampf(0.8 * (0.72 - color.get_luminance()), 0, 0.3) + 0.4 * maxf(0, color.b - maxf(color.r, color.g)))

## A turning flower goes from one singer to the next, and rings spread where it arrives.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var way := t * t * (3 - 2 * t)
	if after <= 0:
		var spot := a.lerp(b, way) + (b - a).orthogonal() * 0.12 * sin(PI * way)
		Pane._flower(canvas, 0, spot, (46 - 26 * way) * u, way * 7, from.lerp(to, way).lightened(0.2))
	else:
		for k in 3:
			canvas.draw_arc(b, (130 + 26 * k + 150 * after) * u, 0, TAU, 96, Color(to.lightened(0.4), (1 - after) * (1 - 0.3 * k)), (7 - 2 * k) * u, true)

func _over(canvas: Control) -> void:
	for bud in buds:
		var t: float = bud.age / FALL
		var spot := Vector2(lerpf(bud.from.x, bud.to.x, t), lerpf(bud.from.y, bud.to.y, t * t))
		Pane._flower(canvas, Pane.KINDS[bud.bed], spot, bud.size * minf(1.0, t * 5), t * 7, bud.tone)
	var card := title_card()
	if card > 0:
		_title(canvas, card)

## The title stands in a wreath of his flowers, where the windows meet.
func _title(canvas: Control, alpha: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	var px := int(150 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.86:
		px = int(px * 0.92)
	canvas.draw_circle(mid, 400 * u, Color(INK, 0.95 * alpha), true, -1, true)
	for k in 14:
		var way := Vector2.from_angle(k * TAU / 14 + stage.clock * 0.05)
		Pane._flower(canvas, k % 3, mid + way * 312 * u, 66 * u, -stage.clock * 0.2, Color(0.86, 0.68, 0.42, 0.75 * alpha))
	for r in [404, 388, 234]:
		canvas.draw_arc(mid, r * u, 0, TAU, 128, Color(0.95, 0.80, 0.52, alpha), 3 * u, true)
	text.say(canvas, stage.song.title, mid - Vector2(0, 24 * u), px, Color(1, 0.97, 0.9, alpha), Color(INK, alpha), int(px * 0.34))
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.5 + 40 * u), int(58 * u), Color(1, 0.86, 0.6, alpha), Color(INK, alpha), int(22 * u))
