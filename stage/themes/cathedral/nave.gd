extends Node3D
## One singer's nave. One bay is cut in stone once and stands in a row; the eye never moves, the bays come to it.
## Before the eye goes the great altar: four painted wings that open on the rose. The whole nave can turn about the
## middle of the rose, more or less at each distance, so that a twist runs through it from end to end.
##
## It is drawn from near to far, so that nothing hidden is ever painted. Each nave has its own slice of the depth, and
## a ring around its window first lifts the rest of the picture over that slice, which keeps it inside its window.

const Mason := preload("res://themes/cathedral/mason.gd")
const Works := preload("res://themes/cathedral/works.gd")
const BAY := 7.0          ## From pier to pier.
const FINE := 3           ## The bays nearest to the eye are cut finer.
const HALF := 10.0        ## Half the width of the nave.
const SPRING := 19.0      ## Where the ribs leave the wall.
const CROWN := 31.0       ## The top of the vault.
const LONG := 60.0        ## How far away the altar can be.
const BAYS := 10          ## What it takes to reach that far.
const EYE := 2.6
const AXIS := Works.AXIS

const COMMON := """
uniform vec4 pane;                       // Middle and half size of the window, from -1 to 1 with y up.
uniform vec2 slice;                      // Where its depths begin, and how many there are.
uniform vec4 lens;                       // Focal length, width over height, horizon, turn.
uniform vec2 eye;                        // Sideways and up.
uniform float travel;
uniform float far;                       // How far away the altar is. The nave ends there.
uniform float every = 1.;                // It stands in each bay, or in one of so many.
uniform float slot = 0.;
uniform float first = 0.;                // The near bays are cut finer than the rest.
uniform float pinned = 0.;               // It belongs to the altar.
uniform float swap = 0.;                 // Left and right in turns.
uniform vec3 own; uniform vec3 other; uniform vec3 pale;
uniform float open; uniform float reach; uniform float low; uniform float blaze; uniform float front;
uniform float shine;                     // How much light the wings let out.
uniform float voice; uniform float t; uniform float pulse;
uniform float hush;                      // How dark the cloud behind the words is.
uniform vec4 spark[4];                   // Bay, side and strength of a window that a word has lit.
uniform float sway; uniform float ripple; // How far the altar has turned, and the twist that runs to the eye at `front`.
const float BAY = 7.; const float HALF = 10.; const float AXIS = 7.8;
const vec3 WARM = vec3(1., .43, .11);
float bell(float x) { return exp(-x * x); }
// How far ahead a point is, and in which bay of the whole endless nave.
vec2 stand(float z, int id) {
	if (pinned > .5) return vec2(z + far, 0.);
	float whole = BAY * every;
	float gone = travel - slot * BAY;
	float n = float(id) + first;
	return vec2(z + n * whole - mod(gone, whole), (floor(gone / whole) + n) * every + slot);
}
float hand(float bay) { return swap > .5 && mod(floor(bay / every), 2.) > .5 ? -1. : 1.; }
float twist(float d) { return sway * d / far + ripple * bell((d - front) / 15.); }
// Where a point of the nave falls in the window. What lies behind the altar falls out of the slice.
vec4 seen(vec3 p, float up) {
	float a = twist(p.z);
	p.y -= AXIS;
	p.xy = vec2(p.x * cos(a) - p.y * sin(a), p.x * sin(a) + p.y * cos(a) + AXIS) - eye;
	p.x += p.z * lens.w;
	return vec4(pane.x * p.z + pane.z * lens.x * p.x / lens.y, up * (pane.y * p.z + pane.w * (lens.x * p.y + lens.z * p.z)), slice.x * p.z + slice.y * (.5 - .5 * p.z / (far + .6)), p.z);
}
// How bright the glass is, this far away. A count-in lights it from the far end, a quarter on each beat.
float lamp(float d) {
	return low + (1. - low) * open * smoothstep(reach - 5., reach + 5., d) + blaze * 1.3 * bell((d - front) / 11.);
}
// What falls through it on the stone. Moonlight is left when nobody sings, so that a window at rest still shows its color.
float beam(float d) { return lamp(d) - low * .6 + .20 * (1. - open); }
float lit_by_word(float bay, float side) {
	float s = 0.;
	for (int k = 0; k < 4; k++) s += spark[k].z * step(abs(spark[k].x - bay), .1) * step(0., spark[k].y * side);
	return s;
}
// Candle flames are never still, and no two of them move together.
float flick(float id) { return .80 + .20 * sin(t * 7.3 + id * 91.) * sin(t * 4.1 + id * 57.); }
vec3 stained(vec4 g) { return g.r * own * 1.5 + g.g * other * .60 + g.b * mix(own, pale, .5) * .7; }
vec3 soft() { return mix(own, vec3(dot(own, vec3(.3, .5, .2))), .22); }
// The air is dark. Only the open altar lights it.
vec3 air(vec3 c, vec2 p, float d) {
	vec2 q = (p - eye) * far / d - vec2(0., AXIS - 2.6);
	vec3 haze = own * (.003 + (shine * .10 + .01 * open) * exp(-dot(q, q) / 90.));
	return mix(c, haze, 1. - exp(-pow(d / 52., 1.8)));
}
float cloud(vec2 uv, float wide) {
	vec2 q = (vec2(uv.x * 2. - 1., 1. - uv.y * 2.) - pane.xy) / pane.zw;
	return hush * smoothstep(-.34, .10, q.y) * smoothstep(wide + .55, wide, abs(q.x));
}
float quiet(vec2 uv) { return 1. - cloud(uv, .70); }
// The pulpit and the screen keep a third of their light where they pass close behind the words.
float passing(vec2 uv, float d) { return every < 4. ? 1. : 1. - .67 * min(1., cloud(uv, .85) * 1.6) * smoothstep(23., 14., d); }
// Bright light keeps its color.
vec3 film(vec3 c, vec2 uv) {
	c *= quiet(uv);
	float most = max(c.r, max(c.g, c.b)) + 1e-5;
	float s = 1. - exp(-most * 1.6);
	return mix(c / most * s, vec3(s), .30 * smoothstep(1.5, 6., most));
}
"""
const SOLID := "shader_type spatial;\nrender_mode unshaded, cull_disabled, depth_draw_always;\n" + COMMON
const LIGHT := "shader_type spatial;\nrender_mode unshaded, cull_disabled, blend_add, depth_draw_never;\n" + COMMON
const RING := """shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_always;
uniform vec4 pane; uniform vec2 slice;
void vertex() {
	vec2 q = VERTEX.z > .5 ? VERTEX.xy : pane.xy + VERTEX.xy * pane.zw;
	POSITION = vec4(q.x, PROJECTION_MATRIX[1][1] < 0. ? -q.y : q.y, slice.x + slice.y, 1.);
}
void fragment() { ALBEDO = vec3(0.); ALPHA = 0.; }"""

