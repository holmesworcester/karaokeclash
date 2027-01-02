extends Node3D
## A hill overlook at its true shape: the real ground out to the far side of the bay, the streets lit on it,
## the buildings that are near or tall, the towers and bridges where they stand, and fog coming in off the
## ocean. The pit is a level lookout on top. What it reads is made by scripts/city_hills.py.

const Kit := preload("res://themes/sideshow/kit.gd")
const Lot := preload("res://themes/sideshow/lot.gd")
const Solids := preload("res://themes/sideshow/solids.gd")
const EDGE := 22.4           ## The lookout: the flat ground of the pit ends here.
const LEVEL := 340.0         ## How far a street's own ground reaches, where the pit is in one.
const PIT := 1               ## The same layers as the theme: what every camera sees, and
const ROAD := 2              ## what the mirrors under the ground leave out.

## The low sun, soft noise, and the shadow of the tower, for everything that is seen out there.
const AIR := """
uniform float t;
uniform sampler2D soft : repeat_enable, filter_linear_mipmap;
uniform vec3 horizon;
uniform vec4 mast = vec4(0., -9999., 0., 0.);    // The tower: its foot, and which way it is turned.
const vec3 SUN = vec3(-.9266, .3746, .0324);     // In the west, 22 degrees up: city_hills.py and lot.gd have the same.
float h1(vec2 a) { a = fract(a * vec2(123.34, 456.21)); a += dot(a, a + 45.32); return fract(a.x * a.y); }
float grain(vec2 p) { return textureLod(soft, p, 0.).r; }
vec3 daylight(vec3 n, float sun, float sky) {
	return vec3(1.30, .92, .56) * max(0., dot(n, SUN)) * 1.15 * sun + vec3(.25, .33, .50) * (.55 + .45 * n.y) * sky + vec3(.10, .085, .05) * (1. - n.y) * sky;
}
// How much of the sun the three legs of the tower, its belts and its crown take from a point behind it.
float in_shadow(vec3 p, float wide) {
	vec2 s = normalize(SUN.xz);
	vec2 to = mast.xz - p.xz;
	float along = dot(to, s), u = dot(to, vec2(-s.y, s.x));
	if (mast.y < -9000. || along < 0. || along > 2600. || abs(u) > 48.) return 0.;
	float v = p.y + along * SUN.y / length(SUN.xz) - mast.y;
	if (v < 0. || v > 292.) return 0.;
	float r = v < 163. ? mix(26.4, 10.6, v / 163.) : min(17.6, mix(10.6, 17.6, (v - 163.) / 66.));
	float d = 99.;
	for (int k = 0; k < 3; k++) {
		float a = mast.w + float(k) * 2.0944;
		d = min(d, abs(u + r * dot(vec2(cos(a), sin(a)), vec2(-s.y, s.x))));
	}
	float edge = .8 + along * .004;
	float leg = smoothstep(wide + edge, wide - edge, d) * (v > 232. ? .5 : 1.);
	float belt = max(max(smoothstep(6., 3., abs(v - 45.)), smoothstep(6., 3., abs(v - 108.))), smoothstep(6., 3., abs(v - 163.))) * smoothstep(r, r - 3., abs(u));
	float crown = smoothstep(6., 3., abs(v - 229.)) * smoothstep(30., 27., abs(u)) * .8;
	return max(leg, max(belt, crown));
}
"""

const LAND := """shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
%s
uniform sampler2D map : filter_linear_mipmap_anisotropic, repeat_disable;
uniform float span;          // Metres from the pit to the edge of that map.
uniform vec3 grass_low;
uniform vec3 grass_high;
uniform float paved = 0.;    // A pit downtown: what is near is built over, not grass.
varying vec3 at;
varying vec3 out_n;
varying vec2 lit;
void vertex() { at = VERTEX; out_n = NORMAL; lit = COLOR.rg; }
void fragment() {
	vec2 uv = at.xz / (2. * span) + .5;
	vec3 m = texture(map, uv).rgb;
	float built = textureLod(map, uv, 4.5).r;
	vec3 n = normalize(out_n);
	vec3 view = CAMERA_POSITION_WORLD - at;
	float dist = length(view); view /= dist;
	float near_ = 1. - smoothstep(60., 420., dist);
	// Tussocks and sheep tracks: the light catches on bumps that the net of the ground is too coarse for.
	vec2 e = vec2(.8, 0.);
	float b0 = grain(at.xz / 31.) + .5 * grain(at.xz / 9.) * near_;
	float bx = grain((at.xz + e.xy) / 31.) + .5 * grain((at.xz + e.xy) / 9.) * near_;
	float bz = grain((at.xz + e.yx) / 31.) + .5 * grain((at.xz + e.yx) / 9.) * near_;
	float rough = mix(.9, 1.9, near_);
	vec3 bump = normalize(n + vec3(b0 - bx, 0., b0 - bz) * rough);
	float patch_ = grain(at.xz / 340.), fine = grain(at.xz / 57. + .2), blade = grain(at.xz / 5.) - .5;
	// New grass after the rains: deep green where it is wet, yellow-green on the crests, and the brown of last
	// year and of bare paths showing through.
	vec3 dye = mix(grass_low, grass_high, smoothstep(.34, .70, patch_ * .55 + fine * .5));
	dye = mix(dye, grass_high * vec3(1.15, .95, .9), smoothstep(.55, .75, grain(at.xz / 130. + .7)) * .5);
	dye = mix(dye, vec3(.16, .105, .050), smoothstep(.66, .78, grain(at.xz / 23. + .6) * .6 + patch_ * .4) * .55);
	dye = mix(dye, vec3(.042, .080, .024), smoothstep(.56, .74, grain(at.xz / 190. + .4) * .65 + fine * .4) * .7);
	// Red chert where it is too steep for grass.
	dye = mix(dye, vec3(.17, .085, .050) * (.6 + .9 * grain(at.xz / 7. + at.y * .09)), smoothstep(.80, .66, n.y + (fine - .5) * .25));
	float leaf = 1. - smoothstep(.3, .7, m.b) * .6;
	dye = mix(dye, vec3(.030, .060, .024) * (.6 + .9 * fine), smoothstep(.3, .7, m.b) * smoothstep(900., 1700., length(at.xz)));
	dye *= 1. + blade * .75 * near_;
	float off = smoothstep(700., 1400., length(at.xz));
	float town = smoothstep(.004, .030, built) * (1. - smoothstep(.3, .7, m.b)) * mix(.25, 1., off);
	float dice = h1(floor(at.xz / 13.));
	vec3 roof = mix(mix(vec3(.20, .20, .20), vec3(.62, .58, .52), dice), vec3(.45, .19, .11), step(.88, fract(dice * 17.)));
	roof = mix(roof, vec3(.46, .43, .40), smoothstep(1800., 5000., dist));
	// Street trees and back gardens between the roofs.
	roof = mix(roof, vec3(.034, .075, .028), step(.80, h1(floor(at.xz / 9.) + 3.)));
	town = max(town, paved * (1. - smoothstep(.3, .7, m.b)) * (1. - smoothstep(1800., 3200., length(at.xz))));
	dye = mix(dye, roof, town * .88);
	float sun = lit.x * (1. - .8 * in_shadow(at, 2.6));
	vec3 c = dye * daylight(mix(bump, n, town), sun, lit.y);
	// Looking into the sun, grass glows.
	float into = pow(max(0., dot(-view, SUN)), 3.);
	c += dye * vec3(1.5, 1.25, .35) * into * sun * (1. - town) * leaf * .75;
	// Streets as pale lines between the blocks.
	c = mix(c, vec3(.19, .18, .17), smoothstep(.15, .75, m.r) * off * .55);
	// The bay and the ocean, with the sky in them at a low angle and the sun glittering toward the west.
	float wet = smoothstep(.4, .6, m.g);
	float low = pow(1. - clamp(view.y, 0., 1.), 5.);
	float ripple = grain(at.xz / 90. + t * .02) - .5;
	vec3 water = mix(vec3(.020, .080, .140), horizon * .8, clamp(low * .7 + ripple * .25, 0., 1.));
	vec3 glint = reflect(-view, normalize(vec3(ripple * .25, 1., (grain(at.xz / 37. - t * .03) - .5) * .25)));
	water += vec3(1., .72, .40) * pow(max(0., dot(glint, SUN)), 40.) * 1.2;
	ALBEDO = mix(c, water, wet);
}
"""

