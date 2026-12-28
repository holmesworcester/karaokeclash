extends RefCounted
## One needle for everything cut from old prints: dark is ink, light is paper, and distance turns both into mist.

const WIND := """
uniform float t; uniform float gust; uniform float push; uniform float middle; uniform float from; uniform float tall;
float wind(float x, float seed) {
	float at = (x - middle) / tall;
	// A ring of wind runs out from where something came down.
	float off = (x - from) / tall;
	float ring = exp(-pow((abs(off) - gust * 1.5) * 3.2, 2.)) * exp(-gust * 1.1) * push;
	return .10 * sin(t * .9 - at * 2.6) + .05 * sin(t * 2.3 + seed * 40.) + clamp(off * 5., -1., 1.) * ring;
}
"""
const SHADE := """
uniform vec4 words[4]; uniform vec4 frame; uniform vec3 night;
// 1 behind the letters, 0 away from them: one cloud that hugs every line. The frame turns a place on the screen into heights of the window.
float page(vec2 uv) {
	vec2 q = uv * frame.zw - frame.xy;
	float clear = 1.;
	for (int k = 0; k < 4; k++) {
		vec2 d = max(vec2(abs(q.x) - words[k].z, abs(q.y - words[k].y) - words[k].w) + .04, 0.);
		clear *= 1. - words[k].x * smoothstep(.17, 0., length(d));
	}
	return 1. - clear;
}
"""
const PRINT := """shader_type canvas_item;
uniform vec3 paper; uniform vec3 ink; uniform vec3 mist;
""" + SHADE + """
varying vec4 how;
void vertex() { how = COLOR; }
void fragment() {
	// Red of the tint is the mist, green the light of the lamps, alpha how much there is.
	vec4 d = texture(TEXTURE, UV);
	vec3 c = mix(ink, paper * (.82 + .5 * how.g), d.r);
	c = mix(c, mist, how.r);
	c = mix(c, night, .56 * page(SCREEN_UV));
	// Smoke thins out behind the words.
	COLOR = vec4(c, d.a * how.a * (1. - .8 * page(SCREEN_UV) * smoothstep(.1, .5, how.r)));
}"""
## The war: nearly black against the sky, with fine lights that flare when something flashes behind it.
const WAR := """shader_type canvas_item;
uniform vec3 paper; uniform vec3 ink; uniform vec3 mist; uniform float flash;
""" + SHADE + """
varying vec4 how;
void vertex() { how = COLOR; }
void fragment() {
	// Red of the tint is the mist, alpha how much there is.
	vec4 d = texture(TEXTURE, UV);
	float light = d.r * d.r;
	float calm = page(SCREEN_UV);
	vec3 c = mix(ink, paper, light * (.42 + .5 * flash)) * (1. - .55 * calm);
	COLOR = vec4(mix(c, mist, how.r), d.a * how.a * (1. - .8 * calm * smoothstep(.4, .7, how.r)));
}"""
## Turf sways by sliding the picture a little to the side, more at the tips than at the roots.
const TURF := """shader_type canvas_item;
uniform vec3 paper; uniform vec3 ink; uniform vec3 mist;
""" + WIND + SHADE + """
varying vec4 how; varying float x;
void vertex() { how = COLOR; x = VERTEX.x; }
void fragment() {
	// Red of the tint is the mist, green the light, blue how far the tips swing.
	vec4 d = texture(TEXTURE, UV + vec2(-wind(x, 0.) * how.b * .055 * (1.1 - UV.y), 0.));
	vec3 c = mix(ink, paper * (.55 + how.g), d.r * d.r * .35 + d.r * .65);
	COLOR = vec4(mix(mix(c, mist, how.r), night, .50 * page(SCREEN_UV)), d.a * smoothstep(.12, .25, UV.y + .07 * d.r));
}"""
const FIGURE := """shader_type canvas_item;
uniform sampler2D moves : filter_nearest; uniform int bones;
uniform vec3 paper; uniform vec3 ink; uniform vec3 mist;
""" + SHADE + """
varying float far;
vec4 row(int clip, int bone, float phase) {
	float f = fract(phase) * 24.; int a = int(f);
	return mix(texelFetch(moves, ivec2(a, clip * bones + bone), 0), texelFetch(moves, ivec2((a + 1) % 24, clip * bones + bone), 0), fract(f));
}
vec2 put(vec4 b, vec2 p) { return vec2(b.x * p.x - b.y * p.y, b.y * p.x + b.x * p.y) + b.zw; }
void vertex() {
	// Two loops, how far it is from the one to the other, and the bones of this knot.
	int both = int(INSTANCE_CUSTOM.z); int one = both / 16; int two = both % 16;
	far = fract(INSTANCE_CUSTOM.z);
	int a = int(COLOR.r * 255. + .5); int b = int(COLOR.g * 255. + .5);
	vec4 m = mix(row(one, a, INSTANCE_CUSTOM.x), row(two, a, INSTANCE_CUSTOM.y), INSTANCE_CUSTOM.w);
	vec4 n = mix(row(one, b, INSTANCE_CUSTOM.x), row(two, b, INSTANCE_CUSTOM.y), INSTANCE_CUSTOM.w);
	VERTEX = mix(put(m, VERTEX), put(n, VERTEX), COLOR.b);
}
void fragment() {
	vec4 d = texture(TEXTURE, UV);
	COLOR = vec4(mix(mix(mix(ink, paper, d.r), mist, far), night, .66 * page(SCREEN_UV)), d.a);
}"""

## For what brings its own colors.
const PLAIN := """shader_type canvas_item;
""" + SHADE + """
void fragment() { COLOR.rgb = mix(COLOR.rgb, night, .66 * page(SCREEN_UV)); }"""

static func look(code: String) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = code
	return it
