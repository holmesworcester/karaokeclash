extends Object
## Amiens, 1220 to about 1300: the tallest of them, seen from as high as its capitals, with the north rose. Measures in
## metres, see NOTES.md.

const Mason := preload("res://themes/cathedrals/mason.gd")
const Yard := preload("res://themes/cathedrals/yard.gd")
const NAME := "amiens"
const BAY := 7.4
const HALF := 6.7
const SPRING := 31.8
const STILT := 34.0
const CROWN := 42.3
const AISLE := Vector2(15.0, 17.5)
const EYE := 14.6                       ## As from an organ loft, so that the rose stands clear of the words.
const LONG := 78.0
const NEAR := 54.0
const BAYS := 12
const GATE := false
const DEEP := 0.0
const GLASS := Vector2(20.5, 21.0)
const BEAM := Vector2(28.2, 40.4)
const AXIS := 32.4                      ## The rose: its middle and its size, both as the lower and as the great one.
const RADIUS := 5.2
const GREAT := Vector2(32.4, 5.2)
const HUB := Vector2(0, 0.415)          ## The star turns against the rest.
const LOWER := "great"
const UPPER := "great"
const BLOOM := Vector2(0.415, 0.76)
const SIX := false
const FOOT := 7.0
const SILL := 9.0
const LEDGE := 14.1
const FIRE := Vector4(0.6, 14.9, 0.9, 16.2)
const PIX := Vector2(768, 768)
const WEST := Vector2(6.4, 42.3)
const STOREY := Vector2(16.6, 27.0)     ## The two rows of lights under the rose.
const STEEP := Vector3(-0.3432, 0.9152, -0.2112)
const LEVEL := Vector3(-0.6860, 0.6723, -0.2784)
const STEP := [TAU / 15, TAU / 15, TAU / 15, TAU / 5]

static func _me() -> GDScript:
	return load("res://themes/cathedrals/houses/amiens.gd")

static func tapers() -> Array[Vector3]:
	var all: Array[Vector3] = []
	for k in 9:
		var a := (k - 4) * 0.30
		all.append(Vector3(7.6 - 1.27 * cos(a), LEDGE + 0.42 - 0.13 * fposmod(k * 0.62, 1.0), 1.27 * sin(a)))
	return all

static func bay(fine: bool) -> ArrayMesh:
	var it := Mason.new()
	it.eye = EYE
	# A round pier with four shafts. The one towards the nave climbs on to the vault with two more beside it.
	var plan := Mason.cluster(0.80, [[0.84, 0.0, 0.27], [0.84, PI / 2, 0.27], [0.84, PI, 0.27], [0.84, -PI / 2, 0.27]], 48 if fine else 28)
	var at := Vector3(7.6, 0, 0)
	it.post(at, plan, [[6.0, 0.0], [12.6, 0.0], [12.66, 0.08], [12.78, 0.0]])
	it.post(at, plan, [[12.78, 0.02], [13.1, 0.10], [13.3, 0.08], [13.65, 0.24], [13.75, 0.20]] if fine else [[12.78, 0.02], [13.75, 0.22]], Mason.LEAF)
	it.post(at, plan, [[13.75, 0.28], [13.85, 0.34], [14.1, 0.34], [14.1, -0.5]])
	var trio := Mason.cluster(0.14, [[0.32, PI, 0.20], [0.40, PI * 0.66, 0.13], [0.40, -PI * 0.66, 0.13], [0.15, 0.0, 0.3]], 32 if fine else 16)
	var foot := Vector3(6.95, 0, 0)
	it.post(foot, trio, [[14.1, 0.12], [14.35, 0.12], [14.45, 0.0], [20.75, 0.0], [20.85, 0.10], [21.35, 0.10], [21.45, 0.0], [27.2, 0.0], [27.25, 0.09], [27.42, 0.09], [27.5, 0.0], [30.9, 0.0]] if fine else [[14.1, 0.05], [30.9, 0.0]])
	it.post(foot, trio, [[30.9, 0.0], [31.3, 0.10], [31.55, 0.20]], Mason.LEAF)
	it.post(foot, trio, [[31.55, 0.24], [31.8, 0.24]])
	Yard.arcade(it, _me(), 14.1, 2.55, 3.95, fine)
	# The band of leaves under the gallery runs the whole length of the church.
	it.sweep(PackedVector3Array([Vector3(HALF, 21.05, 0), Vector3(HALF, 21.05, BAY)]), Vector3.RIGHT, PackedVector2Array([Vector2(-0.38, -0.10), Vector2(-0.10, -0.15), Vector2(0.14, -0.21), Vector2(0.34, -0.30)]), Mason.LEAF)
	Yard.course(it, _me(), 21.47, 0.22)
	Yard.course(it, _me(), 27.35, 0.15)
	if fine:
		# The gallery: in each half of a bay three arches on thin columns, and one arch over all three.
		for side in [-1, 1]:
			var z: float = BAY / 2 + side * 1.70
			for k in 4:
				it.post(Vector3(HALF - 0.09, 0, z + (k - 1.5) * 0.96), Mason.ring(0.09, 8), [[21.6, 0.07], [21.8, 0.0], [23.55, 0.0], [23.6, 0.04]])
				it.post(Vector3(HALF - 0.09, 0, z + (k - 1.5) * 0.96), Mason.ring(0.09, 8), [[23.6, 0.01], [23.9, 0.10]], Mason.LEAF)
			for k in 3:
				it.sweep(Mason.bow(Vector3(HALF - 0.09, 23.95, z + (k - 1) * 0.96), Vector3.BACK, 0.43, 0.72, 4), Vector3.RIGHT, Mason.rib(0.08, 0.14, true))
			it.sweep(Mason.bow(Vector3(HALF - 0.06, 23.95, z), Vector3.BACK, 1.50, 2.75, 7), Vector3.RIGHT, Mason.rib(0.13, 0.20, true))
	Yard.side_aisle(it, _me(), 13.5, 19.4)
	Yard.vault(it, _me(), fine)
	Yard.candles(it, _me())
	it.both()
	Yard.boss(it, _me())
	return it.mesh()
