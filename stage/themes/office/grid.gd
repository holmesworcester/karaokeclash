extends "res://themes/office/frame.gd"
## The spreadsheet. Every word of the song has a row, with its bar, beat, start, length and hit. The lyrics are where
## the chart is, and its columns are the voice.

const HEAD := 17
const COLUMNS := [["Bar", 34], ["Beat", 38], ["Sung", 92], ["Start", 52], ["Length", 52], ["Hit", 34], ["Lungs", 58], ["Regret", 58], ["Encore", 58], ["Notes", 150], ["", 90], ["", 90], ["", 90], ["", 90]]
const NOTES := ["ask Finance", "see Verse 2", "rounded up", "louder", "do not audit", "unpaid", "as sung", "estimate"]
const STEPS := 16

var _cells: Node2D
var _chart: Node2D
var _words := []          ## Every word of the page: [its number, the word].
var _page := -1
var _row := 0
var _high := PackedFloat32Array()
var _want := PackedFloat32Array()
var _cheer := 9.0         ## Seconds since a line was finished.
var _last := -1

func _init(stage_: Node, lane_: Lane) -> void:
	super(stage_, lane_)
	text = Lyrics.new(Type.outline("LiberationSansBold"))
	_high.resize(STEPS)
	_want.resize(STEPS)
	_cells = layer(_draw_cells)
	_chart = layer(_draw_chart)

func program() -> String: return "Contralto Ledger"
func paper_name() -> String: return "Karaoke.xls"
func badge() -> String: return "grid"
func menus() -> Array: return ["File", "Edit", "View", "Insert", "Format", "Tools", "Lungs", "Window", "Help"]
func tools() -> Array: return ["new", "open", "save", "", "print", "spell", "", "cut", "copy", "paste", "", "undo", "", "sum", "fx", "chart", "mic", "", "bold", "italic", "under", "", "left", "center"]
func has_tools() -> bool: return not small and home.size.y > 300

func _head() -> float:
	return BORDER + TITLE + MENU + (TOOLS if has_tools() else 0) + 1.0

func inside(whole: Vector2) -> Rect2:
	var top := _head() + 20
	return Rect2(BORDER, top, whole.x - 2 * BORDER, whole.y - top - 17 - BORDER)

func _side() -> float:
	return 28.0

## The chart, in points of the body, for a window of this size.
func _place(whole: Vector2) -> Rect2:
	var r := inside(whole)
	var top := HEAD * (2 if home.size.y < 300 else 4) + 3.0
	var low := 5.0 if home.size.y < 300 else HEAD * 5.0
	return Rect2(_side() + 3, top, r.size.x - _side() - 7, r.size.y - top - low)

func words_box() -> Rect2:
	var r := _place(home.size)
	return Rect2(home.position + inside(home.size).position + r.position + Vector2(5, 4), r.size - Vector2(10, 10))

func look(line: Dictionary) -> Dictionary:
	var pair: Array = lane.role_colors(line.role)
	var tone: Color = pen.tone if pair.is_empty() else pair[1]
	return {base = Color.WHITE, lit = tone.lerp(Color.WHITE, 0.12), rim = pen.tone.darkened(0.94), edge = 0.24, pop = 0.0, lift = 0.05}

func furnish(c: CanvasItem) -> void:
	var y := _head()
	pen.groove(c, BORDER, y - 2, size.x - 2 * BORDER)
	c.draw_rect(Rect2(BORDER, y, size.x - 2 * BORDER, 19), pen.face)
	var foot := size.y - BORDER - 17
	c.draw_rect(Rect2(BORDER, foot, size.x - 2 * BORDER, 17), pen.face)
	c.draw_rect(Rect2(BORDER, foot, size.x - 2 * BORDER, 1), Color.BLACK)
	var x := BORDER + 4.0
	for k in 4:
		pen.button(c, Rect2(x, foot + 1, 15, 15))
		for n in 4:
			c.draw_rect(Rect2(x + 5 + (n if k > 1 else 3 - n), foot + 5 + n, 1, 7 - 2 * n), Color.BLACK)
		if k in [0, 3]:
			c.draw_rect(Rect2(x + (4 if k == 0 else 10), foot + 5, 1, 7), Color.BLACK)
		x += 15
	for n in 3:   # The sheets of this book.
		var name_: String = ["Verse", "Chorus", "Regrets"][n]
		var wide := pen.wide(name_, n == 0) + 18
		var shape := PackedVector2Array([Vector2(x, foot), Vector2(x + 6, foot + 14), Vector2(x + wide - 6, foot + 14), Vector2(x + wide, foot)])
		c.draw_colored_polygon(shape, pen.paper if n == 0 else pen.face)
		c.draw_polyline(shape, Color.BLACK, 1.0)
		pen.say(c, Vector2(x + 9, foot + 2), name_, Color.BLACK, n == 0)
		x += wide - 3

