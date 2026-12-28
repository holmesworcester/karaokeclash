extends RefCounted
## The furniture and the people, built once from boxes and beans.

const ROWS := [5.8, 8.6, 12.2]   ## How far from the eye each row of desks stands,
const FEW := [5.8, 8.8]           ## and in a window that is not as tall as the screen.
const AISLE := 1.15
const DESK := 1.5
enum { BODY, HEAD, ARM, LEG, CHAIR }
const FACE := 5

static var _kept := {}
var tool := SurfaceTool.new()

## Every window has the same people, so each mesh is built once.
static func kept(name_: String, args := []) -> ArrayMesh:
	var key := [name_, args]
	if not _kept.has(key):
		_kept[key] = new().callv(name_, args)
	return _kept[key]

func begin() -> void:
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)

## Neighbors share their corners, which saves the chip most of its work.
func done() -> ArrayMesh:
	tool.index()
	return tool.commit()

func quad(a: Vector3, b: Vector3, c: Vector3, d: Vector3, uvs := [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]) -> void:
	var corners := [a, b, c, d]
	for k in [0, 1, 2, 0, 2, 3]:
		tool.set_uv(uvs[k])
		tool.add_vertex(corners[k])

## The floor goes down toward the wall, so that no head hides what is written there.
static func floor_y(z: float) -> float:
	return -0.045 * maxf(0, -z - 5.8)

## The rows bend a little around the screen.
static func row_z(away: float, x: float) -> float:
	return -away - 0.018 * pow(maxf(0, absf(x) - AISLE), 2)

## How many desks it takes to fill one side of a row, in a window so many heights wide.
static func desks_in(away: float, wide: float) -> int:
	return ceili((away * 0.65 * wide / 2 + 0.5 - AISLE) / DESK)

## Two banks of desks in each row, with the way to the wall between them.
func desks(wide: float, rows: Array) -> ArrayMesh:
	begin()
	# Each part of the profile: from (height, toward us) to (height, toward us).
	var profile := [[-0.5, 0.50, 0.72, 0.55], [0.74, 0.55, 0.78, 0.05], [0.78, 0.05, 1.27, -0.27], [1.27, -0.27, 1.30, -0.62]]
	for row in rows.size():
		var down := floor_y(-rows[row])
		for side in [-1, 1]:
			for n in desks_in(rows[row], wide):
				var from: float = n * DESK
				for part in profile.size():
					var it: Array = profile[part]
					tool.set_color(Color(part / 8.0, row / 8.0, n / 32.0))
					var points := []
					for corner in [[0, 0], [DESK, 0], [DESK, 2], [0, 2]]:
						var x: float = side * (AISLE + from + corner[0])
						points.append(Vector3(x, down + it[corner[1]], row_z(rows[row], x) + it[corner[1] + 1]))
					quad(points[0], points[1], points[2], points[3], [Vector2(from, 0), Vector2(from + DESK, 0), Vector2(from + DESK, 1), Vector2(from, 1)])
				# Both ends, because desks do not always stand level with each other.
				tool.set_color(Color(0.5, row / 8.0, n / 32.0))
				for end in [0.0, DESK]:
					var x: float = side * (AISLE + from + end)
					var z := row_z(rows[row], x)
					for strip in [[-0.5, 0.50, 0.76, 0.50], [0.76, 0.05, 1.28, -0.27]]:
						quad(Vector3(x, down + strip[0], z + strip[1]), Vector3(x, down + strip[0], z - 0.62), Vector3(x, down + strip[2], z - 0.62), Vector3(x, down + strip[2], z + strip[3]), [Vector2(0, strip[0]), Vector2(1, strip[0]), Vector2(1, strip[2]), Vector2(0, strip[2])])
	return done()

## A smooth skin over rings, from the top one down: [middle, half width, half depth, how light].
func skin(limb: int, rings: Array, who := 0, sides := 14, square := 2.0) -> void:
	var point := func(a: int, b: int) -> void:
		var ring: Array = rings[b]
		var way := Vector2.from_angle(TAU * (a % sides) / sides)
		tool.set_color(Color(limb / 16.0, ring[3], who / 8.0))
		tool.add_vertex(ring[0] + Vector3(signf(way.x) * pow(absf(way.x), 2 / square) * ring[1], 0, signf(way.y) * pow(absf(way.y), 2 / square) * ring[2]))
	for b in rings.size() - 1:
		for a in sides:
			for k in [[0, 0], [1, 1], [1, 0], [0, 0], [0, 1], [1, 1]]:
				point.call(a + k[0], b + k[1])

