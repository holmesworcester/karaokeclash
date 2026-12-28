extends RefCounted
## The shaders of a duck: the light on each ground, how each window looks at the world, where the crowd goes,
## how a duck stands, walks, swims, tips up and sleeps, and how its feathers lie.

const Duck := preload("res://themes/ducks/duck.gd")
# By kind: how upright it stands, how high the hips are, how long its wings are and how large its feet.
const STAND := [[0.29, 0.55, 1.0, 1.0], [0.08, 0.48, 1.0, 1.0], [0.20, 0.40, 0.92, 1.15], [0.12, 0.42, 0.92, 0.9], [0.06, 0.45, 0.9, 0.9],
	[0.14, 0.38, 0.32, 1.25], [0.10, 0.52, 0.32, 1.35], [0.18, 0.50, 0.55, 1.15], [0.18, 0.46, 0.95, 1.05]]

## By ground, and a fifth for ducks that cross the windows: where the sun stands, its color, the color of the air,
## what the ground throws back, what the distance fades into, and the water or ice.
const LIGHT := """
const vec3 SUN[5] = { vec3(.60, .52, .61), vec3(.688, .466, .555), vec3(-.30, .86, .40), vec3(.697, .528, .486), vec3(-.42, .72, .55) };
const vec3 WARM[5] = { vec3(1.10, .92, .80), vec3(1.12, .96, .74), vec3(1.03, 1.02, .90), vec3(1.03, 1., .95), vec3(1.05, .98, .88) };
const vec3 AIR[5] = { vec3(.86, .74, .78), vec3(.80, .72, .56), vec3(.72, .82, .70), vec3(.74, .84, 1.), vec3(.84, .87, .92) };
const vec3 GROUND[5] = { vec3(.70, .36, .25), vec3(.55, .42, .18), vec3(.25, .50, .28), vec3(.62, .80, .95), vec3(.50, .50, .50) };
const vec3 HAZE[5] = { vec3(.86, .50, .42), vec3(.95, .78, .47), vec3(.72, .84, .66), vec3(.80, .89, .97), vec3(1.) };
const vec3 WATER[5] = { vec3(.30, .11, .13), vec3(.46, .35, .16), vec3(.16, .40, .28), vec3(.46, .68, .88), vec3(.2) };
"""

## Every window has an eye of its own, but all of them are drawn in one pass over the whole screen.
const VIEW := LIGHT + """
uniform vec4 pane;   // Middle and half the size, on a screen from -1 to 1.
uniform vec4 cut;    // The same window, from 0 to 1.
uniform vec4 cam;    // Height, tilt, zoom, how far back.
uniform vec2 lens; uniform float wide;
uniform float t; uniform float beat; uniform int place; uniform int light;   // Whose light falls on it: a herd runs through more than one place.
uniform float cps;   // Strides a second, in time with the song.
const float TURN = 6.2831853;
const float GLASS = .45;   // The pane that cuts the pond open stands this far in front of the singer.
vec3 through(vec3 p) {   // Across and up, from -1 to 1, and how far.
	p -= vec3(0., cam.x, cam.w);
	float s = sin(cam.y); float c = cos(cam.y);
	float w = max(.05, -p.y * s - p.z * c);
	return vec3(vec2(p.x / wide, p.y * c - p.z * s) * cam.z / w, w);
}
vec4 seen(vec3 p) { vec3 n = through(p); return vec4((pane.xy + pane.zw * n.xy) * lens * n.z, -n.z, 1.); }
float h1(float n) { return fract(sin(n * 91.345) * 47453.5453); }
float wave(vec2 p) { return .030 * sin(p.x * 1.1 + t * 1.3) + .022 * sin(p.x * 1.9 - p.y * 1.3 - t * 1.7) + .012 * sin(p.y * 3.1 + t * 2.3); }
// The feet hold the ground: at this speed a foot has to swing this far. The faster, the shorter it stands.
float gait(float v, float size, float strides) { return sqrt(1. + 1.24 * v / (.54 * strides * size)) - 1.; }
bool outside(vec2 uv) { return any(lessThan(uv, cut.xy)) || any(greaterThan(uv, cut.zw)); }
"""