const HOUSE := """shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
%s
varying vec3 at;
varying vec3 out_n;
varying flat vec3 dye;
varying flat vec2 more;      // Which house this is, and how tall.
varying flat float sun;
void vertex() { at = VERTEX; out_n = NORMAL; dye = COLOR.rgb; sun = COLOR.a; more = UV2; }
float in_(float x, float h, float w) { return smoothstep(h + w, h - w, abs(x)); }
void fragment() {
	vec3 n = normalize(out_n);
	vec3 light = daylight(n, sun * (1. - .8 * in_shadow(at, 2.6)), 1.);
	vec3 c = dye * light;
	if (UV.x >= 0.) {
		bool home = more.y < 17.;         // Row houses, and everything taller.
		vec2 size = home ? vec2(3.7, 3.1) : vec2(2.6, 3.5);
		vec2 q = vec2(UV.x, UV.y - (home ? 2.9 : 4.)) / size;
		vec2 f = fract(q) - .5;
		vec2 w = fwidth(q) * .7;
		float away = clamp(max(w.x, w.y) * 1.8 - .3, 0., 1.);
		float dice = h1(floor(q) + floor(more.x * 331.));
		vec2 half_ = home ? vec2(.25, .30) : vec2(.40, .34);
		float pane = in_(f.x, half_.x, w.x) * in_(f.y, half_.y, w.y);
		float frame = in_(f.x, half_.x + .055, w.x) * in_(f.y, half_.y + .06, w.y) - pane;
		float above = step(0., q.y) * step(UV.y, more.y - .9);
		vec3 glass = mix(vec3(.030, .045, .070), horizon * .55, (.25 + .5 * dice) * (.4 + .6 * clamp(f.y + .5, 0., 1.)));
		// The low sun in the panes that face it.
		glass += vec3(2.2, 1.35, .6) * (.10 + .25 * pow(fract(dice * 37.), 4.)) * smoothstep(.35, .9, dot(n, SUN)) * sun;
		glass *= 1. - .5 * max(in_(f.x, .012, w.x), 0.) * (1. - away);
		vec3 trim = mix(dye, vec3(.86, .83, .76), .7) * light;
		vec3 near_c = mix(mix(c, trim, clamp(frame, 0., 1.) * .9), glass, pane);
		c = mix(c, mix(near_c, mix(c, glass, .30), away), above);
		// A garage and a front door underneath, and a cornice on top.
		if (home) {
			float g = fract(UV.x / 7.4) * 7.4;
			float wg = fwidth(UV.x);
			float garage = in_(g - 2.1, 1.25, wg) * step(.1, UV.y) * in_(UV.y - 1.1, 1.05, fwidth(UV.y));
			float door = in_(g - 5.4, .5, wg) * in_(UV.y - 1.2, 1.1, fwidth(UV.y));
			c = mix(c, mix(vec3(.55, .50, .44), dye, .3) * light * (.75 + .25 * step(.12, fract(UV.y * 2.))), garage * (1. - away));
			c = mix(c, vec3(.10, .07, .06) * light, door * (1. - away));
		}
		c = mix(c, trim * 1.05, in_(UV.y - more.y + .35, .22, fwidth(UV.y)));
		c *= 1. - .35 * in_(UV.y - more.y + .75, .18, fwidth(UV.y));
		c *= mix(.62, 1., smoothstep(0., 2.5, UV.y));
	}
	ALBEDO = c;
}
"""