## The light that falls through the high windows on the left, with the pattern of their glass. On the floor it is
## steep. On the piers across the nave it comes in lower, so that it climbs them. And the light of the candles.
const FALL := """
const vec3 STEEP = vec3(-.6225, .7470, -.2333);   // Towards the light, a little behind the eye.
const vec3 LEVEL = vec3(-.6860, .6723, -.2784);
uniform sampler2D high : filter_linear_mipmap, repeat_enable;
vec3 fall(vec3 p, vec3 n, vec3 sun, float d, float blur) {
	float face = dot(n, sun);
	if (face <= 0.) return vec3(0.);
	vec3 hit = p + sun * (p.x + HALF) / -sun.x;
	float v = 1. - (hit.y - 14.) / 17.;
	if (v < 0. || v > .72) return vec3(0.);
	return stained(textureLod(high, vec2(hit.z / BAY, v), blur)) * smoothstep(.72, .58, v) * face * beam(d);
}
float near_flame(vec3 to, vec3 n, float size) {
	float r = dot(to, to);
	return (.22 + .78 * max(0., dot(n, to) / sqrt(r))) / (1. + r * size);
}
vec3 candle(vec3 p, vec3 n, float bay) {
	float side = sign(p.x);
	if (pinned > .5) return WARM * near_flame(vec3(side * 2.2, 3., -3.4) - p, n, .10) * 1.3 * flick(side) * (.8 + voice);
	float k = round(p.z / BAY);
	vec3 q = vec3(p.x, p.y, p.z - BAY * k);
	float id = bay + k + side * .4;
	float c = near_flame(vec3(side * 8.2, 2.3, -.3) - q, n, 1.15) * flick(id) + .75 * near_flame(vec3(side * 8.7, 4.9, 0.) - q, n, 1.25) * flick(id + .3);
	return WARM * c * (.62 + .23 * open + 1.3 * voice);
}
"""
const STONE := SOLID + FALL + """
uniform sampler2D rock : filter_linear_mipmap, repeat_enable;
varying vec3 p; varying vec3 n_; varying vec3 dye; varying vec2 at;
void vertex() {
	p = VERTEX;
	at = stand(p.z, INSTANCE_ID);
	n_ = NORMAL; dye = COLOR.rgb;
	float side = hand(at.y);
	p.x *= side; n_.x *= side;
	POSITION = seen(vec3(p.xy, at.x), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
}
void fragment() {
	float d = at.x;
	vec3 n = normalize(n_);
	vec3 ray = normalize(vec3(p.xy - eye, d));
	if (dot(n, ray) > 0.) n = -n;
	int is = int(dye.g * 8. + .5);
	vec2 st = abs(n.y) > .75 ? p.xz : abs(n.x) > abs(n.z) ? p.zy : p.xy;
	float grain = texture(rock, st / 3.36).r / .7;
	if (is == 1) grain = mix(1., grain, .45);
	float ao = dye.r;
	float high_ = bell((p.y - 23.) / 9.);
	float side = .5 + .5 * n.x * -sign(p.x);
	// The rose is a lamp at the end of the nave, and its light runs along the stone.
	vec3 to = vec3(0., AXIS, far + .5) - vec3(p.xy, d);
	float long_ = length(to);
	float lit = max(0., dot(n, to) / long_);
	vec3 rose = own * shine * (.06 + lit) * 7. / (7. + long_);
	vec3 warm = candle(p, n, at.y) * ao;
	vec3 c = soft() * (.018 + .034 * side + .030 * (1. - open) + (lamp(d) - low * .5) * .055 * high_ * side * side) * ao;
	c += rose * .60 * ao + fall(p, n, LEVEL, d, 4.2) * 2.3 + warm * .66;
	c += own * blaze * bell((d - front) / 12.) * .40 * ao;
	c *= grain;
	if (is == 1) c *= .55;
	if (is == 2) {   // Gold leaf.
		vec3 back = reflect(ray, n);
		float glint = pow(max(0., dot(back, normalize(vec3(-sign(p.x) * .5, .25, -.8)))), 5.);
		c = c * vec3(1.9, 1.1, .4) + vec3(1., .52, .13) * (.018 + glint * (.42 + .5 * voice)) * ao * flick(at.y + floor(p.y * .4)) + warm * .9 + mix(own, vec3(1., .62, .22), .55) * shine * pow(max(0., dot(back, to / long_)), 4.) * .8;
		c = mix(c, dot(c, vec3(.35, .5, .15)) * vec3(1.75, .95, .28), .55);
	}
	if (is == 3) c = vec3(.75, .50, .24) * (.30 + .3 * voice);
	if (is == 4) c *= .25;
	if (is == 5) c = mix(own * (.05 + .3 * shine), vec3(.6, .32, .07), step(1.32, p.y) * step(p.y, 1.46) + step(p.y, .70)) * (.25 + .5 * grain) + warm * .10;
	if (is == 6) c = c * vec3(1.15, .75, .48) + warm * vec3(.42, .30, .22);
	ALPHA = 1.;
	ALBEDO = film(air(c, p.xy, d) * passing(SCREEN_UV, d), SCREEN_UV);
}"""
## The windows. In every third bay of the aisles a chapel stands instead, with a gilded altar in it.
const PANEL := SOLID + """
uniform sampler2D picture : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D shrine : filter_linear_mipmap;
uniform float chapels = 0.;
varying vec3 p; varying vec2 at; varying vec2 st;
void vertex() {
	p = VERTEX;
	at = stand(p.z, INSTANCE_ID);
	st = UV;
	POSITION = seen(vec3(p.xy, at.x), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
}
void fragment() {
	float d = at.x;
	float side = sign(p.x);
	vec3 c;
	if (chapels > .5 && mod(at.y, 3.) > 1.5) {
		vec2 q = vec2((st.x - .5) * 7., p.y);
		vec4 g = texture(shrine, vec2(q.x / 6. * -side + .5, 1. - (q.y - 1.7) / 8.03));
		float fire = flick(at.y + side * .3) * (.8 + voice);
		c = WARM * fire * .10 * exp(-dot(q - vec2(0., 3.), q - vec2(0., 3.)) * .05) + soft() * .006;
		if (abs(q.x) < 3. && q.y > 1.7 && q.y < 9.7) c = mix(c, pow(g.rgb, vec3(2.2)) * vec3(2., 1.2, .6) * fire * (.3 + 1.6 * exp(-(q.y - 1.7) * .32)), g.a);
	} else {
		vec4 g = texture(picture, st);
		float bright = lamp(d) * (side < 0. ? 1.25 : .9) + lit_by_word(at.y, side) * 2.6;
		c = stained(g) * bright * 1.35 * (1. + .10 * pulse * open) + g.a * soft() * (.010 + .035 * bright);
	}
	ALPHA = 1.;
	ALBEDO = film(air(c, p.xy, d * .8), SCREEN_UV);
}"""
const FLOOR := SOLID + FALL + """
uniform sampler2D rock : filter_linear_mipmap_anisotropic, repeat_enable;
varying vec3 p; varying vec2 at;
void vertex() {
	p = VERTEX;
	at = stand(p.z, INSTANCE_ID);
	POSITION = seen(vec3(p.xy, at.x), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
}
void fragment() {
	float d = at.x;
	vec3 up = vec3(0., 1., 0.);
	vec3 c = soft() * .032 + fall(p, up, STEEP, d, 1.2 + d * .05) * 4.5 + candle(p, up, at.y) * .7;
	c *= .35 + texture(rock, p.xz / 7.).g;
	// Worn marble: the rose, the high windows and the flames stand on their heads in it.
	vec3 ray = vec3(p.x - eye.x, eye.y, d);
	float wet = .12 + .5 * pow(1. - eye.y / length(ray), 4.);
	float to = (far - d) / d;
	vec2 there = (vec2(p.x + ray.x * to, ray.y * to) - vec2(0., AXIS)) / vec2(4.7, 7.5);
	c += own * shine * exp(-dot(there, there)) * 1.1 * wet;
	to = (sign(ray.x) * HALF - p.x) / ray.x;
	vec2 pane_ = vec2((p.z + d * to) / BAY, 1. - (ray.y * to - 14.) / 17.);
	if (pane_.y > 0. && pane_.y < 1.) c += stained(textureLod(high, pane_, 3.)) * lamp(d + d * to) * wet * .8 * exp(-(d + d * to) / 60.);
	to = 2.2 / eye.y;
	vec2 fire = vec2(abs(p.x + ray.x * to) - 8.3, p.z + d * to);
	fire.y -= BAY * round(fire.y / BAY);
	c += WARM * exp(-fire.x * fire.x * 2.2 - fire.y * fire.y * .16) * wet * (.7 + 1.4 * voice);
	ALPHA = 1.;
	ALBEDO = film(air(c, p.xy, d), SCREEN_UV);
}"""
## The four wings of the altar. Shut they are carved and enamelled, and inside they are painted.
const WING := SOLID + """
uniform sampler2D door : filter_linear_mipmap;
uniform sampler2D scenes : filter_linear_mipmap;
uniform sampler2D rock : filter_linear_mipmap, repeat_enable;
uniform vec4 wing;
varying vec3 p; varying vec3 n_; varying vec2 st; varying float d; varying vec2 cell; varying float ajar;
void vertex() {
	int k = int(COLOR.r * 4. + .5);
	float side = COLOR.g > .5 ? 1. : -1.;
	ajar = wing[k];
	float a = ajar * 2.72, u = UV.x * 4.8;
	p = vec3(side * (4.85 - u * cos(a)), VERTEX.y, -.5 - u * sin(a));
	n_ = vec3(side * sin(a), 0., -cos(a));
	st = vec2(side > 0. ? UV.x : 1. - UV.x, UV.y);
	cell = vec2(step(0., side), k > 1 ? 0. : 1.);
	d = far + p.z;
	POSITION = seen(vec3(p.xy, d), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
}
void fragment() {
	vec3 ray = normalize(vec3(p.xy - eye, d));
	bool shut = dot(n_, ray) < 0.;
	float glint = pow(max(0., dot(reflect(ray, shut ? n_ : -n_), normalize(vec3(sin(st.y * 9. + t * .3) * .12, .22, -1.)))), 24.);
	float fire = exp(-(p.y - 2.8) * .15) * flick(cell.x + cell.y * 2.) * (.8 + .7 * voice);
	float grain = texture(rock, p.xy / 5.).r / .7;
	vec3 c;
	if (shut) {
		vec4 g = textureLod(door, st, max(0., log2(d / lens.x * .11 / pane.w)));
		c = own * g.r * (.16 + .30 * open + .5 * ajar) + g.a * vec3(1., .50, .13) * (.03 + .42 * fire + .5 * glint);
		// Light presses through the joints while the count runs.
		c += own * open * (.9 * exp(-abs(p.x) * 7.) + .5 * exp(-abs(p.y - AXIS) * 9.)) * (1. - ajar);
	} else {
		c = pow(texture(scenes, (st + cell) * .5).rgb, vec3(2.2));
		float gold = smoothstep(.15, .4, c.r - c.b);
		c = c * (vec3(1.5, 1.05, .70) * (.16 + .85 * fire) + own * shine * .35) + gold * vec3(1., .6, .2) * glint * .5;
	}
	ALPHA = 1.;
	ALBEDO = film(air(c * grain, p.xy, d * .55), SCREEN_UV);
}"""
## What the wings open on: the rose in a square of gold, in a dark wall.
const END := SOLID + """
uniform sampler2D rose : filter_linear_mipmap;
uniform vec4 turn;                       // How far each part of the rose has turned.
uniform float glint; uniform float age; uniform float fine;
varying vec3 p;
void vertex() {
	p = VERTEX;
	POSITION = seen(vec3(p.xy, far), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
}
void fragment() {
	vec2 v = (p.xy - vec2(0., AXIS)) / 4.7;
	float r = length(v);
	vec3 c = own * (.004 + exp(-dot(v, v) * .10) * .05 * shine);
	if (max(abs(v.x), abs(v.y)) < 1.) {
		float a = r < .165 ? turn.x : r < .555 ? turn.y : r < .775 ? turn.z : r < 1. ? turn.w : 0.;
		vec2 w = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * v;
		vec4 g = textureLod(rose, .5 + .5 * vec2(w.x, -w.y), fine);
		if (r < 1.) {
			float ring = bell((r - age * 1.6) / .22);
			c = stained(g) * (.45 + 1.1 * open + 1.6 * blaze + 2.4 * blaze * ring + .8 * glint + .12 * pulse * open) + g.a * soft() * (.02 + .05 * shine);
		} else {
			c = g.a * (vec3(1., .52, .14) * (.16 + .16 * flick(floor(v.x) + 3.) + .16 * shine * smoothstep(1.4, 1., r)) + own * shine * .05);
		}
	}
	ALPHA = 1.;
	ALBEDO = film(c, SCREEN_UV);
}"""
## What only adds light. Red in a vertex's color tells apart the flames, the warm air around them, and the beams
## that stand under the high windows on the left.
const GLOW := LIGHT + """
uniform sampler2D high : filter_linear_mipmap, repeat_enable;
uniform sampler2D rock : filter_linear_mipmap, repeat_enable;
varying vec2 at; varying vec2 st; varying vec4 dye; varying float fire;
void vertex() {
	vec3 p = VERTEX;
	st = UV; dye = COLOR;
	at = stand(p.z, INSTANCE_ID);
	p.x *= hand(at.y);
	if (dye.r > .25) {
		float id = fract(dye.g * 7.31 + at.y * .618 + step(0., p.x) * .37);
		fire = flick(id) * (1. - .45 * smoothstep(.90, 1., sin(t * (.6 + id) + id * 40.)));
		float tall = dye.r > .75 ? (.35 + .55 * id + .40 * fire) * (1. + .6 * voice) : 1.;
		vec2 size = dye.b * 4. * (dye.r > .75 ? vec2(.072, .28 * tall) : vec2(1.));
		p.xy += st * size;
		if (dye.r > .75) p.x += max(0., st.y) * size.y * .30 * sin(t * (1.7 + id) + id * 40.);
		// Some of them burn only in the chapels.
		if (dye.a < .5 && mod(at.y, 3.) < 1.5) p.z = -99.;
	}
	at.x += p.z - VERTEX.z;
	POSITION = seen(vec3(p.xy, at.x), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
}
void fragment() {
	float d = at.x;
	vec3 c;
	if (dye.r > .75) {
		float up = st.y + .15;
		float wide = max(.002, 1.5 * sqrt(max(0., up)) * (1.1 - up));
		float body = smoothstep(wide, wide * .1, abs(st.x));
		c = mix(vec3(1.1, .28, .03), vec3(1.6, 1.05, .45), body * body * smoothstep(1., .1, up)) * body * (.7 + .8 * fire) * exp(-d / 70.);
	} else if (dye.r > .25) {
		c = WARM * pow(max(0., 1. - length(st)), 2.4) * (.17 + .28 * voice) * fire * exp(-d / 48.);
	} else {
		float edge = smoothstep(0., .16, st.y) * smoothstep(1., .84, st.y);
		vec4 g = textureLod(high, vec2(dye.g, dye.b + st.y * .56), 4.2);
		float dust = texture(rock, vec2(st.x * 1.1 + t * .006, st.y * .7 + at.y * .37 - t * .011)).b;
		c = (stained(g) * .4 + own * (g.r + g.g + g.b) * .7) * edge * pow(1. - st.x, 1.2) * (.12 + 1.7 * dust * dust) * (lamp(d) - low * .7 + lit_by_word(at.y, -1.) * 2.2) * (.62 + .16 * voice);
		c *= smoothstep(6., 18., d) * exp(-d / 60.);
	}
	ALBEDO = c * passing(SCREEN_UV, d) * quiet(SCREEN_UV);
	ALPHA = 1.;
}"""
## Light that spills from the rose into the air before the altar, through whichever wings stand open.
const HALO := LIGHT + """
uniform sampler2D rock : filter_linear_mipmap, repeat_enable;
uniform sampler2D rose : filter_linear_mipmap;
uniform vec4 wing; uniform float glint; uniform float spin; uniform float fine; uniform float age;
varying vec2 v;
void vertex() {
	v = VERTEX.xy;
	vec4 at = seen(vec3(VERTEX.xy * 4.7 + vec2(0., AXIS), far), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
	at.z = (slice.x + slice.y * .999) * at.w;   // Before all the stone.
	POSITION = at;
}
void fragment() {
	float r = length(v);
	vec2 s = smoothstep(vec2(-.5), vec2(.5), v);
	float out_ = mix(mix(wing.x, wing.y, s.x), mix(wing.z, wing.w, s.x), s.y);
	float a = atan(v.y, v.x) / 6.28318;
	float ray = texture(rock, vec2(a * 2. + spin * .16, .31 + t * .004)).b * texture(rock, vec2(a * 3. - spin * .11, .77)).b * 2.4;
	float clear = mix(.10, 1., smoothstep(1., 1.6, r));   // The altar itself stays clear of it.
	vec3 c = own * (exp(-r * 1.5) * (.30 * open + .6 * blaze + .2 * glint) * clear + ray * ray * exp(-r * .8) * clear * (.42 * open + 1.1 * blaze + .12 * voice)) * out_;
	// The rose's own pattern, thrown on the dust. It grows as it flies to the eye.
	float big = 1. + age * 1.2 + age * age * 2.;
	if (age < 1.6 && r < big) {
		float b = spin * .4 + age;
		vec4 g = textureLod(rose, .5 + .5 * (mat2(vec2(cos(b), sin(b)), vec2(-sin(b), cos(b))) * v / big), max(0., fine + .8 - log2(big)));
		c += ((g.r + .5 * g.g) * own + g.b * mix(own, pale, .5)) * step(r, big * .98) * blaze * .6 * smoothstep(.12, .5, age) * exp(-age * age * 1.6);
	}
	ALBEDO = c * smoothstep(3.3, 2.2, r) * quiet(SCREEN_UV);
	ALPHA = 1.;
}"""

