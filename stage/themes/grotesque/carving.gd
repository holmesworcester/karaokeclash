extends RefCounted
## The carvings that sculpt.py made, and the light on them. All of it is worked out in the measure of
## one window: the height of the window is 1, x starts in its middle and y at its top.

## A soft cloud behind each line of words, and an eye close by, for each window by itself. The camera has none, so that windows look alike.
const CLOUD := """
uniform vec4 rows[4]; uniform vec4 veil;                     // Where the lines of words are: middle and half size. How much each shows.
float page(vec2 p) {
	float open = 1.;
	for (int k = 0; k < 4; k++) {
		vec2 d = max(abs(vec2(p.x, -p.y) - rows[k].xy) - rows[k].zw, 0.) * vec2(2.3, 1.);
		open *= 1. - veil[k] * smoothstep(.105, .0, length(d));
	}
	return 1. - open;
}
"""
const NEAR := CLOUD + """
uniform vec3 home; uniform float tall; uniform float wide;   // Where the window is in the world.
varying vec2 shown;
vec4 near(vec3 w) {
	vec2 mid = home.xy - vec2(0., .55 * tall);
	return vec4(mid + (w.xy - mid) * (1. + (w.z - home.z) / tall * .34), w.z, 1.);
}
bool outside(vec2 p) { return p.y < -.996 || p.y > -.004 || abs(p.x) > wide * .5 - .004; }
"""
const PUT := "vec4 to = near(%s); shown = (to.xy - home.xy) / tall; POSITION = PROJECTION_MATRIX * VIEW_MATRIX * to;"
const SKIN := """shader_type spatial;
render_mode unshaded, cull_front, shadows_disabled;
uniform sampler2D grain : repeat_enable, filter_linear_mipmap;
""" + NEAR + """
uniform vec3 key_at; uniform float key; uniform vec3 key_tone;
uniform vec3 tone; uniform float glass; uniform bool oak; uniform float leak; uniform float t;
instance uniform vec4 key_a; instance uniform vec4 key_b; instance uniform vec4 sky_a; instance uniform vec4 sky_b;  // How much each of the eight baked shadows counts.
instance uniform vec4 pose;                   // Jaw, left lid, right lid, brow.
instance uniform vec4 look;                   // Eyes sideways and up, how hard he pulls, how far a breeze goes.
instance uniform vec4 eye; instance uniform vec4 jaw;  // Where the eyes are. The jaw's hinge, how far it closes, and how far the eyes pop.
instance uniform float dull; instance uniform float glow; instance uniform float awake; instance uniform float seed; instance uniform float lens; instance uniform float weave = 1.1;
varying vec3 at; varying vec3 spot; varying vec3 n; varying vec3 own_n; varying vec2 seen; varying vec4 more; varying vec3 ball; varying float veiled;
vec2 spin(vec2 v, float a) { return vec2(v.x * cos(a) - v.y * sin(a), v.x * sin(a) + v.y * cos(a)); }
void vertex() {
	vec3 p = VERTEX; n = NORMAL; more = CUSTOM2; ball = vec3(0.);
	int part = int(CUSTOM2.w * 255. + .5);
	if (part == 0) {
		vec4 move = CUSTOM3;
		float a = move.x * (pose.x * (jaw.z + .27) - jaw.z);
		p.yz = spin(p.yz - jaw.xy, a) + jaw.xy; n.yz = spin(n.yz, a);
		p.y += move.y * pose.w * .045; p.z += move.y * abs(pose.w) * .02;
		p.x += sign(p.x) * move.z * look.z * .10; p.z -= move.z * look.z * .02;
		p.xy += move.w * look.w * vec2(sin(t * 1.7 + p.y * 7. + seed), cos(t * 1.3 + p.x * 6.)) * .035;
		p.z += move.w * look.w * sin(t * 2.1 + p.x * 5. + p.y * 4.) * .06;
	} else {
		vec3 c = vec3(part % 2 == 1 ? eye.x : -eye.x, eye.yz);
		float open = part % 2 == 1 ? pose.y : pose.z;
		vec3 q = (p - c) * (1. + jaw.w * .30) + vec3(0., 0., jaw.w * eye.w * .5);
		ball = (p - c) / eye.w;
		float a = part < 3 ? -look.y : part < 5 ? mix(.22, -.92, open) : mix(.22, .60, open);
		q.yz = spin(q.yz, a); n.yz = spin(n.yz, a);
		if (part < 3) { q.xz = spin(q.xz, -look.x); n.xz = spin(n.xz, -look.x); q.x *= lens; }
		p = c + q;
		more.w = part < 3 ? 1. : .5;
	}
	spot = p; own_n = n;
	vec3 w = (MODEL_MATRIX * vec4(p, 1.)).xyz;
	at = (w - home) / tall * vec3(1., -1., 1.);
	mat3 turn = mat3(normalize(MODEL_MATRIX[0].xyz), normalize(MODEL_MATRIX[1].xyz), normalize(MODEL_MATRIX[2].xyz));
	seen = vec2(dot(CUSTOM0, key_a) + dot(CUSTOM1, key_b), dot(CUSTOM0, sky_a) + dot(CUSTOM1, sky_b));
	n = turn * n;
	""" + PUT % "w" + """
	veiled = page(shown);
}
void fragment() {
	if (outside(shown)) discard;
	vec3 side = abs(normalize(own_n)); side = pow(side, vec3(4.)); side /= side.x + side.y + side.z;
	vec3 a = texture(grain, spot.xy * weave + seed).rgb; vec3 b = texture(grain, spot.zy * weave + seed + .4).rgb;
	vec3 g = mix(a, b, side.x);
	vec2 bump = (g.rg - .5) * (oak ? 1.0 : .85);
	vec3 m = normalize(normalize(n) + vec3(bump.x * (1. - side.x), bump.y, bump.x * side.x) * vec3(1., -1., 1.));
	vec3 l = (key_at - at) * vec3(1., -1., 1.); float far = length(l); l /= far;
	float deep = smoothstep(.05, .75, more.x);
	float worn = more.y - .5;
	float body = (oak ? .62 : .90) * (.62 + .76 * g.b) * mix(.30, 1., deep) * (1. + clamp(worn, -.35, .35) * (oak ? 1.5 : .8));
	body *= 1. - dull;
	vec3 skin = body * (oak ? vec3(1., .76, .52) : vec3(1., .95, .84));
	float lit = max(0., dot(m, l)) * seen.x * key / (.86 + far * far * 2.2) * mix(.62, 1., awake);
	float sky = max(0., dot(m, normalize(vec3(-.35, .8, .5))) * .8 + .2) * seen.y * glass;
	vec3 c = skin * (key_tone * lit + tone * sky * .46 + tone * (.07 + .15 * awake) * more.x);
	vec3 h = normalize(l + vec3(0., 0., 1.));
	c += (oak ? .55 : .10) * key_tone * pow(max(0., dot(m, h)), oak ? 26. : 12.) * seen.x * key / (.8 + far * far * 3.) * deep;
	// The light that breaks in behind it catches the edges. Whatever is awake has a light inside.
	c += tone * pow(1. - max(0., m.z), 2.) * leak * 1.1 * more.x;
	vec2 gullet = (spot.xy + vec2(0., .36)) * vec2(1., 1.3);
	float ember = exp(-dot(gullet, gullet) * 42.);
	c = mix(c, tone * (.025 + 1.5 * glow * ember) + .5 * glow * ember * ember, more.z * .94);
	if (more.w > .9) {
		c = c * 1.35 + tone * .05 * awake;
		// A drilled pupil, with a light at the bottom of it.
		float r = length(ball.xy) + step(ball.z, 0.);
		c *= 1. - .93 * smoothstep(.47, .42, r);
		c += (tone * 1.3 + .45) * awake * smoothstep(.25, .10, r);
	}
	c = pow(1. - exp(-c * 1.5), vec3(1.18));      // Bright stone turns pale, it does not burn out.
	// Dim behind the words.
	c = mix(c, c * .24 + tone * .02, veiled);
	ALBEDO = pow(c, vec3(2.2));
}"""