## Steel, tarmac, stone and grass: its own color, and as much shine of its own as UV2.y says. Where UV2.x is 1 it is
## a blade of grass, which bends by UV2.y and lets the sun through.
const PAINT := """shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;
%s
varying vec3 at;
varying vec3 out_n;
varying vec3 dye;
varying float glow;
varying flat float grass;
void vertex() {
	grass = step(.5, UV2.x) * step(UV2.x, 1.5);
	if (grass > .5) VERTEX.xz += vec2(.13, .05) * UV2.y * (sin(t * 2.3 + VERTEX.x * .35 + VERTEX.z * .2) + .5 * sin(t * 5.1 + VERTEX.z * 1.7));
	at = VERTEX; out_n = NORMAL; dye = COLOR.rgb; glow = UV2.y;
}
void fragment() {
	vec3 n = normalize(out_n);
	vec3 view = normalize(CAMERA_POSITION_WORLD - at);
	float sun = at.y > mast.y + 20. && length(at.xz - mast.xz) < 60. ? 1. : 1. - .8 * in_shadow(at, 2.6);
	vec3 c = dye * (daylight(n, sun, 1.) + glow * .25 * (1. - grass));
	c += dye * vec3(1.5, 1.25, .35) * pow(max(0., dot(-view, SUN)), 3.) * grass * glow * sun * 2.2;
	ALBEDO = c;
}
"""

## Trees and brush: a card that always faces the camera, cut out as clumps of leaves that the sun gets into.
const TREE := """shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;
%s
varying flat vec4 own;       // Dice, how much is trunk, how wide for its height, sunlit.
varying vec3 at;
varying flat vec3 side;
void vertex() {
	own = INSTANCE_CUSTOM;
	vec3 foot = MODEL_MATRIX[3].xyz;
	float tall = length(MODEL_MATRIX[1].xyz);
	vec3 to = CAMERA_POSITION_WORLD - foot;
	side = normalize(vec3(to.z, 0., -to.x));
	// Seen from above, a card leans back to face the eye.
	vec3 up = normalize(vec3(0., 1., 0.) - normalize(to) * clamp(normalize(to).y, 0., .75));
	float sway = sin(t * .9 + own.x * 40.) * .012 * UV.y;
	at = foot + side * (VERTEX.x + sway) * tall * own.z + up * (VERTEX.y + .5) * tall;
	VERTEX = (inverse(MODEL_MATRIX) * vec4(at, 1.)).xyz;
}
void fragment() {
	vec2 p = vec2(UV.x - .5, 1. - UV.y);          // From the foot up.
	float trunk = own.y, seed_ = own.x * 17.;
	float d = -1.;
	vec2 mid = vec2(0.);
	// Seven clumps of leaves, high up on a gum tree and right down to the ground on a bush.
	for (int k = 0; k < 7; k++) {
		float a = h1(vec2(seed_, float(k))), b = h1(vec2(float(k) + 3., seed_));
		vec2 c = vec2((a - .5) * .58, mix(trunk + .14, .84, float(k) / 6.) + (b - .5) * .06);
		c.x *= 1. - .55 * abs(c.y - trunk - .2);
		float r = mix(.19, .12, float(k) / 6.) * (.8 + .5 * b);
		float e = 1. - length((p - c) * vec2(1., 1.25)) / r;
		if (e > d) { d = e; mid = (p - c) / r; }
	}
	float px = fwidth(p.y) * 9.;
	float leaf = grain(p * 1.15 + seed_), small = grain(p * 3.1 + seed_ * 1.7);
	float cut = d + (leaf - .5) * 1.1 + (small - .5) * .9 * (1. - clamp(px, 0., 1.));
	float bark = step(abs(p.x + (leaf - .5) * .03 * p.y), .012 + .012 * (1. - p.y)) * step(p.y, trunk + .32) * step(.01, trunk);
	if (cut < .12 && bark < .5) discard;
	vec3 eye = normalize(CAMERA_POSITION_WORLD - at);
	vec3 n = normalize(side * mid.x + vec3(0., 1., 0.) * (mid.y + .25) + eye * .55 + vec3(leaf - .5, small - .5, 0.) * 1.2);
	vec3 dye = mix(vec3(.040, .070, .026), vec3(.105, .135, .050), smoothstep(.3, .7, small) * .7 + .3 * own.x);
	if (cut < .12) { dye = vec3(.26, .20, .15); n = normalize(side * sign(p.x) + eye); }
	float deep = smoothstep(.0, .75, p.y) * .6 + .4;        // Dark inside and underneath.
	vec3 c = dye * daylight(n, own.w, 1.) * deep * (.65 + .5 * small);
	float into = pow(max(0., dot(-eye, SUN)), 4.);
	c += vec3(.30, .26, .07) * into * own.w * (1. - smoothstep(.12, .75, cut)) * .8;      // Edges lit from behind.
	ALBEDO = c;
}
"""

