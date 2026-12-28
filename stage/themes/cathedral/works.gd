extends RefCounted
## The furniture of the nave: the altar with its wings, the rood screen, the pulpit and the choir stalls.

const Mason := preload("res://themes/cathedral/mason.gd")
const AXIS := 7.8         ## How high the middle of the rose is, and with it the middle of the altar.
const ROSE := 4.7         ## Its radius.

## Steps, a table with a cloth, a base full of niches, and gilded towers around the opening of the wings.
static func altar() -> ArrayMesh:
	var it := Mason.new()
	for k in 3:
		it.box(Vector3(-7.4 + 0.8 * k, 0.18 * k, -5.0 + 0.6 * k), Vector3(7.4 - 0.8 * k, 0.18 * (k + 1), 0))
	it.box(Vector3(-3.5, 0.54, -2.7), Vector3(3.5, 1.55, -1.4), Mason.CLOTH)
	it.box(Vector3(-3.7, 1.55, -2.9), Vector3(3.7, 1.68, -1.2), Mason.STONE)
	for k in 8:
		var at := _altar_taper(k)
		it.post(Vector3(at.x, 0, at.z), Mason.ring(0.05, 6), [[1.68, 0.12], [1.74, 0.02], [2.0, 0.01], [2.04, 0.07], [2.08, 0.0]], Mason.GOLD)
		it.taper(at, 0.5, 0.045)
	it.box(Vector3(-5.3, 0.54, -0.9), Vector3(5.3, 2.8, 0), Mason.WOOD, 0.5)
	for k in 12:
		it.niche(Vector3((k - 5.5) * 0.86, 1.75, -0.95), Vector3.RIGHT, 0.36, 0.45, 0.42, 0.05)
	var cornice := PackedVector2Array([Vector2(0.2, 0.3), Vector2(0.16, -0.2), Vector2(0.02, -0.28), Vector2(-0.08, -0.45), Vector2(-0.2, -0.5), Vector2(-0.2, 0.3)])
	for y in [2.88, 12.72]:
		it.sweep(PackedVector3Array([Vector3(-5.6, y, -0.5), Vector3(5.6, y, -0.5)]), Vector3.BACK, cornice, Mason.GOLD)
	for side in [-1, 1]:
		# A tower on each side: clustered shafts with a niche in every storey.
		it.post(Vector3(side * 5.3, 0, -0.5), Mason.cluster(0.24, [[0.24, 0.0, 0.1], [0.24, PI * 0.5, 0.1], [0.24, PI, 0.1], [0.24, -PI * 0.5, 0.1]], 24),
			[[0.54, 0.3], [0.9, 0.3], [1.0, 0.0], [5.0, 0.0], [5.05, 0.12], [5.2, 0.12], [5.25, 0.0], [7.7, 0.0], [7.75, 0.12], [7.9, 0.12], [7.95, 0.0], [10.3, 0.0], [10.35, 0.12], [10.5, 0.12], [10.55, 0.0], [12.9, 0.0]], Mason.GOLD)
		it.spire(Vector3(side * 5.3, 0, -0.5), 0.36, 12.9, 14.0, 17.4)
		it.spire(Vector3(side * 2.65, 0, -0.5), 0.36, 12.9, 15.0, 19.4)
	it.spire(Vector3(0, 0, -0.5), 0.55, 12.9, 16.6, 23.0)
	for k in 4:
		var at := Vector3((k - 1.5) * 2.65, 12.95, -0.6)
		it.niche(at, Vector3.RIGHT, 1.2, 0.3, 1.9, 0.10)
		it.niche(at + Vector3(-0.5, 0, 0.05), Vector3.RIGHT, 0.45, 0.2, 0.7, 0.05)
		it.niche(at + Vector3(0.5, 0, 0.05), Vector3.RIGHT, 0.45, 0.2, 0.7, 0.05)
		it.spire(at, 0.09, 2.2 , 2.4, 3.3)
	return it.mesh()

static func _altar_taper(k: int) -> Vector3:
	return Vector3((k - 3.5) * 0.92, 2.55, -2.1)

static func altar_flames() -> ArrayMesh:
	var it := Mason.new()
	for k in 8:
		it.flame(_altar_taper(k), k * 0.13, 1.3)
	it.warmth(Vector3(-1.8, 2.7, -2.1), 2.6)
	it.warmth(Vector3(1.8, 2.7, -2.1), 2.6)
	return it.mesh()

