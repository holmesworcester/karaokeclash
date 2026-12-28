extends "res://themes/mammoths/plate.gd"
## Fig. 1. The printing press. The mammoth hauls the bar, the bar turns the screw, the screw comes down: one impression
## for every word. After a line the bed rolls out, and the sheet with that line on it goes up to dry.

const MID := -40.0             ## The screw.
const RAIL := -58.0
const TYPE := RAIL - 15.0      ## The face of the type.
const OPEN := 13.0             ## How far the platen rises between two blows.
const BAR := -112.0
const OUT := -128.0            ## The bed when it is rolled out.
const LINE := Vector2(-150, -146)      ## The drying line begins at the left post,
const APART_ := 64.0           ## and a sheet hangs at every step to the left.
const GEAR := Vector2(-250, -24)
const FORME := Vector2(93, 0)  ## The type of this line, stood up to be read.

var _down := 0.0               ## 1 while the platen presses.
var _out := 0.0                ## 1 when the bed is outside.
var _up := 1.0                 ## The latest sheet, on its way from the type to the line.
var _sheets: Array[String] = []        ## What was sung, the latest first.
var _printed := -1             ## The line that was hung up last.
var _evening := false          ## Nobody sings for a while.

func set_up() -> void:
	captions = ["Fig. 1.  The press. One word, one pull, one impression.", "Fig. 1b.  The type is set in mirror writing. The mammoth reads it without difficulty.", "Fig. 1c.  Sheets are hung up to dry. So, in the evening, is the apron."]
	beast.flip = -1.0
	beast.dressed = ["apron"]
	beast.wears = ["paperhat"]
	hire(-205, -176, "note", "pull")
	hire(-300, -290, "sweep", "oil")
	hire(250, 232, "note", "note")
	for side in [-1, 1]:                        # They ink the type between two blows.
		hire(MID + 65 * side, MID + 65 * side, "ink", "ink", RAIL - 3)
		crew[-1].face = -side
	label = -200.0
	dial = Vector2(272, 0)
	steps = [0.72, 0.70, 0.68, 0.66]
	sky = [0.92]

func forget() -> void:
	super()
	_sheets.clear()

func machine(delta: float) -> void:
	var due := smoothstep(0.17, 0.0, ahead)
	var been := 1 - smoothstep(0.07, 0.30, since)
	_down = maxf(due, been)
	_print(delta)
	_feel(delta)
	var evening: bool = lane.state == Lane.REST and lane.to_go / stage.tempo > 3 and (hit < 0 or since > 4)
	if evening != _evening:                     # Then the apron is hung up as well.
		_evening = evening
		beast.dressed = [] if evening else ["apron"]

func open() -> bool:
	return _down < 0.02 and _out < 0.02 and ahead > 0.3

## The bed is out only between two lines, and home again before the next word.
func _print(delta: float) -> void:
	var done: bool = hit >= 0 and hits[hit].last
	var room := since + ahead
	var out := 0.0
	if done and room > 1.0:
		var go := minf(0.45, room * 0.3)
		out = smoothstep(0.28, 0.28 + go, since) * smoothstep(0.16, 0.16 + go, ahead)
	_out = out
	if done and since > 0.28 and room > 1.0 and lane.lines[hits[hit].line].id != _printed:
		var line: Dictionary = lane.lines[hits[hit].line]
		_printed = line.id
		_sheets.push_front(" ".join(line.words.map(func(it): return it.text)))
		_sheets.resize(mini(_sheets.size(), 5))
		_up = 0.0
	_up = minf(1, _up + delta / 0.8)

func _grip() -> Vector2:
	return Vector2(MID + 126 * cos(_angle()), BAR + 4 * _down)

## The bar swings toward us as it is pulled, so its shadow on the page grows.
func _angle() -> float:
	return lerpf(1.02, 0.42, _down)

func _feel(delta: float) -> void:
	var it := beast
	var asleep := 1 - smoothstep(0.02, 0.35, lane.heat)
	var dread := clampf(1 - ahead / 1.6, 0, 1) if lane.count > 0 else 0.0
	var pull := _down * (1 - asleep)
	it.at = Vector2(lerpf(178, 196, pull), 0)
	it.turn = -0.05 * pull
	it.squash = 0.25 * pull
	for k in 4:
		it.feet[k] = Mammoth.STAND[k] + Vector2(9 * pull - 4, 0)
	it.grip = _grip()
	it.firm = lerpf(it.firm, 1.0, 1 - exp(-delta * 6))
	it.trunk = Mammoth.mixed(Mammoth.REACH, Mammoth.HOLD, 0.55)
	it.lid = lerpf(0.30, 0.92, asleep) + 0.35 * pull * (1 - asleep)
	it.look = it.look.lerp(Vector2(0.9, -0.2 + 0.7 * _out), 1 - exp(-delta * 8))
	it.nod = 0.10 * asleep - 0.10 * pull
	it.worry = 0.35 * dread
	it.mouth = 0.5 * voice

func struck(_mark: Dictionary) -> void:
	dust(Vector2(MID, TYPE + 6), 0.5, 58)