## The fog and the air, laid over everything at once: for each pixel it asks how far off what is there is, and
## walks that far. It is painted on the inside of a great ball, and comes before the smoke and the sparks.
const VEIL := """shader_type spatial;
render_mode unshaded, cull_front, shadows_disabled, blend_premul_alpha, depth_draw_never, depth_test_disabled;
%s
uniform sampler2D depth_ : hint_depth_texture, filter_nearest, repeat_disable;
uniform sampler2D fogmap : filter_linear, repeat_disable;   // Where it goes, and how high.
uniform float span;
uniform float base;          // How far the pit is above the sea.
uniform float steps = 1.;    // Fewer and longer steps when the machine is busy.
// How thick the fog is at a point, per metre, and how far up in it the point is. The map says which parts of the
// city it covers; noise blown along from the ocean tears that into banks and rags with clear air between. Last is
// whether there may be any about here.
vec3 thick(vec3 p, float step_) {
	vec2 m = textureLod(fogmap, p.xz / (2. * span) + .5, 0.).rg;
	if (m.r < .03) return vec3(0.);
	vec2 blown = vec2(t * 21., t * 4.);
	float bank = grain((p.xz - blown) / 4200.);
	float rag = grain((p.xz - blown * 1.5) / 1500. + p.y * .0010);
	float puff = 1. - abs(2. * grain((p.xz - blown * 1.9) / 620. - p.y * .0016) - 1.);
	float wisp = grain((p.xz - blown * 2.6) / 210. - p.y * .0045);
	float fine = 1. - smoothstep(60., 260., step_);
	wisp = mix(.5, wisp, fine);
	float n = bank * .46 + rag * .36 + puff * .10 + wisp * .08 - .5;
	float top = m.g * 600. - base + (rag - .5) * 210. + (puff - .6) * 80. + (wisp - .5) * 55.;
	// Hard-edged: a place is in a bank or it is in clear air. The thicker the map, the more of it is in one.
	float body = smoothstep(-.014 - step_ * .00012, .050 + step_ * .00020, n + (m.r - .93) * .34) * smoothstep(.03, .18, m.r);
	float d = body * smoothstep(top + 8. + step_ * .35, top - 30. - step_ * .5, p.y) * smoothstep(top - 270., top - 150., p.y);
	return vec3(d * .0150 * smoothstep(80., 260., length(p.xz)), clamp((p.y - top + 120.) / 120., 0., 1.), 1.);
}
void fragment() {
	float deep = textureLod(depth_, SCREEN_UV, 0.).r;
	vec4 v = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2. - 1., max(deep, 1e-7), 1.);
	vec3 eye = CAMERA_POSITION_WORLD;
	vec3 at = (INV_VIEW_MATRIX * vec4(v.xyz / v.w, 1.)).xyz;
	vec3 way = at - eye;
	float far = length(way); way /= far;
	bool sky = deep < 4.7e-6;
	if (sky) far = 24000.;
	float toward = max(0., dot(way, SUN));
	float lid = 440. - base, reach = min(far, 16000.), first = 0.;
	// Only the part of the sight line that runs through the fog's layer is walked.
	if (abs(way.y) > .0005) {
		float a_ = (lid - eye.y) / way.y, b_ = (-base - eye.y) / way.y;
		first = clamp(min(a_, b_), 0., reach);
		reach = clamp(max(a_, b_), 0., reach);
	} else if (eye.y > lid) reach = 0.;
	float jig = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(.06711056, .00583715))));
	float clear = 1., s = first, still = 9.;
	vec3 got = vec3(0.);
	vec3 pale = mix(mix(horizon * 1.1, vec3(1.10, .86, .58), .8 * pow(toward, 3.5)), vec3(1.34, .82, .36), .7 * pow(toward, 9.));
	float long_ = 0., within = 0.;
	s += jig * max(9., s * .022) / steps;
	for (int k = 0; k < 150; k++) {
		if (s >= reach || clear < .02) break;
		float walk = max(24., s * .056) / steps;      // Long steps through clear air,
		float fine = walk * min(.10 + .05 * within, .5);      // and short ones from where fog begins, longer as it goes in.
		vec3 p = eye + way * s;
		vec3 f = thick(p, fine);
		if (f.x > 0. && still > 3.) {          // Just entered: back to where it was still clear.
			s = max(first, s - long_ + walk * .10 * jig);
			still = 0.; within = 0.; long_ = fine;
			continue;
		}
		still = f.x > 0. ? 0. : still + 1.;
		within = f.x > 0. ? within + 1. : max(0., within - 1.);
		// Where there is none on the map it strides; where there may be some it looks closer.
		long_ = still > 3. ? walk * (f.z > 0. ? .36 : 1.) : fine;
		if (f.x > 0.) {
			float a = exp(-f.x * min(long_, reach - s + .01));
			// Gold where the sun gets to it, blue underneath and behind the next billow, and white fire at the
			// edges toward the sun. The tower throws its shadow right through it.
			float shade = exp(-(thick(p + SUN * 70., fine).x * 90. + thick(p + SUN * 210., fine).x * 170.));
			shade *= 1. - .85 * in_shadow(p, 5.);
			vec3 tint = mix(vec3(.25, .32, .47), vec3(.50, .56, .68), f.y) + vec3(.98, .72, .46) * shade * (.18 + .82 * f.y) * (.62 + 1.1 * pow(toward, 6.));
			tint = mix(pale, tint, exp(-s * .000028));
			got += tint * (1. - a) * clear;
			clear *= a;
		}
		s += long_;
	}
	// The air itself: a little blue over the near hills, and pale gold at the horizon.
	float air = sky ? 1. - .45 * smoothstep(.06, -.01, way.y) : exp(-far * .000030 * (1. + 2.2 * pow(toward, 4.)));
	ALBEDO = got + pale * (1. - air) * clear;
	ALPHA = 1. - clear * air;
	PREMUL_ALPHA_FACTOR = 1.;
}
"""

var hero := Vector3.ZERO     ## Where the cameras look first, and
var views: Array = []        ## every shot they take turns at (see eye.gd).
var looks: Array[ShaderMaterial] = []
var veil: ShaderMaterial     ## The fog.
var roofs: Texture2D         ## In a street, how high the houses are, for their shadows.
var street := false          ## The pit is in a street, and street.gd builds what stands round it.
var reach := 27000.0         ## How far a camera must see.
var _data := {}
var _noise: ImageTexture
var _fog_map: ImageTexture

func _init(spec: Dictionary, data: Dictionary, lights: Image, fog_at: Image) -> void:
	_data = data
	street = spec.hills.get("street", false)
	_noise = Lot.noise(FastNoiseLite.TYPE_SIMPLEX_SMOOTH, 0.012, 11, 4)
	_fog_map = ImageTexture.create_from_image(fog_at)
	var sky: Dictionary = spec.hills.get("sky", {})
	var horizon := Color.html(sky.get("low", "#c3d2e2")).srgb_to_linear() * 0.9
	lights.generate_mipmaps()
	var land := _look(LAND, horizon)
	land.set_shader_parameter("map", ImageTexture.create_from_image(lights))
	var grass: Array = spec.hills.get("grass", ["#4f8f24", "#98b83c"])
	for k in 2:
		var tone := Color.html(grass[k]).srgb_to_linear()
		land.set_shader_parameter(["grass_low", "grass_high"][k], Vector3(tone.r, tone.g, tone.b))
	land.set_shader_parameter("paved", 1.0 if street else 0.0)
	_show(_land(), land, ROAD)
	land.set_shader_parameter("span", float(_data.far))
	_show(_houses(), _look(HOUSE, horizon), ROAD)
	_trees(_look(TREE, horizon))
	var steel := _look(PAINT, horizon)
	var near := Solids.new()
	_roads(near)
	if not street:
		_scrub(near)
	_show(near.mesh(), steel, ROAD)
	var towers := Solids.new()
	for tower in data.towers:
		_mast(towers, Vector3(tower.at[0], tower.at[1], tower.at[2]), tower.height, deg_to_rad(tower.turn))
	if not street:
		_wall(towers)
	_show(towers.mesh(), steel, PIT)
	var far := Solids.new()
	for bridge in data.bridges:
		_bridge(far, bridge)
	if not data.bridges.is_empty():
		_show(far.mesh(), steel, ROAD)
	var dome := SphereMesh.new()
	dome.radius = reach * 0.86
	dome.height = dome.radius * 2
	dome.radial_segments = 48
	dome.rings = 24
	veil = _look(VEIL, horizon)
	veil.render_priority = -10
	veil.set_shader_parameter("fogmap", _fog_map)
	veil.set_shader_parameter("span", float(_data.far))
	veil.set_shader_parameter("base", float(_data.base))
	_show(dome, veil, ROAD)
	for view in data.views:
		var shot: Dictionary = view.duplicate()
		shot.at = Vector3(view.at[0], view.at[1], view.at[2])
		views.append(shot)
	if views:
		hero = views[0].at

