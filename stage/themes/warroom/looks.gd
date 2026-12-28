extends RefCounted
## Everything in the hall is painted here. Each window has its own hall in the same place, seen by its own eye.

const HIGH := 11.7      ## Metres of the front wall that a window shows from top to bottom.
const WALL := -18.0
const EYE := 2.5
const HORIZON := 0.615  ## Of the window's height, from the top.
const STEP := 0.65      ## What one metre of distance adds to the view.
const PAST := 32        ## How many moments of the voice are remembered.

## Points of the wall count in window heights: across from the middle, and down from the top.
const HEAD := """
uniform vec4 pane; uniform vec3 eye; uniform vec3 lens; uniform float lean; uniform vec3 tone;
uniform float bar; uniform float beat; uniform float clock; uniform float pulse; uniform float heat; uniform float flash; uniform float wave;
uniform vec4 words; uniform float reading; uniform float hist[32]; uniform float slide;
const float RAIL = .690;   // How far down the lamps are.
vec4 seen(vec3 world, float up) {
	vec3 v = world - eye;
	float d = -v.z;
	v.xy = mat2(vec2(cos(lean), sin(lean)), vec2(-sin(lean), cos(lean))) * v.xy;
	vec2 f = vec2(.5 * d + v.x / lens.x, lens.z * d - v.y / lens.y);
	vec2 s = (pane.xy * d + pane.zw * f) * 2. - d;
	return vec4(s.x, -s.y * up, .05, d);
}
vec3 on_wall(vec2 p) { return vec3(p.x * 11.7, 2.5 + (.615 - p.y) * 11.7, -18.); }
bool outside(vec2 uv) { vec2 f = (uv - pane.xy) / pane.zw; return min(f.x, f.y) < 0. || max(f.x, f.y) > 1.; }
// The mic's color, from the dark of the hall to white light.
vec3 shade(float l) {
	l = max(l, 0.);
	return l < .6 ? tone * (.07 + l * 1.55) : mix(tone, vec3(1.), clamp((l - .6) * 1.5, 0., .9));
}
vec3 out_(vec3 c) { return pow(clamp(c, 0., 1.), vec3(2.2)); }
float sq(float x) { return x * x; }
float h1(vec2 p) { p = fract(p * vec2(123.34, 345.45)); p += dot(p, p + 34.345); return fract(p.x * p.y); }
float box(vec2 q, vec2 half_) { vec2 d = abs(q) - half_; return length(max(d, vec2(0.))) + min(max(d.x, d.y), 0.); }
float calm(vec2 p) { return reading * smoothstep(.10, -.06, box(p - words.xy, words.zw)); }
// Where the map ends and the ledge with the lamps begins.
const float FOOT = RAIL - .058;
// The point of the wall that would be here if nobody sat in front of it.
vec2 here(vec2 uv) { vec2 f = (uv - pane.xy) / pane.zw; return vec2((f.x - .5) * lens.x / lens.y, f.y); }
// Seven strokes make a digit.
float digit(vec2 q, int n) {
	int strokes[10] = int[](63, 6, 91, 79, 102, 109, 125, 7, 127, 111);
	int on = strokes[n];
	float d = 9.;
	vec2 h = vec2(.30, 0.); vec2 v = vec2(0., .28);
	if ((on & 1) > 0) d = min(d, box(q - vec2(0., -.7), h));
	if ((on & 2) > 0) d = min(d, box(q - vec2(.36, -.35), v));
	if ((on & 4) > 0) d = min(d, box(q - vec2(.36, .35), v));
	if ((on & 8) > 0) d = min(d, box(q - vec2(0., .7), h));
	if ((on & 16) > 0) d = min(d, box(q - vec2(-.36, .35), v));
	if ((on & 32) > 0) d = min(d, box(q - vec2(-.36, -.35), v));
	if ((on & 64) > 0) d = min(d, box(q, h));
	return d;
}
// How loud the voice was when it passed a place so far from the middle.
float level(float away) {
	float k = clamp(away * 30. - slide, 0., 30.);
	int n = int(k);
	return mix(hist[n], hist[n + 1], fract(k));
}
// The whole hall rides on the voice: each desk goes up as it passes.
float swell(float away, float row) {
	float n = max(0., floor((away - 1.15) / 1.5));
	return .42 * (1. - .3 * row) * level((n * 1.5 + 1.9) * .085 + row * .05);
}
"""

