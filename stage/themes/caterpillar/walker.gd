extends RefCounted
## A caterpillar. It comes out of a hole, walks along the floor, climbs the side of its page and measures
## the top edge from below. A wave runs through it from tail to head, one for each beat.

const Art := preload("res://themes/caterpillar/art.gd")

## Where the parts of each face are, in points of the head as it was cut, and how each one walks.
const KINDS := {
	"red": {eyes = [Vector2(-50, -28), Vector2(76, -34)], wide = [0.88, 0.98], mouth = Vector2(16, 84), feelers = [Vector2(-58, -138), Vector2(70, -140)], lean = 0.30, slim = 1.0, most = 11, pace = 0.110, lids = 0.0, feel = 0.92},
	"gold": {eyes = [Vector2(-42, -22), Vector2(76, -34)], wide = [0.98, 0.80], mouth = Vector2(20, 82), feelers = [Vector2(-40, -156), Vector2(52, -160)], lean = 0.36, slim = 1.06, most = 9, pace = 0.098, lids = 0.0, feel = 0.86},
	"green": {eyes = [Vector2(-34, -28), Vector2(66, -32)], wide = [0.84, 0.90], mouth = Vector2(18, 92), feelers = [Vector2(-52, -146), Vector2(54, -150)], lean = 0.26, slim = 0.80, most = 12, pace = 0.165, lids = 0.0, feel = 0.94},
	"blue": {eyes = [Vector2(-58, -14), Vector2(84, -18)], wide = [1.0, 1.0], mouth = Vector2(18, 90), feelers = [Vector2(-74, -132), Vector2(84, -134)], lean = 0.42, slim = 0.90, most = 14, pace = 0.115, lids = 0.34, feel = 0.86},
}
const SCRAP := ["crumb4", "crumb0", "crumb8", "crumb9"]                    ## Paper in everybody's color.
const READY := {"red": 24.0, "gold": 21.0, "green": 13.0, "blue": 27.0}    ## Bites that make a butterfly.

var page
var kind: Dictionary
var who := ""
var go := 0.0            ## How far round the head is.
var meal := 0.0          ## What it has eaten.
var grown := 0.0         ## The same, eased.
var stir := 0.0          ## How much it walks, from 0 to 1.
var voice := 0.0
var rings: Array[Dictionary] = []
var head := {}
var _line := PackedVector2Array()     ## The way over the page, along the floor.
var _run := PackedFloat32Array()
var _top := 1.0
var _loop := 2.0
var _gulps: Array[float] = []
var _snap := {at = -9.0, to = Vector2.ZERO}
var _look := Vector2.ZERO
var _wink := 2.0
var _count := -1         ## The line that it is counting in.
var _eaten := 0          ## Beats of that count that are over,
var _from := 0.0         ## and where it was on the last of them,
var _then := 0.0         ## and when.
var _rise := 2.0         ## Where on its way round it leaves the floor.
var _tail := 0.0         ## How far round its tail is.
var _door := {}          ## The hole that it leaves through.
var _flip := 1.0         ## Its face, like a card with two sides. Below 0 it looks to the left.
var _fresh := 1.0        ## 0 as it turns up somewhere else, and to 1.

func _init(page_) -> void:
	page = page_
	who = page.who
	kind = KINDS[who]

## A way round for a page of this width.
func fit() -> void:
	var w: float = page.wide
	var points := [Vector2(0.155, 0.80), Vector2(0.205, 0.885), Vector2(0.31, page.FLOOR), Vector2(0.45, page.FLOOR), Vector2(w - 0.30, page.FLOOR), Vector2(w - 0.105, 0.865), Vector2(w - 0.022, 0.67),
		Vector2(w - 0.018, 0.45), Vector2(w - 0.022, 0.24), Vector2(w - 0.086, 0.084), Vector2(w - 0.24, 0.020), Vector2(w - 0.45, 0.016), Vector2(0.20, 0.016), Vector2(-0.40, 0.020)]
	var curve := Curve2D.new()
	for k in points.size():
		var along: Vector2 = (points[mini(k + 1, points.size() - 1)] - points[maxi(k - 1, 0)])
		var near: float = minf(points[k].distance_to(points[maxi(k - 1, 0)]) if k else 9.0, points[k].distance_to(points[mini(k + 1, points.size() - 1)]) if k + 1 < points.size() else 9.0)
		along = along.normalized() * near * 0.36
		curve.add_point(points[k], -along, along)
	curve.bake_interval = 0.01
	_line = curve.get_baked_points()
	_run = PackedFloat32Array([0.0])
	for k in range(1, _line.size()):
		_run.append(_run[k - 1] + _line[k].distance_to(_line[k - 1]))
	_top = _run[-1]
	_rise = far_to(w - 0.24)
	_loop = _top + _line[0].distance_to(_line[-1])
	go = 0.4
	wake()