func _look(code: String, horizon: Color) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = code % AIR
	it.set_shader_parameter("soft", _noise)
	if _data.towers:
		var mast: Dictionary = _data.towers[0]
		it.set_shader_parameter("mast", Vector4(mast.at[0], mast.at[1], mast.at[2], deg_to_rad(mast.turn)))
	it.set_shader_parameter("horizon", Vector3(horizon.r, horizon.g, horizon.b))
	looks.append(it)
	return it

func _show(mesh: Mesh, look: Material, layer: int) -> void:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	it.material_override = look
	it.layers = layer
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(it)

# The ground

## Ring by ring round the pit, finer near it.
func _land() -> ArrayMesh:
	var rings: Array = _data.rings
	var segments := int(_data.segments)
	var heights: Array = _data.heights
	var points := PackedVector3Array()
	points.resize(rings.size() * segments)
	for i in rings.size():
		for k in segments:
			var a := TAU * k / segments
			var high: float = heights[i * segments + k]
			# Under a street's own ground, so that the two never fight over the same spot.
			if street and rings[i] < LEVEL + 5.0:
				high -= 1.0
			points[i * segments + k] = Vector3(rings[i] * sin(a), high, -rings[i] * cos(a))
	var normals := PackedVector3Array()
	normals.resize(points.size())
	var order := PackedInt32Array()
	for i in rings.size():
		for k in segments:
			var here := i * segments + k
			var out := points[mini(i + 1, rings.size() - 1) * segments + k] - points[maxi(i - 1, 0) * segments + k]
			var round_ := points[i * segments + (k + 1) % segments] - points[i * segments + (k + segments - 1) % segments]
			var n := round_.cross(out).normalized()
			normals[here] = n if n.y > 0 else -n
			if i + 1 < rings.size():
				var next := i * segments + (k + 1) % segments
				# Clockwise seen from above, which is the front.
				order.append_array([here, here + segments, next, next, here + segments, next + segments])
	var colors := PackedColorArray()
	colors.resize(points.size())
	for k in points.size():
		colors[k] = Color(_data.sun[k] / 99.0, _data.sky[k] / 99.0, 0)
	var lists := []
	lists.resize(Mesh.ARRAY_MAX)
	lists[Mesh.ARRAY_VERTEX] = points
	lists[Mesh.ARRAY_NORMAL] = normals
	lists[Mesh.ARRAY_COLOR] = colors
	lists[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, lists)
	return mesh

## Rows of [foot, top, [x, z, ...]].
func _houses() -> ArrayMesh:
	var points := PackedVector3Array()
	var normals := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var rolls := PackedVector2Array()
	var dice := RandomNumberGenerator.new()
	dice.seed = 415
	var paints := ["#d8cfbc", "#c9b8a0", "#b7c2c8", "#d9b9a2", "#e6e1d4", "#a8a49c", "#b98d78", "#c8c4a8"].map(func(c): return Color.html(c).srgb_to_linear())
	var tall_ := [0.0, 1.0]        # Of the house in hand: how tall it is, and how much sun it gets.
	var put := func(p: Vector3, n: Vector3, c: Color, uv: Vector2, roll: float) -> void:
		points.append(p)
		normals.append(n)
		colors.append(Color(c, tall_[1]))
		uvs.append(uv)
		rolls.append(Vector2(roll, tall_[0]))
	for row in _data.buildings:
		var plan := PackedVector2Array()
		for k in range(0, row[2].size() - 1, 2):
			plan.append(Vector2(row[2][k], row[2][k + 1]))
		var tris := Geometry2D.triangulate_polygon(plan)
		if tris.is_empty():
			continue
		var turned := 0.0
		for k in plan.size():
			turned += plan[k].cross(plan[(k + 1) % plan.size()])
		if turned < 0:
			plan.reverse()
			tris = Geometry2D.triangulate_polygon(plan)
		var foot: float = row[0] - 1.5
		var top: float = row[1]
		tall_[0] = top - foot
		tall_[1] = sunlit(plan[0].x, plan[0].y)
		var tall: bool = top - foot > 40
		var wall: Color = Color(0.20, 0.24, 0.30) if tall and dice.randf() < 0.7 else paints[dice.randi() % paints.size()]
		var roll := dice.randf()
		var gone := 0.0
		for k in plan.size():
			var a := plan[k]
			var b := plan[(k + 1) % plan.size()]
			var way := (b - a).normalized()
			var n := Vector3(way.y, 0, -way.x)
			var long := a.distance_to(b)
			var corners := [[Vector3(a.x, foot, a.y), Vector2(gone, 0)], [Vector3(b.x, foot, b.y), Vector2(gone + long, 0)],
					[Vector3(b.x, top, b.y), Vector2(gone + long, top - foot)], [Vector3(a.x, top, a.y), Vector2(gone, top - foot)]]
			for three in [[0, 2, 1], [0, 3, 2]]:
				var facing: Vector3 = (corners[three[1]][0] - corners[three[0]][0]).cross(corners[three[2]][0] - corners[three[0]][0])
				for j in ([0, 2, 1] if facing.dot(n) > 0 else [0, 1, 2]):
					put.call(corners[three[j]][0], n, wall, corners[three[j]][1], roll)
			gone += long
		var roof: Color = paints[dice.randi() % paints.size()] * 0.6
		for k in range(0, tris.size(), 3):
			var face := [0, 1, 2].map(func(j): return Vector3(plan[tris[k + j]].x, top, plan[tris[k + j]].y))
			for j in ([0, 2, 1] if (face[1] - face[0]).cross(face[2] - face[0]).y > 0 else [0, 1, 2]):
				put.call(face[j], Vector3.UP, roof, Vector2(-1, 0), roll)
	var lists := []
	lists.resize(Mesh.ARRAY_MAX)
	lists[Mesh.ARRAY_VERTEX] = points
	lists[Mesh.ARRAY_NORMAL] = normals
	lists[Mesh.ARRAY_COLOR] = colors
	lists[Mesh.ARRAY_TEX_UV] = uvs
	lists[Mesh.ARRAY_TEX_UV2] = rolls
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, lists)
	return mesh