func far_side(pen: Pieces) -> void:
	pen.tile("rails", -half, MID + 88, RAIL + 3, 92, 0)
	for x in [-150.0, -255.0, -360.0]:
		pen.put("post", Pieces.place(Vector2(x, 0), 0, Vector2(0.8, 0.24)), Pieces.far(0.4))
	pen.put("gear24", Pieces.place(GEAR, on_worm(GEAR.x, 33.3)))
	pen.put("gear15", Pieces.place(GEAR + Vector2(0, -54.1), mesh(on_worm(GEAR.x, 33.3), GEAR, 33.3, GEAR + Vector2(0, -54.1), 20.8, 15)))
	pen.line("rope", PackedVector2Array([LINE + Vector2(12, 0), LINE + Vector2(-120, 5), Vector2(-half - 10, LINE.y + 1)]), 48, 0, 0.55)
	var off := groan()
	pen.line("thread", PackedVector2Array([Vector2(MID, -236), Vector2(MID, _platen() - 16)]), 48, _down * OPEN)
	pen.put("coffin", Pieces.place(Vector2(MID + OUT * _out, RAIL)), Pieces.lit(0.25 * glow))
	pen.put("platen", Pieces.place(Vector2(MID, _platen()) + off), Pieces.lit(0.5 * glow))
	pen.put("cheeks", Pieces.place(Vector2(MID, 0) + off, 0.004 * off.x))
	for k in mini(3 + grown, 11):
		pen.put("ream", Pieces.place(Vector2(MID + 2.0 * sin(k * 2.4), -k * 6.6), 0.02 * sin(k * 1.7), Vector2(0.9, 0.9)))
	pen.put("bar", Pieces.place(Vector2(MID, BAR + 4 * _down), 0, Vector2(cos(_angle()), 1)))

## The harder somebody sings, the higher the platen goes for the next blow.
func _platen() -> float:
	return TYPE - OPEN * (1 + 0.5 * voice) * (1 - _down)

func _hung(n: int) -> Vector2:
	var late := smoothstep(0, 1, _up)
	var spot := LINE + Vector2(-34 - APART_ * (n - 1 + late), 4 + 2.5 * sin(n * 2.0))
	if n == 0:                                  # It is peeled off the type and carried up.
		return Vector2(MID + OUT, TYPE - 6).lerp(LINE + Vector2(-34, 4), late) + Vector2(0, -16 * sin(PI * late))
	return spot

func near_side(pen: Pieces) -> void:
	for n in _sheets.size():
		pen.put("sheet", _leaf(n))
	if _evening:
		pen.put("apron", Pieces.place(LINE + Vector2(-40 - APART_ * _sheets.size(), 78), 0.03 * sin(stage.clock * 1.3), Vector2.ONE * 0.9))
	beast.draw(pen)
	pen.put("forme", Pieces.place(FORME))

func _leaf(n: int) -> Transform2D:
	var flat := smoothstep(0, 0.6, _up) if n == 0 else 1.0
	return Pieces.place(_hung(n), 0.035 * sin(stage.clock * 1.3 + n * 1.9), Vector2(1, lerpf(0.25, 1, flat)))

func over_soil(pen: Pieces) -> void:
	worm(pen, GEAR.x - 24, GEAR.x + 24)

## Only what has been sung is on a sheet.
func pencil(pen: Pieces) -> void:
	if hit >= 0 and not hits[hit].last and hits[hit].step == 0:
		var way := PackedVector2Array()
		for k in 9:
			way.append(Vector2(MID + 150 + 5 * k, BAR - 22 - 5 * sin(PI * k / 8.0)))
		pen.arrow(way, smoothstep(0, 0.3, since), 0.8 * smoothstep(1.2, 0.8, since))
	for n in _sheets.size():
		if n == 0 and _up < 0.8:
			continue
		var words := _sheets[n].split(" ")
		var high := 6.4 if _rows(pen, words, 6.4).size() <= 4 else 4.9       # A long line is printed smaller.
		var rows_ := _rows(pen, words, high)
		for k in mini(rows_.size(), 5):
			var spot := _hung(n) + Vector2(-pen.long(type.font, rows_[k], high) / 2, 9 + (1.02 + 1.1 * k) * high)
			pen.write(type.font, rows_[k], spot, high, Color(Pieces.INK, 0.9 * (1 - veil_at(spot))))
	var words := _set_so_far()
	var high := 7.4 if _rows(pen, words, 7.4).size() <= 3 else 5.4
	var set_ := _rows(pen, words, high)
	for k in mini(set_.size(), 5):               # From right to left, and every letter the wrong way round.
		pen.write(type.font, set_[k], FORME + Vector2(pen.long(type.font, set_[k], high) / 2, -42 + (1 + 1.08 * k) * high), high, Pieces.INK, true)

## The words of this line that have been sung.
func _set_so_far() -> PackedStringArray:
	var out := PackedStringArray()
	if hit >= 0:
		for it in lane.lines[hits[hit].line].words:
			if it.from <= stage.bar:
				out.append(it.text)
	return out

## Words in rows that fit on a sheet.
func _rows(pen: Pieces, words: PackedStringArray, high: float) -> Array[String]:
	var out: Array[String] = []
	for word in words:
		if out.is_empty() or pen.long(type.font, out[-1] + " " + word, high) > 47:
			out.append(word)
		else:
			out[-1] += " " + word
	return out
