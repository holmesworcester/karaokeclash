extends Control
## One picture of the page: a hero, a shield wall that loses its nerve, and what each word does to it.
## Places are in units from the middle of the ground. A mirrored picture is drawn the other way round.

const Pen := preload("res://themes/gaul/pen.gd")
const Cast := preload("res://themes/gaul/cast.gd")
const Gags := preload("res://themes/gaul/gags.gd")
const Lane := preload("res://core/lane.gd")
const LEGION := 0.78
const APART := 74.0        ## From one shield of the wall to the next.
const FLIGHT := 1.5        ## Seconds, for the great flight in a rest.
const SKID := 46.0         ## How far the boar shoves a man in the course of a line.
const CROWD := 6           ## The most men on the hill.
const NUMERALS := ["", "I", "I I", "I I I", "I I I I"]
const THUMPS := [["TOK!", "KLONK!", "BADONG!", "PLONK!"], ["TOOT!", "PWEET!", "BROOOT!", "POUET!"], ["BOING!", "POMF!", "GROINK!", "BADOUM!"], ["TOC!", "HONK!", "KWAAK!", "TAK!"]]
const LAUNCHES := ["ZWIIIP!", "BADABOUF!", "FRRRTTT!", "TCHAKABOUM!"]
const SCENERY := [["hut", -416.0, 1.06, -22.0], ["oak", 446.0, 1.0, -24.0], ["hut", 740.0, 1.2, -16.0], ["oak", -700.0, 1.2, -20.0], ["menhir", -890.0, 1.1, -8.0], ["menhir", 910.0, 0.9, -8.0],
	["oak", 1130.0, 1.1, -18.0], ["hut", -1120.0, 1.1, -18.0], ["tuft", -300.0, 0.9, 16.0], ["tuft", 330.0, 1.0, 14.0], ["tuft", 130.0, 0.6, -36.0], ["tuft", -120.0, 0.55, -40.0], ["tuft", -620.0, 1.0, 14.0], ["tuft", 620.0, 0.9, 14.0]]

var stage: Node
var lane: Lane
var pen: Pen
var words := Rect2()            ## The room of the words, in this window.
var reading := 0.0              ## 1 while words are up. The heroes duck under them.
var flip := 1.0
var unit := 1.0
var zoom := 1.0
var close := 0.0                ## 1 when there is only room for the hero and one man.
var ground := 0.0              ## How far down the ground is.
var world := Transform2D.IDENTITY
var lips := Vector2.ZERO        ## Where the hero's mouth is, in this window.
var idle := 0.0                 ## 1 when nobody has sung here for a while.
var burst := 0.0                ## Rays behind a launch, 1 falling to 0.
var feast := 0.0                ## How far the banquet has taken over.
var press := 0.35               ## How far the man is pushed down.
var _speed := 0.0
var _duck := 0.0
var _guard := 0.0               ## 1 while the last legionary stands in his place.
var _turn: Dictionary = {}      ## The line that the latest wall was for.
var _word := {}
var _was := 9.0
var _soon := 9.0
var _span := 1.0
var _hit := -9.0
var _dizzy := 0.0
var _launched := 0              ## Since the last banquet.
var _left_at := -9.0            ## When somebody last flew out of his sandals.
var _gag := -1
var _crew := 1                  ## Men on the hill.
var _joined := -9.0             ## When the latest of them came.
var _flyers: Array[Dictionary] = []
var _marks: Array[Dictionary] = []

func dress(rect: Rect2, mirrored: bool) -> void:
	position = rect.position
	size = rect.size
	flip = -1.0 if mirrored else 1.0
	_aim()

func forget() -> void:
	_launched = 0
	_crew = 1
	feast = 0.0
	_turn = {}
	_flyers.clear()
	_marks.clear()

## The ground is at the foot of the window, and the figures fit between it and the words.
func _aim() -> void:
	var base := minf(size.y / 540, size.x / 900)
	ground = size.y * 0.95
	var roof := lerpf(0.05 * size.y, words.end.y, _duck)
	var fits := (ground - roof) / (lerpf(330.0, 238.0, _duck) * base)
	zoom = clampf(fits, 0.72, 1.1)
	# With too little room it is a close view of two: they stand a little lower, and the rest is gone.
	close = smoothstep(0.75, 0.55, fits)
	ground += 0.05 * size.y * close
	unit = base * zoom
	var age: float = stage.clock - _left_at
	var kick := 8 * unit * exp(-age * 7) * sin(age * 60)
	world = Transform2D(Vector2(flip * unit, 0), Vector2(0, unit), Vector2(size.x / 2, ground + kick))

