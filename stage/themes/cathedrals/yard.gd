extends Object
## The masons' yard: what is cut in the same way for every cathedral, from the measures of its house.

const Mason := preload("res://themes/cathedrals/mason.gd")

## A frame from the edge of the picture to a window.
static func ring() -> ArrayMesh:
	var it := Mason.new()
	for z in 2:
		for c in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1), Vector2(-1, -1)]:
			it.point(Vector3(c.x, c.y, z), Vector3.ZERO, Color.WHITE)
	it.net(2, 5, true)
	return it.mesh()

static func _side(x: float, top: float, foot: float, bay: float) -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(x, top, 0), Vector3(x, top, bay), Vector3(x, foot, 0), Vector3(x, foot, bay), Color.WHITE, 4)
	it.both()
	return it.mesh()

static func wall(h) -> ArrayMesh:
	return _side(h.HALF, h.GLASS.x + h.GLASS.y, h.GLASS.x, h.BAY)

static func aisle(h) -> ArrayMesh:
	return _side(h.AISLE.x, h.AISLE.y, h.FOOT, h.BAY)

static func floor_(h) -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(-h.AISLE.x, 0, 0), Vector3(-h.AISLE.x, 0, h.BAY), Vector3(h.AISLE.x, 0, 0), Vector3(h.AISLE.x, 0, h.BAY), Color.WHITE, 4)
	return it.mesh()

static func end(h) -> ArrayMesh:
	var it := Mason.new()
	var x: float = h.AISLE.x + 1
	it.quad(Vector3(-x, h.CROWN + 3, 0), Vector3(x, h.CROWN + 3, 0), Vector3(-x, -1, 0), Vector3(x, -1, 0), Color.WHITE)
	return it.mesh()

static func halo() -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(-3.3, 3.3, 0), Vector3(3.3, 3.3, 0), Vector3(-3.3, -3.3, 0), Vector3(3.3, -3.3, 0), Color.WHITE)
	return it.mesh()

## The arch between two piers, and the wall over it up to the picture of the high wall.
static func arcade(it: Mason, h, spring: float, half: float, high: float, fine: bool, orders := 3, size := 0.27) -> void:
	var mid := Vector3(h.HALF, spring, h.BAY / 2)
	var bow := Mason.bow(mid, Vector3.BACK, half, high, 11 if fine else 6)
	it.sweep(bow, Vector3.RIGHT, Mason.orders(orders, size, 0.0, 6 if fine else 3))
	it.sweep(bow, Vector3.RIGHT, PackedVector2Array([Vector2(0, 1.7), Vector2(0, 0.75)]), Mason.STONE, 0.6)   # The arch is as deep as the pier.
	for k in bow.size() - 1:
		var a := bow[k] + (bow[k] - mid).normalized() * (orders * size + 0.17)
		var b := bow[k + 1] + (bow[k + 1] - mid).normalized() * (orders * size + 0.17)
		it.quad(a, b, Vector3(h.HALF - 0.01, h.GLASS.x + 0.07, a.z), Vector3(h.HALF - 0.01, h.GLASS.x + 0.07, b.z), Color(0.9, Mason.STONE, 0))   # It laps over the picture, or a crack would show.

## A moulding that runs along the wall.
static func course(it: Mason, h, y: float, size := 0.2) -> void:
	it.sweep(PackedVector3Array([Vector3(h.HALF, y, 0), Vector3(h.HALF, y, h.BAY)]), Vector3.RIGHT,
		PackedVector2Array([Vector2(-size, size * 0.25), Vector2(-size * 0.6, -size * 0.8), Vector2(size * 0.3, -size * 1.2), Vector2(size * 0.9, -size), Vector2(size, size * 0.25)]))

## The aisle: a dark tunnel with a rib and a shaft at each bay.
static func side_aisle(it: Mason, h, spring: float, top: float) -> void:
	var tunnel := PackedVector3Array()
	for k in 7:
		tunnel.append(Vector3(lerpf(h.AISLE.x, h.HALF, k / 6.0), spring + (top - spring) * sqrt(1 - pow(1 - k / 6.0, 2)), 0))
	for at in tunnel:
		for z in [0.0, h.BAY]:
			it.point(at + Vector3(0, 0, z), (Vector3((h.AISLE.x + h.HALF) / 2, spring * 0.6, 0) - at).normalized(), Color(0.6, Mason.WEB, 0))
	it.net(tunnel.size(), 2)
	it.sweep(tunnel, Vector3.BACK, Mason.rib(0.2, 0.4, true), Mason.STONE, 0.7)
	it.post(Vector3(h.AISLE.x - 0.1, 0, 0), Mason.ring(0.34, 10), [[0.0, 0.15], [0.8, 0.15], [0.9, 0.0], [spring - 0.5, 0.0], [spring, 0.25]], Mason.STONE, 0.7)

