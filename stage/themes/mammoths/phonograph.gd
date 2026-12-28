extends "res://themes/mammoths/plate.gd"
## Fig. 2. The phonograph. The record is of stone, the needle is a tusk, and the sound goes through the mammoth and out
## of the horn. After a line the record is changed. At rest the mammoth rides round on it, asleep.

const DISC := Vector2(20, -42)
const LARGE := 0.86            ## The record.
const FLAT := 0.235            ## How much of a circle's depth one sees.
const THROAT := Vector2(74, -98)
const BIG := 1.10
const MOUTH := THROAT + Vector2(-255, 6) * BIG        ## Its middle. It is turned toward us, 84 high to either side.
const SEAT := 184.0
const LENS := Vector2(296, -62)
const GEAR := Vector2(-84, -24)
const CRANE := -226.0          ## Where its rope begins.
const FORK := -48.0            ## What holds the horn up.
const BARS := 2.0              ## To one turn of the record.
const PAST := 48               ## How many moments of the voice the groove shows.

var _turned := 0.0
var _was := 0.0                ## The bar, a moment ago.
var _lifted := 1.0             ## The needle.
var _ride := 1.0               ## 1 when the mammoth is on the record.
var _lie := 0.0                ## 1 when it lies there.
var _change := 0.0             ## Seconds since the record began to change, or less than 0.
var _long := 1.0               ## How long that takes.
var _groove := PackedFloat32Array()
var _next := 0.0

func set_up() -> void:
	captions = ["Fig. 2.  The phonograph. The needle reads the groove, and the mammoth passes it on.", "Fig. 2b.  Records are cut in stone, for a long life. They take four people and a crane.", "Fig. 2c.  When nothing is played the needle may lie down."]
	beast.flip = -1.0
	beast.dressed = ["scarf"]
	_groove.resize(PAST)
	hire(-124, -112, "note", "oil")
	hire(-282, -300, "sweep", "note")
	hire(246, 240, "note", "note")
	label = -46.0
	dial = Vector2(338, 0)
	steps = [0.66, 0.65, 0.65, 0.64]
	sky = [0.07, 0.95]
	_change = -1.0

func machine(delta: float) -> void:
	var gone: float = stage.bar - _was
	_was = stage.bar
	_turned += TAU * (gone / BARS if gone > 0 and gone < 0.2 else delta * 0.06)
	_next += delta * 40
	for k in mini(int(_next), 6):              # The groove runs past the needle, and this is what is in it.
		_groove.remove_at(0)
		var tone := 0.5 + 0.5 * sin(lane.voice.get("pitch", 0.0) * 1.7 + stage.clock * 90)
		_groove.append(voice * (0.35 + 0.65 * tone) * (1 if _groove.size() % 2 else -1) * (-1 if int(stage.clock * 40 + k) % 2 else 1))
	_next = fposmod(_next, 1.0)
	_swap(delta)
	_feel(delta)
	if voice > 0.25 and randf() < delta * 10 * voice:      # Dust flies out of the horn, to all sides but up.
		var way := Vector2.from_angle(randf_range(0.15, PI + 0.35))
		puff(MOUTH + way * Vector2(48, 56), 0.5, way * Vector2(74, 36), 0.7)

## After a line, if there is time, a new record comes down on the crane.
func _swap(delta: float) -> void:
	if _change >= 0:
		_change += delta
		if _change > _long:
			_change = -1.0
			dust(DISC + Vector2(0, 38), 0.9, 84)
	elif hit >= 0 and hits[hit].last and since > 0.3 and since < 0.5 and ahead > 1.5:
		_change = 0.0
		_long = minf(ahead - 0.35, 2.2)

func _height() -> float:
	if _change < 0:
		return 0.0
	var t := _change / _long
	return 190 * (smoothstep(0, 0.45, t) if t < 0.5 else 1 - pow(clampf((t - 0.55) / 0.45, 0, 1), 1.6))

func _feel(delta: float) -> void:
	var it := beast
	var rest: bool = lane.heat < 0.12 and lane.state == Lane.REST
	_ride = move_toward(_ride, 1.0 if rest else 0.0, delta / 1.1)
	var here := smoothstep(0, 1, _ride)
	var a := _turned + 0.6
	var spot := DISC + Vector2(cos(a) * 34, sin(a) * 34 * FLAT + 6)
	it.at = Vector2(SEAT, 0).lerp(spot, here) + Vector2(0, -34 * sin(PI * here))
	it.flip = -1.0
	var reading := (1 - here) * float(_change < 0)
	_lifted = move_toward(_lifted, 0.0 if reading > 0.9 and lane.heat > 0.3 else 1.0, delta * 6)
	var bump := _groove[PAST - 3] * (1 - _lifted)
	it.nod = lerpf(0.17 + 0.018 * bump, -0.06, _lifted) + 0.20 * here
	it.turn = 0.02 * (1 - _lifted)
	it.squash = 0.12 * absf(bump) - 0.2 * sin(PI * here)
	it.feet = Mammoth.STAND.duplicate()
	if here > 0.02 and here < 0.98:
		it.walk(_ride * 2.4, 26, 1, func(_x): return 0.0)
	_lie = move_toward(_lie, 1.0 if _ride >= 1 else 0.0, delta * (0.7 if _ride >= 1 else 4.0))
	var down := smoothstep(0, 1, _lie)               # It lies down with its legs in front of it.
	it.at.y += 19 * down
	for k in 4:
		it.feet[k] = it.feet[k].lerp([Vector2(52, -27), Vector2(60, -31), Vector2(-12, -27), Vector2(-2, -31)][k], down)
	it.squash = lerpf(it.squash, 0.10 + 0.10 * sin(stage.clock * 1.4), down)
	it.grip = THROAT + Vector2(5, 3)
	it.firm = 1 - smoothstep(0, 0.25, _ride)
	it.trunk = Mammoth.mixed(Mammoth.HOLD, Mammoth.DOZE, here)
	it.trunk_wave = 5 * voice
	it.lid = lerpf(0.22, 1.0, smoothstep(0.7, 1.0, here))
	it.look = Vector2(0.9 + 0.3 * bump, 0.8 + 0.5 * bump) * (1 - here)
	it.worry = 0.3 * voice

