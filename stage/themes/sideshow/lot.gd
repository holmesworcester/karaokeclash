extends RefCounted
## Where it happens: a wet crossing in Oakland at two in the morning, under sodium lamps. To the north
## stands downtown with its old newspaper tower, to the west the cranes of the port and the bridge, to the
## east the hills and the train on its viaduct.

const Solids := preload("res://themes/sideshow/solids.gd")
const Kitten := preload("res://themes/sideshow/kitten.gd")
enum { WALL, WINDOWS, LAMP, STEEL, TRAIN, FLOOD, SCREEN }
const CURB := 12.5          ## From the middle of the crossing to the pavement.
const LAMPS := [Vector3(-13.6, 0, -13.6), Vector3(13.6, 0, -13.6), Vector3(13.6, 0, 13.6), Vector3(-13.6, 0, 13.6)]
const RAIL := 47.0          ## Where the train runs.
const HAZE := """
uniform float day = 0.;     // Afternoon sun instead of the city's night.
const vec3 SUN = vec3(-.9266, .3746, .0324);     // In the west, 22 degrees up: city_hills.py and hills.gd have the same.
uniform sampler2D roofs : filter_linear_mipmap, repeat_disable;     // How high the houses stand, from above.
uniform float shady = 0.;    // Whether there is such a picture: metres from side to side.
// How much of the sun comes past the roofs between it and a point.
float sunny(vec3 p) {
	if (shady < 1.) return 1.;
	float lit = 1.;
	for (int k = 0; k < 34; k++) {
		float s = 2. + pow(float(k) / 33., 1.6) * 430.;
		vec3 q = p + SUN * s;
		lit = min(lit, clamp(.5 + (q.y - textureLod(roofs, q.xz / shady + .5, 0.).r * 255.) / (.4 + s * .022), 0., 1.));
		if (lit < .01) break;
	}
	return lit;
}
vec3 sunlight(vec3 p, vec3 n) {
	float face = max(0., dot(n, SUN));
	float sun = face > 0. ? sunny(p + n * .9) : 0.;
	// Less of the sky reaches the foot of a street than its roofs, and sunlit walls across it give some back.
	float deep = shady < 1. ? 0. : clamp((textureLod(roofs, p.xz / shady + .5, 5.).r * 255. + 8. - p.y) / 46., 0., 1.);
	return vec3(1.34, .94, .58) * face * 1.2 * sun + vec3(.26, .33, .48) * (.55 + .45 * n.y) * (1. - .52 * deep) + vec3(.115, .088, .060) * (1. - .8 * n.y);
}
vec3 haze(vec3 c, float far, vec3 way) {
	vec3 air = mix(vec3(.170, .066, .034), vec3(.040, .026, .066), smoothstep(-.02, .30, way.y));
	far *= 1. - day;      // By day hills.gd lays the air over everything at once.
	return mix(air, c, exp(-far * .0042));
}
"""

