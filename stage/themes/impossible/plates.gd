extends RefCounted
## The five plates of the print: the ground, the field of tiles, the stairs, those who walk on them and those who fly.

## Engraved lines that wind around the well. One sees them once the field has closed into a globe.
const GROUND := """
uniform vec2 well; uniform float unit; uniform float tide; uniform float way; uniform float dim;
varying vec2 at;
void vertex() { at = VERTEX.xy; }
void fragment() {
	vec2 d = at - well; float r = length(d) / unit;
	float line = abs(fract(atan(d.y, d.x) / TAU * 28. + way * (log(r) * 7. - tide * 2.)) - .5) * 2.;
	float wide = .25 + .5 * smoothstep(3.2, .9, r);
	float l = mix(.17, .44 + .3 * smoothstep(1.8, 1., r), smoothstep(wide + .12, wide - .12, 1. - line));
	l = mix(l, .10 + .45 * l, dim);
	ALBEDO = to_print(l, .24, SCREEN_UV);
}"""

## The tiles lie on a plane of their own, e = (how far out, how far round), and exp() rolls it up into a well without
## a bottom. With `curl` near 0 it is still flat. `ball` then closes the far edges behind it, and it is a globe.
const FIELD := """
uniform vec2 mu; uniform vec2 shift; uniform float flip; uniform vec2 across; uniform vec2 glide;
uniform vec2 well; uniform float r0; uniform float flat_; uniform float curl; uniform float twist; uniform float ball; uniform mat3 spin; uniform float layer;
uniform float tide; uniform float mad; uniform float awake; uniform float breath; uniform float wave; uniform float glow; uniform float unit; uniform float dim;
varying float tone; varying vec2 cell; varying float seam; varying float cube; varying vec2 part; varying float far; varying float up;
vec2 rolled(vec2 p) { return vec2(mu.x * p.x - mu.y * p.y, mu.x * p.y + mu.y * p.x) + shift; }
void vertex() {
	vec2 side = vec2(INSTANCE_CUSTOM.z, 1.);
	vec2 home = INSTANCE_CUSTOM.xy * across + (side.x < 0. ? flip * glide : vec2(0.));
	// Two tiles that share an edge move it by the same rule, so there is never a gap between them.
	vec2 e = rolled(home + flip * UV * side);
	float v = .5 + .5 * sin(e.y + 1.15 * e.x - tide);
	float fox = smoothstep(.30, .52, v) * smoothstep(.02, .3, mad);
	cube = max(smoothstep(.70, .90, v) * smoothstep(.02, .3, mad), breath);
	vec2 p = mix(mix(VERTEX.xy, UV2, fox), UV, cube);
	e = rolled(home + flip * p * side);
	far = e.x;
	vec2 a = curl * e;
	seam = abs(a.y);
	a.y += twist * a.x;
	vec2 z = (exp(a.x) * vec2(cos(a.y), sin(a.y)) - vec2(1., 0.)) / curl + vec2(1., 0.);
	vec2 d = vec2(z.y, -z.x) * r0 * mix(flat_, 1., curl);
	float k = ball * ball * dot(d, d) * .25;
	vec3 g = spin * (vec3(d, (1. - k) / max(ball, .001)) / (1. + k));
	up = g.z * ball;
	cell = UV * side;
	VERTEX = vec3(well + g.xy, layer + 3. * up + VERTEX.z);
	tone = INSTANCE_CUSTOM.w; part = COLOR.rg;
}
void fragment() {
	if (curl < 1. && seam > PI) discard;
	float l = mix(tone, 1. - tone, smoothstep(.55, .0, abs(far - wave)));
	l += part.r * (l < .5 ? .55 : -.65) + (1. - part.r) * (part.g - .5) * .16;
	// Seen as a cube: three faces, one light.
	float a = mod(atan(cell.y, cell.x) + TAU, TAU) / TAU * 3.;
	float face = a < 1. ? .86 : a < 2. ? .42 : .10;
	face -= .25 * smoothstep(.05, .0, abs(fract(a + .5) - .5) * length(cell));
	l = mix(l, face, smoothstep(.55, .95, cube));
	l = mix(l, .10 + .40 * l, dim);
	l = mix(.28 + .16 * (l - .5), l, awake);
	// It gets dark down there, and the voice is a light at the bottom.
	float deep = smoothstep(.1, -2.8, far) * smoothstep(.6, 1., curl) * (1. - ball * unit);
	l = mix(l, .02 + glow, deep);
	l *= mix(1., .35 + .75 * clamp(up, 0., 1.), min(1., ball * unit));
	ALBEDO = to_print(l, .24, SCREEN_UV);
}"""

