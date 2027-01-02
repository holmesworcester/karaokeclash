extends RefCounted
## A kitten that sits up, in fur: the same solids several times over, each a little further out and with
## fewer hairs left. One mesh serves the driver and the whole crowd. Its shader gives each one a coat,
## moves the head, paws and tail, and hides what this kitten doesn't wear. It looks towards -z and is a unit tall.

const Solids := preload("res://themes/sideshow/solids.gd")
enum { FUR, EYE, NOSE, MOUTH, EAR, WHISKER, PHONE, SCREEN, SHADES, CHAIN, HAT }
enum { BODY, HEAD, LEFT, RIGHT, TAIL }       ## What moves together.
enum { REST = 0, CHEER = 1, FILM = 2, DRIVE = 3, CRUISE = 4 }   ## What the paws do.
const HAS_PHONE := 1
const HAS_SHADES := 2
const HAS_CHAIN := 4
const HAS_HAT := 8
const COATS := 8

static var _made := {}
static var _shader: Shader

static func mesh(shells: int, fine: int) -> ArrayMesh:
	var key := [shells, fine]
	if _made.has(key):
		return _made[key]
	var s := Solids.new()
	for k in shells:
		_fur(s, float(k) / maxi(1, shells - 1), fine)
	_things(s, fine)
	_made[key] = s.mesh()
	return _made[key]

## What one point knows: which part it moves with, how far out in the fur it is, how long the fur is here and how white.
static func _dip(s: Solids, part: int, out: float, long: float, white := 0.0) -> void:
	s.paint = Color(part / 8.0, out, long, white)

static func _fur(s: Solids, out: float, fine: int) -> void:
	s.made_of = FUR
	var less := maxi(3, fine - 3)
	_dip(s, BODY, out, 1.0)
	s.block(Vector3(0, 0.27, 0.03), Vector3(0.200, 0.285, 0.185), 2.2, Basis(Vector3.RIGHT, -0.10), fine)
	_dip(s, BODY, out, 1.0, 1.0)
	s.block(Vector3(0, 0.36, -0.085), Vector3(0.115, 0.155, 0.095), 2.1, Basis.IDENTITY, less)
	for side in [-1.0, 1.0]:
		_dip(s, BODY, out, 0.8)
		s.block(Vector3(side * 0.150, 0.125, -0.02), Vector3(0.095, 0.125, 0.150), 2.2, Basis.IDENTITY, less)
		_dip(s, BODY, out, 0.45, 1.0)
		s.block(Vector3(side * 0.155, 0.045, -0.165), Vector3(0.058, 0.045, 0.095), 2.4, Basis(Vector3.UP, -side * 0.2), less)
	_dip(s, HEAD, out, 0.75)
	s.block(Vector3(0, 0.71, -0.02), Vector3(0.250, 0.205, 0.200), 2.25, Basis.IDENTITY, fine + 1)
	for side in [-1.0, 1.0]:
		_dip(s, HEAD, out, 0.95)
		s.block(Vector3(side * 0.150, 0.645, -0.055), Vector3(0.115, 0.105, 0.115), 2.1, Basis.IDENTITY, less)   # Cheeks.
		_dip(s, HEAD, out, 0.35, 1.0)
		s.block(Vector3(side * 0.040, 0.640, -0.200), Vector3(0.056, 0.042, 0.042), 2.1, Basis.IDENTITY, less)
		var ear := Solids.new()
		ear.made_of = FUR
		ear.paint = Color(HEAD / 8.0, out, 0.40, 0)
		ear.pipe(PackedVector3Array([Vector3(0, -0.05, 0), Vector3(0, 0.03, 0), Vector3(0, 0.10, 0), Vector3(0, 0.155, 0), Vector3(0, 0.19, 0)]), [0.092, 0.088, 0.058, 0.026, 0.002], 10)
		s.add(ear, _ear(side))
	_dip(s, HEAD, out, 0.4, 1.0)
	s.block(Vector3(0, 0.597, -0.172), Vector3(0.050, 0.032, 0.045), 2.1, Basis.IDENTITY, less)
	for side in [-1.0, 1.0]:
		_dip(s, LEFT if side < 0 else RIGHT, out, 0.6)
		s.pipe(PackedVector3Array([Vector3(side * 0.150, 0.485, -0.05), Vector3(side * 0.172, 0.40, -0.065), Vector3(side * 0.185, 0.30, -0.075), Vector3(side * 0.188, 0.215, -0.085)]),
			[0.050, 0.058, 0.050, 0.044], fine)
		_dip(s, LEFT if side < 0 else RIGHT, out, 0.45, 1.0)
		s.block(Vector3(side * 0.188, 0.180, -0.090), Vector3(0.056, 0.052, 0.058), 2.2, Basis.IDENTITY, less)
	_dip(s, TAIL, out, 1.1)
	var tail := PackedVector3Array()
	var thick := []
	for k in 9:
		var t := k / 8.0
		tail.append(Vector3(0.20 * sin(t * 2.6), 0.07 + 0.50 * t * t, 0.18 + 0.24 * sin(t * PI * 0.62)))
		thick.append(lerpf(0.042, 0.030, t) if k < 8 else 0.004)
	s.pipe(tail, thick, fine)