static var cut := {}      ## Every mesh, once for all naves.
static var shaders := {}
static var pictures := {}

var looks: Array[ShaderMaterial] = []
var rare := {}            ## What stands in few bays: its row -> [every so many, in which, how long it is].

static func picture(name_: String) -> ImageTexture:
	if not pictures.has(name_):
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/cathedral/%s.webp" % name_))
		it.generate_mipmaps()
		pictures[name_] = ImageTexture.create_from_image(it)
	return pictures[name_]

static func shade(code: String) -> ShaderMaterial:
	if not shaders.has(code):
		shaders[code] = Shader.new()
		shaders[code].code = code
	var look := ShaderMaterial.new()
	look.shader = shaders[code]
	return look

func _init(place: int) -> void:
	if cut.is_empty():
		cut = {ring = _ring(), stone = _bay(true), plain = _bay(false), wall = _wall(), aisle = _aisle(), floor = _floor(), glow = _glow(), end = _end(), halo = _halo(),
			altar = Works.altar(), wings = Works.wings(), fire = Works.altar_flames(), screen = Works.screen(), rows = Works.screen_flames(),
			pulpit = Works.pulpit(), two = Works.pulpit_flames(), stalls = Works.stalls()}
	var all := {high = picture("wall"), rock = picture("stone")}
	var ours := all.merged({pinned = 1.0})
	_row(place, "ring", RING, 1)
	_row(place, "pulpit", STONE, 2, all, [8, 4, 3.0], true)
	_row(place, "screen", STONE, 2, all, [16, 0, 1.0])
	_row(place, "stone", STONE, FINE, all)
	_row(place, "stalls", STONE, 2, all, [16, 9, 14.0])
	_row(place, "plain", STONE, BAYS - FINE, all.merged({first = float(FINE)}))
	_row(place, "wings", WING, 1, ours.merged({door = picture("door"), scenes = picture("wings")}))
	_row(place, "altar", STONE, 1, ours)
	_row(place, "floor", FLOOR, BAYS, all)
	_row(place, "wall", PANEL, BAYS, {picture = picture("wall")})
	_row(place, "aisle", PANEL, BAYS, {picture = picture("aisle"), shrine = picture("retable"), chapels = 1.0})
	_row(place, "end", END, 1, {rose = picture("rose")})
	_row(place, "glow", GLOW, BAYS, all)
	_row(place, "fire", GLOW, 1, ours)
	_row(place, "rows", GLOW, 2, all, [16, 0, 1.0])
	_row(place, "two", GLOW, 2, all, [8, 4, 3.0], true)
	_row(place, "halo", HALO, 1, all.merged({rose = picture("rose")}))

