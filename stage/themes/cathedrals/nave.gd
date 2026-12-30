extends Node3D
## One singer's nave. One bay of a real cathedral is cut in stone once and stands in a row; the eye never moves, the
## bays come to it. At the end stands that cathedral's own great wall of glass. The whole nave can turn about the middle
## of its lower rose, more or less at each distance, so that a twist runs through it from end to end.
##
## A house (houses/NAME.gd) holds the measures and cuts the stone. Everything here is the same for all of them.
##
## It is drawn from near to far, so that nothing hidden is ever painted. Each nave has its own slice of the depth, and
## a ring around its window first lifts the rest of the picture over that slice, which keeps it inside its window.

const Mason := preload("res://themes/cathedrals/mason.gd")
const Yard := preload("res://themes/cathedrals/yard.gd")
const FINE := 3           ## The bays nearest to the eye are cut finer.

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
uniform float pinned = 0.;               // It belongs to the end wall.
uniform float swap = 0.;                 // Left and right in turns.
uniform vec3 own; uniform vec3 other; uniform vec3 pale;
uniform float open; uniform float reach; uniform float low; uniform float blaze; uniform float front;
uniform float shine;                     // How much light the wings let out.
uniform float voice; uniform float t; uniform float pulse;
uniform float hush;                      // How dark the cloud behind the words is.
uniform vec4 spark[4];                   // Bay, side and strength of a window that a word has lit.
uniform float sway; uniform float ripple; // How far the altar has turned, and the twist that runs to the eye at `front`.
uniform float BAY; uniform float HALF;     // From pier to pier, and half the width of the nave.
uniform float AXIS; uniform float RADIUS; // The lower rose: how high its middle is, and how big it is.
uniform vec2 GREAT;                       // The same of the great rose.
uniform vec2 GLASS;                       // Where the picture of the high wall begins, and how tall it is.
uniform float DEEP;                       // How far behind the gate the end wall stands. Without a gate it is 0.
uniform vec4 wing;                        // How far the end wall is lit: the lower rose, the figures, the gallery, the great rose.
uniform vec4 FIRE;                        // The candles of a pier: how far from the wall and how high the lower ones are, then the upper ones.
uniform float metre;                      // How many points of the screen a metre takes at the end wall.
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
	return vec4(pane.x * p.z + pane.z * lens.x * p.x / lens.y, up * (pane.y * p.z + pane.w * (lens.x * p.y + lens.z * p.z)), slice.x * p.z + slice.y * (.5 - .5 * p.z / (far + DEEP + .6)), p.z);
}
float level(float size, float r) { return max(0., log2(size / (2. * r * metre))); }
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
	vec2 q = (p - eye) * far / d - vec2(0., AXIS - eye.y);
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
uniform vec3 STEEP; uniform vec3 LEVEL;           // Towards the light, a little behind the eye.
uniform sampler2D high : filter_linear_mipmap, repeat_enable;
vec3 fall(vec3 p, vec3 n, vec3 sun, float d, float blur) {
	float face = dot(n, sun);
	if (face <= 0.) return vec3(0.);
	vec3 hit = p + sun * (p.x + HALF) / -sun.x;
	float v = 1. - (hit.y - GLASS.x) / GLASS.y;
	if (v < 0. || v > .72) return vec3(0.);
	return stained(textureLod(high, vec2(hit.z / BAY, v), blur)) * smoothstep(.72, .58, v) * face * beam(d);
}
float near_flame(vec3 to, vec3 n, float size) {
	float r = dot(to, to);
	return (.22 + .78 * max(0., dot(n, to) / sqrt(r))) / (1. + r * size);
}
vec3 candle(vec3 p, vec3 n, float bay) {
	float side = sign(p.x);
	vec3 tint = mix(WARM, own * .75, .60 * (1. - open));   // At rest the stone keeps more of the mic's color. Orange on green would be yellow.
	if (pinned > .5) return tint * near_flame(vec3(side * 2.6, 4., -5.) - p, n, .035) * 1.5 * flick(side) * (.8 + voice);
	float k = round(p.z / BAY);
	vec3 q = vec3(p.x, p.y, p.z - BAY * k);
	float id = bay + k + side * .4;
	float c = near_flame(vec3(side * (HALF - FIRE.x), FIRE.y, -.3) - q, n, 1.15) * flick(id) + .75 * near_flame(vec3(side * (HALF - FIRE.z), FIRE.w, 0.) - q, n, 1.25) * flick(id + .3);
	return tint * c * (FIRE.y > 10. ? .20 + .50 * open + 1.1 * voice : .52 + .33 * open + 1.3 * voice);   // Up on the stone they are nearer to it.
}
"""
const STONE := SOLID + FALL + """
uniform sampler2D rock : filter_linear_mipmap, repeat_enable;
varying vec3 p; varying vec3 n_; varying vec3 dye; varying vec2 at; varying vec2 leaf;
void vertex() {
	p = VERTEX; leaf = UV;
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
	float high_ = bell((p.y - GLASS.x - .5 * GLASS.y) / 10.);
	float side = .5 + .5 * n.x * -sign(p.x);
	// The rose is a lamp at the end of the nave, and its light runs along the stone.
	vec3 to = vec3(0., AXIS, far + DEEP + .5) - vec3(p.xy, d);
	float long_ = length(to);
	float lit = max(0., dot(n, to) / long_);
	vec3 rose = own * shine * (.06 + lit) * 7. / (7. + long_);
	vec3 up_ = vec3(0., GREAT.x, far + DEEP + .5) - vec3(p.xy, d);
	float tall = length(up_);
	rose += own * shine * wing.w * (.05 + max(0., dot(n, up_) / tall)) * 11. / (11. + tall);
	vec3 warm = candle(p, n, at.y) * ao;
	vec3 c = soft() * (.018 + .034 * side + .030 * (1. - open) + (lamp(d) - low * .5) * .085 * high_ * side * side) * ao;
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
	if (is == 7) {   // Carved leaves, in two rows.
		float carved = 0.;
		for (float row = 1.; row >= 0.; row--) {   // The upper row stands behind the lower. A stalk each, and a head of three lobes.
			vec2 q = vec2(fract(leaf.x + .5 * row) - .5, leaf.y - (row > .5 ? .86 : .48));
			float lobe = min(length(q * vec2(1., 1.5) - vec2(0., .12)), length(vec2(abs(q.x) - .21, q.y * 1.5 + .06)));
			float head = smoothstep(.25, .05, lobe), stalk = smoothstep(.13, .02, abs(q.x)) * step(q.y, .0) * .55;
			carved = max(carved * smoothstep(.30, .22, lobe) * -1. + carved, max(head, stalk));
		}
		if (leaf.y < 0.) {   // A band of them: two rows of leaves close together, without stalks.
			carved = 0.;
			for (float row = 0.; row < 2.; row++) {
				vec2 q = vec2(fract(leaf.x + .5 * row) - .5, (-leaf.y - .27 - .46 * row) * .95);
				float lobe = min(length(q - vec2(0., .13)), length(vec2(abs(q.x) - .19, q.y + .06)));
				carved = max(carved, smoothstep(.27, .04, lobe) * (.75 + .25 * cos(q.x * 30.)));
			}
		}
		c *= .30 + 1.25 * carved;
	}
	if (is == 6) c = c * vec3(1.15, .75, .48) + warm * vec3(.42, .30, .22);
	ALPHA = 1.;
	ALBEDO = film(air(c, p.xy, d) * passing(SCREEN_UV, d), SCREEN_UV);
}"""
## The high wall and the wall of the aisle: windows, and the stone between them.
const PANEL := SOLID + """
uniform sampler2D picture : filter_linear_mipmap_anisotropic, repeat_enable;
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
	vec4 g = texture(picture, st);
	float bright = lamp(d) * (side < 0. ? 1.25 : .9) + lit_by_word(at.y, side) * 2.6;
	vec3 c = stained(g) * bright * 1.35 * (1. + .10 * pulse * open);
	c += g.a * soft() * (.050 + .06 * (1. - open) + .05 * bright + .20 * shine * exp(-(far - d) / 26.) + .30 * blaze * bell((d - front) / 12.));
	c += g.a * WARM * (FIRE.y > 10. ? .012 + .02 * open : .035) * (1. + voice) * exp(-max(0., p.y - FIRE.y) / 14.);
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
	float to = (far + DEEP - d) / d;
	vec2 there = (vec2(p.x + ray.x * to, ray.y * to) - vec2(0., AXIS)) / vec2(RADIUS, RADIUS * 1.6);
	c += own * shine * exp(-dot(there, there)) * 1.1 * wet;
	to = (sign(ray.x) * HALF - p.x) / ray.x;
	vec2 pane_ = vec2((p.z + d * to) / BAY, 1. - (ray.y * to - GLASS.x) / GLASS.y);
	if (pane_.y > 0. && pane_.y < 1.) c += stained(textureLod(high, pane_, 3.)) * lamp(d + d * to) * wet * .8 * exp(-(d + d * to) / 60.);
	to = 2.2 / eye.y;
	vec2 fire = vec2(abs(p.x + ray.x * to) - HALF + 1.7, p.z + d * to);
	fire.y -= BAY * round(fire.y / BAY);
	c += WARM * exp(-fire.x * fire.x * 2.2 - fire.y * fire.y * .16) * wet * (.7 + 1.4 * voice);
	ALPHA = 1.;
	ALBEDO = film(air(c, p.xy, d), SCREEN_UV);
}"""
## The wall at the end: its roses can turn, and its parts are lit one after the other.
const END := SOLID + """
uniform sampler2D west : filter_linear_mipmap;
uniform sampler2D small : filter_linear_mipmap;
uniform sampler2D great : filter_linear_mipmap;
uniform vec2 WEST;                       // Half its width, and its height.
uniform float SILL;                      // Where its picture begins.
uniform vec2 BLOOM;                      // A rose that opens from its middle outwards, one ring on each beat: where the rings end.
uniform vec2 STOREY;                     // Where the gallery begins and ends.
uniform vec2 HUB;                        // How big the middle of each rose is, which turns against the rest. Without a rose it is 0.
uniform vec2 PIX;                        // How many points across the pictures of the two roses are.
uniform vec4 turn;                       // How far the lower rose, its middle, the great rose and its middle have turned.
uniform float glint; uniform float age;
varying vec3 p;
void vertex() {
	p = VERTEX;
	POSITION = seen(vec3(p.xy, far + DEEP), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
}
vec4 wheel(sampler2D of, vec2 v, float a, float lod) {
	vec2 w = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * v;
	return textureLod(of, .5 + .5 * vec2(w.x, -w.y), lod);
}
void fragment() {
	vec4 g = abs(p.x) < WEST.x && p.y < WEST.y && p.y > SILL ? texture(west, vec2(p.x / WEST.x * .5 + .5, (WEST.y - p.y) / (WEST.y - SILL))) : vec4(0., 0., 0., .4);
	vec2 a = (p.xy - vec2(0., AXIS)) / RADIUS, b = (p.xy - vec2(0., GREAT.x)) / GREAT.y;
	float ra = length(a), rb = length(b);
	float on = p.y > STOREY.y ? wing.w : p.y > STOREY.x ? wing.z : wing.x, ring = 0.;
	if (BLOOM.x > 0.) on = rb < BLOOM.x ? wing.y : rb < BLOOM.y ? wing.z : rb < 1. || p.y > STOREY.y ? wing.w : wing.x;
	if (ra < 1. && HUB.x > 0.) {
		g = wheel(small, a, ra < HUB.x ? turn.y : turn.x, level(PIX.x, RADIUS));
		ring = bell((ra - age * 1.6) / .22);
	} else if (rb < 1. && HUB.y > 0.) {
		g = wheel(great, b, rb < HUB.y ? turn.w : turn.z, level(PIX.y, GREAT.y));
		ring = bell((rb - age * 1.6 + .5) / .22);
	}
	vec3 c = stained(g) * (.10 + on * (.35 + 1.0 * open + .12 * pulse * open) + 1.6 * blaze * on + 2.4 * blaze * ring + .8 * glint * on);
	// The figures stand in the light of candles, which climbs from row to row.
	float climb = wing.y * smoothstep(0., 3., STOREY.x * 1.15 * wing.y - p.y + 2.) * step(p.y, STOREY.x);
	c += g.a * g.a * 1.5 * (soft() * (.06 + .09 * shine) + own * blaze * .14 + WARM * climb * (.14 + .07 * flick(floor(p.x)) + .16 * voice) + WARM * .05 * exp(-max(0., p.y - SILL) / 7.));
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
## Light that spills from a rose into the air before it.
const HALO := LIGHT + """
uniform sampler2D rock : filter_linear_mipmap, repeat_enable;
uniform sampler2D rose : filter_linear_mipmap;
uniform float glint; uniform float spin; uniform float age;
uniform vec2 mid; uniform int mine; uniform float size;   // Which rose, and how big its picture is.
varying vec2 v;
void vertex() {
	v = VERTEX.xy;
	vec4 at = seen(vec3(VERTEX.xy * mid.y + vec2(0., mid.x), far + DEEP), PROJECTION_MATRIX[1][1] < 0. ? -1. : 1.);
	at.z = (slice.x + slice.y * .999) * at.w;   // Before all the stone.
	POSITION = at;
}
void fragment() {
	float r = length(v);
	float out_ = wing[mine], fine = level(size, mid.y);
	float a = atan(v.y, v.x) / 6.28318;
	float ray = texture(rock, vec2(a * 2. + spin * .16, .31 + t * .004)).b * texture(rock, vec2(a * 3. - spin * .11, .77)).b * 2.4;
	float clear = mix(.10, 1., smoothstep(1., 1.6, r));   // The rose itself stays clear of it.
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

static var cut := {}      ## House -> its meshes, cut once.
static var shaders := {}
static var pictures := {}

var house                 ## Its measures, from houses/.
var looks: Array[ShaderMaterial] = []
var rare := {}            ## What stands in few bays: its row -> [every so many, in which, how long it is].

static func picture(name_: String) -> ImageTexture:
	if not pictures.has(name_):
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/cathedrals/%s.webp" % name_))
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

func _init(place: int, house_) -> void:
	house = house_
	var of: String = house.NAME
	if not cut.has(of):
		cut[of] = {ring = Yard.ring(), stone = house.bay(true), plain = house.bay(false), wall = Yard.wall(house), aisle = Yard.aisle(house), floor = Yard.floor_(house),
			glow = Yard.glow(house), end = Yard.end(house), halo = Yard.halo()}
		if house.GATE:
			cut[of].gate = house.gate()
		if house.SIX:
			cut[of].vault = Yard.vault_six(house)
	var all := {high = picture(of + "/wall"), rock = picture("stone")}
	_row(place, "ring", RING, 1)
	_row(place, "stone", STONE, FINE, all)
	_row(place, "plain", STONE, house.BAYS - FINE, all.merged({first = float(FINE)}))
	if house.GATE:
		_row(place, "gate", STONE, 1, all.merged({pinned = 1.0}))
	if house.SIX:
		_row(place, "vault", STONE, house.BAYS / 2 + 1, all.merged({every = 2.0}))
	_row(place, "floor", FLOOR, house.BAYS, all)
	_row(place, "wall", PANEL, house.BAYS, {picture = picture(of + "/wall")})
	_row(place, "aisle", PANEL, house.BAYS, {picture = picture(of + "/aisle")})
	_row(place, "end", END, 1, {west = picture(of + "/west"), small = picture(of + "/" + house.LOWER), great = picture(of + "/" + house.UPPER), SILL = house.SILL, BLOOM = house.BLOOM, PIX = house.PIX, WEST = house.WEST, STOREY = house.STOREY, HUB = house.HUB})
	_row(place, "glow", GLOW, house.BAYS, all)
	_row(place, "halo", HALO, 1, all.merged({rose = picture(of + "/" + house.LOWER), mid = Vector2(house.AXIS, house.RADIUS), mine = 3 if house.BLOOM.x > 0 else 0, size = house.PIX.x}))
	if house.HUB.x > 0 and house.HUB.y > 0:
		_row(place, "glory", HALO, 1, all.merged({rose = picture(of + "/great"), mid = house.GREAT, mine = 3, size = house.PIX.y}), [], false, "halo")
	for name_ in ["BAY", "HALF", "AXIS", "RADIUS", "GREAT", "GLASS", "STEEP", "LEVEL", "DEEP", "FIRE"]:
		put(name_, house[name_])

func _row(place: int, name_: String, code: String, count: int, more := {}, stands := [], swap := false, shape := "") -> void:
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.mesh = cut[house.NAME][shape if shape else name_]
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

## Leaves out whatever is behind the eye or behind the end wall.
func thin_out(travel: float, far: float) -> void:
	for it in rare:
		var whole: float = rare[it][0] * house.BAY
		var ahead := -fposmod(travel - rare[it][1] * house.BAY, whole)
		it.visible = ahead > -rare[it][2] or ahead + whole < far
	var bays := mini(house.BAYS, int((far + house.DEEP) / house.BAY) + 2)
	for name_ in ["floor", "wall", "aisle", "glow"]:
		(get_node(name_) as MultiMeshInstance3D).multimesh.visible_instance_count = bays
	(get_node("plain") as MultiMeshInstance3D).multimesh.visible_instance_count = maxi(1, bays - FINE)