func home() -> Vector2:
	return Vector2(-218, 0)

func contact() -> Vector2:
	return home() + Vector2(Cast.REACH[lane.index] + (SKID * press if lane.index == 2 else 0.0), 0)

func tick(delta: float) -> void:
	_duck = lerpf(_duck, reading, 1 - exp(-delta * 5))
	_aim()
	_listen()
	if lane.line and lane.line.entry and lane.to_go < Lane.NOTICE + 0.5:
		_turn = lane.line
	burst *= exp(-delta * 3.2)
	_dizzy = maxf(0.0, _dizzy - delta * 0.9)
	# He is a spring: each word pushes him further down, and the end of a line lets him go.
	var want := 0.35
	if lane.state == Lane.SING:
		var done: int = lane.line.words.reduce(func(n, w): return n + int(w.from <= stage.bar), 0)
		want = 0.4 + 0.6 * done / lane.line.words.size()
	_speed += ((want - press) * 320 - _speed * 17) * delta
	press = clampf(press + _speed * delta, 0.1, 1.25)
	var here := lane.state == Lane.SING or lane.count > 0 or (lane.focus < 0 and _was < 1.0)
	_guard = move_toward(_guard, 1.0 if here else 0.0, delta * (5.0 if here else 1.1))
	var party: bool = _launched >= 2 and _was > 0.9 and lane.to_go > Lane.NOTICE + 1.5 and stage.rate > 0
	feast = move_toward(feast, 1.0 if party else 0.0, delta * 0.8)
	if feast >= 1.0 and lane.to_go < Lane.NOTICE + 2.5:
		_launched = 0
	idle = move_toward(idle, 1.0 if _was > 3.0 and lane.to_go > Lane.NOTICE + 1 and not party else 0.0, delta * 0.7)
	_flyers = _flyers.filter(func(it): return stage.clock - it.at < it.life + 0.5)
	_marks = _marks.filter(func(it): return stage.clock - it.at < it.life)
	queue_redraw()

## The words on either side of now. A new one is a thump.
func _listen() -> void:
	var last := {}
	var next := {}
	var from := lane.focus if lane.focus >= 0 else lane.lines.size() - 1
	for n in range(maxi(0, from - 1), mini(lane.lines.size(), from + 2)):
		for word in lane.lines[n].words:
			if word.from <= stage.bar:
				last = word
			elif next.is_empty():
				next = word
	_was = (stage.bar - last.from) / stage.tempo if last else 9.0
	_soon = (next.from - stage.bar) / stage.tempo if next else 9.0
	_span = minf(_was + _soon, 9.0)
	if last and last != _word and _was < 0.12 and stage.rate > 0:
		_speed += 7.0
		_mark("dust", 0.4, contact() + Vector2(0, 2), 17, last.id)
	_word = last

func _mark(kind: String, life: float, spot: Vector2, large: float, seed_: int, more := {}) -> void:
	_marks.append({kind = kind, at = stage.clock, life = life, spot = spot, size = large, seed = seed_}.merged(more))

func landed(mark: Dictionary) -> void:
	match mark.kind:
		0:
			_hit = stage.clock
			if _guard > 0.5:
				_mark("star", 0.2, _struck(), 66.0 + 18 * mark.grade, mark.id)
				for side in [-1, 1]:
					_mark("dust", 0.45, contact() + Vector2(side * 62, -4), 9.0 + 4 * mark.grade, mark.id + side)
			if not _marks.any(func(it): return it.kind == "sound"):
				var side: int = mark.streak % 3
				_sound(THUMPS[lane.index][(mark.streak * 2 + mark.grade) % 4], 0.55, [Vector2(136, -92), Vector2(196, -60), Vector2(142, -30)][side], 24.0 + 4 * mark.grade, [-0.12, 0.08, -0.05][side])
		1:
			_dizzy = minf(4.0, _dizzy + 1.0)
		2:
			_dizzy = 4.0
			_mark("star", 0.3, _struck(), 130, mark.id)
			_sound("DZOIIING!", 0.8, Vector2(150, -80), 34, -0.1)
		3:
			_launch(mark.grade)