const WALLS := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + HEAD + """
uniform sampler2D seas : filter_linear_mipmap, repeat_disable;
uniform vec4 which; uniform float wide; uniform float drawn; uniform float alert; uniform float going;
varying vec2 p;
void vertex() { p = VERTEX.xy; POSITION = seen(on_wall(p), sign(PROJECTION_MATRIX[1][1])); }
float bar_(vec2 q, vec2 a, vec2 b, float w) { vec2 d = b - a; return length(q - a - d * clamp(dot(q - a, d) / dot(d, d), 0., 1.)) - w; }
void fragment() {
	if (outside(SCREEN_UV)) discard;
	float one = fwidth(p.y);
	float hush = calm(p);
	float l;
	if (p.y < FOOT) {
		vec2 m = vec2(.5 + p.x / wide, .5 + (p.y - .31) / wide * 2.5);
		// The continents dance, except behind the words.
		m += (1. - hush) * heat * (.35 + .13 * alert) * .010 * vec2(.6 * sin(beat * 1.5708 + p.y * 5.), -abs(sin(beat * 1.5708 + p.x * 1.3)));
		float off = (dot(texture(seas, m), which) - .5) * 40.;
		float px = max(one * 1400. / wide, .7);
		float coast = smoothstep(1.25, .35, abs(off) / px);
		float land = smoothstep(-px, px, off);
		vec2 v = p - vec2(0., .33);
		float far = length(v);
		float turn = atan(v.y, v.x);
		// On every bar a ring goes out over the sea and the coasts light up as it passes.
		float ping = exp(-sq((far - fract(bar) * 1.45) * 8.)) * (1. - fract(bar)) * going;
		// While nobody sings, a beam goes round.
		float after = fract((turn / 6.28318) - bar * .125);
		float beam = exp(-(1. - after) * 7.) * (1. - heat);
		l = .055 + .085 * land;
		l += land * (.05 * ping + .10 * beam) + .05 * beam;
		float ring = abs(fract(far / .155 + .5) - .5) * .155 / one;
		float spoke = abs(fract(turn / 6.28318 * 12. + .5) - .5) * .5236 * far / one;
		float tick = step(abs(fract(turn / 6.28318 * 120. + .5) - .5) * .05236 * far, one * .8) * step(ring * one, .007);
		float grid = max(max(smoothstep(1.1, .3, ring), smoothstep(1.1, .3, spoke) * .8), tick * 1.4);
		float quiet = mix(1., .30, hush);
		l += grid * .10 * quiet;
		l += (coast * (.42 + .55 * ping + .5 * beam + .25 * flash) + exp(-abs(off) / 5.) * (.12 + .16 * ping + .1 * beam)) * quiet;
		// A pen draws the map again, line by line.
		float pen = drawn * .75 - p.y;
		l = mix(.04, l, smoothstep(0., .012, pen)) + .5 * exp(-abs(pen) * 220.) * step(drawn, .99) * mix(1., .25, hush);
		l += .05 * flash * (1. - hush);
		// Several screens with dark seams between them.
		float n = max(3., floor(wide / .59 + .5));
		vec2 s = vec2(fract((p.x / wide + .5) * n) - .5, p.y / FOOT - .5);
		l *= (1.12 - .5 * dot(s, s));
		l *= smoothstep(.0016, .0016 + one * 1.5, (.5 - abs(s.x)) * wide / n);
		l *= smoothstep(FOOT, FOOT - one * 1.5, p.y);
		// Better singing, and nothing else, climbs from 5 to 1.
		vec2 q = vec2(p.x - wide * .5 + .046, p.y - FOOT + .432);
		float row = floor(q.y / .058);
		if (abs(q.x) < .025 && row >= 0. && row < 5.) {
			vec2 f = vec2(q.x, mod(q.y, .058) - .029);
			float d = box(f, vec2(.017, .019)) - .003;
			float on = clamp(alert - (4. - row), 0., 1.);
			float number = smoothstep(.10, -.10, digit(f / .0125, int(row) + 1) - .14);
			l = mix(l, mix(.13 + .72 * on, mix(.42, .03, on), number), smoothstep(one, 0., d));
		}
	} else {
		// Under the map: a ledge, and the voice as a line of light that runs out to both sides.
		l = .035 + .05 * smoothstep(.0045, .0, abs(p.y - .636) - .001);
		float y = p.y - .674;
		float loud = level(abs(p.x));
		float w = .021 * loud * sin(p.x * 62. - sign(p.x) * clock * 22.) * smoothstep(.0, .2, abs(p.x) - .30);
		float slope = 1. + 1.4 * loud;
		float d = abs(y - w) / (one * slope);
		l += step(abs(y), .025) * (.035 + (.35 + .5 * loud) * smoothstep(1.7, .5, d) + .22 * loud * exp(-d * .22));
		// Below it a ribbed wall that the map shines down on.
		float rib = abs(fract(p.x / .058) - .5) * 2.;
		l += step(.756, p.y) * (.17 + .05 * flash) * smoothstep(1.0, .756, p.y) * (.62 + .38 * smoothstep(.12, .3, rib));
	}
	ALBEDO = out_(shade(l));
}"""

