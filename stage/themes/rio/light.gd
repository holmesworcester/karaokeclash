extends RefCounted
## The shaders of Rio: one sky, one haze and one set of lamps for everything that stands in it.
## A camera knows whose window it films, so each mic has an evening of its own color.

const COMMON := """
uniform vec3 high[4]; uniform vec3 low[4]; uniform vec3 warm[4]; uniform vec3 glare[4]; uniform vec3 soft[4]; uniform vec3 own[4];
uniform vec4 flood[4]; uniform vec4 front[4]; uniform vec4 force[4]; uniform vec4 voice; uniform vec4 lit; uniform vec4 burst[4]; uniform vec3 burst_tone[4]; uniform vec4 bands; uniform vec3 sunny;
uniform vec3 sun; uniform float clear; uniform float night; uniform float shade_line; uniform float t; uniform float pulse;
uniform sampler2D noise : filter_linear_mipmap, repeat_enable;
int lane_of(uint seen) { return (seen & 4u) != 0u ? 1 : (seen & 8u) != 0u ? 2 : (seen & 16u) != 0u ? 3 : 0; }
// Orange lies low toward the sun, the rest of the sky belongs to the mic.
vec3 sky(vec3 d, int k) {
	float s = max(dot(d, sun), 0.), y = max(d.y, 0.), to = .5 + .5 * dot(normalize(d.xz + 1e-5), normalize(sun.xz)); to *= to * to * to * to;
	s *= s; s *= s; s *= s; float ring = s * s; ring *= ring; ring *= ring;
	return mix(mix(low[k], warm[k], to * .9 * exp(-y * 7.)), high[k], 1. - exp(-y * 9.)) + glare[k] * (s * .045 + ring * .20) + own[k] * voice[k] * .14 * exp(-y * 10.);
}
vec3 air(vec3 c, vec3 at, vec3 eye, int k) {
	vec3 d = at - eye; float l = length(d);
	return mix(c, sky(d / l, k), 1. - exp(-l / clear));
}
float sunlit(float a, float up) { return a * a * smoothstep(shade_line - 90., shade_line + 90., up); }
// Every word that lands sends a wave of light outward from the foot of the mountain: sharp in front, with a long tail.
float run_at(float r, int k) { vec4 x = log(r / max(front[k], 1.)), e = x / mix(vec4(.24), vec4(.06), step(0., x)); return dot(exp(-e * e), force[k]); }
// Where the waves have passed, quarter after quarter stays lit, the near ones first.
float lit_at(vec2 xz, float r, int k) {
	float turn = textureLod(noise, xz / 5200., 0.).r * .85 + .10 * log(r / 2500.);
	return (.5 + .5 * lit[k]) * smoothstep(turn, turn + .14, lit[k]) * step(.01, lit[k]);
}
float glow_at(vec2 xz, float run, float on) {
	float home = fract(sin(dot(floor(xz / 420.), vec2(12.9898, 78.233))) * 43758.5);
	float band = home < .25 ? bands.x : home < .5 ? bands.y : home < .75 ? bands.z : bands.w;
	return night * (.40 + .25 * band) + on * (1. + .8 * night + .5 * band) + run * (1.6 + 1.4 * night);
}
vec3 lamp_tone(float run, int k) { return mix(vec3(1., .74, .46), own[k] * 1.7, .08 + .60 * min(run, 1.)); }
// The curve of a film: deep shadows, and highlights that roll off.
vec3 film(vec3 c) { return clamp(c * (2.51 * c + .03) / (c * (2.43 * c + .59) + .14), 0., 1.); }
"""

