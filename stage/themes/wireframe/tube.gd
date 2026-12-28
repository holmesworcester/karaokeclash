extends RefCounted
## One window: a tank that rolls through the land in time, seen from right behind its turret, and all that comes at it.

const Lane := preload("res://core/lane.gd")
const Land := preload("res://themes/wireframe/land.gd")
const ROAD := 40.0          ## Of road in a bar.
const HIGH := 4.4           ## The eye over the ground.
const LEVEL := 0.38         ## The horizon, down the window.
const WAIST := [1.3, 1.9, 2.0, 1.6]  ## How high the middle of each kind is.
const BULK := 3.0           ## How much larger they are than drawn.
const HIP := 15.0           ## The belly of the great walker, over the ground.
const TANK := 5.6           ## How far ahead the tank is.
const LAST := 1.5           ## Seconds that a wreck flies.
const ROCKS := 8            ## Thrown by the volcano at once.
const RANGE := Vector3(1, 1.7, 1)    ## How far the mountains are stretched, and the volcano.
const CONE := Vector3(1.7, 2.1, 1)
const CRATER := Vector3(-0.5, 35.5, -100)

var i: int
var lane: Lane
var stage: Node
var beam
var models
var land := Land.new()
var born: float             ## When this tube was switched on.

var rect: Rect2
var middle: Vector2         ## Straight ahead, on the screen.
var focal: float
var dial: Vector3           ## The middle of the left one and how big it is.
var stretch: float          ## A wide window sees more, so near things stand further off.

var prey: Array = []        ## {kind, at, born, way}. The even kinds drive and the odd ones fly. The first one comes for
                            ## whoever is next.
var wrecks: Array = []      ## {points, place, at, light}
var shots: Array = []       ## {to, at}
var incoming: Array = []    ## Shots at us, that never hit: {from, to, at}
var due: Array = []         ## When the rest of a chain of hits goes off.
var aim := Vector2.ZERO     ## How far the turret has turned and the guns are raised.
var aim_speed := Vector2.ZERO
var kick := 0.0
var kick_speed := 0.0
var felled := -1           ## The last of the great walkers that was shot.
var loud := 0.0
var high := 1.5
var fire := 0.1             ## How brightly the lava runs.
var fire_until := -9.0
var flight := -1.0          ## Seconds into a pass of the squadron.
var path := "by"            ## "by" along the mountains, "over" our heads, or round a "loop".
var sight := Vector2.ZERO
var sight_size := 0.1
var locked := -9.0
var leapt := -9.0
var was := Lane.REST
var beat := 0
var wave := Vector2.ZERO    ## In the ground: how far ahead it is and how high.
var rng := RandomNumberGenerator.new()

func _init(i_: int, stage_: Node, beam_, models_) -> void:
	i = i_
	stage = stage_
	lane = stage.lanes[i]
	beam = beam_
	models = models_
	born = stage.clock
	rng.seed = i * 71 + 5

func fit(rect_: Rect2) -> void:
	rect = rect_
	prey.resize(6 if stage.theme.rects.size() < 3 else 4)
	for n in prey.size():
		_send(n, 24 + n * 11)
	focal = maxf(rect.size.y * 0.9, rect.size.x * 0.32)
	stretch = focal / (rect.size.y * 0.9)
	middle = spot(0.5, LEVEL)
	dial = Vector3(rect.position.x + maxf(rect.size.y * 0.16, rect.size.x * 0.09), spot(0, 0.86).y, rect.size.y * 0.072)

func spot(u: float, v: float) -> Vector2:
	return rect.position + rect.size * Vector2(u, v)

## A word is a shot. A line is a chain of them, an eruption and, if it was good, the squadron.
func hit(mark: Dictionary) -> void:
	match mark.kind:
		0:
			_shoot(mark.grade)
		1:
			locked = stage.clock
		2:
			_fly("over")
		3:
			leapt = stage.clock
			fire_until = stage.clock + 1.0 + 0.5 * mark.grade
			_fell()
			due = range(mark.grade).map(func(k): return stage.clock + 0.16 * (k + 1))
			if mark.grade > 1:
				_fly("loop" if mark.streak % 3 == 2 else "over")