## Eight sizes of one staircase. `lev` holds the size and the turn of each. Whatever is nearer to us than the well
## lies above everything inside it, and whatever is behind the well lies below.
const HOLD := """
uniform vec4 lev[8]; uniform float apart[8]; uniform vec4 sink; uniform mat3 view_; uniform vec2 well;
int flight(int k) { return k >= 18 ? 0 : k < 6 ? 0 : k < 12 ? 1 : k < 15 ? 2 : 3; }
bool near_side(int k) { return k > 5 && k < 16; }
// Where a flight is: it may have sunk, and it drifts away to its own side as one falls past it.
vec3 moved(int k, int n) {
	int f = flight(k);
	return vec3(f == 0 ? -apart[n] : f == 2 ? apart[n] : 0., -sink[f], f == 1 ? apart[n] : f == 3 ? -apart[n] : 0.);
}
vec3 hold(vec3 p, int n, bool front, float over) {
	vec3 q = view_ * p;
	vec4 g = lev[n];
	return vec3(well + mat2(vec2(g.y, g.z), vec2(-g.z, g.y)) * q.xy * g.x, (front ? 22. - float(n) : -20. + float(n)) + over + q.z * .04);
}
"""

const STAIRS := HOLD + """
uniform float way[8]; uniform float climbed; uniform float hop; uniform float hot[8]; uniform float glow; uniform float rise; uniform float run; uniform float deep; uniform float every;
varying vec3 out_; varying vec2 what; varying flat int step_; varying flat int level_; varying float fade; varying flat float on;
void vertex() {
	level_ = int(INSTANCE_CUSTOM.x + .5); step_ = int(UV2.x + .5); what = UV2;
	vec3 p = VERTEX + moved(step_, level_);
	out_ = NORMAL;
	fade = min(1., lev[level_].w);
	// The shadow of whoever sits here, or is about to land.
	float w = way[level_]; float k = float(step_) - (w < 0. ? 1. : 0.) - w * climbed + 36.;
	on = (mod(k, every) < .5 ? max(0., 1. - 2. * hop) : 0.) + (mod(k - w, every) < .5 ? max(0., 2. * hop - 1.) : 0.);
	VERTEX = hold(p, level_, near_side(step_), 0.);
}
void fragment() {
	if (lev[level_].w > 1. + texture(stone, UV * .29 + float(step_) * .13).r) discard;
	float l; float lamp = max(hot[level_], smoothstep(1.6, .0, abs(run - float(step_) - 3. * float(level_))));
	if (what.y < .5) {
		float edge = min(min(UV.x, 1. - UV.x), min(UV.y, 1. - UV.y));
		l = .74 + .12 * UV.x - .45 * smoothstep(.06, .02, edge) + .1 * lamp;
		l -= .5 * on * smoothstep(.36, .16, length(UV - .5));
	} else {
		l = out_.x > .5 ? .37 : .13;
		float course = fract(UV.y / rise * .5); float row = floor(UV.y / rise * .5);
		l -= .09 * smoothstep(.10, .0, min(course, 1. - course));
		l -= .09 * smoothstep(.04, .0, abs(fract(UV.x * 2. + .5 * mod(row, 2.)) - .5));
		l += .3 * smoothstep(.05, .0, UV.y) + .25 * lamp * exp(-UV.y * 3.);
		// An arch in every bay, one step higher each time. Light comes on in them with the voice.
		vec2 p = vec2(UV.x - .5, UV.y - .84);
		vec2 q = p + vec2(.09, .05);
		float hole = max(length(vec2(p.x, min(p.y, 0.))) - .30, p.y - 1.1);
		float back = max(length(vec2(q.x, min(q.y, 0.))) - .30, q.y - 1.13);
		float inside = smoothstep(.012, -.012, hole);
		if (what.y > 1.5 && back < 0. && hole < 0.) discard;
		l = mix(l, mix(.34, mix(.02, .74, glow), smoothstep(.012, -.012, back)), inside);
		l -= .14 * smoothstep(.05, .0, abs(hole)) * (1. - inside);
		// Nobody drew the foundations.
		float end = UV.y / deep;
		if (end > .62 + .38 * texture(stone, UV * .37 + float(step_) * .13).r) discard;
		l = mix(l, .05, smoothstep(.25, .9, end) * (1. - .7 * inside * glow));
	}
	ALBEDO = to_print(mix(.0, l, fade), .24, SCREEN_UV);
}"""

