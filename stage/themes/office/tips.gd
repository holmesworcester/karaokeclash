extends Node2D
## What the helper has to say: plain text in a pale yellow balloon, to the left of him and below his head. The lines are in
## tips.json. He lives in the word processor and nowhere else. A balloon opens only where it can stay long enough: never on
## lyrics or into a count, and never while the crowd shouts.

const Type := preload("res://themes/office/type.gd")
const PAPER := Color("ffffcc")
const FACE := "LiberationSans"
const BRIEF := 4.0         ## A balloon with one word of news stays this long, and
const LONG := 6.0          ## one with ten this long.
const PAUSE := 6.0
const SPARE := 0.2
const PAD := Vector2(8, 5)
const LEAD := 1.2

static var _said := {}     ## The file.
static var _deck := []     ## Lines that have not been shown in this round.
static var _round := 0
static var _last := -1

var stage: Node
var theme: Node
var frames := {}           ## Mic -> its window.
var _tip := {}             ## {line, t}
var _wait := 2.0           ## Seconds until he may talk again.
var _noted := []

func _init(stage_: Node, theme_: Node) -> void:
	stage = stage_
	theme = theme_

# ---- Which line is next.

static func book() -> Dictionary:
	if not _said:
		_said = JSON.parse_string(FileAccess.get_file_as_string("res://themes/office/tips.json"))
	return _said

## How long a line stays up: time to read it twice.
static func stay(line: int) -> float:
	return lerpf(BRIEF, LONG, clampf((book().ends[line].split(" ").size() - 1) / 9.0, 0, 1))

## The next line that needs no more than `time`, or -1. All of them come up before one comes again, in an order that is
## mixed but the same whenever this song is the first one.
static func pick(time: float, song: String) -> int:
	if not _deck:
		var dice := RandomNumberGenerator.new()
		dice.seed = song.hash() + _round
		_round += 1
		_deck = range(book().ends.size())
		for k in range(_deck.size() - 1, 0, -1):
			var other := dice.randi_range(0, k)
			var held: int = _deck[k]
			_deck[k] = _deck[other]
			_deck[other] = held
	for line in _deck:
		if stay(line) <= time and (line != _last or _deck.size() == 1):
			return line
	return -1

static func spend(line: int) -> void:
	_deck.erase(line)
	_last = line

# ---- When there is time for it.

## Seconds until the window opens or shrinks, or its singer is counted in.
func _calm() -> float:
	if not frames.has(0) or stage.takeover.opened(0) > 0 or theme.title_card() > 0:
		return 0.0
	var lane = stage.lanes[0]
	if frames[0].open < 0.02 and lane.shown.is_empty():   # It rests, until there is a line or the count for one.
		return (minf(lane.line.at - 0.4, lane.line.beats[0] if lane.line.beats else lane.line.from) - stage.bar) / stage.tempo if lane.line else INF
	if frames[0].open < 0.98:
		return 0.0
	var full: float = stage.bar
	var count := INF
	for n in lane.lines.size():
		var line: Dictionary = lane.lines[n]
		if line.at - 0.4 <= full:
			full = maxf(full, line.until)
		if line.entry and line.from > stage.bar:   # The box with the metronome comes two bars before.
			count = minf(count, maxf(line.from - 2.0, lane.lines[n - 1].to if n else -INF))
	return (minf(full, count) - stage.bar) / stage.tempo

## Seconds that a balloon may be up from now on. The crowd's shouts end it.
func _time() -> float:
	var time := _calm() - SPARE
	for it in stage.crowd.calls:
		if it.to > stage.bar - SPARE * stage.tempo:
			time = minf(time, (it.from - stage.bar) / stage.tempo - SPARE)
	return time

func step(delta: float) -> void:
	_wait -= delta
	if _tip:
		_tip.t += delta
		if _tip.t >= stay(_tip.line) or _time() <= 0 or not balloon(_tip.line):
			settle()
	elif _wait <= 0:
		var line := pick(_time(), stage.song.title)
		if line >= 0 and balloon(line):
			_tip = {line = line, t = 0.0}
			spend(line)
			frames[0].helper.hop(90)
	if frames.has(0):   # He looks at what he says, and then at the singer.
		frames[0].told = [0.8, Vector2(-0.8, 0.7) if fposmod(_tip.t, 2.4) < 1.3 else Vector2(0, 0.15)] if _tip else []
	queue_redraw()

func settle() -> void:
	if _tip:
		_tip = {}
		_wait = PAUSE

# ---- Where it goes.

