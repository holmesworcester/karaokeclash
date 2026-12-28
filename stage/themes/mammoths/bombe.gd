extends "res://themes/mammoths/plate.gd"
## Fig. 3. The codebreaking machine of 1940. Thirty-six columns of three drums: the top ones run, the middle ones
## step once for each of their turns, and the bottom ones once for each turn of those. All drums of a row go together.
## Every word is a plug that goes in. When a line is complete the whole wall stops dead, and somebody has to think.

const MID := -112.0            ## Of the cabinet.
const FIRST := MID - 108.6     ## The first column of drums.
const NEXT := 17.4             ## From drum to drum.
const SIDE := MID + 122.0      ## Where it is cut open.
const PANEL := Vector2(92, -92)
const PIN := 13.0              ## From socket to socket.
const LEVER := Vector2(150, -4)
const FAST := 1.0              ## Turns of a top drum in a beat, near enough, while somebody sings.
const SLOW := 0.35             ## The part of that which it does by itself.
const TAPE := Vector2(-344, -14)
const GLASS := Vector2(-292, -92)      ## Three drums of one column, seen large.

var _run := 193.4              ## Turns of the top drums.
var _speed := 0.0
var _stopped := false
var _think := 0.0              ## Seconds since it stopped.
var _pulled := 9.0             ## Seconds since the lever.
var _plugs: Array[Vector2i] = []
var _word := ""                ## What the tape says in the end, and
var _said := 99.0              ## how long it has had for it.

func set_up() -> void:
	captions = ["Fig. 3.  The codebreaker. 108 drums try 17,576 positions, and the mammoth tries to be patient.", "Fig. 3b.  When everything stops, that is the answer.", "Fig. 3c.  One turn of the middle drum takes 26 of the top one. The lowest is in no hurry.", "Fig. 3d.  The wiring at the back is quite simple, and nobody goes there."]
	beast.flip = -1.0
	beast.wears = ["phones"]
	hire(36, 46, "note", "note")
	hire(300, 292, "sweep", "oil")
	label = 60.0
	dial = Vector2(306, 0)
	steps = [0.70, 0.70, 0.69, 0.68]
	sky = [0.92]

func forget() -> void:
	super()
	_plugs.clear()
	_word = ""

static func at_row(k: int) -> float:
	return -143.0 + k * 15 + (k / 3) * 2.5

func machine(delta: float) -> void:
	_pulled += delta
	_said += delta
	var beat: float = stage.tempo * 4            # Beats in a second.
	if _stopped:
		_think += delta
		if _think > 2.0 or ahead < 0.45 or (lane.count > 0 and lane.count < 3):
			_stopped = false
			_pulled = 0.0
	var want := 0.0 if _stopped else (0.12 + 0.88 * smoothstep(0.1, 0.6, lane.heat)) * lerpf(SLOW, 1.0, smoothstep(0.05, 0.4, voice)) * FAST * beat
	_speed = 0.0 if _stopped else lerpf(_speed, want, 1 - exp(-delta * 7))
	_run += _speed * delta
	if hit >= 0 and since < 0.4 and _said > 0.3 and _word != _now():
		_word = _now()
		_said = 0.0
		_plug()
	if not _stopped and _pulled > 1.0 and hit >= 0 and hits[hit].last and lane.lines[hits[hit].line].to <= stage.bar and since < 2.5 and ahead > 0.9:
		_stopped = true
		_run = floorf(_run) + minf(roundf(fposmod(_run, 1.0) * 26), 23) / 26       # On a letter.
		_think = 0.0
	_feel(delta)

func _now() -> String:
	var line: Dictionary = lane.lines[hits[hit].line]
	for it in line.words:
		if absf(it.from - hits[hit].at) < 0.001:
			return it.text
	return ""

func _plug() -> void:
	if _plugs.size() >= 12:
		_plugs = _plugs.slice(6)
	for k in 30:
		var it := Vector2i(randi() % 3, randi() % 7)
		if it not in _plugs:
			_plugs.append(it)
			return

