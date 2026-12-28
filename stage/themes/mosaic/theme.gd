extends "res://core/theme.gd"
## Ancient Greek mosaic floors, one for each singer, made of thousands of single stones.

const Panel_ := preload("res://themes/mosaic/panel.gd")
const Ground := preload("res://themes/mosaic/ground.gd")
const INK := Color(0.05, 0.035, 0.05)
const MARBLE := Color(1.0, 0.965, 0.89)
const SUNG_GOLD := Color(1.0, 0.74, 0.04)
const GOLD := Color(1.0, 0.82, 0.36)

var text := Lyrics.new(face("AlegreyaSans"))
var floors: CanvasLayer
var panels := {}
var beasts := [0, 1, 2, 3]   ## What rests on each floor, by its place in the list.
var over: Control

func _ready() -> void:
	big_face = "AlegreyaSans"
	text.gap = 0.23  # So that a word can grow while it is sung and not touch the next.
	floors = CanvasLayer.new()
	floors.layer = -5
	add_child(floors)
	var wide: float = stage.size.x / stage.size.y
	for plan in [[wide, true], [wide, false], [2 * wide, false]]:
		Ground.plan_for(plan[0], plan[1])
	over = sheet(5, _over)
	words_on_top()

func arranged() -> void:
	for i in panels:
		beasts[i] = panels[i].beast
		panels[i].queue_free()
	panels.clear()
	for i in rects:
		var it := Panel_.new(stage, stage.lanes[i], beasts[i])
		floors.add_child(it)
		it.open_floor(rects[i], rects[i].size.y > stage.size.y * 0.75)
		panels[i] = it

func on_beat(beat: int) -> void:
	for it in panels.values():
		it.on_beat(beat)

func tick(delta: float) -> void:
	for i in panels:
		panels[i].gaze = lerpf(panels[i].gaze, _light(i), 1.0 - exp(-delta * 6))
		panels[i].reach = lerpf(panels[i].reach, _reach(i), 1.0 - exp(-delta * 6))
		panels[i].step(delta)
	over.queue_redraw()

func target(i: int) -> Vector2:
	return rects[i].position + panels[i].heart() if panels.has(i) else rects[i].get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

## How far the longest line of a window goes from its middle.
func _reach(i: int) -> float:
	var far := 0.0
	for seen in text.spots.get(i, {}).values():
		far = maxf(far, seen[0].width / 2)
	return far

## Where the light is in the words of a window, from -1 on the left to 1 on the right.
func _light(i: int) -> float:
	var line: Dictionary = stage.lanes[i].line
	var seen: Array = text.spots.get(i, {}).get(line.get("id"), [])
	if seen.is_empty():
		return sin(stage.bar * PI / 2) * 0.6
	for track in seen[0].tracks:
		if stage.bar < track.time[-1]:
			return clampf(Lyrics.edge(track, stage.bar) / (rects[i].size.x * 0.36), -1, 1)
	return 0.0

func landed(lane: Lane, mark: Dictionary) -> void:
	if panels.has(lane.index):
		panels[lane.index].landed(mark)

## One mic pours a handful of stones over to the next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var side := (b - a).orthogonal() * 0.16
	for k in 22:
		var u := clampf(t * 1.5 - k * 0.022, 0, 1)
		var spread: Vector2 = Vector2(sin(k * 7.1), cos(k * 4.3)) * stage.size.y * 0.02
		var spot: Vector2 = a.lerp(b, u) + side * sin(PI * u) + spread * (1.0 + 2.5 * after)
		var turn := k * 1.3 + u * 9.0
		canvas.draw_set_transform(spot, turn, Vector2(1, cos(turn * 1.7)))
		var s: float = stage.size.y * 0.0075
		canvas.draw_rect(Rect2(-s, -s, 2 * s, 2 * s), Color(from.lerp(to, u), (1.0 - after) * float(u > 0)))
	canvas.draw_set_transform(Vector2.ZERO)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	var edge := rect.size.y * 0.125
	return Rect2(rect.position + Vector2(edge, edge), Vector2(rect.size.x - 2 * edge, rect.size.y * 0.485))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		# Pale gold would look like marble, so sung gold stays strong, against whiter stone and with a wider rim.
		var gold: bool = lane.color.g - lane.color.b > 0.4 and lane.color.r > 0.6
		var tone: Color = SUNG_GOLD if gold else lane.color.lerp(Color.WHITE, 0.50)
		return {base = Color.WHITE if gold else MARBLE, lit = tone if pair.is_empty() else pair[1], rim = INK, edge = 0.28 if gold else 0.22, halo = Color(INK, 0.45), halo_edge = 0.42, pop = 0.012, lift = 0.07}
	text.read(canvas, lane, stage, _box(i), int(minf(rect.size.y * 0.135, rect.size.x * 0.078)), look, alpha)

func _over(canvas: Control) -> void:
	var card := title_card()
	if card > 0:
		_title(canvas, card)

## The title stands on a slab of dark marble between two Greek keys.
func _title(canvas: Control, alpha: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	var half := 172.0 * u
	canvas.draw_rect(Rect2(0, mid.y - half, stage.size.x, 2 * half), Color(INK, 0.93 * alpha))
	var s := 11.0 * u
	for k in ceili(stage.size.x / s):
		for row in 5:
			if Ground.KEY[row][k % 6] == "#":
				for y in [mid.y - half + (row + 1) * s, mid.y + half - (row + 2) * s]:
					canvas.draw_rect(Rect2(k * s, y, s * 0.88, s * 0.88), Color(GOLD, alpha))
	var px := int(128 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.88:
		px = int(px * 0.92)
	text.say(canvas, stage.song.title, mid - Vector2(0, 24 * u), px, Color(MARBLE, alpha))
	text.say(canvas, stage.song.artist, mid + Vector2(0, 68 * u), int(46 * u), Color(GOLD, alpha))
