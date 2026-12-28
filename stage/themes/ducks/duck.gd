extends RefCounted
## The body of a duck. One mesh serves every kind: its points only carry numbers, and a small picture says where each
## point lies on each kind of bird. Those shapes, and the plumage, come from photographs (see NOTES.md).

enum { SKIN, BILL, JAW, MOUTH, SHEET, WING, LEG, FOOT }
const KINDS := ["drake", "hen", "pekin", "mandarin", "lady", "chick", "yellow", "gawky", "cayuga"]
const FOLDER := "res://themes/ducks/birds/"
const OPEN := 0.70    ## On the skin of a bill, from the ridge down: where it opens.
# From far away to a singer: rings from tail to bill, points around, rows along the bill and across half of it.
const RINGS := [12, 24, 32, 96]
const SIDES := [8, 14, 18, 36]
const ACROSS := [0.0, 0.13, 0.237, 0.5, 0.763, 0.87, 1.0]   ## On the flat sheet, from above the back to below the belly.
const BEAK := [4, 6, 8, 24]
const LIPS := [3, 4, 6, 10]

static var _birds := []
static var _coat: Texture2DArray

var tool := SurfaceTool.new()
var size := 0
var spots := []   ## For each kind, its points and normals.

## What was measured on each photo, in the order of KINDS.
static func birds() -> Array:
	if _birds.is_empty():
		var book: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(FOLDER + "birds.json"))
		for kind in KINDS:
			_birds.append(book[kind])
	return _birds

## The plumage of all kinds, and last the open wings.
static func coat() -> Texture2DArray:
	if not _coat:
		var sheets: Array[Image] = []
		for kind in KINDS + ["wings"]:
			var sheet := Image.load_from_file(ProjectSettings.globalize_path(FOLDER + kind + ".webp"))
			sheet.convert(Image.FORMAT_RGBA8)
			sheet.generate_mipmaps()
			sheets.append(sheet)
		_coat = Texture2DArray.new()
		_coat.create_from_images(sheets)
	return _coat

## The mesh and the picture with its shapes. `fine` is 3 for a singer, 2 for a duckling at their feet, 1 for one that is
## near in the crowd and 0 for one far away. The `fringe` is only the flat sheet: feathers that stick out.
static func body(fine: int, fringe := false) -> Array:
	var it := new()
	it.tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	it.tool.set_custom_format(0, SurfaceTool.CUSTOM_RGBA_FLOAT)
	for bird in birds():
		it.spots.append([PackedVector3Array(), PackedVector3Array(), PackedFloat32Array()])
	if fringe or fine == 0:
		it._sheet(RINGS[fine])
	if not fringe:
		it._trunk(RINGS[fine], SIDES[fine])
		it._bill(BEAK[fine], LIPS[fine])
		it._limbs(fine)
	return [it.tool.commit(), it._shapes()]

func _shapes() -> ImageTexture:
	var wide: int = spots[0][0].size()
	var data := PackedFloat32Array()
	for spot in spots:
		for n in wide:
			var p: Vector3 = spot[0][n]
			data.append_array([p.x, p.y, p.z, spot[2][n]])
		for n in wide:
			var p: Vector3 = spot[1][n]
			data.append_array([p.x, p.y, p.z, 0.0])
	return ImageTexture.create_from_image(Image.create_from_data(wide, 2 * spots.size(), false, Image.FORMAT_RGBAF, data.to_byte_array()))

## Rings from the tail to the bill. Each lies between a place on the back and one on the belly.
func _trunk(rings: int, sides: int) -> void:
	var at := []
	for r in rings + 2:
		var row := []
		for k in sides + 1:
			row.append(Vector2(0.8 * minf(1.0, float(r) / rings), 1.0 - absf(1.0 - 2.0 * k / sides)))
		at.append(row)
	_lay(SKIN, 0, at, func(bird: Dictionary, r: int, k: int) -> Array:
		var row: Array = bird.skin[mini(r, rings) * 96 / rings]
		var a := TAU * k / sides
		var thin := 0.975 if r <= rings else 0.0   # The last ring closes the head behind the bill.
		var mid := Vector2(row[1] + row[3], row[2] + row[4]) / 2
		var half := Vector2(row[1] - row[3], row[2] - row[4]) / 2
		var p := mid + half * cos(a) * thin
		return [Vector3(p.x, p.y, row[5] * sin(a) * thin), row[6]])

