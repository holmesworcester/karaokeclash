extends RefCounted
## The five halls. Each is LONG metres of floor, walls, ceiling and furniture in one mesh, and its lamps in another.
## A hall runs from z = 0 to z = -LONG and ends in the same archway, so any hall can follow any other.

# What a surface is made of. hall.gdshader has the same list.
enum { PAINT, GOLD, NEON, REEL, SCROLLS, ROUNDS, WATER, STREET, SKY, COFFER, GLASS, MARBLE, LEAF, LAMP, SLOPE, DRAPE, LAVA, CARD, CRYSTAL }
# What a light looks like. glow.gdshader has the same list.
enum { HALO, BULB, RUNWAY, FIRE, BEAM, JET, CANDLE }
const LONG := 32.0
const STEPS := 16         ## A long surface has this many pieces, because the whole floor can curl and twist.
const DOOR := 3.9         ## Half the width of an archway.
const CELL := 0.82        ## From one machine to the next.
const POOL := 5.6         ## Half the width of the great fountain.
const STONE := Color(0.86, 0.80, 0.70)
const DARK := Color(0.16, 0.11, 0.15)
const BRASS := Color(1.0, 0.74, 0.32)
const WARM := Color(1.0, 0.76, 0.42)

## Triangles on their way into a mesh.
class Pile:
	var points := PackedVector3Array()
	var normals := PackedVector3Array()
	var spots := PackedVector2Array()
	var tones := PackedColorArray()
	var kinds := PackedVector2Array()

	## Bulk copies, so that a hall takes milliseconds. A shape is [points, normals, spots].
	func add(shape: Array, where: Transform3D, tone: Color, kind: Vector2) -> void:
		var more := Pile.new()
		more.points = shape[0]
		more.normals = shape[1]
		more.spots = shape[2]
		more.tones.resize(shape[0].size())
		more.tones.fill(tone)
		more.kinds.resize(shape[0].size())
		more.kinds.fill(kind)
		join(more, where)

	func join(other: Pile, where := Transform3D.IDENTITY) -> void:
		points.append_array(where * other.points)
		normals.append_array(Transform3D(where.basis, Vector3.ZERO) * other.normals)
		spots.append_array(other.spots)
		tones.append_array(other.tones)
		kinds.append_array(other.kinds)

	func flip() -> void:
		for list in [points, normals, spots, tones, kinds]:
			list.reverse()

	func mesh() -> ArrayMesh:
		var parts := []
		parts.resize(Mesh.ARRAY_MAX)
		parts[Mesh.ARRAY_VERTEX] = points
		parts[Mesh.ARRAY_NORMAL] = normals
		parts[Mesh.ARRAY_TEX_UV] = spots
		parts[Mesh.ARRAY_TEX_UV2] = kinds
		parts[Mesh.ARRAY_COLOR] = tones
		var tool := SurfaceTool.new()
		tool.create_from_arrays(parts)
		tool.index()
		tool.optimize_indices_for_cache()
		return tool.commit()

static var _made := []

# Everything solid is in two piles: the first half of the hall and the second. What is behind the singer is not drawn.
var _things := [Pile.new(), Pile.new()]
var _shell := [Pile.new(), Pile.new()]   ## Floors, walls and the archway. They are drawn last, where nothing stands in front of them.
var _lamps := Pile.new()
var _hall := 0             ## 0 slots, 1 canal, 2 cards, 3 court, 4 pyramid, 5 slots in the mirror. The shaders know them by this.
var _plain := false        ## For far away and for the mirror: no stools, no chips, fewer corners.

## Every hall as [lights, halves with everything, halves for further away, bare halves for the horizon]. They are built once and kept.
static func all() -> Array:
	if _made.is_empty():
		for n in 5:
			var near := _build(n, false)
			var far := _build(n, true)
			_made.append([near._lamps.mesh()] + [near._things, far._things, far._shell].map(func(piles): return piles.map(func(pile): return pile.mesh())))
	return _made

static func _build(n: int, plain: bool) -> RefCounted:
	var it := _empty(n, plain)
	[it._slots, it._canal, it._cards, it._court, it._pyramid][n].call()
	for half in 2:
		it._things[half].join(it._shell[half])
	return it

static func _empty(n: int, plain: bool) -> RefCounted:
	var it := new()
	it._hall = n
	it._plain = plain
	return it

static func _half(z: float) -> int:
	return int(z < 0.01 - LONG / 2)

func _put(shape: Array, where: Transform3D, tone: Color, kind := PAINT, seed_ := 0.0, on := _things) -> void:
	on[_half(where.origin.z if where.origin.z else shape[0][0].z)].add(shape, where, Color(tone, _hall / 8.0), Vector2(kind, seed_))

static func _at(x: float, y: float, z: float, turn := 0.0, size := Vector3.ONE) -> Transform3D:
	return Transform3D(Basis(Vector3.UP, turn).scaled_local(size), Vector3(x, y, z))

func _corners(many: int) -> int:
	return many / 2 if _plain else many

# Shapes

## Low left, high left, high right, low right, as seen from the front.
static func _quad(a: Vector3, b: Vector3, c: Vector3, d: Vector3, from := Vector2.ZERO, to := Vector2.ONE) -> Array:
	var n := (c - a).cross(b - a).normalized()
	var p := [Vector2(from.x, to.y), from, Vector2(to.x, from.y), to]
	return [PackedVector3Array([a, b, c, a, c, d]), PackedVector3Array([n, n, n, n, n, n]), PackedVector2Array([p[0], p[1], p[2], p[0], p[2], p[3]])]