## Rows of [width, [x, y, z, ...]]: tarmac with its lines near by, and footpaths of trodden earth.
func _roads(s: Solids) -> void:
	for road in _data.roads:
		var line := PackedVector3Array()
		for k in range(0, road[1].size() - 2, 3):
			line.append(Vector3(road[1][k], road[1][k + 1], road[1][k + 2]))
		var wide: float = road[0] / 2.0
		var earth := wide < 1.5
		for k in line.size() - 1:
			var way := line[k + 1] - line[k]
			var across := Vector3(-way.z, 0, way.x).normalized()
			var strip := func(from: float, to: float, high: float) -> void:
				var up := Vector3(0, high, 0)
				s.plate(line[k] + across * to + up, line[k + 1] + across * to + up, line[k + 1] + across * from + up, line[k] + across * from + up)
			s.also = 0.0
			s.paint = Color(0.23, 0.155, 0.085) if earth else Color(0.105, 0.105, 0.112)
			strip.call(-wide * (0.7 if earth else 1.0), wide * (0.7 if earth else 1.0), -0.3 if earth else 0.0)
			if not earth and wide > 3.0 and line[k].length() < 420.0:
				s.paint = Color(0.62, 0.42, 0.06)
				strip.call(-0.22, -0.09, 0.07)
				strip.call(0.09, 0.22, 0.07)
				s.paint = Color(0.62, 0.61, 0.57)
				strip.call(-wide + 0.3, -wide + 0.42, 0.07)
				strip.call(wide - 0.42, wide - 0.3, 0.07)

## The woods, the trees in gardens, and the brush on the open hill, all as one field of cards.
func _trees(look: Material) -> void:
	var dice := RandomNumberGenerator.new()
	dice.seed = 94114
	var spots := []        # [foot, height, trunk, how wide for its height]
	for k in range(0, _data.trees.size() - 3, 4):
		var tall: float = _data.trees[k + 3]
		var gum := tall > 12.0
		spots.append([Vector3(_data.trees[k], _data.trees[k + 1], _data.trees[k + 2]), tall, dice.randf_range(0.22, 0.40) if gum else dice.randf_range(0.08, 0.2),
				dice.randf_range(0.50, 0.72) if gum else dice.randf_range(0.8, 1.05)])
	if not street:
		for k in 420:      # Coyote brush, in thickets.
			var mid := Vector2.from_angle(dice.randf() * TAU) * (EDGE + 7.0 + pow(dice.randf(), 1.3) * 420.0)
			for n in dice.randi_range(2, 7):
				var at := mid + Vector2(dice.randfn(0, 3.2), dice.randfn(0, 3.2))
				if at.length() > EDGE + 3.0:
					spots.append([Vector3(at.x, height(at.x, at.y) - 0.25, at.y), dice.randf_range(0.9, 2.5), 0.0, dice.randf_range(1.2, 1.7)])
	if spots.is_empty():
		return
	var card := QuadMesh.new()
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.use_custom_data = true
	many.mesh = card
	many.instance_count = spots.size()
	for k in spots.size():
		var it: Array = spots[k]
		many.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * it[1]), it[0]))
		many.set_instance_custom_data(k, Color(dice.randf(), it[2], it[3], sunlit(it[0].x, it[0].z)))
	var field := MultiMeshInstance3D.new()
	field.multimesh = many
	field.material_override = look
	field.layers = ROAD
	field.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	field.custom_aabb = AABB(Vector3(-3000, -600, -3000), Vector3(6000, 1600, 6000))
	add_child(field)