## Which of the two great ones is passing, how many bars into its pass, and the walker's place.
func _pass() -> Array:
	var u := fposmod(stage.bar + i * 3, 8.0)
	return [floori((stage.bar + i * 3) / 8), u, Transform3D(Basis.IDENTITY, Vector3(0, HIP, (-104 + u * 27) * stretch))]

## The end of a line brings the great walker down, if it is in sight.
func _fell() -> void:
	var now := _pass()
	if now[1] < 0.8 or now[1] > 3.3 or felled == now[0]:
		return
	felled = now[0]
	wrecks.append({points = models.strider.seen(0) + models.legs(stage.beat * 0.5, HIP), place = now[2], at = stage.clock, light = 2.6})

## Something large passes in every window, whether anybody sings or not: a machine that walks over the road and over
## our heads, then a saucer from one side of the tube to the other.
func _giants(rig: Transform3D) -> void:
	var now := _pass()
	var light := 1.9 - 0.8 * minf(1, lane.heat * 1.5)
	if now[1] < 4:
		if felled != now[0]:
			var place: Transform3D = rig * now[2] * Transform3D(Basis(Vector3.BACK, 0.03 * sin(stage.beat * PI)), Vector3(0, 0.4 * sin(stage.beat * TAU), 0))
			beam.shape(i, models.legs(stage.beat * 0.5, HIP), place, light * smoothstep(0, 0.5, now[1]))
			beam.cover(i, models.strider, place, smoothstep(0, 0.5, now[1]) - 1)
			beam.shape(i, models.strider.seen(0), place, light * smoothstep(0, 0.5, now[1]))
	elif now[1] < 7.6:
		var u: float = (now[1] - 4) / 3.6 * 2 - 1
		var wide := 0.5 * rect.size.x / focal * 46 * stretch + 18
		var turn: float = stage.clock * 0.5
		var place := rig * Transform3D(Basis(Vector3.BACK, -0.16 * u) * Basis(Vector3.UP, turn), Vector3(u * wide * (1 if i % 2 else -1), 17 + 1.5 * sin(stage.clock), -46 * stretch)).scaled_local(Vector3.ONE * 2.3)
		beam.cover(i, models.ship, place)
		beam.shape(i, models.ship.seen(-turn), place, light)

func _fly(path_: String) -> void:
	if flight < 0 or path == "by":
		flight = 0.0
		path = path_

## A new target. They come from the whole width and height of the tube, and close in on us.
func _send(n: int, far: float) -> void:
	var kind := rng.randi() % 4
	var way := Vector3((1 if n % 2 else -1) * rng.randf_range(0.12, 0.72), rng.randf_range(0.06, 0.34) if kind % 2 else 0.0, 0)
	prey[n] = {kind = kind, at = Vector3(0, 0, -far), born = stage.clock, way = way}
	_come(n, 0)

func _come(n: int, step: float) -> void:
	var it: Dictionary = prey[n]
	it.at.z += step
	it.at.x = signf(it.way.x) * 7 - it.way.x * it.at.z
	it.at.y = 3.5 - it.way.y * it.at.z if it.kind % 2 else 0.0

## The nearest one that is still well in front of us.
func _next() -> int:
	var best := 0
	if lane.state == Lane.SING:
		for n in prey.size():
			var z: float = prey[n].at.z
			if z < -13 and (z > prey[best].at.z or prey[best].at.z >= -13):
				best = n
	return best

func _shoot(grade: int) -> void:
	var n := _next()
	kick_speed += 5.0 + 1.5 * grade
	shots.append({to = _waist(n), at = stage.clock})
	wrecks.append({points = _half(_lines(n)), place = _place(n), at = stage.clock, light = 1.8 + 0.2 * grade})
	if wrecks.size() > 3:
		wrecks.pop_front()
	_send(n, rng.randf_range(55, 80))

## Every other line, which is plenty for a wreck.
static func _half(lines: PackedVector3Array) -> PackedVector3Array:
	var some := PackedVector3Array()
	for k in range(0, lines.size(), 4):
		some.append(lines[k])
		some.append(lines[k + 1])
	return some