## Lettered noise, for a desk that wants a theme to have words of its own.
func _sound(text: String, life: float, from: Vector2, large: float, lean: float) -> void:
	if stage.callouts:
		_mark("sound", life, contact() + from, large, 0, {text = text, lean = lean})

## The better the line, the better the gag, and never the same one twice running. While the song hurries on it
## is a short one, and one more man climbs the hill to see. In a rest they all go up together.
func _launch(grade: int) -> void:
	var room := _soon - 0.12
	var big := room > 0.9
	_gag = grade - 1 if grade - 1 != _gag else (_gag + 2) % 3
	_flyers.append({at = stage.clock, life = minf(FLIGHT, room) if big else 0.75, big = big, kind = Gags.PLAN[lane.index][_gag], crew = _crew if big and idle < 0.5 and close < 0.5 else 0, seed = _launched})
	_joined = stage.clock + (_flyers[-1].life if big else 0.1)
	_crew = 2 if big else mini(_crew + 1, CROWD)
	_launched += 1
	_left_at = stage.clock
	_hit = stage.clock
	_guard = 0.0
	press = 0.35
	burst = (0.6 if big else 0.3) + 0.12 * grade
	_marks.clear()
	_mark("star", 0.26, contact() + Vector2(0, -80), 210 if big else 150, 3)
	for k in 3:
		_mark("dust", 0.8 if big else 0.55, contact() + Vector2((90 if big else 62) * (k - 1), -14), 80 if big else 46, k)
	_sound(LAUNCHES[(_launched + lane.index) % 4], 1.15, Vector2(190, -56), 32.0 + 2 * grade, -0.13)

## Where the weapon meets the shield.
func _struck() -> Vector2:
	return contact() + (Vector2(-44, -56) if lane.index == 2 else Cast.crown(press) * LEGION)

## 0 when the weapon is up, 1 when it touches. It is down exactly on the word.
func _strike() -> float:
	var ready_ := lerpf(0.13 + 0.03 * sin(TAU * stage.beat), -0.1, smoothstep(0.5, 0.12, _soon))
	# It rests on the shield for a moment, long enough to be seen.
	var s := lerpf(ready_, 1.0, exp(-maxf(0, _was - minf(0.1, _span * 0.3)) * 17))
	if lane.state == Lane.SING or lane.to_go < 0.1:
		s = lerpf(s, 1.0, pow(clampf(1 - _soon / 0.085, 0, 1), 1.6))
	var since: float = stage.clock - _left_at
	if _flyers and _flyers[-1].kind == "nail" and since < Gags.GAG:
		return 1 - 0.4 * absf(sin(3 * PI * since / Gags.GAG))
	return s + 0.3 * exp(-since * 9) if lane.index == 0 else s

func _act() -> Dictionary:
	var awake := smoothstep(0.12, 0.75, lane.heat)
	var since: float = stage.clock - _left_at
	var held = Gags.held(_flyers[-1], since, contact() + Vector2(0, -Gags.MIDDLE), home()) if _flyers else null
	return {strike = lerpf(0.3, _strike(), awake), awake = awake, beat = stage.beat, voice = clampf(lane.voice.get("voice", 0.0), 0, 1), top = _struck() - home(),
		was = _was, soon = _soon, clock = stage.clock, duck = _duck, since = since, held = held - home() if held != null else null}

func _figure(at: Vector2, size_ := 1.0, turned := false, turn := 0.0) -> Transform2D:
	return world * Pen.place(at, turn, Vector2(-size_ if turned else size_, size_))

func _draw() -> void:
	pen.on = self
	var away := smoothstep(0.0, 0.5, feast) * 460
	var near := smoothstep(1.0, 0.5, feast) * 460
	var still := world
	if away < 459:
		world = still * Pen.place(Vector2(0, away))
		_scenery()
		_cohort()
		_helmets()
		_scout()
		_stars()
		_legion()
		var said := Cast.hero(lane.index, pen, _figure(home()), _act())
		if feast < 0.1:
			lips = lips.lerp(said, 0.2)
	if near < 459:
		world = still * Pen.place(Vector2(0, near))
		_banquet()
	world = still
	_flights()
	_effects()
	if reading > 0.01:
		pen.cloud(words.grow_individual(0.2 * size.x, 0.4 * size.y, 0.2 * size.x, 0.13 * size.y), 0.8 * reading)