## What grows and lies on the open ground round the lookout: grass that moves, poppies, and red rock.
func _scrub(s: Solids) -> void:
	var dice := RandomNumberGenerator.new()
	dice.seed = 94114
	var tuft := FastNoiseLite.new()
	tuft.frequency = 0.045
	for k in 64000:
		var at := Vector2.from_angle(dice.randf() * TAU) * (EDGE + 0.1 + pow(dice.randf(), 1.7) * 125.0)
		var lush := tuft.get_noise_2d(at.x, at.y)
		if dice.randf() > 0.55 + lush * 1.4:
			continue
		var foot := Vector3(at.x, height(at.x, at.y) - 0.05, at.y)
		var side := Vector3(dice.randf_range(-1, 1), 0, dice.randf_range(-1, 1)).normalized() * (0.035 + 0.0006 * at.length())
		var tip := foot + Vector3(dice.randf_range(-0.16, 0.16), dice.randf_range(0.22, 0.55) * (1.0 + lush * 0.7), dice.randf_range(-0.16, 0.16))
		s.made_of = 1
		s.also = 0.0
		s.paint = Color(0.045, 0.125, 0.016)
		var first := s.dot(foot - side, Vector3.UP)
		s.dot(foot + side, Vector3.UP)
		s.also = 1.0
		s.paint = Color(0.150, 0.290, 0.035).lerp(Color(0.400, 0.440, 0.100), dice.randf())
		s.dot(tip, Vector3.UP)
		s.order.append_array([first, first + 1, first + 2])
	for k in 70:       # California poppies, in drifts.
		var mid := Vector2.from_angle(dice.randf() * TAU) * (EDGE + 3.0 + pow(dice.randf(), 1.4) * 70.0)
		for n in 46:
			var at := mid + Vector2(dice.randfn(0, 1.7), dice.randfn(0, 1.7))
			if at.length() < EDGE + 0.4:
				continue
			var head := Vector3(at.x, height(at.x, at.y) + dice.randf_range(0.18, 0.42), at.y)
			var r := 0.045 + 0.0011 * at.length()
			s.paint = Color(0.95, 0.30, 0.01).lerp(Color(1.0, 0.48, 0.02), dice.randf())
			s.also = 0.5
			var first := s.dot(head + Vector3(-r, r * 0.8, 0), Vector3.UP)
			s.dot(head + Vector3(r, r * 0.8, 0), Vector3.UP)
			s.dot(head + Vector3(0, -r, 0), Vector3.UP)
			s.dot(head + Vector3(0, r * 0.8, -r), Vector3.UP)
			s.dot(head + Vector3(0, r * 0.8, r), Vector3.UP)
			s.order.append_array([first, first + 1, first + 2, first + 3, first + 4, first + 2])
	s.made_of = 0
	s.also = 0.0
	for k in 60:       # Outcrops of chert.
		var mid := Vector2.from_angle(dice.randf() * TAU) * (EDGE + 9.0 + pow(dice.randf(), 1.2) * 170.0)
		for n in dice.randi_range(2, 5):
			var at := mid + Vector2(dice.randfn(0, 1.6), dice.randfn(0, 1.6))
			var size := dice.randf_range(0.3, 1.15)
			s.paint = Color(0.20, 0.105, 0.070).lerp(Color(0.30, 0.22, 0.17), dice.randf())
			s.block(Vector3(at.x, height(at.x, at.y) + size * 0.2, at.y), Vector3(size, size * 0.7, size * 0.8), 9,
					Basis(Vector3(dice.randf() - 0.5, 0.8, dice.randf() - 0.5).normalized(), dice.randf() * TAU), 2)

## How much sun the ground gets at a place, from 0 to 1.
func sunlit(x: float, z: float) -> float:
	var rings: Array = _data.rings
	var i := clampi(rings.bsearch(Vector2(x, z).length()), 0, rings.size() - 1)
	var k := roundi(fposmod(atan2(x, -z), TAU) / TAU * _data.segments) % int(_data.segments)
	return _data.sun[i * int(_data.segments) + k] / 99.0

## The ground at a place, from the net.
func height(x: float, z: float) -> float:
	var rings: Array = _data.rings
	var segments := int(_data.segments)
	var r := Vector2(x, z).length()
	var i := clampi(rings.bsearch(r) - 1, 0, rings.size() - 2)
	var u := clampf((r - rings[i]) / (rings[i + 1] - rings[i]), 0.0, 1.0)
	var a := fposmod(atan2(x, -z), TAU) / TAU * segments
	var k := int(a) % segments
	var heights: Array = _data.heights
	var low := lerpf(heights[i * segments + k], heights[i * segments + (k + 1) % segments], a - int(a))
	var high := lerpf(heights[(i + 1) * segments + k], heights[(i + 1) * segments + (k + 1) % segments], a - int(a))
	return lerpf(low, high, u)

