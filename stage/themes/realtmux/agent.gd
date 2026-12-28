extends RefCounted
## One coding agent at work. Layout, marks and color numbers are those of a recorded session, see NOTES.md.

const SPINNER := "·✢*✶✻✽✻✶*✢"
const PATIENCE := 6       ## Beats that a question stays up while somebody sings,
const LONG := 32          ## and while nobody does.
const KEEP := 12.0        ## Seconds that a verb of the spinner is on show at least, before a new turn brings another.
const READ := 5           ## Under a large window a finished step stays for this many more beats or words, and one more for each row.

var ink
var cols := 87
var tall := 24
var steps := []
var verbs := []
var place := ""
var asking := false
var singing := false
var covered := false      ## A large window floats over this pane.
var fresh := true         ## Something other than the spinner has changed.
var _next := 0
var _log := []            ## Every row that has been printed, as runs.
var _coming := []         ## Rows on their way, one a beat.
var _step := 0            ## The row where the latest step begins.
var _stay := 0
var _head = null          ## The tool that is running, for its dot.
var _question := []
var _picked := 0
var _choices := []        ## [row in the question, its runs when chosen, its runs when not].
var _answer := []
var _held := 0
var _typing := ""
var _typed := 0.0
var _since := 0.0
var _tokens := 40.0
var _clock := 0.0
var _verb := 0
var _spun := 0.0          ## Seconds that this verb has been on show.
var _s := {}

func _init(ink_, session: Dictionary, start: int) -> void:
	ink = ink_
	steps = session.steps
	verbs = session.verbs
	place = session.window
	for name_ in ["plain", "gray", "dim", "white"]:
		_s[name_] = ink.style(name_)
	_s.bold = ink.style("plain", 0, true)
	_next = start
	_since = start * 7.0

func fit(cols_: int, tall_: int) -> void:
	cols = cols_
	tall = tall_
	fresh = true

## Work through steps unseen, up to a question.
func rehearse() -> void:
	while _log.size() < 40 or not asking:
		if asking:
			_close()
		_typed = 1e9
		advance()

## One beat, or one word that landed.
func advance() -> void:
	fresh = true
	if asking:
		_held += 1
		if _held >= (PATIENCE if singing else LONG):
			_close()
		return
	if _typing:
		if _typed >= _typing.length():
			_blank()
			_stay = READ
			for k in _wrap(_typing, cols - 4).size():
				_log.append(["❯ " if k == 0 else "  ", ink.style("gray", 236), _wrap(_typing, cols - 4)[k] + " ", ink.style(231, 236)])
			_typing = ""
			_turn()
		return
	if _coming:
		_log.append(_coming.pop_front())
		if not _coming and _head:
			_head[1] = ink.style(114)
			_head = null
		if not _coming:
			_stay = READ + _log.size() - _step
	elif _stay > 0 and covered:
		_stay -= 1
	else:
		_take(steps[_next % steps.size()])
		_next += 1
	if _log.size() > 90:
		_step -= _log.size() - 60
		_log = _log.slice(-60)

func _blank() -> void:
	if _log and _log[-1]:
		_log.append([])
	_step = _log.size()

func _take(step: Array) -> void:
	match step[0]:
		"you":
			_typing = step[1]
			_typed = 0.0
		"say":
			_blank()
			var rows := _wrap(step[1], cols - 5)
			for k in rows.size():
				_coming.append(["● " if k == 0 else "  ", _s.plain, rows[k], _s.plain])
			_log.append(_coming.pop_front())
			_stay = READ + rows.size()
		"run":
			_tool(step[1])
			for k in step[2].size():
				_coming.append(["  ⎿  " if k == 0 else "     ", _s.gray, step[2][k], _s.gray if step[2][k].begins_with("…") else _s.plain])
		"edit":
			_tool("Update(%s)" % step[1])
			_coming.append(["  ⎿  ", _s.gray, step[2], _s.plain])
			for it in step[3]:
				var ground := ink.NAMES.get({"+": "added", "-": "removed"}.get(it[0], "ground")) as int
				_coming.append(["      ", _s.plain, "%3d %s" % [it[1], it[0]], ink.style({"+": 114, "-": 211}.get(it[0], 244), ground), (" " + it[2]).rpad(cols - 16), ink.style("plain", ground)])
		"ask":
			_ask(step)
		"allow":
			_allow(step)

func _tool(call: String) -> void:
	_blank()
	var cut := call.find("(")
	_head = ["● ", _s.gray, call.substr(0, cut), _s.bold, call.substr(cut), _s.plain]
	_log.append(_head)

func _ask(step: Array) -> void:
	var blue: int = ink.style(153)
	_question = [["─".repeat(cols), _s.plain], ["  Ask ", _s.bold, "· ", _s.gray, step[1], _s.plain], []]
	for row in _wrap(step[2], cols - 8):
		_question.append(["  │ ", _s.dim, row, _s.plain])
	_question.append([])
	_choices = []
	for k in step[3].size() + 1:
		var last: bool = k == step[3].size()
		var name_: String = "Type something else" if last else step[3][k][0]
		var number := "%d. " % (k + 1)
		_choices.append([_question.size(), ["  ❯ ", blue, number, _s.gray, name_, blue], ["    ", _s.plain, number, _s.gray, name_, _s.gray if last else _s.plain]])
		_question.append([])
		if not last:
			for row in _wrap(step[3][k][1], cols - 12):
				_question.append(["       " + row, _s.gray])
			_question.append([])
	_question.append(["  ↑/↓ to navigate · enter to select · esc to cancel", _s.gray])
	_answer = [["● ", _s.plain, "You answered:", _s.plain], ["  ⎿  ", _s.gray, "%s → %s" % [step[1], step[3][int(step[4])][0].trim_suffix(" (Recommended)")], _s.plain]]
	_open(int(step[4]))