func balloon(line: int) -> Dictionary:
	var it: Node2D = frames[0]
	return _fit(line, Rect2(it.position, it.size), it.taken())

## The balloon beside him in a window that is there, or nothing if it would lie on words or leave the window's place.
func _fit(line: int, window: Rect2, words: Array[Rect2]) -> Dictionary:
	var tall: float = frames[0].tall(window.size)
	var foot: Vector2 = window.position + frames[0].stand(window.size)
	var pane: Rect2 = theme.pane(0).grow(-3)
	var px := roundi(12.0 + 4.5 * tall)
	var right := roundf(foot.x - 17 * tall - 9)
	var face := Type.outline(FACE)
	var news := PackedStringArray((book().begins + " " + book().ends[line] + ".").split(" "))
	for many in [2, 3]:
		var rows := _cut(news, many, face, px)
		var size := Vector2(rows.map(func(row): return _wide(face, row, px)).max(), roundf(px * LEAD) * many) + PAD * 2
		var box := Rect2(Vector2(right - size.x, minf(foot.y - 34 * tall, pane.end.y - size.y)).round(), size)
		if pane.encloses(box) and not words.any(func(row): return row.intersects(box)):
			return {box = box, rows = rows, px = px, tip = Vector2(foot.x - 9 * tall, foot.y - 36 * tall).round()}
	return {}

static func _wide(face: Font, text: String, px: int) -> float:
	return face.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x

## The words in so many rows, as narrow as they get.
static func _cut(words: PackedStringArray, many: int, face: Font, px: int) -> Array:
	if many == 1:
		return [" ".join(words)]
	var best := []
	var least := INF
	for k in range(1, words.size() - many + 2):
		var rows := [" ".join(words.slice(0, k))] + _cut(words.slice(k), many - 1, face, px)
		var wide: float = rows.map(func(row): return _wide(face, row, px)).max()
		if wide < least:
			least = wide
			best = rows
	return best

# ---- What it looks like.

func _draw() -> void:
	if stage.witness and stage.witness.frame:
		_note(stage.witness.frame)
	if not _tip:
		return
	var it := balloon(_tip.line)
	if not it:
		return
	var r: Rect2 = it.box
	for edge in 2:   # Black first, and the paper a point inside it.
		for cut in [[4, 0], [2, 1], [1, 2], [0, 4]]:
			draw_rect(r.grow_individual(-cut[0] - edge, -cut[1] - edge, -cut[0] - edge, -cut[1] - edge), PAPER if edge else Color.BLACK)
	var root := Vector2(r.end.x - 1, r.position.y + 6)
	draw_colored_polygon(PackedVector2Array([root, it.tip, root + Vector2(0, 10)]), PAPER)
	draw_line(root + Vector2(1, 0), it.tip, Color.BLACK, 1.0)
	draw_line(root + Vector2(1, 10), it.tip, Color.BLACK, 1.0)
	for n in it.rows.size():
		draw_string(Type.outline(FACE), r.position + PAD + Vector2(0, roundf(it.px * 0.95) + n * roundf(it.px * LEAD)), it.rows[n], HORIZONTAL_ALIGNMENT_LEFT, -1, it.px, Color.BLACK)

## For a test: the balloon that is up, and once for each set of windows how every line would sit in the window at rest and
## while somebody sings.
func _note(page: Dictionary) -> void:
	if _tip and balloon(_tip.line):
		page.tip = _seen(_tip.line, balloon(_tip.line))
	var cast: Array = frames.keys()
	if cast != _noted:
		_noted = cast
		page.cast = cast
		page.tips = []
		for line in book().ends.size() if frames.has(0) else 0:
			var it: Node2D = frames[0]
			var none: Array[Rect2] = []
			page.tips.append(_seen(line, _fit(line, it.rest, none)).merged({up = false}))
			page.tips.append(_seen(line, _fit(line, it.home, [it.words_box()] as Array[Rect2])).merged({up = true}))

func _seen(line: int, it: Dictionary) -> Dictionary:
	if not it:
		return {text = book().ends[line]}
	var by: float = theme.point
	var r: Rect2 = it.box
	var pane: Rect2 = theme.pane(0)
	return {text = book().ends[line], said = " ".join(it.rows), px = it.px * by, box = [r.position.x * by, r.position.y * by, r.end.x * by, r.end.y * by],
		pane = [pane.position.x * by, pane.position.y * by, pane.end.x * by, pane.end.y * by], mouth = [it.tip.x * by, it.tip.y * by]}