func _moon() -> Color:
	return Color.WHITE.lerp(Color(0.46, 0.52, 0.8), smoothstep(0.1, 0.8, feast))

## Whatever stands on the ground hops when a wave runs through it.
func _scenery() -> void:
	for it in SCENERY:
		if absf(it[1]) * unit > size.x / 2 + 170 * unit:
			continue
		var since: float = stage.clock - _hit - absf(it[1] - contact().x) / 1500
		var hop := 26 * sin(PI * since / 0.2) if since > 0 and since < 0.2 else 0.0
		var sway := 0.012 * sin(PI * stage.beat / 2 + it[1]) + (0.07 * burst * sin(stage.clock * 9) if it[0] == "oak" else 0.0)
		pen.put(it[0], _figure(Vector2(it[1], it[3] - hop), it[2] * (1 - close), false, sway if it[0] != "menhir" else 0.0), _moon())

## The rest of them watch from the hill and hop with every blow.
func _cohort() -> void:
	var here := (1 - idle) * (1 - close)
	if here < 0.05:
		return
	var age: float = stage.clock - _joined
	var many: int = _crew
	if _flyers and _flyers[-1].big and age < 0:
		return
	for k in many:
		var fresh := smoothstep(0.0, 0.3, age) if k == many - 1 or _crew == 2 else 1.0
		var since: float = stage.clock - _hit - 0.05 - k * 0.045
		var hop := 46 * sin(PI * since / 0.26) if since > 0 and since < 0.26 else 0.0
		var land := exp(-(since - 0.26) * 12) if since > 0.26 else 0.0
		var spring := here * fresh * (1 + 0.25 * sin(PI * fresh)) * (1 - 0.18 * land + 0.03 * sin(TAU * stage.beat + k))
		if spring > 0.02:
			pen.put("recruit", world * Pen.place(_post(k) - Vector2(0, hop), 0.05 * sin(PI * stage.beat + k), Vector2(-0.42 * (1 + 0.12 * land), 0.42 * spring)))

## Where man number k stands on the nearer hill, which has the same shape in the shader.
func _post(k: int) -> Vector2:
	var x := 446.0 - 58 * k
	return Vector2(x, -40 - 0.8 * (sin((x + 300) * 0.0052 + 4.2) * 26 + sin((x + 300) * 0.0127 + 9.66) * 11))

## One for each man who has left. The pile is the only score, and it can only grow.
func _helmets() -> void:
	for k in mini(_launched, 7):
		var age: float = stage.clock - _left_at if k == _launched - 1 else 9.0
		var drop := 260 * pow(clampf(1 - age / 0.5, 0, 1), 2) if age < 9 else 0.0
		var sway := sin(PI * stage.beat + k * 0.5) * 0.012 * k
		pen.put("helmet", _figure(Vector2(-408 + sway * 60, 12 - (21 * k + drop) * (1 - close)), 0.8 * (1 - close), false, sway + 0.05 * sin(k * 2.6)))

## While a window rests, a tortoise of one man creeps closer. Every other bar he thinks that he was seen.
func _scout() -> void:
	if idle <= 0:
		return
	var part := fposmod(stage.bar, 2.0)
	var up := smoothstep(0.0, 0.14, part) * smoothstep(1.06, 1.0, part)
	var way := (floorf(stage.bar / 2) + clampf(part, 0, 1)) * 64
	var back := fposmod(way, 640) > 320
	var spot := Vector2(430 - pingpong(way, 320) + 700 * smoothstep(1, 0, idle), 2)
	var step := sin(TAU * stage.beat)
	var man := _figure(spot, LEGION, not back)
	pen.shade(man, 74)
	if up > 0.05:
		Cast.soldier(pen, man * Pen.place(Vector2.ZERO, 0, Vector2(1, up)), {press = 0.95, step = step, fear = 0.55, look = Vector2(sin(stage.clock * 2.1), 0.1)})
	pen.put("roof", man * Pen.place(Vector2(0, lerpf(-18, Cast.crown(0.95).y - 4 * absf(step), up)), 0.05 * step * up))

