extends SubViewport
## What the machines' screens show, one dot to a point. Each mic has two cells of 96 by 64: the voice
## as a wave, and its pitch as a trace. Each is a picture of 96 by 48 over a row of figures.

const Lane := preload("res://core/lane.gd")
const CELL := Vector2(96, 64)
const MIDDLE := 32.0        ## The height of the middle of the wave.
const SEGMENTS := {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g"}
const PET := {
	stand = ["..#......#..", ".###....###.", ".##########.", "############", "###.####.###", "###.####.###", "#####..#####", "############", ".##########.", "..##....##.."],
	sing = ["..#......#..", ".###....###.", ".##########.", "############", "###.####.###", "############", "####....####", "####....####", ".####..####.", "...##..##..."],
	cheer = ["..#......#..", "#.##....##.#", "#.########.#", "############", "##..####..##", "#.##.##.##.#", "####....####", ".###....###.", "..########..", ".##......##."],
	sleep = ["............", "............", "..#......#..", ".###....###.", ".##########.", "############", "#..######..#", "############", "############", ".##########."],
}

var stage: Node
var canvas := Node2D.new()
var figures: Font
var past := []              ## The last voices of each mic, newest first.
var notes := []             ## And how high they were, 0 to 1, or -1.
var _due := 0.0

func _init(stage_: Node, figures_: Font) -> void:
	stage = stage_
	figures = figures_
	size = Vector2i(CELL * Vector2(2, 4))
	disable_3d = true
	render_target_update_mode = SubViewport.UPDATE_ALWAYS
	canvas.draw.connect(_draw_all)
	add_child(canvas)
	for i in 4:
		var row := PackedFloat32Array()
		row.resize(48)
		past.append(row)
		var high := row.duplicate()
		high.fill(-1.0)
		notes.append(high)

func step(delta: float) -> void:
	_due += delta
	while _due > 1.0 / 30:
		_due -= 1.0 / 30
		for i in 4:
			var heard: float = clampf(stage.lanes[i].voice.get("voice", 0.0) * 1.25, 0, 1)
			past[i].remove_at(47)
			past[i].insert(0, heard)
			var voice: Dictionary = stage.lanes[i].voice
			var known: bool = voice.get("pitch", -1.0) > 0 and voice.get("clarity", 0.0) > 0.3
			notes[i].remove_at(47)
			notes[i].insert(0, clampf((voice.pitch - 45.0) / 30.0, 0, 1) if known else -1.0)
	canvas.queue_redraw()

func _draw_all() -> void:
	canvas.draw_rect(Rect2(Vector2.ZERO, size), Color.BLACK)
	for i in 4:
		for k in 2:
			canvas.draw_set_transform(Vector2(k, i) * CELL)
			_picture(i, stage.lanes[i], k == 1)
			_sum(stage.lanes[i])
	canvas.draw_set_transform(Vector2.ZERO)

func _picture(i: int, lane: Lane, trace: bool) -> void:
	var beat: float = stage.beat
	var nod := 1 if fposmod(beat, 1.0) < 0.4 else 0
	if lane.count > 0:
		var text := str(lane.count)
		var wide := figures.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 40).x
		canvas.draw_string(figures, Vector2(roundf(48 - wide / 2) + 2, 37), text, HORIZONTAL_ALIGNMENT_LEFT, -1, 40)
		# A frame that empties as the beat runs out.
		var left := 1.0 - lane.into
		for side in [0, 1]:
			var x := 14.0 if side == 0 else 80.0
			canvas.draw_rect(Rect2(x, 40 - roundf(32 * left), 2, roundf(32 * left)), Color.WHITE)
	elif lane.state == Lane.SING and trace:
		_trace(i)
	elif lane.state == Lane.SING:
		var high := 0.0
		for k in 48:
			var tall := roundf(past[i][absi(k - 24) * 2 % 48] * 13 * (0.65 + 0.35 * sin(k * 2.1 + beat * 3)))
			canvas.draw_rect(Rect2(k * 2, MIDDLE - tall / 2, 1, maxf(1, tall)), Color.WHITE)
			if absi(k - 24) < 4:
				high = maxf(high, tall)
		var up := roundf(high / 2 + 5 * lane.cheer)
		_pet("cheer" if lane.cheer > 0.45 else ("sing" if past[i][0] > 0.12 else "stand"), Vector2(42, MIDDLE - 12 - up - nod))
	elif lane.state == Lane.READY:
		var part := clampf(1.0 - lane.to_go / Lane.NOTICE, 0, 1)
		canvas.draw_rect(Rect2(33, 34, 30, 5), Color.WHITE, false, 1)
		canvas.draw_rect(Rect2(34, 35, roundf(28 * part), 3), Color.WHITE)
		_pet("stand", Vector2(42, 19 - 3 * nod))
	else:
		_pet("sleep", Vector2(42, 24))
		for k in 2:
			var t := fposmod(stage.clock * 0.35 + k * 0.5, 1.0)
			canvas.draw_string(figures, Vector2(54 + 5 * k, 24 - roundf(9 * t)), "z", HORIZONTAL_ALIGNMENT_LEFT, -1, 8, Color(1, 1, 1, step_out(t)))

## The melody as it was sung, on squared paper.
func _trace(i: int) -> void:
	for x in range(0, 96, 8):
		for y in range(12, 40, 8):
			canvas.draw_rect(Rect2(x, y, 1, 1), Color(1, 1, 1, 0.35))
	for k in 48:
		if notes[i][k] >= 0:
			var fat := 3 if k < 2 else 2
			canvas.draw_rect(Rect2(74 - k * 2, roundf(37 - 25 * notes[i][k]) - fat / 2, 2, fat), Color.WHITE)

static func step_out(t: float) -> float:
	return 1.0 if t < 0.8 else 0.0

func _pet(mood: String, at: Vector2) -> void:
	for row in 10:
		var line: String = PET[mood][row]
		for k in 12:
			if line[k] == "#":
				canvas.draw_rect(Rect2(at + Vector2(k, row), Vector2.ONE), Color.WHITE)

## Eight figures of seven strokes: the count, or how many words have landed.
func _sum(lane: Lane) -> void:
	var text := str(lane.count).repeat(8) if lane.count > 0 else str(lane.marks.size()).lpad(8)
	if lane.state == Lane.REST:
		text = "-".lpad(1 + int(stage.clock * 4) % 8).rpad(8)
	for k in 8:
		for stroke in SEGMENTS.get(text[k], ""):
			var at := Vector2(1 + 6 * k, 51)
			match stroke:
				"a": canvas.draw_rect(Rect2(at, Vector2(4, 1)), Color.WHITE)
				"g": canvas.draw_rect(Rect2(at + Vector2(0, 4), Vector2(4, 1)), Color.WHITE)
				"d": canvas.draw_rect(Rect2(at + Vector2(0, 8), Vector2(4, 1)), Color.WHITE)
				"f": canvas.draw_rect(Rect2(at, Vector2(1, 5)), Color.WHITE)
				"b": canvas.draw_rect(Rect2(at + Vector2(3, 0), Vector2(1, 5)), Color.WHITE)
				"e": canvas.draw_rect(Rect2(at + Vector2(0, 4), Vector2(1, 5)), Color.WHITE)
				"c": canvas.draw_rect(Rect2(at + Vector2(3, 4), Vector2(1, 5)), Color.WHITE)
