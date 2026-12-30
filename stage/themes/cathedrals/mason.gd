extends RefCounted
## Cuts stone into one mesh: mouldings along a line, clustered piers, cells of a vault and flat work.
## Z runs ahead of the eye. In a vertex's color, red is how open the spot is and green what it is made of.

const STONE := 0.0
const WEB := 0.125
const GOLD := 0.25
const WAX := 0.375
const IRON := 0.5
const CLOTH := 0.625
const WOOD := 0.75
const LEAF := 0.875

var spots := PackedVector3Array()
var ways := PackedVector3Array()
var dyes := PackedColorArray()
var uvs := PackedVector2Array()
var order := PackedInt32Array()
var eye := 2.8           ## How high the eye is, to leave out what it never sees.
var place := Transform3D.IDENTITY   ## Where a piece of furniture stands.

func mesh() -> ArrayMesh:
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = spots
	arrays[Mesh.ARRAY_NORMAL] = ways
	arrays[Mesh.ARRAY_COLOR] = dyes
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = order
	var it := ArrayMesh.new()
	it.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return it

func point(at: Vector3, way: Vector3, dye: Color, uv := Vector2.ZERO) -> void:
	spots.append(place * at)
	ways.append(place.basis * way)
	dyes.append(dye)
	uvs.append(uv)

## Joins the last rows * columns points into a net, without the meshes that face away from the eye at any
## distance. It always looks down the nave, but when the nave twists it stands up to two metres to one side.
func net(rows: int, columns: int, whole := false) -> void:
	var from := spots.size() - rows * columns
	for r in rows - 1:
		for c in columns - 1:
			var a := from + r * columns + c
			if whole or _seen(a) or _seen(a + 1) or _seen(a + columns) or _seen(a + columns + 1):
				for k in [a, a + 1, a + columns, a + 1, a + columns + 1, a + columns]:
					order.append(k)

func _seen(k: int) -> bool:
	var across := ways[k].x * spots[k].x + ways[k].y * (spots[k].y - eye) - absf(ways[k].x) * 2.2 - absf(ways[k].y) * 0.5
	return across + ways[k].z * 4.0 < 0.0 or across + ways[k].z * 62.0 < 0.0

## Cut in strips from a to b, a long one can bend.
func quad(a: Vector3, b: Vector3, c: Vector3, d: Vector3, dye: Color, strips := 1) -> void:
	var way := (b - a).cross(c - a).normalized()
	for k in strips + 1:
		var u := k / float(strips)
		point(a.lerp(b, u), way, dye, Vector2(u, 0))
		point(c.lerp(d, u), way, dye, Vector2(u, 1))
	net(strips + 1, 2, true)

## A moulding along a path. `side` is level and square to it, or one for each point. A profile's x points out
## of the curve and its y along `side`. The deeper a point lies between its neighbours, the darker it is.
func sweep(path: PackedVector3Array, side: Vector3, profile: PackedVector2Array, made := STONE, shade := 1.0) -> void:
	var facing := PackedVector2Array()
	var open := PackedFloat32Array()
	for k in profile.size():
		var a := profile[maxi(0, k - 1)]
		var b := profile[mini(profile.size() - 1, k + 1)]
		facing.append((b - a).orthogonal().normalized())
		var wide := profile[maxi(0, k - 3)].lerp(profile[mini(profile.size() - 1, k + 3)], 0.5)
		open.append(clampf(0.72 + (wide.x - profile[k].x) * 2.2, 0.25, 1.0))
	var last := path.size() - 1
	var closed := path[0].is_equal_approx(path[last])
	for i in path.size():
		var along := (path[1 if closed and i == last else mini(last, i + 1)] - path[last - 1 if closed and i == 0 else maxi(0, i - 1)]).normalized()
		var out := along.cross(side).normalized()
		for k in profile.size():
			point(path[i] + out * profile[k].x + side * profile[k].y, out * facing[k].x + side * facing[k].y, Color(open[k] * shade, made, 0), Vector2(path[0].distance_to(path[i]) / 0.46, -0.001 - k / float(profile.size() - 1)))
	net(path.size(), profile.size())

