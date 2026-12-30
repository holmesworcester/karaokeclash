extends "res://themes/mammoths/plate.gd"
## The trebuchet. Every word winds the beam down by a click and puts one more heavy thing into the box. At the
## end of a line, or when the count has run out, everybody holds their breath, and somebody pulls the pin. The throw is
## a simulation: a stiff beam, a box on a hinge, and a sling that drags its load along the ground first and lets go when
## it flies steeply enough. From there on the mammoth belongs to flight.gd.

const AXLE := Vector2(0, -100)
const HINGE := 36.0
const BEAM := 132.0
const SMALL := 0.50            ## The size of a mammoth here.
const THROW := 0.5             ## Seconds from the pin to the release: the calculated time goes by two and a half times as fast.
const HUSH := 0.4              ## Seconds before the pin in which nobody moves.
const STOP := 1.404            ## Where the beam runs into the mattress, in radians, and
const CRASH := 0.075           ## how long after the release.
const HOP := 0.32              ## Seconds that the whole frame is off the ground.
const LEAP := 0.85             ## Seconds that the piano and the stove are out of the box.
const FAR_APART := 3.4         ## Seconds between two throws, or more.
const QUEUE := -218.0          ## The head of the queue, and
const STEP := 64.0             ## how much room each of them takes.
const WAIT := -150.0           ## Here the next one waits until the beam is down.
const GEAR := Vector2(-128, -24)
const SIGN := -188.0
const HEAVY := [["piano", 0.26], ["stove", 0.30], ["anvil", 0.34], ["weight", 0.40], ["bath", 0.24]]
## The beam, the box and the sling in radians, then the load beside and above the foot of the axle, in 24 even steps.
const RISE := [
	[-0.793, 0.000, 1.519, -14.8, 2.0], [-0.789, -0.003, 1.515, -15.1, 2.0], [-0.777, -0.013, 1.500, -16.4, 2.0],
	[-0.758, -0.029, 1.477, -18.2, 2.0], [-0.731, -0.050, 1.444, -20.9, 2.0], [-0.698, -0.076, 1.401, -24.2, 2.0],
	[-0.655, -0.108, 1.343, -28.7, 2.0], [-0.608, -0.141, 1.276, -33.7, 2.0], [-0.555, -0.174, 1.198, -39.6, 2.0],
	[-0.492, -0.210, 1.099, -46.9, 2.1], [-0.430, -0.242, 0.994, -54.6, 2.4], [-0.364, -0.270, 0.877, -63.4, 3.2],
	[-0.295, -0.293, 0.748, -73.2, 4.5], [-0.218, -0.311, 0.597, -85.0, 6.9], [-0.146, -0.320, 0.445, -97.0, 10.5],
	[-0.072, -0.321, 0.283, -109.9, 15.6], [0.008, -0.313, 0.097, -124.5, 23.4],
	[0.083, -0.295, -0.087, -138.3, 33.2], [0.159, -0.269, -0.279, -151.8, 45.9],
	[0.242, -0.231, -0.496, -165.3, 63.0], [0.321, -0.186, -0.705, -175.8, 82.3],
	[0.404, -0.131, -0.920, -183.5, 104.6], [0.491, -0.065, -1.139, -187.3, 129.6],
	[0.593, 0.021, -1.375, -186.0, 158.6], [0.701, 0.120, -1.588, -178.9, 186.5]]
## The beam and the box from there to the mattress, in 4 even steps.
const ON := [
	[0.701, 0.120], [0.827, 0.244], [1.031, 0.463], [1.264, 0.717], [1.404, 0.846]]

var shot: Mammoth              ## For theme.gd: one has just left the sling.
var late := 0.0                ## So long ago, in seconds.
var _gone := 99.0              ## Seconds since the last release.
var _plan: Array[float] = []   ## When the next ones go, in bars.
var _clicks: Array[float] = [] ## What winds the beam down.
var _key := []
var _last := -INF              ## The bar of the last release.
var _wound := 1.0
var _bow := 0.0
var _pose := [0.0, 0.0, 0.0, 0.0, 0.0]
var _swing := 0.0              ## 0 before the pin is pulled, 1 at the release.
var _load := 2                 ## Heavy things in the box.
var _queue: Array[Mammoth] = []
var _number := 1