static func _join(shapes: Array) -> Array:
	var all_ := [PackedVector3Array(), PackedVector3Array(), PackedVector2Array()]
	for shape in shapes:
		for k in 3:
			all_[k].append_array(shape[k])
	return all_

## A block that stands on the origin. It has no underside.
static func _block(w: float, h: float, d: float) -> Array:
	var x := w / 2
	var z := d / 2
	return _join([
		_quad(Vector3(-x, 0, z), Vector3(-x, h, z), Vector3(x, h, z), Vector3(x, 0, z)),
		_quad(Vector3(x, 0, -z), Vector3(x, h, -z), Vector3(-x, h, -z), Vector3(-x, 0, -z)),
		_quad(Vector3(x, 0, z), Vector3(x, h, z), Vector3(x, h, -z), Vector3(x, 0, -z)),
		_quad(Vector3(-x, 0, -z), Vector3(-x, h, -z), Vector3(-x, h, z), Vector3(-x, 0, z)),
		_quad(Vector3(-x, h, z), Vector3(-x, h, -z), Vector3(x, h, -z), Vector3(x, h, z))])

## The same, but against something: without its back.
static func _front(w: float, h: float, d: float) -> Array:
	var all_ := _block(w, h, d)
	for k in 3:
		all_[k] = all_[k].slice(0, 6) + all_[k].slice(12)
	return all_

## A profile of [radius, height] pairs, from low to high, turned on a wheel.
static func _lathe(profile: Array, sides := 10) -> Array:
	var shapes := []
	for k in sides:
		var a := Vector3(sin(TAU * k / sides), 0, cos(TAU * k / sides))
		var b := Vector3(sin(TAU * (k + 1) / sides), 0, cos(TAU * (k + 1) / sides))
		for n in profile.size() - 1:
			var low: Array = profile[n]
			var high: Array = profile[n + 1]
			var up := Vector3.UP
			var shape := _quad(a * low[0] + up * low[1], a * high[0] + up * high[1], b * high[0] + up * high[1], b * low[0] + up * low[1],
				Vector2(float(k) / sides, high[1]), Vector2(float(k + 1) / sides, low[1]))
			var tilt := Vector2(high[1] - low[1], low[0] - high[0]).normalized()
			var na := a * tilt.x + up * tilt.y
			var nb := b * tilt.x + up * tilt.y
			shape[1] = PackedVector3Array([na, na, nb, na, nb, nb])
			shapes.append(shape)
	return _join(shapes)

static func _ball(r: float, sides: int) -> Array:
	var rows := sides / 2 - 1
	return _lathe(range(rows + 1).map(func(k): return [r * sin(PI * k / rows), -r * cos(PI * k / rows)]), sides)

# Lights. A light always faces the singer. Its color's alpha is its size.

func _light(kind: int, spot: Vector3, tone: Color, size: float, seed_ := 0.0) -> void:
	var corners := PackedVector2Array([Vector2(-1, -1), Vector2(-1, 1), Vector2(1, 1), Vector2(-1, -1), Vector2(1, 1), Vector2(1, -1)])
	var none := PackedVector3Array()
	none.resize(corners.size())
	_lamps.add([none, none, corners], Transform3D(Basis.IDENTITY, spot), Color(tone, size / 4.0), Vector2(kind, seed_))

# What every hall has

## The curve of an archway over its middle.
static func _arch(x: float) -> float:
	return 2.4 + 2.1 * sqrt(maxf(0, 1 - x * x / (DOOR * DOOR)))

## The end wall, up to `top` of x, with an opening. Two rows of bulbs run around it.
func _portal(half: float, top: Callable, tone: Color) -> void:
	var z := -LONG + 0.5
	for s in [-1.0, 1.0]:
		for k in 8:
			var a: float = lerpf(DOOR, half, k / 8.0)
			var b: float = lerpf(DOOR, half, (k + 1) / 8.0)
			var x0 := minf(s * a, s * b)
			var x1 := maxf(s * a, s * b)
			_put(_quad(Vector3(x0, 0, z), Vector3(x0, top.call(x0), z), Vector3(x1, top.call(x1), z), Vector3(x1, 0, z)), Transform3D.IDENTITY, tone, PAINT, 4, _shell)
		_put(_block(0.22, 2.4, 0.16), _at(s * (DOOR + 0.1), 0, z + 0.06), BRASS, GOLD, 0, _shell)
	var steps := 18
	for k in steps:
		var x0 := -DOOR * cos(PI * k / steps)
		var x1 := -DOOR * cos(PI * (k + 1) / steps)
		var y0 := _arch(x0)
		var y1 := _arch(x1)
		_put(_quad(Vector3(x0, y0, z), Vector3(x0, maxf(y0, top.call(x0)), z), Vector3(x1, maxf(y1, top.call(x1)), z), Vector3(x1, y1, z)), Transform3D.IDENTITY, tone, PAINT, 4, _shell)
		_put(_quad(Vector3(x0, y0, -LONG), Vector3(x0, y0, z), Vector3(x1, y1, z), Vector3(x1, y1, -LONG)), Transform3D.IDENTITY, Color(0.62, 0.42, 0.24), LAMP, 0, _shell)
		var out0 := Vector3(x0 * 1.06, y0 + 0.24, z + 0.05)
		var out1 := Vector3(x1 * 1.06, y1 + 0.24, z + 0.05)
		_put(_quad(Vector3(x0, y0, z + 0.05), out0, out1, Vector3(x1, y1, z + 0.05)), Transform3D.IDENTITY, BRASS, GOLD, 0, _shell)
		_put(_quad(out0, out0 + Vector3(0, 0.07, 0), out1 + Vector3(0, 0.07, 0), out1), Transform3D.IDENTITY, WARM, NEON, 0, _shell)
	for k in 45:
		var a := PI * k / 44
		var x := -DOOR * cos(a)
		_light(BULB, Vector3(x * 1.03, _arch(x) + 0.13, z + 0.14), WARM, 0.12, k)
	for s in [-1, 1]:
		for k in 6:
			_light(BULB, Vector3(s * (DOOR + 0.1), 0.25 + 0.4 * k, z + 0.2), WARM, 0.12, k)