func _socket(it: Vector2i) -> Vector2:
	return PANEL + Vector2(it) * PIN

func _feel(delta: float) -> void:
	var it := beast
	var asleep := 1 - smoothstep(0.02, 0.35, lane.heat)
	var busy := 1 - asleep
	it.at = Vector2(232, 0)
	var goal: Vector2 = _socket(_plugs[-1]) + Vector2(13, 2) if _plugs else PANEL + Vector2(44, 40)
	if _stopped:
		goal = LEVER + Vector2(8, -52) if _think > 1.2 else Vector2(172, -26 - 4 * sin(_think * 5))
	elif _pulled < 0.35:
		goal = _knob()
	elif asleep > 0.5:
		goal = Vector2(174, -34 - 22 * smoothstep(0.4, 0.9, sin(stage.clock * 0.6)))       # A cup of tea.
	else:
		goal += Vector2(30, 6) * smoothstep(0.35, 0.8, since)
	it.grip = goal if it.grip == Vector2.INF else it.grip.lerp(goal, 1 - exp(-delta * 16))
	it.firm = 1.0
	it.holds = "cup" if asleep > 0.6 else ""
	it.trunk = Mammoth.mixed(Mammoth.REACH, Mammoth.DOZE, asleep)
	it.lid = 0.25 * busy + 0.95 * asleep + 0.35 * float(_stopped)
	it.look = it.look.lerp(Vector2(1.0, -0.9) if _stopped else Vector2(0.9, 0.2), 1 - exp(-delta * 9))
	it.nod = 0.15 * asleep - 0.12 * float(_stopped) + 0.05 * busy * float(not _stopped) * cos(stage.bar * 4 * TAU)
	it.worry = 0.5 * float(_stopped)
	it.mouth = 0.4 * voice

func _knob() -> Vector2:
	return LEVER + Vector2(0, -45).rotated(_tilt())

func _tilt() -> float:
	return lerpf(0.5, -0.45, smoothstep(0, 0.22, _pulled)) if not _stopped else 0.5

## The wall trembles while it runs. When it stops there is one jolt, and then nothing moves at all.
func _shake() -> Vector2:
	if _stopped:
		return Vector2(2.4 * exp(-_think * 14) * cos(_think * 40), 0)
	return Vector2(0.35 * sin(stage.clock * 61), 0.25 * sin(stage.clock * 47)) * minf(1.0, 0.3 * _speed + voice)

func far_side(pen: Pieces) -> void:
	var off := _shake()
	pen.put("works", Pieces.place(Vector2(SIDE, 0) + off))
	_gears(pen)
	pen.put("cabinet", Pieces.place(Vector2(MID, 0) + off))
	var column: int = hash(_word) % 12
	var turns := _turns()
	var pale := 0.40 * smoothstep(0.0, 0.25, _think) * float(_stopped)          # Then only the answer counts.
	var kick := exp(-_said * 5) * float(not _stopped)
	for k in 9:
		for n in 12:
			var now := kick if n == column else 0.0
			pen.put("rotor", Pieces.place(Vector2(FIRST + n * NEXT, at_row(k)) + off, turns[k % 3] - TAU * now, Vector2.ONE * (1 + 0.12 * now)), Color(maxf(0.8 * now, 0.75 * glow), 0, pale, 1))
	for k in 3:                                  # The indicator drums at the end of the middle bank.
		pen.put("rotor", Pieces.place(Vector2(MID + 111, at_row(3 + k)) + off, turns[k]), Pieces.lit(0.8 * float(_stopped)))
	pen.put("glass", Pieces.place(GLASS))
	for k in 3:
		var spot := GLASS + Vector2(0, 42 * (k - 1))
		pen.put("dial", Pieces.place(spot), Pieces.lit(0.5 * glow))
		pen.put("hand", Pieces.place(spot, turns[k]))
	pen.put("sockets", Pieces.place(PANEL))

