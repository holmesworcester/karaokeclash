extends "res://core/theme.gd"
## A staircase that never ends, in a pattern of hares and foxes that has no end either. The idea is geometry, and
## old: see NOTES.md.

const World := preload("res://themes/impossible/world.gd")
const Animals := preload("res://themes/impossible/animals.gd")
const Herd := preload("res://themes/impossible/herd.gd")
const PAPER := Color(1.0, 0.97, 0.90)

var text := Lyrics.new(face("PatuaOne"))
var space: Node3D
var worlds := {}
var herd := Herd.new()
var over: Control

func _ready() -> void:
	big_face = "PatuaOne"
	handoffs = false           # The hares run over themselves.
	text.gap = 0.13
	space = flat_world()
	over = sheet(5, _over)
	words_on_top()

func arranged() -> void:
	herd.stop()
	for it in worlds.values():
		it.queue_free()
	worlds.clear()
	for i in rects:
		var rect: Rect2 = rects[i]
		var low := at(Vector2(rect.position.x, rect.end.y))
		var it := World.new()
		space.add_child(it)
		it.build(stage, i, Rect2(low.x, low.y, rect.size.x / stage.size.y * 10.8, rect.size.y / stage.size.y * 10.8),
			Vector4(rect.position.x / stage.size.x, rect.position.y / stage.size.y, rect.end.x / stage.size.x, rect.end.y / stage.size.y))
		it.herd.multimesh = herd.hares
		worlds[i] = it

func on_beat(_beat: int) -> void:
	for it in worlds.values():
		it.on_beat()

func tick(delta: float) -> void:
	for i in worlds:
		_follow(i, delta)
		worlds[i].step(delta)
	_hand_over()
	herd.step(stage.beat)
	over.queue_redraw()

func landed(lane: Lane, mark: Dictionary) -> void:
	var it = worlds.get(lane.index)
	if not it:
		return
	match mark.kind:
		0:
			it.leap()
		1:
			it.surge = maxf(it.surge, 0.4)
		2:
			it.surge = 1.0
			it.run = -4.0
		3:
			it.praise(mark.grade)

## The shade in the picture follows every line of words.
func _follow(i: int, delta: float) -> void:
	var it = worlds[i]
	var want := []
	for k in 4:
		want.append(Vector4(it.rows[k].x, it.rows[k].y, -0.2, -0.2))
	for seen in text.spots.get(i, {}).values():
		var lay: Dictionary = seen[0]
		var half: Vector2 = Vector2(lay.width, lay.height * 0.7) / 2 / stage.size.y
		var mid: Vector2 = (seen[1] + Vector2(0, lay.height / 2)) / stage.size.y
		want[seen[2].row % 4] = Vector4(mid.x, mid.y, half.x, half.y)
	for k in 4:
		if it.rows[k].z < -0.1:    # Nothing was there, so there is no way to come from.
			it.rows[k] = Vector4(want[k].x, want[k].y, it.rows[k].z, it.rows[k].w)
		it.rows[k] = it.rows[k].lerp(want[k], 1 - exp(-delta * 9))

## The mic that gives the turn away sends its hares along.
func _hand_over() -> void:
	for i in worlds:
		var line: Dictionary = stage.lanes[i].line
		if herd.busy(stage.beat) or stage.rate <= 0 or not line or not line.entry or line.id == herd.line:
			continue
		var late: float = stage.beat - line.from * 4 + Herd.BEATS
		var giver: int = stage.handoff.giver(i, line.from)
		if late >= 0 and late < Herd.BEATS - 1 and worlds.has(giver):
			herd.run(worlds[giver], worlds[i], line.id, stage.beat - late + (ceilf(late * 2) / 2 if late > 0.3 else 0.0))

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func target(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, 0.75)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func _dark(c: Color) -> Color:
	return Color(c.r * 0.11, c.g * 0.11, c.b * 0.11)

## Sung words are paler than the picture. Gold stays rich instead, or it would be the color of the paper.
func _lit(c: Color) -> Color:
	return c.lerp(Color.WHITE, 0.5 - 0.6 * maxf(0.0, minf(c.r, c.g) - c.b))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		return {base = PAPER, lit = _lit(tone), rim = _dark(tone), edge = 0.26, halo = Color(_dark(tone), 0.3), halo_edge = 0.62, pop = 0.03, lift = 0.12}
	text.read(canvas, lane, stage, Rect2(rect.position + rect.size * Vector2(0.05, 0.05), rect.size * Vector2(0.90, 0.50)), int(88 * _unit(i)), look, alpha)

func _over(canvas: Control) -> void:
	var u: float = stage.size.y / 1080
	if rects.size() > 1:
		for i in rects:
			canvas.draw_rect(rects[i].grow(-3 * u), _dark(stage.lanes[i].color), false, 6 * u)
			canvas.draw_rect(rects[i].grow(-8 * u), stage.lanes[i].color.lerp(PAPER, 0.55), false, 4 * u)
	var card := title_card()
	if card > 0:
		var mid: Vector2 = stage.size * Vector2(0.5, 0.46)
		canvas.draw_rect(Rect2(0, mid.y - 150 * u, stage.size.x, 300 * u), Color(0.07, 0.05, 0.06, 0.92 * card))
		for s in [-1, 1]:
			canvas.draw_rect(Rect2(0, mid.y + s * 138 * u - 2 * u, stage.size.x, 4 * u), Color(PAPER, card))
		_parade(canvas, mid.y - 150 * u, 74 * u, card)
		var px := int(140 * u)
		while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.86:
			px = int(px * 0.92)
		text.say(canvas, stage.song.title, mid - Vector2(0, 30 * u), px, Color(PAPER, card))
		text.say(canvas, stage.song.artist, mid + Vector2(0, 82 * u), int(50 * u), Color(PAPER, 0.8 * card))

## Hares go by on the edge of the title, one leap to a beat.
func _parade(canvas: Control, ground: float, size: float, alpha: float) -> void:
	var sit := Animals.points("sit")
	var leap := Animals.points("leap")
	var hop := clampf((fposmod(stage.beat, 1.0) - 0.34) / 0.66, 0, 1)
	var high := sin(PI * hop)
	var pose := PackedVector2Array()
	for k in sit.size():
		pose.append(sit[k].lerp(leap[k], high))
	var apart := size * 2.9
	for k in ceili(stage.size.x / apart) + 2:
		var x := (k - 1 + fposmod((floorf(stage.beat) + hop) * 0.25, 1.0)) * apart
		canvas.draw_set_transform(Vector2(x, ground - (0.55 * high - Animals.shape.floor) * size), -0.4 * cos(PI * hop) * high, Vector2(size, -size))
		canvas.draw_colored_polygon(pose, Color(PAPER, alpha))
	canvas.draw_set_transform(Vector2.ZERO)
