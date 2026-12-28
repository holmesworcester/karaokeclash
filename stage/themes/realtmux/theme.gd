extends "res://core/theme.gd"
## One terminal, four coding agents and a floating window for each singer. Everything is text in cells.

const Ink := preload("res://themes/realtmux/ink.gd")
const Pane := preload("res://themes/realtmux/pane.gd")
const Agent := preload("res://themes/realtmux/agent.gd")
const Modal := preload("res://themes/realtmux/modal.gd")
const Words := preload("res://themes/realtmux/words.gd")
const LINES := 49          ## About as many rows as a terminal has on a screen of this shape.
const TABS := [["themes", "*"], ["game-stage", "-"], ["desk", ""], ["mics", ""]]

var ink: SubViewport
var text: Words
var cell := Vector2(11, 22)
var cols := 174
var lines := 49
var back := Control.new()
var frame: Pane            ## The lines between the panes, and the bar at the bottom.
var panes: Array[Pane] = []
var agents: Array[Agent] = []
var modals: Array[Modal] = []
var lane_of := [0, 0, 0, 0]
var active := 0
var over: Control
var _turn := 0

func _ready() -> void:
	handoffs = false   # The lit border moves to the next pane, as in tmux.
	big_face = "JetBrainsMonoNLBold"
	text = Words.new(face(big_face), face("JetBrainsMonoNL"), face("NotoSansSymbols2"))
	ink = Ink.new(face("JetBrainsMonoNL"), face(big_face), face("NotoSansSymbols2"))
	add_child(ink)
	var layer := CanvasLayer.new()
	layer.layer = -10
	add_child(layer)
	layer.add_child(back)
	frame = Pane.new(ink)
	back.add_child(frame)
	var sessions: Array = JSON.parse_string(FileAccess.get_file_as_string("res://themes/realtmux/sessions.json"))
	for k in 4:
		panes.append(Pane.new(ink))
		back.add_child(panes[k])
		agents.append(Agent.new(ink, sessions[k], 3 * k))
	for k in 4:
		modals.append(Modal.new(ink, k, text))
		back.add_child(modals[k])
	over = sheet(5, _over)
	words_on_top()

func new_song() -> void:
	arranged()

func arranged() -> void:
	var high: float = stage.size.y / LINES
	if high >= 16:   # Whole points, or the letters blur.
		high = floorf(high / 2) * 2
	cell = Vector2(high / 2, high)
	text.cell = cell
	cols = int(stage.size.x / cell.x)
	lines = int(stage.size.y / cell.y)
	ink.bake(cell)
	ink.mix(stage.lanes)
	var left := cols / 2
	var top := (lines - 1) / 2
	for k in 4:
		var box := Rect2i(k % 2 * (left + 1), k / 2 * (top + 1), left if k % 2 == 0 else cols - left - 1, top if k < 2 else lines - top - 2)
		lane_of[k] = _owner(Vector2(box.get_center()) * cell)
		panes[k].place(box, cell, lane_of[k])
		agents[k].fit(box.size.x, box.size.y)
		if agents[k]._log.is_empty():
			agents[k].rehearse()
	frame.place(Rect2i(0, 0, cols, lines), cell, lane_of[0])
	for i in 4:
		modals[i].visible = rects.has(i)
		if rects.has(i):
			_float(i)
	_rule()

func _owner(at_: Vector2) -> int:
	for i in rects:
		if rects[i].has_point(at_):
			return i
	return rects.keys()[0] if rects else 0

## Where a window floats, large and small. The question under it shows above and beside it.
func _float(i: int) -> void:
	var r: Rect2 = rects[i]
	var room := Rect2i(Vector2i((r.position / cell).round()), Vector2i((r.size / cell).floor()))
	var wide := room.size.x > cols * 0.7
	var tall := room.size.y > lines * 0.7
	var big := Vector2i(room.size.x - (22 if wide else 4), room.size.y - (13 if tall else 5))
	var little := Vector2i(48, 11)
	var x := 11 if wide else 2
	var large := Rect2i(room.position + Vector2i(x, room.size.y - big.y - (4 if tall else 1)), big)
	var small := Rect2i(room.end - little - Vector2i(6 + 2 * (i % 2), 3 if i < 2 else 4), little)
	modals[i].settle(large, small, cell)