## Half a bay of a vault in four parts, from a wall to the crown. Every rib starts on the capital and lies on the web.
static func vault(it: Mason, h, fine: bool) -> void:
	var half: float = h.HALF
	var bay: float = h.BAY
	var across := func(x: float) -> float: return h.SPRING + Mason.rise(half, h.CROWN - h.SPRING, x)
	var steps := 12 if fine else 7
	for end_ in [0.0, 1.0]:
		var z := func(far: float) -> float: return far if end_ == 0.0 else bay - far
		# Between the arch across the nave and the diagonal rib the web is a plain curve.
		for k in steps + 1:
			var u := pow(k / float(steps), 1.4)
			var x := half * (1 - u)
			var slope: float = (across.call(maxf(0, x - 0.05)) - across.call(x + 0.05)) / 0.1
			for far in [0.0, bay / 2 * u]:
				it.point(Vector3(x, across.call(x), z.call(far)), Vector3(-slope, -1, 0).normalized(), Color(lerpf(0.55, 1.0, u), Mason.WEB, 0))
		it.net(steps + 1, 2)
		# From there to the wall it twists, because the arch on the wall starts higher.
		var ribs := {}
		for k in steps + 1:
			var u := pow(k / float(steps), 1.4)
			var wall_ := Vector3(half, lerpf(h.SPRING, h.STILT, minf(1, u * 6)) + Mason.rise(bay / 2, h.CROWN - h.STILT, bay / 2 * (1 - u)) * smoothstep(0, 0.12, u), z.call(bay / 2 * u))
			var cross := Vector3(half * (1 - u), across.call(half * (1 - u)), z.call(bay / 2 * u))
			for s in 7:
				var at := cross.lerp(wall_, s / 6.0)
				ribs.get_or_add(s, PackedVector3Array()).append(at)
				var lean := (wall_ - cross).cross(Vector3(-half, 6, 0)).normalized()
				it.point(at, lean if lean.y < 0 else -lean, Color(lerpf(0.5, 1.0, u), Mason.WEB, 0))
		it.net(steps + 1, 7)
		rib(it, ribs[0], 0.17, fine)
		if end_ == 0.0:
			var arch := PackedVector3Array()
			for k in steps + 1:
				var x := half * (1 - pow(k / float(steps), 1.4))
				arch.append(Vector3(x, across.call(x), 0))
			rib(it, arch, 0.30, fine)

## Two bays of a vault in six parts: the ribs of its two diagonals and of a third arch meet in the middle, and each
## wall has two narrow arches.
static func vault_six(h) -> ArrayMesh:
	var it := Mason.new()
	it.eye = h.EYE
	var half: float = h.HALF
	var mid: float = h.BAY
	var across := func(x: float) -> float: return h.SPRING + Mason.rise(half, h.CROWN - h.SPRING, x)
	var steps := 11
	for end_ in [0.0, 1.0]:
		var z := func(far: float) -> float: return far if end_ == 0.0 else 2 * mid - far
		var diagonal := PackedVector3Array()
		for k in steps + 1:
			var u := pow(k / float(steps), 1.4)
			var x := half * (1 - u)
			var slope: float = (across.call(maxf(0, x - 0.05)) - across.call(x + 0.05)) / 0.1
			diagonal.append(Vector3(x, across.call(x), z.call(mid * u)))
			for far in [0.0, mid * u]:
				it.point(Vector3(x, across.call(x), z.call(far)), Vector3(-slope, -1, 0).normalized(), Color(lerpf(0.55, 1.0, u), Mason.WEB, 0))
		it.net(steps + 1, 2)
		# From the diagonal to the middle arch there is a narrow cell, that opens over the window.
		var cell := func(k: int, s: int) -> Vector3:
			var u := pow(clampf(k / float(steps), 0, 1), 1.4)
			var low: float = across.call(half * (1 - u))
			var top := lerpf(h.CROWN - 1.6, h.CROWN, sqrt(u))
			return Vector3(half * (1 - u), low + (top - low) * pow(1 - pow(absf(s / 4.0 - 1), 2.4), 0.62), z.call(lerpf(mid * u, mid, s / 8.0)))
		for k in steps + 1:
			for s in 9:
				var at: Vector3 = cell.call(k, s)
				var way: Vector3 = (cell.call(mini(steps, k + 1), s) - cell.call(maxi(0, k - 1), s)).cross(cell.call(k, mini(8, s + 1)) - cell.call(k, maxi(0, s - 1)))
				way = way.normalized() if way.length() > 0.0001 else Vector3.DOWN
				it.point(at, way if way.y < 0 else -way, Color(lerpf(0.5, 1.0, k / float(steps)), Mason.WEB, 0))
		it.net(steps + 1, 9)
		rib(it, diagonal, 0.16, true)
	for at in [0.0, mid]:
		var arch := PackedVector3Array()
		for k in steps + 1:
			var x := half * (1 - pow(k / float(steps), 1.4))
			arch.append(Vector3(x, across.call(x), at))
		rib(it, arch, 0.27 if at == 0.0 else 0.15, true)
	it.both()
	it.post(Vector3(0, h.CROWN - 0.3, mid), Mason.cluster(0.35, [[0.4, 0.0, 0.2], [0.4, PI / 2, 0.2], [0.4, PI, 0.2], [0.4, -PI / 2, 0.2]], 24), [[-0.34, -0.3], [-0.30, 0.0], [-0.12, 0.12], [0.1, 0.05]], Mason.GOLD)
	return it.mesh()

