extends RefCounted
## Everything in this world, built from lines once. All of it was designed for this theme.

const Wire := preload("res://themes/wireframe/wire.gd")
const TREADS := 8
const FIRES := 48

var hull := Wire.new(4.5, 2.7)       ## The singer's own tank, seen from right behind it.
var turret := Wire.new(4.5, 1.6)
var guns := Wire.new(4.5, 1.1)
var mast := Wire.new()
var treads: Array[PackedVector3Array] = []
var prey: Array = []                 ## What it shoots at.
var dart := Wire.new()
var post := Wire.new(24, 1.0)
var arch := Wire.new(30, 3.0)         ## Over the road, once a bar.
var scenery: Array = []
var towers: Array = []
var skyline: PackedVector3Array      ## Mountains, as far round as the eye turns.
var volcano: PackedVector3Array
var lava: PackedVector3Array
var moon: PackedVector3Array
var stars: PackedVector3Array
var fires: Array[PackedVector3Array] = []  ## A fountain that never ends, frame by frame.
var across := PackedVector3Array([Vector3(-90, 0, 0), Vector3(90, 0, 0)])  ## A line on the ground, once a beat.
var strider := Wire.new(60, -8.0)    ## The body of a machine so high that the road runs between its legs. Its feet are at -HIP.
var ship := Wire.new(60, -14.0)      ## A great saucer, seen from below.
var hoop: PackedVector3Array         ## A circle that lies on the ground.
var dial := Wire.new()               ## One that stands up.
var jaw: PackedVector3Array          ## A quarter of the gun sight.
var fan := Wire.new()                ## The dial that shows who comes, one arc to a bar.
var digits: Array[PackedVector3Array] = []  ## 1 to 4, for the count, one unit tall.

func _init() -> void:
	_tank()
	_prey()
	_giants()
	_land()
	_sky()
	hoop = Wire.new().ink(Wire.ring(32, 1, 0), true).seen(0)
	dial.ink(Wire.ring(28, 1, 0).map(func(p): return Vector3(p.x, p.z, 0)), true)
	for k in 10:
		dial.bulk(Vector3(0, -cos(PI * k / 10), 0), Vector3(0, -cos(PI * (k + 1) / 10), 0), sin(PI * k / 10), sin(PI * (k + 1) / 10))
	var quarter := func(r: float, wide: float, n: int) -> Array:
		return range(n + 1).map(func(k): return Vector3(sin(lerpf(-wide, wide, float(k) / n)), cos(lerpf(-wide, wide, float(k) / n)), 0) * r)
	var reverse := func(points: Array) -> Array:
		points.reverse()
		return points
	jaw = Wire.new().ink(quarter.call(1.0, 0.6, 5) + reverse.call(quarter.call(0.9, 0.6, 5)), true).ink([Vector3(0, 0.9, 0), Vector3(0, 0.62, 0)]) \
		.ink([Vector3(-0.16, 1.2, 0), Vector3(0, 1.05, 0), Vector3(0.16, 1.2, 0)]).seen(0)
	fan.ink([Vector3(-0.68, 0.73, 0), Vector3.ZERO, Vector3(0.68, 0.73, 0)])
	fan.bulk(Vector3.ZERO, Vector3(0, 0.73, 0), 0, 0.68).bulk(Vector3(0, 0.73, 0), Vector3(0, 0.97, 0), 0.68, 0.24)
	for k in 4:
		fan.ink(quarter.call(0.25 * (k + 1), 0.75, 2 + 2 * k))
	for strokes in [["152620", "1030"], ["05163645440040"], ["051636454433424130", "1333", "301001"], ["30360242"]]:
		var digit := Wire.new()
		for stroke: String in strokes:
			digit.ink(range(0, stroke.length(), 2).map(func(k): return Vector3(int(stroke[k]) - 2, int(stroke[k + 1]) - 3, 0) / 6.0))
		digits.append(digit.seen(0))