func _row(place: int, name_: String, code: String, count: int, more := {}, stands := [], swap := false) -> void:
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.mesh = cut[name_]
	many.instance_count = count
	for k in count:
		many.set_instance_transform(k, Transform3D.IDENTITY)
	var it := MultiMeshInstance3D.new()
	it.name = name_
	it.multimesh = many
	it.custom_aabb = AABB(Vector3(-40, -40, -40), Vector3(80, 80, 80))
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var look := shade(code)
	look.render_priority = -120 + place * 30 + get_child_count()
	for key in more:
		look.set_shader_parameter(key, more[key])
	if stands:
		rare[it] = stands
		look.set_shader_parameter("every", float(stands[0]))
		look.set_shader_parameter("slot", float(stands[1]))
		look.set_shader_parameter("swap", float(swap))
	it.material_override = look
	looks.append(look)
	add_child(it)

func put(key: String, value: Variant) -> void:
	for look in looks:
		look.set_shader_parameter(key, value)

## Leaves out whatever is behind the eye or behind the altar.
func thin_out(travel: float, far: float) -> void:
	for it in rare:
		var whole: float = rare[it][0] * BAY
		var ahead := -fposmod(travel - rare[it][1] * BAY, whole)
		it.visible = ahead > -rare[it][2] or ahead + whole < far
	var bays := mini(BAYS, int(far / BAY) + 2)
	for name_ in ["floor", "wall", "aisle", "glow"]:
		(get_node(name_) as MultiMeshInstance3D).multimesh.visible_instance_count = bays
	(get_node("plain") as MultiMeshInstance3D).multimesh.visible_instance_count = maxi(1, bays - FINE)