## Ground that has been painted beforehand: its color, its sun, its lamps, its water.
const FAR := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + COMMON + """
uniform sampler2D color_map : filter_linear_mipmap, repeat_enable; uniform sampler2D glow_map : filter_linear_mipmap, repeat_enable;
uniform sampler2D rows : filter_nearest, repeat_disable; uniform sampler2D waves : filter_linear_mipmap, repeat_enable;
varying vec3 at;
void vertex() {
	float turn = VERTEX.x / 2048. * TAU; float r = texelFetch(rows, ivec2(int(VERTEX.y), 0), 0).r;
	UV = VERTEX.xy / 2048.;
	at = vec3(sin(turn) * r, VERTEX.z, -cos(turn) * r);
	VERTEX = at;
}
void fragment() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec2 uv = vec2(UV.x, min(UV.y, .997));
	vec3 d = at - CAMERA_POSITION_WORLD; float l = length(d); d /= l;
	vec4 ground = texture(color_map, uv), lights = texture(glow_map, uv); vec3 paint = pow(ground.rgb, vec3(2.2)) * .8;
	float r_ = length(at.xz), run = run_at(r_, k), on = lit_at(at.xz, r_, k);
	// The voice brings the evening with it: shade first, and lamps in the shade.
	vec3 c = paint * (soft[k] + sunny * sunlit(lights.a, at.y) * (1. - ground.a) * (1. - .55 * on));
	if (ground.a > .02) {
		vec2 lean = texture(waves, at.xz / 610. + t * vec2(.006, .004)).rg + texture(waves, at.xz / 173. - t * vec2(.009, -.012)).rg - 1.;
		vec3 n = normalize(vec3(lean * .16, 1.)).xzy, r = reflect(d, n); r.y = abs(r.y);
		float s = max(dot(r, sun), 0.), f = 1. - max(-dot(d, n), 0.); f *= f; s *= s; s *= s; s *= s; float ring = s * s; ring *= ring; ring *= ring;
		vec3 to = burst[k].xyz - at; float b = max(dot(r, normalize(to * vec3(1., .55, 1.))), 0.);
		r.y += .10;
		vec3 w = vec3(.07, .23, .29) * soft[k] + sky(r, k) * vec3(.66, .72, .76) * (.05 + .81 * f * f) + sunny * (pow(ring, 6.5) * 5. + ring * .22);
		c += (w + burst_tone[k] * burst[k].w * pow(b, 90.) * .9) * ground.a;
	}
	vec3 lamps = -log(1.0001 - pow(lights.rgb, vec3(2.2)) * .985) / .6;
	c += lamps * lamp_tone(run, k) * glow_at(at.xz, run, on) * 1.3 + own[k] * run * (paint * 1.8 + .07);
	vec3 near_ = at - burst[k].xyz; c += (paint + .012) * burst_tone[k] * burst[k].w * 1.6 / (1. + dot(near_, near_) / 5e5);
	ALBEDO = film(mix(c, sky(d, k), 1. - exp(-l / clear)));
}"""

const NEAR := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + COMMON + """
uniform sampler2D color_map : filter_linear_mipmap_anisotropic, repeat_disable;
varying vec3 at;
void vertex() { UV = (VERTEX.xy + 460.) / 920.; at = vec3(VERTEX.x, VERTEX.z, -VERTEX.y); VERTEX = at; }
void fragment() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec4 ground = texture(color_map, UV);
	// Seen from above the cliffs have no texture, so they get one from the side.
	vec3 n = normalize(cross(dFdx(at), dFdy(at))); float steep = smoothstep(.35, .85, 1. - abs(n.y));
	float side = texture(noise, vec2(at.x + at.z, at.y * .55) * .034).r * .6 + texture(noise, vec2(at.x - at.z, at.y) * .13).r * .4;
	vec3 p = pow(ground.rgb, vec3(2.2)) * .8 * mix(1., .25 + 1.3 * side, steep), off = at - vec3(0., 704., 0.);
	vec3 c = p * (soft[k] + sunny * sunlit(ground.a, at.y) + mix(vec3(1., .8, .55), own[k], .5) * dot(flood[k], vec4(.55)) * exp(-length(off * vec3(1., .8, 1.)) / 17.) + own[k] * voice[k] * 3.5 * exp(-length(off) / 34.));
	ALBEDO = film(air(c, at, CAMERA_POSITION_WORLD, k));
}"""