func _tank() -> void:
	hull.loft([Vector3(-1.05, 0.45, -1.7), Vector3(1.05, 0.45, -1.7), Vector3(1.05, 0.45, 1.7), Vector3(-1.05, 0.45, 1.7)],
		[Vector3(-0.8, 1.0, -1.0), Vector3(0.8, 1.0, -1.0), Vector3(1.05, 1.05, 1.5), Vector3(-1.05, 1.05, 1.5)])
	var side := [[-2.3, 0.62], [-1.7, 0.02], [1.6, 0.02], [2.05, 0.5], [1.75, 0.92], [-1.7, 0.98]]
	for s in [-1, 1]:
		hull.slab(side, s * 1.12, s * 1.78)
		hull.pipe(Vector3(s * 0.55, 0.78, 2.0), 0.16, 0.3, 6)
	for z in [0.9, 1.1, 1.3]:
		hull.ink([Vector3(-0.45, 1.05, z), Vector3(0.45, 1.05, z)])
	hull.bulk(Vector3(0, 0.02, 1.7), Vector3(0, 0.98, -1.7), 1.75, 1.75)
	for n in TREADS:
		var cleats := Wire.new()
		for s in [-1, 1]:
			for k in 5:
				# Up the back and over the top, where the eye is.
				var u := (k + float(n) / TREADS) / 5 * 2.6
				var p := Vector3(0, 0.02 + u, 1.6 + u * 0.75) if u < 0.6 else Vector3(0, 0.5 + (u - 0.6) * 1.0, 2.05 - (u - 0.6) * 0.7) if u < 1.02 else Vector3(0, 0.92, 1.75 - (u - 1.02) * 2.1)
				cleats.ink([p + Vector3(s * 1.12, 0, 0), p + Vector3(s * 1.78, 0, 0)])
		treads.append(cleats.seen(0))
	# A skirt, a sloped shell, a hatch with its lid's hinge, and a box on the back.
	turret.loft(Wire.ring(8, 1.12, 0, PI / 8, 1.1), Wire.ring(8, 1.12, 0.22, PI / 8, 1.1))
	turret.loft(Wire.ring(8, 1.12, 0.22, PI / 8, 1.1), Wire.ring(8, 0.78, 0.62, PI / 8, 1.1))
	turret.loft(Wire.ring(8, 0.34, 0.62).map(func(p): return p + Vector3(-0.2, 0, 0.1)), Wire.ring(8, 0.30, 0.74).map(func(p): return p + Vector3(-0.2, 0, 0.1)))
	turret.box(0.95, 0.34, 0.4, Vector3(0, 0.14, 1.22), 0.9)
	for x in [-0.2, 0.0, 0.2]:
		turret.mark(Vector3(x, 0.2, 1.42), Vector3(x, 0.4, 1.41), Vector3.BACK)
	for s in [-1, 1]:
		guns.pipe(Vector3(s * 0.98, 0.5, 0.5), 0.24, 1.3, 4)
		guns.pipe(Vector3(s * 0.98, 0.5, -0.8), 0.13, 2.3, 4)
		guns.pipe(Vector3(s * 0.98, 0.5, -3.1), 0.2, 0.35, 4)
	mast.ink([Vector3.ZERO, Vector3(0, 0.6, 0)])