const SKY := """shader_type sky;
uniform vec3 glow_low = vec3(.245, .098, .046);
uniform vec3 glow_mid = vec3(.050, .028, .078);
uniform float hills = 1.;
uniform float stars = 1.;   // Out at dusk there are none yet.
uniform float day = 0.;     // A clear afternoon, between the two colors, instead of the city's night.
float h1(vec2 a) { a = fract(a * vec2(123.34, 456.21)); a += dot(a, a + 45.32); return fract(a.x * a.y); }
float grain(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h1(i), h1(i + vec2(1., 0.)), f.x), mix(h1(i + vec2(0., 1.)), h1(i + vec2(1.)), f.x), f.y);
}
void sky() {
	vec3 d = EYEDIR;
	float a = atan(d.x, -d.z);     // 0 is north and a quarter turn is east.
	float h = d.y;
	// The city lights the fog from below: sodium at the foot, violet above, and hardly a star.
	vec3 c = mix(glow_low, glow_mid, smoothstep(-.02, .24, h));
	c = mix(c, vec3(.008, .008, .026), smoothstep(.14, .70, h));
	vec2 p = d.xz / (h + .16);
	float fog = grain(p * 1.1) * .55 + grain(p * 2.7 + 4.) * .3 + grain(p * 6.1 + 9.) * .15;
	c += vec3(.150, .072, .060) * smoothstep(.42, .85, fog) * smoothstep(.02, .16, h) * smoothstep(.95, .25, h);
	c += vec3(.8) * step(.9965, h1(floor(vec2(a * 160., h * 160.)))) * smoothstep(.35, .7, h) * (1. - smoothstep(.4, .6, fog)) * .7 * stars;
	// The hills in the east, with a lamp on every porch.
	float east = smoothstep(.25, .75, a) * smoothstep(2.9, 2.4, a);
	float ridge = .035 + east * (.070 + .040 * grain(vec2(a * 3., 1.)) + .018 * grain(vec2(a * 11., 3.)));
	float hill = smoothstep(ridge + .002, ridge - .002, h) * step(.001, east) * hills;
	c = mix(c, vec3(.050, .026, .036), hill * .92);
	vec2 cell = vec2(a * 150., h * 210.);
	float porch = step(.80, h1(floor(cell))) * smoothstep(.40, .12, length(fract(cell) - .5)) * step(h, ridge - .010);
	c += mix(vec3(1., .62, .25), vec3(1., .9, .7), h1(floor(cell) + 7.)) * porch * hill * 1.1 * h1(floor(cell) + 3.);
	vec3 noon = mix(glow_low, glow_mid, smoothstep(.0, .34, h));
	noon = mix(noon, glow_mid * .55, smoothstep(.30, .95, h));
	// A few high clouds.
	noon *= 1.15;
	noon = mix(noon, vec3(1.10, 1.02, .96), smoothstep(.55, .85, fog) * smoothstep(.06, .25, h) * smoothstep(.9, .35, h) * .5);
	// The sun, low in the west, with a glow round it and the spikes that a lens makes of it.
	vec3 sun = vec3(-.9266, .3746, .0324);
	float near_ = max(0., dot(d, sun));
	vec3 side = normalize(cross(sun, vec3(0., 1., 0.))), over = cross(side, sun);
	float turn = atan(dot(d, over), dot(d, side)), off = acos(min(near_, 1.));
	// Cream first and then gold: blue and gold straight into each other make grey.
	noon = mix(noon, vec3(1.22, .92, .58), .78 * pow(near_, 3.5) * (1. - .6 * smoothstep(.2, .9, h)));
	noon = mix(noon, vec3(1.50, .86, .34), .80 * pow(near_, 9.));
	noon += vec3(.55, .31, .10) * pow(near_, 22.) + vec3(1.1, .82, .46) * pow(near_, 240.);
	noon += vec3(1.6, 1.25, .8) * pow(abs(cos(turn * 4. + .4)), 46.) * exp(-off * 17.) * day;
	noon += vec3(9., 7.4, 5.2) * smoothstep(.022, .014, off) * day;
	c = mix(c, noon, day);
	if (h < 0.) c = mix(vec3(.12, .052, .030), vec3(.015, .012, .016), smoothstep(0., -.12, h));
	if (h < 0.) c = mix(c, glow_low * .8, day);
	if (AT_CUBEMAP_PASS) {
		// Only for what shines: lamps overhead, a white ring of headlamps and a cold light from straight above.
		c *= .8;
		float lamps = smoothstep(.30, .12, abs(fract(a / 6.2832 * 8.) - .5)) * smoothstep(.10, .03, abs(h - .52));
		c += vec3(9., 4.4, 1.5) * lamps;
		c += vec3(5.5, 5.3, 5.) * smoothstep(.035, .012, abs(h - .055)) * smoothstep(.36, .20, abs(fract(a / 6.2832 * 12.) - .5));
		c += vec3(5., 5.6, 6.6) * smoothstep(.955, .985, h);
		c += vec3(1.6, .35, 1.5) * smoothstep(.05, .0, abs(h - .27)) * smoothstep(.4, .2, abs(fract(a / 6.2832 * 3. + .2) - .5));
	}
	COLOR = c;
}
"""

