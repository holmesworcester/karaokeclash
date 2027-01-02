extends Node3D
## One city around the pit: its real streets, from the map, and its landmarks, from the kit. The first
## landmark is the one the cameras look for.

const Kit := preload("res://themes/sideshow/kit.gd")
const Lot := preload("res://themes/sideshow/lot.gd")
const Solids := preload("res://themes/sideshow/solids.gd")
const CLEAR := 23.0          ## Nothing from the map comes closer to the middle than the parked cars.
const SPARSE := 40           ## Fewer buildings than this and the map is not to be relied on.
const STONE := ["#9c8a76", "#8d8f98", "#b0a086", "#8a6258", "#7a828c", "#a89078"]

var hero := Vector3(0, 30, -150)   ## The middle of the first landmark.

func _init(spec: Dictionary, map: Dictionary, look: Material, font: Callable) -> void:
	var kit := Kit.new()
	kit.dice.seed = str(spec.name).hash()
	var marks: Array = spec.landmarks
	var sights := []          # [bearing, half width in radians, distance] to keep open.
	for k in marks.size():
		var mark: Dictionary = marks[k]
		var at_ := Vector2(mark.at[0], mark.at[1])
		var high: float = mark.get("height", 40.0) * mark.get("scale", 1.0)
		var wide: float = mark.get("width", 30.0) * mark.get("scale", 1.0)
		if k == 0:
			hero = Vector3(at_.x, high * 0.5, at_.y)
		if k < 2:
			sights.append([at_.angle(), atan(wide / 2 / at_.length()) + 0.12, at_.length()])
		var where := Transform3D(Basis(Vector3.UP, deg_to_rad(mark.get("turn", 0.0))).scaled(Vector3.ONE * mark.get("scale", 1.0)), Vector3(at_.x, 0, at_.y))
		kit.build(mark.parts, where)
	_streets(kit, map, marks, sights)
	for lamp in Lot.LAMPS:
		Lot._street_lamp(kit.solids, lamp, Vector3(-signf(lamp.x), 0, -signf(lamp.z)).normalized())
	var it := MeshInstance3D.new()
	it.mesh = kit.solids.mesh()
	it.material_override = look
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(it)
	for word in kit.words:
		var sign_: MeshInstance3D = Lot.neon(word[0], font.call(word[1]), word[2], word[3], word[4])
		sign_.transform = word[5]
		add_child(sign_)

static func _plan(flat: Array) -> PackedVector2Array:
	var plan := PackedVector2Array()
	for k in range(0, flat.size() - 1, 2):
		plan.append(Vector2(flat[k], flat[k + 1]))
	return plan

func _streets(kit: Kit, map: Dictionary, marks: Array, sights: Array) -> void:
	var s: Solids = kit.solids
	var dice: RandomNumberGenerator = kit.dice
	# Buildings: [bottom, top, color or "", ground plan].
	for row in map.get("buildings", []):
		var plan := _plan(row[3])
		if plan.size() < 3 or Geometry2D.triangulate_polygon(plan).is_empty():
			continue
		var mid := Vector2.ZERO
		var near := INF
		for p in plan:
			mid += p / plan.size()
			near = minf(near, p.length())
		if near < CLEAR or Geometry2D.is_point_in_polygon(Vector2.ZERO, plan):
			continue
		var low: float = row[0]
		var high: float = row[1]
		# A landmark from the kit has its own ground.
		if marks.any(func(m): return mid.distance_to(Vector2(m.at[0], m.at[1])) < m.get("width", 30.0) * m.get("scale", 1.0) * 0.6):
			continue
		for sight in sights:
			if absf(angle_difference(mid.angle(), sight[0])) < sight[1] and near < sight[2]:
				high = minf(high, 3.5 + near * 0.035)
		if high <= low:
			continue
		s.made_of = Kit.WINDOWS
		s.paint = Color.html(row[2] if row[2] else STONE[dice.randi() % STONE.size()])
		s.also = dice.randf()
		Kit.prism_up(s, plan, low, high)
	# Where the map has hardly any buildings yet, plain low houses keep the square from being a desert.
	if map.get("buildings", []).size() < SPARSE:
		for ring in [[52.0, 14], [78.0, 20], [108.0, 26]]:
			for k in int(ring[1]):
				var a: float = TAU * (k + dice.randf_range(-0.2, 0.2)) / float(ring[1])
				var mid: Vector2 = Vector2.from_angle(a) * (ring[0] + dice.randf_range(-6, 6))
				var half := Vector2(dice.randf_range(4, 7), dice.randf_range(4, 7))
				if marks.any(func(m): return mid.distance_to(Vector2(m.at[0], m.at[1])) < m.get("width", 30.0) * m.get("scale", 1.0) * 0.6 + 9):
					continue
				var high := dice.randf_range(5, 12)
				for sight in sights:
					if absf(angle_difference(a, sight[0])) < sight[1] + 0.1 and ring[0] < sight[2]:
						high = 0.0
				if high > 0:
					s.made_of = Kit.WINDOWS
					s.paint = Color.html(STONE[dice.randi() % STONE.size()])
					s.also = dice.randf()
					Kit.prism_up(s, Transform2D(a, mid) * Kit._square(half.x * 2, half.y * 2, 1.0), 0.0, high)
	for pair in [["water", "#12324f", 0.06, Kit.FLOOD, 0.55], ["green", "#1f4a24", 0.04, Kit.FLOOD, 0.30]]:
		for flat in map.get(pair[0], []):
			var plan := _plan(flat)
			if plan.size() < 3:
				continue
			# Ponds and gardens stop short of the pit: the car needs its asphalt.
			var ring := PackedVector2Array()
			for n in 32:
				ring.append(Vector2.from_angle(TAU * n / 32) * CLEAR)
			var pieces := Geometry2D.clip_polygons(plan, ring)
			if pieces.any(func(p): return Geometry2D.is_polygon_clockwise(p)):
				continue   # It goes right round the square.
			s.made_of = pair[3]
			s.paint = Color.html(pair[1]).srgb_to_linear()
			s.also = pair[4]
			for piece in pieces:
				Kit.cap(s, piece, pair[2])
	var trees: Array = map.get("trees", [])
	for k in range(0, trees.size() - 1, 2):
		var at_ := Vector2(trees[k], trees[k + 1])
		if at_.length() > CLEAR and not sights.any(func(q): return absf(angle_difference(at_.angle(), q[0])) < q[1] and at_.length() < q[2]):
			kit.build([{k = "tree", h = dice.randf_range(6, 9), at = [at_.x, 0, at_.y]}], Transform3D.IDENTITY)
