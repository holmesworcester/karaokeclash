extends RefCounted
## The wall, the flames and the water. Heights are counted from the top of a window that is 1 high.

const Carving := preload("res://themes/grotesque/carving.gd")
const WALL := """shader_type spatial;
render_mode unshaded, shadows_disabled;
uniform sampler2D grain : repeat_enable, filter_linear_mipmap;
uniform vec3 tone; uniform float wide; uniform float ledge; uniform vec3 key_at; uniform float key; uniform float glass; uniform bool oak;
uniform vec4 heads[7]; uniform vec4 flames; uniform vec4 lamps; uniform float flicker;
uniform vec4 burst; uniform float crack; uniform float leak; uniform float turn;   // Where the big one breaks through, and how far the wall has cracked.
varying vec2 at;
""" + Carving.CLOUD + """
float h1(float v) { return fract(sin(v * 91.7) * 4375.85); }
float walk(float v) { float k = floor(v); return mix(h1(k), h1(k + 1.), v - k) - .5; }   // An uneven zigzag.
void vertex() { at = vec2(UV.x * wide, UV.y); }
// A window of coloured glass, thrown on the wall: two lights and a rose under one arch.
float arch(vec2 p, float w, float tall) {
	return length(vec2(abs(p.x) + w * .75, max(0., p.y - tall))) - w * 1.75;
}
float pane(vec2 p) {
	float soft = .020;
	float all = smoothstep(soft, -soft, arch(p, .21, .30)) * smoothstep(-.02, .03, p.y);
	float light = smoothstep(soft, -soft, arch(vec2(abs(p.x) - .108, p.y), .088, .22));
	float rose = smoothstep(soft, -soft, length(p - vec2(0., .425)) - .068 - .014 * cos(4. * atan(p.x, p.y - .425)));
	return all * max(light, rose);
}
void fragment() {
	vec2 p = vec2(at.x - wide * .5, at.y);
	vec2 bump; float seam; float tint;
	if (oak) {
		// Linenfold panels in a frame, as on the back of a choir stall.
		vec2 cell = vec2(.262, .2775); vec2 q = vec2(p.x / cell.x + .5, (ledge - p.y) / cell.y);
		vec2 id = floor(q); vec2 f = (fract(q) - .5) * cell;
		vec2 in_ = cell * .5 - .017 - abs(f);
		float hem = in_.y - .012 - .011 * cos(f.x * 82.);     // Where the cloth ends.
		float cloth = smoothstep(.0, .004, min(hem, in_.x - .012));
		float edge = smoothstep(.010, .0, abs(min(in_.x, in_.y)));
		bump = vec2(-sin(f.x * 82.) * .62 * cloth + edge * sign(f.x) * step(in_.x, in_.y) * .8, -edge * sign(f.y) * step(in_.y, in_.x) * .8);
		seam = (1. - .55 * smoothstep(.006, .0, abs(hem)) * step(.012, in_.x)) * mix(1., .74 + .26 * cos(f.x * 82.), cloth) * (1. - .5 * edge);
		tint = .86 + .26 * h1(id.x + 7. * id.y);
	} else {
		// Blocks of ashlar, no two of a length.
		float row = floor(p.y / .142); float y = fract(p.y / .142);
		float x = p.x / (.30 + .07 * h1(row + 3.)) + h1(row) * 3.; float col = floor(x); x = fract(x);
		vec2 e = vec2(min(x, 1. - x) * .32, min(y, 1. - y) * .142);
		vec2 edge = smoothstep(.013, .003, e);
		bump = vec2(edge.x * (x < .5 ? -1. : 1.), edge.y * (y < .5 ? -1. : 1.)) * .55;
		seam = 1. - .62 * smoothstep(.006, .0015, min(e.x, e.y));
		tint = .84 + .30 * h1(row * 7. + col);
	}
	vec3 g = texture(grain, p * 1.25 + .3).rgb;
	bump += (g.rg - .5) * (oak ? 1.1 : 1.5);
	vec3 n = normalize(vec3(bump, 1.));
	vec3 l = key_at - vec3(p, 0.); float far = length(l); l /= far;
	// The shadow that every carving throws away from the candle, and the dark behind it.
	float dark = 1.; float close = 1.;
	for (int k = 0; k < 7; k++) {
		vec2 c = heads[k].xy; float r = heads[k].z;
		vec2 away = c - key_at.xy; away = normalize(away + vec2(.001, 0.)) * min(length(away), 1.) * r;
		dark *= 1. - .82 * smoothstep(1.35, .55, length(p - c - away) / r);
		close *= 1. - .55 * smoothstep(1.7, .7, length(p - c) / r);
	}
	float under = smoothstep(.0, .13, p.y - ledge) + step(p.y, ledge);
	float lit = max(0., dot(n, l)) * key / (.50 + far * far * 2.3) * dark * mix(.45, 1., under);
	vec2 q = vec2(p.x + (p.y - .3) * .34, ledge - .01 - p.y);
	float shine = pane(q * vec2(.86, 1.02)) * step(p.y, ledge);
	float sky = max(0., dot(n, normalize(vec3(-.45, -.55, .6)))) * glass;
	float body = (.50 + .81 * g.b) * tint * seam * close;
	float warm = 0.;
	for (int k = 0; k < 4; k++) {
		vec2 v = p - vec2(lamps[k], ledge - .080);
		warm += flames[k] * exp(-dot(v, v) * 34.);
	}
	float v = body * (lit * .85 + sky * (.12 + .62 * shine) + .07 + warm * .50 * flicker);
	v *= 1. - .30 * smoothstep(.72, 1., abs(p.x) / (wide * .5)) - .30 * smoothstep(.88, 1.02, at.y);
	vec3 c = mix(tone * .13, tone * .78, clamp(v * 1.15, 0., 1.));
	c = mix(c, mix(tone, vec3(1., .86, .62), .55), clamp((v - .55) * .9 + warm * .22, 0., .55));
	// Light in the singer's color breaks in around the big one, in broad beams and through every crack.
	vec2 o = p - burst.xy; float r = length(o); float a = atan(o.y, o.x);
	float beam = pow(.5 + .5 * cos(a * 6. + turn), 2.) * .6 + pow(.5 + .5 * cos(a * 10. - turn * 1.7), 3.) * .5;
	c *= 1. - .45 * smoothstep(0., .5, burst.z);
	c += tone * beam * leak * exp(-r * 1.3) * .85 * (.6 + .4 * body);
	float s = a * 11. / 6.2832; float id = floor(s); float odd = h1(id);
	float bent = walk(r * 8. + id * 31.) * .55 + walk(r * 27. + id * 53.) * .16 + (odd - .5) * .40;
	float long = crack * (.55 + .55 * h1(id + 4.));
	float thin = max(0., 1. - r / max(.001, long));
	float line = abs(fract(s) - .5 - bent * smoothstep(.0, .3, r)) * r * .571 / (.019 * thin + .0001);
	c = mix(c, tone * .05, smoothstep(1., .75, line) * smoothstep(.12, .30, thin));
	c = mix(c, tone + .25, smoothstep(.55, .15, line) * leak * smoothstep(.12, .30, thin));
	// The hole: dark, and lit from deep inside.
	float rim = r / max(.001, burst.z) + walk(a * 5.) * .16;
	c = mix(c, tone * (.04 + leak * .55 * smoothstep(.2, 1.15, rim) * (.35 + beam)), smoothstep(1.02, .98, rim));
	// Quiet and dark where the words are.
	c = mix(c, c * .36 + tone * .035, page(vec2(at.x - wide * .5, -at.y)));
	c *= smoothstep(.0, .006, min(wide * .5 - abs(p.x), min(at.y, 1. - at.y)));
	ALBEDO = pow(clamp(c, vec3(0.), vec3(1.)), vec3(2.2));
}"""
const FLAME := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, shadows_disabled, cull_disabled;
instance uniform float on; instance uniform float seed; uniform float t; uniform vec3 tone;
""" + Carving.NEAR + """
void vertex() { """ + Carving.PUT % "(MODEL_MATRIX * vec4(VERTEX, 1.)).xyz" + """ }
void fragment() {
	if (outside(shown)) discard;
	vec2 p = (UV - .5) * vec2(2., -2.);
	float wind = sin(t * 5.1 + seed * 40.) * .5 + sin(t * 8.7 + seed * 17.) * .3;
	float up = (p.y + .20) / .52;
	p.x += wind * .035 * max(0., up) * max(0., up);
	float body = .115 * sqrt(max(0., up)) * pow(max(0., 1. - up), .8) * 1.9 * (step(0., up));
	float core = smoothstep(body + .02, body * .35, abs(p.x)) * step(0., up) * step(up, 1.);
	float halo = exp(-dot(p, p) * 9.) * .34 * smoothstep(1., .7, length(p));
	vec3 c = mix(vec3(1., .42, .08), vec3(1., .86, .50), core * smoothstep(-.1, .45, 1. - up)) * core * .95 + mix(tone, vec3(1., .6, .25), .55) * halo * (.92 + .08 * wind);
	ALBEDO = pow(max(c, vec3(0.)), vec3(1.6)); ALPHA = on * (1. - .65 * page(shown));
}"""
const WATER := """shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, shadows_disabled, cull_disabled;
uniform float beat; uniform float flow; uniform vec3 tone; uniform vec2 throw_;
varying float age;
""" + Carving.NEAR + """
void vertex() {
	age = UV.y;
	vec3 p = vec3(throw_.x * age, throw_.y * age - 1.35 * age * age, .16 * age);
	vec2 way = normalize(vec2(throw_.x, throw_.y - 2.7 * age));
	p.xy += vec2(-way.y, way.x) * (UV.x - .5) * (.040 + .030 * age);
	""" + Carving.PUT % "(MODEL_MATRIX * vec4(p, 1.)).xyz" + """
}
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float noise(vec2 p) {
	vec2 k = floor(p); vec2 f = p - k; f *= f * (3. - 2. * f);
	return mix(mix(h1(k), h1(k + vec2(1., 0.)), f.x), mix(h1(k + vec2(0., 1.)), h1(k + 1.), f.x), f.y);
}
void fragment() {
	if (outside(shown)) discard;
	float fall = sqrt(age);           // It gets faster, so its waves get longer.
	float late = fract(beat - fall * .8);
	float gush = pow(1. - late, 1.5) * smoothstep(0., .16, late);
	float x = (UV.x - .5) * 2.;
	x += (noise(vec2(3., fall * 9. - beat * 4.)) - .5) * .5 * fall;
	float streak = noise(vec2(x * 4. + 9., fall * 7. - beat * 5.)) * .6 + noise(vec2(x * 9., fall * 15. - beat * 9.)) * .4;
	float wide_ = flow * mix(.42, 1.05, gush);
	float body = smoothstep(wide_, wide_ * .4, abs(x) + (streak - .5) * .5) * smoothstep(.25, .45, streak + .55 - .55 * fall);
	ALBEDO = pow(mix(tone * .55 + .08, tone * .25 + .75, smoothstep(.45, .75, streak)), vec3(2.2));
	ALPHA = body * .80 * smoothstep(1., .9, age);
}"""

static var _shaders := {}

static func look(code: String) -> ShaderMaterial:
	if not _shaders.has(code):
		_shaders[code] = Shader.new()
		_shaders[code].code = code
	var it := ShaderMaterial.new()
	it.shader = _shaders[code]
	return it