## The one flock rule: everything flows to the right, and round whatever is in the way.
const CROWD := """
uniform vec4 lead;       // Where the singer stands. For the herd: which way, how high, how large, how deep.
uniform vec4 rock_2;
uniform vec4 rock;       // What the flock flows round: where it is, how long for its width, how much room it gets.
uniform vec2 road[64]; uniform float road_long;
uniform float travel; uniform float speed;   // How far the flock has come, and how fast it is.
uniform float going; uniform float rush;     // How much of a hurry it is in, and the seconds spent in one.
uniform float napping; uniform float joy; uniform float steps;
uniform float frolic;    // Seconds since they went wild.
struct Duck {
	vec3 at; float turn; float size; float ph; float go; float swim; float dunk; float nap; float flap; float beat;
	float neck; float bill; float look; float nod; float slip; float belly; float wag; int kind; float tilt;
};
Duck calm() { return Duck(vec3(0.), 0., 1., 0., 0., 0., 0., 0., 0., 0., 0., 0., 0., 0., 0., 0., 0., 0, 0.); }
// One with a name. Bird.write packs it.
Duck named(mat4 m, vec4 color, vec4 custom) {
	return Duck(m[0].xyz, m[1].x, m[1].y, m[1].z, m[2].x, m[2].y, m[2].z, m[3].x, m[3].y, m[3].z, color.x, color.y, color.z, color.w, custom.y, custom.z, custom.w, int(custom.x + .5), (custom.x - floor(custom.x + .5)) * 2.5);
}
vec2 make_room(vec2 p, vec4 it) {
	vec2 off = (p - it.xz) * vec2(it.y, 1.);
	float r = length(off) + .001;
	return it.xz + off / r * sqrt(r * r + it.w * it.w * exp(-r * r * .10)) / vec2(it.y, 1.);
}
vec2 along(float s, float side) {
	float n = clamp(s / road_long, 0., .9999) * 63.;
	int k = int(n);
	vec2 a = road[k]; vec2 b = road[k + 1];
	vec2 dir = normalize(road[min(k + 2, 63)] - road[max(k - 1, 0)]);
	return make_room(mix(a, b, fract(n)) + vec2(-dir.y, dir.x) * side, rock);
}
float swell(float since, float up, float hold, float down) { return smoothstep(0., up, since) * smoothstep(up + hold + down, up + hold, since); }
// `tail` is the place in a family's line. Below 0 they dive, 50 is one in a hurry, and from 100 on they stand like ten pins.
Duck crowd(vec4 slot, float tail) {
	Duck d = calm();
	d.kind = int(slot.x + .5);
	float a = slot.y; float mine = h1(a * 3.7 + tail * .137 + slot.x * .01);
	float b = h1(mine + 1.3); float c = h1(mine + 2.7);
	bool young = d.kind == 5 || d.kind == 6;
	d.size = (young ? .55 : d.kind == 7 ? .90 : d.kind == 2 ? 1.45 : d.kind == 3 || d.kind == 4 ? 1.15 : 1.3) * (.88 + .26 * b);
	d.nap = smoothstep(0., .22, napping * 1.3 - c);
	float awake = 1. - d.nap;
	float fold = young ? 2. : 1.;   // Short legs, two steps for one.
	d.ph = steps * fold + b;
	bool fast = tail > 49. && tail < 51.; float line = fast || tail > 99. ? 0. : max(tail, 0.);
	bool close = slot.w < 0.;   // Right in front of the eye.
	vec2 p; vec2 next;
	if (place == 4) {   // The herd, on its way across every window.
		p = vec2(lead.x * (frolic * 10. - 1.5 - 4.6 * wide - slot.z * 17.), -slot.w * 2.);
		next = p + vec2(lead.x, .12 * sin(t * 3. + a * 30.));
		d.size *= lead.z; d.nap = 0.;
		d.at.y = lead.y + lead.w * slot.w;
		d.go = gait(10., d.size, cps); d.flap = step(.62, c); d.beat = t * 7. + b; d.neck = -.4; d.bill = step(.5, fract(t * 1.7 + c));
	} else if (tail < 0.) {   // Down among the weeds, after the corn. They come up to sleep.
		d.nap = 0.; d.size *= awake;
		float x = fract(slot.z + travel * .10 + t * .012) * 2. - 1.;
		p = vec2(x * 3.7 * wide, lead.z - .3 - .8 * slot.w);
		next = p + vec2(1., .2 * sin(t * .7 + a * 20.));
		d.at.y = -.85 - .45 * h1(a + 5.) + .12 * sin(t * .8 + a * 30.);
		d.swim = 1.; d.go = 1.; d.belly = 1.;
	} else if (place == 0) {
		// Those in a hurry run past the others at the edge of the road, wings out, and leave the ground now and then.
		float side = fast ? (b > .5 ? 1. : -1.) * (2.6 + .6 * c) : (slot.w * 2. - 1.) * 2.2 + .22 * sin(rush * .5 + mine * 40.);
		float own = close ? 1.1 : fast ? 1.45 : 1.;
		float s = mod(slot.z * road_long + travel * own - line * .75 + .5 * sin(rush * .27 + a * 50.), road_long);
		p = along(s, side); next = along(s + .3, side);
		if (close) {
			float half_ = (cam.w - lead.z) * wide / cam.z * 1.6;
			p = vec2((fract(slot.z + travel * own / (2. * half_)) * 2. - 1.) * half_, lead.z + 1.45 + .3 * b + .6 * going); next = p + vec2(.3, 0.);
		}
		d.go = gait(speed * own * distance(p, next) / .3, d.size, cps * fold) * awake;
		float leap = fast ? swell(fract(rush * .30 + mine) * 3.3, .18, .30, .30) * smoothstep(.3, .6, going) * awake : 0.;
		d.at.y = .75 * leap;
		d.flap = max(max(.75 * going * float(fast), leap) * awake, swell(frolic, .3, 2.6, .6) * awake * step(.6, c)); d.beat = t * 7. + b;
		float stroll = 1. - smoothstep(.1, .5, going);
		d.neck = mix(.9 * b - .55, .8 * step(.35, b), stroll) * awake;
		d.look = awake * (.25 + .85 * stroll) * sin(floor(t * .55 + b * 9.) * 7.3 + mine * 60.);
	} else if (place == 3) {
		float z0 = lead.z - 3.4;   // Where the one who slips comes along.
		float swing = 0.;
		if (tail > 99.) {   // Ten who chase each other in a ring until they are bowled over.
			float n = tail - 100.; float r = n < 1. ? 0. : n < 3. ? 1. : n < 6. ? 2. : 3.;
			float turn = rush * (1.5 + .5 * b) + n * 2.4; float ring = .45 + .5 * c;
			float half_ = (cam.w - z0) * wide / cam.z * 1.1 + 1.5;
			float on_ = fract((travel * .9 - 2.2 + r * 1.15) / (2. * half_) + .5) * 2. - 1.;
			p = vec2(on_ * half_, z0 + (n - r * (r + 1.) * .5 - r * .5) * 1.25) + ring * vec2(cos(turn), sin(turn));
			swing = .5 * cos(turn);
			d.go = gait(speed * .9, d.size, cps) * awake; d.slip = .4 * awake;
			d.look = awake * .5 * sin(floor(t * .5 + b * 9.) * 7.3 + mine * 60.);
		} else {
			float row = floor(slot.w * 6.); float way_ = row == 1. || row == 4. ? -1. : 1.;
			float z = close ? lead.z + 1.4 + .8 * going : lead.z - 2.4 - 1.1 * going - 44. * pow(slot.w, 1.5) + (fast ? .2 : 0.);   // Awake they leave the lane of the big ones free.
			float half_ = (cam.w - z) * wide / cam.z * 1.1 + 1.5;
			float far = travel * (.8 + .4 * h1(row + 3.));
			swing = way_ < 0. ? 3.1416 : 0.;
			if (fast) {   // A few quick steps, down on the belly, a long slide, sometimes round and round, and up again.
				float u = rush / 2.6 + mine * 7.; float f = fract(u); float g = max(0., f - .25) / .75;
				far = 26. * (floor(u) + (f < .25 ? f * f * 4. : .25 + .75 * (1. - pow(1. - g, 1.8))));
				d.belly = smoothstep(.20, .30, f) * smoothstep(.98, .88, f) * awake;
				d.go = (1. - d.belly) * awake * going * 1.3;
				swing += TURN * floor(h1(mine + floor(u)) * 3. - 1.) * (1. - pow(1. - g, 2.2));
			} else {
				d.go = gait(speed * (.8 + .4 * h1(row + 3.)), d.size, cps) * awake;
				d.slip = awake * going * (.35 + .65 * exp(-3. * fract(beat * .5 + b)));
				d.neck = awake * (.5 * sin(rush * .7 + mine * 9.) - .15);
				swing += .25 * sin(rush * .9 + mine * 40.);
			}
			p = make_room(make_room(vec2((fract(slot.z + way_ * far / (2. * half_)) * 2. - 1.) * half_, z + .5 * sin(rush * .13 + mine * 40.)), rock), rock_2);
		}
		d.beat = beat * 2. + b;
		// Whoever is in the lane is knocked over, slides, spins, and waddles home again.
		float hit = max(0., frolic - .55 - (p.x + 4.6 * wide) / 10.);
		float near = smoothstep(1.9, 1.2, abs(p.y - z0)) * step(.0001, hit) * smoothstep(8., 7., hit);
		float down = near * smoothstep(0., .10, hit) * smoothstep(4.2, 3.6, hit);
		p += near * normalize(vec2(1., min(.12, (p.y - z0) * .8 + (b - .7) * 1.4))) * (1. - exp(-hit * 1.7)) * smoothstep(7.4, 4., hit) * (2. + 3.4 * c);
		swing += near * (1. - exp(-hit * .9)) * TURN * floor(2. + 2. * b) * (c > .6 ? -1. : 1.);
		next = p + vec2(cos(swing), sin(swing));
		d.belly = max(d.belly, down); d.flap = max(d.flap, down); d.beat = mix(d.beat, t * 4.5 + b, step(.01, down));
		d.at.y = near * max(0., sin(min(hit * 3.4, 3.14159))) * (1. + 1.2 * c);
	} else {
		// Row by row, some to the left and some to the right. A family that feeds hardly moves on.
		float row = floor(slot.w * 6.); float way_ = row == 1. || row == 3. ? -1. : 1.;
		bool feeds = !fast && h1(a * 7. + 2.) < .20;
		float own = feeds ? .45 : .80 + .45 * h1(row + 5.);
		float z = close ? lead.z + (place == 2 ? .30 - 2.3 * going : 1.2 + .8 * going) : -1.1 * going + (place == 2 ? lead.z - .75 - 30. * pow(slot.w, 1.8) : lead.z - 2.4 - 44. * pow(slot.w, 1.55)) + (fast && place == 1 ? .3 : 0.);
		float half_ = (cam.w - z) * wide / cam.z * 1.1 + 2.;
		float far = travel * own; float dash = 0.; float air = 0.; float ski = 0.;
		if (fast) {   // They run over the water with beating wings. Half of them take off, and come down again on their heels.
			float u = rush / 9. + mine * 9.; float g = min(1., fract(u) / .24); bool flies = c < .5;
			far += (flies ? 24. : 13.) * (floor(u) + g * g * (3. - 2. * g));
			dash = smoothstep(0., .12, g) * smoothstep(1., .88, g) * awake;
			if (flies) {
				air = smoothstep(.20, .46, g) * smoothstep(.90, .62, g) * awake; ski = swell(g - .78, .08, .10, .04) * awake;
				d.tilt = (.5 * swell(g - .20, .06, .10, .12) - .16 * swell(g - .58, .08, .10, .08)) * awake;
			}
		}
		float x = fract(slot.z + way_ * far / (2. * half_)) * 2. - 1.;
		float push = fract(steps * .5 + b);
		p = vec2(x * half_ + way_ * ((1. - pow(1. - push, 2.4) - push) * .34 * going - line * .78 - .16 * sin(rush * .5 + mine * 20.)), z + .35 * sin(x * 3. + a * 40. - way_ * line * .35) + .12 * sin(rush * .9 + tail * 2.));
		if (place == 1) p = make_room(make_room(p, rock), rock_2);
		next = p + vec2(way_, .30 * way_ * cos(x * 3. + a * 40.) + .30 * sin(rush * .21 + a * 60.));
		d.swim = 1.;
		d.go = (clamp(speed * own / 4.5, .12, 1.2) + .7 * dash) * awake;
		d.at.y = wave(p) + .16 * dash + air * (2. + 2.2 * c);
		d.flap = max(dash, air); d.beat = t * 7.5 + b;
		d.belly = air - ski;
		// Each one that feeds dabbles when it likes, and now and then the whole pond goes at once.
		float mood = fract(t * .075 * (1. + .3 * b) + mine * 7.);
		float dips = float(feeds) * swell(mood * 12., .55, 2.2 + b, .45) * step(tail, 6.) * going;
		d.dunk = max(dips, place == 2 ? swell(frolic - b * .05, .30, 1.5, .35) : 0.) * awake * (1. - dash);
		d.neck = awake * (.8 * b - .4) * (1. - d.dunk);
		d.look = awake * (feeds ? .7 : .3) * sin(floor(t * .4 + b * 9.) * 7.3 + mine * 60.) * (1. - d.dunk);
	}
	// Now and then one of them stops to preen its breast, and another one rises and beats its wings.
	if (place != 4 && tail >= 0. && !fast) {
		float idle = fract(t * .046 * (1. + .4 * b) + mine * 11.);
		float still_ = awake * (1. - d.dunk) * (1. - abs(d.belly)) * (1. - smoothstep(.2, .5, d.go));   // Not in a hurry.
		float preen = swell(idle * 21., .4, 2.6 + b, .4) * still_;
		d.look = mix(d.look, (c > .5 ? 1.1 : -1.1) + .12 * sin(t * 13.), preen); d.neck = mix(d.neck, -.75, preen); d.nod = -preen * (.95 + .10 * sin(t * 17.));
		d.flap = max(d.flap, 1.7 * swell(idle * 21. - 9., .25, .8, .4) * step(.62, h1(mine + 8.)) * still_);
		d.beat = mix(d.beat, t * 4.2 + b, step(.01, d.flap));
	}
	d.at.xz = p;
	vec2 way = normalize(next - p + vec2(.0001, 0.));
	d.turn = atan(-way.y, way.x);
	// Joy starts at the singer and runs through the flock.
	float up = swell(joy - length(p - lead.xz) * .022 - b * .14, .20, .75, .45) * awake * float(tail >= 0. && place != 4);
	d.dunk *= 1. - up;
	d.belly *= 1. - up * step(0., d.belly);
	d.flap = max(d.flap, up * 1.7 * step(.35, b));
	d.at.y += up * (1. - d.swim) * (.45 + .6 * b);
	d.beat = mix(d.beat, t * (young ? 8. : 5.) + b, step(.4, up));
	d.neck = max(d.neck, up);
	d.nod += .06 * sin(TURN * (beat * .5 + .25 * b)) * awake;
	d.wag = awake * (.10 * sin(TURN * (beat * .5 + .25)) + .55 * sin(t * 19. + b * 9.) * step(.86, fract(t * .13 + c * 5.)));
	return d;
}
"""

