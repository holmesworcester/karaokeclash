extends Node3D
## Rio round the Corcovado: the painted land, the statue on its terrace, clouds, lamps and fireworks.
## One metre is one unit, x is east, z is south and the statue stands in the middle.

const Light := preload("res://themes/rio/light.gd")
const HERE := "res://themes/rio/"
const FEET := 706.6           ## Where the statue starts, on a pedestal of eight metres.
const FACING := 81.0          ## Degrees from north.
const BURSTS := 6             ## Fireworks in the air at once, for each window.
## The terrace and the walk before it, from the map: metres east and north.
const DECK := [[-7.1, 8.7], [-11.9, 1.4], [-12.6, -0.4], [-12.6, -2.4], [-12.0, -4.4], [-10.8, -6.1], [-4.1, -11.0], [0.7, -10.9], [3.8, -12.3], [6.3, -10.0], [9.6, -5.3], [11.2, -3.0], [12.9, -1.2], [14.1, -0.5], [14.2, 4.2], [13.9, 6.1], [11.5, 7.7], [5.6, 11.8], [-1.4, 11.9], [-3.9, 11.6]]
const WALK := [[23.8, 1.2], [25.1, -0.5], [26.5, -0.8], [33.7, 0.2], [35.2, 1.5], [35.8, 3.2], [47.9, 5.0], [49.5, 6.5], [49.6, 7.7], [49.1, 8.8], [46.9, 9.7], [34.2, 7.6], [30.9, 9.5], [25.3, 8.7], [23.5, 6.8]]
const PLINTH := [[3.5, 2.8], [4.4, -2.3], [3.2, -4.0], [-2.2, -4.8], [-4.2, -3.5], [-5.0, 1.8], [-3.9, 3.3], [1.8, 4.1]]
const PARTS := 16            ## Slices of the land, by compass.
const WIDE := AABB(Vector3(-95000, -1200, -95000), Vector3(190000, 3500, 190000))
const CONCRETE := Color("b8b0a2")
const GRANITE := Color("2b2a2e")

var looks: Array[ShaderMaterial] = []
var fine := []                ## Land for large windows.
var plain := []               ## The same with fewer corners, for three or four windows.
var clouds: MultiMeshInstance3D
var people: MultiMeshInstance3D
var wood: MultiMeshInstance3D
var slices := []              ## Part -> its land and its lamps.
var beams := []               ## Lane -> four searchlights.
var fires := []               ## Lane -> its fireworks.
var _papers := {}

func _init() -> void:
	for k in PARTS:
		slices.append([])
	_read_papers(["far_color", "far_glow", "near_color", "noise", "waves", "leaves"])
	var far := _look(Light.FAR)
	_dress(far, {color_map = "far_color", glow_map = "far_glow", waves = "waves"})
	var rows := FileAccess.get_file_as_bytes(HERE + "far.rows")
	far.set_shader_parameter("rows", ImageTexture.create_from_image(Image.create_from_data(rows.size() / 4, 1, false, Image.FORMAT_RF, rows)))
	var near := _look(Light.NEAR)
	_dress(near, {color_map = "near_color"})
	var stone := _look(Light.STONE)
	stone.set_shader_parameter("carved", true)
	for pair in [["", fine], ["_small", plain]]:
		_ground("far%s.mesh" % pair[0], far, WIDE, pair[1])
		_ground("near%s.mesh" % pair[0], near, AABB(), pair[1])
	_statue(stone)
	_terrace()
	_wood()
	_lamps()
	_cars()
	_birds()
	_people()
	_sky()
	_clouds()
	for i in 4:
		beams.append(_beams(i))
		fires.append(_fires(i))
	put("noise", _papers.noise)
	_papers.clear()

func put(key: String, value: Variant) -> void:
	for look in looks:
		look.set_shader_parameter(key, value)

func _look(code: String) -> ShaderMaterial:
	var it := Light.make(code)
	looks.append(it)
	return it

func _solid(mesh: Mesh, look: Material, layer := 1) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	it.material_override = look
	it.layers = layer
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(it)
	return it