## The lamps along the aisle that carry the count, from the horizon to the singer.
func _runway(x: float, y: float) -> void:
	for s in [-1, 1]:
		for k in 32:
			_light(RUNWAY, Vector3(s * x, y + (0.5 if _hall == 3 and absf(k - 15.5) < POOL else 0.0), -0.5 - k), WARM, 0.12, k)

## A surface as long as the hall, from p to q across it. It is seen from the left of that way, so a
## hall is walked round as floor, right wall, ceiling, left wall.
func _run(p: Vector2, q: Vector2, tone: Color, kind := PAINT, seed_ := 0.0, from := 0.0, to := 1.0) -> void:
	for k in STEPS:
		var near := -LONG * k / STEPS
		var far := -LONG * (k + 1) / STEPS
		_put(_quad(Vector3(p.x, p.y, near), Vector3(p.x, p.y, far), Vector3(q.x, q.y, far), Vector3(q.x, q.y, near), Vector2(from, 0), Vector2(to, 1)), Transform3D.IDENTITY, tone, kind, seed_, _shell)

func _floor(half: float, y: float, kind: int, from := 0.0, seed_ := 0.0) -> void:
	if from == 0:
		_run(Vector2(-half, y), Vector2(half, y), STONE, kind, seed_)
	else:
		_run(Vector2(-half, y), Vector2(-from, y), STONE, kind, seed_)
		_run(Vector2(from, y), Vector2(half, y), STONE, kind, seed_)

func _ceiling(half: float, y: float, kind: int, from := 0.0) -> void:
	if from == 0:
		_run(Vector2(half, y), Vector2(-half, y), STONE, kind)
	else:
		_run(Vector2(-from, y), Vector2(-half, y), STONE, kind)
		_run(Vector2(half, y), Vector2(from, y), STONE, kind)

func _wall(x: float, low: float, high: float, tone: Color, kind := PAINT, seed_ := 0.0) -> void:
	var side := 1.0 if kind == STREET else 0.0   # The two rows of houses run opposite ways.
	_run(Vector2(-x, high), Vector2(-x, low), tone, kind, seed_ - side)
	_run(Vector2(x, low), Vector2(x, high), tone, kind, seed_ + side)

## A length of moulding or tube on both sides.
func _rail(x: float, y: float, w: float, h: float, tone: Color, kind := PAINT) -> void:
	for s in [-1, 1]:
		var a := Vector2(s * x - w / 2, y)
		var b := Vector2(s * x + w / 2, y)
		var up := Vector2(0, h)
		_run(b, a, tone, kind)
		_run(a, a + up, tone, kind)
		_run(a + up, b + up, tone, kind)
		_run(b + up, b, tone, kind)

## A barrel vault that somebody painted a sky on.
func _vault(half: float, low: float, tall: float) -> void:
	for k in 20:
		var a := PI * k / 20
		var b := PI * (k + 1) / 20
		_run(Vector2(half * cos(a), low + tall * sin(a)), Vector2(half * cos(b), low + tall * sin(b)), STONE, SKY, 0, 1 - k / 20.0, 1 - (k + 1) / 20.0)

## Another hall, upside down over a mirror at this height.
func _mirror(other: RefCounted, high: float) -> void:
	var over := Transform3D(Basis.from_scale(Vector3(1, -1, 1)), Vector3(0, 2 * high, 0))
	for pair in [[_things[0], other._things[0]], [_things[1], other._things[1]], [_things[0], other._shell[0]], [_things[1], other._shell[1]], [_lamps, other._lamps]]:
		pair[1].flip()             # Turns every triangle round again.
		pair[0].join(pair[1], over)

static func _dome(half: float, low: float, tall: float) -> Callable:
	return func(x: float) -> float: return low + tall * sqrt(maxf(0, 1 - x * x / (half * half)))

# Furniture

## A shape in glass tube on a dark plate, hung from two wires. `shape` answers with a radius for an angle.
func _neon(spot: Vector3, shape: Callable, tone: Color) -> void:
	var last := _corners(40)
	for k in last:
		var a := Vector2.from_angle(TAU * k / last + PI / 2)
		var b := Vector2.from_angle(TAU * (k + 1) / last + PI / 2)
		var p: float = shape.call(TAU * k / last)
		var q: float = shape.call(TAU * (k + 1) / last)
		var ring := func(way: Vector2, r: float, z: float) -> Vector3: return spot + Vector3(way.x * r, way.y * r, z)
		_put(_quad(spot, ring.call(b, q * 1.16, 0), ring.call(a, p * 1.16, 0), spot), Transform3D.IDENTITY, DARK)
		for size in [1.0, 0.68]:
			_put(_quad(ring.call(b, q * size - 0.035, 0.05), ring.call(b, q * size + 0.035, 0.05), ring.call(a, p * size + 0.035, 0.05), ring.call(a, p * size - 0.035, 0.05)),
				Transform3D.IDENTITY, tone if size == 1 else WARM, NEON if size == 1 else LAMP)
	_light(HALO, spot + Vector3(0, 0, 0.1), tone, 1.6)
	for s in [-1, 1]:
		_put(_block(0.02, 4.0, 0.02), _at(spot.x + s * 0.3, spot.y + 0.3, spot.z - 0.03), DARK)