const POSE := """
// By kind: both ends of its neck on the photo and which way it leaves them; how far the photo was turned to make the back
// level, how upright it stands, how deep the belly hangs, how high the hips are; the corner of the bill, the eye;
// how far the head has to be raised, how long its wings are, how large its feet, and the size of the eye.
uniform vec4 neck[9]; uniform vec4 bend[9]; uniform vec4 build[9]; uniform vec4 face[9]; uniform vec4 more[9];
mat3 rx(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(1., 0., 0.), vec3(0., c, s), vec3(0., -s, c)); }
mat3 ry(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(c, 0., -s), vec3(0., 1., 0.), vec3(s, 0., c)); }
mat3 rz(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(c, s, 0.), vec3(-s, c, 0.), vec3(0., 0., 1.)); }

// Where one foot is, and how it is held: x, y, z, pitch. `k` is the side.
vec4 step_(float ph, float k, float go) {
	float p = fract(ph + (k > 0. ? 0. : .5) + .30); float stand = .62 / (1. + .5 * go); float r = p / stand;
	if (r < 1.) return vec4(mix(.27, -.27, r) * go, smoothstep(.75, 1., r) * .05 * go, k * .16, -smoothstep(.75, 1., r) * .55 * go);
	float q = (p - stand) / (1. - stand);
	return vec4(mix(-.27, .27, q * q * (3. - 2. * q)) * go, (.05 * (1. - q) + sin(q * PI) * .15) * go, k * (.16 + .03 * sin(q * PI)), -(.55 * (1. - q) + .55 * sin(q * PI)) * go);
}
// A curve from the breast to the head: where it is at `w`, and which way it goes there.
vec3 curve(vec3 a, vec3 da, vec3 dd, vec3 d, float w, out vec3 way) {
	float far = distance(a, d); vec3 b = a + da * far * .42; vec3 c = d - dd * far * .40; float u = 1. - w;
	way = normalize(u * u * (b - a) + 2. * u * w * (c - b) + w * w * (d - c));
	return u * u * u * a + 3. * u * u * w * b + 3. * u * w * w * c + w * w * w * d;
}

// `v` is the point on the photo's bird and `w` how much of it is neck: 0 is the body, 1 the head.
// `flap` opens the wings up to 1. Beyond that the duck stands up to beat them. A `belly` below 0 skis: feet in front.
void pose(Duck d, int part, float k, vec3 v, float w, vec3 n, vec3 open_, out vec3 at, out vec3 up) {
	vec4 ends = neck[d.kind]; vec4 ways = bend[d.kind]; vec4 own = build[d.kind]; vec4 extra = more[d.kind];
	float deep = own.z;
	float ski = max(0., -d.belly); d.belly = max(0., d.belly);
	float land = 1. - d.swim;
	float c = cos(TURN * d.ph); float s = sin(TURN * d.ph);
	float step = d.go * land * (1. - d.belly); float walk = min(1., step); float run = smoothstep(.75, 1.3, step);
	float sit = max(d.nap, d.belly) * land;
	float tip = smoothstep(.25, 1., d.dunk);
	float duck_ = smoothstep(0., .4, d.dunk);
	float rear = clamp(d.flap - 1., 0., 1.) * (1. - d.belly);
	// The body rolls over the foot that stands and swings the other hip forward.
	float pitch = own.y * land * (1. - sit) * (1. - .5 * d.slip) + .03 * walk * sin(2. * TURN * d.ph) + d.swim * .025 * sin(t * 1.7 + d.at.x) - 1.78 * tip + rear * mix(.35, .85, d.swim) + d.belly * .05 + ski * .55 + d.tilt - .13 * run;
	float roll = walk * .20 * c + d.swim * .035 * sin(t * 1.1 + d.at.x * 2.) + d.slip * .10 * s;
	float yaw = walk * .15 * s + tip * .10 * sin(t * 2.3 + d.at.x);
	mat3 body = ry(yaw) * rx(roll) * rz(pitch);
	vec3 hip = vec3(0., .62 * deep, 0.);   // From there up to the middle of the body.
	float high = mix(own.w * (1. - .12 * d.slip), .34 * deep, sit);
	vec3 rest = vec3(0., mix(high, .38 * deep - .24, d.swim), 0.);
	float lift = d.swim * (rear * .24 + ski * .34 - .16 * tip);
	vec3 mid = rest + mix(body * hip, hip, d.swim) + vec3(0., (walk * .035 + run * .04) * cos(2. * TURN * d.ph) + lift, walk * .085 * c);
	vec3 still = rest + mix(rz(pitch) * hip, hip, d.swim) + vec3(0., lift, 0.);  // The same without the waddle, which is where the head stays.

	if (part == 5) {
		// The hand follows the arm, and folds a little on the way up. On the ground the wings stay above the back, in the air they beat deep.
		float fly = smoothstep(.5, 1.5, d.at.y);
		float o = clamp(d.flap, 0., 1.);
		float out_ = abs(open_.z);
		float a = sin(TURN * d.beat - out_ * 1.1) * mix(.35, mix(.60, 1., fly), o) * (1. - .6 * ski) + mix(.84, .18, fly);
		vec3 far = open_ - vec3(0., .19, k * .14);
		far.z *= 1. - (.20 * max(0., cos(TURN * d.beat - out_)) + .32 * (1. - fly) * max(0., -sin(TURN * d.beat - out_))) * smoothstep(.4, 1.4, out_);
		far = rx(-k * a) * (far * vec3(extra.y, 1., extra.y)) + vec3(.02, .14, k * mix(.36, .16, smoothstep(.2, .9, extra.y)));   // The short wings of the young sit on a round body.
		at = mid + body * mix(v * extra.y * vec3(.8, .8, .6), far, smoothstep(0., .5, o));   // Folded it is inside the body.
		up = body * rx(-k * a) * vec3(0., 1., 0.);
	} else if (part > 5) {
		vec4 f = step_(d.ph, k, step);
		f.xz += k * d.slip * vec2(.20 * s, .30);
		vec3 foot = f.xyz + vec3(-.05, 0., 0.); float hold = f.w; float web = 1.;
		float th = TURN * (d.ph * mix(1., 2., tip) + (k > 0. ? 0. : .5));
		float row_ = .25 + .75 * d.go;
		vec3 wet = vec3(-.20 + .25 * row_ * cos(th), -.6 * deep - .30 + .08 * sin(th), k * .17);
		wet = mix(wet, vec3(-.36 + .22 * cos(th), -.46 + .13 * sin(th), k * .26), tip);
		float power = smoothstep(-.3, .5, sin(th));
		// Asleep on the water both feet hang still under the body.
		wet = mix(wet, vec3(-.24, -.6 * deep - .30, k * .17), d.nap); power = mix(power, .4, d.nap);
		if (d.swim > .5) { foot = mid + body * wet; hold = pitch + mix(-2.4, -1.35, power); web = mix(.35, 1., power); }
		if (d.belly > .5) { foot = mid + body * vec3(-.72, -.16 + .14 * sin(th), k * .34); hold = -2.9 + .7 * cos(th); }
		if (ski > .3) { foot = mid + vec3(.42, -.46 + .03 * sin(t * 31. + k), k * .20); hold = .42; web = 1.1; }
		if (d.nap > .5 && land > .5) { foot = mid + vec3(0., -.12, k * .12); web = .3; }
		vec3 joint = mid + body * vec3(-.12, -.55 * deep, k * .19);
		mat3 set_ = ry(-k * .12 + (d.swim + d.belly) * yaw) * rz(hold);
		if (part == 7) {
			at = foot + set_ * (v * vec3(extra.z, extra.z, extra.z * web));
			up = set_ * n;
		} else {
			vec3 way = foot - joint; vec3 a = normalize(way); vec3 b = normalize(cross(a, vec3(0., 0., 1.)));
			vec3 side = cross(b, a);
			at = joint + way * v.x + (b * v.y + side * v.z) * extra.z - b * .05 * sin(v.x * PI) * land;
			up = normalize(b * n.y + side * n.z);
		}
	} else {
		// The head stays where it is while the body rolls under it, and then catches up.
		vec3 root = mid + body * vec3(ends.xy, 0.);
		vec3 calm_ = still + rz(pitch) * vec3(ends.xy, 0.);
		vec3 far = rz(own.x) * vec3(ends.zw - ends.xy, 0.);
		float long_ = length(far) * 1.2 + .05;
		vec3 head = calm_ + far * mix(vec3(1.), vec3(1.10, .66, 1.), max(0., -d.neck)) + vec3(-.02, .34, 0.) * max(0., d.neck) + rear * vec3(.10, .10, 0.);
		head.x += walk * .075 * (abs(fract(2. * d.ph) * 2. - 1.) * 2. - 1.);
		head.z += (mid.z - still.z) * .15;
		head += run * vec3(.07, -.12, 0.);
		head = mix(head, root + rz(d.tilt) * vec3(.75, .55, 0.) * long_, d.belly);
		head = mix(head, calm_ + far * vec3(.80, .62, 1.), d.nap);
		head = mix(head, root + vec3(.75 * long_, -.72 * long_, 0.), duck_);
		head = mix(head, mid + body * vec3(ends.xy + ways.xy * long_ * 1.1, 0.), tip);
		float bow = own.x + extra.x + d.nod - 1.0 * duck_ - .75 * tip - .10 * d.nap;
		float look = d.look * (1. - d.nap);
		mat3 face_ = ry(look) * rz(bow);
		if (w <= 0.) {
			v.z += d.wag * .16 * smoothstep(-.35, -1.1, v.x);
			v.y += .010 * sin(t * 1.9 + d.at.x) * (1. + d.nap) * smoothstep(-.9, -.2, v.x);  // Breath.
			at = mid + body * v; up = body * n;
		} else {
			if (part == 2) { mat3 gape = rz(-.36 * d.bill); vec3 h = vec3(face[d.kind].xy, 0.); v = h + gape * (v - h) * mix(1., .93, d.bill); n = gape * n; }
			vec3 was; vec3 now;
			vec3 a = v - curve(vec3(ends.xy, 0.), vec3(ways.xy, 0.), vec3(ways.zw, 0.), vec3(ends.zw, 0.), w, was);
			vec3 b = curve(root, body * vec3(ways.xy, 0.), face_ * vec3(ways.zw, 0.), head, w, now);
			vec3 side = mix(body * vec3(0., 0., 1.), face_ * vec3(0., 0., 1.), w); side = normalize(side - now * dot(side, now));
			mat3 to = mat3(now, cross(side, now), side); mat3 from = transpose(mat3(was, vec3(-was.y, was.x, 0.), vec3(0., 0., 1.)));
			// The breast stays with the body when the neck moves.
			vec3 q = from * a; float still_ = smoothstep(.75, .12, w) * smoothstep(.08, .34, -q.y);
			at = mix(b + to * q, mid + body * v, still_); up = normalize(mix(to * (from * n), body * n, still_));
		}
	}
	mat3 way = ry(d.turn);
	at = d.at + way * at * d.size;
	up = way * up;
}
"""

