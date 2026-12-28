extends "res://themes/mammoths/plate.gd"
## Fig. 4. The trebuchet. Every word winds the beam down by a click and puts one more heavy thing into the box. At the
## end of a line, or when the count has run out, somebody pulls the pin. The throw is a simulation: a stiff beam, a box
## on a hinge, and a sling that drags its load along the ground first and lets go when it flies in the right direction.

const AXLE := Vector2(0, -100)
const HINGE := 36.0
const BEAM := 132.0
const SMALL := 0.50            ## The size of a mammoth here.
const THROW := 1.45            ## Seconds from the pin to the release.
const FAR_APART := 3.4         ## Seconds between two throws, or more.
const QUEUE := -218.0          ## The head of the queue, and
const STEP := 64.0             ## how much room each of them takes.
const WAIT := -150.0           ## Here the next one waits until the beam is down.
const GEAR := Vector2(-128, -24)
const SIGN := -188.0
const HEAVY := [["anvil", 0.34], ["stove", 0.30], ["piano", 0.26], ["weight", 0.40], ["bath", 0.24]]
const AWAY := Vector2(1114.4, -116.7) / THROW         ## Its speed at the release, and
const DOWN := 248.4 / THROW / THROW                   ## what pulls it down.
const LONG := 0.85             ## Seconds until it has left the screen. It turns once by half meanwhile, and no more.
const MIDDLE := 58.0           ## Of a mammoth, above its feet.
## The beam, the box and the sling in radians, then the load beside and above the foot of the axle, in 24 even steps.
const RISE := [
	[-0.793, 0.000, 1.519, -14.8, 2.0], [-0.787, -0.005, 1.513, -15.3, 2.0], [-0.769, -0.020, 1.491, -17.1, 2.0],
	[-0.740, -0.043, 1.455, -20.0, 2.0], [-0.698, -0.076, 1.401, -24.2, 2.0], [-0.648, -0.113, 1.333, -29.4, 2.0],
	[-0.584, -0.156, 1.242, -36.3, 2.0], [-0.515, -0.198, 1.136, -44.1, 2.1], [-0.440, -0.237, 1.011, -53.4, 2.4],
	[-0.353, -0.274, 0.858, -64.9, 3.3], [-0.268, -0.300, 0.696, -77.3, 5.2], [-0.174, -0.317, 0.505, -92.3, 8.9],
	[-0.083, -0.321, 0.309, -107.8, 14.7], [0.008, -0.313, 0.097, -124.5, 23.4], [0.106, -0.288, -0.145, -142.5, 36.8],
	[0.200, -0.252, -0.386, -158.8, 54.0], [0.303, -0.197, -0.656, -173.6, 77.6],
	[0.404, -0.131, -0.920, -183.5, 104.6], [0.519, -0.042, -1.207, -187.5, 137.7],
	[0.641, 0.064, -1.475, -183.5, 171.4], [0.787, 0.204, -1.727, -170.2, 205.6], [1.001, 0.429, -1.941, -143.9, 239.3],
	[1.216, 0.657, -2.169, -110.3, 267.7], [1.343, 0.765, -2.579, -71.4, 294.6], [1.411, 0.798, -3.047, -28.3, 308.0]]
## The beam and the box after that, 41 of them up to 3.4 times as long.
const REST := [
	[1.411, 0.798], [1.506, 0.781], [1.543, 0.669], [1.489, 0.425], [1.272, -0.020], [1.232, -0.268], [1.302, -0.382],
	[1.458, -0.386], [1.758, -0.184], [2.048, 0.016], [2.189, 0.029], [2.246, -0.045], [2.220, -0.201], [2.048, -0.504],
	[1.888, -0.766], [1.843, -0.852], [1.850, -0.843], [1.910, -0.733], [2.092, -0.441], [2.215, -0.197],
	[2.212, -0.079], [2.128, -0.046], [1.935, -0.129], [1.632, -0.347], [1.462, -0.375], [1.393, -0.269],
	[1.445, -0.010], [1.568, 0.325], [1.546, 0.479], [1.434, 0.501], [1.200, 0.349], [0.992, 0.205], [0.900, 0.192],
	[0.892, 0.255], [0.979, 0.410], [1.147, 0.636], [1.229, 0.723], [1.240, 0.691], [1.173, 0.531], [1.054, 0.284],
	[1.046, 0.147]]

