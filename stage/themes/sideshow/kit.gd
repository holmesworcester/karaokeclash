extends RefCounted
## A landmark from a list of plain shapes, so that a new one is a few lines of JSON. See cities/KIT.md.

const Solids := preload("res://themes/sideshow/solids.gd")
enum { WALL, WINDOWS, LAMP, STEEL, TRAIN, FLOOD, SCREEN }
const KINDS := ["box", "tower", "cyl", "dome", "lathe", "ball", "beam", "tube", "prism", "arch", "wheel", "cables", "screen", "text", "clock", "palm", "tree"]

var solids := Solids.new()
var words: Array = []      ## [text, font, height, color, power, transform]
var dice := RandomNumberGenerator.new()

static func v3(a) -> Vector3:
	return Vector3(a[0], a[1], a[2])

static func tone(part: Dictionary, key := "c", fallback := "#c8b89a") -> Color:
	return Color.html(part.get(key, fallback)).srgb_to_linear()

## Floodlit unless it says "lamp" (it shines by itself) or "windows".
func _dress(part: Dictionary) -> void:
	solids.paint = tone(part)
	if part.has("lamp"):
		solids.made_of = LAMP
		solids.also = float(part.lamp)
	elif part.get("windows", false):
		solids.made_of = WINDOWS
		solids.also = dice.randf()
	else:
		solids.made_of = FLOOD
		solids.also = float(part.get("glow", 1.0))

func build(parts: Array, where: Transform3D) -> void:
	for part in parts:
		for place in _copies(part):
			_one(part, where * place)

## "row": [n, dx, dy, dz], "ring": [n, radius] around "at", "mirror": "x" for the other side too.
func _copies(part: Dictionary) -> Array:
	var at_ := v3(part.get("at", [0, 0, 0]))
	var turn := Basis(Vector3.UP, deg_to_rad(part.get("turn", 0.0))) * Basis(Vector3.BACK, deg_to_rad(part.get("tilt", 0.0)))
	var list: Array = []
	if part.has("ring"):
		for k in int(part.ring[0]):
			var a: float = TAU * k / part.ring[0] + deg_to_rad(part.get("from", 0.0))
			list.append(Transform3D(Basis(Vector3.UP, a) * turn, at_ + Vector3(sin(a), 0, cos(a)) * part.ring[1]))
	elif part.has("row"):
		var step := Vector3(part.row[1], part.row[2], part.row[3])
		for k in int(part.row[0]):
			list.append(Transform3D(turn, at_ + step * k))
	else:
		list.append(Transform3D(turn, at_))
	if part.has("mirror"):
		var flip := Basis.from_scale(Vector3(-1, 1, 1) if part.mirror == "x" else Vector3(1, 1, -1))
		for it in list.duplicate():
			list.append(Transform3D(flip, Vector3.ZERO) * it)
	return list