func _turn(n: int) -> float:
	return stage.clock * 1.6 + n if prey[n].kind % 2 else PI + 0.5 * sin(stage.clock * 0.5 + n * 1.7)

## In the frame of the eye: the road runs away along -z and the ground is at 0.
func _place(n: int) -> Transform3D:
	var it: Dictionary = prey[n]
	var hop := absf(sin(PI * stage.beat * 0.5 + n)) * 0.8 if it.kind == 2 else 0.0
	var drift := 0.6 * sin(stage.clock * 1.9 + n) if it.kind % 2 else 0.0
	var size: float = BULK + 0.08 * stage.pulse
	return Transform3D(Basis(Vector3.UP, _turn(n)).scaled(Vector3.ONE * size), it.at * Vector3(1, 1, stretch) + Vector3(0, hop + drift, 0))

func _waist(n: int) -> Vector3:
	return _place(n).origin + Vector3(0, WAIST[prey[n].kind] * BULK, 0)

func _lines(n: int) -> PackedVector3Array:
	var at: Vector3 = prey[n].at
	return models.prey[prey[n].kind].seen(atan2(-at.x, -at.z) - _turn(n))

## What is far comes first, because what is near hides it.
func frame(delta: float, near: bool, detail: int) -> void:
	var s: float = stage.bar * ROAD + i * 5120
	var a := Land.heading(s)
	var bend := Land.heading(s + 6) - Land.heading(s - 6)
	var lean := Basis(Vector3.BACK, -bend * 0.22)
	var rig := Transform3D(lean, Vector3.ZERO) * Transform3D(Basis.IDENTITY, Vector3(0, -HIGH - 0.05 * stage.pulse, 0))
	if near:
		_follow(delta)
		_shake()
		_giants(rig)
		_hunt(rig)
		_squadron(rig, delta)
		_tank(rig, bend, delta)
		_sight(rig, delta)
		_dials(delta)
	else:
		_horizon(Transform3D(lean * Basis(Vector3.UP, a), Vector3.ZERO), delta)
		_ground(s, a, rig, detail)

## Whose turn it is, and what that sets off.
func _follow(delta: float) -> void:
	var pace: float = ROAD * stage.rate * delta
	if lane.state in [Lane.READY, Lane.COUNT]:
		# A saucer comes down the road, and waits in front of the guns until the count is over.
		prey[0].kind = 1
		prey[0].at = Vector3(0, 3.6, -30 - clampf(lane.to_go - 1, 0, 3) * 28)
	if lane.state != was:
		if lane.state == Lane.COUNT:
			for n in range(1, prey.size()):
				_send(n, 24 + n * 11)
		elif lane.state == Lane.SING and was == Lane.COUNT:
			# The sight snaps open and the guns go off: sing.
			locked = stage.clock
			kick_speed += 8.0
		was = lane.state
	for n in prey.size():
		if lane.state == Lane.SING or lane.state == Lane.COUNT and n > 0:
			_come(n, pace + 5 * delta)
			if prey[n].at.z > 3:
				_send(n, rng.randf_range(60, 90))
	for wreck in wrecks:
		wreck.place.origin.z += (pace + 14 * delta) * stretch
	while due and stage.clock >= due[0]:
		due.pop_front()
		_shoot(3)
	if floori(stage.beat) != beat:
		beat = floori(stage.beat)
		var n := 1 + posmod(beat, prey.size() - 1)
		if lane.state == Lane.SING and prey[n].at.z < -25:
			incoming.append({from = _waist(n), to = Vector3(signf(prey[n].at.x) * rng.randf_range(3, 9), rng.randf_range(2, 9), 2), at = stage.clock})

## On every bar a small wave runs from the mountains to us and lifts the land. After a line it is a big one.
func _shake() -> void:
	var since: float = stage.clock - leapt
	var big := since < 1.1
	if not big:
		since = fposmod(stage.bar, 1.0) / maxf(stage.tempo, 0.1)
	wave = Vector2(110 * exp(-since * 2.8), (1.5 * (1 - since / 1.1) if big else 0.22 * exp(-since * 1.2) * signf(stage.rate)))