## A frame from the edge of the picture to a window.
static func _ring() -> ArrayMesh:
	var it := Mason.new()
	for z in 2:
		for c in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1), Vector2(-1, -1)]:
			it.point(Vector3(c.x, c.y, z), Vector3.ZERO, Color.WHITE)
	it.net(2, 5, true)
	return it.mesh()

## Piers, arches, ribs and webs of one bay.
static func _bay(fine: bool) -> ArrayMesh:
	var it := Mason.new()
	var shafts := []
	for k in 8:
		shafts.append([0.98 if k % 2 == 0 else 0.92, TAU * k / 8, 0.34 if k % 2 == 0 else 0.22])
	var foot := [[0.0, 0.50], [0.45, 0.50], [0.52, 0.36], [0.85, 0.36], [0.95, 0.16], [1.12, 0.22], [1.3, 0.0]]
	var pier := foot + [[5.0, 0.0], [5.04, 0.09], [5.2, 0.09], [5.24, 0.0], [8.0, 0.0], [8.05, 0.08], [8.18, 0.0], [8.75, 0.26], [8.8, 0.36], [9.2, 0.40]]
	if not fine:
		pier = [[0.0, 0.48], [0.9, 0.36], [1.2, 0.0], [8.1, 0.0], [8.8, 0.34], [9.2, 0.40]]
	it.post(Vector3(10.75, 0, 0), Mason.cluster(0.86, shafts, 56 if fine else 32), pier)
	# Three thin shafts climb on to the vault.
	var trio := Mason.cluster(0.16, [[0.20, PI, 0.20], [0.30, PI * 0.5, 0.15], [0.30, -PI * 0.5, 0.15], [0.15, 0.0, 0.3]], 28 if fine else 14)
	it.post(Vector3(9.85, 0, 0), trio, [[9.2, 0.0], [13.9, 0.0], [13.95, 0.1], [14.15, 0.1], [14.2, 0.0], [18.1, 0.0], [18.15, 0.06], [18.3, 0.0], [18.75, 0.22], [19.0, 0.26]] if fine else [[9.2, 0.0], [18.2, 0.0], [19.0, 0.26]])
	# The arch between two piers, and the wall over it up to the string course.
	var deep := Vector3.RIGHT
	var bow := Mason.bow(Vector3(10, 9.2, BAY / 2), Vector3.BACK, 2.45, 4.0, 11 if fine else 6)
	it.sweep(bow, deep, Mason.orders(3, 0.27, 0.0, 6 if fine else 3))
	for k in bow.size() - 1:
		var out := func(p: Vector3) -> Vector3:
			var mid := Vector3(10, 9.2, BAY / 2)
			return p + (p - mid).normalized() * 1.0
		var a: Vector3 = out.call(bow[k])
		var b: Vector3 = out.call(bow[k + 1])
		it.quad(a, b, Vector3(10, 14.05, a.z), Vector3(10, 14.05, b.z), Color(0.9, Mason.STONE, 0))
	it.sweep(PackedVector3Array([Vector3(10, 14.1, 0), Vector3(10, 14.1, BAY)]), deep, PackedVector2Array([Vector2(-0.2, 0.05), Vector2(-0.12, -0.16), Vector2(0.06, -0.24), Vector2(0.18, -0.2), Vector2(0.2, 0.05)]))
	# The aisle: a dark tunnel with a rib and a shaft at each bay.
	var tunnel := PackedVector3Array()
	for k in 7:
		tunnel.append(Vector3(18.0 - 8.0 * k / 6.0, 9.0 + 5.0 * sqrt(1 - pow(1 - k / 6.0, 2)), 0))
	for at in tunnel:
		for z in [0.0, BAY]:
			it.point(at + Vector3(0, 0, z), (Vector3(12, 6, 0) - at).normalized(), Color(0.6, Mason.WEB, 0))
	it.net(tunnel.size(), 2)
	it.sweep(tunnel, Vector3.BACK, Mason.rib(0.2, 0.4, true), Mason.STONE, 0.7)
	it.post(Vector3(17.9, 0, 0), Mason.ring(0.34, 10), [[0.0, 0.15], [0.8, 0.15], [0.9, 0.0], [8.5, 0.0], [8.95, 0.25]], Mason.STONE, 0.7)
	_vault(it, fine)
	_candles(it)
	it.both()
	# Along the crown, so only once.
	it.sweep(PackedVector3Array([Vector3(0, CROWN, 0), Vector3(0, CROWN, BAY)]), Vector3.RIGHT, Mason.rib(0.2, 0.34, not fine))
	for at in [Vector3(0, CROWN - 0.3, BAY / 2), Vector3(0, CROWN - 0.3, 0)]:
		it.post(at, Mason.cluster(0.35, [[0.4, 0.0, 0.2], [0.4, PI / 2, 0.2], [0.4, PI, 0.2], [0.4, -PI / 2, 0.2]], 24), [[-0.34, -0.3], [-0.30, 0.0], [-0.12, 0.12], [0.1, 0.05]], Mason.GOLD)
	return it.mesh()