## One of three slot machines of the house, with its stool, facing +z.
func _machine(style: int, plain: bool) -> Pile:
	var made := _empty(_hall, plain)
	var shell: Color = [Color(0.30, 0.10, 0.22), Color(0.12, 0.14, 0.26), Color(0.34, 0.20, 0.10)][style]
	made._put(_front(0.72, 0.78, 0.62), _at(0, 0, 0), shell)
	made._put(_quad(Vector3(-0.28, 0.16, 0.32), Vector3(-0.28, 0.68, 0.32), Vector3(0.28, 0.68, 0.32), Vector3(0.28, 0.16, 0.32)), Transform3D.IDENTITY, [Color(1, 0.4, 0.5), Color(0.5, 0.8, 1), Color(1, 0.75, 0.3)][style], LAMP, 1)
	made._put(_front(0.76, 0.07, 0.34), _at(0, 0.78, 0.24), BRASS, GOLD)
	made._put(_front(0.72, 0.95, 0.42), _at(0, 0.85, -0.10), shell)
	made._put(_quad(Vector3(-0.31, 0.93, 0.17), Vector3(-0.31, 1.62, 0.12), Vector3(0.31, 1.62, 0.12), Vector3(0.31, 0.93, 0.17)), Transform3D.IDENTITY, STONE, REEL, style)
	if plain:
		for s in [-1, 1]:
			made._put(_quad(Vector3(s * 0.355 - 0.03, 0.85, 0.15), Vector3(s * 0.355 - 0.03, 1.83, 0.15), Vector3(s * 0.355 + 0.03, 1.83, 0.15), Vector3(s * 0.355 + 0.03, 0.85, 0.15)), Transform3D.IDENTITY, WARM, NEON)
		made._put(_front(0.6, 0.4, 0.12), _at(0, 1.8, 0), [BRASS, Color(0.5, 0.85, 1), Color(1, 0.8, 0.45)][style], LAMP, 2)
		return made._things[0]
	for s in [-1, 1]:
		made._put(_front(0.045, 0.98, 0.05), _at(s * 0.355, 0.85, 0.12), WARM, NEON)
	var round_ := Transform3D(Basis(Vector3.RIGHT, PI / 2), Vector3(0, 1.98, 0.02))
	match style:
		0:   # A drum.
			made._put(_lathe([[0.0, 0.10], [0.29, 0.10], [0.34, 0.06], [0.34, -0.06]], 16), round_.scaled_local(Vector3(1, -1, 1)), BRASS, GOLD)
			made._put(_lathe([[0.27, 0.0], [0.0, 0.001]], 16), round_.translated_local(Vector3(0, 0.12, 0)), Color(1, 0.55, 0.65), LAMP, 2)
		1:   # A fan.
			for k in 5:
				var ray := Transform3D(Basis(Vector3.BACK, (k - 2) * -0.42), Vector3(0, 1.76, 0))
				made._put(_block(0.13, 0.52 - 0.05 * absi(k - 2), 0.10), ray, [Color(0.5, 0.85, 1), Color(1, 0.85, 0.55)][k % 2], LAMP, 2)
		2:   # Steps.
			for k in 3:
				made._put(_block(0.66 - 0.2 * k, 0.17, 0.3 - 0.06 * k), _at(0, 1.8 + 0.17 * k, -0.04), [BRASS, Color(1, 0.8, 0.45), BRASS][k], [GOLD, LAMP, GOLD][k], 2)
	made._put(_lathe([[0.05, 0.0], [0.05, 0.14], [0.0, 0.17]], 6), _at(0.27, 1.8, 0.02), Color(1, 0.9, 0.7), LAMP, 2)
	made._stool( Vector3(0, 0, 0.85), PI)
	return made._things[0]

func _stool(spot: Vector3, turn: float) -> void:
	var here := Transform3D(Basis(Vector3.UP, turn), spot)
	_put(_lathe([[0.03, 0.0], [0.03, 0.53], [0.21, 0.56], [0.21, 0.62], [0.0, 0.64]], 6), here, DARK)
	_put(_block(0.34, 0.36, 0.05), here * _at(0, 0.72, -0.2), Color(0.5, 0.12, 0.2))

## Rows of machines on both sides that face the aisle.
func _row(x: float, cells: Array, plain := _plain) -> void:
	var made := [_machine(0, plain), _machine(1, plain), _machine(2, plain)]
	for s in [-1.0, 1.0]:
		for k in cells:
			var z: float = -(k + 0.5) * CELL
			_things[_half(z)].join(made[(k / 3 + (1 if s > 0 else 0)) % 3], _at(s * x, 0, z, -s * PI / 2))

func _column(x: float, z: float, tall: float, r := 0.34) -> void:
	_put(_block(r * 2.9, 0.22, r * 2.9), _at(x, 0, z), STONE)
	_put(_lathe([[r * 1.3, 0.22], [r * 1.3, 0.34], [r, 0.44], [r * 0.84, tall - 0.62], [r * 0.95, tall - 0.55], [r * 1.0, tall - 0.42], [r * 1.5, tall - 0.18], [r * 1.5, tall - 0.12]], _corners(16)), _at(x, 0, z), STONE)
	_put(_block(r * 3.1, 0.14, r * 3.1), _at(x, tall - 0.14, z), STONE)

