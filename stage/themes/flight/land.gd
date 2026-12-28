extends Node3D
## A river valley that never ends. The eye stays and the land comes to it, bar by bar.

const Theme_ := preload("res://core/theme.gd")
const LONG := 300.0
## The wash counts in screen colors and a solid is painted in linear light.
const OWN := "ALBEDO = pow(in_color(pow(max(c, vec3(0.)), vec3(.4545)), SCREEN_UV / own_px), vec3(2.2));"
const SHAPE := """
uniform float travel;
float h2(vec2 p) { p = fract(p * vec2(.1031, .1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x * 7.13); }
float vn(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * f * (f * (f * 6. - 15.) + 10.);
	return mix(mix(h2(i), h2(i + vec2(1., 0.)), f.x), mix(h2(i + vec2(0., 1.)), h2(i + vec2(1., 1.)), f.x), f.y);
}
float river(float z) { return 9. * sin(z * .021) + 5. * sin(z * .053 + 1.); }
float ground(vec2 p) {
	float away = abs(p.x - river(p.y));
	float hill = 0.; float a = 1.; vec2 q = p * .035;
	for (int k = 0; k < 5; k++) { hill += a * (vn(q) - .42); q = mat2(vec2(1.6, 1.2), vec2(-1.2, 1.6)) * q; a *= .47; }
	float rise = smoothstep(4., 62., away);
	float peaks = pow(max(0., 1. - abs(vn(p * .022 + 7.) * 2. - 1.)), 2.) * 24. * smoothstep(26., 80., away);
	return -2.3 + smoothstep(3., 15., away) * 2.9 + hill * (2. + 15. * rise) + peaks + 5. * rise;
}
"""

var looks: Array[ShaderMaterial] = []
var trees: MultiMeshInstance3D

