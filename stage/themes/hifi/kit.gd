extends RefCounted
## Builds one machine out of many solids, with one surface for each material, so that it is a few draw calls.

static var _looks := {}
static var _molds := {}
static var _slabs := {}
const FAR := 8.0          ## A color holds offsets up to half of this each way.
var parts := {}           ## Material -> [corners, normals, colors, picture places, triangles].
var away := Vector3.ZERO  ## Where the next parts go when the machine comes apart.

## Add a shape to the surface of one material. All shapes are made here. Those of the engine have to be read
## back from the graphics card, which takes a hundred times as long.
func put(name_: String, from: Array, at := Vector3.ZERO, turn := Vector3.ZERO, size := Vector3.ONE) -> void:
	var spots: PackedVector3Array = from[Mesh.ARRAY_VERTEX]
	var to: Array = parts.get_or_add(name_, [PackedVector3Array(), PackedVector3Array(), PackedColorArray(), PackedVector2Array(), PackedInt32Array()])
	var first: int = to[0].size()
	var way := Transform3D(Basis.from_euler(turn) * Basis.from_scale(size), at)
	var tags := PackedColorArray()
	tags.resize(spots.size())
	tags.fill(Color(away.x / FAR + 0.5, away.y / FAR + 0.5, away.z / FAR + 0.5, 0.0))
	var places: PackedVector2Array = from[Mesh.ARRAY_TEX_UV] if from[Mesh.ARRAY_TEX_UV] else PackedVector2Array()
	places.resize(spots.size())
	to[0].append_array(way * spots)
	to[1].append_array(Transform3D(Basis.from_euler(turn) * Basis.from_scale(Vector3.ONE / size), Vector3.ZERO) * from[Mesh.ARRAY_NORMAL])
	to[2].append_array(tags)
	to[3].append_array(places)
	var order: PackedInt32Array = from[Mesh.ARRAY_INDEX].duplicate()
	for k in order.size():
		order[k] += first
	to[4].append_array(order)

func whole() -> ArrayMesh:
	var mesh := ArrayMesh.new()
	for name_ in parts:
		var arrays := []
		arrays.resize(Mesh.ARRAY_MAX)
		for pair in [[Mesh.ARRAY_VERTEX, 0], [Mesh.ARRAY_NORMAL, 1], [Mesh.ARRAY_COLOR, 2], [Mesh.ARRAY_TEX_UV, 3], [Mesh.ARRAY_INDEX, 4]]:
			arrays[pair[0]] = parts[name_][pair[1]]
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
		mesh.surface_set_name(mesh.get_surface_count() - 1, name_)
	return mesh

## An instance of the machine called `name_`, which `build` puts together the first time, on paper of one
## color. `own` replaces materials by name.
static func solid(parent: Node3D, tone: Color, name_: String, build: Callable, own := {}) -> MeshInstance3D:
	if not _molds.has(name_):
		var kit := new()
		build.call(kit)
		_molds[name_] = kit.whole()
	var it := MeshInstance3D.new()
	it.mesh = _molds[name_]
	for k in it.mesh.get_surface_count():
		var part: String = it.mesh.surface_get_name(k)
		it.set_surface_override_material(k, own[part] if own.has(part) else look(part, tone))
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(it)
	return it

## A box with round edges. The edges catch the studio's lamps, which is most of what makes it a photograph.
static func slab(size: Vector3, r := 0.06) -> Array:
	r = minf(r, size[size.min_axis_index()] / 2)
	var model := _corners(1 if r < 0.02 else 2 if r < 0.05 else 3)
	var core := size / 2 - Vector3.ONE * r
	var ends: PackedVector3Array = model[0]
	var normals: PackedVector3Array = model[1]
	var spots := PackedVector3Array()
	spots.resize(ends.size())
	for k in ends.size():
		spots[k] = ends[k] * core + normals[k] * r
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = spots
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_INDEX] = model[2]
	return arrays

