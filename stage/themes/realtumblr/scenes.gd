extends Object
## The GIFs: photographs of the kind that people posted then, behind a filter in the mic's color. A low strip shows two
## of them side by side, as a photoset did. The camera breathes with the beat and flashes on a word that lands.

const CODE := """shader_type canvas_item;
render_mode unshaded, blend_disabled;
uniform sampler2D photo : filter_linear_mipmap, repeat_disable;
uniform sampler2D other : filter_linear_mipmap, repeat_disable;
uniform vec4 shot[2];   // Of each: what is looked at, how close, and the photograph's width over its height.
uniform vec4 shades[2]; // Where pixel glasses go on it: their middle, their width and how far they are turned.
uniform float pair;     // 2 with a second photograph beside the first, else 1.
uniform float t;        // Half beats,
uniform float beat;     // beats, and
uniform float go;       // the same beats, but each one is a push that settles.
uniform float pulse;    // 1 on the beat, falling.
uniform float voice;    // How loud.
uniform float heat;     // 0 at rest to 1 while singing.
uniform vec3 hit;       // The last word that landed: how fresh it is, and where in the picture.
uniform float held;     // 1 on a long note, falling.
uniform float won;      // 1 at the end of a good line, falling, and
uniform float prize;    // the thing that stays a while after it, from 0 to 1.
uniform vec3 ink[4];    // The filter, from the shadows to the light.
uniform float asp;      // Width over height.
uniform float dim;      // 1 when its lower half is dark, for a caption.
uniform float seed;
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float bayer(vec2 p) {
	int y = int(p.y) & 3;
	int x = (int(p.x) & 3) ^ y;
	return (float(((x & 1) << 3) | ((y & 1) << 2) | (x & 2) | ((y & 2) >> 1)) + .5) / 16.;
}
bool lens(vec2 g) {   // Sunglasses, 24 squares wide.
	vec2 c = floor(g);
	if (c.y < 0. || c.y > 4. || c.x < 0. || c.x > 23.) return false;
	if (c.y < 1.) return true;
	float x = c.x < 12. ? c.x : 23. - c.x;
	return x >= max(1., c.y - 1.) && x <= 10. - max(0., c.y - 2.);
}
// One photograph in its frame: how light it is, and what is left of its own colors.
vec4 seen(sampler2D pic, vec4 at, vec4 on, vec2 uv, float wide, float n) {
	// A hand holds the camera. It creeps closer through the loop and jumps back with it.
	float close = 1.02 + .05 * fract(beat / 8.) + (.012 + .035 * heat) * pulse + .05 * voice;
	vec2 part = vec2(1., at.w / wide) / (max(at.z, at.w / wide) * close);
	vec2 mid = at.xy + part * vec2(.012 * sin(t * 1.3 + n), .20 + .02 * sin(t * 1.9 + n * 2.));
	vec2 u = clamp(mid, part * .5, 1. - part * .5) + (uv - .5) * part;
	// A good line shakes the tape.
	float slab = h1(vec2(floor(uv.y * 9.), floor(t * 6.)));
	u.x += part.x * (slab - .5) * .22 * step(.55, slab) * smoothstep(.25, .9, won);
	float split = part.x * (.004 * pulse * heat + .016 * won);
	vec3 c = vec3(texture(pic, u - vec2(split, 0.)).r, texture(pic, u).g, texture(pic, u + vec2(split, 0.)).b);
	float l = dot(c, vec3(.30, .59, .11));
	if (on.z > 0. && prize > .01) {   // Deal with it.
		vec2 d = (u - on.xy + vec2(0., .9 * (1. - prize))) * vec2(1., 1. / at.w);
		float a = -on.w;
		vec2 g = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * d / on.z * 24. + vec2(12., 2.5);
		if (lens(g)) {
			vec2 k = floor(g); float m = mod(k.x, 12.);
			return vec4((m == 3. && k.y == 1.) || (m == 4. && k.y == 2.) || (m == 5. && k.y == 1.) || (m == 6. && k.y == 2.) ? 1. : .02);
		}
	}
	return vec4(l, c);
}
void fragment() {
	vec2 uv = vec2(fract(UV.x * pair), UV.y);
	bool second = UV.x * pair >= 1.;
	vec4 it = second ? seen(other, shot[1], shades[1], uv, asp / pair, seed + 3.) : seen(photo, shot[0], shades[0], uv, asp / pair, seed);
	float l = it.x;
	vec3 own = it.yzw - l;
	// The light of the room follows the voice, a word that lands sets off the flash, and a long note lets light into the film.
	l *= .88 + .06 * pulse + .26 * voice;
	float far = length((UV - hit.yz) * vec2(asp, 1.));
	l += (1. - l) * hit.x * (.14 + .30 * exp(-far * 1.4));
	float leak = UV.x + .25 * UV.y - mix(-.4, 1.5, fract(beat / 8. + seed * .37));
	l += .55 * exp(-leak * leak * 9.) * max(held, .18 * heat);
	l *= 1. - .4 * dot(uv - .5, uv - .5);
	l *= 1. - .58 * dim * smoothstep(.14, .58, UV.y);
	if (pair > 1.) l *= smoothstep(0., 1.5, abs(UV.x - .5) / fwidth(UV.x));
	l += (h1(UV * 311. + fract(t) * 17.) - .5) * .05;
	// A GIF has few colors and mixes the rest from dots.
	l = floor(clamp(l, 0., 1.) * 15. + bayer(FRAGCOORD.xy)) / 15.;
	float k = clamp(l, 0., 1.) * 3.;
	vec3 tone = k < 1. ? mix(ink[0], ink[1], k) : k < 2. ? mix(ink[1], ink[2], k - 1.) : mix(ink[2], ink[3], k - 2.);
	COLOR = vec4(clamp(tone + own * .30 * l, 0., 1.), 1.);
}
"""