func ball(limb: int, light: float, at_: Vector3, size: Vector3, who := 0, sides := 14) -> void:
	var rings := []
	for k in 10:
		var up := PI * k / 9.0
		rings.append([at_ + Vector3(0, cos(up) * size.y, 0), sin(up) * size.x, sin(up) * size.z, light])
	skin(limb, rings, who, sides)

## A round bar through points that lie in one plane, for the band of a headset and for fingers.
func bar(limb: int, light: float, points: Array, r: float) -> void:
	var rings := []
	for k in points.size():
		var along: Vector3 = (points[mini(k + 1, points.size() - 1)] - points[maxi(k - 1, 0)]).normalized()
		var side := along.cross(Vector3.BACK).normalized()
		var ring := []
		for a in 6:
			ring.append(points[k] + (side * cos(TAU * a / 6) + Vector3.BACK * sin(TAU * a / 6)) * r)
		rings.append(ring)
	var tip: Vector3 = points[-1] + (points[-1] - points[-2]).normalized() * r * 0.8
	rings.append([tip, tip, tip, tip, tip, tip])
	tool.set_color(Color(limb / 16.0, light, 0))
	for k in rings.size() - 1:
		for a in 6:
			for c in [[0, 0], [1, 1], [0, 1], [0, 0], [1, 0], [1, 1]]:
				tool.add_vertex(rings[k + c[0]][(a + c[1]) % 6])

## Somebody seen from behind, arms down. `who` marks what only some of them have.
func _person(vest: float, sleeve: float) -> void:
	var trunk := []
	for ring in [[1.300, 0.050, 0.052, 0], [1.278, 0.066, 0.062, 0], [1.258, 0.100, 0.074, 0], [1.232, 0.146, 0.092, 0], [1.195, 0.180, 0.106, 0], [1.130, 0.190, 0.122, 0], [1.040, 0.184, 0.126, 0],
			[0.930, 0.166, 0.118, 0], [0.820, 0.156, 0.112, 0], [0.700, 0.166, 0.118, 0], [0.560, 0.180, 0.126, 0]]:
		trunk.append([Vector3(0, ring[0], 0), ring[1], ring[2], vest])
	skin(BODY, trunk, 0, 20, 2.3)
	skin(BODY, [[Vector3(0, 1.335, 0.004), 0.057, 0.060, 0.62], [Vector3(0, 1.310, 0.002), 0.067, 0.068, 0.62], [Vector3(0, 1.283, 0), 0.072, 0.070, 0.62]])
	skin(HEAD, [[Vector3(0, 1.43, 0), 0.050, 0.054, 0.26], [Vector3(0, 1.27, 0), 0.052, 0.054, 0.26]])
	ball(HEAD, 0.27, Vector3(0, 1.470, -0.014), Vector3(0.076, 0.112, 0.094), FACE, 18)
	ball(HEAD, 0.30, Vector3(0, 1.456, -0.112), Vector3(0.017, 0.022, 0.022), FACE, 10)
	# Hair: short on everybody, then a bun, a bob or a cloud.
	ball(HEAD, 0.05, Vector3(0, 1.502, 0.006), Vector3(0.085, 0.092, 0.095), 0, 18)
	ball(HEAD, 0.05, Vector3(0, 1.440, 0.026), Vector3(0.073, 0.072, 0.068), 0, 18)
	ball(HEAD, 0.05, Vector3(0, 1.600, 0.050), Vector3(0.042, 0.040, 0.042), 1)
	skin(HEAD, [[Vector3(0, 1.600, 0.004), 0.004, 0.004, 0.05], [Vector3(0, 1.590, 0.006), 0.052, 0.056, 0.05], [Vector3(0, 1.550, 0.012), 0.088, 0.090, 0.05], [Vector3(0, 1.480, 0.020), 0.103, 0.092, 0.05],
		[Vector3(0, 1.390, 0.026), 0.110, 0.084, 0.06], [Vector3(0, 1.325, 0.030), 0.106, 0.074, 0.07], [Vector3(0, 1.312, 0.030), 0.060, 0.040, 0.05]], 2, 18)
	ball(HEAD, 0.05, Vector3(0, 1.540, 0.040), Vector3(0.138, 0.118, 0.112), 3, 20)
	var band := []
	for k in 15:
		var a := PI * k / 14.0
		band.append(Vector3(cos(a) * 0.096, 1.480 + sin(a) * 0.126, 0))
	bar(HEAD, 0.50, band, 0.0075)
	for s in [-1, 1]:
		ball(HEAD, 0.44, Vector3(s * 0.092, 1.474, 0), Vector3(0.017, 0.035, 0.031), 0, 12)
		_arm(s * 0.186, sleeve)

