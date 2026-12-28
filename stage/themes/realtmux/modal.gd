extends "res://themes/realtmux/pane.gd"
## A tmux popup over an agent, with a session of its own in it: somebody sings, and the status line says how.
## It is large while there are words to read and small in between, and it changes at once, as popups do.

const Ways := preload("res://themes/realtmux/ways.gd")
const Lane := preload("res://core/lane.gd")
const IDLE := "·✢*✶✻✽✻✶*✢"
const BLOOM := "·✢✳✶✻✽"   ## The asterisk opens with the voice.
const LOGO := ["   ▟██▙   ", "   ▜██▛   ", "    ▐▌    "]   ## A microphone.
const TITLES := ["lady in red", "black and yellow", "green velvet", "blue babadee"]   ## In the order of the mics.
const VOICES := ["Alto", "Tenor", "Soprano", "Baritone"]
const KEEP := 8.0          ## Seconds that a word for the singing stays at least. Then it waits for a new line.
const FOOT := 44           ## Letters in the longest status line.

var kind := 0
var large := Rect2i()      ## In cells. The words belong to this one.
var small := Rect2i()
var big := false
var text                   ## The type of the words, which the status line shares.
var _cell := Vector2(11, 22)
var _status := Control.new()
var _runs := []
var _px := 27
var _s := {}
var _pair := ["", ""]
var _picks := 0
var _held := 0.0
var _line := -1
var _sung := 0.0
var _notes := 0            ## Had landed before this turn.
var _done := ""
var _at := ""              ## When that was.
var _clock := 0.0

func _init(ink_, kind_: int, text_) -> void:
	super(ink_)
	kind = kind_
	text = text_
	_picks = kind * 3
	for name_ in ["plain", "gray", "dim", "own"]:
		_s[name_] = ink.style(name_)
	_s.cursor = ink.style("night", "plain")
	_status.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status.draw.connect(func(): text.type(_status, _runs, Vector2.ZERO, _px))
	add_child(_status)

func settle(large_: Rect2i, small_: Rect2i, cell: Vector2) -> void:
	large = large_
	small = small_
	_cell = cell
	spot = Rect2i()

func _quarters() -> int:
	return clampi(mini((large.size.x - 4) * 4 / FOOT, large.size.y * 2 / 5), 4, 16)

## The room for the words, in points. The status line has the rows below.
func page() -> Rect2:
	var foot := ceili(_quarters() / 4.0) + 1
	return Rect2(Vector2(large.position + Vector2i(2, 1)) * _cell, Vector2(large.size - Vector2i(4, 2 + foot)) * _cell)

func follow(lane, stage, reading: bool, delta: float) -> void:
	_clock += delta
	if spot.size == Vector2i.ZERO or big != reading:
		big = reading
		place(large if big else small, _cell, lane.index)
		_px = text.size_for(_quarters())
		_status.visible = big
		_status.position = Vector2(page().position.x, page().end.y + _cell.y) - position
		fill(_frame([]))
	_listen(lane, stage, delta)
	if big:
		_runs = _says(lane, stage)
		_status.queue_redraw()

## The popup's own rows, a few times a second.
func draw_rows(lane, stage) -> void:
	if not big:
		fill(_frame(_idle(lane, stage)))

func _frame(inside: Array) -> Array:
	var w := spot.size.x
	var title := "┌─ %s " % TITLES[kind]
	var rows := [[title + "─".repeat(w - title.length() - 1) + "┐", _s.own]]
	for k in spot.size.y - 2:
		var middle: Array = inside[k] if k < inside.size() else []
		var used := 0
		for n in range(0, middle.size(), 2):
			used += middle[n].length()
		rows.append(["│", _s.own] + middle + [" ".repeat(maxi(0, w - 2 - used)), _s.plain, "│", _s.own])
	rows.append(["└" + "─".repeat(w - 2) + "┘", _s.own])
	return rows.map(func(runs): return ink.row(runs, w, ink.NAMES.night))