static var _index := {}
static var _meshes := {}
static var _raw := {}
static var _waiting := {}      ## Name -> all that will wear it.
static var _skin: Shader
static var _grains := {}
static var _lights: Array[Vector3] = []

static func about(name_: String) -> Variant:
	if _index.is_empty():
		_index = JSON.parse_string(FileAccess.get_file_as_string("res://themes/grotesque/carvings/index.json"))
	return _index[name_]

static func unpack(name_: String) -> PackedByteArray:
	if not _raw.has(name_):
		_raw[name_] = FileAccess.get_file_as_bytes("res://themes/grotesque/carvings/%s.bin" % name_).decompress(int(about(name_).size), FileAccess.COMPRESSION_DEFLATE)
	return _raw[name_]

## Points, normals, eight shadows, hollows and parts, and what moves with what: one block after another.
static func mesh(name_: String) -> ArrayMesh:
	if _meshes.has(name_):
		return _meshes[name_]
	var it: Dictionary = about(name_)
	var n := int(it.points)
	var raw := unpack(name_)
	_raw.erase(name_)
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = raw.slice(0, n * 12).to_vector3_array()
	parts[Mesh.ARRAY_NORMAL] = raw.slice(n * 12, n * 24).to_vector3_array()
	var kinds := 0
	for k in 4:
		parts[Mesh.ARRAY_CUSTOM0 + k] = raw.slice(n * (24 + 4 * k), n * (28 + 4 * k))
		kinds |= Mesh.ARRAY_CUSTOM_RGBA8_UNORM << (Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT + k * Mesh.ARRAY_FORMAT_CUSTOM_BITS)
	var from := n * 40 + int(it.faces) * 12
	parts[Mesh.ARRAY_INDEX] = raw.slice(n * 40, from).to_int32_array()
	# Coarser nets of the same points, for when it is small on the screen. Triangles finer than a pixel cost the most.
	var nets := {}
	for net in it.nets:
		nets[float(net[0])] = raw.slice(from, from + int(net[1]) * 12).to_int32_array()
		from += int(net[1]) * 12
	var made := ArrayMesh.new()
	made.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts, [], nets, kinds)
	_meshes[name_] = made
	return made