static func rib(it: Mason, path: PackedVector3Array, wide: float, fine: bool) -> void:
	var way := path[-1] - path[0]
	it.sweep(path, Vector3.UP.cross(Vector3(way.x, 0, way.z)).normalized(), Mason.rib(wide, wide * 1.7, not fine))

static func boss(it: Mason, h) -> void:
	it.post(Vector3(0, h.CROWN - 0.3, h.BAY / 2), Mason.cluster(0.35, [[0.4, 0.0, 0.2], [0.4, PI / 2, 0.2], [0.4, PI, 0.2], [0.4, -PI / 2, 0.2]], 24), [[-0.34, -0.3], [-0.30, 0.0], [-0.12, 0.12], [0.1, 0.05]], Mason.GOLD)

## Before each pier stands a hearse, an iron gable full of candles, and three more burn on a bracket.
static func _tapers(h) -> Array[Vector3]:
	if h.LEDGE > 0:   # Seen from up here nobody would see the hearses, so the candles stand on the stone.
		return h.tapers()
	var all: Array[Vector3] = []
	var x: float = h.HALF - 1.7
	for k in 11:
		all.append(Vector3(x + 0.21 * (k - 5), 2.32 - 0.15 * absi(k - 5) - 0.11 * fposmod(k * 0.62, 1.0), 0))
	for k in 10:
		all.append(Vector3(x + 0.105 + 0.21 * (k - 5), 1.98 - 0.15 * absf(k - 4.5) - 0.11 * fposmod(k * 0.38, 1.0), -0.35))
	for k in 3:
		all.append(Vector3(x + 0.1 + 0.2 * k, 4.72 - 0.08 * (k % 2), 0.5 * (k - 1)))
	return all

static func candles(it: Mason, h) -> void:
	if h.LEDGE > 0:
		for at in _tapers(h):
			it.taper(at, 0.42, 0.055)
		return
	var x: float = h.HALF - 1.7
	it.post(Vector3(x, 0, 0), Mason.ring(0.05, 6), [[0.0, 0.35], [0.12, 0.3], [0.2, 0.0], [2.1, 0.0]], Mason.IRON)
	for side in [-1, 1]:
		it.sweep(PackedVector3Array([Vector3(x, 2.12, 0), Vector3(x + side * 1.12, 1.32, 0)]), Vector3.BACK, Mason.rib(0.05, 0.09, true), Mason.IRON)
		it.sweep(PackedVector3Array([Vector3(x, 1.78, -0.35), Vector3(x + side * 1.1, 0.99, -0.35)]), Vector3.BACK, Mason.rib(0.05, 0.09, true), Mason.IRON)
	it.sweep(PackedVector3Array([Vector3(x + 0.2, 4.45, -0.6), Vector3(x + 0.2, 4.45, 0.6)]), Vector3.RIGHT, Mason.rib(0.05, 0.08, true), Mason.IRON)
	it.sweep(PackedVector3Array([Vector3(x + 0.2, 4.42, 0), Vector3(x + 1.4, 3.9, 0)]), Vector3.BACK, Mason.rib(0.04, 0.08, true), Mason.IRON)
	for at in _tapers(h):
		it.taper(at, 0.24)

static func glow(h) -> ArrayMesh:
	var it := Mason.new()
	for side in [-1, 1]:
		var tapers := _tapers(h)
		for k in tapers.size():
			it.flame(tapers[k] * Vector3(side, 1, 1), k * 0.071, 1.5 if h.LEDGE > 0 else 1.0)
		it.warmth(Vector3(side * (h.HALF - h.FIRE.x + 0.1), h.FIRE.y, 0), 2.2)
		it.warmth(Vector3(side * (h.HALF - h.FIRE.z), h.FIRE.w, 0), 1.5)
		for k in 7 if h.LEDGE == 0 else 0:
			it.flame(Vector3(side * (h.AISLE.x - 1.2), 2.0, h.BAY / 2 + 0.7 * (k - 3)), k * 0.13, 1.2, 0.0)
	# A beam from each window down to the floor.
	var way: Vector3 = Vector3(-h.STEEP.x, -h.STEEP.y, -h.STEEP.z) * h.BEAM.y / h.STEEP.y
	for p in [[h.BEAM.y, 0, 0], [h.BEAM.x, 0, 1], [h.BEAM.y, 1, 0], [h.BEAM.x, 1, 1]]:
		it.point(Vector3(-h.HALF, p[0], h.BAY / 2) + way * p[1], Vector3.ZERO, Color(0, 0.31, 0.153), Vector2(p[1], p[2]))
	it.net(2, 2, true)
	return it.mesh()