## A pillar with this plan, seen from above. Each section is [height, how far it stands out].
func post(at: Vector3, plan: PackedVector2Array, sections: Array, made := STONE, shade := 1.0) -> void:
	var n := plan.size()
	var facing := PackedVector2Array()
	var open := PackedFloat32Array()
	for k in n:
		facing.append((plan[(k + 1) % n] - plan[(k + n - 1) % n]).orthogonal().normalized())
		if facing[k].dot(plan[k]) < 0:
			facing[k] = -facing[k]
		var wide := (plan[(k + 3) % n].length() + plan[(k + n - 3) % n].length()) / 2
		open.append(clampf(0.8 + (plan[k].length() - wide) / maxf(0.01, wide) * 4.0, 0.3, 1.0))
	# Leaves grow around it, about as broad as a hand and from the lowest section to the highest.
	var leaves := roundf(maxf(5.0, TAU * (plan[0].length() + 0.1) / 0.30))
	for s in sections.size() - 1:
		var low: Array = sections[s]
		var high: Array = sections[s + 1]
		var rise: float = high[0] - low[0]
		var grow: float = high[1] - low[1]
		for end in [low, high]:
			for k in n + 1:
				var p: Vector2 = plan[k % n] + facing[k % n] * float(end[1])
				var way := Vector3(facing[k % n].x * rise, -grow, facing[k % n].y * rise).normalized()
				point(at + Vector3(p.x, end[0], p.y), way, Color(open[k % n] * shade, made, 0), Vector2(leaves * k / n, inverse_lerp(sections[0][0], sections[-1][0], end[0])))
		net(2, n + 1)

## A block, without its back.
func box(low: Vector3, high: Vector3, made := STONE, shade := 1.0) -> void:
	var dye := Color(shade, made, 0)
	quad(low, Vector3(high.x, low.y, low.z), Vector3(low.x, high.y, low.z), Vector3(high.x, high.y, low.z), dye)
	for x in [low.x, high.x]:
		quad(Vector3(x, low.y, low.z), Vector3(x, low.y, high.z), Vector3(x, high.y, low.z), Vector3(x, high.y, high.z), dye)
	quad(Vector3(low.x, high.y, low.z), Vector3(high.x, high.y, low.z), Vector3(low.x, high.y, high.z), high, dye)

## A pinnacle: a square shaft, a cap, and a spire with leaves along its edges.
func spire(at: Vector3, r: float, foot: float, neck: float, top: float, made := GOLD) -> void:
	post(at, ring(r, 4, PI / 4), [[foot, 0.0], [neck, 0.0], [neck + r * 0.3, r * 0.4], [neck + r * 0.7, r * 0.4], [neck + r * 0.9, 0.0]], made)
	var tall := top - neck - r
	var leaves := maxi(3, int(tall / r / 1.6))
	var steps := []
	for k in leaves:
		var y := neck + r + tall * k / leaves
		var thin := -r * 0.94 * k / leaves
		steps.append_array([[y, thin], [y + r * 0.5, thin - r * 0.06], [y + r * 0.62, thin + r * 0.22], [y + r * 0.8, thin + r * 0.16], [y + r * 0.86, thin - r * 0.1]])
	post(at, ring(r, 4, PI / 4), steps + [[top, -r * 0.92], [top + r * 0.2, -r * 0.6], [top + r * 0.5, -r * 0.6], [top + r * 0.8, -r]], made)

## A pointed arch on two thin posts, as gilded tracery on a wall. It leans against `side`.
func niche(foot: Vector3, along: Vector3, half: float, spring: float, rise_: float, size := 0.05, made := GOLD) -> void:
	var path := bow(foot + Vector3(0, spring, 0), along, half, rise_, 5)
	path.insert(0, foot - along * half)
	path.append(foot + along * half)
	sweep(path, along.cross(Vector3.UP), rib(size, size * 1.7, true), made)

## Two lights under a ring: the smallest window there is, as gilded tracery on a panel.
func tracery(foot: Vector3, along: Vector3, half: float, tall: float, size: float) -> void:
	for s in [-0.5, 0.5]:
		niche(foot + along * half * s, along, half * 0.42, tall * 0.52, half * 0.5, size)
	var loop := PackedVector3Array()
	for k in 11:
		loop.append(foot + along * cos(TAU * k / 10) * half * 0.36 + Vector3(0, tall * 0.98 + sin(TAU * k / 10) * half * 0.36, 0))
	sweep(loop, along.cross(Vector3.UP), rib(size, size * 1.7, true), GOLD)

func taper(at: Vector3, tall: float, r := 0.04) -> void:
	post(at, ring(r, 5), [[-tall, 0.0], [0.0, 0.0], [0.01, -r]], WAX)