func _init() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2(300, LONG)
	plane.subdivide_width = 220
	plane.subdivide_depth = 240
	var floor_ := MeshInstance3D.new()
	floor_.mesh = plane
	floor_.position = Vector3(0, 0, -LONG / 2 + 8)
	floor_.extra_cull_margin = 200
	floor_.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	floor_.material_override = _look("""shader_type spatial;
render_mode unshaded, cull_disabled;
""" + SHAPE + """
uniform vec3 sun; uniform vec3 light : source_color; uniform vec3 shade : source_color; uniform vec3 haze : source_color; uniform vec3 high : source_color;
uniform vec3 grass : source_color; uniform vec3 rock : source_color; uniform vec3 deep : source_color; uniform float t; uniform float pulse;
varying vec3 world; varying float up;
void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz;
	vec2 p = vec2(world.x, world.z - travel);
	float h = ground(p);
	up = h;
	VERTEX.y = max(h, -1.6);
	world = vec3(p.x, VERTEX.y, p.y);
}
void fragment() {
	float far = -VERTEX.z;
	vec3 view = normalize((INV_VIEW_MATRIX * vec4(VERTEX, 0.)).xyz);
	vec3 c;
	if (up < -1.6) {
		// Water: sky on it, and the sun in long flakes.
		vec2 q = world.xz;
		vec2 wave = vec2(vn(q * vec2(.9, 2.6) + t * .7) - .5, vn(q * vec2(1.1, 3.1) - t * .6 + 9.) - .5);
		vec3 n = normalize(vec3(wave.x * .22, 1., wave.y * .22));
		vec3 r = reflect(view, n);
		c = mix(deep, mix(haze, high, clamp(r.y * 1.6, 0., 1.)), .35 + .6 * pow(1. - max(0., -view.y), 3.));
		c += light * pow(max(0., dot(r, sun)), 90.) * 2.2;
		c = mix(vec3(1.), c, .45 + .55 * smoothstep(0., .22, -1.6 - up + .05 * sin(t * 2. + q.y)));
	} else {
		float e = .35 + far * .012;
		vec3 n = normalize(vec3(ground(world.xz - vec2(e, 0.)) - ground(world.xz + vec2(e, 0.)), 2. * e, ground(world.xz - vec2(0., e)) - ground(world.xz + vec2(0., e))));
		float lit = smoothstep(-.12, .55, dot(n, sun));
		float patch_ = vn(world.xz * .22) * .6 + vn(world.xz * 1.3) * .4;
		vec3 ground_ = mix(grass, grass * vec3(1.28, 1.12, .62), patch_);
		ground_ = mix(vec3(.93, .84, .62), ground_, smoothstep(-1.45, -.8, up));
		ground_ = mix(ground_, rock * (.8 + .4 * patch_), smoothstep(.80, .64, n.y));
		ground_ = mix(ground_, vec3(1.), smoothstep(15., 20., up + 5. * patch_) * smoothstep(.55, .75, n.y));
		// The shadows of clouds.
		float cloud = smoothstep(.5, .62, vn(world.xz * .03 + vec2(t * .04, 0.)));
		c = ground_ * mix(shade, light, lit * (1. - .55 * cloud));
	}
	float mist = 1. - exp(-pow(far * .0088, 1.7));
	c = mix(c, haze, clamp(mist, 0., 1.));
	ALBEDO = c;
}""")
	add_child(floor_)
	trees = MultiMeshInstance3D.new()
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.mesh = _tree()
	many.instance_count = 2600
	var dice := RandomNumberGenerator.new()
	dice.seed = 7
	for k in many.instance_count:
		var x := signf(dice.randf() - 0.5) * (5 + 70 * pow(dice.randf(), 1.6))
		many.set_instance_transform(k, Transform3D(Basis().scaled(Vector3.ONE * dice.randf_range(0.5, 1.25)), Vector3(x, 0, dice.randf() * LONG)))
	trees.multimesh = many
	trees.custom_aabb = AABB(Vector3(-200, -20, -LONG), Vector3(400, 80, LONG + 40))
	trees.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	trees.material_override = _look("""shader_type spatial;
render_mode unshaded;
""" + SHAPE + """
uniform vec3 sun; uniform vec3 light : source_color; uniform vec3 shade : source_color; uniform vec3 haze : source_color; uniform vec3 grass : source_color; uniform float t;
varying vec3 tone; varying vec3 n_; varying float kind;
void vertex() {
	vec3 root = MODEL_MATRIX[3].xyz;
	float along = mod(root.z + travel, 300.) - 292.;
	vec2 p = vec2(root.x + river(along - travel), along - travel);
	float h = ground(p);
	float slope = abs(ground(p + vec2(.8, 0.)) - ground(p - vec2(.8, 0.)));
	float wood = smoothstep(.42, .56, vn(p * .06 + 3.));
	float size = wood * step(-.9, h) * step(h, 13.) * step(slope, 2.);
	float grow = length(MODEL_MATRIX[0].xyz) * size;
	vec3 v = VERTEX * grow;
	v.x += .06 * sin(t * 1.8 + p.y) * v.y;
	kind = fract(root.x * 7.3);
	POSITION = PROJECTION_MATRIX * (VIEW_MATRIX * vec4(vec3(p.x, h - .1, along) + v, 1.));
	n_ = NORMAL;
	tone = COLOR.rgb;
	VERTEX = (VIEW_MATRIX * vec4(vec3(p.x, h, along) + v, 1.)).xyz;
}
void fragment() {
	vec3 leaf = mix(grass * .62, grass * vec3(1.0, .82, .5), kind);
	vec3 c = mix(vec3(.30, .20, .16), leaf, tone.g) * mix(shade, light, smoothstep(-.1, .5, dot(normalize(n_), sun)));
	float mist = 1. - exp(-pow(-VERTEX.z * .0088, 1.7));
	ALBEDO = mix(c, haze, clamp(mist, 0., 1.));
}""")
	add_child(trees)

func _look(code: String) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = Theme_.in_color(code.replace("ALBEDO = c;", OWN).replace("ALBEDO = mix(c, haze, clamp(mist, 0., 1.));", "c = mix(c, haze, clamp(mist, 0., 1.)); " + OWN))
	looks.append(it)
	return it

static func _tree() -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for part in [[0.09, 0.07, 0.0, 0.7, 0.0], [0.62, 0.0, 0.45, 1.5, 1.0], [0.48, 0.0, 1.05, 2.0, 1.0], [0.32, 0.0, 1.6, 2.5, 1.0]]:
		for k in 7:
			var a := TAU * k / 7
			var b := TAU * (k + 1) / 7
			var low1 := Vector3(cos(a) * part[0], part[2], sin(a) * part[0])
			var low2 := Vector3(cos(b) * part[0], part[2], sin(b) * part[0])
			var top1 := Vector3(cos(a) * part[1], part[3], sin(a) * part[1])
			var top2 := Vector3(cos(b) * part[1], part[3], sin(b) * part[1])
			for v in [low1, top2, low2, low1, top1, top2]:
				tool.set_color(Color(0, part[4], 0))
				tool.set_normal(Vector3(v.x, 0.25, v.z).normalized())
				tool.add_vertex(v)
	return tool.commit()

func put(key: String, value: Variant) -> void:
	for look in looks:
		look.set_shader_parameter(key, value)