func _palm(x: float, z: float, tall: float) -> void:
	_put(_lathe([[0.42, 0.0], [0.5, 0.45], [0.44, 0.5], [0.0, 0.5]], 14), _at(x, 0, z), BRASS, GOLD)
	_put(_lathe([[0.17, 0.4], [0.11, tall * 0.5], [0.13, tall]], 10), _at(x, 0, z), Color(0.42, 0.30, 0.20))
	for k in 11:
		var way := Vector3(sin(k * 2.4), 0, cos(k * 2.4))
		var side := way.cross(Vector3.UP) * 0.24
		var rise := 0.55 - 0.05 * k
		var was := Vector3(x, tall, z)
		for n in range(1, 5):
			var u := n / 4.0
			var here := Vector3(x, tall, z) + way * 1.75 * u + Vector3.UP * (rise * sin(u * 2.0) * 1.6 - 1.25 * u * u)
			var w0 := side * sin(PI * (0.12 + 0.86 * (n - 1) / 4.0))
			var w1 := side * sin(PI * (0.12 + 0.86 * u))
			for flip in [1.0, -1.0]:
				_put(_quad(was - w0 * flip, here - w1 * flip, here + w1 * flip, was + w0 * flip), Transform3D.IDENTITY, Color(0.25, 0.55, 0.28), LEAF, u)
			was = here

# The halls

func _slots() -> void:
	var half := 9.4
	var high := 4.9
	_aisle(half, high)
	var over := _empty(5, true)
	over._aisle(half, high)
	_mirror(over, high)
	for x in [1.7, 5.55]:
		_rail(x, high - 0.05, 0.12, 0.1, BRASS, GOLD)
	for k in 10:
		_put(_block(half * 2, 0.1, 0.12), _at(0, high - 0.05, -0.2 - 3.28 * k), BRASS, GOLD)
	_put(_quad(Vector3(-DOOR - 0.2, high, -LONG), Vector3(-DOOR - 0.2, high * 2, -LONG), Vector3(DOOR + 0.2, high * 2, -LONG), Vector3(DOOR + 0.2, high, -LONG)), Transform3D.IDENTITY, STONE, PAINT, 6)

func _aisle(half: float, high: float) -> void:
	_floor(half, 0, SCROLLS)
	_wall(half, 0, high, Color(0.45, 0.12, 0.2), DRAPE)
	var cells := range(1, 38).filter(func(k): return k % 13 < 10)
	_row(3.75, cells)
	if _hall == 0:
		_row(7.4, cells, true)
	_rail(5.55, 4.45, 0.5, 0.45, DARK)
	_rail(5.27, 4.5, 0.06, 0.08, WARM, NEON)
	_rail(5.83, 4.5, 0.06, 0.08, WARM, NEON)
	for s in [-1, 1]:
		for k in 3:
			var z := -(13 * k - 1.0) * CELL - 0.0
			if k > 0:
				_put(_lathe([[0.42, 0], [0.42, 0.5], [0.3, 0.6], [0.3, 3.2]], 12), _at(s * 5.55, 0, z), BRASS, GOLD)
				_put(_lathe([[0.3, 3.2], [0.72, 4.2], [0.8, 4.46]], 12), _at(s * 5.55, 0, z), WARM, LAMP)
				_light(HALO, Vector3(s * 5.55, 3.9, z), WARM, 1.5)
	var star := func(a: float) -> float: return 0.62 * (0.72 + 0.28 * pow(absf(cos(a * 2.5)), 0.6) * signf(cos(a * 5) + 1.01))
	var spade := func(a: float) -> float: return 0.62 * (0.80 + 0.30 * cos(a) * absf(cos(a)) - 0.24 * exp(-pow(a - PI, 2) * 6))
	var burst := func(a: float) -> float: return 0.66 * (1.0 if roundi(a / TAU * 40) % 4 < 2 else 0.62)
	for k in 3:
		for s in [-1, 1]:
			_neon(Vector3(s * 3.75, 3.35, -(13 * k + (0.4 if k == 0 else 0.0)) * CELL - 0.4), [star, spade, burst][(k + int(s > 0)) % 3], WARM)
	_portal(half, func(_x): return high, Color(0.32, 0.10, 0.16))
	_runway(2.25, 0.05)