func _horizon(sky: Transform3D, delta: float) -> void:
	beam.shape(i, models.moon, sky * Transform3D(Basis(Vector3.UP, -0.62), Vector3.ZERO) * Transform3D(Basis(Vector3.BACK, 0.5).scaled(Vector3.ONE * 6), Vector3(0, 34 / stretch, -100)), 0.6)
	beam.shape(i, models.stars, sky, 0.8 + 0.5 * stage.pulse)
	beam.shape(i, models.skyline, sky * Transform3D(Basis.from_scale(RANGE), Vector3.ZERO), 0.36 + 0.12 * stage.thump)
	var off := sky * Transform3D(Basis(Vector3.UP, 0.2 if i % 2 else -0.2), Vector3.ZERO)
	var cone := off * Transform3D(Basis.from_scale(CONE), Vector3.ZERO)
	beam.shape(i, models.volcano, cone, 1.1 + 0.2 * stage.thump)
	var want: float = 1.0 if stage.clock < fire_until else 0.10 + 0.10 * stage.music[0]
	fire = lerpf(fire, want, 1 - exp(-delta * (9.0 if want > fire else 1.6)))
	beam.shape(i, models.lava, cone, 0.15 + 1.7 * fire)
	beam.shape(i, models.fires[int(stage.clock * 34) % models.fires.size()], off * Transform3D(Basis.from_scale(Vector3(8, 8, 1)), CRATER), 0.5)
	_erupt(off)
	for lag in [0.0, 0.14]:
		var since: float = stage.clock - leapt - lag
		if since > 0 and since < 1.1:
			var near := 100 * exp(-since * 3.1)
			beam.shape(i, models.hoop, off * Transform3D(Basis.from_scale(Vector3(100 - near, 1, 100 - near)), Vector3(0, -HIGH, -100)), 1.8 * (1 - since / 1.1))

## Glowing rocks fly out of the volcano in high arcs and come down all over the plain, the last of them close by.
func _erupt(off: Transform3D) -> void:
	var lines := PackedVector3Array()
	for k in ROCKS * 2:
		var since: float = stage.clock - leapt - 0.05 * (k % ROCKS) - 0.45 * (k / ROCKS)
		var u := since / 1.0
		if since < 0 or u > 1.5 or leapt + 0.45 * (k / ROCKS) > fire_until:
			continue
		var side := (k % ROCKS * 5 % ROCKS + 0.5) / ROCKS * 2 - 1
		var deep := 24 + 50.0 * fposmod(k * 0.618, 1)
		var fall := Vector3(side * deep * 0.95, -HIGH, -deep)
		if u < 1.3:
			var from := _thrown(fall, clampf(u - 0.3, 0, 1))
			for n in range(1, 7):
				var to := _thrown(fall, clampf(u - 0.3 + 0.05 * n, 0, 1))
				lines.append(from)
				lines.append(to)
				from = to
		if u > 1:
			var wide := 14 * (u - 1) + 0.5
			beam.shape(i, models.hoop, off * Transform3D(Basis.from_scale(Vector3(wide, 1, wide)), fall), 3 * (1.5 - u))
	beam.shape(i, lines, off, 2.2)

static func _thrown(fall: Vector3, u: float) -> Vector3:
	return CRATER.lerp(fall, u) + Vector3(0, 48 * u * (1 - u), 0)

func _squadron(rig: Transform3D, delta: float) -> void:
	if flight < 0 and stage.rate > 0 and lane.heat < 0.3 and fposmod(stage.bar + i * 3, 8.0) < 0.1:
		_fly("by")
	if flight < 0:
		return
	flight += delta
	for side in range(-2, 3):
		var t := flight - absi(side) * 0.09
		var place: Transform3D
		match path:
			"over":
				# Down the road, up over our heads and out at the top.
				var z := -135 + 62 * t
				place = Transform3D(Basis(Vector3.BACK, 0.35 * sin(t * 3)) * Basis(Vector3.UP, PI), Vector3(side * 6.4, 7 + 9 * exp(z / 22), z * stretch))
			"loop":
				place = _loop(t, side)
			_:
				place = Transform3D(Basis(Vector3.UP, -PI / 2) * Basis(Vector3.BACK, -0.9), Vector3(-90 + t * 36, 15 + side * 1.5, -70))
		beam.shape(i, models.dart.seen(0), rig * place.scaled_local(Vector3.ONE * (3.6 if path == "over" else 2.4)), 0.7 if path == "by" else 2.0)
	if flight > {over = 2.5, loop = 4.6, by = 5.2}[path]:
		flight = -1.0