const GROUND := """shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
%s
%s
uniform sampler2D cloud : repeat_enable, filter_linear_mipmap;    // Soft noise,
uniform sampler2D grit : repeat_enable, filter_linear_mipmap;     // and small stones.
uniform sampler2D rubber : filter_linear, repeat_disable;         // What the tires left.
uniform sampler2D mirror0 : filter_linear, repeat_disable;
uniform sampler2D mirror1 : filter_linear, repeat_disable;
uniform sampler2D mirror2 : filter_linear, repeat_disable;
uniform sampler2D mirror3 : filter_linear, repeat_disable;
uniform float glass = 1.;       // Whether there are mirror images.
uniform vec4 car;               // Where it is, and how high the searchlight is turned up.
uniform vec4 nose;              // Which way it points, how hard its lamps burn and how much its neon.
uniform vec4 ring[12];          // Every car in the ring: where, which way, and its lamps.
uniform float reach;            // How much ground the rubber covers, from the middle.
uniform float pops;
uniform float t;
uniform float marked = 1.;   // Whether it is a painted crossing.
uniform float edge = 100000.; // Where the flat ground ends: on a hill, at the lookout.
varying vec3 at;
varying flat int window;
float lane(float d, float w) { float f = fwidth(d) + .001; return smoothstep(w + f, w - f, abs(d)); }
float slab(vec2 a, vec2 half_, float r) { vec2 d = abs(a) - half_ + r; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r; }
void vertex() { at = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz; window = window_of(CAMERA_POSITION_WORLD); }
vec3 mirror(vec2 uv) {
	uv = vec2(uv.x, 1. - uv.y);
	if (window == 0) return texture(mirror0, uv).rgb;
	if (window == 1) return texture(mirror1, uv).rgb;
	if (window == 2) return texture(mirror2, uv).rgb;
	return texture(mirror3, uv).rgb;
}
void fragment() {
	vec2 p = at.xz;
	if (length(p) > edge) discard;
	vec3 view = CAMERA_POSITION_WORLD - at;
	float far = length(view); view /= far;
	vec3 tone = tones[window].rgb;
	float soft = texture(cloud, p * .021).r;
	float mid = texture(cloud, p * .093 + .3).r;
	float stone = texture(grit, p * .55).r;
	float fine = texture(grit, p * 1.9 + .37).r;
	float close = smoothstep(38., 6., far);
	// Asphalt, patched and cracked, with light pebbles in it.
	vec3 c = vec3(.026, .026, .031) * (.62 + .75 * mid) * mix(1., .55 + .9 * stone, close);
	c += vec3(.055) * smoothstep(.74, .92, fine) * close;
	float patch_ = step(slab(p - vec2(-4.6, 5.2), vec2(2.4, 1.1), .1), 0.) + step(slab(p - vec2(5.4, -2.6), vec2(.8, 3.8), .1), 0.);
	c *= 1. - .35 * min(patch_, 1.);
	float crack = abs(texture(cloud, p * .047 + .11 * texture(cloud, p * .3).r).r - .5);
	c *= mix(.60, 1., smoothstep(.0, .006 + .0012 * far, crack));
	// Paint: ladders for those on foot, stop lines, double yellow and cat's eyes.
	vec2 q = abs(p.x) > abs(p.y) ? p.yx : p;     // Each arm of the crossing is the same.
	float out_ = abs(q.y);
	float ladder = step(9.6, out_) * step(out_, 12.1) * step(abs(q.x), 10.2) * lane(fract(q.x / 1.25) - .5, .26);
	float stop = lane(out_ - 13.1, .20) * step(abs(q.x), 10.2) * step(q.x * sign(q.y) * (abs(p.x) > abs(p.y) ? -1. : 1.), 0.);
	float dashes = lane(abs(q.x) - 5.2, .065) * step(13.4, out_) * step(fract(out_ / 7.), .42);
	float worn = smoothstep(.30, .62, mid * .55 + stone * .45);
	c = mix(c, vec3(.50, .49, .46), clamp(ladder + stop + dashes, 0., 1.) * worn * .85 * marked);
	c = mix(c, vec3(.55, .33, .03), clamp(lane(abs(q.x) - .16, .055) * step(13.4, out_), 0., 1.) * worn * marked);
	// Paving stones, where there is no paint.
	vec2 slabs = p / vec2(1.2, .8) + vec2(.5 * floor(p.y / .8), 0.);
	c *= 1. + (1. - marked) * (.9 + .7 * texture(cloud, floor(slabs) * .137).r - 1.) - (1. - marked) * .35 * max(lane(fract(slabs.x) - .5, .02), lane(fract(slabs.y) - .5, .03));
	vec2 lid = p - vec2(3.4, 4.3);
	float iron = smoothstep(.43, .41, length(lid));
	c = mix(c, vec3(.032) * (.6 + .8 * step(.5, fract(lid.x * 9.)) * step(.5, fract(lid.y * 9.))), iron);
	// Rubber, laid down in circles.
	vec2 r_uv = p / (2. * reach) + .5;
	float burnt = texture(rubber, r_uv).r * step(max(abs(p.x), abs(p.y)), reach);
	burnt *= .72 + .4 * stone;
	c = mix(c, vec3(.0075, .0072, .008), clamp(burnt * 1.05, 0., .96));
	// Pavement.
	float walk = step(CURB_, abs(p.x)) * step(CURB_, abs(p.y)) * marked;
	float joints = max(lane(fract(p.x / 1.5) - .5, .012), lane(fract(p.y / 1.5) - .5, .012));
	c = mix(c, vec3(.105, .098, .092) * (.7 + .5 * mid) * (1. - .5 * joints), walk);
	// Water lies in the low places.
	float puddle = smoothstep(.50, .60, soft + .10 * (mid - .5) - .13 * day) * (1. - walk * .8);
	if (shady > 1. && length(p) > 20.5) {
		// The brick pavements of Market Street, laid in a herringbone.
		vec2 b = p / .22;
		float flip = step(.5, fract((floor(b.x) + floor(b.y)) * .25));
		vec2 f = flip > .5 ? vec2(fract(b.x), fract(b.y * 2.)) : vec2(fract(b.x * 2.), fract(b.y));
		float seam = max(step(.90, f.x), step(.90, f.y)) * smoothstep(26., 10., far);
		vec3 brick = vec3(.235, .100, .068) * (.72 + .5 * fract(sin(dot(floor(b), vec2(12.99, 78.23))) * 437.5) * smoothstep(60., 20., far) + .35 * mid);
		c = mix(c, mix(brick, vec3(.17, .15, .13), seam * .7), smoothstep(20.5, 20.9, length(p)));
		puddle = 0.;
	}
	float wet = clamp(.42 + .58 * puddle - .30 * burnt, 0., 1.) * mix(1., .35, day);
	c *= mix(1., .50, puddle);

	// Light. Lamps in the street,
	vec3 light = vec3(.030, .024, .045);
	for (int k = 0; k < 4; k++) {
		vec2 at_ = vec2(k == 0 || k == 3 ? -1. : 1., k < 2 ? -1. : 1.) * 11.2;
		vec2 to = p - at_;
		light += vec3(1., .47, .13) * 1.15 / (1. + dot(to, to) * .055);
	}
	vec2 down = vec2(max(abs(p.x), abs(p.y)), min(abs(p.x), abs(p.y)));
	light += vec3(1., .47, .13) * 1.5 * step(20., down.x) * exp(-pow((fract((down.x - 13.6) / 26.) - .5) * 5., 2.)) * exp(-pow((down.y - 9.) * .2, 2.));
	// the searchlight,
	float spot = length(p - car.xz - .25 * vec2(sin(t * 1.3), cos(t * 1.7)));
	light += vec3(.80, .90, 1.) * car.w * (1.35 * smoothstep(5.0, 4.1, spot) * (.75 + .25 * smoothstep(1., 4., spot)) + .28 * exp(-spot * .22));
	// every headlamp in the ring,
	for (int k = 0; k < 12; k++) {
		vec2 way = vec2(cos(ring[k].z), sin(ring[k].z));
		vec2 to = p - ring[k].xy;
		float along = dot(to, way);
		float across = abs(dot(to, vec2(-way.y, way.x)));
		float beam = smoothstep(.55 + along * .34, .25 + along * .10, abs(across - .55)) * smoothstep(1.6, 3.6, along) * exp(-along * .085);
		light += vec3(1., .90, .72) * beam * ring[k].w * 2.0;
	}
	// its own, and the shade under it.
	vec2 way = nose.xy;
	vec2 to = p - car.xz;
	vec2 its = vec2(dot(to, vec2(-way.y, way.x)), dot(to, way));   // Across and along.
	float beam = smoothstep(.75 + its.y * .30, .35 + its.y * .12, abs(abs(its.x) - .55)) * smoothstep(2.1, 3.6, its.y) * exp(-(its.y - 2.) * .13);
	light += vec3(.82, .91, 1.) * beam * nose.z * 3.2;
	float hull = slab(its, vec2(.88, 2.25), .5);
	light *= mix(.10, 1., smoothstep(-.5, .30, hull));
	light *= mix(.45, 1., smoothstep(-.6, .5, slab(its + vec2(.35, .25), vec2(.95, 2.3), .5)));
	vec3 seen = c * mix(light, sunlight(at, vec3(0., 1., 0.)) * 1.7 * mix(.35, 1., smoothstep(-.5, .30, hull)), day);
	// Neon under the sills, and it is not shy.
	float neon = nose.w * (exp(-max(hull, 0.) * 1.65) * .95 + 1.5 * exp(-abs(hull + .05) * 9.));
	seen += (tone * .92 + .08) * neon * (.20 + .75 * stone * close + .30 * (1. - close)) * mix(1., .35, burnt) * .62;
	seen += vec3(1., .42, .10) * pops * exp(-length(its + vec2(0., 2.7)) * 1.1) * .7;

	// What the water shows: the picture upside down, shaken by the stones and drawn out towards the eye.
	vec2 bump = (vec2(texture(cloud, p * .55 + t * .004).r, texture(cloud, p * .55 + .5 - t * .004).r) - .5) * mix(.055, .010, puddle);
	bump += (vec2(fine, stone) - .5) * mix(.030, .002, puddle) * close;
	float grazing = pow(1. - clamp(view.y, 0., 1.), 4.);
	float shiny = mix(.05, 1., grazing) * wet;
	shiny = mix(shiny, .16 + .84 * grazing, puddle) * mix(1., .45, burnt);
	vec3 up = haze(vec3(0.), 400., vec3(-view.x, view.y, -view.z)) * 1.1;
	if (glass > .5) {
		up = vec3(0.);
		float draw = mix(.085, .006, puddle) * (.4 + .6 * smoothstep(2., 14., far));
		float dither = fract(sin(dot(FRAGCOORD.xy, vec2(12.9898, 78.233))) * 43758.5453);
		for (int k = 0; k < 6; k++) {
			float s = (float(k) + dither) / 6.;
			up += mirror(clamp(SCREEN_UV + bump * vec2(.6, 1.) + vec2(0., (s - .25) * draw), vec2(.002), vec2(.998)));
		}
		up /= 6.;
	}
	seen = mix(seen, up, clamp(shiny * .78, 0., 1.));
	// Lamps on wet stone.
	for (int k = 0; k < 4; k++) {
		vec3 bulb = vec3(k == 0 || k == 3 ? -1. : 1., 0., k < 2 ? -1. : 1.) * 11.2 + vec3(0., 8.6, 0.);
		vec3 n = normalize(vec3(bump.x * 1.6, 1., bump.y * 1.6));
		seen += (1. - day) * vec3(1., .50, .16) * pow(clamp(dot(reflect(-view, n), normalize(bulb - at)), 0., 1.), mix(60., 260., puddle)) * wet * .35;
	}
	ALBEDO = haze(seen, far, -view);
}
"""