## Sutro Tower. Three straight legs lean in to a waist at 163 m and out again to a crown at 229; deep solid belts
## tie them at 45, 108 and 163 m and an open truss at 195; the crown is three lattice beams that run on past the
## legs; and a stayed mast stands on each leg. Orange and white. Measured from photographs and its published sizes.
func _mast(s: Solids, foot: Vector3, high: float, turn: float) -> void:
	var k := high / 298.0
	var orange := Color(0.62, 0.115, 0.040)
	var white := Color(0.74, 0.72, 0.68)
	s.also = 0.15
	var corner := func(height_: float, leg: int) -> Vector3:
		var r := lerpf(26.4, 10.6, height_ / 163.0) if height_ < 163.0 else minf(17.6, lerpf(10.6, 17.6, (height_ - 163.0) / 65.8))
		var a := turn + TAU * leg / 3.0
		return foot + Vector3(cos(a) * r, height_, sin(a) * r) * k
	var bar := func(a: Vector3, b: Vector3, thick: float, sides := 4) -> void:
		s.pipe(PackedVector3Array([a, b]), thick * k, sides)
	# An open beam: four long bars and the zigzag between them.
	var beam := func(a: Vector3, b: Vector3, deep: float, wide: float, bays: int, thick: float) -> void:
		var out := (b - a).cross(Vector3.UP).normalized() * wide * 0.5 * k
		var up := Vector3(0, deep * 0.5 * k, 0)
		for side in [out + up, out - up, -out + up, -out - up]:
			bar.call(a + side, b + side, thick)
		for n in bays:
			var p := a.lerp(b, float(n) / bays)
			var q := a.lerp(b, float(n + 1) / bays)
			for side in [out, -out]:
				bar.call(p + side + (up if n % 2 else -up), q + side + (-up if n % 2 else up), thick * 0.7, 3)
				bar.call(p + side + up, p + side - up, thick * 0.6, 3)
			bar.call(p + out + up, q - out + up, thick * 0.6, 3)
	for leg in 3:
		# Orange above each belt, then white up to the next.
		for band in [[-14.0, 26.0, white], [26.0, 62.0, orange], [62.0, 101.0, white], [101.0, 126.0, orange], [126.0, 157.0, white],
				[157.0, 184.0, orange], [184.0, 214.0, white], [214.0, 232.0, orange]]:
			s.paint = band[2]
			for piece in [[band[0], minf(band[1], 163.0)], [maxf(band[0], 163.0), band[1]]]:
				if piece[1] > piece[0]:
					bar.call(corner.call(piece[0], leg), corner.call(piece[1], leg), 1.75, 8)
		var next := (leg + 1) % 3
		s.paint = orange
		for belt in [[45.0, 4.6], [108.0, 4.2], [163.0, 4.0]]:
			var a: Vector3 = corner.call(belt[0], leg)
			var b: Vector3 = corner.call(belt[0], next)
			var along := (b - a).normalized()
			s.block((a + b) / 2, Vector3(a.distance_to(b) / 2, belt[1] * k, 1.5 * k), 16, Basis(along, Vector3.UP, along.cross(Vector3.UP)), 4)
			s.paint = Color(0.45, 0.45, 0.45)
			for n in 3:       # Dishes and railings along the top.
				s.block(a.lerp(b, 0.25 + 0.25 * n) + Vector3(0, (belt[1] + 1.2) * k, 0), Vector3(0.9, 1.1, 0.9) * k, 3, Basis.IDENTITY, 3)
			s.paint = orange
		s.paint = white
		beam.call(corner.call(195.0, leg), corner.call(195.0, next), 6.5, 2.5, 6, 0.42)
		# Stays crossing between the belts, no thicker than a line from here.
		s.paint = Color(0.35, 0.34, 0.34)
		for span_ in [[-10.0, 41.0], [50.0, 104.0], [112.0, 159.0], [167.0, 225.0]]:
			bar.call(corner.call(span_[0], leg), corner.call(span_[1], next), 0.20, 3)
			bar.call(corner.call(span_[0], next), corner.call(span_[1], leg), 0.20, 3)
		s.paint = orange
		var from: Vector3 = corner.call(228.8, leg)
		var to: Vector3 = corner.call(228.8, next)
		var past := (to - from).normalized() * 15.5 * k
		beam.call(from - past, to + past, 7.0, 5.0, 14, 0.5)
		for end in [from - past, to + past]:       # Rails and gear at the ends.
			s.block(end, Vector3(1.6, 2.2, 1.6) * k, 6, Basis.IDENTITY, 3)
		# The mast on this leg, lattice below and painted tube above, with its stays.
		var tall: float = [69.2, 66.0, 61.0][leg]
		var top := from + Vector3(0, tall, 0) * k
		for side in 3:
			var off := Vector3(cos(TAU * side / 3.0), 0, sin(TAU * side / 3.0)) * 1.1 * k
			s.paint = Color(0.40, 0.38, 0.37)
			bar.call(from + off, from + off + Vector3(0, tall * 0.55 * k, 0), 0.30, 4)
		for n in 9:
			var h := tall * 0.55 * k * n / 9.0
			bar.call(from + Vector3(1.1 * k, h, 0), from + Vector3(-0.55 * k, h + tall * 0.06 * k, 0.9 * k), 0.2, 3)
		for n in 4:
			s.paint = orange if n % 2 == 0 else white
			bar.call(from.lerp(top, 0.52 + 0.12 * n), from.lerp(top, 0.64 + 0.12 * n), 0.95 - 0.12 * n, 6)
		s.paint = Color(0.30, 0.29, 0.29)
		for end in [from - past, to + past, corner.call(228.8, next), corner.call(228.8, (leg + 2) % 3)]:
			bar.call(from.lerp(top, 0.9), end + Vector3(0, 3.5 * k, 0), 0.13, 3)
			bar.call(from.lerp(top, 0.5), end + Vector3(0, 3.5 * k, 0), 0.13, 3)
		s.paint = Color(1.0, 0.10, 0.05)
		s.also = 9.0
		s.block(top, Vector3.ONE * 1.1 * k, 2, Basis.IDENTITY, 3)
		s.block(corner.call(163.0, leg) + Vector3(0, 5.5 * k, 0), Vector3.ONE * 0.9 * k, 2, Basis.IDENTITY, 3)
		s.also = 0.15
	# The transmitter hall at its foot.
	s.paint = Color(0.46, 0.42, 0.36)
	s.block(foot + Vector3(0, 4, 0) * k, Vector3(24, 7, 17) * k, 20, Basis(Vector3.UP, turn), 3)

## A low stone wall round the lookout.
func _wall(s: Solids) -> void:
	s.paint = Color(0.20, 0.17, 0.14)
	s.also = 0.06
	for k in 72:
		var a := TAU * k / 72
		s.block(Vector3(sin(a), 0, cos(a)) * (EDGE - 0.35) + Vector3(0, 0.28, 0), Vector3(EDGE * PI / 73, 0.30, 0.28), 10, Basis(Vector3.UP, a), 3)

## Two legs and crossbars at each tower, the deck, and the cables hung between.
func _bridge(s: Solids, bridge: Dictionary) -> void:
	var color := Color.html(bridge.color).srgb_to_linear()
	var sea: float = bridge.sea
	var a := Vector3(bridge.ends[0][0], sea + bridge.deck, bridge.ends[0][1])
	var b := Vector3(bridge.ends[1][0], sea + bridge.deck, bridge.ends[1][1])
	var side := (b - a).cross(Vector3.UP).normalized() * 14.0
	s.paint = color
	s.also = 0.35
	s.pipe(PackedVector3Array([a, b]), 4.0, 4)
	var tops := [a]
	for tower in bridge.towers:
		var at := Vector3(tower[0], sea, tower[1])
		var top := at + Vector3(0, bridge.height, 0)
		for lean in [-1.0, 1.0]:
			s.pipe(PackedVector3Array([at + side * lean, top + side * lean]), 10.0, 5)
		for share in [0.45, 0.68, 0.86, 1.0]:
			s.pipe(PackedVector3Array([at + side + Vector3(0, bridge.height * share, 0), at - side + Vector3(0, bridge.height * share, 0)]), 6.0, 4)
		tops.append(top)
	tops.append(b)
	for n in tops.size() - 1:
		var path := PackedVector3Array()
		var low: float = sea + bridge.deck + 6.0
		for k in 17:
			var u := k / 16.0
			var p: Vector3 = tops[n].lerp(tops[n + 1], u)
			# Sags to just over the deck between two towers, and less on the way down to a shore.
			var sag: float = (p.y - low) if n > 0 and n < tops.size() - 2 else (p.y - low) * 0.35
			p.y -= sag * 4.0 * u * (1.0 - u)
			path.append(p)
			if k % 2 == 0:
				s.pipe(PackedVector3Array([p, Vector3(p.x, sea + bridge.deck, p.z)]), 0.9, 3)
		s.pipe(path, 1.8, 4)