func _prey() -> void:
	# A beetle: a low shell between two runners, with a crest and one eye.
	var beetle := Wire.new()
	beetle.loft(Wire.ring(6, 1.5, 0.45, 0, 1.25), Wire.ring(6, 0.85, 1.15, 0, 1.1))
	beetle.slab([[-0.9, 1.15], [0.9, 1.15], [1.3, 2.0]], -0.05, 0.05)
	beetle.pipe(Vector3(0, 0.95, -0.9), 0.17, 1.7, 5)
	for s in [-1, 1]:
		beetle.slab([[-2.0, 0.55], [-1.5, 0.0], [1.6, 0.0], [1.9, 0.6]], s * 1.55, s * 2.0)
	# A top that hovers and turns.
	var top := Wire.new(24, 0.0)
	top.loft(Wire.ring(9, 1.9, 1.7), Wire.ring(9, 0.95, 2.2))
	top.loft(Wire.ring(9, 1.9, 1.7), Wire.ring(9, 0.8, 1.25))
	top.loft(Wire.ring(6, 0.6, 2.2), Wire.ring(6, 0.2, 2.75))
	for k in 3:
		var way := Vector3(cos(TAU * k / 3), 0, sin(TAU * k / 3))
		top.ink([way * 0.7 + Vector3(0, 1.25, 0), way * 1.0 + Vector3(0, 0.6, 0), way * 0.8 + Vector3(0, 0.45, 0)])
	# A cut stone in a hoop.
	var stone := Wire.new(24, 0.0)
	stone.loft(Wire.ring(5, 1.0, 1.6), Wire.ring(5, 0.0, 3.0))
	stone.loft(Wire.ring(5, 1.0, 1.6), Wire.ring(5, 0.0, 0.2))
	stone.ink(Wire.ring(12, 1.75, 1.6), true)
	# A walker: a box of rockets on three legs.
	var walker := Wire.new()
	walker.box(1.7, 1.0, 1.5, Vector3(0, 1.5, 0), 0.8)
	for s in [-1, 1]:
		walker.pipe(Vector3(s * 1.15, 1.95, 0.7), 0.32, 1.5, 6)
		walker.ink([Vector3(s * 0.7, 1.5, 0), Vector3(s * 1.7, 1.0, 0.2), Vector3(s * 1.35, 0, -0.1), Vector3(s * 1.75, 0, -0.5)])
	walker.ink([Vector3(0, 1.5, 0.7), Vector3(0, 1.0, 1.7), Vector3(0, 0, 1.3)])
	prey = [beetle, top, walker, stone]
	dart.ink([Vector3(0, 0, -1.6), Vector3(1.5, 0, 1.0), Vector3(0, 0, 0.5), Vector3(-1.5, 0, 1.0)], true)
	dart.ink([Vector3(0, 0, -1.6), Vector3(0, 0.6, 0.9), Vector3(0, 0, 0.5)])

func _giants() -> void:
	strider.box(11, 4.2, 13, Vector3(0, 0, 0), 0.72)
	strider.box(5, 2.4, 4.5, Vector3(0, 0.6, 8.6), 0.8)
	strider.loft(Wire.ring(6, 2.6, -1.6), Wire.ring(6, 3.6, 0))
	for s in [-1, 1]:
		strider.pipe(Vector3(s * 1.5, 1.6, 17), 0.45, 6.2, 5)
		strider.mark(Vector3(s * 0.6, 1.6, 10.8), Vector3(s * 1.9, 2.1, 10.7), Vector3.BACK)
	ship.loft(Wire.ring(14, 6.5, 0), Wire.ring(14, 3.4, 1.4))
	ship.loft(Wire.ring(14, 6.5, 0), Wire.ring(14, 3.0, -1.3))
	ship.loft(Wire.ring(7, 2.2, 1.4), Wire.ring(7, 1.0, 2.8))
	ship.loft(Wire.ring(7, 1.7, -1.3), Wire.ring(7, 1.1, -2.1))