const FLOOR := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + HEAD + """
uniform sampler2D seas : filter_linear_mipmap, repeat_disable;
uniform vec4 which; uniform float wide; uniform vec4 lit;
varying vec3 at_;
void vertex() { at_ = VERTEX; POSITION = seen(VERTEX, sign(PROJECTION_MATRIX[1][1])); }
void fragment() {
	if (outside(SCREEN_UV)) discard;
	// What a polished floor sees of the wall.
	vec3 way = at_ - eye;
	vec3 hit = at_ + vec3(way.x, -way.y, way.z) * ((-18. - at_.z) / way.z);
	vec2 p = vec2(hit.x / 11.7, .615 - (hit.y - 2.5) / 11.7);
	vec2 m = vec2(.5 + p.x / wide, .5 + (p.y - .31) / wide * 2.5);
	float land = dot(textureLod(seas, m, 3.5), which);
	float up = smoothstep(.72, .55, p.y);
	float l = .05 + up * (.14 + .25 * land) * (.8 + .4 * flash);
	// The four lamps, in long streaks.
	vec4 x = (vec4(p.x) - vec4(-.18, -.06, .06, .18)) * 26.;
	l += dot(exp(-x * x), lit) * .5 * smoothstep(.95, .70, p.y) * smoothstep(.3, .7, p.y);
	vec2 tile = abs(fract(at_.xz / 1.1 + .5) - .5) * 1.1;
	l *= .72 + .28 * smoothstep(.0, .05, min(tile.x, tile.y));
	ALBEDO = out_(shade(l));
}"""

const DESKS := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + HEAD + """
uniform sampler2D seas : filter_linear_mipmap, repeat_disable;
varying vec3 at_; varying vec3 kind;
void vertex() {
	kind = COLOR.rgb;
	at_ = VERTEX + vec3(0., swell(1.9 + 1.5 * floor(COLOR.b * 32. + .5), floor(COLOR.g * 8. + .5)), 0.);
	POSITION = seen(at_, sign(PROJECTION_MATRIX[1][1]));
}
void fragment() {
	if (outside(SCREEN_UV)) discard;
	int part = int(kind.r * 8. + .5);
	float row = floor(kind.g * 8. + .5);
	float away = abs(at_.x);
	float fire = exp(-sq((away * .55 + row * 1.6 - wave * 13.) * .8));
	float n = floor(UV.x / 1.5);
	vec2 q = vec2((fract(UV.x / 1.5) - .5) * 1.5, (UV.y - .5) * .62);
	float one = fwidth(UV.x) + fwidth(UV.y) * .3;
	float dice = h1(vec2(n * 3.7 + sign(at_.x), row * 5.1));
	vec3 c;
	if (part == 2) {
		c = shade(.10 + .11 * UV.y + .07 * fire);
		float d = box(q, vec2(.20, .165)) - .045;
		// Rows of square buttons: a meter that the voice runs through, from the middle of the hall outward.
		vec2 g = vec2(abs(q.x) - .30, q.y + .234) / .078;
		vec2 id = floor(g);
		if (id.x >= 0. && id.x < 5. && id.y >= 0. && id.y < 6.) {
			vec2 f = abs(fract(g) - .5);
			float px = one / .078;
			float key = mix(smoothstep(.40 + px * .5, .40 - px * .5, max(f.x, f.y)), .62, smoothstep(.4, 1., px));
			float seed = h1(id + vec2(n * 7. + 40. * step(0., q.x), row * 11. + 3. * sign(at_.x)));
			float loud = level(away * .085 + row * .05) * 1.25;
			float on = smoothstep(-.09, .09, loud - (id.y + .5) / 6.) * step(.001, loud);
			float idle = smoothstep(.0, .06, seed - .90 + .22 * heat) * (.55 + .35 * sin(clock * .5 + seed * 50.));
			on = max(max(on * .95, idle * (.55 + .25 * pulse * heat)), fire * 1.1);
			vec3 light_ = shade(.13 + .70 * on);
			float odd = step(.86, fract(seed * 17.));
			light_ = mix(light_, mix(vec3(.30, .20, .10), vec3(1., .86, .55), on), odd * .8);
			c = mix(c, light_, key);
		}
		c = mix(c, shade(.03), smoothstep(one, -one, d - .022));
		if (d < .02) {
			vec2 s = q / vec2(.245, .21);
			float l = .30 - .10 * dot(s, s);
			float live = .45 + .55 * heat;
			if (dice < .4) {
				float off = (dot(textureLod(seas, vec2(.5 + .22 * sin(n * 2. + row), .5) + s * vec2(.18, .40), 1.), vec4(step(.3, dice), step(dice, .1), step(.1, dice) * step(dice, .2), step(.2, dice) * step(dice, .3))) - .5) * 40.;
				l += .14 * step(0., off) + .50 * exp(-abs(off) * .7);
			} else if (dice < .72) {
				float r = length(s) * 1.05; float a = fract(atan(s.y, s.x) / 6.28318 + bar * .25 * (dice > .55 ? 1. : -1.) + dice);
				l += .45 * smoothstep(.10, .02, abs(fract(r * 2.5) - .5) - .02) * step(r, 1.) + .6 * pow(a, 6.) * step(r, 1.);
			} else {
				float line = floor((s.y + 1.) * 4.5);
				l += .5 * step(abs(fract((s.y + 1.) * 4.5) - .5), .24) * step(s.x, -.7 + 1.4 * h1(vec2(line + n, row + floor(bar * .5 + line * .11)))) * step(-.8, s.x);
			}
			c = mix(c, shade(l * live + .5 * fire + .06 * pulse * heat), smoothstep(one, -one, d));
		}
	} else if (part == 1) {
		c = shade(.11 + .13 * smoothstep(.45, 0., abs(q.x)) * (.5 + .5 * heat) + .08 * fire);
	} else if (part == 3) {
		c = shade(.30 + .15 * flash + .15 * fire);
	} else {
		c = shade(.02 + .04 * UV.y + .06 * fire);
	}
	ALBEDO = out_(c);
}"""

