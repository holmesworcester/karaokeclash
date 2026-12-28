shader_type canvas_item;
// Everything in a room goes through here: pots of flat paint, and the light of a lamp, a fire and the moon with
// hard edges. The vertex color says: how far a thing shines by itself, what it is (0 a piece of the picture, .25 a
// shadow, .5 and up the paper of a gray page, .125 a thing on it, 1 the room itself), how white it flashes, and how solid it is.
uniform sampler2D ridges : filter_linear_mipmap, repeat_enable;
uniform sampler2D coat : filter_linear_mipmap, repeat_enable;
uniform vec2 spot; uniform float unit; uniform float wide; uniform float flip;
uniform vec3 own; uniform vec3 wall; uniform vec3 boards;
uniform vec2 lamp_at; uniform float lean; uniform float lamp;
uniform vec2 fire_at; uniform float fire;
uniform float hour; uniform float awake;
uniform vec4 moon[2]; uniform vec4 moon_cut;      // Where it is in each window, how large, and whether it is there.
uniform vec4 words; uniform float reading;
uniform float two; uniform float deep;
const float CORNER = 372.; const float FLOOR = 790.; const vec2 SILL = vec2(62., 625.);
varying vec4 what; varying vec2 at;

void vertex() {
	what = COLOR;
	at = ((MODEL_MATRIX * vec4(VERTEX, 0., 1.)).xy - spot) / unit;
	if (flip < 0.) at.x = wide - at.x;
}
float edge(float d) { return smoothstep(-.8, .8, d * unit); }     // 1 where d is above 0.
float floor_line(float x) { return FLOOR + max(0., CORNER - x) * .42; }
// 1 inside the window's glass. It is on a wall that comes toward us.
float glass(vec2 p) {
	vec2 q = p - SILL;
	float top = -560. + 74. * q.x / 290., low = -74. * q.x / 290.;
	return edge(q.x - 6.) * edge(284. - q.x) * edge(q.y - top - 6.) * edge(low - 6. - q.y);
}
// What the lamp reaches: a fan up the wall, a fan down it, and a pool on the floor.
float lamplight(vec2 p, float low, float rough) {
	vec2 d = p - lamp_at;
	d = vec2(d.x * cos(lean) + d.y * sin(lean), d.y * cos(lean) - d.x * sin(lean));
	float x = abs(d.x) - rough;
	float up = edge(-d.y * 1.95 + 44. - x) * edge(-d.y - 0.);
	float down = edge(d.y * 2.5 + 70. - x) * edge(d.y);
	vec2 q = (p - vec2(lamp_at.x + 40., FLOOR + 235.)) / vec2(890., 262.);
	float pool = edge((1. - length(q)) * 262. + rough);
	return p.y < low ? max(up, down) : pool;
}
float firelight(vec2 p, float rough) {
	vec2 q = (p - fire_at) / vec2(370. + 80. * fire, 118. + 30. * fire);
	return edge(p.y - fire_at.y + 24.) * (.55 * edge((1. - length(q)) * 118. + rough) + .45 * edge((.66 - length(q)) * 118. + rough));
}
// The window again, laid over whatever is on the floor.
float moonlight(vec2 p, vec4 m, float rough) {
	float y = (p.y - 822.) / 246.;
	float x = (p.x - (1010. - .55 * (SILL.y - m.y)) - (p.y - 822.) * .95 + rough) / 390.;
	return m.w * edge(min(min(x, 1. - x), abs(x - .5) - .035) * 390.) * edge(min(min(y, 1. - y), abs(y - .5) - .04) * 246.);
}