## On a fresh page it is still below.
func wake() -> void:
	go = -0.24
	_count = -1
	_shut()
	if page.night:
		_pose_asleep()

## Out of its egg, very small, at `x`.
func hatch(x: float) -> void:
	meal = 0.0
	grown = -4.0
	go = far_to(x) + 0.05
	_shut()
	_gulps.clear()
	_snap.at = -9.0

func leaving() -> bool:
	return not _door.is_empty()

## It is through. What it left by is a hole like any other now.
func _shut() -> void:
	_door = {}
	if page.gates.size() > 1:
		page.holes.append(page.gates.pop_back())

func ready(much: float) -> bool:
	return meal >= READY[who] * much

## Time for the parcel: it has eaten enough, and it has been up the side of its page.
func full() -> bool:
	return ready(1.0) and fposmod(go, _loop) > _rise + 0.55 or ready(1.8)

func girth() -> float:
	return lerpf(0.055, 0.086, clampf(grown / READY[who], 0, 1)) * kind.slim

func long() -> float:
	return clampf(4.0 + grown * (kind.most - 4) / READY[who], 1.0, kind.most)

## Whether it has left the floor.
func high() -> bool:
	return fposmod(go, _loop) > _rise and fposmod(go, _loop) < _top

## Smaller, away from the floor, where the words are near.
func _slim(s: float) -> float:
	return lerpf(1.0, 0.76, Art.ease((fposmod(s, _loop) - _rise) / 0.45))

## [where, which way, how far out of the hole, whether it is under the page]
func _place(s: float) -> Array:
	var past: float = s - _door.s if _door else -9.0
	s = fposmod(s, _loop)
	if s > _top:
		return [_line[-1].lerp(_line[0], (s - _top) / (_loop - _top)), Vector2.LEFT, 0.0, true]
	var k := clampi(_run.bsearch(s), 1, _run.size() - 1)
	var u := (s - _run[k - 1]) / maxf(0.0001, _run[k] - _run[k - 1])
	var at: Vector2 = _line[k - 1].lerp(_line[k], u)
	var out: float = Art.ease(minf(s, _top - s) / 0.13)
	if past > -0.13:
		out = minf(out, Art.ease(absf(past) / 0.13))
		at = _door.at.lerp(at, out)
	return [at, (_line[k] - _line[k - 1]).normalized(), out, past > 0]

func far_to(x: float) -> float:
	for k in _line.size():
		if _line[k].x >= x:
			return _run[k]
	return _top

# --- What it does.

func tick(delta: float) -> void:
	var lane = page.lane
	var stage = page.stage
	voice = lerpf(voice, clampf(lane.voice.get("voice", 0.0) * 1.35, 0, 1), 1.0 - exp(-delta * 26.0))
	grown = lerpf(grown, meal, 1.0 - exp(-delta * 5.0))
	if stage.clock > _wink + 0.16:
		_wink = stage.clock + page.rng.randf_range(1.6, 4.4)
	if page.night:
		stir = 0.0
		_pose_asleep()
		return
	if page.flyer.on:
		_watch()
		return
	_fresh = minf(1.0, _fresh + delta * 5.0)
	if _door:
		_go_home(delta)
		_pose()
		return
	var line: Dictionary = page.coming()
	var counting: bool = page.since > page.TURN * 0.5 and line and line.entry and line.beats and stage.bar > line.beats[0] - 0.25
	stir = lerpf(stir, 1.0 if lane.state == 3 or counting else 0.25, 1.0 - exp(-delta * 6.0))
	if counting:
		_count_in(line)
	else:
		_wander(stage.rate * 4 * delta, delta, lane)
	_pose()
	_open_gates()