## Operators and their chief. COLOR says which limb, how light it is and who has it.
const CREW := """shader_type spatial;
render_mode unshaded;
""" + HEAD + """
uniform float joy_age; uniform float boss; uniform vec4 arms; uniform vec4 bends; uniform float nod; uniform float mug; uniform vec3 climb;
varying vec3 at_; varying vec3 n_; varying float light_; varying vec3 own; varying float front; varying float who_;
mat3 about_x(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(1., 0., 0.), vec3(0., c, s), vec3(0., -s, c)); }
mat3 about_z(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(c, s, 0.), vec3(-s, c, 0.), vec3(0., 0., 1.)); }
mat3 about_y(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(c, 0., -s), vec3(0., 1., 0.), vec3(s, 0., c)); }
void vertex() {
	int part = int(COLOR.r * 16. + .5);
	int who = int(COLOR.b * 8. + .5);
	float seed = INSTANCE_CUSTOM.x;
	light_ = COLOR.g * (part == 0 && COLOR.g < .5 ? INSTANCE_CUSTOM.z : 1.);
	if (part == 1 && COLOR.g < .1 && seed > .78) light_ = .34;   // Gray hair.
	own = VERTEX; who_ = seed;
	front = who == 5 ? 1. : (part == 0 && COLOR.g < .5 ? 2. : 0.);
	vec3 v = VERTEX; vec3 n = NORMAL;
	vec3 home = MODEL_MATRIX[3].xyz;
	float age = joy_age - (abs(home.x) * .07 + max(0., -home.z - 5.) * .04);
	float joy = smoothstep(0., .16, age) * smoothstep(2.3, 1.8, age) * (1. - boss);
	float s = v.x < 0. ? -1. : 1.;
	if (who == 4 ? mug < .5 : who > 0 && who < 4 && who != int(INSTANCE_CUSTOM.y + .5)) v = vec3(0., 1.4, 0.);
	if (part == 2) {
		float jitter = .07 * heat * sin(clock * 5. + seed * 40. + s) * (1. - joy);
		float lift = boss > .5 ? (s < 0. ? arms.x : arms.y) : mix(.45 + jitter, 2.75 + .18 * sin(beat * 3.14159 + seed * 9.), joy);
		float open = boss > .5 ? (s < 0. ? arms.z : arms.w) : mix(.05, .28 + .1 * seed, joy);
		float bend = boss > .5 ? (s < 0. ? bends.x : bends.y) : mix(1.15 - jitter, .25, joy);
		// The elbow bends like a hose, so that a sleeve has no joints.
		vec3 elbow = vec3(s * .186, .895, 0.);
		vec3 shoulder = vec3(s * .186, 1.185, 0.);
		mat3 e = about_x(bend * smoothstep(.07, -.07, v.y - elbow.y));
		v = elbow + e * (v - elbow); n = e * n;
		mat3 r = about_x(lift) * about_z(s * open);
		v = shoulder + r * (v - shoulder); n = r * n;
		v.y += .035 * smoothstep(1.2, 2.6, lift);
	}
	if (part == 1) {
		float look = .35 * sin(clock * .21 + seed * 30.) * (1. - .7 * heat) * (1. - boss);
		mat3 r = about_y(look) * about_x(-nod * (.75 + .5 * seed) + .22 * joy) * about_z(.07 * sin(beat * 1.5708 + seed) * heat);
		vec3 neck = vec3(0., 1.33, 0.);
		v = neck + r * (v - neck); n = r * n;
	}
	if (part != 4) {
		float sway = (.045 * sin(beat * 1.5708 + (boss > .5 ? 0. : seed * .8)) * heat) * (part == 3 ? 0. : 1.);
		mat3 r = about_z(sway);
		// They lie back while it is quiet, and sit up for a singer.
		if (boss < .5) r = r * about_x(mix(.17, -.07, heat) + .16 * joy);
		v = vec3(0., .6, 0.) + r * (v - vec3(0., .6, 0.)); n = r * n;
		v.y += joy * (.16 + .07 * abs(sin(beat * 3.14159 + seed))) - .012 * nod * (part == 3 ? 0. : 1.);
	}
	vec3 off = climb;
	if (boss < .5) {
		// Rows roll from side to side against each other, dead serious, and in a triumph they turn round to look at you.
		float row = INSTANCE_CUSTOM.w;
		float glide = sin(beat * 1.5708 + row * 3.14159);
		off = vec3(.34 * heat * sign(glide) * pow(abs(glide), .55), swell(abs(home.x), row), 0.);
		mat3 r = about_y(3.14159 * (smoothstep(.30, .75, age) + smoothstep(1.75, 2.2, age)) * (seed > .5 ? 1. : -1.) * step(age, 3.));
		v = r * v; n = r * n;
	}
	at_ = (MODEL_MATRIX * vec4(v, 1.)).xyz + off;
	n_ = normalize(mat3(MODEL_MATRIX) * n);
	POSITION = seen(at_, sign(PROJECTION_MATRIX[1][1]));
}
float dab(float d, float soft) { return smoothstep(soft, -soft, d); }
// A startled face: round eyes, high brows, a mouth that sings along. Some have glasses, some a moustache.
float face(float l) {
	vec2 q = own.xy - vec2(0., 1.470);
	vec2 g = vec2(abs(q.x), q.y);
	float soft = max(fwidth(q.x) + fwidth(q.y), .001) * .6;
	vec2 eye_ = vec2(.031, .010);
	l = mix(l, .95, dab(length(g - eye_) - .019, soft));
	vec2 gaze = vec2(.006 * sin(clock * 2.1 + who_ * 20.), .003);
	l = mix(l, .02, dab(length(vec2(q.x - sign(q.x) * eye_.x, q.y - eye_.y) - gaze) - .009, soft));
	if (fract(who_ * 5.3) < .55) l = mix(l, .02, dab(min(abs(length(g - eye_) - .026) - .0035, box(g - vec2(0., .012), vec2(.006, .003))), soft));
	float up = .046 + .008 * abs(sin(beat * 3.14159));
	l = mix(l, .04, dab(box(g - vec2(.032, up - .3 * (g.x - .032)), vec2(.018, .004)), soft));
	vec2 m = vec2(.027, .010 + .013 * abs(sin(beat * 3.14159 + who_ * 3.)));
	float mouth = dab((length((q - vec2(0., -.066)) / m) - 1.) * m.y, soft);
	l = mix(l, q.y > -.066 + m.y * .35 ? .92 : .03, mouth);
	if (fract(who_ * 9.7) < .4) l = mix(l, .04, dab(box(g - vec2(.019, -.040 - .35 * (g.x - .012)), vec2(.017, .004)) - .003, soft));
	return l;
}
void fragment() {
	if (outside(SCREEN_UV)) discard;
	vec3 n = normalize(n_);
	vec3 view = normalize(eye - at_);
	// All the light there is comes from the wall, so it only catches their edges.
	float rim = sq(smoothstep(-.70, .95, dot(n, normalize(vec3(0., .55, -1.)))));
	float edge = sq(1. - clamp(dot(n, view), 0., 1.));
	float fire = exp(-sq((abs(at_.x) * .55 - wave * 13. + 2.) * .7));
	float l = light_ * (.45 + .25 * max(n.y, 0.)) + rim * (.22 + .9 * light_) * (.8 + .4 * flash) + edge * (.07 + .45 * light_) + .10 * fire;
	if (front > .5 && own.z < 0.) {
		l += .62 * light_ * max(dot(n, vec3(0., .2, .98)), 0.);
		if (front < 1.5) l = face(l * 1.5);
		else {
			// A white shirt and a tie in the opening of the waistcoat.
			float down = (own.y - 1.02) / .25;
			l = mix(l, .74, step(abs(own.x), .062 * down) * step(0., down));
			l = mix(l, .16, step(abs(own.x), .012 + .008 * (1. - down)) * step(0., down));
		}
	}
	if (boss > .5) l *= mix(1., .35, calm(here(SCREEN_UV)));
	ALBEDO = out_(shade(l));
}"""