## The bill is broad and flat, with a ridge above and a jaw below that opens.
func _bill(rows: int, lips: int) -> void:
	for part in [BILL, JAW, MOUTH]:
		for low in [false, true] if part == MOUTH else [part == JAW]:
			var at := []
			for r in rows + 1:
				var row := []
				for k in 2 * lips + 1:
					var out := absf(float(k) / lips - 1.0)
					row.append(Vector2(0.8 + 0.2 * r / rows, lerpf(1.0, OPEN, out) if low else OPEN * out))
				at.append(row)
			_lay(part, int(low), at, func(bird: Dictionary, r: int, k: int) -> Array:
				var row: Array = bird.beak[r * 24 / rows]
				var a := PI / 2 * (float(k) / lips - 1.0)
				var lip := Vector2(row[6], row[7])
				var edge := (Vector2(row[3], row[4] - 0.012) if low else Vector2(row[1], row[2])) - lip
				var p := lip + edge * (cos(a) if part != MOUTH else 0.15)
				return [Vector3(p.x, p.y, row[5] * (sin(a) if part != MOUTH else 0.94 * a / (PI / 2))), 1.0])

## The photo itself, cut out, as a thin sheet through the middle of the bird. A mandarin has two, for his sails.
func _sheet(rings: int) -> void:
	for side in [1, -1]:
		var at := []
		for r in rings + 1:
			at.append(ACROSS.map(func(v: float) -> Vector2: return Vector2(0.8 * r / rings, v)))
		_lay(SHEET, side, at, func(bird: Dictionary, r: int, k: int) -> Array:
			var row: Array = bird.skin[r * 96 / rings]
			var sail := smoothstep(0.03, 0.09, row[0]) * smoothstep(0.44, 0.36, row[0]) * 0.10 if bird.sail else 0.0
			if side < 0 and sail == 0.0:
				return [Vector3.ZERO, 0.0]
			var p: Vector2 = Vector2(row[1] + row[3], row[2] + row[4]) / 2 + Vector2(row[1] - row[3], row[2] - row[4]) / 2 * bird.reach * (1.0 - 2.0 * ACROSS[k])
			return [Vector3(p.x, p.y, side * sail * lerpf(1.5, 0.5, ACROSS[k])), row[6]])

func _limbs(fine: int) -> void:
	var pick := func(...of: Array) -> int: return of[fine]
	for side in [-1, 1]:
		_wing(side, pick.call(3, 6, 12, 30), pick.call(1, 3, 4, 9))
		_leg(side, pick.call(1, 2, 4, 8), pick.call(2, 4, 7, 12))
		_foot(side, pick.call(1, 2, 3, 8), pick.call(2, 4, 8, 24))

## Folded inside the body and, as a second shape, spread: an arm with feathers straight behind it, and a hand with
## feathers that fan out. The painter cuts the fingers.
func _wing(side: int, along: int, across: int) -> void:
	var folded := []
	var spread := []
	for n in along + 1:
		var u := float(n) / along
		var a := PackedVector3Array()
		var b := PackedVector3Array()
		for m in across + 1:
			var v := float(m) / across
			a.append(Vector3(0.28 - 0.85 * u, 0.12 - 0.10 * v, 0.10 * side))
			var hand := smoothstep(0.45, 1.0, u)
			var root := Vector2(lerpf(0.30, 0.45, smoothstep(0.0, 0.5, u)) - 0.16 * hand, 0.14 + 0.83 * minf(u, 0.5) * 2.0 + 0.44 * hand)
			var fan := 1.12 * hand - 0.08
			var long := lerpf(0.56, 0.62, minf(1.0, u * 2.0)) + 0.24 * smoothstep(0.5, 0.8, u) - 0.16 * smoothstep(0.85, 1.0, u)
			var tip := root + Vector2(-cos(fan), sin(fan)) * long * v
			b.append(Vector3(tip.x, 0.19 + 0.075 * sin(PI * sqrt(v)) * (1.0 - 0.6 * u) - 0.09 * v * u, tip.y * side))
		folded.append(a)
		spread.append(b)
	_grid(WING, side, folded, spread)

func _leg(side: int, along: int, sides: int) -> void:
	var grid := []
	for n in along + 1:
		var t := float(n) / along
		var ring := PackedVector3Array()
		var wide := lerpf(0.070, 0.027, smoothstep(0.0, 0.40, t)) + 0.012 * smoothstep(0.82, 1.0, t)
		for k in sides + 1:
			ring.append(Vector3(t, cos(TAU * k / sides) * wide * 1.15, sin(TAU * k / sides) * wide * 0.85))
		grid.append(ring)
	_grid(LEG, side, grid)