## The pictures are large, so they are unpacked side by side.
func _read_papers(names: Array) -> void:
	var images := []
	images.resize(names.size())
	var work := func(k: int) -> void:
		var it := Image.load_from_file(ProjectSettings.globalize_path(HERE + names[k] + ".webp"))
		it.convert(Image.FORMAT_L8 if names[k] == "noise" else Image.FORMAT_RGBA8)
		it.generate_mipmaps()
		if k < 3:
			it.compress(Image.COMPRESS_S3TC)     # A quarter of the memory to read. Without it the picture stays as it is.
		images[k] = it
	var group := WorkerThreadPool.add_group_task(work, names.size(), -1, true)
	WorkerThreadPool.wait_for_group_task_completion(group)
	for k in names.size():
		_papers[names[k]] = ImageTexture.create_from_image(images[k])

func _unpack(name_: String) -> PackedByteArray:
	var raw := FileAccess.get_file_as_bytes(HERE + name_)
	return raw.slice(4).decompress(raw.decode_s32(0), FileAccess.COMPRESSION_ZSTD)

func _dress(look: ShaderMaterial, maps: Dictionary) -> void:
	for key in maps:
		look.set_shader_parameter(key, _papers[maps[key]])

func show_fine(yes: bool) -> void:
	for it in fine:
		it.visible = yes
	for it in plain:
		it.visible = not yes

func _ground(name_: String, look: ShaderMaterial, box: AABB, into: Array) -> void:
	var raw := _unpack(name_)
	var parts := raw.decode_s32(0)
	var at := 4 + 8 * parts
	for k in parts:
		var corners := raw.decode_s32(4 + 8 * k) * 12
		var turns := raw.decode_s32(8 + 8 * k) * 4
		var arrays := []
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX] = raw.slice(at, at + corners).to_vector3_array()
		arrays[Mesh.ARRAY_INDEX] = raw.slice(at + corners, at + corners + turns).to_int32_array()
		at += corners + turns
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
		var it := _solid(mesh, look)
		it.custom_aabb = box if box.has_volume() else _tile(mesh.get_aabb())
		into.append(it)
		if box.has_volume():
			slices[k].append(it)

## Each camera draws only the slices of the land that lie before it. A box round a slice is too wide to tell.
func show_slices(cameras: Dictionary) -> void:
	for k in PARTS:
		var way := TAU * (k + 0.5) / PARTS
		var seen := 0
		for i in cameras:
			if absf(angle_difference(way, cameras[i][0])) < cameras[i][1] + TAU / PARTS / 2 + 0.30:
				seen |= 2 << i
		for it in slices[k]:
			if it.layers != seen:
				it.layers = seen

func _tile(box: AABB) -> AABB:
	return AABB(Vector3(box.position.x, box.position.z, -box.end.y), Vector3(box.size.x, box.size.z, box.size.y))

func _statue(look: ShaderMaterial) -> void:
	var raw := _unpack("statue.mesh")
	var count := raw.decode_s32(0)
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = raw.slice(8, 8 + count * 12).to_vector3_array()
	var tones := PackedColorArray()
	tones.resize(count)
	for k in count:
		tones[k] = Color.hex(_swap(raw.decode_u32(8 + count * 12 + k * 4)))
	arrays[Mesh.ARRAY_COLOR] = tones
	arrays[Mesh.ARRAY_INDEX] = raw.slice(8 + count * 16).to_int32_array()
	# Fewer corners from farther away: each camera takes what it can tell apart.
	var carved := ImporterMesh.new()
	carved.add_surface(Mesh.PRIMITIVE_TRIANGLES, arrays)
	carved.generate_lods(60, 25, [])
	var it := _solid(carved.get_mesh(), look)
	var turn := deg_to_rad(FACING)
	var ahead := Vector3(sin(turn), 0, -cos(turn))
	it.transform = Transform3D(Basis(Vector3.UP.cross(ahead), Vector3.UP, ahead), Vector3(0, FEET, 0))

static func _swap(v: int) -> int:
	return (v & 255) << 24 | (v >> 8 & 255) << 16 | (v >> 16 & 255) << 8 | (v >> 24 & 255)