func _one(part: Dictionary, where: Transform3D) -> void:
	_dress(part)
	var s := Solids.new()
	s.paint = solids.paint
	s.made_of = solids.made_of
	s.also = solids.also
	var sides: int = part.get("sides", 16)
	match part.k:
		"box", "tower":
			var size := v3(part.size)
			if part.k == "tower":
				s.made_of = WINDOWS
				s.also = dice.randf()
			var top: float = part.get("top", 1.0)   # How much narrower it is up there.
			prism_up(s, _square(size.x, size.z, 1.0), 0.0, size.y, _square(size.x, size.z, top))
		"cyl":
			var r: float = part.r
			lathe(s, [[r, 0.0], [part.get("r2", r), part.h]], sides, true)
		"dome":
			var r: float = part.r
			var h: float = part.get("h", r)
			var shape := []
			if part.get("onion", false):
				shape = [[r * 0.72, 0.0], [r * 0.98, h * 0.18], [r, h * 0.32], [r * 0.82, h * 0.50], [r * 0.42, h * 0.68], [r * 0.14, h * 0.82], [r * 0.05, h]]
			else:
				for k in 9:
					var a := PI / 2 * k / 8
					shape.append([maxf(0.02, r * cos(a)), h * sin(a)])
			_striped(s, part, shape, sides)
		"lathe":
			_striped(s, part, part.profile, sides)
		"ball":
			var r: float = part.r
			var shape := []
			for k in 13:
				var a := PI * k / 12 - PI / 2
				shape.append([maxf(0.02, r * cos(a)), r * sin(a)])
			_striped(s, part, shape, sides)
		"beam":
			s.pipe(PackedVector3Array([v3(part.from), v3(part.to)]), part.get("r", 0.3), part.get("sides", 4))
		"tube":
			var path := PackedVector3Array()
			for p in part.points:
				path.append(v3(p))
			s.pipe(path, part.get("r", 0.3), part.get("sides", 5), part.get("closed", false))
		"prism":
			extrude(s, PackedVector2Array(part.outline.map(func(p): return Vector2(p[0], p[1]))), part.get("depth", 2.0))
		"arch":
			# A wall of `size` with a round-headed way through it.
			var size := v3(part.size)
			var w: float = part.opening[0]
			var high: float = part.opening[1]
			var out := PackedVector2Array([Vector2(-size.x / 2, 0), Vector2(-size.x / 2, size.y), Vector2(size.x / 2, size.y), Vector2(size.x / 2, 0), Vector2(w / 2, 0)])
			for k in 13:
				var a := PI * k / 12
				out.append(Vector2(cos(a) * w / 2, high - w / 2 + sin(a) * w / 2))
			out.append(Vector2(-w / 2, 0))
			extrude(s, out, size.z)
		"wheel":   # Stands in its own x-y plane, "at" its middle.
			var r: float = part.r
			var rim := PackedVector3Array()
			for k in 48:
				rim.append(Vector3(cos(TAU * k / 48), sin(TAU * k / 48), 0) * r)
			s.pipe(rim, part.get("thick", r * 0.02), 5, true)
			for k in int(part.get("spokes", 24)):
				var a: float = TAU * k / part.get("spokes", 24)
				s.pipe(PackedVector3Array([Vector3.ZERO, Vector3(cos(a), sin(a), 0) * r]), r * 0.004, 3)
			s.made_of = LAMP
			s.paint = tone(part, "cabin", "#ffffff")
			s.also = 1.6
			for k in int(part.get("cabins", 32)):
				var a: float = TAU * k / part.get("cabins", 32)
				s.block(Vector3(cos(a), sin(a), 0) * r * 1.05, Vector3.ONE * r * 0.03, 3, Basis.IDENTITY, 3)
		"cables":   # A hanging cable from "from" to "to", with lamps along it and hangers to "deck".
			var a := v3(part.from)
			var b := v3(part.to)
			var sag: float = part.get("sag", a.distance_to(b) * 0.12)
			var path := PackedVector3Array()
			for k in 25:
				var u := k / 24.0
				path.append(a.lerp(b, u) - Vector3(0, sag * 4 * u * (1 - u), 0))
			s.pipe(path, part.get("r", 0.4), 4)
			for k in range(1, 24):
				if part.has("deck"):
					s.pipe(PackedVector3Array([path[k], Vector3(path[k].x, part.deck, path[k].z)]), part.get("r", 0.4) * 0.3, 3)
				if k % 2 == 0:
					s.made_of = LAMP
					s.paint = tone(part, "lights", "#fff0d0")
					s.also = 3.0
					s.block(path[k], Vector3.ONE * part.get("r", 0.4) * 1.4, 2, Basis.IDENTITY, 2)
					s.made_of = solids.made_of
					s.paint = solids.paint
					s.also = solids.also
		"screen":   # A lit hoarding that changes on the beat.
			var size: Array = part.size
			s.made_of = SCREEN
			s.also = part.get("power", 1.4)
			s.plate(Vector3(-size[0] / 2.0, 0, 0), Vector3(size[0] / 2.0, 0, 0), Vector3(size[0] / 2.0, size[1], 0), Vector3(-size[0] / 2.0, size[1], 0))
		"text":
			words.append([part.text, part.get("font", "Anton"), part.get("size", 4.0), Color.html(part.get("c", "#ffffff")), part.get("lamp", 1.8), where])
		"clock":
			var r: float = part.r
			var dial := PackedVector2Array()
			for k in 24:
				dial.append(Vector2(cos(TAU * k / 24), sin(TAU * k / 24)) * r)
			s.made_of = LAMP
			s.also = 1.4
			s.paint = tone(part, "c", "#fff0c8")
			extrude(s, dial, 0.4)
			s.made_of = STEEL
			s.paint = Color(0.02, 0.01, 0.01)
			for hand in [[0.6, 0.55], [2.6, 0.82]]:
				s.pipe(PackedVector3Array([Vector3(0, 0, 0.4), Vector3(cos(hand[0]) * r * hand[1], sin(hand[0]) * r * hand[1], 0.4)]), r * 0.06, 4)
		"palm":
			var h: float = part.get("h", 12.0)
			s.made_of = FLOOD
			s.also = 0.5
			s.paint = tone(part, "trunk", "#8a6a48")
			s.pipe(PackedVector3Array([Vector3.ZERO, Vector3(h * 0.04, h * 0.5, 0), Vector3(h * 0.02, h, 0)]), [h * 0.025, h * 0.018, h * 0.015], 6)
			s.paint = tone(part, "c", "#3f8f45")
			s.also = 0.7
			for k in 9:
				var way := Vector3(sin(TAU * k / 9), 0, cos(TAU * k / 9))
				var top := Vector3(h * 0.02, h, 0)
				s.pipe(PackedVector3Array([top, top + way * h * 0.16 + Vector3(0, h * 0.06, 0), top + way * h * 0.32 - Vector3(0, h * 0.04, 0)]), [h * 0.025, h * 0.035, 0.03], 4)
		"tree":
			var h: float = part.get("h", 7.0)
			s.made_of = FLOOD
			s.also = 0.35
			s.paint = tone(part, "c", "#3d6b3a")
			s.pipe(PackedVector3Array([Vector3.ZERO, Vector3(0, h * 0.4, 0)]), h * 0.04, 5)
			s.block(Vector3(0, h * 0.65, 0), Vector3(h * 0.3, h * 0.36, h * 0.3), 2, Basis.IDENTITY, 4)
	if s.points.size():
		solids.add(s, where)

