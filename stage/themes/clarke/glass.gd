extends RefCounted
## The glass: the shaders for the field, the halo, the figures and their great gestures.

## Shared by all. Lengths are in heights of the window. Behind the words lies one soft cloud of shade.
const COMMON := """shader_type canvas_item;
uniform vec4 words; uniform float talk;
float cloud(vec2 p) {
	vec2 e = max(max(words.xy + .06 - p, p - words.zw + .06), 0.);
	return talk * exp(-dot(e, e) * 140.);
}
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
// Ruby, sapphire, emerald and amber, as in his windows.
vec3 jewel(float h) {
	return h < .25 ? vec3(.95, .07, .17) : h < .5 ? vec3(.13, .32, 1.) : h < .75 ? vec3(.05, .74, .36) : vec3(1., .66, .14);
}
"""

const FIELD := COMMON + """
uniform vec2 px; uniform vec3 tone; uniform float heat; uniform vec2 sun; uniform float hub; uniform float pulse; uniform float power; uniform float cheer; uniform float front; uniform float wave; uniform float stream; uniform float turn; uniform float eyes; uniform vec2 gaze; uniform float clock;
uniform sampler2D rose : repeat_enable, filter_linear_mipmap; uniform sampler2D sheet : filter_linear_mipmap;
const float GROW = .19635;
void fragment() {
	vec2 p = UV * px / px.y;
	vec2 q = p - sun;
	float r = length(q);
	float calm = cloud(p);
	// The singer's halo goes on, ring after ring, each a little larger. The pen stays the same.
	float far = log(max(r, hub * .9) / hub) / GROW - stream;
	float n = floor(far);
	float f = far - n;
	float way = mod(n, 2.) * 2. - 1.;
	float kind = mod(n, 6.);
	float many = kind == 5. ? 16. : 32.;
	float u = atan(q.y, q.x) / 6.28318 * many + turn * way * .5;
	float h = h1(vec2(mod(floor(u), many), n));
	vec2 m = vec2(fract(u) - .5, f - .5);
	float dots = r * GROW * px.y;           // The size of one ornament, in dots of the screen.
	float pen = max(1., px.y / 620.) / dots;
	float soft = .7 / dots;
	float night = .30 + .16 * sin(n * .9 - clock * .8);
	float there = smoothstep(front, front - .22, r);
	float level = (mix(night, .52 + .12 * pulse, there) + .6 * exp(-abs(r - wave) * 9.)) * mix(1., .34, calm) * smoothstep(hub * .96, hub * 1.04, r);
	vec3 c = tone * (.12 + .04 * heat) * (1. - .25 * calm) + tone * (.12 + (.26 + .08 * pulse) * heat) * exp(-r * r * 7.);
	float ink = 0.;
	if (kind == 0. || kind == 2. || kind == 4.) {
		vec2 d = m * 2.1;
		if (dot(d, d) < 1.) {
			float which = kind == 0. ? 0. : kind == 2. ? 2. : 1.;
			vec4 t = textureLod(sheet, (vec2(128. + 256. * which, 128.) + d * 126.) / vec2(1120., 320.), max(0., log2(256. / dots)));
			ink = t.r * t.a;
		}
	} else if (kind == 1.) {
		float ray = h1(vec2(mod(floor(u * 5.), 160.), n));
		float side = abs(fract(u * 5.) - .5) * .2;
		ink = smoothstep(soft, -soft, side - (.055 - .035 * f)) * smoothstep(soft, -soft, abs(f - .42) - .28 - .1 * ray);
	} else if (kind == 3.) {
		float row = floor(f * 3.);
		vec2 d = abs(vec2(fract(u * 2. + .5 * row) - .5, fract(f * 3.) - .5)) * vec2(.5, .333);
		h = h1(vec2(mod(floor(u * 2. + .5 * row), 64.), n * 3. + row));
		ink = smoothstep(soft, -soft, length(max(d - vec2(.13, .05), 0.)) - .05);
	} else {
		// An eye. The better it goes, the more of them open and read along, but none behind a word.
		vec2 d = vec2(m.x * 1.7, m.y) * 2.4;
		float at = (floor(u) + .5 - turn * way * .5) / many * 6.28318;
		float open = smoothstep(0., .12, eyes - h) * there * (1. - smoothstep(.05, .3, cloud(sun + r * vec2(cos(at), sin(at)))));
		float edge = 1. - d.x * d.x * .82;
		float lid = max(abs(d.y) - max(open, .0) * .7 * edge, abs(d.x) - 1.1);
		vec2 look = (d - vec2(.34, .16) * gaze) / .64;
		float iris = length(look) < 1. ? textureLod(sheet, (vec2(1048., 64.) + look * 62.) / vec2(1120., 320.), max(0., log2(240. / dots))).r : 0.;
		float line = min(abs(abs(d.y) - max(open * .82, .05) * edge), abs(d.y + (.62 + .2 * open) * edge));
		ink = smoothstep(soft, -soft, (line - .035) / 2.4) * smoothstep(1.1, 1., abs(d.x));
		c = mix(c, vec3(.012), smoothstep(0., -.06, lid) * open);
		c += mix(tone, vec3(1., .96, .9), .5) * iris * smoothstep(0., -.06, lid) * open * .85;
		ink *= 1. - smoothstep(0., -.06, lid) * open;
		h = .5;
	}
	// Two pen lines between one ring and the next.
	ink = max(ink, smoothstep(soft, -soft, abs(min(f, 1. - f) - .022) - pen * .5) * .8);
	vec3 pane = h > .80 ? jewel(fract(h * 61.)) * .9 : tone * (.55 + .6 * h);
	c += pane * ink * level;
	// The frame is a border from one of his halos. Its light climbs from the middle of the bottom.
	vec2 g = UV * px; vec2 k = min(g, px - g);
	float w = px.y * .034; float a = min(k.x, k.y) / w;
	float along = k.x < k.y ? g.y : g.x;
	float round_ = k.x < k.y ? px.x * .5 + px.y - g.y : (g.y > px.y * .5 ? abs(g.x - px.x * .5) : px.x + px.y - abs(g.x - px.x * .5));
	float lit = smoothstep(.01, -.01, round_ / (px.x + px.y) - power * 1.15);
	if (a < 1.2) {
		vec3 b = textureLod(rose, vec2(along / (w * 9.), mix(.575, .775, min(a, 1.))), log2(512. * .2 / w)).rgb;
		vec3 stone = b.g > .86 ? jewel(fract(floor(b.g * 90.) * .377)) : tone;
		c = tone * .05 + stone * step(a, 1.) * b.r * (.36 + .16 * b.g + lit * (.45 + .3 * b.g + .5 * cheer) + .14 * pulse * heat);
	}
	c = mix(c, tone * (.42 + .5 * lit), smoothstep(.09, .05, abs(a - 1.16)));
	COLOR = vec4(c + (h1(g) - .5) / 200., 1.);
}"""

