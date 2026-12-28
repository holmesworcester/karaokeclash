extends RefCounted
## Flat-shaded solids with an ink line, for figures that share a screen with type.

static var _ink: Shader
static var _paint: Shader

static func paint(color: Color, ink := 0.045, shine := 0.35, glow := 0.0) -> ShaderMaterial:
	if not _paint:
		_paint = Shader.new()
		_paint.code = """shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
uniform vec4 color : source_color;
uniform float shine;
uniform float glow;
uniform float flash = 0.;
void fragment() {
	ALBEDO = color.rgb;
	float rim = pow(1. - clamp(dot(NORMAL, VIEW), 0., 1.), 3.);
	EMISSION = color.rgb * (glow + .16) + vec3(rim * .25) + vec3(flash);
}
void light() {
	float d = dot(NORMAL, LIGHT);
	float band = smoothstep(-.02, .04, d) * .62 + smoothstep(.55, .6, d) * .38;
	vec3 h = normalize(LIGHT + VIEW);
	DIFFUSE_LIGHT += LIGHT_COLOR * band * ATTENUATION * .34;
	SPECULAR_LIGHT += vec3(step(.965, dot(NORMAL, h)) * shine) * ATTENUATION;
}"""
		_ink = Shader.new()
		_ink.code = """shader_type spatial;
render_mode unshaded, cull_front, shadows_disabled;
uniform float width;
uniform vec4 color : source_color = vec4(0.02, 0.01, 0.04, 1.);
void vertex() { VERTEX += NORMAL * width; }
void fragment() { ALBEDO = color.rgb; }"""
	var look := ShaderMaterial.new()
	look.shader = _paint
	look.set_shader_parameter("color", color)
	look.set_shader_parameter("shine", shine)
	look.set_shader_parameter("glow", glow)
	if ink > 0:
		var line := ShaderMaterial.new()
		line.shader = _ink
		line.set_shader_parameter("width", ink)
		look.next_pass = line
	return look

static func solid(parent: Node3D, mesh: Mesh, at: Vector3, look: Material, scale := Vector3.ONE) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	it.material_override = look
	it.position = at
	it.scale = scale
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(it)
	return it

static func ball(r := 0.5) -> SphereMesh:
	var m := SphereMesh.new()
	m.radius = r
	m.height = r * 2
	m.radial_segments = 32
	m.rings = 16
	return m

static func pill(r: float, h: float) -> CapsuleMesh:
	var m := CapsuleMesh.new()
	m.radius = r
	m.height = h
	return m

static func can(top: float, bottom: float, h: float, sides := 28) -> CylinderMesh:
	var m := CylinderMesh.new()
	m.top_radius = top
	m.bottom_radius = bottom
	m.height = h
	m.radial_segments = sides
	return m

static func donut(inner: float, outer: float) -> TorusMesh:
	var m := TorusMesh.new()
	m.inner_radius = inner
	m.outer_radius = outer
	return m