const WALKERS := HOLD + """
uniform vec3 tops[19]; uniform float quarter[19]; uniform float way[8];
uniform float climbed; uniform float hop; uniform float land; uniform float crouch; uniform float asleep; uniform float ear_up; uniform float cheer; uniform float size; uniform float unit; uniform vec4 seen; uniform vec4 inside; uniform float away;
uniform vec2 ear_sit; uniform vec2 ear_leap; uniform float ground;
varying float tone; varying vec4 part; varying float up; varying float fade;
void vertex() {
	int n = int(INSTANCE_CUSTOM.x + .5);
	float w = way[n];
	int k = int(mod(INSTANCE_CUSTOM.y + w * climbed, 18.) + .5) % 18;
	int a = w > 0. ? k : k + 1; int b = w > 0. ? k + 1 : k;
	float high = sin(PI * hop);
	vec2 p = mix(VERTEX.xy, UV, high);
	vec2 root = mix(ear_sit, ear_leap, high);
	p = root + turned(p - root, (ear_up + .35 * high - .45 * land) * COLOR.b);
	float tall = 1. - .20 * land - .16 * crouch + .10 * high - .10 * asleep;
	p = vec2(p.x * (1.6 - .6 * tall), (p.y - ground) * tall);
	p = turned(p, .42 * cos(PI * hop) * high);
	// One always sees a hare from its side: the first two flights come towards us, the others lead away.
	float from = mod(quarter[a] + (w < 0. ? 2. : 0.), 4.); float to = mod(quarter[b] + (w < 0. ? 2. : 0.), 4.);
	float there = smoothstep(.35, .65, hop);
	float side = mix(from > .5 && from < 2.5 ? 1. : -1., to > .5 && to < 2.5 ? 1. : -1., there);
	p.y += p.x * mix(from < 1.5 ? -.2 : .3, to < 1.5 ? -.2 : .3, there);
	vec3 at = mix(tops[a], tops[b], hop) + mix(moved(a, n), moved(b, n), hop);
	at.y += high * (.62 + .9 * cheer);
	VERTEX = hold(at, n, near_side(hop < .5 ? a : b), .5 + VERTEX.z);
	// They come with their staircase, but stay about as large as they are. Near the edge of the window they look into it.
	float large = lev[n].x / unit;
	float grown = clamp(large, seen.z, seen.w) * size * unit;
	grown *= smoothstep(seen.x, seen.y, large) * smoothstep(seen.w * 1.7, seen.w * 1.3, large) * (1. - away);
	mat2 roll = mat2(vec2(lev[n].y, lev[n].z), vec2(-lev[n].z, lev[n].y));
	vec2 in_ = inside.xy - VERTEX.xy - roll[1] * .5 * size * unit;
	vec2 reach = abs(in_) / inside.zw;
	side = mix(side, sign(dot(roll[0], in_)), smoothstep(.35, .5, max(reach.x, reach.y)));
	vec2 room = inside.zw - abs(in_);
	grown *= smoothstep(.2, .55, min(room.x, room.y) / (size * unit));
	VERTEX.xy += roll * vec2(p.x * side, p.y) * grown;
	tone = INSTANCE_CUSTOM.z; part = COLOR; up = p.y; fade = lev[n].w;
}
void fragment() {
	if (fade > 1. + texture(stone, SCREEN_UV * 3.).r) discard;
	float l = tone + (tone < .5 ? .10 : .16) * (up - .4);
	l += part.r * (tone < .5 ? .75 : -.85);
	l = mix(l, tone < .5 ? .90 : .02, part.g);
	ALBEDO = to_print(mix(.0, l, min(1., fade)), .16, SCREEN_UV);
}"""

const COAT := """
uniform float ground;
varying float tone; varying vec4 part; varying float up; varying float dim;
void fragment() {
	float l = tone + (tone < .5 ? .10 : .16) * (up - .1);
	l += part.r * (tone < .5 ? .75 : -.85);
	l = mix(l, tone < .5 ? .90 : .02, part.g);
	ALBEDO = to_print(l * dim, .16, SCREEN_UV);
}
"""

## Those who leap into the well, from (the beat, the angle) on.
const FLYERS := COAT + """
uniform vec2 well; uniform float now; uniform float unit; uniform float way;
void vertex() {
	float u = clamp((now - INSTANCE_CUSTOM.x) / 3., 0., 1.);
	float r = 5.2 * unit * exp(-5.2 * u * u) * (1. + .25 * sin(PI * min(1., u * 3.)));
	float a = INSTANCE_CUSTOM.y + way * 5.0 * u;
	vec2 p = mix(mix(VERTEX.xy, UV, .5 + .5 * sin(u * 16.)), UV2, smoothstep(.45, .6, u));
	p.x *= way;
	up = p.y; tone = INSTANCE_CUSTOM.z; part = COLOR; dim = smoothstep(1., .55, u);
	VERTEX = vec3(well + r * vec2(sin(a), -cos(a)) + turned(p * r * .34 * smoothstep(0., .08, u) * step(u, .999), a), 26. + VERTEX.z * 5.);
}"""

## Those who run over from another window. herd.gd says where each one is, and (how stretched, how tall, its tone).
const HERD := COAT + """
void vertex() {
	vec2 p = mix(VERTEX.xy, UV, INSTANCE_CUSTOM.x);
	up = p.y; tone = INSTANCE_CUSTOM.z; part = COLOR; dim = 1.;
	VERTEX.xy = vec2(p.x * (1.6 - .6 * INSTANCE_CUSTOM.y), (p.y - ground) * INSTANCE_CUSTOM.y);
}"""