## How the drums of a column stand. The next one steps while this one passes its mark.
func _turns() -> Array:
	var tick := floorf(_run) + smoothstep(0.90, 1.0, fposmod(_run, 1.0))
	var slow := floorf(tick / 26) + smoothstep(25.0, 26.0, fposmod(tick, 26.0))
	return [_run * TAU, tick * TAU / 26, slow * TAU / 26]

## The motor's upright shaft turns one level shaft for each bank, through bevels.
func _gears(pen: Pieces) -> void:
	var x := SIDE + 42
	pen.line("pole", PackedVector2Array([Vector2(x, -150), Vector2(x, 10)]), 16, _run * 16)
	for b in 3:
		var y := at_row(b * 3 + 1)
		pen.line("pole", PackedVector2Array([Vector2(SIDE, y), Vector2(x - 6, y)]), 16, _run * 16, 0.8)
		pen.put("gear12", Pieces.place(Vector2(x, y), 0, Vector2(0.95, 0.24)))
		pen.put("gear12", Pieces.place(Vector2(SIDE + 24, y), 0, Vector2(0.24, 0.9)))
		pen.put("gear15", Pieces.place(Vector2(SIDE + 11, y + 14), _run * TAU, Vector2.ONE * 0.45), Pieces.far(0.2))

func near_side(pen: Pieces) -> void:
	for n in 9:                                 # Plaited cables, hanging from the machine to the panel.
		var a := Vector2(SIDE + 8 + n * 6.5, -132 + (n * 37) % 90)
		var b := _socket(Vector2i(n % 3, (n * 5) % 7)) + Vector2(-4, 0)
		_cable(pen, a, b, 16 + (n * 13) % 22, Pieces.far(0.1))
	for n in _plugs.size():
		var spot := _socket(_plugs[n])
		var late := smoothstep(0.10, 0.0, _said) if n == _plugs.size() - 1 else 0.0
		spot += Vector2(20 * late, 0)
		_cable(pen, spot + Vector2(12, 2), Vector2(136 + (n * 7) % 16, -2), 10.0 + n % 4 * 5, Pieces.lit(0.5))
		pen.put("plug", Pieces.place(spot), Pieces.lit(0.4 * exp(-_said * 4) * float(n == _plugs.size() - 1)))
	pen.put("lever", Pieces.place(LEVER, _tilt()))
	beast.draw(pen)
	pen.slip(TAPE, 116)
	if _stopped:
		for k in 3:
			pen.slip(_answer(k), 20)

## Where the letter of an indicator drum is held up.
func _answer(k: int) -> Vector2:
	return Vector2(SIDE + 6, at_row(3 + k))

func _cable(pen: Pieces, a: Vector2, b: Vector2, sag: float, tint: Color) -> void:
	var path := PackedVector2Array()
	for k in 9:
		var t := k / 8.0
		path.append(a.lerp(b, t) + Vector2(0, sag * 4 * t * (1 - t)))
	pen.line("rope", path, 48, 0, 0.8, tint)

## Nonsense runs over the tape until the word is out. It is never ahead of the singer.
func pencil(pen: Pieces) -> void:
	var known := int(_said / 0.05) if _word else 0
	var out := ""
	for k in 9:
		if known > 9 and k >= _word.length():
			break
		if k < known and k < _word.length():
			out += _word[k].to_upper()
		else:
			var spin_ := 0 if _stopped else int(stage.clock * (4 + 8 * lane.heat))
			out += char(65 + absi(hash([k, spin_])) % 26)
	pen.write(type.font, out, TAPE + Vector2(8, 4), 11, Pieces.INK)
	pen.stroke(PackedVector2Array([GLASS + Vector2(26, -14), Vector2(FIRST - 9, at_row(1))]), 0.7)
	if _stopped:
		var turns := _turns()
		for k in 3:
			var letter := char(65 + posmod(roundi(turns[k] / TAU * 26), 26))
			pen.write(type.font, letter, _answer(k) + Vector2(10 - pen.long(type.font, letter, 13) / 2, 4.6), 13, Pieces.INK)
		pen.circle(Vector2(MID + 111, at_row(4)), Vector2(12, 27), smoothstep(0.15, 0.6, _think), 0.85)
