extends RefCounted
## One hare and one fox with the same number of corners, so that either can turn into the other. As tiles they
## fill the plane without a gap, also halfway, and on the stairs they are animals.

static var shape: Dictionary
static var _tile: ArrayMesh
static var _body: ArrayMesh

static func points(name_: String) -> PackedVector2Array:
	if not shape:
		shape = JSON.parse_string(FileAccess.get_file_as_string("res://themes/impossible/animals.json"))
	return pairs(shape[name_])

static func pairs(flat: Array) -> PackedVector2Array:
	var result := PackedVector2Array()
	for k in range(0, flat.size(), 2):
		result.append(Vector2(flat[k], flat[k + 1]))
	return result

static func _wider(outline: PackedVector2Array, by: float) -> PackedVector2Array:
	var result := PackedVector2Array()
	var n := outline.size()
	for k in n:
		var along := outline[(k + 1) % n] - outline[posmod(k - 1, n)]
		result.append(outline[k] + Vector2(-along.y, along.x).normalized() * by)
	return result

## Corners of a crayon stroke as triangles. It starts and ends thin.
static func _stroke(line: PackedVector2Array, half: float) -> PackedVector2Array:
	var n := line.size()
	var sides := PackedVector2Array()
	for k in n:
		sides.append((line[mini(k + 1, n - 1)] - line[maxi(k - 1, 0)]).orthogonal().normalized() * half * sin(PI * (k + 0.2) / (n - 0.6)))
	var result := PackedVector2Array()
	for k in n - 1:
		var a := line[k]
		var b := line[k + 1]
		result.append_array([a + sides[k], a - sides[k], b + sides[k + 1], b + sides[k + 1], a - sides[k], b - sides[k + 1]])
	return result

static func _dot(at: PackedVector2Array, r: float) -> PackedVector2Array:
	var result := PackedVector2Array()
	for k in 8:
		result.append_array([at[0], at[0] + Vector2.from_angle(TAU * k / 8) * r, at[0] + Vector2.from_angle(TAU * (k + 1) / 8) * r])
	return result

## Eyes, ears, legs and a tail: [on the sitting hare, on the leaping one, on the fox]. Where an animal does not
## have a mark, the mark is one point of it.
static func _marks() -> Array:
	points("tile")
	var eye: Array = shape.eye
	var result := [[_dot(pairs(eye[1]), eye[0]), _dot(pairs(eye[2]), eye[0]), _none(24)]]
	for line in shape.strokes:
		var one := _stroke(pairs(line[1]), line[0])
		result.append([one, _stroke(pairs(line[2]), line[0]), _none(one.size())])
	result.append([_none(24), _none(24), _dot(pairs(shape.fox_eye[1]), shape.fox_eye[0])])
	for line in shape.fox_strokes:
		var one := _stroke(pairs(line[1]), line[0])
		result.append([_none(one.size()), _none(one.size()), one])
	return result

static func _none(n: int) -> PackedVector2Array:
	var result := PackedVector2Array()
	result.resize(n)
	return result

## VERTEX is the hare, UV2 the fox and UV the hexagon. COLOR.r is a mark, COLOR.g its height.
static func tile() -> ArrayMesh:
	if not _tile:
		var hare := points("tile")
		var fox := points("fox")
		var flat := points("flat")
		var tool := SurfaceTool.new()
		tool.begin(Mesh.PRIMITIVE_TRIANGLES)
		for k: int in shape.skin:
			tool.set_color(Color(0, 0.5 + 0.6 * hare[k].y, 0))
			tool.set_uv(flat[k])
			tool.set_uv2(fox[k])
			tool.add_vertex(Vector3(hare[k].x, hare[k].y, 0))
		for mark in _marks():
			for k in mark[0].size():
				var p: Vector2 = mark[0][k].rotated(-shape.tilt)
				tool.set_color(Color(1, 0, 0))
				tool.set_uv(Vector2.ZERO)
				tool.set_uv2(mark[2][k])
				tool.add_vertex(Vector3(p.x, p.y, 0.02))
		tool.index()
		_tile = tool.commit()
	return _tile

## VERTEX is the sitting hare, UV the leaping one and UV2 the fox. COLOR: a mark, the contour, an ear.
static func body() -> ArrayMesh:
	if not _body:
		var poses := [points("sit"), points("leap"), points("fox")]
		var wide := poses.map(func(pose): return _wider(pose, 0.045))
		var tool := SurfaceTool.new()
		tool.begin(Mesh.PRIMITIVE_TRIANGLES)
		for part in [[wide, 1.0, -0.02], [poses, 0.0, 0.0]]:
			for k: int in shape.body_skin:
				var ear := sin(PI * clampf(inverse_lerp(shape.earmarks[0] as float, shape.earmarks[1] as float, k), 0, 1))
				tool.set_color(Color(0, part[1], minf(1.0, ear * 1.6)))
				tool.set_uv(part[0][1][k])
				tool.set_uv2(part[0][2][k])
				tool.add_vertex(Vector3(part[0][0][k].x, part[0][0][k].y, part[2]))
		for m in _marks().size():
			var mark: Array = _marks()[m]
			for k in mark[0].size():
				tool.set_color(Color(1, 0, 1 if m == 1 else 0))
				tool.set_uv(mark[1][k])
				tool.set_uv2(mark[2][k])
				tool.add_vertex(Vector3(mark[0][k].x, mark[0][k].y, 0.02))
		tool.index()
		_body = tool.commit()
	return _body