func _canal() -> void:
	var half := 5.6
	_floor(2.5, -0.45, WATER)
	_floor(half, 0, MARBLE, 2.5, 1.0)
	_wall(2.5, -0.6, 0, Color(0.5, 0.36, 0.32))
	_wall(half, 0, 6.5, STONE, STREET)
	_rail(half - 0.12, 6.42, 0.55, 0.22, STONE)
	_vault(half + 0.5, 6.62, 4.2)
	_rail(2.72, 0.74, 0.2, 0.09, STONE)
	var stake := _lathe([[0.05, 0.0], [0.085, 0.22], [0.035, 0.42], [0.06, 0.74]], 5)
	for s in [-1, 1]:
		for k in 0 if _plain else 72:
			_put(stake, _at(s * 2.72, 0, -0.2 - 0.44 * k), STONE)
		for n in 12:    # Awnings over the shops.
			var z := -(floorf(n / 3.0) * 8 + 1.45 + 2.55 * (n % 3))
			if s > 0:
				z = -LONG - z
			var cloth := _quad(Vector3(-1.0, 2.35, 0.85), Vector3(-1.0, 2.85, 0.02), Vector3(1.0, 2.85, 0.02), Vector3(1.0, 2.35, 0.85))
			_put(cloth, _at(s * half, 0, z, -s * PI / 2), Color(0.85, 0.3, 0.3), PAINT, 1)
			_put(_quad(Vector3(-1.0, 2.15, 0.85), Vector3(-1.0, 2.35, 0.85), Vector3(1.0, 2.35, 0.85), Vector3(1.0, 2.15, 0.85)), _at(s * half, 0, z, -s * PI / 2), Color(0.85, 0.3, 0.3), PAINT, 1)
		for k in 4:
			var z := -4.0 - 8 * k + (0.0 if s > 0 else 1.6)
			_put(_lathe([[0.2, 0], [0.2, 0.2], [0.06, 0.5], [0.045, 2.7], [0.0, 2.75]], 6), _at(s * 3.3, 0, z), DARK, GOLD)
			for spot in [Vector3(0, 2.95, 0), Vector3(0.36, 2.55, 0), Vector3(-0.36, 2.55, 0)]:
				_put(_lathe([[0.03, -0.18], [0.15, -0.1], [0.18, 0.02], [0.12, 0.15], [0.0, 0.2]], _corners(14)), _at(s * 3.3 + spot.x, spot.y, z), WARM, LAMP)
			_light(HALO, Vector3(s * 3.3, 2.75, z), WARM, 1.3)
		for k in 2:
			_gondola(s * 1.5, -4.0 - 16 * k - (8 if s > 0 else 0), 0.10 * s)
	_put(_quad(Vector3(-2.5, -0.6, -LONG + 0.02), Vector3(-2.5, 0, -LONG + 0.02), Vector3(2.5, 0, -LONG + 0.02), Vector3(2.5, -0.6, -LONG + 0.02)), Transform3D.IDENTITY, STONE)
	_clock(4.3, -10.6)
	_portal(half + 0.5, _dome(half + 0.5, 6.62, 4.2), Color(0.74, 0.60, 0.52))
	_runway(2.52, 0.02)

## Nobody rides in it. It has a lantern at the stern, and in the evening it leaves the water.
func _gondola(x: float, z: float, turn: float) -> void:
	var ring := []
	for k in 13:
		var u := k / 12.0 * 2 - 1
		ring.append([0.6 * pow(maxf(0, 1 - pow(absf(u), 2.4)), 0.8) + 0.015, 0.16 + 0.5 * pow(absf(u), 5) + 0.1 * u * u, -0.3 + 0.5 * pow(absf(u), 6), u * 3.1])
	var here := _at(x, -0.32, z, turn)
	for k in 12:
		var a: Array = ring[k]
		var b: Array = ring[k + 1]
		for s in [-1.0, 1.0]:
			var p := Vector3(s * a[0], a[1], a[3])
			var q := Vector3(s * b[0], b[1], b[3])
			var keel_a := Vector3(0, a[2], a[3])
			var keel_b := Vector3(0, b[2], b[3])
			var side := _quad(keel_a, p, q, keel_b) if s < 0 else _quad(keel_b, q, p, keel_a)
			_put(side, here, Color(0.07, 0.05, 0.08), GOLD, 3)
			var inn := _quad(Vector3(0, a[1] - 0.16, a[3]), Vector3(0, b[1] - 0.16, b[3]), q, p)
			var inn_ := _quad(Vector3(0, b[1] - 0.16, b[3]), Vector3(0, a[1] - 0.16, a[3]), p, q)
			_put(inn if s > 0 else inn_, here, Color(0.62, 0.10, 0.16), PAINT, 3)
	_put(_block(0.6, 0.3, 0.5), here * _at(0, -0.1, 0.9), Color(0.75, 0.14, 0.2), PAINT, 3)
	_put(_block(0.04, 0.5, 0.16), here * _at(0, 0.66, -3.1), BRASS, GOLD, 3)
	_put(_block(0.03, 0.7, 0.03), here * _at(0, 0.4, 2.7), DARK, GOLD, 3)
	_put(_lathe([[0.06, 0.0], [0.1, 0.08], [0.1, 0.22], [0.0, 0.32]], 6), here * _at(0, 1.05, 2.7), WARM, LAMP, 3)
	_light(HALO, here * Vector3(0, 1.2, 2.7), WARM, 0.8, 3)

## Its faces have marks but no hands. Nobody here may know how late it is.
func _clock(x: float, z: float) -> void:
	_put(_lathe([[0.22, 0], [0.22, 0.25], [0.07, 0.5], [0.06, 2.5]], 8), _at(x, 0, z), DARK, GOLD)
	var face := Transform3D(Basis(Vector3.RIGHT, PI / 2), Vector3(x, 2.95, z + 0.13))
	_put(_lathe([[0.52, -0.24], [0.52, 0.0], [0.45, 0.03], [0.44, 0.0]], 18), face, BRASS, GOLD)
	_put(_lathe([[0.45, 0.0], [0.0, 0.001]], 18), face, Color(1, 0.95, 0.85), LAMP)
	for k in 12:
		_put(_block(0.035, 0.09, 0.01), Transform3D(Basis(Vector3.BACK, TAU * k / 12), Vector3(x, 2.95, z + 0.15)) * _at(0, 0.32, 0), DARK)