const CITY := """shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
uniform float t;
uniform float beat;
uniform float heat;
%s
varying vec3 at;
varying vec3 out_n;
varying flat float made;
varying flat float also;
varying flat vec3 dye;
float h1(vec2 a) { a = fract(a * vec2(123.34, 456.21)); a += dot(a, a + 45.32); return fract(a.x * a.y); }
void vertex() {
	at = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz;
	out_n = NORMAL;
	made = floor(UV2.x + .5); also = UV2.y; dye = COLOR.rgb;
}
void fragment() {
	int kind = int(made);
	vec3 view = CAMERA_POSITION_WORLD - at;
	float far = length(view); view /= far;
	vec3 n = normalize(out_n);
	vec3 c;
	float street = exp(-max(at.y, 0.) * .13) * smoothstep(120., 14., min(abs(at.x), abs(at.z)));
	vec3 lit = vec3(.022, .017, .032) + vec3(1., .47, .15) * (.30 * street * (.55 + .45 * max(0., dot(n, normalize(-vec3(at.x, 0., at.z))))) + .03 * max(n.y, 0.) + .018);
	if (kind == 2) c = dye * also * (1.);
	else if (kind == 5) {
		// A landmark under floodlights: brightest at the foot, and one side more than the other.
		float side = .50 + .50 * max(0., dot(n, normalize(vec3(.45, .25, .85))));
		c = dye * also * side * (.80 + .30 * exp(-max(at.y, 0.) * .03)) + vec3(.012, .008, .02);
	}
	else if (kind == 6) {
		// A hoarding: bands and blocks of color that change on the beat.
		float u = abs(n.x) > .5 ? at.z : at.x;
		vec2 q = vec2(u * .35, at.y * .55);
		float step_ = floor(beat * .5);
		float dice = h1(floor(q) + step_ * 7.3 + floor(dye.rg * 91.));
		vec3 other = .5 + .5 * cos(6.2832 * (dice + vec3(0., .33, .67)));
		c = mix(dye, other, step(.72, dice)) * also * (.55 + .45 * step(.3, fract(q.y + dice))) * (.85 + .3 * heat);
	}
	else if (kind == 1 || kind == 4) {
		// Rows of windows. A few are never dark at this hour.
		float u = abs(n.x) > .5 ? at.z : at.x;
		vec2 size = kind == 4 ? vec2(2.1, 9.) : mix(vec2(2.4, 3.3), vec2(1.7, 3.6), step(.5, fract(also * 7.)));
		vec2 q = kind == 4 ? vec2((VERTEX.z + VERTEX.x) * 0. + (INV_VIEW_MATRIX * vec4(VERTEX, 1.)).z / 2.1, .5) : vec2(u, at.y) / size;
		vec2 cell = floor(q); vec2 f = abs(fract(q) - .5);
		vec2 w = fwidth(q);
		float pane = smoothstep(.36 + w.x * .5, .36 - w.x * .5, f.x) * smoothstep(.31 + w.y * .5, .31 - w.y * .5, f.y);
		pane = mix(pane, .42, clamp(max(w.x, w.y) * 1.4 - .4, 0., 1.));
		float dice = h1(cell + floor(also * 331.));
		float on = step(1. - (.10 + .30 * fract(also * 13.)), dice);
		on = mix(on, .22, clamp(max(w.x, w.y) * 1.2 - .5, 0., 1.));
		vec3 lamp = mix(vec3(1., .66, .30), vec3(.72, .86, 1.), step(.72, fract(dice * 37.)));
		c = dye * lit * (1. - .55 * pane);
		c += lamp * on * pane * (.35 + .75 * fract(dice * 91.)) * step(abs(n.y), .5) * step(1.5, at.y);
		if (at.y < 4.2 && far < 150. && abs(n.y) < .5) {
			// Shop fronts: shutters, and here and there a light left on.
			float shop = floor(u / 6.);
			float open = step(.62, h1(vec2(shop, floor(also * 97.))));
			vec2 g = vec2(fract(u / 6.), at.y);
			float front = step(.06, g.x) * step(g.x, .94) * step(.25, g.y) * step(g.y, 3.1);
			float shut = .6 + .4 * step(.35, fract(at.y * 5.));
			vec3 inside = mix(vec3(1., .74, .40), vec3(.62, 1., .84), h1(vec2(shop, 3.))) * (.55 + .5 * step(.5, fract(u * 1.4)) * step(1.2, g.y));
			c = mix(c, mix(dye * lit * shut * .8, inside * .50, open), front);
			vec3 neon = .5 + .5 * cos(6.2832 * (h1(vec2(shop, 9.)) + vec3(0., .33, .67)));
			c += neon * smoothstep(.06, .02, abs(g.y - 3.42)) * step(.06, g.x) * step(g.x, .94) * open * 1.7;
		}
	}
	else if (kind == 3) c = dye * (lit * 1.3 + vec3(.05) * n.y);
	else c = dye * lit;
	if (day > .5) {
		// Tarmac, kerbs and lamp posts are bluish at night. In the sun they are plain grey.
		float grey = dot(dye, vec3(.3, .6, .1));
		c = mix(dye, vec3(grey) * vec3(1.03, 1., .95), kind == 5 && dye.b > dye.r ? 1. : 0.) * sunlight(at, n) * (kind == 5 ? .62 : 1.);
		if (kind == 1 || kind == 4) c *= .8;
	}
	ALBEDO = haze(c, far * (kind == 2 ? .55 : kind >= 5 ? .30 : 1.), -view);
}
"""