func _terrace() -> void:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	_block(tool, DECK, 684.0, 698.6, CONCRETE, 1.0, 0.45)
	_rail(tool, DECK, 698.6)
	_block(tool, WALK, 678.0, 691.8, CONCRETE, 1.0, 0.45)
	_rail(tool, WALK, 691.8)
	_block(tool, PLINTH, 698.0, 699.4, GRANITE.lightened(0.15), 1.08)
	_block(tool, PLINTH, 699.4, FEET - 0.9, GRANITE)
	_block(tool, PLINTH, FEET - 0.9, FEET, GRANITE.lightened(0.08), 0.94)
	# Down to the walk in front, and down the back to the lifts.
	for flight in [[Vector2(13.4, 1.8), Vector2(24.6, 3.6), 698.5, 691.8, 5.2], [Vector2(-11.4, 0.6), Vector2(-30.0, -3.0), 698.5, 686.0, 4.0], [Vector2(-6.0, 9.6), Vector2(-17.0, 5.4), 698.5, 690.5, 3.0], [Vector2(-9.5, -7.6), Vector2(-20.0, -13.6), 698.5, 689.5, 3.0]]:
		_stairs(tool, flight)
	# The way in to the chapel, at the back.
	_block(tool, [[-5.1, 0.6], [-4.8, -1.6], [-5.3, -1.7], [-5.6, 0.5]], 698.6, 701.6, Color("15131a"))
	_solid(tool.commit(), _look(Light.STONE))

func _face(tool: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, d: Vector3, color: Color) -> void:
	var n := (b - a).cross(c - a).normalized()
	for v in [a, b, c, a, c, d]:
		tool.set_color(color)
		tool.set_normal(n)
		tool.add_vertex(v)

func _outline(shape: Array, by := 1.0) -> PackedVector2Array:
	var line := PackedVector2Array()
	for p in shape:
		line.append(Vector2(p[0], -p[1]) * by)
	if Geometry2D.is_polygon_clockwise(line):
		line.reverse()
	return line

func _block(tool: SurfaceTool, shape: Array, low: float, high: float, color: Color, by := 1.0, dim := 0.12) -> void:
	var line := _outline(shape, by)
	for k in line.size():
		var a := line[k]
		var b := line[(k + 1) % line.size()]
		_face(tool, Vector3(a.x, low, a.y), Vector3(a.x, high, a.y), Vector3(b.x, high, b.y), Vector3(b.x, low, b.y), color.darkened(dim))
	for k in Geometry2D.triangulate_polygon(line):
		tool.set_color(color)
		tool.set_normal(Vector3.UP)
		tool.add_vertex(Vector3(line[k].x, high, line[k].y))

func _rail(tool: SurfaceTool, shape: Array, high: float) -> void:
	var line := _outline(shape)
	var inner := _outline(shape, 0.965)
	for k in line.size():
		var n := (k + 1) % line.size()
		var a := Vector3(line[k].x, high, line[k].y)
		var b := Vector3(line[n].x, high, line[n].y)
		var c := Vector3(inner[k].x, high, inner[k].y)
		var d := Vector3(inner[n].x, high, inner[n].y)
		var up := Vector3(0, 1.1, 0)
		_face(tool, a, a + up, b + up, b, CONCRETE.lightened(0.25))
		_face(tool, d, d + up, c + up, c, CONCRETE.lightened(0.1))
		_face(tool, a + up, c + up, d + up, b + up, CONCRETE.lightened(0.4))

func _stairs(tool: SurfaceTool, flight: Array) -> void:
	var a := Vector2(flight[0].x, -flight[0].y)
	var b := Vector2(flight[1].x, -flight[1].y)
	var side: Vector2 = (b - a).orthogonal().normalized() * flight[4] / 2
	var steps := 14
	for k in steps:
		var p := a.lerp(b, float(k) / steps)
		var q := a.lerp(b, (k + 1.0) / steps)
		var y := lerpf(flight[2], flight[3], (k + 0.5) / steps)
		var tone := CONCRETE.darkened(0.05 if k % 2 else 0.16)
		var box := [p - side, p + side, q + side, q - side]
		_face(tool, Vector3(box[0].x, y, box[0].y), Vector3(box[1].x, y, box[1].y), Vector3(box[2].x, y, box[2].y), Vector3(box[3].x, y, box[3].y), tone)
		for e in [[0, 3], [1, 2]]:
			var u: Vector2 = box[e[0]]
			var v: Vector2 = box[e[1]]
			_face(tool, Vector3(u.x, y - 5, u.y), Vector3(u.x, y + 0.9, u.y), Vector3(v.x, y + 0.9, v.y), Vector3(v.x, y - 5, v.y), CONCRETE.darkened(0.4))

