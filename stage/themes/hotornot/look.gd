extends Object
## What the contestants are painted with. The light is a flash beside the lens, as in any snapshot of
## that year. Shiny things see a dark room in the mic's color, a doorway, and the flash itself.

const CODE := """shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
uniform vec3 tint : source_color;
uniform vec3 room : source_color;
uniform float gloss;
uniform float metal;
uniform float glow;
uniform float lamp = 1.;    // How light the room is.
uniform float t;            // Whatever the pattern needs.
varying vec3 at;
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float grain(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h1(i), h1(i + vec2(1., 0.)), f.x), mix(h1(i + vec2(0., 1.)), h1(i + vec2(1.)), f.x), f.y);
}
vec3 seen(vec3 r) {
	vec3 c = mix(room * .10 + .03, room * .45 + .40, smoothstep(-.6, .9, r.y));
	c += (room * .3 + .60) * smoothstep(.14, .06, abs(r.x + .62)) * step(-.5, r.y);
	c += (room * .3 + .35) * smoothstep(.18, .06, abs(r.x - .74));
	return c + 1.7 * smoothstep(.88, .99, dot(r, normalize(vec3(.16, .20, 1.))));
}
//HEAD
void vertex() {
	at = VERTEX;
	//BEND
}
void fragment() {
	vec3 c = tint; vec3 n = NORMAL; float g = gloss; float m = metal; float e = glow;
	//PRINT
	ALBEDO = c * (1. - m);
	NORMAL = n;
	ROUGHNESS = 1. - .9 * g;
	SPECULAR = .5;
	EMISSION = c * e + m * c * seen(reflect(-VIEW, n)) * lamp;
}
"""
static var _shaders := {}

## `more` may hold gloss, metal, glow, and code for HEAD, BEND and PRINT.
static func make(tint: Color, room: Color, more := {}) -> ShaderMaterial:
	var code := CODE
	for part in ["HEAD", "BEND", "PRINT"]:
		code = code.replace("//" + part, more.get(part, ""))
	if not _shaders.has(code):
		_shaders[code] = Shader.new()
		_shaders[code].code = code
	var look := ShaderMaterial.new()
	look.shader = _shaders[code]
	look.set_shader_parameter("tint", tint)
	look.set_shader_parameter("room", room)
	for key in ["gloss", "metal", "glow"]:
		look.set_shader_parameter(key, more.get(key, 0.35 if key == "gloss" else 0.0))
	return look