## What all boxes share whose edges turn in so many steps: for each point the corner of the box that it is
## near, the way it faces, and the triangles.
static func _corners(steps: int) -> Array:
	if _slabs.has(steps):
		return _slabs[steps]
	var ends := PackedVector3Array()
	var normals := PackedVector3Array()
	var order := PackedInt32Array()
	var across := steps * 2 + 2
	for axis in 3:
		var one := (axis + 1) % 3
		var two := (axis + 2) % 3
		for side: float in [-1.0, 1.0]:
			var n := ends.size()
			for a in across:
				for b in across:
					# Out from the edge of the flat middle, in steps, to the edge of the box.
					var out := Vector3.ZERO
					out[axis] = side
					out[one] = -1.0 + float(a) / steps if a <= steps else float(a - steps - 1) / steps
					out[two] = -1.0 + float(b) / steps if b <= steps else float(b - steps - 1) / steps
					var end := Vector3.ZERO
					end[axis] = side
					end[one] = -1.0 if a <= steps else 1.0
					end[two] = -1.0 if b <= steps else 1.0
					ends.append(end)
					normals.append(out.normalized())
			for a in across - 1:
				for b in across - 1:
					var k := n + a * across + b
					order.append_array([k, k + across, k + 1, k + 1, k + across, k + across + 1] if side < 0 else [k, k + 1, k + across, k + 1, k + across + 1, k + across])
	_slabs[steps] = [ends, normals, order]
	return _slabs[steps]

static func card(wide: float, high: float) -> Array:
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = PackedVector3Array([Vector3(-wide, high, 0) / 2, Vector3(wide, high, 0) / 2, Vector3(-wide, -high, 0) / 2, Vector3(wide, -high, 0) / 2])
	arrays[Mesh.ARRAY_NORMAL] = PackedVector3Array([Vector3.BACK, Vector3.BACK, Vector3.BACK, Vector3.BACK])
	arrays[Mesh.ARRAY_TEX_UV] = PackedVector2Array([Vector2.ZERO, Vector2.RIGHT, Vector2.DOWN, Vector2.ONE])
	arrays[Mesh.ARRAY_INDEX] = PackedInt32Array([0, 1, 2, 1, 3, 2])
	return arrays

static func rod(r: float, long: float, sides := 20) -> Array:
	return can(r, r, long, sides)

static func can(top: float, bottom: float, long: float, sides := 28, lid := true) -> Array:
	var out := Vector2(long, bottom - top).normalized()
	var line := [[Vector2(top, long / 2), out], [Vector2(bottom, -long / 2), out], [Vector2(bottom, -long / 2), Vector2.UP], [Vector2(0, -long / 2), Vector2.UP]]
	if lid:
		line = [[Vector2(0, long / 2), Vector2.DOWN], [Vector2(top, long / 2), Vector2.DOWN]] + line
	return lathe(line, sides)

static func ball(r: float) -> Array:
	return pill(r, r * 2, 28, 7)

static func pill(r: float, long: float, sides := 12, steps := 3) -> Array:
	var line := []
	for n in steps * 2 + 2:
		var way := Vector2.from_angle(PI / 2 * (1.0 - float(n if n <= steps else n - 1) / steps))
		line.append([way * r + Vector2(0, (long / 2 - r) * (1 if n <= steps else -1)), way])
	return lathe(line, sides)

static func ring(inner: float, outer: float, sides := 40) -> Array:
	var line := []
	for n in 11:
		var way := Vector2.from_angle(PI / 2 - TAU * n / 10)
		line.append([Vector2((inner + outer) / 2, 0) + way * (outer - inner) / 2, way])
	return lathe(line, sides)

## Turn an outline round the upright axis. It runs from the top down, as [[how far out, how high], [the way it faces]].
static func lathe(line: Array, sides: int) -> Array:
	var round_ := PackedVector3Array()
	for k in sides + 1:
		round_.append(Vector3(sin(TAU * k / sides), 0, cos(TAU * k / sides)))
	var spots := PackedVector3Array()
	var normals := PackedVector3Array()
	var order := PackedInt32Array()
	for n in line.size():
		var spot: Vector2 = line[n][0]
		var way: Vector2 = line[n][1]
		spots.append_array(Transform3D(Basis.from_scale(Vector3.ONE * spot.x), Vector3(0, spot.y, 0)) * round_)
		normals.append_array(Transform3D(Basis.from_scale(Vector3.ONE * way.x), Vector3(0, way.y, 0)) * round_)
		if n > 0 and spot != line[n - 1][0]:
			for k in range(n * (sides + 1), n * (sides + 1) + sides):
				var up := k - sides - 1
				order.append_array([up, up + 1, k, up + 1, k + 1, k])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = spots
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_INDEX] = order
	return arrays