var thrown := false            ## For theme.gd: one has just left the screen.
var _flying: Mammoth
var _gone := 99.0              ## Seconds since the last release.
var _plan: Array[float] = []   ## When the next ones go, in bars.
var _clicks: Array[float] = [] ## What winds the beam down.
var _key := []
var _last := -INF              ## The bar of the last release.
var _wound := 1.0
var _pose := [0.0, 0.0, 0.0, 0.0, 0.0]
var _swing := 0.0              ## 0 before the pin is pulled, 1 at the release.
var _load := 0                 ## Heavy things in the box.
var _queue: Array[Mammoth] = []
var _number := 1

func set_up() -> void:
	captions = ["Fig. 4.  The trebuchet. It delivers a mammoth to any address within three hundred yards.", "Fig. 4b.  The box holds whatever is heavy and not needed.", "Fig. 4c.  Please hold on to your hat, and pull the cord when you are ready."]
	beast = _passenger(-14.8)
	for k in 2:
		_queue.append(_passenger(QUEUE - k * STEP))
	hire(-178, -166, "note", "pull")
	hire(150, 132, "sweep", "hail")
	hire(316, 322, "note", "note")
	label = -96.0
	dial = Vector2(236, 0)
	steps = [0.66, 0.65, 0.65, 0.64]
	bold = 0.55
	sky = [0.09, 0.80, 0.90]

func _passenger(x: float) -> Mammoth:
	var it := Mammoth.new(randf() * 9)
	it.size = SMALL
	it.at = Vector2(x, 0)
	it.dressed = ["pack"]
	it.wears = ["aviator"]
	return it

func hailing() -> float:
	return smoothstep(2.2, 1.8, _gone) * smoothstep(0.0, 0.1, _gone)

func forget() -> void:
	super()
	_last = -INF

# --- When it throws.

func _schedule() -> void:
	var key := [lane.pages, lane.lines.size()]
	if key == _key:
		return
	_key = key
	_plan.clear()
	_clicks.clear()
	var apart: float = FAR_APART * stage.tempo
	for line in lane.lines:
		if line.entry and line.beats.size() >= 3:       # The count has run out.
			_plan.append(line.from)
			_clicks.append_array(line.beats)
	for it in hits:
		_clicks.append(it.at)
		if it.last:                                    # The first beat after the last word that leaves time for the throw.
			var end := ceilf(maxf(lane.lines[it.line].to, it.at + (THROW + 0.15) * stage.tempo) * 4 - 0.05) / 4
			if _plan.all(func(other): return absf(other - end) >= apart):
				_plan.append(end)
	_plan.sort()
	_clicks.sort()

func machine(delta: float) -> void:
	_schedule()
	if stage.bar < _last - 0.5:
		_last = -INF
	_gone += delta
	var due := INF
	for bar in _plan:
		if bar > _last + 0.01 and bar > stage.bar - 0.12:
			due = bar
			break
	var to: float = (due - stage.bar) / stage.tempo
	if to <= 0:
		_release(due)
		to = INF
	_swing = 1 - to / THROW if to < THROW else 0.0
	_wind(delta, due, to)
	_pose = _posed()
	if _swing <= 0:                                    # The box swings to the singing. A throw is as it was calculated.
		_pose[1] += 0.24 * voice * sin(stage.beat * PI)
	_passengers(delta, to)

func _release(bar: float) -> void:
	_last = bar
	_gone = 0.0
	_wound = 0.0
	_flying = beast
	beast = _queue.pop_front()
	_queue.append(_passenger(QUEUE - 2 * STEP - 20))
	_number += 1
	puff(Vector2(RISE[24][3], -RISE[24][4]), 0.6, Vector2(-34, 14), 0.9, true)

## How far the beam is wound down. Every click counts the same, and it is down when the pin is due.
func _wind(delta: float, due: float, to: float) -> void:
	var want := smoothstep(2.0, 9.0, _gone)
	var from: float = maxf(_last + 0.6 * stage.tempo, stage.bar - 16)
	var until: float = due - (THROW + 0.15) * stage.tempo
	var all := 0
	var done := 0
	for bar in _clicks:
		if bar > from and bar < until:
			all += 1
			done += int(bar <= stage.bar)
	if due < INF:
		want = done / float(all) if all else smoothstep(0.5, 1.2, _gone)
		if to < THROW + 0.3:
			want = 1.0
		_load = done if _gone > 1.2 or done else _load
	_wound = maxf(_wound, lerpf(_wound, want, 1 - exp(-delta * 14)))