const SKY := """shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never;
""" + COMMON + """
varying vec3 way;
void vertex() {
	POSITION = vec4(VERTEX.xy * 2., 0., 1.);
	vec4 v = INV_PROJECTION_MATRIX * vec4(VERTEX.xy * 2., .5, 1.);
	way = mat3(INV_VIEW_MATRIX) * (v.xyz / v.w);
}
void fragment() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec3 d = normalize(way);
	vec3 c = sky(d, k); float s = dot(d, sun);
	c += sunny * (smoothstep(.99985, .99992, s) * 6. + pow(max(s, 0.), 900.) * .8);
	if (d.y > .002) {
		vec2 p = d.xz / (d.y + .10);
		float m = texture(noise, p * .055 + t * .0009).r * .68 + texture(noise, p * .17 - t * .0006).r * .32;
		float lean = texture(noise, (p + sun.xz * .35) * .055 + t * .0009).r;
		float body = smoothstep(.50, .86, m) * smoothstep(.0, .14, d.y) * .70, to = .5 + .5 * max(s, 0.);
		vec3 tone = mix(low[k], high[k], .45) * 1.15 + warm[k] * .16 * to * to * to + sunny * mix(vec3(1.), own[k] * 1.2, .65) * (.08 + .22 * clamp((m - lean) * 2. + .3, 0., 1.)) * (.3 + .7 * max(s, 0.) * max(s, 0.));
		c = mix(c, tone, body);
		vec2 g = vec2(atan(d.x, d.z) * 70., d.y * 82.), cell = floor(g); float star = fract(sin(dot(cell, vec2(41.3, 289.1))) * 43758.5);
		c += night * (1. - body) * step(.90, star) * smoothstep(.11, .02, length(fract(g) - .5)) * smoothstep(.05, .5, d.y) * (.25 + .2 * sin(t * 1.3 + star * 90.));
	}
	ALBEDO = film(c);
}"""

## Soapstone, granite and concrete, with the floodlights at the statue's feet.
const STONE := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + COMMON + """
uniform bool carved; uniform float lift;
varying vec3 at; varying vec3 n; varying vec2 open; varying vec3 lamp;
void vertex() {
	if (carved) {
		vec2 o = COLOR.rg * 2. - 1.; vec3 q = vec3(o.x, 1. - abs(o.x) - abs(o.y), o.y);
		if (q.y < 0.) q.xz = (1. - abs(q.zx)) * vec2(q.x < 0. ? -1. : 1., q.z < 0. ? -1. : 1.);
		n = mat3(MODEL_MATRIX) * normalize(q); open = COLOR.ba;
	} else { n = mat3(MODEL_MATRIX) * NORMAL; open = vec2(1.); }
	at = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz; lamp = vec3(0.);
	// The lamps stand where they flatter this camera: warm from low on the left, the mic's color from the right and behind.
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec3 ahead = normalize(CAMERA_POSITION_WORLD * vec3(1., 0., 1.)), right = vec3(ahead.z, 0., -ahead.x);
	for (int j = 0; j < 4; j++) {
		vec3 place = j == 0 ? vec3(-23., 699., 7.) : j == 1 ? vec3(19., 700., 8.) : j == 2 ? vec3(9., 700., -19.) : vec3(-6., 698., 24.);
		vec3 tone = j == 0 ? vec3(2.3, 1.61, .92) : j == 3 ? mix(vec3(.45, .33, .21), own[k] * .45, .35) : own[k] * (j == 1 ? 1. : 2.1);
		vec3 to = right * place.x + ahead * place.z + vec3(0., place.y, 0.) - at; float l = length(to);
		lamp += tone * flood[k][j] * pow(max(dot(n, to / l) * .9 + .1, 0.), 1.2) / (1. + l * l / 600.);
	}
	// The voice is a lamp of its own, low on the camera's right, so that it shows from everywhere and leaves the folds their form.
	float turned = max(dot(n, normalize(right * .85 + ahead * .55 + vec3(0., -.25, 0.))) * .8 + .2, 0.); lamp += own[k] * voice[k] * turned * turned * 1.15;
	lamp = lamp * mix(.12, 1., open.x) * 5. + own[k] * lift + soft[k] * (.35 * max(dot(n, right), 0.)) * mix(.3, 1., open.x) * 1.2;
}
void fragment() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec3 m = normalize(n), d = normalize(at - CAMERA_POSITION_WORLD);
	vec3 stone = carved ? vec3(.25, .255, .225) : pow(COLOR.rgb, vec3(2.2)), light = lamp;
	stone *= (.78 + .44 * texture(noise, vec2(at.x + at.z, at.y) * .021).r) * (.93 + .14 * texture(noise, vec2(at.x - at.z, at.y) * .24).r);
	if (!carved) light = mix(vec3(1., .8, .55), own[k], .5) * dot(flood[k], vec4(.16)) * (.6 + .4 * m.y) + own[k] * (lift + voice[k] * .8);
	light += soft[k] * (.45 + .35 * m.y) * mix(.3, 1., open.x) * 1.2 + mix(sunny, vec3(dot(sunny, vec3(.33))), .22) * open.y * max(dot(m, sun), 0.) * (carved ? .14 + .60 * open.x * open.x : 1.) * smoothstep(shade_line - 60., shade_line + 40., at.y) * (1. - .5 * voice[k]) + warm[k] * .08 * open.x * (1. - m.y);
	vec3 c = stone * light;
	if (carved) { float edge = 1. - abs(dot(m, d)); c += edge * edge * edge * open.x * (own[k] * dot(flood[k], vec4(.025)) + sunny * .16 * pow(max(dot(d, sun), 0.), 3.)); }
	ALBEDO = film(air(c, at, CAMERA_POSITION_WORLD, k));
}"""