## Everything solid. The studio is worked out here and not taken from a sky: a wide soft lamp overhead, two
## upright ones in front, two behind for the rims, and the colored paper below. The reflections slide over
## flat faces when a machine turns, as they do in a photograph.
const GLOSS := """shader_type spatial;
render_mode unshaded;
uniform vec3 body : source_color; uniform vec3 paper : source_color; uniform float rough; uniform float metal; uniform bool spun; uniform float apart;
varying vec3 spot; varying vec3 out_;
void vertex() {
	spot = mat3(MODEL_MATRIX) * VERTEX / length(MODEL_MATRIX[0].xyz);
	out_ = mat3(MODEL_MATRIX) * NORMAL;
	VERTEX += (COLOR.rgb - .5) * 8. * apart * (1. - COLOR.a);
}
float pane(vec2 p, vec2 mid, vec2 half_, float blur) {
	vec2 d = abs(p - mid) - half_;
	float w = .05 + blur * 1.6;
	return smoothstep(w, -w, d.x) * smoothstep(w, -w, d.y);
}
vec3 studio(vec3 d, float blur) {
	vec3 c = mix(vec3(.05), vec3(.26, .27, .30), smoothstep(-.3, 1., d.y));
	c = mix(c, paper * .55, smoothstep(.05, -.45, d.y));
	if (d.y > .02) c += 1.7 * pane(d.xz / d.y, vec2(-.1, .75), vec2(1.7, .55), blur);
	if (d.z > .02) c += 1.25 * pane(d.xy / d.z, vec2(-1.05, .35), vec2(.28, 1.3), blur) + .7 * pane(d.xy / d.z, vec2(1.25, .3), vec2(.10, 1.2), blur);
	c += 1.9 * smoothstep(.25 + rough * .3, .55 + rough * .3, abs(d.x)) / (1. + 3. * (blur - rough)) * smoothstep(.0, -.35, d.z) * step(-.2, d.y);
	return c;
}
void fragment() {
	vec3 n = normalize(out_) * (FRONT_FACING ? 1. : -1.);
	vec3 v = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.)).xyz);
	// Where a surface turns within one point of the screen, its reflections run together, as in a photograph.
	float blur = rough + min(1., 1.3 * length(fwidth(n)));
	vec3 d = normalize(reflect(-v, n) + spot * .22);
	float edge = pow(1. - clamp(dot(n, v), .12, 1.), 5.) / (1. + 3. * (blur - rough));
	vec3 shine = mix(vec3(.05 + .75 * edge), body, metal);
	float day = .30 + .55 * max(0., dot(n, normalize(vec3(-.35, .75, .6)))) ;
	ALBEDO = body * (1. - metal) * day + shine * studio(d, blur);
	if (spun) {
		// Turned metal gleams along two lines through its middle.
		vec2 p = UV - .5; float a = atan(p.y, p.x);
		if (length(p) > .5) discard;
		ALBEDO = body * (.34 + .75 * pow(abs(cos(a - .8)), 7.) + .35 * pow(abs(cos(a + .75)), 12.)) * (.94 + .06 * sin(length(p) * 190.));
	}
	ALBEDO = min(ALBEDO, vec3(1.));  // Or the edges of thin chrome would sparkle.
"""+SMOKE+"""}"""
const SMOKE := "	ALPHA = clamp(.30 + dot(ALBEDO, vec3(.5)), 0., 1.);\n"

static func look(name_: String, paper := Color.BLACK) -> Material:
	var key := name_ + paper.to_html()
	if not _looks.has(key):
		_looks[key] = {
			black = gloss(Color(0.05, 0.05, 0.06), 0.10, 0.0, paper),
			matte = gloss(Color(0.10, 0.10, 0.11), 0.80, 0.0, paper),
			cone = gloss(Color(0.16, 0.16, 0.17), 0.50, 0.0, paper, "cone"),
			satin = gloss(Color(0.86, 0.87, 0.90), 0.42, 0.85, paper),
			spun = gloss(Color(0.92, 0.93, 0.96), 0.4, 1.0, paper, "spun"),
			chrome = gloss(Color(0.97, 0.98, 1.0), 0.04, 1.0, paper),
			own = gloss(paper, 0.15, 0.0, paper),
			smoke = gloss(Color(0.03, 0.03, 0.04), 0.05, 0.0, paper, "clear"),
			paper = lamp(Color.WHITE),
			ink = gloss(Color(0.04, 0.04, 0.05), 0.9, 0.0, paper),
			red = gloss(Color(1.0, 0.10, 0.06), 0.3, 0.0, paper),
			board = gloss(Color(0.55, 0.30, 0.10), 0.5, 0.0, paper),
			copper = gloss(Color(0.90, 0.48, 0.25), 0.3, 1.0, paper),
		}[name_]
	return _looks[key]