func _posed() -> Array:
	if _swing > 0:
		var k := minf(_swing, 0.9999) * 24
		var out := []
		for n in 5:
			out.append(lerpf(RISE[int(k)][n], RISE[int(k) + 1][n], k - int(k)))
		return out
	var f := _gone / THROW
	var k := minf(f / 0.085, 39.99)
	var free := []
	for n in 2:
		free.append(lerpf(REST[int(k)][n], REST[int(k) + 1][n], k - int(k)))
	var calm := smoothstep(1.0, 3.0, f)
	var still := _wound * _wound * (3 - 2 * _wound)
	return [lerpf(lerpf(free[0], PI / 2, calm), RISE[0][0], still), lerpf(free[1] * (1 - calm), 0.03 * sin(stage.clock * 1.4), still), 0.0, RISE[0][3], RISE[0][4]]

func _tip() -> Vector2:
	return AXLE - Vector2.from_angle(_pose[0]) * BEAM

func _seat() -> Vector2:
	return Vector2(_pose[3], -_pose[4])

## It flies about its middle, stiff and upright by the end, and grows as if it came nearer. It leaves the sling at the
## sling's speed, and the air slows it at once: so we see it for LONG.
func _fly(it: Mammoth) -> void:
	var from := -float(RISE[24][2])
	var middle := Vector2(RISE[24][3], -RISE[24][4]) + Vector2(0, -MIDDLE * SMALL).rotated(from) + AWAY * (0.52 * _gone + 0.08 * (1 - exp(-_gone * 6))) + Vector2(0, DOWN * _gone * _gone / 2)
	it.size = SMALL * (1 + 0.85 * smoothstep(0.0, LONG, _gone))
	it.roll = lerpf(from, TAU, smoothstep(-0.25, LONG, _gone))
	it.at = middle - Vector2(0, -MIDDLE * it.size).rotated(it.roll)

# --- Who is thrown. Nobody minds.

func _passengers(delta: float, to: float) -> void:
	var it := beast
	it.lid = 0.42
	it.look = Vector2(0.6, -0.2)
	it.trunk = Mammoth.HANG
	it.roll = 0.0
	it.turn = 0.0                                      # Its turn has come, and it stops singing.
	it.nod = 0.0
	it.mouth = 0.0
	if _swing > 0:
		it.at = _seat()
		it.roll = -_pose[2] * (1.0 if _pose[2] < 0 else smoothstep(4, 26, _pose[4]))
		it.trunk = Mammoth.TUCK
		it.feet = Mammoth.STAND.duplicate()
	else:
		var goal: float = RISE[0][3] if _wound > 0.62 else WAIT
		_walk(it, goal, delta, maxf(95.0, absf(goal - it.at.x) / maxf(0.1, to - THROW - 0.05)) if to < INF else 95.0)
	for k in _queue.size():
		_walk(_queue[k], QUEUE - k * STEP, delta, 60)
		_queue[k].lid = 0.5 + 0.4 * float(lane.heat < 0.1)
		_sing_along(_queue[k], k)
		_queue[k].step(delta, stage.clock)
	if _flying:
		_fly(_flying)
		_flying.feet = Mammoth.STAND.duplicate()
		_flying.trunk = Mammoth.HANG
		_flying.step(delta, stage.clock)
		if _flying.at.x > half + 130:
			_flying = null
			thrown = true

## Whoever waits holds up the trunk and rocks from one foot to the other.
func _sing_along(it: Mammoth, k: int) -> void:
	it.trunk = Mammoth.mixed(Mammoth.HANG, Mammoth.TRUMPET, 0.8 * voice)
	it.mouth = 0.6 * voice
	it.turn = 0.09 * voice * sin(stage.beat * PI + k * 0.4)
	it.nod = -0.12 * voice

func _walk(it: Mammoth, goal: float, delta: float, fast: float) -> void:
	var go := clampf(goal - it.at.x, -fast * delta, fast * delta)
	it.at = Vector2(it.at.x + go, -2.0 * smoothstep(-160, -140, it.at.x))
	var moving := absf(go) > 0.01
	it.walk(it.at.x / 34, 40, 1.0 if moving else 0.0, func(_x): return 0.0)

func far_side(pen: Pieces) -> void:
	for it in [["piano", 262, 0.5], ["stove", 214, 0.42], ["anvil", 246, 0.4], ["bath", 330, 0.42]]:       # What is heavy and not needed.
		pen.put(it[0], Pieces.place(Vector2(it[1], 0), 0, Vector2.ONE * it[2]), Pieces.far(0.35))
	pen.put("aframe", Pieces.place(Vector2(9, -5)), Pieces.far(0.6))
	pen.put("gear24", Pieces.place(GEAR, on_worm(GEAR.x, 33.3)))
	pen.put("stool", Pieces.place(Vector2(GEAR.x, 0)))
	pen.put("winch", Pieces.place(GEAR, 9 * _wound, Vector2.ONE * 0.92))
	pen.put("sign", Pieces.place(Vector2(SIGN, 0)))
	pen.put("runway", Pieces.place(Vector2(6, 0)))
	if _swing <= 0 and _gone > 0.7:            # The windlass has the beam on a rope.
		pen.line("rope", PackedVector2Array([GEAR + Vector2(8, -4), AXLE.lerp(_tip(), 0.92)]), 48, -_wound * 200, 0.7)

