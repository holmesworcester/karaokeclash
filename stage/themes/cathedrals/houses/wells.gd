extends Object
## Wells: the nave, begun about 1180 and dedicated in 1239, the scissor arches of 1338, and the Golden Window of about
## 1340 to 1345 behind them. Measures in metres, see NOTES.md.

const Mason := preload("res://themes/cathedrals/mason.gd")
const Yard := preload("res://themes/cathedrals/yard.gd")
const NAME := "wells"
const BAY := 4.9
const HALF := 5.0
const SPRING := 14.6
const STILT := 16.2
const CROWN := 20.4
const AISLE := Vector2(9.8, 9.0)
const EYE := 2.6
const LONG := 38.0
const NEAR := 25.0
const BAYS := 12
const GATE := true                      ## The scissor arch, with the choir behind it.
const DEEP := 13.0
const GLASS := Vector2(9.2, 10.6)
const BEAM := Vector2(15.1, 18.6)
const AXIS := 9.6                       ## The middle of the Golden Window. It has no rose, so nothing in it turns.
const RADIUS := 3.0
const GREAT := Vector2(13.4, 1.6)
const HUB := Vector2(0, 0)
const LOWER := "small"                  ## The pictures of its two roses.
const UPPER := "small"
const BLOOM := Vector2(0, 0)            ## No rose here opens ring by ring.
const SIX := false                      ## The vault has four parts.
const FOOT := 0.0                       ## Where the pictures of the aisle and of the end wall begin.
const SILL := 0.0
const LEDGE := 0.0                      ## The candles stand on iron.
const FIRE := Vector4(1.8, 2.3, 1.3, 4.9)
const PIX := Vector2(320, 320)
const WEST := Vector2(5.0, 20.4)
const STOREY := Vector2(7.2, 12.2)
const STEEP := Vector3(-0.4650, 0.8580, -0.2180)
const LEVEL := Vector3(-0.6860, 0.6723, -0.2784)
const STEP := [TAU / 6, TAU / 6, TAU / 6, TAU / 6]

static func _me() -> GDScript:
	return load("res://themes/cathedrals/houses/wells.gd")

## A pier's outline: every shaft has a few points, with a deep groove before the next one.
static func _shafts(shafts: Array, core: float, turns: Array) -> PackedVector2Array:
	var plan := PackedVector2Array()
	for k in shafts.size():
		var it: Array = shafts[k]
		var after: Array = shafts[(k + 1) % shafts.size()]
		var way := Vector2.from_angle(it[1])
		for turn in turns:
			plan.append(way * it[0] + Vector2.from_angle(it[1] + turn) * it[2])
		plan.append(Vector2.from_angle(lerp_angle(it[1], after[1], 0.5)) * core)
	return plan

static func bay(fine: bool) -> ArrayMesh:
	var it := Mason.new()
	# Twenty-four shafts stand around each pier, in threes, under capitals of stiff leaves.
	var shafts := []
	for k in 8:
		for j in [-1, 0, 1]:
			shafts.append([0.86 if k % 2 == 0 else 0.80, TAU * k / 8 + j * 0.25, 0.115])
	var plan := _shafts(shafts, 0.70, [-1.45, -0.7, 0.0, 0.7, 1.45] if fine else [-1.2, 0.0, 1.2])
	var at := Vector3(6.0, 0, 0)
	it.post(at, plan, [[0.0, 0.30], [0.35, 0.30], [0.42, 0.18], [0.6, 0.18], [0.7, 0.05], [0.8, 0.0], [4.55, 0.0], [4.6, 0.05], [4.68, 0.0]] if fine else [[0.0, 0.3], [0.8, 0.0], [4.68, 0.0]])
	it.post(at, plan, [[4.68, 0.0], [4.95, 0.10], [5.05, 0.07], [5.25, 0.22]] if fine else [[4.68, 0.0], [5.25, 0.22]], Mason.LEAF)
	it.post(at, plan, [[5.25, 0.26], [5.32, 0.30], [5.5, 0.30], [5.5, -0.5]])
	Yard.arcade(it, _me(), 5.5, 1.42, 2.75, fine, 4, 0.20)
	Yard.course(it, _me(), 9.25, 0.13)
	Yard.course(it, _me(), 13.35, 0.13)
	# The gallery runs on from end to end without a break: one narrow arch like the other, three to a bay, whose
	# mouldings go down to the floor of it.
	if fine:
		for k in 3:
			var z := BAY / 2 + (k - 1) * BAY / 3
			var path := Mason.bow(Vector3(HALF - 0.03, 11.45, z), Vector3.BACK, 0.70, 1.15, 6)
			path.insert(0, Vector3(HALF - 0.03, 9.4, z - 0.70))
			path.append(Vector3(HALF - 0.03, 9.4, z + 0.70))
			it.sweep(path, Vector3.RIGHT, Mason.rib(0.10, 0.10, true))
	# The shafts of the vault only start above it, on corbels.
	var trio := Mason.cluster(0.10, [[0.16, PI, 0.13], [0.20, PI * 0.55, 0.11], [0.20, -PI * 0.55, 0.11]], 24 if fine else 12)
	var foot := Vector3(4.96, 0, 0)
	it.post(foot, trio, [[12.0, -0.12], [12.2, 0.03], [12.45, 0.09]], Mason.LEAF)
	it.post(foot, trio, [[12.45, 0.03], [12.5, 0.0], [13.95, 0.0]])
	it.post(foot, trio, [[13.95, 0.0], [14.15, 0.08], [14.4, 0.17]], Mason.LEAF)
	it.post(foot, trio, [[14.4, 0.20], [14.6, 0.20]])
	Yard.side_aisle(it, _me(), 5.4, 8.7)
	Yard.vault(it, _me(), fine)
	Yard.candles(it, _me())
	it.both()
	Yard.boss(it, _me())
	return it.mesh()