## A step towards the next carving that somebody waits for: unpack it, or make it. One in each frame, so
## that the picture never stops.
static func fetch() -> bool:
	if _waiting.is_empty():
		return false
	var name_: String = _waiting.keys()[0]
	if not _raw.has(name_):
		unpack(name_)
		return true
	for it in _waiting[name_]:
		if is_instance_valid(it):
			it.mesh = mesh(name_)
	_waiting.erase(name_)
	return true

static func grain(name_: String) -> ImageTexture:
	if not _grains.has(name_):
		var picture := Image.load_from_file(ProjectSettings.globalize_path("res://themes/grotesque/%s.webp" % name_))
		picture.generate_mipmaps()
		_grains[name_] = ImageTexture.create_from_image(picture)
	return _grains[name_]

## One skin for everything in a window.
static func skin() -> ShaderMaterial:
	if not _skin:
		_skin = Shader.new()
		_skin.code = SKIN
	var look := ShaderMaterial.new()
	look.shader = _skin
	return look

## Shadows were baked for eight places of a light. This mixes them for one that stands in between.
static func shade(it: MeshInstance3D, way: Vector3, key: bool) -> void:
	if _lights.is_empty():
		for v in about("lights"):
			_lights.append(Vector3(v[0], v[1], v[2]))
	way = (way * it.global_basis.orthonormalized())
	var all := 0.0001
	var much := PackedFloat32Array()
	for v in _lights:
		much.append(pow(maxf(0, way.dot(v)), 6))
		all += much[-1]
	it.set_instance_shader_parameter("key_a" if key else "sky_a", Vector4(much[0], much[1], much[2], much[3]) / all)
	it.set_instance_shader_parameter("key_b" if key else "sky_b", Vector4(much[4], much[5], much[6], much[7]) / all)

static func piece(parent: Node3D, name_: String, at: Vector3, size: float, look: Material) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	if _meshes.has(name_):
		it.mesh = _meshes[name_]
	else:
		_waiting.get_or_add(name_, []).append(it)
	it.material_override = look
	it.position = at
	it.scale = Vector3.ONE * size
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	it.extra_cull_margin = 4
	it.set_instance_shader_parameter("seed", fposmod(at.x * 7.3 + at.y * 3.1, 1.0))
	parent.add_child(it)
	return it
