extends RefCounted
## Writes down what a singer could read in each frame: every line on the screen, where its words
## are, how solid they look and where the light is. And what the crowd shouts over them.
## tests/readable.py reads it back.

const Lyrics := preload("res://core/lyrics.gd")

var stage: Node
var file: FileAccess
var seen := []
var shout := {}
var frame := {}

func _init(stage_: Node, path: String) -> void:
	stage = stage_
	file = FileAccess.open(path, FileAccess.WRITE)
	Lyrics.said = {}

## `canvas` is what the line was painted on: the screen, one window of it or a wall of lamps.
func saw(canvas: Node, lane, line: Dictionary, lay: Dictionary, top: Vector2, alpha: float) -> void:
	var pane: bool = canvas is Control and canvas.get_parent() == stage.takeover.captions
	if pane != stage.takeover.covers(lane.index):
		return
	var by := 1.0
	var from := Vector2.ZERO
	if canvas is Control:
		by = stage.size.y / canvas.get_viewport_rect().size.y
		from = canvas.get_global_transform().origin
	var at := (from + top) * by
	var tall: float = lay.height / lay.rows * by
	var words := []
	var ink := []   # The box of every letter and every dot, for a hand to keep off.
	for n in lay.places.size():
		var place: Dictionary = lay.places[n]
		words.append([line.words[n].from, snappedf(at.x + place.x * by, 0.01), snappedf(at.y + place.row * tall, 0.01), snappedf(place.w * by, 0.01), place.row])
		for k in lay.ink[n].size() if stage.pointer.on else 0:
			if place.text[k] != " ":
				var y: float = at.y + (place.row + 0.5) * tall
				ink.append([at.x + (place.x + place.chars[k]) * by, y + lay.ink[n][k].x * by, at.x + (place.x + place.chars[k + 1]) * by, y + lay.ink[n][k].y * by].map(func(v): return snappedf(v, 0.01)))
	var light := []
	var dots := []
	for r in lay.tracks.size():
		light.append(snappedf(at.x + stage.theme.Lyrics.edge(lay.tracks[r], stage.bar) * by, 0.01))
		for dot in lay.tracks[r].dots:
			dots.append([dot.time, snappedf(at.x + (dot.x + 0.12 * lay.px) * by, 0.01), r])
			if stage.pointer.on:
				var y: float = at.y + (r + 0.5) * tall + 0.03 * lay.px * by
				var round_: float = 0.185 * lay.px * by
				ink.append([dots[-1][1] - round_, y - round_, dots[-1][1] + round_, y + round_].map(func(v): return snappedf(v, 0.01)))
	var r: Rect2 = stage.theme.rects.get(lane.index, Rect2(Vector2.ZERO, stage.size))
	seen.append({bar = stage.bar, rect = [r.position.x, r.position.y, r.size.x, r.size.y], lane = lane.index, id = line.id, words = words, ink = ink, light = light, dots = dots, px = lay.px * by, tall = tall, alpha = snappedf(alpha, 0.01), by = "commercial" if pane else "theme"})

func heard(call: Dictionary, box: Rect2, now: Rect2, solid: float) -> void:
	shout = {bar = stage.bar, words = call.words.map(func(w): return [w.text, w.from, w.to]), box = [box.position.x, box.position.y, box.size.x, box.size.y], now = [now.position.x, now.position.y, now.end.x, now.end.y], solid = snappedf(solid, 0.01)}

func turn_page() -> void:
	# Whatever a theme paints on top of its words could cover them.
	var above := []
	if stage.theme and stage.theme.page:
		var mine: int = stage.theme.page.get_parent().layer
		for it in stage.theme.find_children("*", "CanvasLayer", true, false) + stage.extras.find_children("*", "CanvasLayer", true, false) + [stage.extras, stage.handoff, stage.takeover, stage.lens, stage.pointer]:
			if it.layer > mine:
				above.append(it.layer)
	# What was painted since the last call was painted at the last call's time.
	if frame:
		frame.lines = seen
		frame.shout = shout
		frame.said = Lyrics.said.keys()
		frame.hand = stage.pointer.notes()
		file.store_line(JSON.stringify(frame))
	seen = []
	shout = {}
	Lyrics.said.clear()
	frame = {bar = stage.bar, rate = stage.rate, above = above, gpu = snappedf(stage.governor.gpu, 0.001)}
