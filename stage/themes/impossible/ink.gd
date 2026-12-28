extends RefCounted
## The printing: every solid here is drawn in one ink on one paper, with the tooth of a litho stone.

const HEAD := """shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;
uniform vec4 box; uniform vec3 mic; uniform sampler2D stone : repeat_enable, filter_linear; uniform vec2 px;
uniform vec4 rows[4]; uniform float soft;
// From 0, the ink, over the mic's own color to 1, the paper.
vec3 tint(float l) {
	vec3 ink = mix(mic * .13, vec3(.045, .036, .04), .45);
	vec3 mid = mix(mic * .74, vec3(.50, .45, .40), .16);
	vec3 paper = mix(mic, vec3(1., .97, .90), .90);
	l = clamp(l, 0., 1.);
	return l < .5 ? mix(ink, mid, l * 2.) : mix(mid, paper, l * 2. - 1.);
}
// 1 right behind the words. Each row has a soft shade, and where two of them meet they are one.
float shade(vec2 p) {
	float open = 1.;
	for (int k = 0; k < 4; k++) open *= smoothstep(0., soft, length(max(abs(p - rows[k].xy) - rows[k].zw, 0.) * vec2(.6, 1.)));
	return 1. - open;
}
vec3 to_print(float l, float tooth, vec2 at) {
	if (at.x < box.x || at.y < box.y || at.x > box.z || at.y > box.w) discard;
	vec2 p = at * px / px.y;
	float q = shade(p);
	l = mix(l, .03 + .40 * clamp(l, 0., 1.), q);
	// The tooth of the stone, and a wash that did not dry evenly.
	l += (texture(stone, p * 2.1).r - .5) * tooth * (.35 + 2.6 * l * (1. - l)) * (1. - .7 * q);
	l += (texture(stone, p * .11).r - .5) * .07;
	return pow(tint(l), vec3(2.2));
}
vec2 turned(vec2 p, float a) { return mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * p; }
"""
static var _stone: ImageTexture

## The grain, once.
static func stone() -> ImageTexture:
	if not _stone:
		var noise := FastNoiseLite.new()
		noise.frequency = 0.33
		noise.fractal_octaves = 2
		_stone = ImageTexture.create_from_image(noise.get_seamless_image(512, 512))
	return _stone

static func look(code: String, mic: Color) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = HEAD + code
	it.set_shader_parameter("mic", Vector3(mic.r, mic.g, mic.b))
	it.set_shader_parameter("stone", stone())
	return it