## Red says which wing it is, from the lower left to the upper right, and green on which side it hangs.
static func wings() -> ArrayMesh:
	var it := Mason.new()
	for k in 4:
		var low := AXIS + 4.8 * (k / 2 - 1)
		it.quad(Vector3(0, low + 4.8, 0), Vector3(1, low + 4.8, 0), Vector3(0, low, 0), Vector3(1, low, 0), Color(k / 4.0, k % 2, 0))
	return it.mesh()

## A rood screen: one wide arch with a fringe of small ones for the glide to pass, a loft with candles on both sides.
static func screen() -> ArrayMesh:
	var it := Mason.new()
	var roll := PackedVector2Array([Vector2(0, 0.7), Vector2(0, 0.15), Vector2(0.12, -0.1), Vector2(0.22, -0.42), Vector2(0.42, -0.58), Vector2(0.62, -0.42), Vector2(0.72, -0.1), Vector2(0.95, 0.05), Vector2(1.05, 0.7)])
	var arch := Mason.bow(Vector3(0, 7.4, 0), Vector3.RIGHT, 4.7, 6.2, 12)
	it.sweep(arch, Vector3.BACK, roll)
	it.sweep(arch, Vector3.BACK, Mason.rib(0.07, 0.12, true), Mason.GOLD)
	for k in arch.size() - 1:
		var from := arch[k]
		var to := arch[k + 1]
		var inward := (Vector3(0, 7.4, 0) - (from + to) / 2).normalized()
		var lobe := PackedVector3Array()
		for j in 7:
			lobe.append(from.lerp(to, j / 6.0) + inward * sin(PI * j / 6.0) * 0.42)
		it.sweep(lobe, Vector3.BACK, Mason.rib(0.05, 0.08, true), Mason.GOLD)
	for side in [-1, 1]:
		it.post(Vector3(side * 5.2, 0, 0), Mason.cluster(0.42, [[0.42, 0.0, 0.2], [0.42, PI * 0.5, 0.2], [0.42, PI, 0.2], [0.42, -PI * 0.5, 0.2]], 32), [[0.0, 0.3], [0.7, 0.3], [0.8, 0.0], [6.5, 0.0], [6.55, 0.08], [6.7, 0.0], [7.1, 0.26], [7.4, 0.3]])
		for k in 2:
			var mid := Vector3(side * (6.75 + 2.1 * k), 0, 0)
			it.niche(mid, Vector3.RIGHT, 0.98, 4.0, 1.5, 0.12, Mason.STONE)
			it.niche(mid + Vector3(0, 4.0, 0), Vector3.RIGHT, 0.86, 0.0, 1.3, 0.05)
			it.post(Vector3(side * (7.8 + 2.1 * k), 0, 0), Mason.ring(0.16, 8), [[0.0, 0.14], [0.5, 0.14], [0.56, 0.0], [3.8, 0.0], [4.0, 0.12]])
		# The loft: a parapet of gilded niches between two mouldings.
		it.box(Vector3(minf(side * 5.7, side * 10.4), 5.95, -0.3), Vector3(maxf(side * 5.7, side * 10.4), 7.9, 0.4), Mason.STONE, 0.7)
		for y in [5.95, 7.9]:
			it.sweep(PackedVector3Array([Vector3(side * 5.6, y, 0), Vector3(side * 10.6, y, 0)]), Vector3.BACK, PackedVector2Array([Vector2(0.14, 0.4), Vector2(0.14, -0.38), Vector2(0, -0.52), Vector2(-0.14, -0.38), Vector2(-0.14, 0.4)]), Mason.GOLD)
		for k in 6:
			it.niche(Vector3(side * (6.1 + 0.78 * k), 6.15, -0.36), Vector3.RIGHT, 0.34, 0.8, 0.6, 0.04)
			it.tracery(Vector3(side * (6.1 + 0.78 * k), 6.15, -0.34), Vector3.RIGHT, 0.30, 0.95, 0.02)
		for k in 9:
			it.taper(_loft_taper(k, side), 0.3)
		it.spire(Vector3(side * 5.75, 0, -0.2), 0.26, 7.9, 10.6, 14.4)
		# A gable that rises in a double curve to a cross over the arch.
		var gable := PackedVector3Array()
		for k in 13:
			var u := k / 12.0
			gable.append(Vector3(side * 5.6 * pow(1 - u, 1.35) * (1 + 0.35 * sin(PI * u)), 9.2 + 9.4 * pow(u, 1.25), -0.1))
		it.sweep(gable, Vector3.BACK, Mason.rib(0.16, 0.26, true), Mason.GOLD)
		for k in range(1, 12):
			it.post(gable[k] + Vector3(side * 0.12, 0, 0), Mason.ring(0.13, 5), [[0.0, -0.05], [0.16, 0.04], [0.34, -0.02], [0.42, -0.12]], Mason.GOLD)
	it.box(Vector3(-0.09, 18.4, -0.09), Vector3(0.09, 21.4, 0.09), Mason.GOLD)
	it.box(Vector3(-0.8, 20.2, -0.09), Vector3(0.8, 20.38, 0.09), Mason.GOLD)
	return it.mesh()