func _wander(beats: float, delta: float, lane) -> void:
	if lane.state != 3 and go < 0.12:          # Only its head is out. It waits for its turn.
		if page.since > page.TURN * 0.55:
			go = lerpf(go, 0.055, 1.0 - exp(-delta * 7.0))
		return
	var surge: float = 0.45 + 1.1 * pow(sin(PI * fposmod(page.stage.beat, 1.0)), 2.0)
	var pace: float = kind.pace * (1.0 if who == "green" else surge) * stir * clampf(page.wide / 1.78, 1.0, 1.5)
	if fposmod(go, _loop) > _top:              # Below the page it hurries.
		pace = maxf(pace, (_loop - _top) / 2.4)
	elif high():
		pace *= 1.2
	go += pace * beats

## It has sung, and bites itself a way out. True when all of it has gone.
func leave() -> bool:
	if _door:
		return _tail > _door.s
	var s := fposmod(go, _loop) + 0.17
	if go < 0.2 or s > _top - 0.3:
		return true
	var way := _place(s)
	var big := maxf(0.080, girth() * 1.32) * _slim(s)
	var at: Vector2 = way[0] + Vector2(way[1].y, -way[1].x) * big * 1.15
	if not page._clear(at, big):
		wake()
		_fresh = 0.0
		return true
	_door = {s = go + 0.17, at = at}
	page.gates.append({at = at, size = 0.02, want = big, born = page.stage.clock, dies = INF, shape = 2, turn = 1.9})
	page.spill(at, 7, 1.0)
	_bite_at(at)
	return false

func _go_home(delta: float) -> void:
	stir = lerpf(stir, 1.0, 1.0 - exp(-delta * 9.0))
	var left: float = page.slack() / page.stage.tempo - 0.3       # It hurries if there is a count to come back for.
	go += delta * maxf(0.30 + 0.70 * minf(1.0, maxf(0.0, go - _door.s + 0.25) * 2.0), (_door.s + 0.05 - _tail) / maxf(0.25, left))
	if page.slack() <= 0 or _tail > _door.s + 0.05:
		wake()

## Four plates, and it reaches the next one on each beat.
func _count_in(line: Dictionary) -> void:
	var bar: float = page.stage.bar
	var beats: Array = line.beats
	var skip := maxi(0, 4 - beats.size())
	var n := 0
	while n < beats.size() and beats[n] <= bar:
		n += 1
	if _count != line.id:
		_count = line.id
		_eaten = n                   # A page that opens late has fewer plates to eat.
		var giver: int = page.stage.handoff.giver(page.lane.index, line.from)
		if giver >= 0:               # Whoever sang last has gone into a hole there, and this is where it leads.
			page.spill(_line[0], 16, 1.5, SCRAP[giver])
		if go > _stop(mini(n, beats.size() - 1) + skip):
			wake()
			_fresh = 0.0
		_from = go
		_then = bar
	if n > _eaten:
		_munch(n - 1 + skip)
		_eaten = n
		_from = go
		_then = bar
	if n < beats.size():
		var u := clampf((bar - _then) / maxf(0.01, beats[n] - _then), 0, 1)
		go = lerpf(_from, _stop(n + skip), Art.ease(Art.ease(u)))

## Where the head stands to eat from a plate.
func _stop(n: int) -> float:
	return far_to(page.foods[mini(n, page.foods.size() - 1)].at.x - 0.10)

func _munch(n: int) -> void:
	var food: Dictionary = page.foods[mini(n, page.foods.size() - 1)]
	if food.left & 1 and food.gone == INF and food.born <= page.stage.clock:
		food.left &= ~1
		food.jolt = page.stage.clock
		var at: Vector2 = food.at + page.BITES[0]
		page.punch(at, 0.056)
		_bite_at(at)

func _bite_at(at: Vector2) -> void:
	_snap = {at = page.stage.clock, to = at}
	_gulps.append(page.stage.clock)
	if _gulps.size() > 5:
		_gulps.pop_front()

## A word has landed.
func eat(mark: Dictionary) -> void:
	meal += 1.0
	if head:
		_bite_at(page.bite(head.at + head.way * 0.08 + Vector2(head.way.y, -head.way.x) * 0.02, mark.grade))

func _open_gates() -> void:
	var big := maxf(0.080, girth() * 1.32)
	if page.gates.is_empty() and go > -0.05:
		page.gates.append({at = _line[0], size = 0.02, want = big, shape = 1, turn = 0.4})
		page.spill(_line[0], 7, 1.0)
	if page.gates:
		page.gates[0].want = big

# --- How it holds itself.