## The four lamps of the count and the two keys beside them.
const LAMPS := """shader_type spatial;
render_mode unshaded, cull_disabled, blend_mix, depth_draw_never;
""" + HEAD + """
uniform vec4 lit; uniform vec4 pop; uniform float key; uniform float ready;
varying float which; varying float sign_;
void vertex() {
	which = COLOR.r * 16.;
	sign_ = COLOR.g;
	int n = int(which + .5);
	vec2 home = vec2(UV2.x, RAIL);
	float s = n < 4 ? 1. + pop[n] : 1.;
	vec3 w = on_wall(home + (VERTEX.xy - UV2) * s);
	w.z += n < 4 ? .3 + pop[n] * 1.5 : .3;
	POSITION = seen(w, sign(PROJECTION_MATRIX[1][1]));
}
void fragment() {
	if (outside(SCREEN_UV)) discard;
	int n = int(which + .5);
	vec2 q = UV;
	float one = fwidth(q.x);
	float a = 0.; vec3 c = vec3(0.);
	if (n < 4) {
		float on = lit[n];
		if (sign_ > .5) { c = mix(shade(.17 + .45 * ready), tone * .06, smoothstep(.3, .6, on)); a = 1.; }
		else {
			float d = box(q, vec2(.52)) - .14;
			float face_ = smoothstep(one, -one, d + .09);
			float body = smoothstep(one, -one, d);
			c = mix(shade(.20 + .14 * ready + .5 * on), shade(.085 + .10 * ready + .86 * on - .12 * length(q) * (1. - on)), face_);
			a = max(body, .60 * on * exp(-max(d, 0.) * 7.) * smoothstep(1., .75, max(abs(q.x), abs(q.y))));
			c = mix(shade(.8), c, body);
		}
	} else {
		// A key in its lock.
		float r = length(q);
		float s = n == 4 ? 1. : -1.;
		float w = key * 1.5708;
		vec2 k = mat2(vec2(cos(w), s * sin(w)), vec2(-s * sin(w), cos(w))) * q;
		float plate = smoothstep(one, -one, r - .66);
		float bow = smoothstep(one, -one, min(box(k, vec2(.10, .46)) - .06, length(k - vec2(0., -.34)) - .22));
		float hole = smoothstep(one, -one, length(k - vec2(0., -.36)) - .08);
		float go = smoothstep(.75, 1., key);
		c = mix(shade(.14 + .3 * smoothstep(.10, .02, abs(r - .60))), shade(.55 + .4 * go), bow * (1. - hole));
		a = max(plate, .5 * go * smoothstep(1., .5, r));
	}
	ALBEDO = out_(c);
	ALPHA = a;
}"""