const SPAN := 4.35       ## Half the width of the scissor arch.
const LOW := 0.4         ## Where its lower arch springs.
const HIGH := 12.4       ## Where the arch that stands on its head begins.
const BAND := 1.0        ## How broad its mouldings are.
const EYES := Vector3(2.85, 7.75, 0.98)

static func _under(x: float) -> float:
	return LOW + Mason.rise(SPAN, 7.1, x)

static func _over(x: float) -> float:
	return HIGH - Mason.rise(SPAN, 3.4, x)

## A plain face towards the nave.
static func _face(it: Mason, side: float, a: float, b: float, high: Vector2, low: Vector2, z: float, shade: float) -> void:
	var p := [Vector3(side * a, high.x, z), Vector3(side * b, high.y, z), Vector3(side * a, low.x, z), Vector3(side * b, low.y, z)]
	if side < 0:
		p = [p[1], p[0], p[3], p[2]]
	it.quad(p[0], p[1], p[2], p[3], Color(shade, Mason.STONE, 0))

## One arch, a second one upside down on its point, and a round eye on each side of the crossing.
static func gate() -> ArrayMesh:
	var it := Mason.new()
	# From the opening outwards: a deep soffit, then three rolls with hollows between them, that stand before the wall.
	var band := PackedVector2Array([Vector2(0, 1.1), Vector2(0, 0.0), Vector2(0.03, -0.20), Vector2(0.14, -0.27), Vector2(0.25, -0.20), Vector2(0.31, -0.03), Vector2(0.38, -0.22), Vector2(0.50, -0.36), Vector2(0.62, -0.22), Vector2(0.69, -0.03), Vector2(0.75, -0.20), Vector2(0.86, -0.27), Vector2(0.97, -0.20), Vector2(BAND, 0.0)])
	var low := PackedVector3Array([Vector3(SPAN, 0, 0)])
	var high := PackedVector3Array()
	var top := PackedVector3Array()
	for k in 33:
		var x := SPAN * sin(PI / 2 * (1.0 - k / 16.0))
		low.append(Vector3(x, _under(absf(x)), 0))
		high.append(Vector3(-x, _over(absf(x)), -0.02))
		top.append(Vector3(x, HIGH + Mason.rise(SPAN, 5.0, absf(x)), 0))
	low.append(Vector3(-SPAN, 0, 0))
	for path in [low, high, top]:
		it.sweep(path, Vector3.BACK, band)
	# The wall between them, with the eyes left open.
	var steps := 40
	for side in [-1.0, 1.0]:
		for k in steps:
			var a := 6.6 * k / steps
			var b := 6.6 * (k + 1) / steps
			var rows := [[], []]
			for n in 2:
				var x := a if n == 0 else b
				var gap := sqrt(maxf(0, EYES.z * EYES.z - pow(x - EYES.x, 2)))
				var foot := _under(x) + 0.5 if x < SPAN else 0.0
				var over := _over(x) - 0.5 if x < SPAN else 21.5
				rows[n] = [foot, clampf(EYES.y - gap, foot, maxf(foot, over)), clampf(EYES.y + gap, foot, maxf(foot, over)), maxf(over, foot), HIGH + Mason.rise(SPAN, 5.0, x) + 0.5 if x < SPAN else 21.5]
			for j in [0, 2]:
				if rows[0][j + 1] > rows[0][j] or rows[1][j + 1] > rows[1][j]:
					_face(it, side, a, b, Vector2(rows[0][j + 1], rows[1][j + 1]), Vector2(rows[0][j], rows[1][j]), 0.02, 0.8)
			if a < SPAN:
				_face(it, side, a, b, Vector2(21.5, 21.5), Vector2(rows[0][4], rows[1][4]), 0.02, 0.8)
		var round_ := PackedVector3Array()
		for k in 29:
			round_.append(Vector3(side * EYES.x + cos(TAU * k / 28) * 0.66, EYES.y + sin(TAU * k / 28) * 0.66, 0))
		it.sweep(round_, Vector3.BACK, PackedVector2Array([Vector2(0, 1.1), Vector2(0, 0.0), Vector2(0.03, -0.14), Vector2(0.10, -0.20), Vector2(0.17, -0.12), Vector2(0.21, -0.02), Vector2(0.26, -0.14), Vector2(0.32, -0.18), Vector2(0.38, 0.03)]))
	# The choir screen, with a door in the middle.
	for side in [-1, 1]:
		it.box(Vector3(minf(side * 0.8, side * 4.4), 0, 0.3), Vector3(maxf(side * 0.8, side * 4.4), 3.5, 0.9), Mason.STONE, 0.7)
		for k in 4:
			it.niche(Vector3(side * (1.35 + 0.82 * k), 0.8, 0.26), Vector3.RIGHT, 0.32, 1.35, 0.5, 0.045, Mason.STONE)
			it.spire(Vector3(side * (0.95 + 0.82 * k), 0, 0.2), 0.06, 0.5, 3.4, 4.1, Mason.STONE)
	return it.mesh()