## The lump of a bite on its way through the body.
func _lump(k: float) -> float:
	var sum := 0.0
	for at in _gulps:
		var age: float = page.stage.clock - at - 0.08
		if age > 0 and age < 1.2:
			sum += exp(-pow((k - age * 13.0) / 1.15, 2))
	return minf(sum, 1.2)

func _pose() -> void:
	var beat: float = page.stage.beat
	var r := girth()
	var many := long()
	rings.clear()
	var spots := _arch(many, r) if who == "green" else _crawl(many, r)
	for k in spots.size():
		var it: Array = spots[k]
		var size := r * _slim(it[0]) * _fresh * _taper(k, spots.size()) * (1.0 + 0.20 * _lump(k + 1)) * lerpf(0.35, 1.0, clampf(many - k, 0, 1))
		var place := _place(it[0])
		var up := Vector2(place[1].y, -place[1].x)
		var at: Vector2 = place[0] + up * (size * 1.42 + it[1]) * place[2]
		var turn: float = place[1].angle() + it[3] if not place[3] else 0.0
		size *= lerpf(0.80, 1.0, place[2])
		_tail = it[0]
		rings.append({at = at, turn = turn, size = Vector2(size * it[2], size / sqrt(it[2])), under = place[3], phase = beat + (k + 1) / 7.0, k = k, up = up, out = place[2]})
	var front := _place(go)
	var way: Vector2 = front[1]
	var up := Vector2(way.y, -way.x)
	var angle := way.angle() - (TAU if way.angle() > 2.0 else 0.0)
	_flip = move_toward(_flip, -1.0 if angle < -2.3 else 1.0, page.get_process_delta_time() * 14.0)
	var turn: float = angle * 0.50 if _flip > 0 else (angle + PI) * 0.50
	r *= _slim(go) * _fresh
	var nod := 0.10 * r * cos(TAU * beat) * stir
	head = {at = front[0] + (up * (r * 1.95 + nod)) * front[2], way = way, turn = (turn if not front[3] else 0.0) * front[2] + 0.05 * sin(PI * beat) * stir,
		under = front[3], size = r * 1.46 * lerpf(0.84, 1.0, front[2]), flip = _flip if absf(_flip) > 0.05 else 0.05}
	_reach()
	_watch()

## [how far round, how high, how much longer than at rest, turn] for each ring of a crawler.
func _crawl(many: float, r: float) -> Array:
	var spots := []
	var beat: float = page.stage.beat
	var s := go - r * 0.55
	for k in ceili(many):
		var squeeze: float = 1.0 + 0.30 * stir * sin(TAU * (beat + (k + 1) / 7.0))
		s -= r * _slim(s) * 0.98 * squeeze * _taper(k, ceili(many)) * clampf(many - k, 0.2, 1)
		spots.append([s, r * 0.55 * maxf(0.0, 1.0 - squeeze) / 0.30 * stir, squeeze, 0.0])
	return spots

## A looper: the tail steps up to the front feet, the back stands in an arch, and then the front goes on.
func _arch(many: float, r: float) -> Array:
	var full := many * r * 0.92 * _slim(go)
	var step: float = minf(kind.pace * 2.0, full * 0.62) * clampf(stir * 1.3 - 0.3, 0, 1)
	var p: float = fposmod(page.stage.beat / 2.0, 1.0)
	var front := step * ((Art.ease((p - 0.5) * 2.0) if p > 0.5 else 0.0) - p)
	var back := step * ((Art.ease(p * 2.0) if p < 0.5 else 1.0) - p)
	var chord := full - (back - front)
	var high := minf(0.235, sqrt(maxf(0.0, 3.0 * chord * (full - chord) / 8.0)) * 1.15)
	var points := PackedVector2Array()
	var run := PackedFloat32Array([0.0])
	for k in 25:
		var u := k / 24.0
		points.append(Vector2(-chord * (u - 0.055 * high / 0.2 * sin(TAU * u)), high * pow(sin(PI * u), 2)))
		if k:
			run.append(run[k - 1] + points[k].distance_to(points[k - 1]))
	var spots := []
	for k in ceili(many):
		var want: float = run[-1] * (k + 0.75) / many
		var n := clampi(run.bsearch(want), 1, 24)
		var at := points[n - 1].lerp(points[n], clampf((want - run[n - 1]) / maxf(0.0001, run[n] - run[n - 1]), 0, 1))
		var way := points[n - 1] - points[n]
		spots.append([go + front + at.x, at.y, clampf(run[-1] / full, 0.8, 1.25), atan2(-way.y, way.x)])
	return spots