const DUCK := """shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled;
%s%s%s
uniform bool singer; uniform float mirror;
uniform sampler2D shape : filter_nearest, repeat_disable;
uniform sampler2DArray coat : filter_linear_mipmap_anisotropic, repeat_disable;
// Legs by kind, and how an open wing is dyed.
const vec3 LEGS[9] = { vec3(.90, .40, .13), vec3(.84, .37, .14), vec3(.90, .46, .15), vec3(.86, .53, .20), vec3(.62, .52, .30), vec3(.30, .26, .22), vec3(.88, .60, .42), vec3(.48, .38, .26), vec3(.24, .20, .18) };
const vec3 WINGS[9] = { vec3(.94, .95, 1.), vec3(.96, .90, .82), vec3(1.), vec3(.58, .56, .54), vec3(.70, .66, .62), vec3(.42, .34, .24), vec3(.95, .84, .55), vec3(.62, .52, .42), vec3(.30, .32, .34) };
varying vec3 rest; varying vec3 up; varying vec3 was; varying vec3 world; varying vec2 grid; varying flat int part; varying flat int kind;
varying flat float shut; varying flat float open_; varying flat float size; varying flat vec3 own;
void vertex() {
	Duck d;
	if (singer) d = named(MODEL_MATRIX, COLOR, INSTANCE_CUSTOM); else d = crowd(INSTANCE_CUSTOM, MODEL_MATRIX[3].x);
	float seed = singer ? .3 + float(INSTANCE_ID) * .37 : INSTANCE_CUSTOM.y;
	vec3 n = through(d.at + vec3(0., .5 * d.size, 0.));
	float room = 1.9 * d.size * cam.z / n.z;
	part = int(UV.x + .5);
	if (d.size < .01 || abs(n.x) > 1. + room / wide || abs(n.y) > 1.2 + room || part == 5 && d.flap < .02) {
		POSITION = vec4(9., 9., 9., 1.);   // Nobody sees this one.
	} else {
		own = (.86 + .20 * h1(seed * 3.1 + 2.)) * mix(vec3(1.05, 1., .92), vec3(.95, 1., 1.07), h1(seed * 5.3 + 4.));   // No two wear quite the same.
		kind = d.kind; grid = UV2; open_ = d.flap; size = d.size;
		shut = max(step(.5, d.nap), step(.975, fract(t * .23 + seed * 7.)));
		rest = VERTEX; was = NORMAL; float w = 0.;
		if (part < 5) {
			vec4 p = texelFetch(shape, ivec2(int(VERTEX.x + .5), kind * 2), 0);
			rest = p.xyz; w = p.w; was = texelFetch(shape, ivec2(int(VERTEX.x + .5), kind * 2 + 1), 0).xyz;
		}
		vec3 at; vec3 normal;
		pose(d, part, UV.y, rest, w, was, CUSTOM0.xyz, at, normal);
		world = at; up = normal;
		if (mirror > 0.) { at.y = -at.y; at.x += .05 * mirror * sin(at.y * 9. + t * 2.1 + at.x); }
		POSITION = PROJECTION_MATRIX * seen(at);
	}
}
float from_sky(float y) { return .66 + .34 * smoothstep(-.8, .9, y); }
void fragment() {
	if (outside(SCREEN_UV)) discard;
	float sea = place == 1 || place == 2 ? wave(world.xz) : -9.;
	if (place == 1 && world.y < sea) discard;
	if (mirror > 0. && world.y < 0.) discard;
	vec3 look = normalize(vec3(0., cam.x, cam.w) - world);
	vec3 n = normalize(up);
	float face_ = dot(n, look);
	bool below = face_ < 0. && part >= 3;   // A body is closed: nobody sees it from inside.
	if (below) { n = -n; face_ = -face_; }
	float turn_ = min(.88, 1. - face_);
	float alpha = 1.; float sky = 1.;
	vec3 c;
	if (part == 5) {
		// Between the last feathers of a wing one sees the sky.
		float x = abs(fract(grid.x * 20. + .06 * sin(grid.x * 90.)) - .5); float fine = smoothstep(.5, .15, fwidth(grid.x) * 20.);
		if (x > .5 - .17 * fine * smoothstep(.55, .80, grid.x) * smoothstep(.72, 1., grid.y) || grid.y > 1. - .30 * x * x * fine - .12 * pow(abs(2. * grid.x - 1.), 8.)) discard;
		bool downy = kind == 5 || kind == 6; bool pale = below || downy || kind == 2;
		c = texture(coat, vec3(grid.x, clamp(grid.y, .01, .99) * .5 + (pale ? .5 : 0.), 9.)).rgb * (below && kind != 2 && !downy ? mix(WINGS[kind], vec3(1.), .4) : WINGS[kind] * (downy ? 1.12 : 1.));
		c = mix(c, (kind == 3 || kind == 4 ? vec3(.10, .42, .38) : vec3(.12, .30, .56)) * (.4 + c.b), smoothstep(.03, .10, c.b - c.g));   // The bright bar is blue, or green on a mandarin.
	} else if (part > 5) {
		c = LEGS[kind] * (.90 + .06 * sin(grid.x * 90. + 1.5 * sin(grid.y * 25.)) + .05 * sin(grid.y * 47. + grid.x * 13.)) * (part == 7 ? .80 + .30 * pow(abs(cos(PI * (grid.y * 2. - 1.))), 3.) : 1.);
	} else if (part == 3) {
		c = mix(vec3(.34, .10, .09), vec3(.78, .46, .40), smoothstep(.80, .92, grid.x));   // Inside the bill.
	} else {
		if (part == 4) {
			// The loose feathers around the outline take the light of the edge they stand on.
			vec4 it = texture(coat, vec3(grid.x, .5 + .5 * grid.y, float(kind))); c = it.rgb;
			alpha = it.a * smoothstep(0., .05, min(grid.y, 1. - grid.y));
			n = normalize(n * .3 + vec3(0., 1. - 2. * grid.y, 0.));
		} else c = texture(coat, vec3(grid.x, .5 * clamp(grid.y, .018, .982), float(kind)), min(1.2, .06 * max(0., distance(world, vec3(0., cam.x, cam.w)) - 10.))).rgb;
		// The photo has its own light from above. Only what has turned since then is lit anew.
		if (part != 4) sky = from_sky(n.y) / from_sky(normalize(was).y);
		vec2 eye = (rest.xy - face[kind].zw) / more[kind].w;
		if (shut > .5 && part == 0 && dot(eye, eye) < 1.9) c = mix(c, textureLod(coat, vec3(grid.x - .005, .5 * grid.y + .055, float(kind)), 4.).rgb * (1. - .75 * smoothstep(.20, .06, abs(eye.y - .30 + .30 * eye.x * eye.x)) * smoothstep(1.2, .9, abs(eye.x))), smoothstep(1.9, 1.3, dot(eye, eye)));
		if (kind == 0 && part == 0 && grid.x > .42) c = mix(c, c.rbg * vec3(1.6, .9, 1.1), smoothstep(.45, .9, turn_) * smoothstep(.02, .10, c.g - c.r));   // His head turns blue at a slant.
	}
	c *= own;
	vec3 sun = SUN[light];
	float d = dot(n, sun);
	vec3 lit = mix(AIR[light] * .74, WARM[light], smoothstep(-.45, .75, d)) * sky;
	if (part == 5) lit += WARM[light] * .35 * max(0., -d);   // Light comes through a wing.
	vec3 k = c * lit + (c * .7 + .12) * (mirror > 0. ? 0. : 1. - .6 * c.g) * pow(turn_, 3.) * WARM[light] * .50 * smoothstep(-.2, .6, d) * smoothstep(-.5, .2, n.y);
	k *= mix(vec3(1.), mix(vec3(dot(GROUND[light], vec3(.33))), GROUND[light], .6) + .34, .55 * smoothstep(.2, -.9, part == 5 ? -.2 : n.y));   // The ground shines up from below.
	if (place == 0 || place == 3) k *= .62 + .38 * smoothstep(-.05, .5 * size, world.y);
	k = mix(k, 1. - .32 * exp(-(k - .68) / .32), step(.68, k));   // Nothing burns out.
	float far = distance(world, vec3(0., cam.x, cam.w));
	if (place == 2 && world.y < sea) {
		// Behind the glass: green light from above, dancing nets of it on the feathers, and what is further off is lost in the murk.
		float glass = tan(cam.y - atan(cam.x / (cam.w - GLASS))) * cam.z;
		float n_ = (1. - 2. * SCREEN_UV.y - pane.y) / pane.w;
		if (n_ > glass + .008) discard;
		float deep = clamp((glass - n_) / (1. + glass), 0., 1.);
		float net = pow(.5 + .5 * sin(world.x * 6. + sin(world.y * 5. + t * 1.3) * 1.4 + t * .9), 6.) * max(0., n.y + .4) * exp(-deep * 2.);
		k = mix(k * vec3(.66, .84, .60) + vec3(.50, .66, .34) * net * .26, mix(vec3(.24, .58, .25), vec3(.025, .150, .065), smoothstep(-.05, 1., deep)), clamp(.05 + .38 * deep + .34 * max(0., far - 5.), 0., .95));
	}
	if (place == 2) k = mix(k, vec3(.80, .92, .74), .40 * smoothstep(.014, .004, abs(world.y - sea)));
	if (place < 4) k = mix(k, HAZE[place], 1. - exp(-max(0., far - 11.) * .013));
	if (mirror > 0.) k = mix(k, WATER[place], .42 + .30 * smoothstep(0., 1.1, world.y));
	if (alpha < .4) discard;
	ALBEDO = pow(clamp(k, 0., 1.), vec3(2.2));
}
"""