static func _ear(side: float) -> Transform3D:
	return Transform3D(Basis(Vector3.FORWARD, side * 0.42) * Basis(Vector3.UP, -side * 0.30) * Basis.from_scale(Vector3(1, 1, 0.42)), Vector3(side * 0.145, 0.862, -0.005))

static func _things(s: Solids, fine: int) -> void:
	for side in [-1.0, 1.0]:
		_dip(s, HEAD, 0, 0)
		s.made_of = EYE
		s.also = side
		s.block(Vector3(side * 0.098, 0.716, -0.166), Vector3(0.066, 0.070, 0.060), 2.0, Basis.IDENTITY, fine)
		s.also = 0
		s.made_of = EAR
		var ear := Solids.new()
		ear.made_of = EAR
		ear.paint = s.paint
		ear.pipe(PackedVector3Array([Vector3(0, -0.03, -0.062), Vector3(0, 0.03, -0.062), Vector3(0, 0.09, -0.042), Vector3(0, 0.15, -0.018)]), [0.058, 0.058, 0.036, 0.002], 8)
		s.add(ear, _ear(side))
		s.made_of = WHISKER
		for k in 3:
			var from := Vector3(side * 0.075, 0.645 - 0.012 * k, -0.215)
			var to := from + Vector3(side * 0.20, 0.035 - 0.040 * k, 0.045)
			s.plate(from, from + Vector3(0, 0.0035, 0), to, to)
			s.plate(from + Vector3(0, 0.0035, 0), from, to, to)
	s.made_of = NOSE
	s.block(Vector3(0, 0.668, -0.243), Vector3(0.021, 0.014, 0.013), 2.4, Basis.IDENTITY, 4)
	s.made_of = MOUTH
	s.block(Vector3(0, 0.606, -0.196), Vector3(0.036, 0.034, 0.030), 2.0, Basis.IDENTITY, 5)
	# In the right paw: the screen is on the side of its face when the paw is up, the lamp on the other.
	_dip(s, RIGHT, 0, 0)
	s.made_of = PHONE
	s.block(Vector3(0.188, 0.065, -0.095), Vector3(0.058, 0.108, 0.009), 9, Basis.IDENTITY, 2)
	s.made_of = SCREEN
	s.also = 0
	s.plate(Vector3(0.138, 0.165, -0.107), Vector3(0.138, -0.035, -0.107), Vector3(0.238, -0.035, -0.107), Vector3(0.238, 0.165, -0.107))
	s.plate(Vector3(0.238, 0.165, -0.107), Vector3(0.238, -0.035, -0.107), Vector3(0.138, -0.035, -0.107), Vector3(0.138, 0.165, -0.107))
	s.also = 1
	s.block(Vector3(0.158, -0.015, -0.084), Vector3(0.013, 0.013, 0.004), 2, Basis.IDENTITY, 3)
	s.also = 0
	_dip(s, HEAD, 0, 0)
	s.made_of = SHADES
	for side in [-1.0, 1.0]:
		s.block(Vector3(side * 0.106, 0.722, -0.232), Vector3(0.096, 0.064, 0.016), 5, Basis(Vector3.UP, -side * 0.22), 5)
		s.pipe(PackedVector3Array([Vector3(side * 0.195, 0.735, -0.212), Vector3(side * 0.268, 0.735, -0.02)]), 0.010, 5)
	s.pipe(PackedVector3Array([Vector3(-0.03, 0.742, -0.250), Vector3(0.03, 0.742, -0.250)]), 0.012, 5)
	s.made_of = HAT   # A beanie, low on the head, with a fold.
	s.block(Vector3(0, 0.850, 0.0), Vector3(0.232, 0.150, 0.200), 2.3, Basis(Vector3.RIGHT, 0.12), 7)
	s.also = 1
	s.block(Vector3(0, 0.832, -0.010), Vector3(0.256, 0.040, 0.222), 2.6, Basis(Vector3.RIGHT, 0.12), 7)
	s.also = 0
	_dip(s, BODY, 0, 0)
	s.made_of = CHAIN
	var links := PackedVector3Array()
	for k in 25:
		var a := TAU * k / 24
		links.append(Vector3(sin(a) * 0.165, 0.475 - 0.10 * (0.5 + 0.5 * cos(a)), -0.02 - cos(a) * 0.175))
	s.pipe(links, 0.013, 5)
	var medal := Solids.new()
	medal.made_of = CHAIN
	medal.paint = s.paint
	medal.turned(PackedVector2Array([Vector2(0.012, 0), Vector2(0.012, 0.036), Vector2(-0.012, 0.036)]), 14)
	s.add(medal, Transform3D(Basis(Vector3.UP, PI / 2), Vector3(0, 0.345, -0.215)))