## The trees round the terrace stand on their own. Each has a place, a width, a shade and its share of sun.
func _wood() -> void:
	var list := FileAccess.get_file_as_bytes(HERE + "wood.list").to_float32_array()
	var look := _look(Light.CROWN)
	look.set_shader_parameter("leaves", _papers.leaves)
	wood = _many(QuadMesh.new(), look, list.size() / 8)
	for k in list.size() / 8:
		var it := list.slice(k * 8, k * 8 + 8)
		wood.multimesh.set_instance_transform(k, Transform3D(Basis().scaled(Vector3.ONE * it[3]), Vector3(it[0], it[1], it[2])))
		wood.multimesh.set_instance_color(k, Color(it[4], it[5], it[7]))
	wood.custom_aabb = AABB(Vector3(-165, 380, -165), Vector3(330, 340, 330))

func _lamps() -> void:
	var raw := _unpack("lamps.mesh")
	var look := _look(Light.LAMP)
	var total := (raw.size() - 64) / 16
	var at := 0
	for part in 16:
		var count := raw.decode_s32(4 * part)
		var tones := PackedColorArray()
		tones.resize(count)
		for k in count:
			tones[k] = Color.hex(_swap(raw.decode_u32(64 + total * 12 + (at + k) * 4)))
		var arrays := []
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX] = raw.slice(64 + at * 12, 64 + (at + count) * 12).to_vector3_array()
		arrays[Mesh.ARRAY_COLOR] = tones
		at += count
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_POINTS, arrays)
		var it := _solid(mesh, look)
		it.custom_aabb = WIDE
		slices[part].append(it)

func _cars() -> void:
	var list := FileAccess.get_file_as_bytes(HERE + "cars.list").to_float32_array()
	var from := PackedVector3Array()
	var to := PackedFloat32Array()
	var run := PackedVector2Array()
	for k in range(0, list.size(), 8):
		from.append(Vector3(list[k], list[k + 1], list[k + 2]))
		to.append_array([list[k + 3], list[k + 4], list[k + 5]])
		run.append(Vector2(list[k + 6], list[k + 7]))
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = from
	arrays[Mesh.ARRAY_TEX_UV] = run
	arrays[Mesh.ARRAY_CUSTOM0] = to
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_POINTS, arrays, [], {}, Mesh.ARRAY_CUSTOM_RGB_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT)
	_solid(mesh, _look(Light.CAR)).custom_aabb = WIDE

func _birds() -> void:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for v in [Vector3(-1.25, 0, -0.25), Vector3(0, 0, 0.35), Vector3(0, 0, -0.15), Vector3(1.25, 0, -0.25), Vector3(0, 0, -0.15), Vector3(0, 0, 0.35), Vector3(0.1, 0, 0.3), Vector3(-0.1, 0, 0.3), Vector3(0, 0, -0.75)]:
		tool.add_vertex(v)
	var birds := _many(tool.commit(), _look(Light.BIRD), 9)
	var dice := RandomNumberGenerator.new()
	dice.seed = 8
	for k in 9:
		birds.multimesh.set_instance_transform(k, Transform3D())
		birds.multimesh.set_instance_custom_data(k, Color(dice.randf(), dice.randf(), dice.randf(), dice.randf()))
	birds.custom_aabb = AABB(Vector3(-100, 680, -100), Vector3(200, 80, 200))

func _people() -> void:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for part in [[0.27, 0.17, 0.0, 1.42], [0.12, 0.12, 1.43, 1.74]]:
		var c := [Vector2(-part[0], -part[1]), Vector2(part[0], -part[1]), Vector2(part[0], part[1]), Vector2(-part[0], part[1])]
		for k in 4:
			var a: Vector2 = c[k]
			var b: Vector2 = c[(k + 1) % 4]
			_face(tool, Vector3(a.x, part[2], a.y), Vector3(a.x, part[3], a.y), Vector3(b.x, part[3], b.y), Vector3(b.x, part[2], b.y), Color.WHITE)
		_face(tool, Vector3(c[0].x, part[3], c[0].y), Vector3(c[1].x, part[3], c[1].y), Vector3(c[2].x, part[3], c[2].y), Vector3(c[3].x, part[3], c[3].y), Color.WHITE)
	var dice := RandomNumberGenerator.new()
	dice.seed = 5
	var spots := []
	var deck := _outline(DECK, 0.92)
	var walk := _outline(WALK, 0.96)
	var plinth := _outline(PLINTH, 1.25)
	while spots.size() < 170:
		var p := Vector2(dice.randf_range(-13, 50), dice.randf_range(-13, 13))
		if Geometry2D.is_point_in_polygon(p, deck) and not Geometry2D.is_point_in_polygon(p, plinth):
			spots.append(Vector3(p.x, 698.6, p.y))
		elif Geometry2D.is_point_in_polygon(p, walk):
			spots.append(Vector3(p.x, 691.8, p.y))
	people = _many(tool.commit(), _look(Light.PEOPLE), spots.size())
	for k in spots.size():
		people.multimesh.set_instance_transform(k, Transform3D(Basis(Vector3.UP, dice.randf() * TAU).scaled(Vector3.ONE * dice.randf_range(0.9, 1.08)), spots[k]))
		people.multimesh.set_instance_color(k, Color.from_hsv(dice.randf(), dice.randf() * 0.75, dice.randf_range(0.15, 0.95)))
		people.multimesh.set_instance_custom_data(k, Color(dice.randf(), 0, 0))
	people.custom_aabb = AABB(Vector3(-16, 688, -16), Vector3(70, 16, 32))