## What lies on the ground below each duck: a long shadow in the shape of one, or on water a wake.
const TRACE := """shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled, blend_mix, depth_draw_never;
%s%s
uniform bool singer;
varying vec2 q; varying float push; varying flat float wake; varying flat vec2 head; varying flat float low;
void vertex() {
	Duck d;
	if (singer) d = named(MODEL_MATRIX, COLOR, INSTANCE_CUSTOM); else d = crowd(INSTANCE_CUSTOM, MODEL_MATRIX[3].x);
	q = VERTEX.xz * 2.;
	wake = d.swim;
	if (d.at.y < -.4 || wake > .5 && d.at.y > .5) d.size = 0.;
	vec3 at;
	if (wake < .5) {
		low = max(max(d.nap, d.belly), 0.);
		head = vec2(cos(d.turn), -sin(d.turn));
		q *= 2.7;
		at = vec3(d.at.x, .02, d.at.z) + vec3(head.x * q.x - head.y * q.y, 0., head.y * q.x + head.x * q.y) * d.size;
		push = 1. / (1. + 2. * max(0., d.at.y));
	} else {
		float c = cos(d.turn); float s = sin(d.turn);
		vec2 card = (vec2(2.1, 1.35) * q + vec2(-1.35, 0.)) * d.size * (1. + .35 * d.go);
		at = vec3(d.at.x + c * card.x + s * card.y, .02 + d.at.y * .5, d.at.z - s * card.x + c * card.y);
		push = max(d.go * (1. - .8 * d.dunk), -1.6 * d.belly);
	}
	POSITION = PROJECTION_MATRIX * seen(at);
}
// How dark a soft shadow is at `p`, for something `size` large that lies at `mid`.
float lies(vec2 p, vec2 mid, vec2 size, float soft) { return smoothstep(1. + soft, 1. - soft, length((p - mid) / size)); }
void fragment() {
	if (outside(SCREEN_UV)) discard;
	if (wake < .5) {
		// The sun is low: the shadow of the body lies beside the bird, that of the head further off. Where it stands the ground is darkest.
		vec2 away = -normalize(SUN[place].xz) * sqrt(1. / (SUN[place].y * SUN[place].y) - 1.);
		away = vec2(dot(away, head), dot(away, vec2(-head.y, head.x)));
		float body = lies(q, away * mix(.80, .30, low), vec2(.86, .34), .45);
		float top = lies(q, away * mix(1.42, .55, low) + vec2(.62, 0.), vec2(.26, .19), .55);
		float under = lies(q, vec2(0.), vec2(.86, .36), .95) * .85 + lies(q, vec2(.08, 0.), vec2(.34, .28), .9) * .55;
		ALBEDO = pow(WATER[place] * (place == 3 ? .16 : .26), vec3(2.2));
		ALPHA = (1. - (1. - .50 * body) * (1. - .42 * top) * (1. - .72 * min(1., under))) * push;
	} else {
		// Small waves run off to both sides, one behind the other, and are gone soon.
		float back = (1. - q.x) * .5;
		float arm = abs(q.y) - back * .80 - .06;
		float train = sin((back * 1.6 - abs(q.y) * .7) * 40. - t * 4.) * smoothstep(.34, .0, abs(arm + .10));
		float foam = .6 * smoothstep(.085, .0, abs(arm)) * smoothstep(.8, .1, back) + .55 * max(0., train) * smoothstep(1., .2, back);
		foam *= .55 + .45 * sin(q.x * 19. + 2. * sin(q.y * 13. + t * 1.7) + t * 2.6);
		float dip = max(0., -train) * smoothstep(1., .2, back) + 1.3 * lies(vec2(q.x - .62, q.y * 1.1), vec2(0.), vec2(.42, .34), .5);
		ALBEDO = pow(foam > dip * .5 ? HAZE[place] : WATER[place] * .35, vec3(2.2));
		ALPHA = clamp(max(foam * (.04 + .15 * push), dip * .5), 0., 1.) * smoothstep(1., .8, max(abs(q.x), abs(q.y)));
	}
}
"""