func set_up() -> void:
	beast = _passenger(-14.8)
	for k in 2:
		_queue.append(_passenger(QUEUE - k * STEP))
	hire(-178, -166, "note", "pull")
	hire(150, 132, "sweep", "note")
	hire(316, 322, "note", "note")
	dial = Vector2(236, 0)
	steps = [0.66, 0.65, 0.65, 0.64]
	bold = 0.55
	sky = [0.155, 0.80, 0.90]

func _passenger(x: float) -> Mammoth:
	var it := Mammoth.new(randf() * 9)
	it.size = SMALL
	it.at = Vector2(x, 0)
	it.dressed = ["pack"]
	it.wears = ["aviator"]
	it.goggles = 0.0
	return it

func forget() -> void:
	super()
	_last = -INF

# --- When it throws.

func _schedule() -> void:
	var key := [lane.pages, lane.lines.size()]
	for other in chorus:
		key.append_array([other.pages, other.lines.size()])
	if key == _key:
		return
	_key = key
	_plan.clear()
	_clicks.clear()
	for line in lane.lines:
		if line.entry and line.beats.size() >= 3:       # The count has run out.
			_plan.append(line.from)
			_clicks.append_array(line.beats)
	for it in hits:
		_clicks.append(it.at)
	_clicks.sort()
	for line in lane.lines:
		_add(line)
	var own: Array = lane.lines.duplicate()
	var theirs := []
	for other in chorus:
		theirs.append_array(other.lines)
	theirs.sort_custom(func(a, b): return a.to < b.to)
	for line in theirs:                                # While its own singer rests it throws for the others.
		if own.all(func(it): return it.from > line.to + 1 or it.to < line.to - 1):
			_add(line)
	_plan.sort()

## A throw at the end of a line: on the first beat after the last word that leaves time for it.
func _add(line: Dictionary) -> void:
	if line.words.is_empty():
		return
	var end := ceilf(maxf(line.to, line.words[-1].from + (THROW + HUSH + 0.1) * stage.tempo) * 4 - 0.05) / 4
	if _plan.all(func(it): return absf(it - end) >= FAR_APART * stage.tempo - 0.01):
		_plan.append(end)

func machine(delta: float) -> void:
	_schedule()
	if stage.bar < _last - 0.5:
		_last = -INF
	_thump(_gone, _gone + delta)
	_gone += delta
	var due := INF
	for bar in _plan:
		if bar > _last + 0.01 and bar > stage.bar - 0.12:
			due = bar
			break
	var to: float = (due - stage.bar) / stage.tempo
	if to <= 0:
		_release(due, -to)
		to = INF
	_swing = 1 - to / THROW if to < THROW else 0.0
	still = to < THROW + HUSH
	hats = _gone - CRASH if _gone > CRASH else 99.0
	_wind(delta, due, to)
	_pose = _rising(_swing) if _swing > 0 else _resting()
	if not still:                                      # The box swings to the singing. A throw is as it was calculated.
		_pose[1] += 0.24 * voice * sin(stage.beat * PI) * smoothstep(1.5, 2.5, _gone)
	_bow = _bent(to)
	_passengers(delta, to)

func _release(bar: float, ago: float) -> void:
	_last = bar
	_gone = ago
	late = ago
	_wound = 0.0
	shot = beast
	beast = _queue.pop_front()
	_queue.append(_passenger(minf(QUEUE - 2 * STEP, -half - 75)))
	_number += 1
	for side in [-1, 1]:
		puff(_seat() + Vector2(side * 14, 10), 0.8, Vector2(side * 30, 34), 0.8, true)

## What comes down between two moments after the release: the frame, and a little later the piano.
func _thump(before: float, now: float) -> void:
	if before < CRASH + HOP and now >= CRASH + HOP:
		for k in 3:
			dust(Vector2(0, 0), 1.5 - 0.35 * k, 84.0 + 44 * k)
	if before < CRASH + LEAP and now >= CRASH + LEAP:
		dust(Vector2(30, 0), 0.7, 40)

## How far something is off the ground that jumps at the crash and stays up for `long` seconds: 0 to 1.
func _hop(long: float, after := 0.0) -> float:
	var u := clampf((_gone - CRASH - after) / long, 0, 1)
	return 4 * u * (1 - u)