static func noise(kind: int, thick: float, seed_: int, octaves: int) -> ImageTexture:
	var it := FastNoiseLite.new()
	it.noise_type = kind
	it.frequency = thick
	it.seed = seed_
	it.fractal_octaves = octaves
	if kind == FastNoiseLite.TYPE_CELLULAR:
		it.cellular_return_type = FastNoiseLite.RETURN_DISTANCE
	var picture := it.get_seamless_image(512, 512)
	picture.generate_mipmaps()
	return ImageTexture.create_from_image(picture)

static func sky() -> Sky:
	var it := Sky.new()
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = SKY
	it.sky_material = look
	it.radiance_size = Sky.RADIANCE_SIZE_256
	it.process_mode = Sky.PROCESS_MODE_QUALITY
	return it

static func ground() -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = (GROUND % [Kitten.WINDOWS, HAZE]).replace("CURB_", str(CURB))
	it.set_shader_parameter("cloud", noise(FastNoiseLite.TYPE_SIMPLEX_SMOOTH, 0.011, 7, 5))
	it.set_shader_parameter("grit", noise(FastNoiseLite.TYPE_CELLULAR, 0.13, 3, 1))
	return it

static func city_look() -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = CITY % HAZE
	return it

# What stands around

static func _house(s: Solids, mid: Vector3, half: Vector3, dye: Color, seed_: float, kind := WINDOWS) -> void:
	s.made_of = kind
	s.paint = dye
	s.also = seed_
	var a := mid - half
	var b := mid + half
	s.plate(Vector3(a.x, a.y, b.z), Vector3(b.x, a.y, b.z), Vector3(b.x, b.y, b.z), Vector3(a.x, b.y, b.z))
	s.plate(Vector3(b.x, a.y, a.z), Vector3(a.x, a.y, a.z), Vector3(a.x, b.y, a.z), Vector3(b.x, b.y, a.z))
	s.plate(Vector3(b.x, a.y, b.z), Vector3(b.x, a.y, a.z), Vector3(b.x, b.y, a.z), Vector3(b.x, b.y, b.z))
	s.plate(Vector3(a.x, a.y, a.z), Vector3(a.x, a.y, b.z), Vector3(a.x, b.y, b.z), Vector3(a.x, b.y, a.z))
	s.plate(Vector3(a.x, b.y, b.z), Vector3(b.x, b.y, b.z), Vector3(b.x, b.y, a.z), Vector3(a.x, b.y, a.z))