## Each kind, and its photographs: the file, what is looked at in it, how close, and where glasses would sit.
const ALL := {
	shoes = [["boots", 0.52, 0.60, 1.0], ["cubes", 0.55, 0.50, 1.0], ["jump", 0.42, 0.60, 1.1], ["step", 0.50, 0.68, 1.2], ["asphalt", 0.55, 0.66, 1.1], ["moss", 0.45, 0.52, 1.1], ["car", 0.60, 0.50, 1.0]],
	denim = [["donut", 0.55, 0.30, 1.0], ["bike", 0.50, 0.62, 1.0], ["fence", 0.45, 0.74, 1.3], ["stool", 0.45, 0.48, 1.0], ["wall", 0.42, 0.42, 1.1], ["sunset", 0.62, 0.38, 1.0], ["ground", 0.50, 0.52, 1.0]],
	shades = [["clubmaster", 0.50, 0.58, 1.6], ["red", 0.58, 0.33, 1.0], ["round", 0.55, 0.33, 1.1], ["pool", 0.50, 0.76, 1.5], ["wood", 0.50, 0.45, 1.0], ["hair", 0.62, 0.50, 1.0], ["knit", 0.50, 0.28, 1.1]],
	pug = [["blanket", 0.46, 0.34, 1.0, [0.468, 0.355, 0.175, 0.12]], ["plaid", 0.50, 0.24, 1.0, [0.496, 0.190, 0.095, 0.0]], ["floor", 0.50, 0.40, 1.0, [0.505, 0.465, 0.25, 0.02]],
		["fur", 0.50, 0.32, 1.0, [0.490, 0.350, 0.15, -0.20]], ["frenchie", 0.45, 0.42, 1.0], ["chick", 0.46, 0.63, 1.45, [0.411, 0.640, 0.075, 0.0]], ["llama", 0.60, 0.44, 1.4]],
	hats = [["roses", 0.50, 0.40, 1.0], ["ivy", 0.50, 0.42, 1.0], ["halo", 0.50, 0.34, 1.0], ["brim", 0.50, 0.40, 1.0], ["dark", 0.52, 0.34, 1.0], ["woods", 0.50, 0.40, 1.2], ["pastel", 0.52, 0.36, 1.1]],
}

static var _shader: Shader
static var _plates := {}

## A picture of this theme: "cat", or "photos/boots".
static func plate(name_: String) -> ImageTexture:
	if not _plates.has(name_):
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/realtumblr/%s.webp" % name_))
		it.generate_mipmaps()
		_plates[name_] = ImageTexture.create_from_image(it)
	return _plates[name_]

static func look(asp: float) -> ShaderMaterial:
	if not _shader:
		_shader = Shader.new()
		_shader.code = CODE
	var it := ShaderMaterial.new()
	it.shader = _shader
	it.set_shader_parameter("asp", asp)
	it.set_shader_parameter("pair", 2.0 if asp > 3.6 else 1.0)
	return it

## Two photographs of this kind, by their numbers.
static func develop(it: ShaderMaterial, kind: String, pair: Array) -> void:
	var shots := PackedVector4Array()
	var shades := PackedVector4Array()
	for n: int in pair:
		var one: Array = ALL[kind][n]
		var picture := plate("photos/" + one[0])
		it.set_shader_parameter("other" if shots else "photo", picture)
		shots.append(Vector4(one[1], one[2], one[3], picture.get_size().aspect()))
		shades.append(Vector4(one[4][0], one[4][1], one[4][2], one[4][3]) if one.size() > 4 else Vector4())
	it.set_shader_parameter("shot", shots)
	it.set_shader_parameter("shades", shades)