## How far the beam is wound down. Every click counts the same, and it is down when the pin is due.
func _wind(delta: float, due: float, to: float) -> void:
	var want := smoothstep(2.0, 9.0, _gone)
	var from: float = maxf(_last + 1.4 * stage.tempo, stage.bar - 16)
	var until: float = due - (THROW + HUSH) * stage.tempo
	var all := 0
	var done := 0
	for bar in _clicks:
		if bar > from and bar < until:
			all += 1
			done += int(bar <= stage.bar)
	if due < INF:
		want = 0.94 * (done / float(all) if all else smoothstep(1.4, 2.6, _gone))
		if to < THROW + HUSH:                          # The last click.
			want = 1.0
		_load = 2 + done if _gone > 1.5 else _load
	_wound = maxf(_wound, lerpf(_wound, want, 1 - exp(-delta * 14)))

## Beam, box, sling and load at a part of the throw, up to 1.
func _rising(part: float) -> Array:
	var k := clampf(part, 0, 0.9999) * 24
	var out := []
	for n in 5:
		out.append(lerpf(RISE[int(k)][n], RISE[int(k) + 1][n], k - int(k)))
	return out

## The same after the throw: the beam runs into the mattress and shakes, the box swings, and then it is all wound down.
func _resting() -> Array:
	var on := _gone - CRASH
	var beam := STOP - 0.17 * exp(-4.5 * maxf(0, on)) * absf(sin(17 * on))
	var box := exp(-1.9 * on) * (ON[4][1] * cos(6.5 * on) + 0.75 * sin(6.5 * on))
	if on < 0:
		var k := _gone / CRASH * 3.9999
		beam = lerpf(ON[int(k)][0], ON[int(k) + 1][0], k - int(k))
		box = lerpf(ON[int(k)][1], ON[int(k) + 1][1], k - int(k))
	var down := _wound * _wound * (3 - 2 * _wound)
	return [lerpf(beam, RISE[0][0], down), lerpf(box, 0.03 * sin(_busy * 1.4), down), 0.0, RISE[0][3], RISE[0][4]]

## How far the middle of the long arm stands off the straight line: under the pull of the rope, in the whip, and to the
## other side when it is stopped.
func _bent(to: float) -> float:
	if _swing > 0:
		return lerpf(9, 17, smoothstep(0.2, 0.8, _swing))
	if _gone < CRASH:
		return lerpf(17, 4, _gone / CRASH)
	return lerpf(-19 * exp(-4.2 * (_gone - CRASH)) * cos(38 * (_gone - CRASH)), 9.0 if to < THROW + HUSH else 6.0, _wound)

func _tip() -> Vector2:
	return AXLE - Vector2.from_angle(_pose[0]) * BEAM

## Where the box hangs: the short arm bends too.
func _hinge() -> Vector2:
	return AXLE + Vector2(HINGE, _bow * PI / BEAM * HINGE).rotated(_pose[0])

func _arm(p: Vector2) -> Vector2:
	return Vector2(0, -_bow * sin(-p.x / BEAM * PI) if p.x < 0 else _bow * PI / BEAM * p.x)

func _seat() -> Vector2:
	return Vector2(_pose[3], -_pose[4])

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
	it.goggles = move_toward(it.goggles, float(to < THROW + HUSH - 0.1), delta * 6)
	if _swing > 0:
		it.at = _seat()
		it.roll = -_pose[2] * (1.0 if _pose[2] < 0 else smoothstep(4, 26, _pose[4]))
		it.trunk = Mammoth.TUCK
		it.feet = Mammoth.STAND.duplicate()
	else:
		var goal: float = RISE[0][3] if _wound > 0.62 else WAIT
		_walk(it, goal, delta, maxf(95.0, absf(goal - it.at.x) / maxf(0.1, to - THROW - HUSH)) if to < INF else 95.0)
	var gust := smoothstep(CRASH, CRASH + 0.08, _gone) * smoothstep(0.75, 0.35, _gone)
	var follow := smoothstep(0.04, 0.2, _gone) * smoothstep(1.9, 1.4, _gone)
	for k in _queue.size():
		var next := _queue[k]
		if not still:
			_walk(next, QUEUE - k * STEP, delta, 60)
		next.lid = maxf(0.5 + 0.4 * float(lane.heat < 0.1), gust)
		_sing_along(next, k)
		next.wind = gust
		next.lid = lerpf(next.lid, 0.2, follow * (1 - gust))
		next.look = Vector2(0.4, -1) * follow
		next.nod = lerpf(next.nod, -0.6, follow)       # They all look up together.
		next.step(delta, stage.clock)