static func _loft_taper(k: int, side: int) -> Vector3:
	return Vector3(side * (6.2 + 0.46 * k), 8.4, -0.2)

static func screen_flames() -> ArrayMesh:
	var it := Mason.new()
	for side in [-1, 1]:
		for k in 9:
			it.flame(_loft_taper(k, side), k * 0.11 + side * 0.05, 1.2)
		it.warmth(Vector3(side * 8, 8.4, -0.2), 3.0)
	return it.mesh()

const DESK := Vector3(-6.3, 0, 0)

## A pulpit beside the way: a carved cup on a stem, a stair that winds up to it, and a canopy of spires over it.
static func pulpit() -> ArrayMesh:
	var it := Mason.new()
	it.place = Transform3D(Basis.from_scale(Vector3.ONE * 1.3), DESK)
	var eight := Mason.ring(1.0, 8, PI / 8)
	it.post(Vector3.ZERO, Mason.cluster(0.2, [[0.24, 0.0, 0.12], [0.24, PI * 0.5, 0.12], [0.24, PI, 0.12], [0.24, -PI * 0.5, 0.12]], 24), [[0.0, 0.5], [0.25, 0.5], [0.35, 0.2], [0.5, 0.0], [1.1, 0.0]])
	it.post(Vector3.ZERO, eight, [[1.0, -0.78], [1.5, -0.45], [1.8, -0.05], [1.85, 0.12], [2.0, 0.12], [2.05, 0.0], [3.2, 0.0], [3.25, 0.16], [3.45, 0.2], [3.5, 0.1], [3.5, -0.8]])
	for k in 8:
		var way := Vector2.from_angle(PI / 8 + TAU * k / 8)
		var next := Vector2.from_angle(PI / 8 + TAU * (k + 1) / 8)
		var mid := (way + next) / 2
		var along := Vector3(next.x - way.x, 0, next.y - way.y).normalized()
		it.spire(Vector3(way.x, 0, way.y) * 1.04, 0.10, 1.75, 3.1, 3.7)
		it.niche(Vector3(mid.x * 1.04, 2.1, mid.y * 1.04), along, 0.30, 0.56, 0.44, 0.035)
		it.tracery(Vector3(mid.x * 1.02, 2.1, mid.y * 1.02), along, 0.27, 0.62, 0.016)
		it.niche(Vector3(mid.x * 0.86, 1.45, mid.y * 0.86), along, 0.22, 0.05, 0.28, 0.035)
		# The canopy: gables between hanging pinnacles, and a second ring of them higher up.
		it.niche(Vector3(mid.x * 1.32, 4.95, mid.y * 1.32), along, 0.46, 0.05, 0.95, 0.06)
		it.spire(Vector3(way.x, 0, way.y) * 1.38, 0.10, 4.6, 5.7, 6.9)
		it.spire(Vector3(way.x, 0, way.y) * 0.80, 0.08, 5.9, 7.0, 8.0)
	it.post(Vector3.ZERO, eight, [[4.95, 0.22], [5.15, 0.3], [5.25, 0.26], [5.3, 0.05], [5.9, -0.28], [6.0, -0.1], [6.1, -0.1], [6.15, -0.34], [7.0, -0.45], [7.05, -0.36], [7.15, -0.36], [7.2, -0.55]], Mason.GOLD)
	it.post(Vector3.ZERO, eight, [[5.25, -0.95], [4.96, 0.2]], Mason.WOOD, 0.35)
	it.spire(Vector3.ZERO, 0.46, 7.1, 7.6, 10.4)
	# What carries it: a panel up the back, with a gilded arch.
	it.box(Vector3(-0.75, 3.4, 0.86), Vector3(0.75, 5.0, 1.0), Mason.WOOD, 0.7)
	it.niche(Vector3(0, 3.6, 0.84), Vector3.RIGHT, 0.5, 0.5, 0.6, 0.06)
	for side in [-1, 1]:
		it.taper(Vector3(side * 0.95, 3.95, -0.5), 0.4)
	# The stair.
	var rail := PackedVector3Array()
	var foot := PackedVector3Array()
	for k in 19:
		var a := lerpf(PI * 1.02, PI * 0.42, k / 18.0)
		var p := Vector3(-0.7 + cos(a) * 2.0, 1.85 * k / 18.0, 1.0 + sin(a) * 1.5)
		foot.append(p)
		rail.append(p + Vector3(0, 1.1, 0))
	it.sweep(rail, Vector3.UP, PackedVector2Array([Vector2(-0.1, -0.06), Vector2(-0.1, 0.08), Vector2(0.1, 0.08), Vector2(0.1, -0.06)]), Mason.GOLD)
	it.sweep(foot, Vector3.UP, PackedVector2Array([Vector2(-0.12, -0.3), Vector2(-0.12, 0.1), Vector2(0.12, 0.1), Vector2(0.12, -0.3)]))
	for p in foot:
		it.post(p, Mason.ring(0.045, 5), [[0.0, 0.0], [1.1, 0.0]])
	return it.mesh()

