extends RefCounted
## Pillows: a flat outline blown up into a soft solid. Snacks and clouds are made of these.

static func mesh(outline: PackedVector2Array, deep: float, soft := 0.32) -> ArrayMesh:
	var turn := 0.0
	for j in outline.size():
		turn += outline[j].cross(outline[(j + 1) % outline.size()])
	if turn < 0:  # Faces look outward only one way around.
		outline = outline.duplicate()
		outline.reverse()
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	tool.set_smooth_group(0)
	var rings := 8
	var n := outline.size()
	var rows := []
	for k in rings + 1:
		var a := lerpf(-PI / 2, PI / 2, float(k) / rings)
		var row := PackedVector3Array()
		var shrink := 1.0 - soft * (1.0 - cos(a))
		for p in outline:
			row.append(Vector3(p.x * shrink, p.y * shrink, sin(a) * deep))
		rows.append(row)
	for k in rings:
		for j in n:
			var q := (j + 1) % n
			for v in [rows[k][j], rows[k + 1][j], rows[k + 1][q], rows[k][j], rows[k + 1][q], rows[k][q]]:
				tool.add_vertex(v)
	for side in [0, rings]:
		var mid := Vector3(0, 0, (1 if side else -1) * deep * 1.12)
		for j in n:
			var q := (j + 1) % n
			for v in ([mid, rows[side][q], rows[side][j]] if side else [mid, rows[side][j], rows[side][q]]):
				tool.add_vertex(v)
	tool.index()
	tool.generate_normals()
	return tool.commit()

## A smooth closed curve through `corners`.
static func curve(corners: Array, per := 7) -> PackedVector2Array:
	var out := PackedVector2Array()
	var n := corners.size()
	for k in n:
		for j in per:
			out.append((corners[k] as Vector2).cubic_interpolate(corners[(k + 1) % n], corners[posmod(k - 1, n)], corners[(k + 2) % n], float(j) / per))
	return out

static func round_(points: int, shape: Callable) -> PackedVector2Array:
	var out := PackedVector2Array()
	for k in points:
		var a := TAU * k / points
		out.append(Vector2.from_angle(a) * float(shape.call(a)))
	return out