static func _bar(s: Solids, a: Vector3, b: Vector3, thick: float) -> void:
	s.pipe(PackedVector3Array([a, b]), thick, 4)

static func _lamp(s: Solids, at: Vector3, size: float, color: Color, power: float) -> void:
	s.made_of = LAMP
	s.paint = color
	s.also = power
	s.block(at, Vector3.ONE * size, 2, Basis.IDENTITY, 3)

static func city() -> ArrayMesh:
	var s := Solids.new()
	var dice := RandomNumberGenerator.new()
	dice.seed = 510
	for gx in range(-13, 14):
		for gz in range(-13, 14):
			var x := gx * 13.0 + signf(gx) * 11.5
			var z := gz * 13.0 + signf(gz) * 11.5
			if gx == 0 or gz == 0 or absi(gx) % 6 == 5 or absi(gz) % 6 == 5 or absf(x - RAIL) < 9 or dice.randf() < 0.12 or (absf(x + 27) < 14 and z < -30 and z > -120):
				continue
			var town := exp(-(pow(x + 45, 2) + pow(z + 150, 2)) / 5200.0)   # Downtown.
			var near := maxf(absf(x), absf(z)) < 40
			var tall := dice.randf_range(4.5, 9.0) if near else dice.randf_range(5, 15) + town * dice.randf_range(20, 78)
			if x < -60 and z > -70:
				tall = dice.randf_range(3, 7)   # Low sheds on the way to the port.
			var dye: Color = [Color(0.52, 0.42, 0.36), Color(0.42, 0.42, 0.46), Color(0.60, 0.54, 0.44), Color(0.46, 0.28, 0.24), Color(0.34, 0.38, 0.42)][dice.randi() % 5]
			var half := Vector3(dice.randf_range(5.0, 6.4), tall / 2, dice.randf_range(5.0, 6.4))
			_house(s, Vector3(x, tall / 2, z), half, dye, dice.randf())
			if near and dice.randf() < 0.6:   # Things on roofs.
				s.made_of = WALL
				s.block(Vector3(x + dice.randf_range(-3, 3), tall + 0.6, z + dice.randf_range(-3, 3)), Vector3(1.1, 0.7, 0.9), 14, Basis.IDENTITY, 1)
			if tall > 50:
				_lamp(s, Vector3(x, tall + 1.5, z), 0.7, Color(1, 0.08, 0.05), 2.2)
	_paper_tower(s, Vector3(-27, 0, -105))
	for k in 3:
		_crane(s, Vector3(-118 - 6 * k, 0, -34 + 30 * k), 0.9 if k == 1 else 0.12)
	_bridge(s)
	# Lamps, down every street.
	for lamp in LAMPS:
		_street_lamp(s, lamp, Vector3(-signf(lamp.x), 0, -signf(lamp.z)).normalized())
	for k in range(1, 6):
		for side in [-1.0, 1.0]:
			var far: float = 13.6 + 26.0 * k
			for at in [Vector3(13.2 * side, 0, far), Vector3(-13.2 * side, 0, -far)]:
				_street_lamp(s, at, Vector3(-signf(at.x), 0, 0))
			for at in [Vector3(far, 0, 13.2 * side), Vector3(-far, 0, -13.2 * side)]:
				if absf(at.x - RAIL) > 6:
					_street_lamp(s, at, Vector3(0, 0, -signf(at.z)))
	# The viaduct.
	s.made_of = WALL
	s.paint = Color(0.62, 0.60, 0.58)
	s.block(Vector3(RAIL, 8.1, 0), Vector3(3.3, 0.55, 190), 14, Basis.IDENTITY, 1)
	for k in range(-9, 10):
		if k != 0:
			s.block(Vector3(RAIL, 3.8, k * 20.0), Vector3(0.95, 3.9, 0.7), 8, Basis.IDENTITY, 2)
	_signals(s)
	return s.mesh()