static func _square(w: float, d: float, much: float) -> PackedVector2Array:
	var x := w / 2 * much
	var z := d / 2 * much
	return PackedVector2Array([Vector2(-x, -z), Vector2(-x, z), Vector2(x, z), Vector2(x, -z)])

## A turned shape, whose colors may alternate round it ("stripes"), with a twist on the way up.
func _striped(s: Solids, part: Dictionary, shape: Array, sides: int) -> void:
	var colors: Array = part.get("stripes", [])
	if colors.is_empty():
		lathe(s, shape, sides, false)
		return
	var turns: int = part.get("turns", 12)
	lathe(s, shape, turns * 3, false, func(k: int, row: int) -> Color:
		return Color.html(colors[(k + int(row * part.get("twist", 0.0))) / 3 % colors.size()]).srgb_to_linear())

## Around the y axis. `shape` is [radius, height] from the bottom up.
static func lathe(s: Solids, shape: Array, sides: int, capped: bool, color := Callable()) -> void:
	for k in shape.size() - 1:
		var a := Vector2(shape[k][0], shape[k][1])
		var b := Vector2(shape[k + 1][0], shape[k + 1][1])
		var out := Vector2(b.y - a.y, a.x - b.x).normalized()
		for side in sides:   # Flat faces: a spire of four sides must look like one.
			var mid := TAU * (side + 0.5) / sides
			var first := s.points.size()
			if color.is_valid():
				s.paint = color.call(side, k)
			for p in [a, b]:
				for end in 2:
					var angle := TAU * (side + end) / sides + (PI / 4 if sides == 4 else 0.0)
					var normal_at := mid if sides < 12 else angle
					if sides == 4:
						normal_at = mid + PI / 4
					s.dot(Vector3(cos(angle) * p.x, p.y, -sin(angle) * p.x), Vector3(cos(normal_at) * out.x, out.y, -sin(normal_at) * out.x))
			s.net(first, 2, 2, true)
	var top: Array = shape[-1]
	if capped and top[0] > 0.05:
		var first := s.dot(Vector3(0, top[1], 0), Vector3.UP)
		for side in sides + 1:
			var angle := TAU * side / sides + (PI / 4 if sides == 4 else 0.0)
			s.dot(Vector3(cos(angle) * top[0], top[1], -sin(angle) * top[0]), Vector3.UP)
		for side in sides:
			s.order.append_array([first, first + side + 2, first + side + 1])

## A flat shape in x and y, given `depth` along z, around z = 0.
static func extrude(s: Solids, outline: PackedVector2Array, depth: float) -> void:
	if _area(outline) < 0:
		outline.reverse()
	var tris := Geometry2D.triangulate_polygon(outline)
	var z := depth / 2
	for face_ in [1.0, -1.0]:
		var first := s.points.size()
		for p in outline:
			s.dot(Vector3(p.x, p.y, z * face_), Vector3(0, 0, face_))
		for k in range(0, tris.size(), 3):
			_tri(s, first + tris[k], first + tris[k + 1], first + tris[k + 2], Vector3(0, 0, face_))
	for k in outline.size():
		var a := outline[k]
		var b := outline[(k + 1) % outline.size()]
		s.plate(Vector3(a.x, a.y, z), Vector3(a.x, a.y, -z), Vector3(b.x, b.y, -z), Vector3(b.x, b.y, z))

## Walls from a ground plan in x and z at `low` up to another at `high`, and a flat roof.
static func prism_up(s: Solids, foot: PackedVector2Array, low: float, high: float, head := PackedVector2Array()) -> void:
	if head.is_empty():
		head = foot.duplicate()
	if _area(foot) > 0:
		foot.reverse()
		head.reverse()
	var n := foot.size()
	for k in n:
		var j := (k + 1) % n
		s.plate(Vector3(foot[k].x, low, foot[k].y), Vector3(foot[j].x, low, foot[j].y), Vector3(head[j].x, high, head[j].y), Vector3(head[k].x, high, head[k].y))
	cap(s, head, high)

## A flat face seen from above.
static func cap(s: Solids, plan: PackedVector2Array, high: float) -> void:
	var tris := Geometry2D.triangulate_polygon(plan)
	var first := s.points.size()
	for p in plan:
		s.dot(Vector3(p.x, high, p.y), Vector3.UP)
	for k in range(0, tris.size(), 3):
		_tri(s, first + tris[k], first + tris[k + 1], first + tris[k + 2], Vector3.UP)

static func _tri(s: Solids, a: int, b: int, c: int, out: Vector3) -> void:
	if (s.points[b] - s.points[a]).cross(s.points[c] - s.points[a]).dot(out) > 0:
		s.order.append_array([a, c, b])
	else:
		s.order.append_array([a, b, c])

static func _area(plan: PackedVector2Array) -> float:
	var sum := 0.0
	for k in plan.size():
		sum += plan[k].cross(plan[(k + 1) % plan.size()])
	return sum / 2