## A half bay, from a wall to the crown. Every rib starts on the capital and lies on the web.
static func _vault(it: Mason, fine: bool) -> void:
	var across := func(x: float) -> float: return SPRING + Mason.rise(HALF, CROWN - SPRING, x)
	var steps := 12 if fine else 7
	for end in [0.0, 1.0]:
		var z := func(far: float) -> float: return far if end == 0.0 else BAY - far
		# Between the arch across the nave and the diagonal rib the web is a plain curve.
		for k in steps + 1:
			var u := pow(k / float(steps), 1.4)
			var x := HALF * (1 - u)
			var slope: float = (across.call(maxf(0, x - 0.05)) - across.call(x + 0.05)) / 0.1
			for far in [0.0, BAY / 2 * u]:
				it.point(Vector3(x, across.call(x), z.call(far)), Vector3(-slope, -1, 0).normalized(), Color(lerpf(0.55, 1.0, u), Mason.WEB, 0))
		it.net(steps + 1, 2)
		# From there to the wall it twists, because the arch on the wall starts higher.
		var ribs := {}
		for k in steps + 1:
			var u := pow(k / float(steps), 1.4)
			var wall_ := Vector3(HALF, lerpf(SPRING, 24.4, minf(1, u * 6)) + Mason.rise(3.5, 6.6, 3.5 * (1 - u)) * smoothstep(0, 0.12, u), z.call(BAY / 2 * u))
			var cross := Vector3(HALF * (1 - u), across.call(HALF * (1 - u)), z.call(BAY / 2 * u))
			for s in 7:
				var at := cross.lerp(wall_, s / 6.0)
				ribs.get_or_add(s, PackedVector3Array()).append(at)
				var lean := (wall_ - cross).cross(Vector3(-HALF, 6, 0)).normalized()
				it.point(at, lean if lean.y < 0 else -lean, Color(lerpf(0.5, 1.0, u), Mason.WEB, 0))
		it.net(steps + 1, 7)
		for s in [0, 2, 4]:
			_rib(it, ribs[s], 0.17 if s == 0 else 0.13, fine)
		var third := PackedVector3Array()
		var arch := PackedVector3Array()
		for k in steps + 1:
			var u := pow(k / float(steps), 1.4)
			var x := HALF * (1 - u)
			third.append(Vector3(x, across.call(x), z.call(BAY / 4 * u)))
			arch.append(Vector3(x, across.call(x), 0))
		_rib(it, third, 0.13, fine)
		if end == 0.0:
			_rib(it, arch, 0.30, fine)
	_rib(it, PackedVector3Array([Vector3(HALF, CROWN, BAY / 2), Vector3(0, CROWN, BAY / 2)]), 0.13, false)