static func _street_lamp(s: Solids, foot: Vector3, way: Vector3) -> void:
	s.made_of = STEEL
	s.paint = Color(0.42, 0.44, 0.44)
	s.pipe(PackedVector3Array([foot, foot + Vector3(0, 7.6, 0), foot + Vector3(0, 8.7, 0) + way * 0.8, foot + Vector3(0, 9.0, 0) + way * 2.6]), [0.11, 0.075, 0.055, 0.05], 6)
	s.block(foot + Vector3(0, 8.98, 0) + way * 3.0, Vector3(0.22, 0.09, 0.22) + way.abs() * 0.28, 4, Basis.IDENTITY, 3)
	s.made_of = LAMP
	s.paint = Color(1.0, 0.60, 0.22)
	s.also = 5.0
	s.block(foot + Vector3(0, 8.87, 0) + way * 3.05, Vector3(0.15, 0.06, 0.15) + way.abs() * 0.18, 3, Basis.IDENTITY, 3)

## The tower of the old newspaper, with its clock and its copper roof.
static func _paper_tower(s: Solids, foot: Vector3) -> void:
	var brick := Color(0.62, 0.42, 0.32)
	_house(s, foot + Vector3(0, 13, 0), Vector3(10, 13, 9), brick, 0.31)
	_house(s, foot + Vector3(0, 45, 0), Vector3(5.6, 20, 5.6), brick, 0.77)
	_house(s, foot + Vector3(0, 68, 0), Vector3(4.6, 4, 4.6), Color(0.74, 0.66, 0.54), 0.0, WALL)
	s.made_of = STEEL
	s.paint = Color(0.32, 0.62, 0.52)
	s.pipe(PackedVector3Array([foot + Vector3(0, 72, 0), foot + Vector3(0, 82, 0), foot + Vector3(0, 90, 0)]), [6.6, 2.2, 0.1], 4)
	for side in [Vector3.BACK, Vector3.RIGHT, Vector3.LEFT]:
		var face_ := Solids.new()
		face_.made_of = LAMP
		face_.paint = Color(1.0, 0.86, 0.62)
		face_.also = 1.6
		face_.turned(PackedVector2Array([Vector2(0.2, 0), Vector2(0.2, 2.5), Vector2(0, 2.6)]), 24)
		face_.paint = Color(0.05, 0.02, 0.02)
		for hand in [[0.9, 1.7], [-0.5, 2.1]]:
			face_.pipe(PackedVector3Array([Vector3(0.28, 0, 0), Vector3(0.28, sin(hand[0]) * hand[1], cos(hand[0]) * hand[1])]), 0.16, 4)
		s.add(face_, Transform3D(Basis(Vector3.UP, atan2(-side.z, side.x)), foot + Vector3(0, 68, 0) + side * 4.6))
	_lamp(s, foot + Vector3(0, 91, 0), 0.8, Color(1, 0.08, 0.05), 3.0)

## One of the port's great white cranes: four legs, a frame, and a boom that points at the sky or over the water.
static func _crane(s: Solids, foot: Vector3, boom: float) -> void:
	s.made_of = STEEL
	s.paint = Color(1.5, 1.45, 1.4)
	var top := 38.0
	for x in [-8.0, 8.0]:
		for z in [-7.0, 7.0]:
			_bar(s, foot + Vector3(x, 0, z), foot + Vector3(x, top, z), 0.75)
		_bar(s, foot + Vector3(x, 12, -7), foot + Vector3(x, 12, 7), 0.6)
		_bar(s, foot + Vector3(x, top, -7), foot + Vector3(x, top, 7), 0.6)
	for z in [-7.0, 7.0]:
		_bar(s, foot + Vector3(-8, 12, z), foot + Vector3(8, 12, z), 0.6)
		_bar(s, foot + Vector3(-8, 12, z), foot + Vector3(8, top, z), 0.4)
		_bar(s, foot + Vector3(22, top, z * 0.4), foot + Vector3(-9, top, z * 0.4), 0.8)
	var peak := foot + Vector3(-6, top + 20, 0)
	_bar(s, foot + Vector3(-8, top, -5), peak, 0.5)
	_bar(s, foot + Vector3(-8, top, 5), peak, 0.5)
	_bar(s, peak, foot + Vector3(20, top, 0), 0.25)
	var way := Vector3(-cos(boom * 1.35), sin(boom * 1.35), 0)
	var tip := foot + Vector3(-9, top, 0) + way * 40
	for z in [-2.6, 2.6]:
		_bar(s, foot + Vector3(-9, top, z), tip + Vector3(0, 0, z), 0.8)
	_bar(s, peak, tip, 0.25)
	s.block(foot + Vector3(9, top + 3, 0), Vector3(5, 2.4, 3), 12, Basis.IDENTITY, 1)
	_lamp(s, peak + Vector3(0, 1, 0), 0.8, Color(1, 0.08, 0.05), 3.0)
	_lamp(s, tip, 0.8, Color(1, 0.08, 0.05), 3.0)
	for x in [-6.0, 2.0, 12.0]:
		_lamp(s, foot + Vector3(x, top - 1.5, 0), 0.7, Color(1.0, 0.93, 0.8), 4.0)

