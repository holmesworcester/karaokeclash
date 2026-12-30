extends Object
## Notre-Dame in Paris, 1163 to about 1260, seen from its gallery, with the north rose. Measures in metres, see NOTES.md.

const Mason := preload("res://themes/cathedrals/mason.gd")
const Yard := preload("res://themes/cathedrals/yard.gd")
const NAME := "paris"
const BAY := 5.7
const HALF := 6.2
const SPRING := 23.5
const STILT := 25.5
const CROWN := 33.0
const AISLE := Vector2(12.0, 17.2)
const EYE := 11.6                       ## Somebody stands in the gallery, so that the rose stands clear of the words.
const LONG := 66.0
const NEAR := 44.0
const BAYS := 13
const GATE := false
const DEEP := 0.0
const GLASS := Vector2(17.6, 14.4)
const BEAM := Vector2(19.8, 30.0)
const AXIS := 25.4
const RADIUS := 5.75
const GREAT := Vector2(25.4, 5.75)
const HUB := Vector2(0, 0.155)
const LOWER := "great"
const UPPER := "great"
const BLOOM := Vector2(0.50, 0.835)
const SIX := true                       ## The vault has six parts over every two bays.
const FOOT := 10.3
const SILL := 7.0
const LEDGE := 10.4
const FIRE := Vector4(0.7, 11.2, 1.0, 12.3)
const PIX := Vector2(768, 768)
const WEST := Vector2(6.2, 33.0)
const STOREY := Vector2(14.9, 19.4)     ## The eighteen lights under the rose.
const STEEP := Vector3(-0.3432, 0.9152, -0.2112)
const LEVEL := Vector3(-0.6860, 0.6723, -0.2784)
const STEP := [TAU / 16, TAU / 16, TAU / 16, TAU / 8]

static func _me() -> GDScript:
	return load("res://themes/cathedrals/houses/paris.gd")

static func tapers() -> Array[Vector3]:
	var all: Array[Vector3] = []
	for k in 9:
		all.append(Vector3(HALF - 0.10, LEDGE + 0.52 - 0.15 * fposmod(k * 0.62, 1.0), BAY * (k + 0.5) / 9))
	return all

static func bay(fine: bool) -> ArrayMesh:
	var it := Mason.new()
	it.eye = EYE
	var white := Color(0.9, Mason.STONE, 0)
	it.quad(Vector3(HALF, 10.3, 0), Vector3(HALF, 10.3, BAY), Vector3(HALF, 5, 0), Vector3(HALF, 5, BAY), white)
	it.quad(Vector3(HALF - 0.1, 10.3, 0), Vector3(HALF - 0.1, 10.3, BAY), Vector3(AISLE.x, 10.3, 0), Vector3(AISLE.x, 10.3, BAY), Color(0.6, Mason.STONE, 0))
	Yard.course(it, _me(), 10.25, 0.16)
	# Three thin shafts run from the capital of the column below up to the vault.
	var trio := Mason.cluster(0.12, [[0.26, PI, 0.15], [0.30, PI * 0.62, 0.13], [0.30, -PI * 0.62, 0.13], [0.12, 0.0, 0.25]], 28 if fine else 14)
	var foot := Vector3(6.32, 0, 0)
	it.post(foot, trio, [[5.0, 0.0], [22.7, 0.0], [22.74, 0.05], [22.8, 0.0]] if fine else [[5.0, 0.0], [22.8, 0.0]])
	it.post(foot, trio, [[22.8, 0.0], [23.05, 0.08], [23.25, 0.18]], Mason.LEAF)
	it.post(foot, trio, [[23.25, 0.22], [23.5, 0.22]])
	# The gallery opens to the nave: one round-shouldered arch, and in it three on two thin columns.
	Yard.arcade(it, _me(), 14.1, 2.10, 2.50, fine, 2, 0.17)
	var mid := BAY / 2
	for side in [-1, 1]:
		var a: float = mid + side * (BAY / 2)
		var b: float = mid + side * 2.16
		it.quad(Vector3(HALF + 0.04, 14.2, minf(a, b)), Vector3(HALF + 0.04, 14.2, maxf(a, b)), Vector3(HALF + 0.04, 10.3, minf(a, b)), Vector3(HALF + 0.04, 10.3, maxf(a, b)), white)
		it.post(Vector3(HALF + 0.12, 0, mid + side * 2.24), Mason.ring(0.13, 10), [[10.3, 0.09], [10.55, 0.09], [10.62, 0.0], [13.4, 0.0], [13.44, 0.04]])
		it.post(Vector3(HALF + 0.12, 0, mid + side * 2.24), Mason.ring(0.13, 10), [[13.44, 0.01], [13.9, 0.15]], Mason.LEAF)
		it.post(Vector3(HALF + 0.12, 0, mid + side * 2.24), Mason.ring(0.13, 10), [[13.9, 0.19], [14.1, 0.19]])
		for off in [0.71, 2.03]:
			var column := Vector3(HALF + 0.42, 0, mid + side * off)
			it.post(column, Mason.ring(0.11, 10), [[10.3, 0.09], [10.55, 0.09], [10.62, 0.0], [12.55, 0.0], [12.59, 0.04]])
			it.post(column, Mason.ring(0.11, 10), [[12.59, 0.01], [12.95, 0.13]], Mason.LEAF)
			it.post(column, Mason.ring(0.11, 10), [[12.95, 0.16], [13.1, 0.16]])
	for k in 3:
		it.sweep(Mason.bow(Vector3(HALF + 0.40, 13.1, mid + (k - 1) * 1.42), Vector3.BACK, 0.56, 0.95, 5 if fine else 3), Vector3.RIGHT, Mason.rib(0.10, 0.12, true))
	var low := func(z: float) -> float:
		var off := absf(z - mid - 1.42 * clampf(roundf((z - mid) / 1.42), -1, 1))
		return 13.1 + (Mason.rise(0.56, 0.95, off) if off < 0.56 else 0.0)
	var high := func(z: float) -> float: return 14.1 + Mason.rise(2.10, 2.50, minf(2.10, absf(z - mid)))
	var steps := 36 if fine else 18
	for k in steps:
		var a := mid - 2.10 + 4.20 * k / steps
		var b := mid - 2.10 + 4.20 * (k + 1) / steps
		it.quad(Vector3(HALF + 0.42, high.call(a), a), Vector3(HALF + 0.42, high.call(b), b), Vector3(HALF + 0.42, low.call(a), a), Vector3(HALF + 0.42, low.call(b), b), Color(0.8, Mason.STONE, 0))
	Yard.side_aisle(it, _me(), 13.6, 17.3)
	Yard.candles(it, _me())
	it.both()
	return it.mesh()