## Four legs that step in turn, `phase` in steps. They are drawn from the middle of the body.
func legs(phase: float, high: float) -> PackedVector3Array:
	var lines := PackedVector3Array()
	for k in 4:
		var side := -1 if k % 2 else 1
		var step := fposmod(phase + [0.0, 0.5, 0.75, 0.25][k], 1.0)
		var on := step < 0.7
		var swing := lerpf(4.5, -4.5, step / 0.7) if on else lerpf(-4.5, 4.5, (step - 0.7) / 0.3)
		var hip := Vector3(side * 5.0, 1.4, 5.0 if k < 2 else -5.0)
		var foot := Vector3(side * 14.5, -high + (0.0 if on else 3.2 * sin(PI * (step - 0.7) / 0.3)), hip.z + swing)
		var knee := Vector3(side * 14.0, 3.6, (hip.z + foot.z) / 2)
		for off in [Vector3(0, 0, 0.7), Vector3(0, 0, -0.7)]:
			for pair in [[hip, knee], [knee, foot], [foot + Vector3(-1.4, 0, 0), foot + Vector3(1.4, 0, 0)]]:
				lines.append(pair[0] + off)
				lines.append(pair[1] + off)
	return lines

func _land() -> void:
	post.loft(Wire.ring(4, 0.4, 0), Wire.ring(4, 0, 0.9))
	for s in [-1, 1]:
		arch.box(1.6, 11, 1.6, Vector3(s * 11, 0, 0), 0.7)
		arch.ink([Vector3(s * 10.4, 8, 0.6), Vector3(s * 7.5, 11, 0.6)])
	arch.box(25, 1.5, 1.6, Vector3(0, 11, 0), 0.94).ink([Vector3(-2, 11.2, 0.8), Vector3(0, 12.3, 0.8), Vector3(2, 11.2, 0.8)])
	var pyramid = Wire.new().box(9, 5.2, 9, Vector3.ZERO, 0.14)
	pyramid.loft(Wire.ring(4, 0.89, 5.8, PI / 4), Wire.ring(4, 0, 6.7, PI / 4))
	var needle = Wire.new().box(1.5, 7.5, 1.5, Vector3.ZERO, 0.55).box(0.83, 0.9, 0.83, Vector3(0, 7.5, 0), 0.0)
	var dome := Wire.new()
	dome.loft(Wire.ring(8, 3.2, 0), Wire.ring(8, 2.6, 1.6)).loft(Wire.ring(8, 2.6, 1.6), Wire.ring(8, 1.2, 2.7)).loft(Wire.ring(8, 1.2, 2.7), Wire.ring(8, 0, 2.9))
	var steps = Wire.new().box(7, 1.4, 5, Vector3.ZERO, 0.94).box(4.4, 1.4, 3.2, Vector3(0, 1.4, 0), 0.94).box(1.8, 1.4, 1.5, Vector3(0, 2.8, 0), 0.9)
	scenery = [pyramid, Wire.new().box(3, 3, 3), dome, Wire.new().box(5, 1.6, 2.4), needle, steps, pyramid]
	for n in 5:
		var tall: float = [12, 18, 25, 15, 32][n]
		var wide: float = [6.5, 5.6, 6.6, 7.6, 5][n]
		var tower := Wire.new(40).box(wide, tall, wide)
		for z in [-wide / 2, wide / 2]:
			# They come so close that one card in the middle would not fill them.
			tower.bulk(Vector3(0, 0, z), Vector3(0, tall, z), wide / 2, wide / 2)
		if n % 2:
			tower.box(wide * 0.6, 2.2, wide * 0.6, Vector3(0, tall, 0), 0.5)
		for k in range(1, 5):
			for side in [Vector3.RIGHT, Vector3.LEFT, Vector3.BACK, Vector3.FORWARD]:
				var at: Vector3 = side * wide / 2 + Vector3(0, tall * k / 5, 0)
				var along: Vector3 = side.cross(Vector3.UP) * 0.5
				tower.mark(at - along, at + along, side)
		towers.append(tower)

## A point on the horizon, 100 away.
static func _far_off(angle: float, up: float) -> Vector3:
	return Vector3(sin(angle) * 100, up, -cos(angle) * 100)