func _taper(k: int, many: int) -> float:
	return [0.70, 0.86, 0.95][many - 1 - k] if many - 1 - k < 3 else (0.93 if k == 0 else 1.0)

## The bite: back a little, a lunge, and home. The neck follows.
func _reach() -> void:
	var age: float = page.stage.clock - _snap.at
	if age > 0.42:
		return
	var far: float = Art.ease(age / 0.055) if age < 0.055 else 1.0 - Art.ease((age - 0.10) / 0.30)
	var pull: Vector2 = _snap.to - head.at             # As far as the mouth has to go, not the whole head.
	pull = pull.limit_length(clampf(pull.length() - 0.55 * head.size, 0.03, 0.30)) * far
	if head.under:
		pull *= 0.4
	head.at += pull
	head.turn += clampf(pull.x * 1.4, -0.35, 0.35)
	head.size *= 1.0 + 0.14 * sin(minf(1.0, age / 0.20) * PI)
	for k in mini(4, rings.size()):
		if rings[k].under == head.under:
			rings[k].at += pull * [0.66, 0.40, 0.20, 0.07][k]

func _watch() -> void:
	var stage = page.stage
	var want := Vector2(0.75, 0.10)
	if stage.clock - _snap.at < 0.35:
		want = (_snap.to - head.at).limit_length(0.1) * 10.0 * Vector2(signf(_flip), 1)
	elif page.lane.state != 3:        # Waiting, it looks up at the words and at its plates.
		want = Vector2(0.9, 0.35) if floori(stage.beat / 4) % 2 else Vector2(0.55, -0.85)
	elif voice > 0.25:
		want = Vector2(0.45, -0.75)
	_look = _look.lerp(want, 1.0 - exp(-page.get_process_delta_time() * 10.0))

## On the leaf, breathing.
func _pose_asleep() -> void:
	var stage = page.stage
	var sway := sin(stage.beat * PI / 4) if stage.rate > 0 else sin(stage.clock * 1.5)
	var on: Transform2D = page.leaf(sway)
	var r := girth() * 1.25
	var many := ceili(long())
	var gap: float = minf(r * 0.92, 0.86 / many)
	rings.clear()
	var x := 0.98
	for k in many:
		x -= gap * _taper(k, many) * (1.25 if k == 0 else 1.0)
		var breath := 1.0 + 0.045 * sin(stage.clock * 2.1 - k * 0.42)
		var size := r * _taper(k, many)
		var foot: Vector2 = on * Vector2(x / 1.30 * 1000, -8 - 26 * sin((x - 0.10) * PI)) / page.tall
		rings.append({at = foot + Vector2(0, -size * 0.92 * breath), turn = -0.05 + 0.10 * sin(k * 1.7), size = Vector2(size, size * breath), under = false, phase = 0.0, k = k, up = Vector2.UP, out = 0.0})
	var breath := 1.0 + 0.03 * sin(stage.clock * 2.1 + 0.4)
	head = {at = (on * Vector2(985 / 1.30, -14) / page.tall) + Vector2(0.0, -r * 1.24 * breath), way = Vector2.RIGHT, turn = 0.20 - 0.14 * page.soon, under = false, size = r * 1.46 * breath, flip = 1.0}
	_look = _look.lerp(Vector2(-0.2, -0.8), 0.06)

# --- How it is drawn: from tail to head, each ring over the one behind it.