## Street lamps, one point each, so that they stay sharp and sparkle.
const LAMP := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never;
""" + COMMON + """
varying vec3 shine;
void vertex() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); float l = length(VERTEX - CAMERA_POSITION_WORLD), r = length(VERTEX.xz), run = run_at(r, k);
	float much = glow_at(VERTEX.xz, run, lit_at(VERTEX.xz, r, k)) * (.82 + .18 * sin(t * 2.3 + COLOR.a * 97.)) * exp(-l / clear);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(VERTEX, 1.); POSITION.z *= 1.03;
	POINT_SIZE = VIEWPORT_SIZE.y / 540. * clamp(7500. / l, 1.7, 5.5) * (.75 + .55 * COLOR.r) * (1. + .35 * min(run, 1.5));
	shine = vec3(1., COLOR.gb) * lamp_tone(run, k) * min(much, 3.2) * (.6 + 1.2 * COLOR.r);
	if (much < .01) POSITION = vec4(0., 0., -1., 1.);
}
void fragment() { vec2 p = POINT_COORD * 2. - 1.; float d = dot(p, p); ALBEDO = film(shine * (exp(-d * 7.) * 1.5 + .22 * exp(-d * 2.2)) * step(d, 1.)); }"""

## Cars on the avenues: white when they come toward the eye, red when they leave.
const CAR := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never;
""" + COMMON + """
varying vec3 shine;
void vertex() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); float go = fract(UV.x + t * UV.y); vec3 at = mix(VERTEX, CUSTOM0.xyz, go), to = CAMERA_POSITION_WORLD - at; float l = length(to);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at, 1.); POSITION.z *= 1.03;
	POINT_SIZE = VIEWPORT_SIZE.y / 540. * clamp(6000. / l, 1.6, 4.);
	bool come = dot(CUSTOM0.xyz - VERTEX, to) > 0.;
	shine = (come ? vec3(1., .93, .78) * 1.5 : vec3(1., .10, .05)) * smoothstep(0., .08, go) * smoothstep(1., .92, go) * night * exp(-l / clear);
	if (night < .05) POSITION = vec4(0., 0., -1., 1.);
}
void fragment() { vec2 p = POINT_COORD * 2. - 1.; ALBEDO = film(shine * exp(-dot(p, p) * 4.) * 1.3); }"""

## Frigate birds that ride the wind round the peak.
const BIRD := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + COMMON + """
varying vec3 at;
void vertex() {
	vec4 mine = INSTANCE_CUSTOM; float turn = mine.x * TAU + t * (.16 + .08 * mine.y), wide = 34. + 50. * mine.z;
	vec3 mid = vec3(sin(turn) * wide, 700. + 32. * mine.w + 5. * sin(t * .4 + mine.x * 9.), -cos(turn) * wide * .8);
	vec3 ahead = vec3(cos(turn), 0., sin(turn)), out_ = vec3(sin(turn), .35, -cos(turn));
	float beat = sin(t * 5. + mine.x * 40.) * smoothstep(.55, .9, sin(t * .5 + mine.y * 20.));
	at = mid + out_ * VERTEX.x + ahead * VERTEX.z + vec3(0., abs(VERTEX.x) * (.22 + .5 * beat), 0.);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at, 1.);
}
void fragment() { int k = lane_of(CAMERA_VISIBLE_LAYERS); ALBEDO = film(soft[k] * .10 + own[k] * dot(flood[k], vec4(.012))); }"""