## How far the machines on paper of this color have come apart, from 0 to 1.
static func spread(paper: Color, apart: float) -> void:
	for name_ in ["black", "matte", "cone", "satin", "spun", "chrome", "own", "smoke", "ink", "red", "board", "copper"]:
		(look(name_, paper) as ShaderMaterial).set_shader_parameter("apart", apart)

## What is inside: a board with chips, cans and a coil, `wide` by `high`.
func innards(wide: float, high: float, z: float) -> void:
	put("board", slab(Vector3(wide, high, 0.05), 0.01), Vector3(0, 0, z))
	for n in 26:
		var spot := Vector3((fposmod(n * 0.618, 1.0) - 0.5) * wide * 0.92, (fposmod(n * 0.381 + 0.2, 1.0) - 0.5) * high * 0.84, z)
		match n % 4:
			0: put("ink", slab(Vector3(0.36, 0.16, 0.08), 0.015), spot + Vector3(0, 0, 0.06))
			1: put("chrome", rod(0.07, 0.24, 14), spot + Vector3(0, 0, 0.14), Vector3(PI / 2, 0, 0))
			2: put("own", rod(0.09, 0.30, 14), spot + Vector3(0, 0, 0.17), Vector3(PI / 2, 0, 0))
			3: put("copper", ring(0.05, 0.11, 16), spot + Vector3(0, 0, 0.06), Vector3(PI / 2, 0, 0))

## The studio's surface in its three kinds. A cone shows both its sides, and smoke lets light through.
static func studio(kind := "") -> String:
	if kind == "cone":
		return studio().replace("render_mode unshaded;", "render_mode unshaded, cull_disabled;")
	return GLOSS if kind == "clear" else GLOSS.replace(SMOKE, "")

static func gloss(body: Color, rough: float, much: float, paper: Color, kind := "") -> ShaderMaterial:
	var it := shader(studio(kind))
	for pair in [["body", body], ["paper", paper], ["rough", rough], ["metal", much], ["spun", kind == "spun"]]:
		it.set_shader_parameter(pair[0], pair[1])
	return it

## Something that shines by itself, whatever the studio does.
const LAMP := """shader_type spatial;
render_mode unshaded;
uniform vec3 body : source_color;
void fragment() {
	ALBEDO = body;
}"""
static func lamp(color: Color) -> ShaderMaterial:
	var it := shader(LAMP)
	it.set_shader_parameter("body", color)
	return it

## Solids are cut off at the edge of their own `page`, as a picture is.
const CROP := """instance uniform vec4 page = vec4(-9., -9., 9., 9.);
void fragment() {
	if (SCREEN_UV.x < page.x || SCREEN_UV.y < page.y || SCREEN_UV.x > page.z || SCREEN_UV.y > page.w) discard;"""

static func shader(code: String) -> ShaderMaterial:
	if not _looks.has(code):
		_looks[code] = Shader.new()
		_looks[code].code = code.replace("void fragment() {", CROP) if code.begins_with("shader_type spatial") else code
	var it := ShaderMaterial.new()
	it.shader = _looks[code]
	return it

const PRINT := """shader_type spatial;
render_mode unshaded;
uniform sampler2D picture : source_color, filter_linear_mipmap_anisotropic;
void fragment() {
	vec4 c = texture(picture, UV);
	ALBEDO = c.rgb;
	ALPHA = c.a;
}"""
## A face of a machine: painted once at `size` points, then kept as a picture that shrinks well.
static func face(host: Node, name_: String, size: Vector2i, painter: Callable) -> ShaderMaterial:
	if _looks.has(name_):
		return _looks[name_]
	var view := SubViewport.new()
	view.size = size
	view.disable_3d = true
	view.transparent_bg = true
	view.render_target_update_mode = SubViewport.UPDATE_ONCE
	var canvas := Control.new()
	canvas.size = size
	canvas.draw.connect(painter.bind(canvas))
	view.add_child(canvas)
	host.add_child(view)
	var it := shader(PRINT)
	it.set_shader_parameter("picture", view.get_texture())
	_looks[name_] = it
	_keep(view, it, name_)
	return it

static func _keep(view: SubViewport, look_: ShaderMaterial, name_: String) -> void:
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	if not is_instance_valid(view):  # The theme has closed already. Paint it again next time.
		_looks.erase(name_)
		return
	var picture := view.get_texture().get_image()
	picture.generate_mipmaps()
	look_.set_shader_parameter("picture", ImageTexture.create_from_image(picture))
	view.queue_free()