func _legion() -> void:
	if _turn:
		for n in [4, 3, 2]:
			_waverer(n)
	if stage.clock - _left_at < 2.2 and _launched > 0:
		var age: float = stage.clock - _left_at
		pen.put("empty", _figure(contact() + Vector2(4 + 34 * smoothstep(0.15, 0.4, age), -26 * absf(sin(age * 9)) * exp(-age * 4)), LEGION * smoothstep(2.2, 1.9, age)))
	# The last one, who has nobody left to hide behind.
	var waiting: bool = lane.state != Lane.SING and _turn and lane.to_go > 0 and lane.to_go < Lane.NOTICE + 0.5
	if waiting:
		_waverer(1)
	elif _guard > 0.01 and (_turn or _was < 9):
		_last_man()

func _last_man() -> void:
	var singing := lane.state == Lane.SING
	var slide := 1.0 - pow(1.0 - _guard, 3) if singing else _guard
	var jolt := clampf(1 - (stage.clock - _hit) / 0.16, 0, 1) if _hit > _left_at else 0.0
	var how := {press = press, roof = lane.index != 2, brace = lane.index == 2, fear = 1.0 if jolt > 0 else 0.65, hit = jolt, tilt = 0.12 * sin(stage.clock * 31) * jolt, look = Vector2(0.8, -0.9), lean = 0.3 * (1 - slide) if singing else 0.0}
	if lane.index == 2:
		how.merge({press = 0.5 * jolt, look = Vector2(0.9, 0.1), lean = -0.12 - 0.22 * press - 0.12 * jolt}, true)
	var leaving := not singing and _was > 0.4
	if leaving:
		how.merge({step = sin(stage.clock * 16), press = 0.1, lean = 0.0}, true)
	var spot := contact() + Vector2((1 - slide) * 640, 0)
	Cast.soldier(pen, _figure(spot, LEGION, not leaving), how)
	_circle_of_stars(spot + Cast.crown(how.press) * LEGION * 0.72)

## When soldier number n of the wall runs for it, in bars.
func _flees(n: int) -> float:
	var beats: Array = _turn.beats
	if n == 1 or beats.is_empty():
		return INF
	return beats[clampi(beats.size() - n + 1, 0, beats.size() - 1)]

func _waverer(n: int) -> void:
	if _turn.beats.is_empty():
		return
	var bar: float = stage.bar
	var first: float = _turn.beats[0]
	var start := maxf(_turn.from - Lane.NOTICE, _turn.from - _turn.gap + 0.1)
	var long := minf(1.6, (first - start) * 0.75)
	var spot := contact() + Vector2((n - 1) * APART, 0)
	var gone: float = (bar - _flees(n)) / stage.tempo
	if long < 0.12 or bar < start or gone > 1.6:
		return
	var walk := clampf((bar - start) / long, 0, 1)
	spot.x += (1 - walk) * 760
	var marching := walk < 1
	var large := LEGION * (1.0 if n == 1 else 1 - close)
	var count: int = lane.count if _turn == lane.line else 0
	var fear := clampf(1.0 - lane.to_go / 1.5, 0.2, 1.0) if _turn == lane.line else 1.0
	if gone > 0.08 and large < 0.05:
		return
	if gone > 0.08:
		# Shield down, and off over the hill with it all.
		var fall := clampf((gone - 0.08) / 0.3, 0, 1)
		if gone < 1.1:
			pen.put("shield", _figure(spot + Vector2(0, -52 + 46 * fall * fall), large * smoothstep(1.1, 0.95, gone), false, 0.5 * fall) * Pen.place(Vector2.ZERO, 0, Vector2(1, 1 - 0.75 * fall)))
		var run := pow(maxf(0, gone - 0.2), 1.5) * 900 - 14 * sin(PI * clampf((gone - 0.08) / 0.12, 0, 1))
		for k in 4:
			var t := (gone - 0.2 - k * 0.09) / 0.5
			if t > 0 and t < 1:
				var trail: Vector2 = world * (spot + Vector2(pow(k * 0.09, 1.5) * 900 - 10, -8))
				pen.puff(trail, 24 * unit, t, k + n)
		Cast.soldier(pen, _figure(spot + Vector2(run, -10 * absf(sin(gone * 30))), large, false, 0.16), {run = gone * 34, wave = gone * 40, fear = 1.0, look = Vector2(0.7, 0), press = 0.05})
		return
	var shake := (0.0 if marching else fear * fear * 3.2) * (1.8 if n == count else 1.0)
	var jump := 0.0
	if n == count or count > 0 and n == 1 and close > 0.5:
		jump = 34 * sin(PI * minf(1.0, lane.into / 0.42))
	var step := sin(PI * stage.beat + n * PI) if marching else 0.0
	spot += Vector2(sin(stage.clock * 61 + n * 2) * shake, -7 * absf(step) - jump)
	if large > 0.05:
		Cast.soldier(pen, _figure(spot, large, true), {press = 0.42 - 0.3 * (jump / 34), roof = true, plate = true, step = step, fear = fear, tilt = 0.05 * sin(stage.clock * 47 + n) * shake / 3,
			lift = 8 * jump / 34, look = Vector2(1, -0.2) if fear > 0.35 else Vector2(0.6 * sin(stage.clock * 1.3 + n), 0)})
	if n == count:
		pen.sound(NUMERALS[n], world * Vector2(size.x / 2 / unit - 80, -64 - 70 * close), 60 * unit / minf(1, sqrt(zoom)), lane.into * 0.25 / stage.tempo, 0.25 / stage.tempo, Color.WHITE, 0.0, 0.0)
	if fear > 0.5 and not marching and large > 0.05:
		for k in 2:
			var t := fposmod(stage.clock * 1.6 + k * 0.5 + n * 0.3, 1.0)
			var drop := spot + Vector2(-20 + 50 * k, -150) + Vector2((k * 2 - 1) * 26 * t, -30 * sin(PI * t * 0.8))
			pen.ball(world * Pen.place(drop, 0, Vector2(0.8, 1.3)), Vector2.ZERO, 5 * (1 - t), Color("d9f3ff"), 1.8)