func _allow(step: Array) -> void:
	var blue: int = ink.style(153)
	var dots := ["╌".repeat(cols), ink.style(239)]
	_question = [["─".repeat(cols), blue], [" Bash command", _s.bold], [" " + step[2], _s.gray], dots]
	for row in step[1]:
		_question.append([" │ ", _s.dim, row, _s.gray if row.begins_with("#") else _s.plain])
	_question.append_array([dots, [" Do you want to proceed?", _s.plain]])
	_choices = []
	var names := ["Yes", "Yes, and always allow access to themes/" + place, "Yes, and switch to auto mode · auto mode handles these prompts for you", "No"]
	for k in names.size():
		_choices.append([_question.size(), [" ❯ ", blue, "%d. " % (k + 1), _s.gray, names[k], blue], ["   ", _s.plain, "%d. " % (k + 1), _s.gray, names[k], _s.plain]])
		_question.append([])
	_question.append_array([[], [" tab to amend · ctrl+x r to report unwanted prompt · esc to cancel", _s.gray]])
	_answer = []
	_open(0)

func _open(pick: int) -> void:
	_blank()
	asking = true
	_held = 0
	_picked = pick
	_choose(0)

func _choose(k: int) -> void:
	for n in _choices.size():
		_question[_choices[n][0]] = _choices[n][1 if n == k else 2]
	fresh = true

func _close() -> void:
	asking = false
	_question = []
	_step = _log.size()
	_log.append_array(_answer)
	_stay = _answer.size()
	_turn()
	fresh = true

func _turn() -> void:
	_since = 0.0
	if _spun > KEEP:
		_verb += 1
		_spun = 0.0

## Somebody starts to sing: the question has its answer, and the work goes on.
func wake() -> void:
	if asking and _held > 1:
		_close()

func tick(delta: float, beat: float, moving: bool) -> void:
	_clock += delta
	if moving:
		_since += delta
		_spun += 0.0 if asking or _typing else delta
		_tokens += delta * (210 if singing else 40)
	if _typing and _typed < _typing.length():
		_typed += delta * 46
		fresh = true
	if asking and _held > 0 and moving:   # Somebody can't make up their mind.
		var walk := [0, 1, 2, 1, 0, 1, 2, 3, 2, 1]
		_choose(_picked if _held >= (PATIENCE if singing else LONG) - 1 else walk[int(beat / 2) % walk.size()] % _choices.size())

## What the screen shows now, as rows of cells.
func screen() -> Array:
	fresh = false
	if asking:
		return _full(_question).map(func(runs): return ink.row(runs, cols))
	var foot := _workbench()
	var room := maxi(0, tall - foot.size())
	var rows := _log.slice(maxi(_step, _log.size() - room)) if covered else _log.slice(-room) if room else []
	var gap := []
	gap.resize(room - rows.size())
	gap.fill([])
	# Under a large window only the top of the pane shows, so the step at hand begins there.
	return ((rows + gap if covered else gap + rows) + foot.slice(-tall)).map(func(runs): return ink.row(runs, cols))

## A question has the pane to itself, with its hint on the last row, so that both show around a window.
func _full(rows: Array) -> Array:
	var gap := []
	gap.resize(maxi(0, tall - rows.size()))
	return (rows.slice(0, -1) + gap.map(func(_n): return []) + rows.slice(-1)).slice(0, tall)

func _workbench() -> Array:
	var rule := ["─".repeat(cols), ink.style(244)]
	var line := ["❯ ", _s.gray]
	if _typing:
		line.append_array([_typing.substr(0, int(_typed)).right(cols - 5), _s.plain])
	line.append_array([" ", ink.style("ground", "plain") if fmod(_clock, 1.0) < 0.6 else _s.plain])
	return [[], _spinner(), [], rule, line, rule, ["  ⏸ manual mode on", _s.gray, " · esc to interrupt · ← 3 agents" if not _typing else " · ? for shortcuts · ← 3 agents", _s.gray]]

## The verb with a light running through it, as on the real thing.
func _spinner() -> Array:
	if _typing:
		return []
	var verb: String = verbs[_verb % verbs.size()] + "…"
	var light := int(_clock * 14) % (verb.length() + 14) - 3
	var a := clampi(light, 0, verb.length())
	var b := clampi(light + 3, 0, verb.length())
	var warm: int = ink.style(174)
	var count := "%.1fk" % (_tokens / 1000) if _tokens >= 1000 else str(int(_tokens))
	return [SPINNER[int(_clock * 8) % SPINNER.length()] + " " + verb.substr(0, a), warm, verb.substr(a, b - a), ink.style(216), verb.substr(b), warm,
		" (%s · ↓ %s tokens)" % ["%dm %ds" % [int(_since) / 60, int(_since) % 60] if _since >= 60 else "%ds" % int(_since), count], _s.gray]

func _wrap(text: String, wide: int) -> Array:
	var rows := [""]
	for word in text.split(" "):
		if rows[-1] and rows[-1].length() + 1 + word.length() > wide:
			rows.append("")
		rows[-1] += (" " if rows[-1] else "") + word
	return rows