## What every shader here knows: whose window this is, seen from where the eye stands.
const WINDOWS := """
uniform vec4 eyes[4];     // Where the camera of each window is, and whether there is one.
uniform vec4 tones[4];    // The color of its mic, and how much it sings.
int window_of(vec3 eye) {
	int best = 0; float near = 1e9;
	for (int k = 0; k < 4; k++) { float d = distance(eye.xz, eyes[k].xz) + (eyes[k].w > .5 ? 0. : 1e6); if (d < near) { near = d; best = k; } }
	return best;
}
"""

## The night's light, for whatever is not made of metal: the lamps in the street, a searchlight on the pit, the
## headlamps behind the crowd and what glows under the car.
const NIGHT := """
uniform vec4 car;         // Where it is, and how high the searchlight is turned up.
uniform float lamps = 1.; // The headlamps all round.
uniform float pops = 0.;  // A flash of fire.
vec3 night(vec3 at, vec3 n, vec3 view, vec3 tone, float soft) {
	vec3 c = mix(vec3(.026, .018, .028), vec3(.026, .030, .070), n.y * .5 + .5);
	c += vec3(1., .50, .17) * .17 * (.35 + .65 * max(0., n.y * .8 + .2 + .25 * n.x));
	float far = length(at.xz);
	vec2 away = at.xz / max(far, .01);
	// White from above on the middle of the pit, and thrown back up from the ground and the smoke.
	float pool = exp(-pow(length(at.xz - car.xz) / 4.6, 2.)) * car.w;
	c += vec3(.86, .93, 1.) * pool * (.78 * clamp(n.y * .75 + .25 * dot(n.xz, -away) + .22, 0., 1.) + .09);
	vec3 to = vec3(car.x, 1.0, car.z) - at;
	float near = length(to); to /= max(near, .01);
	c += vec3(1., .92, .84) * car.w * .62 * clamp(dot(n, to) * .8 + .2, 0., 1.) / (1. + near * near * .022) * step(2.2, near);
	c += tone * (1.1 * clamp(dot(n, normalize(to - vec3(0., .55, 0.))) * .6 + .4, 0., 1.) / (1. + near * near * .06));
	c += vec3(1., .45, .10) * pops * 2.2 * clamp(dot(n, to) * .5 + .5, 0., 1.) / (1. + near * near * .05);
	// Headlamps from behind make a bright edge.
	float edge = pow(1. - clamp(dot(n, view), 0., 1.), 2.2);
	float ring = clamp(dot(n.xz, away) * .6 + .5, 0., 1.) * smoothstep(1., 9., far);
	float beams = .55 + .45 * sin(atan(at.z, at.x) * 13.);
	c += vec3(1., .93, .80) * lamps * edge * (ring * 1.2 * beams + .22) * (1. + soft);
	return c;
}
"""

