extends Object
## Reims, 1211 to about 1300. Measures in metres, see NOTES.md.

const Mason := preload("res://themes/cathedrals/mason.gd")
const Yard := preload("res://themes/cathedrals/yard.gd")
const NAME := "reims"
const BAY := 7.2                        ## From pier to pier.
const HALF := 6.8                       ## From the middle of the nave to its wall.
const SPRING := 29.3                    ## Where the ribs leave the wall.
const STILT := 31.2                     ## Where the arch over a window starts.
const CROWN := 38.2                     ## The top of the vault.
const AISLE := Vector2(14.2, 14.0)      ## Where the outer wall is, and how high its picture reaches.
const EYE := 2.6
const LONG := 64.0                      ## How far away the end is at rest, and while somebody sings.
const NEAR := 44.0
const BAYS := 10                        ## What it takes to reach that far.
const GATE := false                     ## Nothing stands before the end wall.
const DEEP := 0.0
const GLASS := Vector2(18.3, 19.0)      ## The picture of the high wall: from where, and how tall.
const BEAM := Vector2(24.4, 36.0)       ## The foot and the head of a high window.
const AXIS := 11.75                     ## The rose in the doorway: its middle, its size.
const RADIUS := 3.62
const GREAT := Vector2(31.6, 5.95)      ## The great rose.
const HUB := Vector2(0.215, 0.128)
const LOWER := "small"                  ## The pictures of its two roses.
const UPPER := "great"
const BLOOM := Vector2(0, 0)            ## No rose here opens ring by ring.
const SIX := false                      ## The vault has four parts.
const FOOT := 0.0                       ## Where the pictures of the aisle and of the end wall begin.
const SILL := 0.0
const LEDGE := 0.0                      ## The candles stand on iron.
const FIRE := Vector4(1.8, 2.3, 1.3, 4.9)
const PIX := Vector2(640, 768)          ## How large the pictures of the roses are.
const WEST := Vector2(6.8, 38.6)        ## The end wall: half its width, its height.
const STOREY := Vector2(18.0, 25.5)     ## Its gallery of kings.
const STEEP := Vector3(-0.3432, 0.9152, -0.2112)
const LEVEL := Vector3(-0.6860, 0.6723, -0.2784)
const STEP := [TAU / 8, TAU / 8, TAU / 12, TAU / 8]   ## After such a turn each part of the roses falls back into place.

static func bay(fine: bool) -> ArrayMesh:
	var it := Mason.new()
	# A round pier with four shafts, and one deep band of leaves around all five.
	var plan := Mason.cluster(0.74, [[0.78, 0.0, 0.27], [0.78, PI / 2, 0.27], [0.78, PI, 0.27], [0.78, -PI / 2, 0.27]], 48 if fine else 28)
	var at := Vector3(7.55, 0, 0)
	it.post(at, plan, [[0.0, 0.46], [0.5, 0.46], [0.58, 0.32], [0.95, 0.32], [1.05, 0.12], [1.2, 0.20], [1.36, 0.0], [11.85, 0.0], [11.9, 0.08], [12.02, 0.0]] if fine else [[0.0, 0.46], [0.95, 0.32], [1.36, 0.0], [12.02, 0.0]])
	it.post(at, plan, [[12.02, 0.02], [12.35, 0.12], [12.5, 0.08], [12.85, 0.26], [12.95, 0.22]] if fine else [[12.02, 0.02], [12.95, 0.25]], Mason.LEAF)
	it.post(at, plan, [[12.95, 0.32], [13.05, 0.38], [13.3, 0.38], [13.3, -0.5]])
	# Five thin shafts climb from there to the vault.
	var five := Mason.cluster(0.12, [[0.30, PI, 0.19], [0.36, PI * 0.71, 0.14], [0.36, -PI * 0.71, 0.14], [0.45, PI * 0.55, 0.11], [0.45, -PI * 0.55, 0.11], [0.15, 0.0, 0.3]], 36 if fine else 18)
	var foot := Vector3(6.98, 0, 0)
	it.post(foot, five, [[13.3, 0.10], [13.5, 0.10], [13.6, 0.0], [18.2, 0.0], [18.26, 0.09], [18.44, 0.09], [18.5, 0.0], [23.75, 0.0], [23.8, 0.09], [23.96, 0.09], [24.02, 0.0], [28.4, 0.0]] if fine else [[13.3, 0.05], [28.4, 0.0]])
	it.post(foot, five, [[28.4, 0.0], [28.8, 0.10], [29.05, 0.20]], Mason.LEAF)
	it.post(foot, five, [[29.05, 0.24], [29.3, 0.24]])
	Yard.arcade(it, _me(), 13.3, 2.62, 3.95, fine)
	Yard.course(it, _me(), 18.4)
	Yard.course(it, _me(), 23.85, 0.17)
	if fine:
		# The passage: four arches on columns that stand free of the wall behind them.
		for k in 5:
			var z := BAY / 2 + (k - 2) * 1.56
			it.post(Vector3(HALF - 0.12, 0, z), Mason.ring(0.10, 8), [[18.6, 0.08], [18.8, 0.08], [18.86, 0.0], [21.25, 0.0], [21.3, 0.04]])
			it.post(Vector3(HALF - 0.12, 0, z), Mason.ring(0.10, 8), [[21.3, 0.02], [21.6, 0.11]], Mason.LEAF)
		for k in 4:
			it.sweep(Mason.bow(Vector3(HALF - 0.12, 21.6, BAY / 2 + (k - 1.5) * 1.56), Vector3.BACK, 0.72, 1.15, 5), Vector3.RIGHT, Mason.rib(0.10, 0.15, true))
	Yard.side_aisle(it, _me(), 10.0, 17.0)
	Yard.vault(it, _me(), fine)
	Yard.candles(it, _me())
	it.both()
	Yard.boss(it, _me())
	return it.mesh()

static func _me() -> GDScript:
	return load("res://themes/cathedrals/houses/reims.gd")