func _sky() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 1980
	var line := Wire.new()
	for side in [-1, 1]:
		_range(line, rng, side)
	line.ink(range(29).map(func(k): return _far_off(1.8 * (k - 14) / 14, 0)))
	skyline = line.seen(0)
	_volcano()
	_moon()
	_fires(rng)
	var dots := Wire.new()
	for k in 60:
		var at := _far_off(rng.randf_range(-1.7, 1.7), rng.randf_range(22, 64))
		dots.ink([at, at + Vector3(0, 0.3, 0)])
	stars = dots.seen(0)

## Mountains, from beside the volcano to behind the eye.
func _range(line, rng: RandomNumberGenerator, side: int) -> void:
	var a := 0.30
	var was := _far_off(side * a, 0)
	while a < 1.8:
		var peak := a + rng.randf_range(0.05, 0.11)
		var next := peak + rng.randf_range(0.05, 0.11)
		var up := rng.randf_range(5, 13)
		var top := _far_off(side * peak, up)
		var foot := _far_off(side * next, rng.randf_range(0, 3.5))
		# The fold that runs down from each peak.
		var knee := _far_off(side * (peak + rng.randf_range(-0.02, 0.03)), up * 0.55)
		line.ink([was, top, foot]).ink([top, knee, _far_off(side * (peak + rng.randf_range(-0.01, 0.05)), 0)])
		if up > 8:
			line.ink([knee, _far_off(side * (peak - 0.035), up * 0.2)])
		was = foot
		a = next

func _volcano() -> void:
	var cone := Wire.new()
	var side := func(x: float, y: float) -> Vector3: return Vector3(x, y, -100)
	cone.ink([side.call(-30, 0), side.call(-19, 5), side.call(-10, 12.5), side.call(-5.2, 18.6), side.call(-2, 17.9), side.call(1.4, 18.3), side.call(4.6, 17.7), side.call(9, 12), side.call(17, 5.5), side.call(30, 0)])
	cone.ink([side.call(-5.2, 18.6), side.call(-1.5, 16.7), side.call(2.2, 16.6), side.call(4.6, 17.7)])
	cone.ink([side.call(-6, 13.5), side.call(-8.5, 7), side.call(-14, 0)])
	cone.ink([side.call(5.5, 13), side.call(7, 7.5), side.call(13, 0)])
	volcano = cone.seen(0)
	lava = Wire.new().ink([side.call(-1.5, 16.7), side.call(-2.6, 12.5), side.call(-0.6, 9), side.call(-3.4, 4.6), side.call(-2, 0)]) \
		.ink([side.call(1.6, 16.6), side.call(2.7, 13), side.call(1.7, 10), side.call(5, 5), side.call(4.4, 0)]).ink([side.call(-0.6, 9), side.call(1.2, 5.5), side.call(0.6, 2.5)]).seen(0)

func _moon() -> void:
	var crescent := Wire.new()
	var rim := range(15).map(func(k): return Vector3(cos(-PI / 2 + PI * k / 14), sin(-PI / 2 + PI * k / 14), 0))
	crescent.ink(rim)
	crescent.ink(rim.map(func(p): return Vector3(p.x * 0.42, p.y, 0)))
	for k in range(3, 12, 2):
		crescent.ink([Vector3(rim[k].x * 0.42, rim[k].y, 0), Vector3(rim[k].x * 0.66, rim[k].y, 0)])
	moon = crescent.seen(0)

func _fires(rng: RandomNumberGenerator) -> void:
	for frame in FIRES:
		var fire := PackedVector3Array()
		rng.seed = 7
		for k in 14:
			var t := fposmod(float(frame) / FIRES + rng.randf(), 1.0)
			var aim := rng.randf_range(-1, 1)
			var push := rng.randf_range(0.6, 1.0)
			for back in [0.0, 0.07]:
				var s := maxf(0, t - back)
				fire.append(Vector3(aim * s * 1.0, push * 4 * s - 4.2 * s * s, 0))
		fires.append(fire)