static func _rib(it: Mason, path: PackedVector3Array, wide: float, fine: bool) -> void:
	var way := path[-1] - path[0]
	it.sweep(path, Vector3.UP.cross(Vector3(way.x, 0, way.z)).normalized(), Mason.rib(wide, wide * 1.7, not fine))

## Before each pier stands a hearse, an iron gable full of candles, and three more burn on a bracket.
static func _tapers() -> Array[Vector3]:
	var all: Array[Vector3] = []
	for k in 11:
		all.append(Vector3(8.3 + 0.21 * (k - 5), 2.32 - 0.15 * absi(k - 5) - 0.11 * fposmod(k * 0.62, 1.0), 0))
	for k in 10:
		all.append(Vector3(8.405 + 0.21 * (k - 5), 1.98 - 0.15 * absf(k - 4.5) - 0.11 * fposmod(k * 0.38, 1.0), -0.35))
	for k in 3:
		all.append(Vector3(8.4 + 0.2 * k, 4.72 - 0.08 * (k % 2), 0.5 * (k - 1)))
	return all

static func _candles(it: Mason) -> void:
	it.post(Vector3(8.3, 0, 0), Mason.ring(0.05, 6), [[0.0, 0.35], [0.12, 0.3], [0.2, 0.0], [2.1, 0.0]], Mason.IRON)
	for side in [-1, 1]:
		it.sweep(PackedVector3Array([Vector3(8.3, 2.12, 0), Vector3(8.3 + side * 1.12, 1.32, 0)]), Vector3.BACK, Mason.rib(0.05, 0.09, true), Mason.IRON)
		it.sweep(PackedVector3Array([Vector3(8.3, 1.78, -0.35), Vector3(8.3 + side * 1.1, 0.99, -0.35)]), Vector3.BACK, Mason.rib(0.05, 0.09, true), Mason.IRON)
	it.sweep(PackedVector3Array([Vector3(8.5, 4.45, -0.6), Vector3(8.5, 4.45, 0.6)]), Vector3.RIGHT, Mason.rib(0.05, 0.08, true), Mason.IRON)
	it.sweep(PackedVector3Array([Vector3(8.5, 4.42, 0), Vector3(9.7, 3.9, 0)]), Vector3.BACK, Mason.rib(0.04, 0.08, true), Mason.IRON)
	for at in _tapers():
		it.taper(at, 0.24)