func paint(canvas: Control, under: bool) -> void:
	if page.flyer.on and page.flyer.hides():
		return
	var n: float = page.tall / 138.0
	var many := rings.size()
	for k in range(many - 1, -1, -1):
		var it := rings[k]
		if it.under != under:
			continue
		var at: Vector2 = it.at * page.tall
		var size: Vector2 = it.size * n
		var down: Vector2 = -it.up
		if not page.night and it.out > 0.02 and not (who == "green" and k > 2 and k < many - 2):
			_boots(canvas, it, at, size.y, down)
		if who == "gold" and k % 2 == 0:
			var flick: float = 0.12 * sin(TAU * it.phase + 0.8)
			Art.put(canvas, "gold-trim", Transform2D(it.turn + flick, Vector2.ONE * size.y * 0.82, 0, at - size.y * 112 * down.rotated(0)))
		elif k == many - 1 and who == "red":
			Art.put(canvas, "red-trim", Transform2D(it.turn - 0.75 + 0.2 * sin(TAU * it.phase), Vector2.ONE * size.y * 0.8, 0, at + Vector2(-60, -84).rotated(it.turn) * size.y))
		elif k == many - 1 and who == "green":
			Art.put(canvas, "green-trim", Transform2D(it.turn - 1.45 + 0.25 * sin(TAU * it.phase), Vector2.ONE * size.y * 0.95, 0, at + Vector2(-66, -20).rotated(it.turn) * size.y))
		Art.put(canvas, "%s-ring%d" % [who, k % 6], Transform2D(it.turn, size, 0, at))
		if who == "blue":
			Art.put(canvas, "blue-trim", Transform2D(it.turn + 0.07 * sin(TAU * it.phase), Vector2(size.x * 0.80, size.y * (0.50 + 0.05 * sin(TAU * it.phase + 1.0))), 0.10 * sin(TAU * it.phase), at + Vector2(0, 66).rotated(it.turn) * size.y))
	if head and head.under == under:
		face(canvas, head.at * page.tall, head.turn, head.size * page.tall / 172.0, head.flip)

## Two to a ring. They swing as the wave goes by.
func _boots(canvas: Control, it: Dictionary, at: Vector2, size: float, down: Vector2) -> void:
	for n in 2:
		var phase: float = TAU * (it.phase + 0.18 * n)
		var swing: float = 0.42 * sin(phase) * stir
		var lift: float = 1.0 - 0.24 * maxf(0.0, cos(phase)) * stir
		var root: Vector2 = at + (down * 104 + down.orthogonal() * (-34.0 if n else 34.0)) * size
		Art.put(canvas, "%s-boot%d" % [who, n], Transform2D(down.angle() - PI / 2 + swing, Vector2(0.95, lift) * size * it.out, 0, root), Color.WHITE if n else Color(0.72, 0.72, 0.78))

## The face, at any size, for the walk and for the butterfly.
func face(canvas: CanvasItem, at: Vector2, turn: float, size: float, flip := 1.0, asleep: bool = page.night) -> void:
	var stage = page.stage
	var base := Transform2D(turn, Vector2(flip, 1) * size, 0, at)
	var beat: float = stage.beat if stage.rate > 0 else 0.0
	var droop: float = 0.55 if asleep else 0.0
	for n in 2:
		var side := 1 if n else -1
		var swing: float = side * (kind.lean + droop * (1.0 - page.soon)) + 0.13 * sin(TAU * beat - 0.9 + n * 0.5) * (0.25 + 0.75 * stir)
		Art.put(canvas, who + "-feeler", base * Transform2D(swing, Vector2(side, 1) * kind.feel, 0, kind.feelers[n]))
	Art.put(canvas, who + "-head", base)
	var shut := [kind.lids, kind.lids]
	if asleep:          # First one eye opens, and then the other.
		shut = [1.0 - 0.72 * Art.ease((page.soon - 0.62) * 3.0), 1.0 - 0.80 * Art.ease(page.soon * 3.0)]
	elif stage.clock > _wink:
		shut = [1.0, 1.0]
	for n in 2:
		var eye: Vector2 = kind.eyes[n]
		var big: float = kind.wide[n]
		Art.put(canvas, who + "-eye", base * Transform2D(0, Vector2.ONE * big, 0, eye))
		if shut[n] < 0.97:
			Art.put(canvas, who + "-pupil", base * Transform2D(0, Vector2.ONE * big, 0, eye + _look.limit_length(1.0) * Vector2(17, 21) * big))
		if shut[n] > 0.02:
			Art.put(canvas, who + "-lid", base * Transform2D(0, Vector2(big, big * lerpf(0.25, 1.32, shut[n])) * 1.0, 0, eye + Vector2(0, lerpf(-62, 2, shut[n])) * big))
	var bite: float = stage.clock - _snap.at
	var open: float = maxf(voice, 1.0 - absf(bite - 0.04) / 0.07) if not page.night else 0.0
	if open > 0.10:
		Art.put(canvas, who + "-mouth", base * Transform2D(0, Vector2(0.52 + 0.20 * open, 0.12 + 0.62 * open), 0, kind.mouth + Vector2(0, 10 * open)))
	else:
		Art.put(canvas, who + "-smile", base * Transform2D(0, Vector2.ONE * (0.72 if page.night else 0.86), 0, kind.mouth))