func _many(mesh: Mesh, look: Material, count: int, layer := 1) -> MultiMeshInstance3D:
	var it := MultiMeshInstance3D.new()
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.use_colors = true
	many.use_custom_data = true
	many.mesh = mesh
	many.instance_count = count
	it.multimesh = many
	it.material_override = look
	it.layers = layer
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(it)
	return it

func _sky() -> void:
	var look := _look(Light.SKY)
	look.render_priority = -100     # After the land, before all that glows.
	var mesh := QuadMesh.new()
	_solid(mesh, look).custom_aabb = AABB(Vector3.ONE * -1e5, Vector3.ONE * 2e5)

func _clouds() -> void:
	var look := _look(Light.CLOUD)
	look.render_priority = -1
	clouds = _many(QuadMesh.new(), look, 15)
	var dice := RandomNumberGenerator.new()
	dice.seed = 3
	for k in 15:
		var wide := dice.randf_range(170, 330)
		var place := Vector3(dice.randf_range(-600, 600), dice.randf_range(540, 668), dice.randf_range(-420, 420))
		if absf(place.z) < 90:
			place.y = minf(place.y, 610)
		clouds.multimesh.set_instance_transform(k, Transform3D(Basis().scaled(Vector3(wide, wide * 0.34, 1)), place))
	clouds.custom_aabb = AABB(Vector3(-900, 480, -600), Vector3(1800, 300, 1200))

## Four searchlights for one window. They lean in and cross high above the head.
func _beams(lane: int) -> Array:
	var result := []
	var mesh := PlaneMesh.new()
	mesh.size = Vector2(2, 1)
	mesh.subdivide_depth = 6
	for k in 4:
		var look := _look(Light.BEAM)
		look.set_shader_parameter("which", k)
		var it := _solid(mesh, look, 2 << lane)
		it.custom_aabb = AABB(Vector3(-400, -20, -400), Vector3(800, 600, 800))
		result.append(it)
	return result

## `reach` is how far its far end leans out, `swing` how far to the side.
func aim(lane: int, k: int, power: float, reach: float, swing: float) -> void:
	var it: MeshInstance3D = beams[lane][k]
	it.visible = power > 0.01
	(it.material_override as ShaderMaterial).set_shader_parameter("much", power)
	var way := (k + 0.5) * TAU / 4 + 0.16
	var out := Vector3(sin(way), 0, -cos(way))
	var top := Vector3(0, lerpf(235.0, 620.0, clampf(reach / 200.0, 0.0, 1.0)), 0) + out * reach + out.cross(Vector3.UP) * swing
	it.transform = Transform3D(Basis(Vector3.RIGHT, top, Vector3.BACK), Vector3(0, 700, 0) + out * 16.0)

func _fires(lane: int) -> MultiMeshInstance3D:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for k in 150:
		var y := 1.0 - 2.0 * (k + 0.5) / 150
		var a := k * 2.39996
		var way := Vector3(cos(a) * sqrt(1 - y * y), y, sin(a) * sqrt(1 - y * y))
		for uv in [Vector2(0, 0), Vector2(1, 0), Vector2(1, 1), Vector2(0, 0), Vector2(1, 1), Vector2(0, 1)]:
			tool.set_normal(way)
			tool.set_uv(uv)
			tool.add_vertex(way)
	var it := _many(tool.commit(), _look(Light.SPARK), BURSTS, 2 << lane)
	it.custom_aabb = AABB(Vector3.ONE * -9000, Vector3.ONE * 18000)
	for k in BURSTS:
		it.multimesh.set_instance_custom_data(k, Color(-1, 0, 0))
	return it