func _listen(lane, stage, delta: float) -> void:
	if stage.rate <= 0:
		return
	if lane.state != Lane.SING:
		if _sung > 0:
			_done = "✻ %s for %s" % [_pair[1], _span(_sung)]
			_at = " · done " + _time()
			_sung = 0.0
			_line = -1
		return
	_held += delta
	if _sung == 0:
		_notes = lane.voice.get("landed", 0)
	var turned: bool = lane.line.id != _line
	_line = lane.line.id
	if _sung == 0 or _held > KEEP and turned:
		_pair = Ways.deal()
		_picks += 1
		_held = 0.0
	_sung += delta

## The status line: what the singer is doing, for how long, and how many notes have landed.
func _says(lane, stage) -> Array:
	var own: Color = lane.color.lerp(Color.WHITE, 0.08)
	var gray: Color = text.GRAY
	var room := (large.size.x - 4) * 4 / _quarters()   # In letters.
	if lane.state == Lane.SING:
		var level: float = lane.voice.get("voice", 0.0)
		var sign := BLOOM[clampi(int(level * 7), 0, 5)] if level > 0.1 else IDLE[int(_clock * 8) % IDLE.length()]
		var notes := maxi(0, lane.voice.get("landed", 0) - _notes)
		var tally := _longest([" (%s · ↓ %d notes)" % [_span(_sung), notes], " (%s · ↓ %d)" % [_span(_sung), notes], " (%s)" % _span(_sung)], room - 3 - _pair[0].length())
		return [[sign + " ", own]] + _lit(_pair[0] + "…", own, 0.35 + level * 0.65) + [[tally, gray]]
	if lane.line:
		var word: String = Ways.SOON[(_picks + kind) % Ways.SOON.size()]
		var beats := maxi(1, ceili(lane.to_go * 4))
		return [[IDLE[int(_clock * 8) % IDLE.length()] + " ", own]] + _lit(word + "…", own, 0.35) + [[" (in %d)" % (lane.count if lane.count else beats), gray]]
	return [[_longest([_done + _at, _done], room), gray]] if _done else []

## The first of these that has room, and the last one if none has.
func _longest(ways: Array, room: int) -> String:
	for way in ways:
		if way.length() <= room:
			return way
	return ways[-1]

## A word with a light running through it, as on the real thing. The louder the voice, the brighter the light.
func _lit(word: String, own: Color, much: float) -> Array:
	var at := int(_clock * 14) % (word.length() + 10) - 3
	var a := clampi(at, 0, word.length())
	var b := clampi(at + 3, 0, word.length())
	return [[word.substr(0, a), own], [word.substr(a, b - a), own.lerp(Color.WHITE, much)], [word.substr(b), own]]

func _idle(_lane, stage) -> Array:
	var w := spot.size.x - 2
	var turn := kind + _picks
	var about := ["Karaoke Code v4.0", "%s · Karaoke Max" % VOICES[kind], "~/karaokeclash"]
	var rows := []
	for k in 3:
		rows.append([LOGO[k], _s.own, "  " + about[k], _s.plain if k == 0 else _s.gray])
	rows.append([])
	if _done:
		rows.append([_longest([_done + _at, _done], w), _s.gray])
	else:
		rows.append([IDLE[int(_clock * 8) % IDLE.length()] + " Listening…", _s.own, " (%s)" % _span(_clock), _s.gray])
	rows.append(["  ⎿  Tip: " + Ways.TIPS[turn % Ways.TIPS.size()], _s.gray])
	rows.append(["─".repeat(w), _s.dim])
	var hint: String = "Try \"%s\"" % Ways.TRY[turn % Ways.TRY.size()]
	rows.append(["❯ ", _s.gray, hint[0], _s.cursor if fmod(_clock, 1.0) < 0.6 else _s.dim, hint.substr(1), _s.dim])
	rows.append(["─".repeat(w), _s.dim])
	return rows

func _span(seconds: float) -> String:
	var s := int(seconds)
	return "%dm %ds" % [s / 60, s % 60] if s >= 60 else "%ds" % s

func _time() -> String:
	var now := Time.get_time_dict_from_system()
	return "%d:%02d %s" % [(now.hour + 11) % 12 + 1, now.minute, "PM" if now.hour >= 12 else "AM"]