## In from the left, once round a circle and out to the right, banked so that the wings show.
static func _loop(t: float, side: float) -> Transform3D:
	const R := 11.0
	const MID := 58.0
	var x := t * 44
	var turn := clampf((x - MID) / R, 0, TAU)
	var out := R - side * 2.0
	var at := Vector3(minf(x, MID) + maxf(0, x - MID - TAU * R) + sin(turn) * out - MID, 8 + R - cos(turn) * out, -52)
	return Transform3D(Basis(Vector3.BACK, turn) * Basis(Vector3.UP, -PI / 2) * Basis(Vector3.BACK, -0.9), at)

func _ground(s: float, a: float, rig: Transform3D, detail: int) -> void:
	var eye := Vector3(Land.road(s), 0, -s)
	var out := rig * Transform3D(Basis(Vector3.UP, a), Vector3.ZERO) * Transform3D(Basis.IDENTITY, -eye)
	var rows: int = [14, 12, 10, 8, 6][detail] if stage.theme.rects.size() < 3 else [10, 9, 8, 7, 6][detail]
	var far := rows * Land.BEAT
	var first := floori(s / Land.BEAT)
	for n in range(first + rows - 1, first - 1, -1):
		var on := Vector3(Land.road(n * Land.BEAT), 0, -n * Land.BEAT)
		beam.shape(i, models.across, out * Transform3D(Basis(Vector3.UP, -Land.heading(n * Land.BEAT)), on), 0.6 if n % 4 == 0 else 0.35, far)
		var next := Vector3(Land.road((n + 1) * Land.BEAT), 0, -(n + 1) * Land.BEAT)
		var edges := PackedVector3Array()
		for x in [-26, -7.5, 7.5, 26]:
			edges.append(on + Vector3(x, 0, 0))
			edges.append(next + Vector3(x, 0, 0))
		beam.shape(i, edges, out, 0.45, far)
		for thing in land.row(n, models):
			if thing[0] == models.post and n > first + Land.NEAR:
				continue
			var to: Vector3 = eye - thing[1]
			var turn: float = thing[2]
			var seen: Vector3 = out * thing[1]
			if seen.z > 6 or absf(seen.x) > 16 - seen.z * 1.15 * stretch:
				continue
			var place := out * Transform3D(Basis(Vector3.UP, turn).scaled(Vector3.ONE * thing[4]), thing[1])
			if thing[0] != models.post:
				beam.cover(i, thing[0], place, far)
			beam.shape(i, thing[0].seen(atan2(to.x, to.z) - turn), place, thing[3] * 0.85, far)