## Whoever waits holds up the trunk and rocks from one foot to the other.
func _sing_along(it: Mammoth, k: int) -> void:
	var loud := 0.0 if still else voice
	it.trunk = Mammoth.mixed(Mammoth.HANG, Mammoth.TRUMPET, 0.8 * loud)
	it.mouth = 0.6 * loud
	it.turn = 0.09 * loud * sin(stage.beat * PI + k * 0.4)
	it.nod = -0.12 * loud

func _walk(it: Mammoth, goal: float, delta: float, fast: float) -> void:
	var go := clampf(goal - it.at.x, -fast * delta, fast * delta)
	it.at = Vector2(it.at.x + go, -2.0 * smoothstep(-160, -140, it.at.x))
	var moving := absf(go) > 0.01
	it.walk(it.at.x / 34, 40, 1.0 if moving else 0.0, func(_x): return 0.0)

func far_side(pen: Pieces) -> void:
	for it in [["piano", 262, 0.5], ["stove", 214, 0.42], ["anvil", 246, 0.4], ["bath", 330, 0.42]]:       # What is heavy and not needed. The ground shakes it.
		pen.put(it[0], Pieces.place(Vector2(it[1], -7 * _hop(0.2, HOP + 0.0002 * (it[1] - 214))), 0, Vector2.ONE * it[2]), Pieces.far(0.35))
	var ground := pen.world
	pen.world = _jump(pen)
	pen.put("strut", Transform2D.IDENTITY, Pieces.far(0.12))
	var hit := exp(-9 * (_gone - CRASH)) * cos(30 * (_gone - CRASH)) if _gone > CRASH else 0.0
	pen.put("mattress", Pieces.place(Vector2(11.5, -153), -0.17, Vector2(1 - 0.45 * hit, 1 + 0.16 * hit)))
	pen.put("aframe", Pieces.place(Vector2(9, -5)), Pieces.far(0.6))
	pen.world = ground
	pen.put("gear24", Pieces.place(GEAR, on_worm(GEAR.x, 33.3)))
	pen.put("stool", Pieces.place(Vector2(GEAR.x, 0)))
	pen.put("winch", Pieces.place(GEAR, 9 * _wound, Vector2.ONE * 0.92))
	pen.put("sign", Pieces.place(Vector2(SIGN, 0)))
	pen.put("runway", Pieces.place(Vector2(6, 0)))
	if _swing <= 0 and _gone > 1.4:            # The windlass has the beam on a rope. It hums before the pin is pulled.
		var from := GEAR + Vector2(8, -4)
		var to := AXLE.lerp(_tip(), 0.92)
		var hum := (to - from).orthogonal().normalized() * (1.6 * sin(stage.clock * 170) if still else 0.0)
		pen.line("rope", PackedVector2Array([from, from.lerp(to, 0.5) + hum, to]), 48, -_wound * 200, 0.7)

## The frame when it is off the ground: it goes up straight and tips a little.
func _jump(pen: Pieces) -> Transform2D:
	return pen.world * Pieces.place(Vector2(0, -17 * _hop(HOP) - 3 * _hop(0.13, HOP)), 0.04 * _hop(HOP))

func near_side(pen: Pieces) -> void:
	for k in range(_queue.size() - 1, -1, -1):
		_queue[k].draw(pen)
	if _swing < 0.4:
		_sling(pen)
		beast.draw(pen)
	var ground := pen.world
	pen.world = _jump(pen).translated(groan() * unit)
	_box(pen)
	for k in [3, 2, 1]:                         # Where the beam was a moment ago.
		var part: float = _swing - 0.045 * k
		if part > 0.4:
			pen.net("arm", Pieces.place(AXLE, _rising(part)[0]), 2, _arm, Color(0, 0.3, 0.2 * k, 0.6 - 0.15 * k), 15)
	pen.net("arm", Pieces.place(AXLE, _pose[0]), 2, _arm, Pieces.NONE, 15)
	pen.put("aframe", Transform2D.IDENTITY)
	pen.world = ground

func in_air(pen: Pieces) -> void:
	if _swing >= 0.4:
		_sling(pen)
		beast.draw(pen)
	if _leaping():
		var far := 1 - _hop(LEAP)
		for it in _things():
			if it[2]:
				pen.put(it[0], it[1], Color(0, 0, 0.15 * far, 1))