static func duck() -> String:
	return DUCK % [VIEW, CROWD, POSE]

## The same one in the ice: one sees the ice through it.
static func ghost() -> String:
	return duck().replace("render_mode unshaded", "render_mode blend_mix, depth_draw_always, unshaded").replace("	ALBEDO = pow(", "	ALPHA = .26 * smoothstep(1.5, .0, world.y) * smoothstep(.02, .30, face_);\n	ALBEDO = pow(")

## The loose ends of the feathers: the sheet through the middle of each bird, with soft edges.
static func fringe() -> String:
	return duck().replace("render_mode unshaded", "render_mode blend_mix, depth_draw_never, unshaded").replace("	if (alpha < .4) discard;", "	ALPHA = alpha;")

## What was measured on the photos, for the shader.
static func measures() -> Dictionary:
	var it := {neck = [], bend = [], build = [], face = [], more = []}
	var list := Duck.birds()
	for n in list.size():
		var bird: Dictionary = list[n]
		it.neck.append(Vector4(bird.root[0], bird.root[1], bird.end[0], bird.end[1]))
		it.bend.append(Vector4(bird.start[0], bird.start[1], bird.stop[0], bird.stop[1]))
		it.build.append(Vector4(bird.lean, STAND[n][0], bird.deep, STAND[n][1]))
		it.face.append(Vector4(bird.beak[0][6], bird.beak[0][7], bird.eye[0], bird.eye[1]))
		it.more.append(Vector4(bird.nod, STAND[n][2], STAND[n][3], bird.blink))
	return it

static func trace() -> String:
	return TRACE % [VIEW, CROWD]

## How high the head of a calm duck of size 1 reaches above the ground or the water.
static func crown(kind: int, wet: bool) -> float:
	var bird: Dictionary = Duck.birds()[kind]
	return bird.high + (0.38 * bird.deep - 0.24 if wet else STAND[kind][1]) + 0.62 * bird.deep + 0.04