func _tank(rig: Transform3D, bend: float, delta: float) -> void:
	kick_speed += (-kick * 260 - kick_speed * 17) * delta
	kick += kick_speed * delta
	var bounce: float = 0.04 * stage.pulse + 0.5 * sin(PI * clampf((stage.clock - leapt) / 0.4, 0, 1))
	var body := rig * Transform3D(Basis(Vector3.UP, bend * 0.5) * Basis(Vector3.RIGHT, 0.10 * kick + 0.010 * sin(stage.clock * 3)), Vector3(0, bounce, -TANK * stretch)).scaled_local(Vector3.ONE * 1.25)
	beam.cover(i, models.hull, body)
	beam.shape(i, models.hull.seen(0), body, 1.1)
	beam.shape(i, models.treads[posmod(int(stage.bar * ROAD * 3), 8)], body, 0.5)
	# At rest the turret looks about, far to the side. It swings round, a little too far and back, when its singer is next.
	var awake: bool = lane.state != Lane.REST
	var to := _waist(_next()) if awake else Vector3(26 * sin(stage.clock * 0.35 + i), 1, -20)
	var out := Vector2(to.x, to.z + TANK * stretch)
	var goal := Vector2(atan2(-out.x, -out.y), atan2(to.y - 2.0, out.length()))
	aim_speed += ((goal - aim) * (150 if awake else 6) - aim_speed * (16 if awake else 5)) * delta
	aim += aim_speed * delta
	var head := body * Transform3D(Basis(Vector3.UP, aim.x), Vector3(0, 1.1 + 0.05 * stage.pulse, 0))
	beam.cover(i, models.turret, head)
	beam.shape(i, models.turret.seen(-aim.x), head, 1.1)
	var gun := head * Transform3D(Basis(Vector3.RIGHT, aim.y), Vector3(0, 0.5, 1.6 * maxf(0, kick))) * Transform3D(Basis.IDENTITY, Vector3(0, -0.5, 0))
	beam.shape(i, models.guns.seen(-aim.x), gun, 1.1)
	beam.shape(i, models.mast.seen(0), head * Transform3D(Basis(Vector3.RIGHT, 0.9 * kick + 0.10 * sin(stage.beat * PI)), Vector3(0.45, 0.6, 0.45)).scaled_local(Vector3(1, 1.8, 1)), 0.7)
	shots = shots.filter(func(it): return stage.clock - it.at < 0.18)
	for shot in shots:
		var age: float = (stage.clock - shot.at) / 0.18
		for x in [-0.98, 0.98]:
			var from := gun * Vector3(x, 0.5, -3.5)
			var end: Vector3 = rig * shot.to
			beam.shape(i, PackedVector3Array([from.lerp(end, clampf(age * 1.4 - 0.4, 0, 1)), from.lerp(end, clampf(age * 2 + 0.4, 0, 1))]), Transform3D.IDENTITY, 2.6 * (1 - age * 0.5))
	incoming = incoming.filter(func(it): return stage.clock - it.at < 0.6)
	for shot in incoming:
		var age: float = (stage.clock - shot.at) / 0.5
		beam.shape(i, PackedVector3Array([shot.from.lerp(shot.to, minf(1, maxf(0, age - 0.18))), shot.from.lerp(shot.to, minf(1, age))]), rig, 1.9)

func _hunt(rig: Transform3D) -> void:
	var order := range(prey.size())
	order.sort_custom(func(p, q): return prey[p].at.z < prey[q].at.z)
	for n in order:
		var up := clampf(lane.heat * 5 - 1, 0, 1) if n == 0 else clampf(lane.heat * 6 - 3.5, 0, 1)
		if up <= 0 or prey[n].at.z > -1:
			continue
		up *= clampf((stage.clock - prey[n].born) * 3, 0, 1)
		beam.cover(i, models.prey[prey[n].kind], rig * _place(n), up - 1)
		beam.shape(i, _lines(n), rig * _place(n), up * clampf(1.6 + prey[n].at.z / 100, 0.5, 1.4))
	wrecks = wrecks.filter(func(it): return stage.clock - it.at < LAST)
	for wreck in wrecks:
		var age: float = stage.clock - wreck.at
		var fading := pow(maxf(0, 1 - age / LAST), 1.3)
		beam.shape(i, wreck.points, rig * wreck.place, wreck.light * fading, 0, age + 0.01)
		var wide := 1.5 + 9 * (1 - exp(-age * 5))
		beam.shape(i, models.hoop, rig * Transform3D(Basis.from_scale(Vector3(wide, 1, wide)), wreck.place.origin * Vector3(1, 0, 1)), 1.2 * fading * fading)

## A figure on the glass, `size` points tall for each unit of its lines.
func _flat(at: Vector2, size: float, turn := 0.0) -> Transform3D:
	return Transform3D(Basis(Vector3.BACK, turn).scaled(Vector3(size, size, focal) / focal), Vector3(at.x - middle.x, middle.y - at.y, -focal) / focal)