func near_side(pen: Pieces) -> void:
	var off := groan()
	for k in range(_queue.size() - 1, -1, -1):
		_queue[k].draw(pen)
	if _swing < 0.4:
		_sling(pen)
		beast.draw(pen)
	_box(pen)
	pen.put("arm", Pieces.place(AXLE + off, _pose[0]))
	pen.put("aframe", Pieces.place(off))

func in_air(pen: Pieces) -> void:
	if _swing >= 0.4:
		_sling(pen)
		beast.draw(pen)
	if _flying:
		_flying.draw(pen)

## Two ropes from the tip of the beam to the leather. After a throw they whip round once, and hang from it until the
## beam is down.
func _sling(pen: Pieces) -> void:
	var tip := _tip()
	var held := 1.0 if _swing > 0 else smoothstep(0.72, 0.95, _wound)
	var way := lerpf(-RISE[24][2], TAU, 1 - exp(-_gone * 3.2)) + 0.07 * sin(stage.clock * 2)
	var turn: float = beast.roll if _swing > 0 else way * (1 - held)
	var seat := _seat() if held >= 1 else (tip + Vector2(0, 74).rotated(way)).lerp(_seat(), held)
	for side in [-1, 1]:
		var end := seat + Vector2(side * lerpf(9, 31.6, held), -18.6).rotated(turn)
		var slack := maxf(0, 78 - tip.distance_to(end)) * 0.5 * held
		var path := PackedVector2Array()
		for k in 9:
			var t := k / 8.0
			var spot := tip.lerp(end, t) + Vector2(0, slack * 4 * t * (1 - t))
			path.append(Vector2(spot.x, minf(spot.y, -1.5)))
		pen.line("rope", path, 48, 0, 0.5)
	pen.put("pouch", Pieces.place(seat, turn, Vector2(lerpf(0.35, 1, held), 1)))

## The box hangs from the short arm, and things fall into it, exactly on the word. After a throw they leave by a hatch.
func _box(pen: Pieces) -> void:
	var where := Pieces.place(AXLE + Vector2.from_angle(_pose[0]) * HINGE, -_pose[1])
	var gone := maxf(0, _gone - 1.0)
	var many := _load if _gone < 1.2 else mini(_load, 40)
	var next := ahead if _swing <= 0 and _gone > 0.6 else 9.0
	for k in many + int(next < 0.7):
		var high := 0.0 if k < many else PULL * 0.5 * next * next
		var it: Array = HEAVY[k % 5]
		var row: int = mini(k / 3, 3)
		var spot := Vector2([-17, 1, 17][k % 3] + 3 * sin(k * 2.0), 46 - 9 * row)
		var fall := 450 * gone * gone if _gone < 1.2 else 0.0
		pen.put(it[0], where * Pieces.place(spot + Vector2(0, fall), 0.12 * sin(k * 1.9), Vector2.ONE * it[1]) if k < many else Pieces.place(where * spot + Vector2(0, -high), 0.1 * sin(k * 3.0) + next, Vector2.ONE * it[1]))
	pen.put("crate", where, Pieces.lit(0.4 * glow))

func over_soil(pen: Pieces) -> void:
	worm(pen, GEAR.x - 24, GEAR.x + 24)

func pencil(pen: Pieces) -> void:
	pen.write(hand, "Departures", Vector2(SIGN - 2 - pen.long(hand, "Departures", 11) / 2, -74.6), 11)
	for it in [[beast, _number]] + [[_queue[0], _number + 1], [_queue[1], _number + 2]]:
		if it[0] == beast and _swing > 0:
			continue
		var spot: Vector2 = it[0].at + Vector2(-4, -109) * SMALL
		type.say(_notes, str(it[1]), pen.world * spot, int(8.5 * unit), Color(Pieces.INK, 1 - veil_at(spot)))
	if _swing > 0:                                # Which way it will go.
		var way := PackedVector2Array()
		for k in 9:
			way.append(Vector2(150 + 12 * k, -86 - 5 * k + 0.35 * k * k))
		pen.arrow(way, smoothstep(0, 0.5, _swing), 0.9)