## Triangles on their way in. A path has four points in its transform: the way up, over and down.
const PATHS := """shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
""" + HEAD + """
varying vec2 p; varying float u; varying vec4 me; varying float t; varying float long_; varying float kind;
vec2 bend(vec2 a, vec2 b, vec2 c, vec2 d, float k) { float j = 1. - k; return j * j * j * a + 3. * j * j * k * b + 3. * j * k * k * c + k * k * k * d; }
void vertex() {
	mat4 m = MODEL_MATRIX;
	vec2 a = m[0].xy; vec2 b = vec2(m[0].z, m[1].x); vec2 c = m[1].yz; vec2 d = m[2].xy;
	me = INSTANCE_CUSTOM;      // Off at, in at, -, caught at.
	kind = UV2.x;
	t = (bar - me.x) / (me.y - me.x);
	float go = clamp(t, 0., 1.);
	// It surges with the beat.
	float beats = max(1., floor((me.y - me.x) * 4. + .5));
	go = pow(go, 1.15); go -= .55 * sin(6.28318 * beats * go) / (6.28318 * beats);
	long_ = distance(a, b) + distance(b, c) + distance(c, d);
	u = kind < .5 ? VERTEX.x * go : go;
	p = bend(a, b, c, d, u);
	vec2 way = normalize(bend(a, b, c, d, min(1., u + .01)) - bend(a, b, c, d, max(0., u - .01)));
	vec2 side = vec2(-way.y, way.x);
	float big = m[2].z;
	if (kind < .5) p += side * VERTEX.y * .0075 * big;
	else p += (side * VERTEX.x + way * VERTEX.y) * .031 * big * (1. + .16 * pulse);
	if (t < 0. || t > 1.6 || me.y <= me.x) p = vec2(9.);
	POSITION = seen(on_wall(p) + vec3(0., 0., .05), sign(PROJECTION_MATRIX[1][1]));
}
void fragment() {
	if (outside(SCREEN_UV)) discard;
	float gone = max(step(.001, me.w) * smoothstep(0., .25, bar - me.w), smoothstep(1., 1.5, t));
	float a;
	if (kind < .5) {
		// Dashes, and a glow that is brightest behind the head.
		float dash = smoothstep(.66, .5, abs(fract(u * long_ / .036) - .5) * 2.);
		float near = UV.x * UV.x;
		a = dash * near * smoothstep(.55, .25, abs(UV.y)) + .5 * near * near * near * smoothstep(1., .0, abs(UV.y));
	} else {
		a = 1. - step(.001, me.w);
	}
	a *= (1. - gone) * mix(1., .30, calm(p)) * step(p.y, FOOT);
	ALBEDO = out_(shade(kind < .5 ? .62 + .25 * flash : .95)) * a;
}"""