func _circle_of_stars(spot: Vector2) -> void:
	for k in ceili(_dizzy):
		var turn: float = stage.clock * 5 + TAU * k / maxf(1, ceilf(_dizzy))
		pen.star(world * (spot + Vector2(cos(turn) * 62, sin(turn) * 15)), 11 * unit * minf(1, _dizzy - k + 0.2), turn, Color("ffe24a"))

func _flights() -> void:
	for it in _flyers:
		var age: float = stage.clock - it.at
		Gags.scatter(pen, world, range(it.crew).map(_post), (age - 0.12) / minf(1.15, it.life - 0.1))
		Gags.fly(pen, world, it, age, contact() + Vector2(0, -Gags.MIDDLE), home(), size.x / 2 / unit, LEGION)

func _banquet() -> void:
	lips = lips.lerp(world * Vector2(26, -196), 0.2)
	var beat: float = stage.beat
	var order := [0, 1, 4, 2, 3]
	order.erase(lane.index)
	order.insert(2, lane.index)
	pen.put("hut", _figure(Vector2(-404, -96), 0.8), _moon())
	pen.put("oak", _figure(Vector2(414, -96), 0.8), _moon())
	for k in 5:
		Cast.guest(order[k], pen, _figure(Vector2((k - 2) * 156 - 8, -108), 1.02 if k == 2 else 0.88, k > 2), beat, stage.clock)
	pen.put("table", _figure(Vector2(0, -78), 1.24))
	for k in 6:
		var spot := Vector2(-450 + 180 * k, -404 + 26 * absf(k - 2.5))
		if k < 5:
			pen.brush(world, spot, spot + Vector2(90, 44), Vector2(-450 + 180 * (k + 1), -404 + 26 * absf(k - 1.5)), 2.6)
		var glow: float = 0.75 + 0.25 * sin(PI * beat + k * PI)
		pen.ball(world, spot + Vector2(0, 14), 13, Color("ffd76a").lerp(Color("fff6cf"), glow), 3)

## The flash of a hit is behind the figures, so that nobody misses a face.
func _stars() -> void:
	for it in _marks:
		if it.kind == "star":
			var t: float = (stage.clock - it.at) / it.life
			pen.star(world * (it.spot as Vector2), it.size * unit * (0.75 + 0.45 * t), it.seed * 1.3, Color("fff3b0") if t < 0.4 else Color("ffd23d"), 9, 0.46)
			pen.rays(world * (it.spot as Vector2), it.size * unit * 1.25, t, it.seed)

func _effects() -> void:
	for it in _marks:
		var age: float = stage.clock - it.at
		var spot: Vector2 = world * (it.spot as Vector2)
		match it.kind:
			"dust":
				pen.puff(spot, it.size * unit * 1.4, age / it.life, it.seed)
			"sound":
				pen.sound(it.text, spot, it.size * unit, age, it.life, Color("ffe24a"), it.lean)