## It follows the first one down the road, shuts a quarter more on every count, then jumps to whatever is next.
func _sight(rig: Transform3D, delta: float) -> void:
	if stage.rate <= 0 or lane.state == Lane.REST:
		return
	var p := rig * _waist(_next())
	var on: Vector2 = middle + Vector2(p.x, -p.y) / -p.z * focal
	var tall := rect.size.y
	var size := clampf(3.6 / -p.z * focal / tall, 0.035, 0.11)
	var closed := 4.0
	var go := clampf(lane.into * 2.6, 0, 1)
	var step := 1 - pow(1 - go, 3) + 0.25 * sin(PI * go)
	var roll := 0.0
	match lane.state:
		Lane.READY:
			roll = stage.clock * 0.8
		Lane.COUNT:
			on = Vector2(middle.x, spot(0, 0.71).y)
			closed = 4 - lane.count + step
			size = 0.104 - 0.004 * closed
	sight = sight.lerp(on, 1 - exp(-delta * 18))
	sight_size = lerpf(sight_size, size, 1 - exp(-delta * 18))
	var r := sight_size * tall
	var flash: float = exp(-(stage.clock - locked) * 6)
	if lane.state == Lane.COUNT:
		beam.cover(i, models.dial, _flat(sight, r * 1.12), 0.0)
	for k in 4:
		var shut := clampf(closed - k, 0, 1.2)
		var turn := roll + PI / 2 * k + PI / 4 + (1 - minf(shut, 1)) * 0.35
		var out := r * (1.42 - 0.42 * shut)
		beam.shape(i, models.jaw, _flat(sight, out, turn), (0.4 + 0.6 * minf(shut, 1)) * (0.7 if lane.state == Lane.SING else 1.1))
	if flash > 0.02:
		beam.shape(i, models.dial.seen(0), _flat(sight, r * (1.2 + 3.0 * (1 - flash))), 1.1 * flash)
	if lane.count > 0:
		for shift in [-0.012, 0.012]:
			beam.shape(i, models.digits[lane.count - 1], _flat(sight + Vector2(shift * r * 2, 0), r * (1.25 + 0.5 * exp(-lane.into * 9))), 1.3)

## Left, the radar: whoever is next comes nearer, and it answers on every beat. Right, the voice.
func _dials(delta: float) -> void:
	var r := dial.z
	var light: float = 0.45 + 0.3 * lane.heat
	var at := Vector2(dial.x, dial.y)
	beam.cover(i, models.fan, _flat(at + Vector2(0, r), r * 2))
	beam.shape(i, models.fan.seen(0), _flat(at + Vector2(0, r), r * 2), light)
	var swing := cos(PI * stage.bar) * 0.75
	beam.shape(i, PackedVector3Array([Vector3.ZERO, Vector3(sin(swing), cos(swing), 0)]), _flat(at + Vector2(0, r), r * 2), 0.8 * light)
	if lane.state in [Lane.READY, Lane.COUNT]:
		var found := at + Vector2(0, r - 2 * r * clampf(lane.to_go / 4, 0, 1))
		var ping := fposmod(stage.beat, 1.0)
		beam.shape(i, models.dial.seen(0), _flat(found, r * 0.14), 1.6)
		beam.shape(i, models.dial.seen(0), _flat(found, r * (0.14 + 0.8 * ping)), 1.3 * (1 - ping))
	at.x = 2 * middle.x - dial.x
	beam.cover(i, models.dial, _flat(at, r))
	beam.shape(i, models.dial.seen(0), _flat(at, r), light)
	loud = lerpf(loud, clampf(lane.voice.voice * 1.4, 0, 1), 1 - exp(-delta * 18))
	if lane.voice.pitch > 0:
		high = lerpf(high, clampf((lane.voice.pitch - 40) / 12.0, 1, 3.2), 1 - exp(-delta * 10))
	var trace := PackedVector3Array()
	var last := Vector3(-0.92, 0, 0)
	for k in range(1, 25):
		var x := k / 12.0 - 1
		var p := Vector3(x * 0.92, (loud * sin(x * high * 3.2 + stage.clock * 9) + 0.10 * stage.pulse * sin(x * 14)) * 0.7 * (1 - x * x), 0)
		trace.append(last)
		trace.append(p)
		last = p
	beam.shape(i, trace, _flat(at, r), 0.5 + 0.5 * loud)