## A flame. What sets it apart from the others travels as green, and its size as blue.
func flame(at: Vector3, id: float, size := 1.0, always := 1.0) -> void:
	for y in [-0.15, 1.0]:
		for x in [-1, 1]:
			point(at, Vector3.ZERO, Color(1, fposmod(id, 1.0), size / 4, always), Vector2(x, y))
	net(2, 2, true)

## The warm air around some flames.
func warmth(at: Vector3, r: float) -> void:
	for y in [-1, 1]:
		for x in [-1, 1]:
			point(at, Vector3.ZERO, Color(0.5, 0.4, r / 4), Vector2(x, y))
	net(2, 2, true)

## The outline of round shafts around a round core. A shaft is [distance, angle, radius].
static func cluster(core: float, shafts: Array, n := 56) -> PackedVector2Array:
	var plan := PackedVector2Array()
	for k in n:
		var way := Vector2.from_angle(TAU * k / n)
		var far := core
		for s in shafts:
			var mid := Vector2.from_angle(float(s[1])) * float(s[0])
			var along := mid.dot(way)
			var off := mid.length_squared() - along * along
			if along > 0 and off < s[2] * s[2]:
				far = maxf(far, along + sqrt(s[2] * s[2] - off))
		plan.append(way * far)
	return plan

static func ring(r: float, n: int, turn := 0.0) -> PackedVector2Array:
	var plan := PackedVector2Array()
	for k in n:
		plan.append(Vector2.from_angle(turn + TAU * k / n) * r)
	return plan

## Half a pointed arch, from its springing to its point: `a` is half its span and `h` its rise.
static func rise(a: float, h: float, far: float) -> float:
	var r := (a * a + h * h) / (2 * a)
	return sqrt(maxf(0, r * r - pow(far + r - a, 2)))

## A pointed arch in the plane that `along` and up make, from one springing to the other.
static func bow(mid: Vector3, along: Vector3, a: float, h: float, steps: int) -> PackedVector3Array:
	var path := PackedVector3Array()
	var r := (a * a + h * h) / (2 * a)
	var whole := acos((r - a) / r)
	for k in steps * 2 + 1:
		var u := k / float(steps)
		var turn := whole * (u if u <= 1 else 2 - u)
		path.append(mid + along * (r - a - r * cos(turn)) * (1.0 if u <= 1 else -1.0) + Vector3.UP * r * sin(turn))
	return path

## The orders of an arch: steps back into the wall with a roll on each edge.
static func orders(count: int, size: float, deep: float, fine := 6) -> PackedVector2Array:
	var it := PackedVector2Array([Vector2(0, deep + size * count)])
	for k in count:
		var edge := Vector2(size * k, deep + size * (count - k - 1))
		it.append(edge + Vector2(0, size * 0.55))
		for j in fine:
			it.append(edge + Vector2(size * 0.22, size * 0.22) + Vector2.from_angle(PI * (0.56 + 1.7 * j / (fine - 1))) * size * 0.27)
		it.append(edge + Vector2(size * 0.62, 0.02))
	it.append(Vector2(size * count, deep))
	it.append(Vector2(size * (count + 0.12), deep - size * 0.3))
	it.append(Vector2(size * (count + 0.45), deep - size * 0.3))
	it.append(Vector2(size * (count + 0.6), deep))
	return it

## A rib: a rounded keel that hangs below the web.
static func rib(wide: float, deep: float, plain := false) -> PackedVector2Array:
	if plain:
		var out := minf(0.1, wide * 1.3)
		return PackedVector2Array([Vector2(out, wide), Vector2(-deep * 0.6, wide * 0.8), Vector2(-deep, 0), Vector2(-deep * 0.6, -wide * 0.8), Vector2(out, -wide)])
	return PackedVector2Array([Vector2(0.1, wide), Vector2(-deep * 0.35, wide), Vector2(-deep * 0.55, wide * 0.62), Vector2(-deep * 0.92, wide * 0.42),
		Vector2(-deep, 0), Vector2(-deep * 0.92, -wide * 0.42), Vector2(-deep * 0.55, -wide * 0.62), Vector2(-deep * 0.35, -wide), Vector2(0.1, -wide)])

## A copy of all of it on the other side of the nave.
func both() -> void:
	var n := spots.size()
	var m := order.size()
	for k in n:
		point(spots[k] * Vector3(-1, 1, 1), ways[k] * Vector3(-1, 1, 1), dyes[k], uvs[k])
	for k in m:
		order.append(order[k] + n)