static func _wall() -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(10, 31, 0), Vector3(10, 31, BAY), Vector3(10, 14, 0), Vector3(10, 14, BAY), Color.WHITE, 4)
	it.both()
	return it.mesh()

static func _aisle() -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(18, 13, 0), Vector3(18, 13, BAY), Vector3(18, 0, 0), Vector3(18, 0, BAY), Color.WHITE, 4)
	it.both()
	return it.mesh()

static func _floor() -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(-18, 0, 0), Vector3(-18, 0, BAY), Vector3(18, 0, 0), Vector3(18, 0, BAY), Color.WHITE, 4)
	return it.mesh()

static func _end() -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(-19, 34, 0), Vector3(19, 34, 0), Vector3(-19, -1, 0), Vector3(19, -1, 0), Color.WHITE)
	return it.mesh()

static func _halo() -> ArrayMesh:
	var it := Mason.new()
	it.quad(Vector3(-3.3, 3.3, 0), Vector3(3.3, 3.3, 0), Vector3(-3.3, -3.3, 0), Vector3(3.3, -3.3, 0), Color.WHITE)
	return it.mesh()

static func _glow() -> ArrayMesh:
	var it := Mason.new()
	for side in [-1, 1]:
		var tapers := _tapers()
		for k in tapers.size():
			it.flame(tapers[k] * Vector3(side, 1, 1), k * 0.071)
		it.warmth(Vector3(side * 8.3, 2.3, 0), 2.2)
		it.warmth(Vector3(side * 8.7, 4.9, 0), 1.5)
		for k in 7:
			it.flame(Vector3(side * 16.8, 2.0, BAY / 2 + 0.7 * (k - 3)), k * 0.13, 1.2, 0.0)
	# A beam from each window down to the floor.
	var way := Vector3(0.6225, -0.7470, 0.2333) * 28.4 / 0.7470
	for p in [[28.4, 0, 0], [18.9, 0, 1], [28.4, 1, 0], [18.9, 1, 1]]:
		it.point(Vector3(-10, p[0], BAY / 2) + way * p[1], Vector3.ZERO, Color(0, 0.31, 0.153), Vector2(p[1], p[2]))
	it.net(2, 2, true)
	return it.mesh()