const HALO := COMMON + """
uniform sampler2D art : repeat_enable, filter_linear_mipmap; uniform vec3 tone; uniform float parts; uniform vec2 ring; uniform vec3 cuts; uniform vec4 turn; uniform vec4 lit; uniform float cheer; uniform float shine; uniform float lod; uniform float bold; uniform vec4 place;
void fragment() {
	vec2 q = (UV - .5) * 2.;
	float r = length(q);
	float v = (r * ring.y - ring.x) / (ring.y - ring.x);
	if (v > .995) discard;
	int k = int(step(cuts.x, v) + step(cuts.y, v) + step(cuts.z, v));
	vec3 t = textureLod(art, vec2(atan(q.y, q.x) / 6.28318 * parts + turn[k], v), lod).rgb;
	t.r = min(1., t.r * bold);
	float glow = .44 + .2 * t.g + lit[k] * (.55 + .4 * t.g) + cheer * .35;
	vec3 pane = t.g > .78 && t.g < .86 ? jewel(fract(floor(t.g * 90.) * .377)) : tone;
	vec3 c = pane * glow + vec3(1., .96, .88) * lit[k] * (step(.86, t.g) * .5 + shine * exp(-abs(v - shine * 1.1 + .05) * 9.) * .4);
	c *= mix(1., .4, cloud(place.xy + UV * place.zw));
	COLOR = v < 0. ? vec4(.02, .012, .025, 1.) : vec4(c * t.r, t.b * smoothstep(1., .9, v));
}"""