## Three toes with a web between them that dips at its edge.
func _foot(side: int, along: int, across: int) -> void:
	var grid := []
	for n in along + 1:
		var r := float(n) / along
		var ring := PackedVector3Array()
		for m in across + 1:
			var k := 2.0 * m / across - 1.0
			var toe := pow(absf(cos(PI * k)), 3.0)
			ring.append(Vector3(-0.05 + r * (0.37 - 0.04 * k * k - 0.09 * (1.0 - toe) * r), 0.008 + 0.022 * toe * (1.0 - 0.5 * r) + 0.02 * (1.0 - r), k * (0.020 + 0.140 * r)))
		grid.append(ring)
	_grid(FOOT, side, grid)

## Points whose place depends on the kind. `at` has their place on the coat, `find` gives a point and how much of it is neck.
func _lay(part: int, side: int, at: Array, find: Callable) -> void:
	var grid := []
	for r in at.size():
		var row := PackedVector3Array()
		for k in at[r].size():
			row.append(Vector3(size + r * at[r].size() + k, 0, 0))
		grid.append(row)
	var list := birds()
	for n in list.size():
		var points := []
		for r in at.size():
			var row := PackedVector3Array()
			for k in at[r].size():
				var it: Array = find.call(list[n], r, k)
				row.append(it[0])
				spots[n][2].append(it[1])
			points.append(row)
			spots[n][0].append_array(row)
		spots[n][1].append_array(_normals(part, side, points))
	_weave(part, side, grid, at)

func _grid(part: int, side: int, points: Array, other: Array = []) -> void:
	var normals := _normals(part, side, points)
	for spot in spots:   # They have shapes of their own, so the picture stays empty here.
		spot[0].resize(spot[0].size() + normals.size())
		spot[1].resize(spot[1].size() + normals.size())
		spot[2].resize(spot[2].size() + normals.size())
	_weave(part, side, points, [], normals, other)

## Which way the skin faces at each point, from its neighbors.
static func _normals(part: int, side: int, grid: Array) -> PackedVector3Array:
	var rows := grid.size()
	var wide: int = grid[0].size()
	var closed: bool = part in [SKIN, LEG]
	var result := PackedVector3Array()
	for r in rows:
		var core := Vector3.ZERO
		for p in grid[r]:
			core += p / wide
		for k in wide:
			var p: Vector3 = grid[r][k]
			var along: Vector3 = grid[mini(r + 1, rows - 1)][k] - grid[maxi(r - 1, 0)][k]
			var left: Vector3 = grid[r][(k - 1 + wide - 1) % (wide - 1) if closed else maxi(k - 1, 0)]
			var right: Vector3 = grid[r][(k + 1) % (wide - 1) if closed else mini(k + 1, wide - 1)]
			var n := along.cross(right - left)
			var outward := p - core if closed else Vector3(0, -1 if side else 1, 0)
			match part:
				BILL, JAW: outward = p - core
				MOUTH: outward = Vector3(0, 1 if side else -1, 0)
				WING: outward = Vector3(0, 0.6, side)
				FOOT: outward = Vector3.UP
				SHEET: n = Vector3(0, 0.6 - 0.2 * k, 0.8)
			n = n.normalized() if n.length() > 1e-7 else Vector3(signf(p.x), 0.0001, 0).normalized()
			result.append(-n if n.dot(outward) < 0 and part != SHEET else n)
	return result

func _weave(part: int, side: int, grid: Array, at: Array, normals := PackedVector3Array(), other: Array = []) -> void:
	var rows := grid.size()
	var wide: int = grid[0].size()
	for r in rows:
		for k in wide:
			tool.set_normal(normals[r * wide + k] if normals else Vector3.UP)
			tool.set_uv(Vector2(part, side))
			tool.set_uv2(at[r][k] if at else Vector2(float(r) / (rows - 1), float(k) / (wide - 1)))
			var q: Vector3 = other[r][k] if other else grid[r][k]
			tool.set_custom(0, Color(q.x, q.y, q.z, 0))
			tool.add_vertex(grid[r][k])
	for r in rows - 1:
		for k in wide - 1:
			var a := size + r * wide + k
			for i in [a, a + wide, a + 1, a + 1, a + wide, a + wide + 1]:
				tool.add_index(i)
	size += rows * wide