## A tree crown: a card that turns to the camera, with the light of its leaves worked out beforehand.
const CROWN := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + COMMON + """
uniform sampler2D leaves : filter_linear_mipmap, repeat_disable;
varying vec3 day; varying vec3 lamp; varying vec3 mist; varying vec3 to_sun; varying vec3 to_lamp; varying vec2 up;
void vertex() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec3 mid = MODEL_MATRIX[3].xyz, ahead = normalize(CAMERA_POSITION_WORLD - mid); float big = length(MODEL_MATRIX[0].xyz);
	vec3 side = normalize(cross(vec3(0., 1., 0.), ahead)), rise = cross(ahead, side); mat3 frame = mat3(side, rise, ahead);
	vec3 at = mid + (side * VERTEX.x + rise * VERTEX.y) * 2.5 * big, to = vec3(0., 706., 0.) - mid;
	UV = (UV + vec2(floor(COLOR.g * 1.999), floor(fract(COLOR.g * 7.) * 1.999))) * .5;
	vec3 leaf = mix(vec3(.014, .030, .009), vec3(.036, .060, .017), COLOR.r) * 1.7;
	day = leaf * sunny * COLOR.b * smoothstep(shade_line - 90., shade_line + 90., mid.y); mist = leaf * soft[k] * 1.3; up = vec2(rise.y, ahead.y);
	lamp = leaf * (mix(vec3(1., .8, .55), own[k], .5) * dot(flood[k], vec4(1.4)) * exp(-length(to) / 16.) + own[k] * voice[k] * 8. * exp(-length(to) / 30.)); to_sun = sun * frame; to_lamp = normalize(to) * frame;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at, 1.);
}
void fragment() {
	vec4 card = texture(leaves, UV); if (card.a < .5) discard;
	vec3 m = vec3(card.rg * 2. - 1., 0.); m.z = sqrt(max(1. - dot(m.xy, m.xy), .02));
	ALBEDO = film(card.b * (mist * (.75 + .35 * dot(m.yz, up)) + day * max(dot(m, to_sun) * .85 + .15, 0.) + lamp * (.4 + .6 * max(dot(m, to_lamp), 0.))));
}"""

## Low cloud that the wind carries past the peak.
const CLOUD := """shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;
""" + COMMON + """
varying vec3 at; varying float seed; varying float thin;
void vertex() {
	vec3 mid = MODEL_MATRIX[3].xyz; float wide = length(MODEL_MATRIX[0].xyz), tall = length(MODEL_MATRIX[1].xyz);
	seed = fract(mid.y * .371);
	mid.x = mod(mid.x + t * 7. + 620., 1240.) - 620.;
	thin = smoothstep(620., 430., abs(mid.x)) * smoothstep(70., 150., length(mid - CAMERA_POSITION_WORLD));
	vec3 side = normalize(INV_VIEW_MATRIX[0].xyz * vec3(1., 0., 1.));
	at = mid + side * VERTEX.x * wide + vec3(0., VERTEX.y * tall, 0.);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at, 1.);
}
void fragment() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec2 p = UV * 2. - 1.;
	float m = texture(noise, UV * vec2(.34, .15) + vec2(seed * 7. + t * .004, seed * 3.)).r * .7 + texture(noise, UV * vec2(.9, .42) + vec2(seed - t * .009, seed)).r * .3;
	float body = smoothstep(.30, .85, m * (1.25 - dot(p, p)) + .12) * smoothstep(1., .3, length(p));
	vec3 d = normalize(at - CAMERA_POSITION_WORLD);
	vec3 c = mix(low[k], high[k], .25) + soft[k] * .35 + sunny * (.05 + .30 * pow(max(dot(d, sun), 0.), 3.)) * (.55 - .45 * p.y) * smoothstep(shade_line - 160., shade_line + 60., at.y);
	c += mix(vec3(1., .8, .6), own[k], .6) * dot(flood[k], vec4(.16)) * exp(-length(at - vec3(0., 705., 0.)) / 90.) + own[k] * voice[k] * .5 * exp(-length(at - vec3(0., 705., 0.)) / 160.);
	ALBEDO = film(c); ALPHA = body * thin * .50;
}"""