## A sleeve rolled up below the elbow, and what comes out of it.
func _arm(x: float, sleeve: float) -> void:
	var rings := []
	for ring in [[-0.066, 0.004, sleeve], [-0.056, 0.034, sleeve], [-0.030, 0.058, sleeve], [0.010, 0.068, sleeve], [0.070, 0.066, sleeve], [0.150, 0.057, sleeve], [0.230, 0.051, sleeve], [0.265, 0.050, sleeve], [0.290, 0.050, sleeve], [0.315, 0.050, sleeve],
			[0.350, 0.051, sleeve], [0.352, 0.056, 0.62], [0.382, 0.056, 0.62], [0.384, 0.040, 0.24], [0.440, 0.036, 0.26], [0.500, 0.029, 0.27], [0.540, 0.025, 0.27]]:
		rings.append([Vector3(x, 1.185 - ring[0], 0), ring[1], ring[1], ring[2]])
	skin(ARM, rings, 0, 14)
	var palm := []
	for ring in [[0.530, 0.024, 0.022], [0.560, 0.034, 0.019], [0.595, 0.042, 0.017], [0.622, 0.040, 0.014], [0.632, 0.030, 0.006]]:
		palm.append([Vector3(x, 1.185 - ring[0], 0), ring[1], ring[2], 0.30])
	skin(ARM, palm, 0, 12)
	var home := Vector3(x, 1.185 - 0.615, 0)
	for k in 4:
		var out := Vector3((k - 1.5) * 0.30, -1, 0).normalized()
		bar(ARM, 0.32, [home + Vector3((k - 1.5) * 0.0215, 0, 0), home + Vector3((k - 1.5) * 0.0215, 0, 0) + out * [0.062, 0.078, 0.078, 0.064][k]], 0.0092)
	var inward := -signf(x)
	bar(ARM, 0.32, [home + Vector3(inward * 0.026, 0.045, 0), home + Vector3(inward * 0.058, 0.012, 0), home + Vector3(inward * 0.068, -0.016, 0)], 0.0105)

func operator() -> ArrayMesh:
	begin()
	_person(0.30, 0.34)
	var back := []
	for ring in [[1.075, 0.120, 0.008], [1.070, 0.170, 0.020], [1.045, 0.196, 0.028], [0.900, 0.204, 0.032], [0.700, 0.196, 0.032], [0.620, 0.180, 0.026], [0.612, 0.120, 0.008]]:
		back.append([Vector3(0, ring[0], 0.185 + 0.10 * absf(ring[0] - 0.85)), ring[1], ring[2], 0.13])
	skin(CHAIR, back, 0, 20, 4.0)
	skin(CHAIR, [[Vector3(0, 0.52, 0.02), 0.22, 0.22, 0.10], [Vector3(0, 0.44, 0.02), 0.22, 0.22, 0.10], [Vector3(0, 0.43, 0.02), 0.03, 0.03, 0.10], [Vector3(0, 0.0, 0.02), 0.03, 0.03, 0.10]], 0, 14, 3.0)
	tool.generate_normals()
	return done()