func arrange() -> void:
	_cells.queue_redraw()

func work(delta: float) -> void:
	_cheer += delta
	if _page != lane.pages:
		_page = lane.pages
		_words.clear()
		for line in lane.lines:
			for word in line.words:
				_words.append(word)
		_row = 0
		_cells.queue_redraw()
	var row := _row
	if row > 0 and row <= _words.size() and _words[row - 1].from > stage.bar:   # The song went back.
		row = 0
	while row < _words.size() and _words[row].from <= stage.bar:
		row += 1
	if row != _row:
		_row = row
		_cells.queue_redraw()
	_measure(delta)
	_chart.queue_redraw()

## A column for every sixteenth of the bar. Each keeps what it heard until its turn comes again.
func _measure(delta: float) -> void:
	var now := int(fposmod(stage.bar, 1.0) * STEPS)
	if lane.state == Lane.SING and stage.rate > 0:
		if now != _last:
			_want[now] = 0.0
		_want[now] = maxf(_want[now], 0.25 + 0.75 * loud)
	_last = now
	for k in STEPS:
		var goal := _want[k]
		if lane.state != Lane.SING:
			_want[k] *= exp(-delta * 1.5)
			goal = maxf(_want[k], 0.10 + 0.28 * stage.music[k % 4])
		var wave := maxf(0, 1.0 - absf(_cheer * 22.0 - k) / 4.0)   # A finished line runs through all of them.
		goal = maxf(goal, wave * 1.05) * (1.0 + 0.10 * stage.pulse * float(k % 2 == int(stage.beat) % 2))
		_high[k] = lerpf(_high[k], goal, 1 - exp(-delta * (20.0 if goal > _high[k] else 7.0)))

func landed(mark: Dictionary) -> void:
	_cells.queue_redraw()
	if mark.kind == 3:
		_cheer = 0.0
	elif _last >= 0:
		_want[_last] = 1.05
		click()

func _draw_cells(c: CanvasItem) -> void:
	var face := Type.outline("LiberationSans")
	var wide := body.size.x
	c.draw_rect(Rect2(Vector2.ZERO, body.size), pen.paper)
	var rows := int(body.size.y / HEAD) + 1
	var above := 0 if home.size.y < 300 else 2
	var first := maxi(0, _row - 1 - above)
	var x := _side()
	for n in COLUMNS.size():
		var name_ := String.chr(65 + n)
		if x > wide:
			break
		c.draw_rect(Rect2(x + COLUMNS[n][1] - 1, 0, 1, body.size.y), pen.face)
		pen.edge(c, Rect2(x, 0, COLUMNS[n][1], HEAD), pen.white, pen.shade)
		c.draw_rect(Rect2(x + 1, 1, COLUMNS[n][1] - 2, HEAD - 2), pen.face)
		pen.say(c, Vector2(x + COLUMNS[n][1] / 2 - 3, 4), name_, Color.BLACK, n == 2)
		x += COLUMNS[n][1]
	for k in range(1, rows):
		var y := float(k * HEAD)
		c.draw_rect(Rect2(_side(), y + HEAD - 1, wide, 1), pen.face)
		c.draw_rect(Rect2(0, y, _side(), HEAD), pen.face)
		pen.edge(c, Rect2(0, y, _side(), HEAD), pen.white, pen.shade)
		var row := first + k - 1
		var name_ := str(row + 2)
		pen.say(c, Vector2(_side() / 2 - pen.wide(name_) / 2, y + 3), name_, Color.BLACK, row == _row - 1)
		if row < _words.size():
			_draw_row(c, face, y, row)
	c.draw_rect(Rect2(0, 0, _side(), HEAD), pen.face)
	pen.edge(c, Rect2(0, 0, _side(), HEAD), pen.white, pen.shade)