## What a hit leaves on the map: brackets snap shut, and a flower of light opens.
const BLOOMS := """shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
""" + HEAD + """
uniform vec3 other; uniform float now;
varying vec2 p; varying vec2 q; varying vec4 me; varying float t; varying float size;
void vertex() {
	me = INSTANCE_CUSTOM;      // Born at, how long it lives, its petals, its turn.
	t = (clock - me.x) / max(me.y, .01);
	q = VERTEX.xy;
	size = MODEL_MATRIX[0].x;
	p = MODEL_MATRIX[3].xy + q * size;
	if (t < 0. || t >= 1.) p = vec2(9.);
	POSITION = seen(on_wall(p) + vec3(0., 0., .08), sign(PROJECTION_MATRIX[1][1]));
}
void fragment() {
	if (outside(SCREEN_UV)) discard;
	float r = length(q);
	float px = fwidth(q.x);
	float w = max(px, .0020 / size);
	float a = atan(q.y, q.x) + me.w * 6.28318;
	float grow = 1. - pow(1. - t, 3.4);
	vec3 c = vec3(0.);
	for (int k = 0; k < 3; k++) {
		float f = float(k);
		float at = a * me.z + f * 3.14159 + (f - 1.) * t * 1.2;
		float far = grow * (.92 - .25 * f);
		float edge = far * (.62 + .38 * cos(at));
		float slope = far * .38 * me.z * sin(at) / max(r, .04);
		float d = (r - edge) / sqrt(1. + slope * slope);
		float body = step(d, 0.) * sq(r / max(edge, .01)) * .42;
		vec3 light_ = k == 1 ? other : shade(.60);
		c += light_ * (smoothstep(1.7, .6, abs(d) / w) + .20 * exp(-abs(d) / w * .22) + body) * smoothstep(.04, .35, grow - .08 * f);
	}
	// Sparks run ahead of the petals and fall a little.
	vec2 g = q + vec2(0., -.22 * t * t);
	float rays = me.z * 2.;
	float run = length(g);
	float side = abs(fract((atan(g.y, g.x) + me.w * 6.28318) * rays / 6.28318) - .5) * 6.28318 / rays * run / w;
	c += shade(.9) * smoothstep(1.8, .5, side) * smoothstep(grow - .24 * (1. - t), grow, run) * step(run, grow) * smoothstep(.45, .7, grow);
	c *= 1. - t * t;
	// Caught: four corners close on the spot before anything opens.
	vec2 b = abs(q);
	float snap = mix(.44, .26, smoothstep(0., .05, t));
	float corner = smoothstep(1.7, .6, abs(max(b.x, b.y) - snap) / w) * step(snap * .5, min(b.x, b.y));
	c += shade(.95) * corner * smoothstep(.20, .10, t) * step(me.z, 8.5);
	// Dim behind the words, and dimmer still behind the line that is being sung.
	ALBEDO = out_(min(c, vec3(1.))) * mix(1., mix(.24, .08, smoothstep(.10, .05, abs(p.y - now))), calm(p)) * smoothstep(1., .95, r * step(.2, t)) * smoothstep(FOOT, FOOT - .004, p.y);
}"""