const FIGURE := COMMON + """
uniform sampler2D art : filter_linear_mipmap; uniform vec2 px; uniform vec3 tone; uniform float heat; uniform float rise; uniform float flow; uniform float voice; uniform float cheer; uniform float wide; uniform vec2 focus; uniform float bold; uniform sampler2D rose : repeat_enable, filter_linear_mipmap; uniform float lod; uniform float veil;
uniform vec4 pivot[4]; uniform vec4 swing; uniform float lean; uniform float hop; uniform float sway; uniform vec3 wheel; uniform float spin; uniform float squash; uniform vec3 place;
varying vec2 spot;
mat2 rot(float a) { return mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))); }
void vertex() {
	vec2 p = UV * vec2(wide, 1.);
	vec2 q = p;
	for (int k = 0; k < 4; k++) q += (rot(swing[k]) * (p - pivot[k].xy) + pivot[k].xy - p) * COLOR[k];
	q.x -= (p.x - pivot[0].x) * squash * COLOR[0];
	float up = 1. - UV.y;
	q.x += lean * up * up + sway * sin(UV.y * 7. + UV.x * 4. - flow * 2.) * smoothstep(.45, 1., UV.y);
	q.y -= hop * up;
	VERTEX = q * px.y;
	spot = place.xy + q * place.z;
	COLOR = vec4(1.);
}
void fragment() {
	vec2 at = UV;
	vec2 w = (UV - wheel.xy) * vec2(wide, 1.);
	if (length(w) < wheel.z) at = wheel.xy + rot(spin) * w / vec2(wide, 1.);
	vec4 t = texture(art, at);
	float skin = 1. - smoothstep(.0, .05, t.b);
	float ink = mix(min(1., t.r * bold), t.r * t.r, skin);
	float big = smoothstep(.48, .52, t.b);
	float lit = smoothstep(t.g, t.g + .16, rise * 1.16);
	float beam = pow(.5 + .5 * cos(6.28318 * (t.g * 2.2 - flow + t.b * .35 * (1. - big))), 4.);
	float glow = mix(.44 + .16 * t.b, .60 + .60 * fract(t.b * 7.3), lit) + beam * lit * (.22 + .4 * voice) + cheer * .3;
	// Hatched cloth stays in the shade of the plain one, or fine work turns into a lump of light.
	glow *= mix(.66 + .5 * voice * beam, 1.12, big);
	vec3 c = tone * glow;
	vec2 f = (UV - focus) * vec2(wide, 1.);
	float r = length(f);
	// A headdress is pleated, like the fans he drew. Plain cloth carries the bands of the halo.
	float cloth = big * smoothstep(focus.y, focus.y + .07, UV.y);
	float pleat = abs(fract(atan(f.x, f.y) * 9.) - .5) * 2.;
	c *= mix(1., (.30 + 3.2 * r) * mix(.35, 1.15, smoothstep(.12, .45, pleat)), veil * (big - cloth));
	vec2 band = textureLod(rose, vec2(atan(f.x, f.y) * 1.45, mix(.035, .87, fract(-log(r + .02) * 2.3 - flow * .5))), lod - log2(r + .1)).rg;
	c = mix(c, tone * glow * .62, cloth);
	c = mix(c, mix(tone, vec3(1., .97, .9), .62) * (.42 + .72 * lit), min(1., band.r * 1.3) * cloth * smoothstep(.03, .15, r) * (.5 + .5 * lit));
	c = mix(c, jewel((t.b - .055) / .09), step(.05, t.b) * step(t.b, .15) * (.45 + .5 * lit));
	c = mix(c, mix(tone, vec3(1., .93, .84), .72) * (.46 + .46 * heat + .2 * cheer), skin);
	COLOR = vec4(c * ink * mix(1., .46, cloud(spot)), t.a);
}"""