static func pulpit_flames() -> ArrayMesh:
	var it := Mason.new()
	for side in [-1, 1]:
		var at := DESK + Vector3(side * 0.95, 3.95, -0.5) * 1.3
		it.flame(at, 0.3 + side * 0.2, 1.3)
		it.warmth(at, 1.8)
	return it.mesh()

## Two bays of choir stalls between the piers: a desk in front, seats with high arms, and a canopy over each.
static func stalls() -> ArrayMesh:
	var it := Mason.new()
	for bay in 2:
		var from := 7.0 * bay + 1.05
		it.box(Vector3(9.0, 0, from), Vector3(9.18, 1.15, from + 4.9), Mason.WOOD, 0.8)
		it.box(Vector3(9.3, 0, from), Vector3(11.0, 0.4, from + 4.9), Mason.WOOD, 0.5)
		it.box(Vector3(10.7, 0.4, from), Vector3(11.0, 6.2, from + 4.9), Mason.WOOD, 0.45)
		for end in 2:
			it.spire(Vector3(9.1, 0, from + 4.9 * end), 0.13, 0.0, 1.35, 2.0, Mason.WOOD)
			it.box(Vector3(9.7, 0.4, from + 4.9 * end - 0.05), Vector3(10.9, 4.2, from + 4.9 * end + 0.05), Mason.WOOD, 0.8)
		for k in 4:
			var z := from + 1.225 * (k + 0.5)
			var toward := Vector3.BACK
			it.niche(Vector3(8.98, 0.2, z), toward, 0.45, 0.35, 0.4, 0.04)
			it.box(Vector3(9.9, 0.95, z - 0.45), Vector3(10.7, 1.06, z + 0.45), Mason.WOOD)
			it.box(Vector3(9.75, 0.4, z + 0.56), Vector3(10.7, 1.65, z + 0.66), Mason.WOOD, 0.9)
			it.niche(Vector3(10.66, 1.7, z), toward, 0.46, 1.5, 0.75, 0.05)
			it.niche(Vector3(9.72, 4.1, z), toward, 0.54, 0.1, 1.15, 0.07)
			it.niche(Vector3(9.78, 4.1, z), toward, 0.34, 0.1, 0.6, 0.04)
			it.box(Vector3(9.8, 4.2, z - 0.56), Vector3(10.8, 4.5, z + 0.56), Mason.WOOD, 0.4)
			it.spire(Vector3(9.8, 0, z + 0.61), 0.09, 3.7, 4.9, 5.9)
			it.spire(Vector3(10.1, 0, z), 0.20, 4.9, 5.5, 7.6)
	it.both()
	return it.mesh()