const CODE := """shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
uniform float beat;
uniform float t;
uniform float heat;        // How loud the room is, 0 to 1,
uniform float voice;       // and the singer right now.
uniform float hop = 0.;    // The crowd jumps. Who sits in the car does not.
uniform vec2 swing = vec2(0.);  // Which way the car throws them, in its own terms.
uniform float wind = 0.;
uniform float cheer = 0.;
uniform bool plain = false;   // Far away or in a puddle: no hairs.
varying vec3 rest;
varying vec3 rest_n;
varying vec3 at;
varying vec3 out_n;
varying flat vec4 who;
varying flat float made;
varying flat float also;
varying float deep;
varying float white;
varying flat float part_;
varying flat vec3 tone;
varying flat float awake;
float h1(vec2 a) { a = fract(a * vec2(123.34, 456.21)); a += dot(a, a + 45.32); return fract(a.x * a.y); }
float h3(vec3 a) { a = fract(a * vec3(.1031, .1030, .0973)); a += dot(a, a.yxz + 33.33); return fract((a.x + a.y) * a.z); }
void turn(inout vec3 a, inout vec3 n, vec3 pivot, mat3 by) { a = by * (a - pivot) + pivot; n = by * n; }
mat3 about_x(float a) { float s = sin(a); float c = cos(a); return mat3(vec3(1., 0., 0.), vec3(0., c, s), vec3(0., -s, c)); }
mat3 about_y(float a) { float s = sin(a); float c = cos(a); return mat3(vec3(c, 0., -s), vec3(0., 1., 0.), vec3(s, 0., c)); }
mat3 about_z(float a) { float s = sin(a); float c = cos(a); return mat3(vec3(c, s, 0.), vec3(-s, c, 0.), vec3(0., 0., 1.)); }
bool has(float bits, float one) { return mod(floor(bits / one + .001), 2.) > .5; }
void vertex() {
	who = INSTANCE_CUSTOM;
	float seed = who.y;
	made = floor(UV2.x + .5);
	also = UV2.y;
	deep = COLOR.g;
	white = COLOR.a;
	int part = int(COLOR.r * 8. + .5);
	part_ = float(part);
	rest = VERTEX;
	rest_n = NORMAL;
	vec3 a = VERTEX;
	vec3 n = NORMAL;
	if (made == 6. || made == 7.) { if (!has(who.z, 1.)) a = vec3(0.); }
	if (made == 8. && !has(who.z, 2.)) a = vec3(0.);
	if (made == 9. && !has(who.z, 4.)) a = vec3(0.);
	if (made == 10. && !has(who.z, 8.)) a = vec3(0.);
	// Hairs stand off the skin and hang a little.
	float hairs = COLOR.b;
	if (part == 1) hairs *= mix(.10, 1., smoothstep(.055, .12, length((vec2(abs(a.x), a.y) - vec2(.098, .716)) * vec2(.9, 1.))) + step(-.06, a.z));   // Not over the eyes.
	if (made == 0.) a += (n + vec3(0., -.45 * deep, 0.)) * deep * min(hairs, COLOR.b) * .046;
	float sing = clamp(voice * (hop > 0. ? .6 + .6 * fract(seed * 7.) : 1.) + cheer * .7, 0., 1.);
	if (made == 3.) { a = mix(vec3(0., .622, -.18), a, vec3(.7 + .3 * sing, .05 + .95 * sing, 1.)); }
	if (made == 0. && part == 1 && white > .5 && VERTEX.y < .632 && abs(VERTEX.x) < .06) a.y -= .030 * sing;
	// The head: it nods on the beat and turns to the car.
	float when = beat + .10 * (seed - .5);
	float f = fract(when);
	float nod = exp(-f * 5.) * (.10 + .16 * heat);
	mat3 home = mat3(MODEL_MATRIX);
	vec3 there = MODEL_MATRIX[3].xyz;
	vec3 to = (transpose(home) * (vec3(car.x, .8, car.z) - there)) / dot(home[0], home[0]);
	float look = hop > 0. ? clamp(atan(-to.x, -to.z), -1.1, 1.1) : .5 * sin(t * .9 + seed * 20.);
	if (part == 1) {
		vec3 neck = vec3(0., .53, 0.);
		turn(a, n, neck, about_x(-nod + .10 * sing) * about_y(look) * about_z(.10 * sin(when * 3.1416 + seed * 6.) + swing.x * .35));
	}
	// The paws.
	float side = part == 2 ? -1. : 1.;
	if (part == 2 || part == 3) {
		vec3 shoulder = vec3(side * .150, .470, -.045);
		float lift = .25;
		float out_ = .12;
		float reach = 1.;
		if (who.w == 1.) {
			float up = smoothstep(.15, .55, heat + .35 * cheer + .15 * (fract(seed * 13.) - .5));
			lift = mix(.35, 2.85 + .25 * sin(when * 6.2832 + side + seed * 9.), up);
			out_ = mix(.10, .72 + .26 * sin(when * 3.1416 + seed * 12.), up);
			reach = mix(1., 1.42, up);
		} else if (who.w == 2.) {
			lift = part == 3 ? 2.62 + .05 * sin(t * 1.7 + seed * 30.) : .5 + 1.9 * heat * step(.5, fract(seed * 5.));
			out_ = part == 3 ? .30 : .60;
			reach = part == 3 ? 1.35 : 1.2;
		} else if (who.w == 3.) {
			lift = 1.32 + side * swing.y * .35;
			out_ = -.16 + side * swing.y * .2;
		} else if (who.w == 4.) {
			lift = part == 3 ? .45 : 2.6 + .25 * sin(when * 6.2832);
			out_ = part == 3 ? .5 : .35;
		}
		a = shoulder + (a - shoulder) * vec3(1., reach, 1.);
		turn(a, n, shoulder, about_z(side * out_ * cos(lift)) * about_x(lift));
	}
	if (part == 4) turn(a, n, vec3(0., .07, .18), about_y(.55 * sin(t * 2.1 + seed * 40.) * (.4 + a.y)) * about_x(.2 * sin(t * 1.3 + seed * 11.)));
	// The jump, with a crouch before it.
	float mine = hop * (.45 + .55 * fract(seed * 17.)) * step(.22, fract(seed * 29.) + heat);
	float air = 4. * f * (1. - f);
	float press = hop > 0. ? .10 * mine * (1. - smoothstep(0., .25, min(f, 1. - f))) : .05 * exp(-f * 6.) * heat;
	a.y *= 1. - press;
	a.xz *= 1. + press * .6;
	a.y += air * air * mine * .42;
	float high = max(a.y, 0.);
	a.x += swing.x * high * high * .34;
	a.z += wind * high * high * .05;
	if (made == 0.) a.xz += deep * COLOR.b * .012 * wind * vec2(sin(t * 23. + rest.y * 30.), 1.);
	VERTEX = a;
	NORMAL = n;
	at = (MODEL_MATRIX * vec4(a, 1.)).xyz;
	out_n = normalize(home * n);
	int w = window_of(CAMERA_POSITION_WORLD);
	tone = tones[w].rgb;
	awake = tones[w].a;
}
float stripes(float a, float wide) { return smoothstep(wide, wide + .25, sin(a)); }
// The coat: what color a hair has, from where it grows.
vec3 coat(int kind, vec3 p, float part, float w, float seed) {
	float wob = sin(p.y * 31. + seed * 40.) * .4 + sin(p.x * 23. + p.z * 17. + seed * 70.) * .5;
	float bars = part == 1. ? max(stripes(abs(p.x) * 62. + wob, .25) * smoothstep(.76, .84, p.y), stripes(p.y * 60. + abs(p.x) * 40., .3) * smoothstep(.15, .20, abs(p.x)) * step(p.y, .74))
		: part == 4. ? stripes(p.y * 52., .0) : stripes(p.y * 44. + abs(p.x) * 13. + wob, .15);
	vec3 pale = vec3(.93, .89, .83);
	if (kind == 0) return mix(mix(vec3(.40, .38, .36), vec3(.115, .105, .10), bars * .85), pale, w);       // Gray tabby.
	if (kind == 1) return mix(mix(vec3(.86, .43, .13), vec3(.58, .20, .04), bars * .8), vec3(1., .86, .68), w);   // Ginger.
	if (kind == 2) return mix(vec3(.030, .028, .034), pale, w);                                           // Tuxedo.
	if (kind == 3) {                                                                                       // Cream, with dark points.
		float mask = part == 1. ? max(smoothstep(.19, .10, length((p.xy - vec2(0., .67)) * vec2(1., 1.1))) * step(p.z, -.05), smoothstep(.88, .95, p.y)) : part == 4. ? 1. : part > 1. ? smoothstep(.34, .22, p.y) : smoothstep(.10, .03, p.y);
		return mix(vec3(.88, .78, .64), vec3(.20, .13, .10), mask * .9);
	}
	if (kind == 4) {                                                                                       // Calico.
		float a = sin(p.x * 13. + seed * 50.) + sin(p.y * 11. + p.z * 9. + seed * 90.);
		vec3 c = a > .55 ? vec3(.84, .40, .12) : a < -.55 ? vec3(.05, .045, .05) : pale;
		return mix(c, pale, w);
	}
	if (kind == 5) return mix(vec3(.24, .27, .34), vec3(.30, .33, .40), w);                                // Blue.
	if (kind == 6) return pale * 1.02;                                                                     // White.
	return mix(mix(vec3(.62, .52, .40), vec3(.25, .17, .11), bars * .8), pale, w);                          // Brown tabby.
}
void fragment() {
	vec3 n = normalize(out_n);
	vec3 view = normalize(CAMERA_POSITION_WORLD - at);
	int kind = int(made);
	int fur_ = int(who.x + .5);
	float seed = who.y;
	vec3 c = vec3(0.);
	vec3 glow = vec3(0.);
	float soft = 0.;
	if (kind == 0) {
		// Hairs: cells on the skin, each with a hair of its own length.
		if (deep > .001) {
			vec3 q = rest * 165. + .45 * vec3(sin(rest.y * 90.), sin(rest.z * 80.), sin(rest.x * 85.));
			float hair = h3(floor(q) + seed * 7.);
			float off = length(fract(q) - .5);
			if (hair < deep * .96 || off > mix(.86, .34, deep)) discard;
		}
		c = coat(fur_, rest, part_, white, seed);
		c *= .80 + .4 * h3(floor(rest * 165.) + 3.);
		c *= plain ? .9 : mix(.38, 1.18, deep);
		c *= part_ == 0. ? mix(.55, 1., smoothstep(.0, .25, rest.y)) * mix(1., .55, smoothstep(.50, .60, rest.y)) : 1.;
		soft = 1.3 * deep;
	} else if (kind == 1) {
		// Big wet eyes. They look where the head looks, and shine back at a lamp.
		vec3 g = normalize(rest_n);
		vec3 ahead = normalize(vec3(-also * .10 + .10 * sin(t * .7 + seed * 9.), .03, -1.));
		float d = acos(clamp(dot(g, ahead), -1., 1.));
		vec3 iris = fur_ == 3 || fur_ == 6 ? vec3(.22, .55, .98) : fract(seed * 3.) > .5 ? vec3(.92, .62, .10) : vec3(.35, .78, .22);
		float open = .64 + .10 * sin(t * .8 + seed * 7.);
		c = mix(vec3(.01), iris * (.55 + .8 * smoothstep(.2, 1., d)), smoothstep(open, open + .06, d));
		c = mix(c, vec3(.02), smoothstep(.98, 1.08, d));
		float blink = step(.985, sin(t * .55 + seed * 60.)) ;
		glow = vec3(1.) * smoothstep(.16, .10, length(g.xy - vec2(.26, .34))) * 1.6 + vec3(.6) * smoothstep(.09, .05, length(g.xy + vec2(.22, .20)));
		glow += (iris * .22 + tone * .12) * smoothstep(open, open + .06, d);
		if (blink > .5) { c = coat(fur_, vec3(.1, .8, 0.), 1., 0., seed) * .7; glow = vec3(0.); }
	} else if (kind == 2) { c = vec3(.90, .42, .44); glow = vec3(.05); }
	else if (kind == 3) { c = mix(vec3(.62, .13, .18), vec3(.95, .42, .48), smoothstep(.606, .588, rest.y)); }
	else if (kind == 4) { c = vec3(.86, .50, .48); }
	else if (kind == 5) { c = vec3(1.); glow = vec3(.12); }
	else if (kind == 6) { c = vec3(.03); }
	else if (kind == 7) {
		if (also > .5) glow = vec3(3.2, 3.3, 3.6) * (.8 + .2 * sin(t * 40. + seed * 90.) * step(.7, fract(seed * 19.)));
		else {
			// It films what is going on: a dark pit, a bright car, smoke in the color of the mic.
			vec2 q = (rest.xy - vec2(.188, .065)) / vec2(.05, .10);
			q.y = -q.y;
			float x_ = .45 * sin(beat * .7 + seed * 5.);
			glow = vec3(.10, .07, .13) + vec3(.75, .20, .62) * 1.4 * smoothstep(.34, .20, length((q - vec2(x_, -.10)) * vec2(1., 2.1)));
			glow += tone * .75 * smoothstep(.8, .1, length(q - vec2(x_ * .4, -.28))) + vec3(.95) * smoothstep(.09, .05, length(q - vec2(x_ + .24, -.14)));
			glow += vec3(1., .1, .1) * smoothstep(.13, .08, length(q - vec2(0., -.82))) * 1.5;
			glow *= 1.1;
		}
	}
	else if (kind == 8) {
		// Shades: black glass with the whole ring of lamps in it.
		c = vec3(.012);
		vec3 r = reflect(-view, n);
		float ring = smoothstep(.13, .02, abs(r.y - .06));
		glow = vec3(1., .85, .62) * ring * (.35 + .65 * step(.45, fract(atan(r.z, r.x) * 3.2))) * .9 + tone * smoothstep(.0, -.6, r.y) * .8 + vec3(.25, .12, .30) * smoothstep(.1, .9, r.y) * .5;
	}
	else if (kind == 9) { c = vec3(1., .74, .22); glow = vec3(1., .72, .25) * pow(clamp(dot(reflect(-view, n), normalize(vec3(.3, .8, .2))), 0., 1.), 6.) * 1.1; }
	else {
		vec3 dye = .5 + .5 * cos(6.2832 * (fract(seed * 11.) + vec3(0., .33, .67)));
		float knit = .75 + .25 * sin(rest.x * 330.) * sin(rest.y * 260.);
		c = mix(dye * .8, vec3(.95), also * .85) * knit;
	}
	ALBEDO = c * night(at, n, view, tone * (.5 + .7 * awake), soft) + glow;
}
"""

static func look() -> ShaderMaterial:
	if not _shader:
		_shader = Shader.new()
		var head := CODE.find("varying vec3 rest;")
		_shader.code = CODE.substr(0, head) + WINDOWS + NIGHT + CODE.substr(head)
	var it := ShaderMaterial.new()
	it.shader = _shader
	return it

## Many of them. Each one is [where, coat, seed, what it has, what its paws do].
static func litter(shape: ArrayMesh, dress: Material, all: Array, layer := 1) -> MultiMeshInstance3D:
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.use_custom_data = true
	many.mesh = shape
	many.instance_count = all.size()
	for k in all.size():
		many.set_instance_transform(k, all[k][0])
		many.set_instance_custom_data(k, Color(all[k][1], all[k][2], all[k][3], all[k][4]))
	var it := MultiMeshInstance3D.new()
	it.multimesh = many
	it.material_override = dress
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	it.layers = layer
	# As large as they get when they jump with their paws up, so that a camera can leave them out.
	var room := AABB(all[0][0].origin, Vector3.ZERO)
	for one in all:
		room = room.expand(one[0].origin)
	it.custom_aabb = AABB(room.position - Vector3(0.9, 0.3, 0.9), room.size + Vector3(1.8, 3.0, 1.8))
	return it