## A cloak that opens, or a gown whose panes spread like a fan. Both turn around one point.
const SPREAD := COMMON + """
uniform vec2 px; uniform vec3 tone; uniform vec2 pivot; uniform float open; uniform float reach; uniform float clock; uniform bool panes; uniform sampler2D sheet : filter_linear_mipmap;
void fragment() {
	vec2 p = UV * px / px.y;
	vec2 q = p - pivot;
	float r = length(q);
	float dot_ = 1. / px.y;
	float line = max(1.2, px.y / 420.) * dot_;
	float calm = cloud(p);
	vec3 c = vec3(0.); float cover = 0.;
	if (panes) {
		const float RIBS = 13.; const float SPAN = 2.55;
		float x = (.98 - atan(q.y, abs(q.x))) / SPAN * RIBS;
		float k = floor(x); float s = fract(x) - .5;
		float t = clamp(open * 1.75 - k * .058, 0., 1.);
		float grown = 1. + 2.2 * pow(t - 1., 3.) + 1.2 * pow(t - 1., 2.);
		float half_ = r * SPAN / RIBS * .5;
		float end = reach * grown * (mod(k, 2.) < 1. ? 1. : .9);
		float round_ = end * SPAN / RIBS * .46;
		float over = r < end - round_ ? (abs(s) * 2. - 1.) * half_ : length(vec2(s * 2. * half_, r - end + round_)) - round_;
		cover = smoothstep(dot_, -dot_, over) * step(0., x) * step(x, RIBS) * step(.02, t);
		// Lead between the panes: a rib, and bars like the barbs of a feather.
		float v = log(max(r, .05)) * 6.5 - abs(s) * 1.5;
		float row = floor(v);
		float bar = min(fract(v), 1. - fract(v)) * r / 6.5;
		float lead = min(min(-over, bar), abs(s) * 2. * half_ + (r > end - round_ * 2. ? 1. : 0.));
		float h = h1(vec2(row + 40., k + step(0., s) * 20. + step(0., q.x) * 40.));
		c = (h > .84 ? jewel(fract(h * 61.)) * .8 : tone * (.26 + .62 * h)) * (.75 + .35 * sin(row * 1.1 - clock * 5.));
		float eye = length(vec2(s * 2. * half_, r - end + round_ * 1.05)) / round_;
		if (eye < .86) {
			c = eye < .26 ? vec3(.01) : eye < .5 ? jewel(.3 + .5 * mod(k, 2.)) : eye < .72 ? mix(tone, vec3(1.), .45) : tone * .35;
			lead = min(-over, min(min(abs(eye - .5), abs(eye - .72)), .86 - eye) * round_);
		}
		c *= smoothstep(line * .6, line * 1.5, lead);
	} else {
		const float FOLDS = 9.;
		// The edge of the cloak runs ahead near the shoulder and drags behind at the hem.
		float top = mix(1.5, -.62, clamp(open * 1.3 - .3 * r / reach, 0., 1.1)) + .045 * sin(r * 6. - clock * 3.) * r;
		float a = atan(q.y, q.x);
		a += a < -2. ? 6.28318 : 0.;
		float x = (a - top) / (1.9 - top) * FOLDS;
		float s = fract(x) - .5;
		float hem = mix(.5, reach, smoothstep(0., .9, open)) * (1. - .05 * (1. - sqrt(max(0., 1. - 4. * s * s))));
		float over = max(r - hem, (top - a) * r);
		cover = smoothstep(dot_, -dot_, over) * step(a, 1.9) * step(.01, open);
		float arc = r * (1.9 - top) / FOLDS;   // How wide a fold is here.
		c = tone * (.10 + .26 * (.5 + .5 * cos(s * 6.28318)));
		c *= smoothstep(line * .3, line * 1.4, (.5 - abs(s)) * arc);
		float row = floor(r / .17);
		vec2 d = vec2(s * arc, (fract(r / .17) - .5) * .17) / min(.07, arc * .42);
		float h = h1(vec2(row, floor(x)));
		if (dot(d, d) < 1. && r < hem - .12) {
			vec4 t = textureLod(sheet, (vec2(128. + 256. * floor(h * 2.99), 128.) + d * 126.) / vec2(1120., 320.), max(0., log2(256. / (.14 * px.y))));
			c = mix(c, (h > .5 ? jewel(fract(h * 61.)) : tone) * .85 * t.r, t.a);
		}
		// The hem: a black seam, then beads.
		float in_ = hem - r;
		float bead = length(vec2((fract(s * 4.) - .5) * arc * .25, in_ - .045)) - min(.022, arc * .1);
		if (in_ < .085) c = tone * .06 + mix(tone, vec3(1., .96, .9), .4) * smoothstep(dot_, -dot_, bead);
		c = mix(c, mix(tone, vec3(1.), .3), smoothstep(line, line * .4, abs(over + line * 1.5)));
	}
	COLOR = vec4(c * mix(1., .34, calm), cover);
}"""

## A veil of lace, flung across the window.
const VEIL := COMMON + """
uniform vec2 px; uniform vec3 tone; uniform vec2 pivot; uniform float open; uniform float reach; uniform float clock; uniform sampler2D rose : repeat_enable, filter_linear_mipmap;
varying vec2 spot; varying float fold;
void vertex() {
	float s = UV.x; float t = UV.y - .5;
	float far = s * open;
	float wide = (.05 + .62 * s * (1.25 - .55 * s)) * smoothstep(0., .4, open);
	fold = cos(s * 7. - clock * 2.4);
	vec2 q = vec2(-reach * far, -.16 * sin(3.14159 * min(1., s * 1.1)) * open + .10 * s * sin(s * 6. - clock * 2.4) + .20 * s * s);
	q += vec2(.10 * sin(s * 7. - clock * 2.4), .62 + .38 * fold) * t * wide;
	spot = pivot + q;
	VERTEX = spot * px.y;
}
void fragment() {
	float u = UV.x * reach * open / .93;
	vec3 t = textureLod(rose, vec2(u, mix(.30, .84, UV.y)), max(0., log2(620. / px.y))).rgb;
	float hem = min(UV.y, 1. - UV.y);
	vec3 pane = t.g > .8 ? jewel(fract(floor(t.g * 90.) * .377)) : mix(tone, vec3(1., .95, .82), .25 * t.g);
	vec3 c = tone * .13 + pane * t.r * (.85 + .4 * fold * (.5 + .5 * UV.y));
	c = mix(c, mix(tone, vec3(1.), .35), smoothstep(.022, .012, abs(hem - .02)));
	COLOR = vec4(c * mix(1., .46, cloud(spot)), .9 * smoothstep(0., .06, open));
}"""