## Two ropes from the tip of the beam to the leather. After a throw they whip round once, and hang from it until the
## beam is down.
func _sling(pen: Pieces) -> void:
	var tip := _tip()
	var held := 1.0 if _swing > 0 else smoothstep(0.72, 0.95, _wound)
	var way := lerpf(-RISE[24][2], TAU, 1 - exp(-_gone * 7)) + 0.07 * sin(_busy * 2)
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

func _leaping() -> bool:
	return _gone > CRASH and _gone < CRASH + LEAP

## What is in the box, as [piece, where, out of it]. Things fall into it, exactly on the word. A throw shakes them
## all, and the topmost piano and stove jump out and fall back in. After it they leave by a hatch.
func _things() -> Array:
	var where := _hung()
	var out := []
	for k in _load:
		var it: Array = HEAVY[k % 5]
		var spot := Vector2([-17, 17, 1][k % 3] + 3 * sin(k * 2.0), 46 - 9 * mini(k / 3, 3) + PULL / 2 * pow(maxf(0, _gone - 1.1), 2) * float(_gone < 1.5))
		var free: bool = _leaping() and k % 5 < 2 and k >= _load - 5
		var up := Vector2(20.0 * (1 if k % 5 else -1) * _hop(LEAP), -(118.0 if k % 5 == 0 else 86.0) * _hop(LEAP)) if free else Vector2(0, -9 * _hop(0.3, 0.03 * (k % 3)))
		if k < 2 and _gone > 1.5:                      # The next piano and stove come by themselves.
			up.y -= PULL / 2 * pow(maxf(0, 2.3 + 0.2 * k - _gone), 2)
		var turn := TAU * smoothstep(CRASH, CRASH + LEAP, _gone) * (1 if k % 5 else -1) if free else 0.0
		out.append([it[0], Pieces.place(up) * where * Pieces.place(spot, 0.12 * sin(k * 1.9) + turn, Vector2.ONE * it[1] * (1 + 0.8 * _hop(LEAP) * float(free))), free])
	return out

func _hung() -> Transform2D:
	return Pieces.place(_hinge(), -_pose[1])

## The box hangs from the short arm.
func _box(pen: Pieces) -> void:
	for it in _things():
		if not it[2]:
			pen.put(it[0], it[1])
	if ahead < 0.7 and _swing <= 0 and _gone > 1.5:                 # The next one is on its way down.
		var it: Array = HEAVY[_load % 5]
		pen.put(it[0], Pieces.place(_hung() * Vector2(0, 40 - 9 * mini(_load / 3, 3)) + Vector2(0, -PULL * 0.5 * ahead * ahead), 0.1 * sin(_load * 3.0) + ahead, Vector2.ONE * it[1]))
	pen.put("crate", _hung(), Pieces.lit(0.4 * glow))

func over_soil(pen: Pieces) -> void:
	worm(pen, GEAR.x - 24, GEAR.x + 24)

func pencil(pen: Pieces) -> void:
	pen.write(hand, "Departures", Vector2(SIGN - 2 - pen.long(hand, "Departures", 11) / 2, -74.6), 11)
	for it in [[beast, _number]] + [[_queue[0], _number + 1], [_queue[1], _number + 2]]:
		if it[0] == beast and _swing > 0:
			continue
		var spot: Vector2 = it[0].at + Vector2(-4, -109) * SMALL
		type.say(_notes, str(it[1]), pen.world * spot, int(8.5 * unit), Color(Pieces.INK, 1 - veil_at(spot)))
	_smear(pen)

## The sling is too fast to be seen: lines of ink along its arc.
func _smear(pen: Pieces) -> void:
	var now := _swing if _swing > 0 else 1 + _gone / THROW
	if now < 0.45 or now > 1.3:
		return
	for k in 5:
		var off := 0.88 + 0.065 * k                  # Nearer to the axle, and farther out.
		var end := minf(now - 0.03 - 0.02 * (k % 2), 1.0)
		var long := (0.30 - 0.05 * absf(k - 2)) * smoothstep(0.45, 0.8, now)
		for n in 8:
			var a := now - long + (end - now + long) * n / 8.0
			var b := a + (end - now + long) / 8.0
			if b > a and a > 0.2:
				pen.stroke(PackedVector2Array([_along(a, off), _along(b, off)]), 0.5 + 0.12 * n, 0.09 * (n + 1))

func _along(part: float, off: float) -> Vector2:
	var it := _rising(part)
	return AXLE + (Vector2(it[3], -it[4] - 10) - AXLE) * off