## A searchlight: a long cone, brightest along its middle.
const BEAM := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;
""" + COMMON + """
uniform int which; uniform float much;
varying float along; varying float power;
void vertex() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); power = flood[k][which] + voice[k] * .8; along = UV.y;
	vec3 foot = MODEL_MATRIX[3].xyz, top = (MODEL_MATRIX * vec4(0., 1., 0., 1.)).xyz, run = normalize(top - foot);
	vec3 at = mix(foot, top, UV.y); vec3 side = normalize(cross(run, at - CAMERA_POSITION_WORLD));
	power *= smoothstep(6., 50., length(at - CAMERA_POSITION_WORLD));     // One that the camera brushes past must not fill the window.
	at += side * VERTEX.x * mix(1.1, 26., UV.y);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at, 1.);
}
void fragment() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); float x = UV.x * 2. - 1.;
	float a = exp(-x * x * 4.) * (1. - x * x) * pow(1. - along, 1.3) * smoothstep(0., .015, along);
	a *= .75 + .5 * texture(noise, vec2(UV.x * .1 + float(which) * .3, along * .8 - t * .02)).r;
	ALBEDO = mix(vec3(1., .92, .8), own[k], .72) * a * power * much * .46;
}"""

## Fireworks: every spark is a sliver that flies along its own path and fades.
const SPARK := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;
""" + COMMON + """
varying vec4 hue;
void vertex() {
	vec3 way = NORMAL; float age = INSTANCE_CUSTOM.x, big = INSTANCE_CUSTOM.y * (.80 + .20 * fract(way.x * 57.3)); vec3 mid = MODEL_MATRIX[3].xyz;
	float now = max(age, 0.), then = max(age - .10, 0.);
	vec3 a = mid + way * big * (1. - exp(-2.6 * now)) - vec3(0., big * .16 * now * now, 0.), b = mid + way * big * (1. - exp(-2.6 * then)) - vec3(0., big * .16 * then * then, 0.);
	if (age < 0.) { a.y -= 420. * age * age; b.y -= 420. * (age - .13) * (age - .13); }
	vec4 A = PROJECTION_MATRIX * VIEW_MATRIX * vec4(a, 1.), B = PROJECTION_MATRIX * VIEW_MATRIX * vec4(b, 1.);
	vec2 px = VIEWPORT_SIZE.yy / VIEWPORT_SIZE; vec2 dir = (A.xy / A.w - B.xy / B.w) / px; dir = length(dir) > 1e-5 ? normalize(dir) : vec2(1., 0.);
	vec4 P = mix(B, A, UV.y); P.xy += (vec2(-dir.y, dir.x) * (UV.x - .5) * max(.006 + .010 * UV.y, 6. / VIEWPORT_SIZE.y) + dir * (UV.y - .5) * .003) * px * P.w;
	float live = age < 0. ? step(-.8, age) * step(way.y, -.985) * .8 : smoothstep(.04, .34, age) * smoothstep(2.1, .7, age + .5 * fract(way.x * 91.7)); 
	POSITION = live > 0. ? P : vec4(0., 0., -1., 1.);
	hue = vec4(mix(COLOR.rgb, vec3(1.), .55 * exp(-now * 5.)), live * (.7 + .5 * fract(way.y * 53.3 + age * 6.)));
}
// A bright core, a soft glow round it and a tail that dies away.
void fragment() {
	float x = UV.x * 2. - 1., tail = UV.y * UV.y * smoothstep(1., .86, UV.y) * smoothstep(1., .5, abs(x));
	ALBEDO = ((hue.rgb * 1.5 + .22) * exp(-x * x * 26.) + hue.rgb * exp(-x * x * 5.) * .75) * tail * hue.a;
}"""

## The people on the terrace. They bounce with whoever sings.
const PEOPLE := """shader_type spatial;
render_mode unshaded, cull_disabled;
""" + COMMON + """
varying vec3 at; varying vec3 n; varying vec3 dress;
void vertex() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); float who = INSTANCE_CUSTOM.x;
	at = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz; at.y += abs(sin(pulse * 3.1416 + who * 1.3)) * .55 * voice[k] * step(.25, who);
	dress = VERTEX.y > 1.42 ? vec3(.22, .12, .07) : COLOR.rgb; n = NORMAL;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at, 1.);
}
void fragment() {
	int k = lane_of(CAMERA_VISIBLE_LAYERS); vec3 m = normalize(n);
	vec3 c = mix(vec3(dot(dress, vec3(.34))), dress, .6) * .75 * (soft[k] * (.7 + .3 * m.y) + sunny * max(dot(m, sun), 0.) * smoothstep(shade_line - 60., shade_line + 40., at.y));
	c += dress * mix(vec3(1., .84, .62), own[k], .3) * dot(flood[k], vec4(.22));
	ALBEDO = film(c);
}"""

static func make(code: String) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = code
	return it