const PAPERS := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + HEAD + """
uniform float joy_age;
varying float light_;
void vertex() {
	vec4 me = INSTANCE_CUSTOM;
	vec3 home = MODEL_MATRIX[3].xyz;
	float age = joy_age - (abs(home.x) * .07 + max(0., -home.z - 5.) * .04) - .10 - .15 * me.w;
	float slow = (1. - exp(-2.4 * age)) / 2.4;
	vec3 at = home + vec3(me.x, me.y, me.z) * slow;
	at.y -= .62 * max(0., age - .35) * (1. + .3 * age);
	at.x += .22 * sin(age * 3.1 + me.w * 40.) * min(age, 1.);
	float a = age * (5. - 2.4 * min(age, 1.6)) + me.w * 30.;
	vec3 x = vec3(cos(a * .6), .3 * sin(a), sin(a * .6));
	vec3 y = normalize(cross(vec3(sin(a), .4, cos(a)), x));
	vec3 n = normalize(cross(x, y));
	light_ = .42 + .45 * abs(n.z) + .1 * n.y;
	float s = (age < 0. || at.y < .1 || age > 5.) ? 0. : 1.;
	POSITION = seen(at + (x * VERTEX.x * .17 + y * VERTEX.y * .235) * s, sign(PROJECTION_MATRIX[1][1]));
}
void fragment() {
	if (outside(SCREEN_UV)) discard;
	ALBEDO = out_(shade(mix(light_, .13, calm(here(SCREEN_UV)))));
}"""

## At a triumph two squadrons leave the map and swing over everybody's heads, always below the words.
const FLOCK := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + HEAD + """
uniform float joy_age;
varying float tail; varying vec2 q; varying float t;
// They come straight at us from beside the lamps and sweep out past both edges.
vec3 way(float k, float side) {
	float away = mix(17.6, 3.2, k * (.85 + .15 * k));
	return vec3(side * away * lens.y * (.40 + (.5 * lens.x / lens.y + .2) * pow(k, 1.7)), 1.95 + .55 * sin(3.14159 * k), -away);
}
void vertex() {
	vec4 me = INSTANCE_CUSTOM;      // Its side, its place in the line.
	tail = UV2.x; q = UV;
	t = (joy_age - .2 - me.y * .42) / 2.0;
	float k = max(0., t - tail * (.012 + VERTEX.y * .11));
	vec3 at = way(k, me.x);
	// It always shows its face, like the ones on the map.
	vec3 look = normalize(at - eye);
	vec3 ahead = way(k + .01, me.x) - at;
	ahead = normalize(ahead - look * dot(ahead, look));
	vec3 side = cross(ahead, look);
	vec3 v = at + (tail > .5 ? side * VERTEX.x * .05 : (side * VERTEX.x + ahead * VERTEX.y) * .62 * smoothstep(0., .16, t) * (1. + .16 * pulse));
	if (t <= 0. || t >= 1.) v = eye + vec3(0., 0., 9.);
	q.y = k;
	POSITION = seen(v, sign(PROJECTION_MATRIX[1][1]));
}
void fragment() {
	if (outside(SCREEN_UV) || (tail > .5 && fract(q.y * 30.) > .6)) discard;
	ALBEDO = out_(shade(tail > .5 ? .62 : .88));
}"""

## What the teletype writes on the ledge.
const BOARD := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + HEAD + """
uniform vec2 home; uniform float told;
varying float x;
void vertex() { x = VERTEX.x; POSITION = seen(on_wall(home + vec2(VERTEX.x, -VERTEX.y)) + vec3(0., 0., .05), sign(PROJECTION_MATRIX[1][1])); }
void fragment() {
	if (outside(SCREEN_UV) || x > told) discard;
	ALBEDO = out_(shade(.68));
}"""

static var _made := {}

static func paint(code: String) -> ShaderMaterial:
	if not _made.has(code):
		_made[code] = Shader.new()
		_made[code].code = code
	var it := ShaderMaterial.new()
	it.shader = _made[code]
	return it