func _cards() -> void:
	var half := 9.0
	var high := 5.6
	_floor(half, 0, ROUNDS)
	_ceiling(4.6, high + 0.5, GLASS)
	_ceiling(half, high - 0.3, COFFER, 5.1)
	_wall(4.6, high - 0.3, high + 0.5, BRASS, GOLD)
	_rail(4.85, high - 0.42, 0.55, 0.16, BRASS, GOLD)
	_rail(4.52, high - 0.3, 0.07, 0.1, WARM, NEON)
	_wall(half, 0, high, Color(0.5, 0.10, 0.18), DRAPE)
	_row(8.0, range(2, 37).filter(func(k): return k % 9 < 7))
	for s in [-1, 1]:
		for k in 6:
			_table(s * 3.95, -2.9 - 5.2 * k, s)
			if k < 5:
				var z := -5.5 - 5.2 * k
				_put(_lathe([[0.5, 0], [0.5, 0.35], [0.36, 0.5], [0.36, 3.6], [0.46, 3.7]], 12), _at(s * 6.1, 0, z), BRASS, GOLD)
				_put(_lathe([[0.4, 3.7], [0.75, 4.6], [1.0, 5.25]], 20), _at(s * 6.1, 0, z), WARM, LAMP)
				_light(HALO, Vector3(s * 6.1, 4.6, z), WARM, 1.6)
	_whirl(44)
	_chandelier(3.0, 4.3, 0.85)
	_portal(half, func(x): return high + 0.5 if absf(x) < 4.6 else high - 0.3, Color(0.36, 0.08, 0.16))
	_runway(2.2, 0.05)

## Large playing cards that whirl down the hall. The shader moves them: here each is only a place, a side and a number.
func _whirl(many: int) -> void:
	var rim := PackedVector2Array()
	for k in 16:
		var way := Vector2.from_angle(TAU * (k + 0.5) / 16)
		rim.append((way.sign() * Vector2(0.435, 0.66) + Vector2.from_angle(TAU * (k / 4 + (k % 4) / 3.0) / 4) * 0.09) / Vector2(1.05, 1.5) + Vector2(0.5, 0.5))
	var spots := PackedVector2Array()
	for k in range(1, 15):
		spots.append_array([rim[0], rim[k], rim[k + 1]])
	var points := PackedVector3Array()
	var normals := PackedVector3Array()
	points.resize(spots.size())
	normals.resize(spots.size())
	for k in many:
		for side in [1.0, -1.0]:
			normals.fill(Vector3(0, 0, side))
			_put([points, normals, spots], _at(0, 0, -LONG * (k + 0.5) / many), STONE, CARD, fposmod(k * 0.618, 1.0))

## As large as a house, and above the ceiling until a line earns it. Two of them, so that one is always ahead.
## `wide` is the radius of its ring and `y` how high that hangs.
func _chandelier(wide: float, y: float, tall: float) -> void:
	var beads := [[0.0, -1.45], [0.4, -1.3], [0.76, -0.8], [0.97, 0.0]]
	var veil := [[0.97, 0.16], [0.62, 0.7], [0.36, 1.5], [0.25, 2.4], [0.44, 2.9], [0.40, 3.0]]
	var ring := [[0.97, -0.02], [1.06, 0.0], [1.06, 0.14], [0.97, 0.18]]
	var fit := func(p: Array) -> Array: return [p[0] * wide, p[1] * tall]
	for z in [-8.0, -24.0]:
		var here := _at(0, y, z)
		_put(_lathe(beads.map(fit), _corners(36)), here, STONE, CRYSTAL)
		_put(_lathe(veil.map(fit), _corners(36)), here, STONE, CRYSTAL)
		_put(_lathe(ring.map(fit), _corners(36)), here, BRASS, GOLD, 9)
		for k in 24:
			var way := Vector3(sin(TAU * k / 24), 0, cos(TAU * k / 24)) * wide * 1.08
			_light(CANDLE, here.origin + way + Vector3(0, 0.36, 0), WARM, 0.11, k)
		_light(CANDLE, here.origin, WARM, 4.0, 99)

## A round table with a game that everybody has just left.
func _table(x: float, z: float, s: int) -> void:
	var here := _at(x, 0, z)
	_put(_lathe([[0.55, 0], [0.5, 0.12], [0.2, 0.25], [0.2, 0.7], [1.0, 0.76]], 12), here, Color(0.28, 0.12, 0.08))
	_put(_lathe([[1.0, 0.72], [1.18, 0.78], [1.18, 0.86], [1.05, 0.9]], 16), here, Color(0.36, 0.14, 0.08))
	_put(_lathe([[1.06, 0.88], [0.0, 0.881]], 16), here, Color(0.10, 0.42, 0.26), PAINT, 2)
	for k in 5:
		var a := -s * PI / 2 + (k - 2) * 0.72
		var way := Vector3(sin(a), 0, cos(a))
		if _plain:
			continue
		_stool(here.origin + way * 1.62, a + PI)
		var stack := here.origin + way * 0.78 + Vector3(0, 0.88, 0)
		var tall := 0.05 + 0.05 * ((k * 7 + int(z)) & 3)
		_put(_lathe([[0.055, 0], [0.055, tall], [0, tall + 0.002]], 7), Transform3D(Basis.IDENTITY, stack), [Color(0.9, 0.2, 0.25), Color(0.95, 0.9, 0.8), Color(0.2, 0.35, 0.8)][(k + int(z)) % 3])
		for n in 2:
			_put(_quad(Vector3(-0.07, 0, 0.1), Vector3(-0.07, 0, -0.1), Vector3(0.07, 0, -0.1), Vector3(0.07, 0, 0.1)), _at(stack.x - way.x * 0.25 + 0.09 * n, 0.89 + 0.004 * n, stack.z - way.z * 0.25, a + 0.2 * n), Color(1, 0.98, 0.94))
	_put(_lathe([[0.62, 2.35], [0.5, 2.55], [0.12, 2.8], [0.02, 2.82], [0.02, 5.4]], _corners(12)), here, Color(0.9, 0.5, 0.3), LAMP, 4)
	_light(BEAM, here.origin + Vector3(0, 0.9, 0), WARM, 1.5)