void fragment() {
	vec2 p = at;
	float side = two > .5 && p.x > wide * .5 ? 1. : 0.;
	if (side > .5) p.x = wide - p.x;
	bool room = what.g > .75;
	bool page = what.g > .06 && what.g < .75;      // The lights of the room do not reach it.
	vec4 c;
	float shine = what.r;
	if (room) {
		float low = floor_line(p.x);
		bool flat_ = p.x > CORNER;
		float hair = texture(ridges, (p.y > low ? vec2(p.x + p.y * .4, p.y * 1.7) : flat_ ? p : vec2(p.x * 1.5, p.y + p.x * .22)) / 1024.).r - .5;
		float second = smoothstep(.50, .62, texture(coat, p / vec2(1500., 1100.) + .3 * side).r);
		c = vec4(wall * (flat_ ? 1. : .86), 1.);
		c.rgb *= 1. + .060 * second + .20 * hair;
		vec3 plank = boards * (1. + .06 * second + .26 * hair);
		c.rgb = mix(c.rgb, plank, edge(p.y - low + hair * 9.));
		// A darker line where wall meets wall, and wall meets floor.
		c.rgb *= 1. - .30 * edge(3.2 - abs(p.y - low + hair * 9.) + hair * 5.) - (p.y < low ? .22 * edge(2.4 - abs(p.x - CORNER) + hair * 5.) : 0.);
		float g = glass(p);
		if (g > 0.) {
			vec4 m = moon[int(side)];
			vec3 sky = mix(mix(vec3(.17, .20, .47), vec3(.055, .085, .25), hour), wall * .5, .16) * (1. + .5 * hair + .10 * second);
			float far = length(p - m.xy);
			sky += (.075 * edge(m.z * 1.95 - far + hair * 20.) + .11 * edge(m.z * 1.42 - far + hair * 16.)) * m.w * vec3(.75, .85, 1.);
			vec2 q = (p - m.xy) / m.z;
			if (m.w > 0. && max(abs(q.x), abs(q.y)) < 1.) {
				vec4 disc = texture(TEXTURE, (moon_cut.xy + q * moon_cut.zw) * TEXTURE_PIXEL_SIZE);
				sky = mix(sky, disc.rgb * 1.02, disc.a * m.w);
			}
			c.rgb = mix(c.rgb, sky, g);
			shine = max(shine, g);
		}
	} else if (what.g > .4) {
		float hair = texture(ridges, p / 700.).r - .5;
		// Dark paper, and on it a lighter patch for the one thing that is there.
		float patch_ = edge((1. - length((at - vec2(wide * .5, 640.)) / vec2(560., 370.))) * 370. + (texture(coat, at / 2600.).r - .5) * 22.);
		c = vec4(mix(mix(vec3(.15), own * .40, .66), mix(vec3(.50), own, .44), patch_) * (.96 + .18 * hair), what.a);
		shine = 1.;
	} else if (what.g > .2) {
		c = vec4(own * .10, what.a);
		shine = 1.;
	} else {
		c = texture(TEXTURE, UV);
		c.a *= what.a;
		if (what.g > .06) {
			float tone = dot(c.rgb, vec3(.34, .46, .20));
			c.rgb = mix(own * .16 + .03, mix(vec3(.94, .93, .92), own, .10), smoothstep(.0, .92, tone));
			shine = 1.;
		}
	}
	float rough = (texture(coat, p.yx / 1700.).r - .5) * 26. + (texture(ridges, p.yx / 900.).r - .5) * 1.6;   // Cut by hand, not torn.
	float l = dot(c.rgb, vec3(.34, .46, .20));
	// By night every pot runs toward the room's own color. By lamplight they clash.
	vec3 night = mix(c.rgb * mix(.66, .40, hour) * (1.15 - .15 * deep), own * mix(.12, .07, hour) + own * l * mix(.78, .56, hour), mix(.46, .74, hour));
	vec3 dim = mix(night, c.rgb * mix(mix(.82, .72, deep), mix(.72, .60, deep), hour), awake);
	float lit = max(lamplight(at, floor_line(p.x), rough) * lamp, shine);
	float warm = firelight(at, rough) * (1. - .55 * lit);
	float cool = moonlight(p, moon[int(side)], rough) * (1. - .8 * lit) * (1. - .45 * awake);
	if (page) warm = cool = 0.;
	vec3 k = mix(dim, c.rgb * mix(vec3(1.05, 1.02, .94), vec3(1.), shine), lit);
	k = mix(k, c.rgb * vec3(1.12, .92, .70) + vec3(.07, .02, 0.), warm * .62);
	k = mix(k, mix(c.rgb, vec3(.80, .88, 1.), .20) * 1.02, cool * .60);
	k = mix(k, vec3(1., .98, .90), what.b);
	// A soft cloud behind the words.
	vec2 q = max(abs(at - words.xy) - words.zw + vec2(60., 40.), 0.);
	k *= 1. - reading * (room ? .20 + deep * .16 : .46) * (room ? smoothstep(420., 0., length(q)) : smoothstep(150., 0., length(q)));
	COLOR = vec4(k, c.a);
}