## Borders as tmux draws them: the ones around the active pane are lit.
func _rule() -> void:
	var left := cols / 2
	var top := (lines - 1) / 2
	var plain: int = Ink.style("dim", "deep")
	var lit: int = Ink.style("own", "deep", true)
	var mine := lane_of.find(active)
	var rows := []
	for y in lines - 1:
		if y == top:
			var a: Array = ["─".repeat(left), lit if mine >= 0 and mine % 2 == 0 else plain, "┼", lit, "─".repeat(cols - left - 1), lit if mine % 2 == 1 else plain]
			rows.append(ink.row(a, cols))
		else:
			rows.append(ink.row([" ".repeat(left), plain, "│", lit if (mine < 2) == (y < top) else plain], cols))
	rows.append(ink.row(_status(), cols, Ink.NAMES.bar))
	frame.material.set_shader_parameter("lane", active)
	frame.fill(rows)

func _status() -> Array:
	var white: int = Ink.style("white")
	var runs := ["[karaoke] ", white]
	for k in TABS.size():
		runs.append_array(["%d:%s%s " % [k + 1, TABS[k][0], TABS[k][1] if TABS[k][1] else " "], white])
	var now := Time.get_datetime_dict_from_system()
	var clock := "%02d:%02d %02d-%s" % [now.hour, now.minute, now.day, ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][now.month - 1]]
	var used := 0
	for k in range(0, runs.size(), 2):
		used += runs[k].length()
	return runs + [" ".repeat(maxi(0, cols - used - clock.length())), white, clock, white]

func on_beat(beat: int) -> void:
	for k in 4:
		if agents[k].singing or (beat + k) % 2 == 0:
			agents[k].advance()

func landed(lane: Lane, _mark: Dictionary) -> void:
	for k in 4:
		if lane_of[k] == lane.index and not agents[k].asking:
			agents[k].advance()

func tick(delta: float) -> void:
	_turn += 1
	for k in 4:
		var lane = stage.lanes[lane_of[k]]
		var sings: bool = lane.state == Lane.SING and rects.has(lane_of[k])
		if sings and not agents[k].singing:
			agents[k].wake()
		agents[k].singing = sings
		agents[k].covered = rects.has(lane_of[k]) and _reads(lane)
		agents[k].tick(delta, stage.beat, stage.rate > 0)
		if agents[k].fresh or (_turn + k) % 4 == 0:
			panes[k].fill(agents[k].screen())
	for i in rects:
		var lane = stage.lanes[i]
		if lane.state == Lane.SING and lane.line.get("entry", false) and active != i:
			active = i
			_rule()
		modals[i].follow(lane, stage, _reads(lane), delta)
		if (_turn + i) % 6 == 0:
			modals[i].draw_rows(lane, stage)
	if _turn % 600 == 1:
		_rule()
	over.queue_redraw()

## Its window is large while there is something to read, and from a moment before.
func _reads(lane) -> bool:
	for it in lane.lines:
		if stage.bar > it.at - 0.2 and stage.bar < it.until + 0.1:
			return true
	return false

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return modals[i].page().get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color.lerp(Color.WHITE, 0.08) if pair.is_empty() else pair[1]
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.25), lit = tone, rim = Color(lane.color * 0.07, 1)}
	text.read(canvas, lane, stage, modals[i].page(), int(minf(rect.size.y * 0.16, rect.size.x * 0.066)), look, alpha)

## The title, as a command in a popup over all the others, with the artist as its answer.
func _over(canvas: Control) -> void:
	if title_card() < 0.5:
		return
	var quarters := 16
	while quarters > 6 and text.width(stage.song.title, text.size_for(quarters)) > stage.size.x * 0.62:
		quarters -= 1
	var px := text.size_for(quarters)
	var tall := 2 * text.step(px)
	var title := [["❯ ", Words.GRAY], ["/sing ", Color.WHITE], [stage.song.title, Color.WHITE]]
	var wide: float = text.width("❯ /sing " + stage.song.title, px) + 4 * cell.x
	var size := (Vector2(wide, tall * 2.2) / cell).ceil() * cell + 2 * cell
	var box := Rect2(((stage.size - size) / 2 / cell).round() * cell, size)
	canvas.draw_rect(box, Color("0c0c0d"))
	canvas.draw_rect(box.grow_individual(-cell.x / 2, -cell.y / 2, -cell.x / 2, -cell.y / 2), Color("dedede"), false, maxf(1, roundf(cell.y / 14)))
	var at := box.position + cell * Vector2(2, 1)
	canvas.draw_rect(Rect2(at, Vector2(wide - 2 * cell.x, tall)), Color("303030"))
	text.type(canvas, title, at, px)
	if stage.song.artist:
		text.type(canvas, [["  └  " + stage.song.artist, Words.GRAY]], at + Vector2(0, tall * 1.25), text.size_for(maxi(4, quarters / 2)))