## The chief stands, in a dark waistcoat and white sleeves that everybody can follow.
func chief() -> ArrayMesh:
	begin()
	_person(0.10, 0.62)
	for s in [-1, 1]:
		skin(LEG, [[Vector3(s * 0.085, 0.72, 0), 0.090, 0.105, 0.08], [Vector3(s * 0.090, 0.45, 0), 0.075, 0.080, 0.08], [Vector3(s * 0.095, 0.05, 0), 0.060, 0.070, 0.08], [Vector3(s * 0.095, 0.0, 0), 0.06, 0.09, 0.05]])
	skin(ARM, [[Vector3(0.186, 0.655, -0.030), 0.036, 0.036, 0.85], [Vector3(0.186, 0.560, -0.030), 0.034, 0.034, 0.85], [Vector3(0.186, 0.558, -0.030), 0.004, 0.004, 0.85]], 4, 12)
	tool.generate_normals()
	return done()

## The lamps and keys stand in a line on the ledge. COLOR says which one, UV2 where its middle is.
func lamps(font: Font) -> ArrayMesh:
	begin()
	for n in 6:
		var home := lamp(n)
		var r := 0.066 if n < 4 else 0.050
		tool.set_color(Color(n / 16.0, 0, 0))
		tool.set_uv2(home)
		quad(at(home, -r, -r), at(home, r, -r), at(home, r, r), at(home, -r, r))
		if n >= 4:
			continue
		var letter := TextMesh.new()
		letter.font = font
		letter.font_size = 64
		letter.pixel_size = 0.001
		letter.depth = 0
		letter.text = str(4 - n)
		var arrays := letter.get_mesh_arrays()
		tool.set_color(Color(n / 16.0, 1, 0))
		tool.set_uv2(home)
		tool.set_uv(Vector2.ZERO)
		for k in arrays[Mesh.ARRAY_INDEX]:
			var v: Vector3 = arrays[Mesh.ARRAY_VERTEX][k]
			tool.add_vertex(Vector3(home.x + v.x * 1.15, home.y - v.y * 1.15, 0))
	return done()

static func lamp(n: int) -> Vector2:
	return Vector2([-0.177, -0.059, 0.059, 0.177, -0.285, 0.285][n], 0.690)

static func at(home: Vector2, x: float, y: float) -> Vector3:
	return Vector3(home.x + x, home.y + y, 0)

## One path: a long ribbon, and the triangle at its head.
func path() -> ArrayMesh:
	begin()
	tool.set_uv2(Vector2(0, 0))
	for k in 48:
		var a := k / 48.0
		var b := (k + 1) / 48.0
		quad(Vector3(a, -1, 0), Vector3(b, -1, 0), Vector3(b, 1, 0), Vector3(a, 1, 0), [Vector2(a, -1), Vector2(b, -1), Vector2(b, 1), Vector2(a, 1)])
	tool.set_uv2(Vector2(1, 0))
	for v in [Vector3(-0.62, -0.75, 0), Vector3(0.62, -0.75, 0), Vector3(0, 0.95, 0)]:
		tool.add_vertex(v)
	return done()

func sheet(x0: float, y0: float, x1: float, y1: float) -> ArrayMesh:
	begin()
	quad(Vector3(x0, y0, 0), Vector3(x1, y0, 0), Vector3(x1, y1, 0), Vector3(x0, y1, 0))
	return done()

func ground(half: float) -> ArrayMesh:
	begin()
	quad(Vector3(-half, 0, -5.8), Vector3(half, 0, -5.8), Vector3(half, floor_y(-18), -18), Vector3(-half, floor_y(-18), -18))
	return done()

## A triangle that has left the map, and the line behind it.
func dart() -> ArrayMesh:
	begin()
	tool.set_uv(Vector2.ZERO)
	tool.set_uv2(Vector2(0, 0))
	for v in [Vector3(-0.45, -0.55, 0), Vector3(0.45, -0.55, 0), Vector3(0, 0.75, 0)]:
		tool.add_vertex(v)
	tool.set_uv2(Vector2(1, 0))
	for k in 12:
		quad(Vector3(-1, k / 12.0, 0), Vector3(1, k / 12.0, 0), Vector3(1, (k + 1) / 12.0, 0), Vector3(-1, (k + 1) / 12.0, 0))
	return done()