func _draw_row(c: CanvasItem, face: Font, y: float, row: int) -> void:
	var word: Dictionary = _words[row]
	var mark: Dictionary = lane.marks.get(word.id, {})
	var at: float = word.from
	var values := [str(floori(at) + 1), "%.2f" % (fposmod(at, 1.0) * 4 + 1), word.text, "%.2f" % (at / stage.tempo), "%.2f" % ((word.to - at) / stage.tempo),
		str(1 + mark.get("grade", 0) + int(mark.get("tuned", false)) + int(mark.get("held", false))) if mark else "", "%d%%" % (60 + absi(word.id * 7) % 41), "0.00", "TRUE" if row % 5 == 2 else "", NOTES[absi(word.id) % NOTES.size()] if row % 4 == 1 else ""]
	var x := _side()
	for n in values.size():
		var room: float = COLUMNS[n][1]
		if n == 5 and mark:
			c.draw_rect(Rect2(x, y, room - 1, HEAD - 1), pen.tone.lightened(0.25))
		var wide := face.get_string_size(values[n], HORIZONTAL_ALIGNMENT_LEFT, -1, 13).x
		var from := x + 3 if n in [2, 9] else x + room - 4 - wide
		if x + room <= body.size.x + 60:
			c.draw_string(face, Vector2(from, y + 13), values[n], HORIZONTAL_ALIGNMENT_LEFT, room - 3 if n in [2, 9] else -1, 13, pen.ink)
		x += room
	if row == _row - 1:   # The cell that is selected has a thick frame with a corner to pull.
		var r := Rect2(_side() + COLUMNS[0][1] + COLUMNS[1][1] - 2, y - 2, COLUMNS[2][1] + 2, HEAD + 2)
		for k in 2:
			pen.edge(c, r.grow(-k), Color.BLACK, Color.BLACK)
		c.draw_rect(Rect2(r.end - Vector2(3, 3), Vector2(5, 5)), pen.paper)
		c.draw_rect(Rect2(r.end - Vector2(2, 2), Vector2(4, 4)), Color.BLACK)

func _formula(c: CanvasItem) -> void:
	var y := _head()
	var row := maxi(1, _row) + 1
	pen.edge(c, Rect2(BORDER, y, 72, 19), pen.shade, pen.white)
	c.draw_rect(Rect2(BORDER + 1, y + 1, 70, 17), pen.paper)
	pen.say(c, Vector2(BORDER + 26, y + 4), "C%d" % row)
	pen.icon(c, "fx", Vector2(BORDER + 76, y + 2))
	c.draw_rect(Rect2(BORDER + 95, y, size.x - 2 * BORDER - 95, 19), pen.shade)
	c.draw_rect(Rect2(BORDER + 96, y + 1, size.x - 2 * BORDER - 97, 17), pen.paper)
	pen.say(c, Vector2(BORDER + 101, y + 4), "=SING(A%d:E%d)" % [row, row])

func _draw_chart(c: CanvasItem) -> void:
	var r := _place(size)
	if r.size.y < 30:
		return
	r = Rect2(r.position.round(), r.size.round())
	c.draw_rect(r, pen.white)
	pen.edge(c, r, Color.BLACK, Color.BLACK)
	var plot := r.grow(-4)
	c.draw_rect(plot, pen.tone.darkened(0.80))
	for k in range(1, 5):
		c.draw_rect(Rect2(plot.position.x, plot.end.y - roundf(plot.size.y * k / 5.0), plot.size.x, 1), pen.tone.darkened(0.66))
	var step_ := plot.size.x / STEPS
	var deep_ := roundf(step_ * 0.24)
	var full := plot.size.y - deep_ - 4
	for k in STEPS:
		var tall := roundf(clampf(_high[k], 0.02, 1.0) * full)
		var x := roundf(plot.position.x + k * step_ + step_ * 0.10)
		var wide := roundf(step_ * 0.56)
		var y := plot.end.y - tall
		var now := k == _last and lane.heat > 0.3
		var tone := pen.tone.darkened(0.30 if now else 0.52)
		c.draw_rect(Rect2(x, y, wide, tall), tone)
		c.draw_colored_polygon(PackedVector2Array([Vector2(x, y), Vector2(x + deep_, y - deep_), Vector2(x + wide + deep_, y - deep_), Vector2(x + wide, y)]), tone.lightened(0.22))
		c.draw_colored_polygon(PackedVector2Array([Vector2(x + wide, y), Vector2(x + wide + deep_, y - deep_), Vector2(x + wide + deep_, plot.end.y), Vector2(x + wide, plot.end.y)]), tone.darkened(0.42))
		pen.edge(c, Rect2(x, y, wide + 1, tall), Color.BLACK, Color.BLACK)
	for k in 8:   # It is selected, so it has handles.
		var spot: Vector2 = [Vector2(0, 0), Vector2(0.5, 0), Vector2(1, 0), Vector2(0, 0.5), Vector2(1, 0.5), Vector2(0, 1), Vector2(0.5, 1), Vector2(1, 1)][k]
		c.draw_rect(Rect2((r.position + r.size * spot - Vector2(3, 3)).round(), Vector2(6, 6)), Color.BLACK)

func before(c: CanvasItem) -> void:
	_formula(c)

func mouse() -> String: return "point"
func mouse_to() -> Vector2:
	var r := inside(size)
	return r.position + Vector2(_side() + 34 + 38 + 70 + 16 * sin(stage.beat * PI / 2), HEAD * (1.5 if home.size.y < 300 else 3.5))