func far_side(pen: Pieces) -> void:
	pen.put("spares", Pieces.place(Vector2(-334, 0), 0, Vector2(0.92, 0.92)), Pieces.far(0.15))
	pen.put("crane", Pieces.place(Vector2(DISC.x + 38, 0)), Pieces.far(0.45))
	pen.put("fork", Pieces.place(Vector2(FORK, 0), 0, Vector2(1, 1.02)))
	pen.put("gear24", Pieces.place(GEAR, on_worm(GEAR.x, 33.3)))
	pen.line("pole", PackedVector2Array([DISC + Vector2(0, 4), Vector2(DISC.x, 10)]), 16, _turned * 3)
	pen.put("table", Pieces.place(DISC + Vector2(0, 9), 0, Vector2(0.86, 0.87)))
	var y := _height()
	if y > 0:
		for side in [-1, 1]:
			pen.line("rope", PackedVector2Array([DISC + Vector2(side * 76, -y), DISC + Vector2(0, -y - 62), Vector2(DISC.x, minf(CRANE, DISC.y - y - 63))]), 48, y, 0.6)
	var spot := DISC + Vector2(0, -y)
	pen.put("slab", Pieces.place(spot, 0, Vector2.ONE * LARGE))
	pen.put("record", Pieces.place(spot, 0, Vector2(LARGE, FLAT * LARGE)) * Pieces.place(Vector2.ZERO, _turned), Pieces.lit(0.35 * glow))
	if _ride > 0.5:
		beast.draw(pen)
	# The mouth opens wider with the voice, and shakes.
	var shake := voice * sin(stage.clock * 47)
	pen.put("tube", Pieces.place(THROAT, 0.006 * shake, Vector2.ONE * BIG))
	pen.put("mouth", Pieces.place(MOUTH + Vector2(0, 0.8 * shake), 0.012 * shake, Vector2.ONE * BIG * (1 + 0.06 * voice + 0.018 * shake)), Pieces.lit(0.25 * glow))

func near_side(pen: Pieces) -> void:
	if _lie > 0:                                 # The horn is swept while it is quiet.
		pen.crew(11 + int(stage.clock * 7) % 6, Pieces.place(MOUTH + Vector2(-6 + 20 * sin(stage.clock * 0.5), 62), 0, Vector2(signf(cos(stage.clock * 0.5)), 1)), Color(0, 0, 1 - _lie, _lie))
	if _ride <= 0.5:
		beast.draw(pen)
	pen.put("lens", Pieces.place(LENS))
	pen.put("needle", Pieces.place(LENS + Vector2(24, 3 + 9 * _groove[PAST - 8] * (1 - _lifted) - 12 * _lifted), -0.1))

func over_soil(pen: Pieces) -> void:
	worm(pen, GEAR.x - 24, GEAR.x + 24)

## What goes past the needle under the glass is the singer's own voice.
func pencil(pen: Pieces) -> void:
	var cut := PackedVector2Array()
	for k in PAST:
		var x := lerpf(-40, 40, k / (PAST - 1.0))
		var edge := sqrt(maxf(0, 41 * 41 - x * x))
		cut.append(LENS + Vector2(x, clampf(6 + 9 * _groove[k], -edge, edge)))
	pen.stroke(cut, 1.5)
	for k in 3:
		var low := PackedVector2Array()
		var wide := sqrt(41.0 * 41 - pow(17 + 8 * k, 2))
		for n in 9:
			low.append(LENS + Vector2(lerpf(-wide, wide, n / 8.0), 17 + 8 * k + 0.6 * sin(n * 2.1 + k)))
		pen.stroke(low, 0.5)
	pen.stroke(PackedVector2Array([LENS + Vector2(-40, -24), LENS + Vector2(-88, 4)]), 0.7, 1 - _ride)
	if voice > 0.05:                            # What comes out of it: rings that grow, and strokes that run outward, all round.
		for k in 3:
			var t := fposmod(stage.clock * 1.1 + k / 3.0, 1.0)
			var ring := PackedVector2Array()
			for n in 25:                         # The lower left of a ring. The horn itself is in the way of the rest.
				ring.append(MOUTH + Vector2.from_angle(lerpf(0.42 * PI, 1.30 * PI, n / 24.0)) * Vector2(84, 95) * (1.04 + 0.34 * t))
			pen.stroke(ring, 0.6 + 0.9 * voice, 0.7 * voice * sin(PI * t) * (1 - veil_at(ring[24])))
		for k in 26:
			var way := Vector2.from_angle(k * TAU / 26 + 0.05 * sin(k * 5.0))
			var t := fposmod(stage.clock * 1.5 + sin(k * 3.7), 1.0)
			var from := MOUTH + way * Vector2(82, 93) * (1 + 0.22 * t)
			pen.stroke(PackedVector2Array([from, from + way * (5 + 6 * voice)]), 1.0, 0.75 * voice * sin(PI * t) * (1 - veil_at(from)))