func _court() -> void:
	var half := 10.0
	_floor(half, 0, MARBLE)
	_wall(half, 0, 5.6, STONE, PAINT, 5)
	_ceiling(half, 5.6, COFFER, 6.9)
	_rail(6.65, 5.3, 1.1, 0.3, STONE)
	_rail(6.65, 5.6, 0.8, 0.5, Color(0.9, 0.78, 0.66))
	_rail(6.55, 6.1, 1.3, 0.22, STONE)
	_vault(7.2, 6.3, 5.2)
	_fountain()
	var pot := _lathe([[0.3, 0], [0.24, 0.1], [0.24, 0.7], [0.32, 0.78], [0.1, 0.84], [0.12, 0.95], [0.42, 1.25], [0.46, 1.5], [0.36, 1.6]], _corners(16))
	for s in [-1, 1]:
		for k in 8:
			var z := -2.0 - 4 * k
			_column(s * 6.65, z, 5.3, 0.38)
			_light(HALO, Vector3(s * 9.6, 2.2, z - 2), WARM, 1.7)
			if k % 2:
				continue
			_put(pot, _at(s * 7.3, 0, z - 2), Color(0.92, 0.84, 0.74))
			for ball in [[2.05, 0.62], [2.95, 0.42], [3.5, 0.24]]:
				_put(_ball(ball[1], _corners(12)), _at(s * 7.3, ball[0], z - 2), Color(0.28, 0.52, 0.25), LEAF, 0.2)
	_portal(half, func(x): return _dome(7.2, 6.3, 5.2).call(x) if absf(x) < 7.2 else 5.6, Color(0.80, 0.64, 0.54))
	_runway(2.15, 0.05)

## The great fountain. Its water is all light: the shader throws every jet, here each is only a ribbon with a number.
func _fountain() -> void:
	var here := _at(0, 0, -LONG / 2)
	_put(_lathe([[POOL + 0.9, 0], [POOL + 0.9, 0.15], [POOL + 0.2, 0.16], [POOL + 0.2, 0.36], [POOL + 0.28, 0.46], [POOL - 0.1, 0.46], [POOL - 0.1, 0.3]], _corners(56)), here, STONE)
	_put(_lathe([[POOL - 0.1, 0.32], [3.0, 0.321], [0.0, 0.322]], _corners(56)), here, STONE, WATER, 1)
	_put(_lathe([[2.5, 0.3], [2.7, 0.72], [2.8, 0.8], [2.6, 0.8], [2.55, 0.7]], _corners(40)), here, BRASS, GOLD)
	_put(_lathe([[2.56, 0.74], [0.0, 0.741]], _corners(40)), here, STONE, WATER, 1)
	var ribbon := PackedVector2Array()
	for k in 9:
		for corner in [Vector2(-1, k), Vector2(-1, k + 1), Vector2(1, k + 1), Vector2(-1, k), Vector2(1, k + 1), Vector2(1, k)]:
			ribbon.append(Vector2(corner.x, corner.y / 9))
	var none := PackedVector3Array()
	none.resize(ribbon.size())
	for ring in [[0, 9], [1, 16], [2, 28]]:
		for n in ring[1]:
			_lamps.add([none, none, ribbon], here, Color(0.85, 0.95, 1.0, 0.1), Vector2(JET, ring[0] * 64 + n + 0.5))
	_light(HALO, here.origin + Vector3(0, 1.6, 0), Color(0.9, 0.95, 1.0), 4.0, 7)
	for k in 44:
		var way := Vector3(sin(TAU * k / 44), 0, cos(TAU * k / 44)) * (POOL + 0.24)
		_light(BULB, here.origin + way + Vector3(0, 0.5, 0), WARM, 0.1, k)

func _pyramid() -> void:
	var half := 10.0
	var high := 13.0
	_floor(half, 0, SCROLLS, 0.0, 1.0)
	_run(Vector2(0, high), Vector2(-half, 0), DARK, SLOPE)
	_run(Vector2(half, 0), Vector2(0, high), DARK, SLOPE)
	_rail(0, high - 0.6, 0.5, 0.1, WARM, NEON)
	_chandelier(3.9, 6.4, 1.35)
	for s in [-1, 1]:
		for k in 5:
			_palm(s * 4.7, -2.4 - 6.4 * k, 3.1 + 0.5 * (k % 2))
		for z in ([-9.0, -21.8] if s > 0 else [-15.4]):
			_volcano(s * 6.3, z)
	_portal(half, func(x): return high * (1 - absf(x) / half), Color(0.26, 0.12, 0.18))
	_runway(2.2, 0.05)

## Small enough for indoors. It goes off when somebody sings well.
func _volcano(x: float, z: float) -> void:
	var rings := [[2.3, 0.0], [1.9, 0.5], [1.35, 1.25], [0.95, 2.1], [0.7, 2.8], [0.5, 3.0], [0.3, 2.75]]
	var rock := _lathe(rings, _corners(26))
	for k in rock[0].size():
		var p: Vector3 = rock[0][k]
		var a := atan2(p.x, p.z)
		var r := 1 + 0.16 * sin(a * 5 + p.y) + 0.08 * sin(a * 9 - p.y * 3)
		rock[0][k] = Vector3(p.x * r, p.y, p.z * r)
	_put(rock, _at(x, 0, z), Color(0.24, 0.15, 0.16), LAVA)
	_light(HALO, Vector3(x, 3.0, z), Color(1.0, 0.42, 0.12), 1.9, 5)
	_light(FIRE, Vector3(x, 2.7, z), Color(1.0, 0.5, 0.15), 0.6)