## The bridge over the bay: one white tower, its cables strung with lamps, and the city on the other side.
static func _bridge(s: Solids) -> void:
	var x := -330.0
	s.made_of = STEEL
	s.paint = Color(1.1, 1.05, 1.0)
	_bar(s, Vector3(x, 0, -110), Vector3(x, 98, -110), 2.6)
	s.block(Vector3(x, 26, -40), Vector3(4, 1.4, 260), 10, Basis.IDENTITY, 1)
	for k in range(-9, 11):
		_lamp(s, Vector3(x + 4, 30, -110 + k * 26.0), 0.9, Color(1.0, 0.72, 0.38), 3.0)
	for side in [-1.0, 1.0]:
		for k in 15:
			var t := k / 14.0
			var spot := Vector3(x, 28 + 68 * pow(1 - t, 2.2), -110 + side * t * 118)
			_lamp(s, spot, 0.95, Color(1.0, 0.95, 0.86), 3.4)
			s.made_of = STEEL
			s.paint = Color(0.8, 0.78, 0.75)
			if k % 2 == 0:
				_bar(s, spot, Vector3(x, 27, spot.z), 0.22)
	var dice := RandomNumberGenerator.new()
	dice.seed = 415
	for k in 26:
		var z := 60.0 + k * 9.0
		var tall := 26 + 60 * exp(-pow((k - 12) / 6.0, 2)) * dice.randf_range(0.5, 1.2)
		_house(s, Vector3(-430, tall / 2, z), Vector3(8, tall / 2, 4.6), Color(0.4, 0.4, 0.46), dice.randf())
	s.made_of = WINDOWS   # The pyramid.
	s.paint = Color(0.9, 0.88, 0.84)
	s.also = 0.42
	s.pipe(PackedVector3Array([Vector3(-424, 0, 126), Vector3(-424, 128, 126)]), [14.0, 0.3], 4)
	_lamp(s, Vector3(-424, 129, 126), 1.2, Color(1, 0.95, 0.9), 4.0)

## Traffic lights on their arms. Nobody looks at them tonight.
static func _signals(s: Solids) -> void:
	for k in 4:
		var turn := Basis(Vector3.UP, k * PI / 2)
		var foot := turn * Vector3(12.9, 0, 11.8)
		s.made_of = STEEL
		s.paint = Color(0.35, 0.36, 0.36)
		s.pipe(PackedVector3Array([foot, foot + Vector3(0, 6.2, 0), foot + Vector3(0, 6.6, 0) + turn * Vector3(-0.6, 0, 0), foot + Vector3(0, 6.8, 0) + turn * Vector3(-7.4, 0, 0)]), 0.08, 6)
		for x in [-3.6, -7.0]:
			var at := foot + Vector3(0, 6.2, 0) + turn * Vector3(x, 0, 0)
			s.made_of = STEEL
			s.paint = Color(0.10, 0.10, 0.09)
			s.block(at, Vector3(0.17, 0.50, 0.14), 8, turn, 2)
			for n in 3:
				var on: bool = n == [0, 2, 0, 1][k]
				_lamp(s, at + Vector3(0, 0.32 - 0.32 * n, 0) + turn * Vector3(0, 0, -0.15), 0.11, [Color(1, 0.06, 0.04), Color(1, 0.62, 0.05), Color(0.1, 1, 0.55)][n], 4.0 if on else 0.05)

## Six cars of the train, their windows lit.
static func train() -> ArrayMesh:
	var s := Solids.new()
	for k in 6:
		var z := k * 21.5
		s.made_of = STEEL
		s.paint = Color(1.6, 1.65, 1.75)
		s.block(Vector3(0, 1.75, z), Vector3(1.55, 1.55, 10.4), 9, Basis.IDENTITY, 3)
		s.paint = Color(0.10, 0.45, 1.6)
		s.block(Vector3(0, 0.95, z), Vector3(1.58, 0.14, 10.3), 9, Basis.IDENTITY, 2)
		for n in 9:
			_house(s, Vector3(0, 2.15, z - 8.4 + n * 2.1), Vector3(1.60, 0.48, 0.80), Color(1.0, 0.93, 0.78), 1.35, LAMP)
	_lamp(s, Vector3(0.9, 0.9, -10.6), 0.16, Color(1, 0.95, 0.85), 7.0)
	_lamp(s, Vector3(-0.9, 0.9, -10.6), 0.16, Color(1, 0.95, 0.85), 7.0)
	return s.mesh()

## Letters that glow, as solid as the rest.
static func neon(words: String, font: Font, high: float, color: Color, power := 2.4) -> MeshInstance3D:
	var shape := TextMesh.new()
	shape.text = words
	shape.font = font
	shape.font_size = 64
	shape.pixel_size = high / 64.0
	shape.depth = high * 0.10
	shape.curve_step = 2.0
	var look := StandardMaterial3D.new()
	look.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	look.albedo_color = Color(color.r * power, color.g * power, color.b * power)
	shape.material = look
	var it := MeshInstance3D.new()
	it.mesh = shape
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return it
