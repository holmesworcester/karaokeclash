extends Object
## The GIFs themselves: five small pictures that move to the song, each a shader over cut-out photographs.
## A scene answers with a grey from 0 to 1. What it is colored with, and in how few colors, is the same for all.

const HEAD := """shader_type canvas_item;
render_mode unshaded, blend_disabled;
uniform sampler2D one : filter_linear_mipmap, repeat_disable;
uniform sampler2D two : filter_linear_mipmap, repeat_disable;
uniform sampler2D three : filter_linear_mipmap, repeat_disable;
uniform float t;        // Seconds,
uniform float beat;     // beats, and
uniform float go;       // the same beats, but each one is a push that settles.
uniform float pulse;    // 1 on the beat, falling.
uniform vec2 voice;     // How loud: now, and a moment ago.
uniform float heat;     // 0 at rest to 1 while singing.
uniform vec3 hit;       // The last word that landed: how fresh it is, and where in the picture.
uniform float held;     // 1 on a long note, falling.
uniform float won;      // 1 at the end of a good line, falling, and
uniform float prize;    // the thing that stays a while after it, from 0 to 1.
uniform vec3 ink[4];    // From the shadows to the light.
uniform float asp;      // Width over height.
uniform float seed;
uniform float since;    // Beats since this GIF came up.
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float soft(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h1(i), h1(i + vec2(1., 0.)), f.x), mix(h1(i + vec2(0., 1.)), h1(i + vec2(1.)), f.x), f.y);
}
mat2 turn(float a) { float c = cos(a); float s = sin(a); return mat2(vec2(c, s), vec2(-s, c)); }
bool inside(vec2 u) { return u.x > 0. && u.y > 0. && u.x < 1. && u.y < 1.; }
// Falling into a nebula without an end: two copies, and the nearer one always fades out.
float falling(sampler2D pic, vec2 p, float z, vec2 mid) {
	float sum = 0.;
	for (int k = 0; k < 2; k++) {
		float f = fract(z + .5 * float(k));
		vec2 u = mod(mid + turn(.6 * f) * p * mix(.86, .20, f), 2.);
		sum += (1. - abs(2. * f - 1.)) * textureLod(pic, 1. - abs(u - 1.), 1.5 - 1.5 * f).r;
	}
	return sum;
}
"""
const TAIL := """
float bayer(vec2 p) {
	int y = int(p.y) & 3;
	int x = (int(p.x) & 3) ^ y;
	return (float(((x & 1) << 3) | ((y & 1) << 2) | (x & 2) | ((y & 2) >> 1)) + .5) / 16.;
}
void fragment() {
	vec2 p = (UV - .5) * vec2(asp, 1.);
	float l = scene(p);
	l *= 1. - .34 * dot(UV - .5, UV - .5) * 2.;
	l += (h1(UV * 311. + fract(t) * 17.) - .5) * .055;
	// A GIF has few colors and mixes the rest from dots.
	l = floor(clamp(l, 0., 1.) * 15. + bayer(FRAGCOORD.xy)) / 15.;
	float k = clamp(l, 0., 1.) * 3.;
	COLOR = vec4(k < 1. ? mix(ink[0], ink[1], k) : k < 2. ? mix(ink[1], ink[2], k - 1.) : mix(ink[2], ink[3], k - 2.), 1.);
}
"""

const CAT := """
const float LIP = .506; const float JAW = .767;
const float BIG = 1.15;   // The star. Its eyes are above the middle line of the words and its mouth is below.
// A cat that sings: x is its grey, y how solid it is. `open` lowers its jaw.
vec2 cat(vec2 q, float high, float open) {
	vec2 u = q / (high * vec2(.884, 1.)) + vec2(.44, .44);
	float low = LIP + (JAW - LIP) * open;
	if (u.y > LIP) u.y = u.y < low ? LIP + (u.y - LIP) / max(open, .01) : JAW + (u.y - low) / max(.02, 1.02 - low) * (1.02 - JAW);
	if (!inside(u)) return vec2(0.);
	vec4 c = texture(one, u);
	return vec2(c.r, c.a);
}
float beam(vec2 p, vec2 from, vec2 way, float w) {
	vec2 d = p - from; float s = dot(d, way);
	float off = abs(dot(d, vec2(-way.y, way.x)));
	return s < 0. ? 0. : exp(-off * off / (w * w)) + .32 * exp(-off / (w * 4.5));
}
float scene(vec2 p) {
	float l = .92 * falling(two, p, go * .025 + t * .012, vec2(.44, .42));
	vec2 r = vec2(atan(p.y, p.x) * 11.5, log(length(p) + .02) * 2.2 - t * .55 - go * .22);
	vec2 cell = floor(r); vec2 f = fract(r) - .5;
	l += step(.80, h1(cell)) * smoothstep(.10, .0, abs(f.x) * length(p) * .55) * smoothstep(.5, .1, abs(f.y)) * (.3 + .7 * heat);
	l *= .80;
	// The backing singers come up as the turn comes near.
	for (int k = 3; k >= 0; k--) {
		float side = k % 2 == 0 ? -1. : 1.;
		float far = k > 1 ? 1.30 : .77;
		if (far > asp * .5 + .2) continue;
		float up = smoothstep(.18 + .16 * float(k), .62 + .1 * float(k), heat);
		vec2 q = p - vec2(side * far, .30 + (1. - up) * .75 - .035 * abs(sin(3.1416 * (beat + .25 * float(k)))));
		q.x *= side;
		vec2 c = cat(turn(.10 * sin(1.5708 * beat + float(k))) * q, k > 1 ? .62 : .74, .06 + 1.0 * voice.y);
		l = mix(l, c.x * .74, c.y);
	}
	// The star.
	float sway = sin(1.5708 * beat);
	vec2 q = p - vec2(.02 * sway, -.075 + .022 * pulse);
	q = turn(-.075 * sway * (.4 + .6 * heat)) * (q - vec2(0., .6)) + vec2(0., .6);
	q *= vec2(1. - .04 * pulse, 1. + .05 * pulse);
	float open = .05 + 1.12 * voice.x;
	vec2 c = cat(q, BIG, open);
	float halo = cat(q * .93, BIG, open).y;
	l = mix(l, .02, .55 * halo * (1. - c.y));
	l = mix(l, c.x * 1.06, c.y);
	// Its eyes.
	vec2 left = (vec2(.325, .358) - vec2(.44)) * BIG * vec2(.884, 1.); vec2 right = (vec2(.548, .362) - vec2(.44)) * BIG * vec2(.884, 1.);
	float glow = max(hit.x * .55, max(held, won));
	l += glow * (exp(-dot(q - left, q - left) * 420.) + exp(-dot(q - right, q - right) * 420.)) * 1.3;
	float zap = smoothstep(.12, .3, max(held, won));
	if (zap > 0.) {
		float a = .55 + .55 * sin(t * 5.);
		l += zap * (beam(q, left, vec2(-cos(a), sin(a)), .016 * zap) + beam(q, right, vec2(cos(a), sin(a)), .016 * zap));
	}
	return l;
}
"""

const BUST := """
const float HIGH = 1.34;
bool lens(vec2 g) {   // Sunglasses, 24 squares wide.
	vec2 c = floor(g);
	if (c.y < 0. || c.y > 4. || c.x < 0. || c.x > 23.) return false;
	if (c.y < 1.) return true;
	float x = c.x < 12. ? c.x : 23. - c.x;
	return x >= max(1., c.y - 1.) && x <= 10. - max(0., c.y - 2.);
}
float scene(vec2 p) {
	float edge = .20;
	float l = .06 + .30 * smoothstep(-.55, edge, p.y);
	l += .6 * step(.992, h1(floor(p * 125.))) * smoothstep(.1, -.4, p.y) * (.5 + .5 * sin(t * 3. + p.x * 40.));
	// The sun behind blinds that slide down.
	vec2 s = p - vec2(0., -.06); float r = .43 + .018 * pulse;
	float day = smoothstep(r, r - .008, length(s));
	float slit = fract(s.y * 9. - go * .25);
	float thick = clamp((s.y + .16) * 1.25, 0., .8);
	day *= smoothstep(thick - .06, thick + .06, slit) * .96 + .04;
	l = mix(l, mix(1., .58, clamp(s.y / r * .5 + .5, 0., 1.)), day);
	l += .16 * exp(-max(0., length(s) - r) * 7.);
	if (p.y > edge) {   // The floor of the arcade.
		float z = .13 / (p.y - edge + .012);
		vec2 g = vec2(p.x * z * 5.2, z * 1.6 + go * .5);
		vec2 d = abs(fract(g) - .5); vec2 w = fwidth(g);
		float net = max(smoothstep(.5 - max(.03, w.x * 1.2), .5, d.x), smoothstep(.5 - max(.04, w.y * 1.2), .5, d.y));
		l = .07 + net * (.55 + .5 * pulse * heat) * smoothstep(.0, .06, p.y - edge);
	}
	// Marble. It breaks into slabs on the beat and finds itself again.
	vec2 q = p - vec2(.015 * sin(1.5708 * beat), .02 + .012 * sin(t * .9));
	q = turn(.03 * sin(.7854 * beat)) * q;
	float slab = floor((q.y + .5) * 7. + .3 * floor(beat));
	float slip = (h1(vec2(slab, floor(beat) + seed)) - .5) * step(.45, h1(vec2(slab + 3., floor(beat))));
	q.x += slip * (.16 * pulse * heat + .30 * hit.x);
	vec2 u = q / (HIGH * vec2(.6534, 1.)) + vec2(.555, .395);
	// The jaw of a puppet.
	float drop = .062 * voice.x;
	float dark = 0.;
	float x = u.x - .566;
	if (abs(x) < .082 && u.y > .4165 && u.y < .520 - 2.4 * x * x + drop) {
		if (u.y < .4165 + drop) dark = 1.; else { dark = .6 * smoothstep(.076, .082, abs(x)) * smoothstep(.004, .02, drop); u.y -= drop; }
	}
	vec4 c = inside(u) ? texture(one, u) : vec4(0.);
	float shade = inside(u - vec2(.03, .0)) ? texture(one, u - vec2(.045, .0)).a : 0.;
	l *= 1. - .5 * shade * (1. - c.a);
	float teeth = step(u.y, .4165 + .011) * step(abs(x), .052) * step(.018, drop);
	l = mix(l, mix(c.r * .98, mix(.03, .8, teeth), dark), c.a);
	// Deal with it.
	vec2 g = (u - vec2(.352, .236 - .75 * (1. - prize))) / vec2(.0172, .0113);
	if (prize > .01 && lens(g)) {
		vec2 k = floor(g); float m = mod(k.x, 12.);
		l = (m == 3. && k.y == 1.) || (m == 4. && k.y == 2.) || (m == 5. && k.y == 1.) || (m == 6. && k.y == 2.) ? 1. : .02;
	}
	return l;
}
"""

const PINES := """
float tri(vec2 p, float r) {   // How far outside a triangle.
	const float k = 1.7320508;
	p.y = -p.y;
	p.x = abs(p.x) - r; p.y = p.y + r / k;
	if (p.x + k * p.y > 0.) p = vec2(p.x - k * p.y, -k * p.x - p.y) / 2.;
	p.x -= clamp(p.x, -2. * r, 0.);
	return -length(p) * sign(p.y);
}
float line(float d, float w) { return smoothstep(w + .006, w, abs(d)); }
float scene(vec2 p) {
	vec2 u = vec2(p.x / 2.16 * .86 + .5 + .02 * sin(t * .13), p.y * .59 + .60);
	float wood = texture(one, clamp(u, 0., 1.)).r;
	float air = smoothstep(.10, .55, wood);
	float mist = soft(p * vec2(1.6, 4.) + vec2(t * .16, seed)) * .6 + soft(p * vec2(3.4, 7.) - vec2(t * .23, 0.)) * .4;
	float l = wood * mix(.16, .60, smoothstep(-.6, .28, p.y));
	l += .55 * step(.993, h1(floor(p * 125. + 3.))) * smoothstep(.0, -.4, p.y) * air;
	// It turns a third of the way round on every bar, so it always comes back to itself.
	float bar = beat / 4.; float f = fract(bar);
	float way = floor(bar) + 1. - pow(1. - f, 5.) ;
	vec2 q = turn(2.0944 * way + 6.2832 * (1. - pow(1. - prize, 2.)) * step(.001, won)) * (p - vec2(0., -.045));
	float r = .405 + .02 * pulse + .035 * voice.x;
	float d = tri(q, r);
	float sky = falling(two, p, go * .02 + t * .010, vec2(.44, .42));
	float in_ = smoothstep(.004, -.004, d) * air;
	l = mix(l, min(1., smoothstep(.16, .95, sky) * (1.0 + .5 * voice.x + .9 * won) + .10), in_);
	// What is sung goes out through the fog.
	for (int k = 0; k < 4; k++) {
		float a = fract(beat / 4. + float(k) / 4.);
		l += line(tri(q, r + .05 + a * 1.1), .004 + .010 * voice.x) * (1. - a) * (.10 + .9 * heat * voice.x) * air;
	}
	l = mix(l, .74, (mist * .62 - .08) * smoothstep(-.12, .22, p.y) * smoothstep(.52, .20, p.y) * (1. - .55 * in_));
	l = max(l, line(d, .0075) * (.35 + .65 * air));
	l = max(l, .8 * line(tri(q, r - .045), .0022) * air);
	return l + .35 * hit.x * in_;
}
"""

const RAIN := """
// Drops that run down the glass: the way each one bends the light, and how much of a drop is here.
vec3 run(vec2 p, float size, float n) {
	vec2 g = p / size; float col = floor(g.x);
	float a = h1(vec2(col, n));
	g.y = g.y / 3.2 - t * (.10 + .16 * a) - a * 7.;
	float row = floor(g.y); float b = h1(vec2(col, row + n));
	vec2 f = vec2(fract(g.x) - .5, fract(g.y));
	float path = (b - .5) * .5 + .07 * sin(f.y * 17. + a * 40.) ;
	float fall = .80 + .12 * sin(t * (1. + b) + b * 40.);
	vec2 d = vec2(f.x - path, (f.y - fall) * 3.2);
	d.y *= d.y > 0. ? 1. : .72;
	float drop = smoothstep(.20, .10, length(d));
	float trail = smoothstep(.13, .05, abs(f.x - path)) * smoothstep(fall, fall - .06, f.y) * smoothstep(.02, .7, f.y);
	vec2 e = vec2(f.x - path, fract(f.y * 11.) - .5) ;
	float bead = smoothstep(.34, .20, length(e * vec2(3.4, 1.))) * smoothstep(fall, fall - .1, f.y) * step(.35, h1(vec2(floor(f.y * 11.), b)));
	return vec3((d * drop + e * bead * .5) * step(.3, b), max(max(drop, bead * .8), trail * .45) * step(.3, b));
}
vec3 still(vec2 p, float size) {
	vec2 g = p / size; vec2 i = floor(g); vec2 o = vec2(h1(i + 1.3), h1(i + 7.7));
	vec2 d = fract(g) - .5 - (o - .5) * .55;
	float life = fract(o.x * 9. + t * .10); float r = (.10 + .22 * o.y) * smoothstep(0., .06, life) * smoothstep(1., .5, life);
	float k = smoothstep(r, r * .55, length(d));
	return vec3(d * k * 1.4, k);
}
float heart(vec2 p) {   // How far from the line of a heart, and only as much of it as is drawn.
	float best = 9.; vec2 was = vec2(0., .30);
	for (int k = 1; k <= 26; k++) {
		float a = float(k) / 26.;
		if (a > prize * 1.02) break;
		float s = sin(6.2832 * a);
		vec2 to = vec2(16. * s * s * s, -13. * cos(6.2832 * a) + 5. * cos(12.566 * a) + 2. * cos(18.85 * a) + cos(25.13 * a)) * .0195;
		if (k > 1) { vec2 ab = to - was; vec2 ap = p - was; best = min(best, length(ap - ab * clamp(dot(ap, ab) / dot(ab, ab), 0., 1.))); }
		was = to;
	}
	return best;
}
float lights(vec2 p, float blur) {
	vec2 u = p / vec2(2.16, 1.44) * .94 + vec2(.5 + .012 * sin(t * .3), .47);
	float l = textureLod(one, clamp(u, 0., 1.), blur).r;
	return l * (.72 + .22 * pulse + .85 * voice.x * smoothstep(.45, .8, l));
}
float scene(vec2 p) {
	vec3 a = run(p, .17, 1.); vec3 b = run(p + 4.3, .105, 5.); vec3 c = still(p, .075); vec3 e = still(p + 9.1, .042);
	vec3 w = a.z > b.z ? a : b;
	if (c.z > w.z) w = c;
	if (e.z > w.z) w = e;
	float clear_ = w.z;
	if (prize > .01) clear_ = max(clear_, smoothstep(.040, .026, heart(p - vec2(0., .02)) + .008 * soft(p * 40.)));
	float haze = lights(p, 4.6) * .66 + .13;
	float l = mix(haze, lights(p - w.xy * .55, 1.) * 1.35, clear_);
	l += w.z * smoothstep(.05, .13, dot(w.xy, vec2(-.6, -.8))) * .55;   // The sky in a drop.
	// A word lights another lamp in the street.
	vec2 lamp = (hit.yz - .5) * vec2(asp * .9, .8);
	float r = .06 + .10 * (1. - hit.x);
	l += hit.x * smoothstep(r, r - .02, length(p - lamp + w.xy * .3)) * (.45 + .25 * smoothstep(r - .03, r - .01, length(p - lamp)));
	return l * (1. + .7 * won);
}
"""

const CITY := """
const vec2 FAR = vec2(1.126, .533);   // Where the lanes of the bridge meet.
float scene(vec2 p) {
	float up = 1.94 / asp;
	vec2 u = vec2(p.x / asp + .5, p.y * up + mix(.43, .50, smoothstep(.6, .9, up)));
	u = (u - .5) * .97 + .5 + vec2(.008 * sin(t * .17), 0.);
	vec4 town = texture(one, u);
	float l = town.r;
	// The sky with its moon, and what swims there.
	vec2 m = p - vec2(-.30, -.20);
	vec4 ball = inside(m / .46 + .5) ? texture(three, m / .46 + .5) : vec4(0.);
	float sky = town.r * .62 + .05 + .42 * exp(-max(0., length(m) - .23) * 5.);
	sky += .6 * step(.991, h1(floor(p * 85.))) * smoothstep(.1, -.3, p.y) * (.5 + .5 * sin(t * 2. + p.x * 60.));
	sky = mix(sky, .45 + .62 * ball.r, ball.a);
	l = mix(l, sky, town.a);
	if (town.a < .5 && u.y < .56) {   // Windows, floor by floor, as high as the voice is loud.
		vec2 cell = floor(u * vec2(190., 100.));
		float on = step(h1(cell + floor(t * .7 + h1(cell) * 5.) * .37), .45 + 1.1 * voice.x * smoothstep(.02 , .50, voice.x + u.y - .1) + .5 * won);
		l = mix(l, l * (.30 + 1.35 * on), smoothstep(.22, .40, l));
	}
	vec2 at_ = vec2(u.x * 1200., u.y * 618.75 + 81.25);
	if (at_.y > 850. - .3645 * (at_.x - 130.)) {   // Cars, or what a long exposure leaves of them.
		vec2 d = (u - FAR) * vec2(1200., 618.75);
		float run = fract(log(length(d)) * 1.5 - go * .28 - 2.5 * soft(vec2(atan(d.y, d.x) * 26., 4.)));
		l = mix(l * .8, l * (.22 + 1.55 * pow(run, 2.5)), smoothstep(.30, .55, l));
	}
	// The whale swims over the roofs, one stroke to a bar.
	float trip = fract(.16 + since / 22.);
	float side = asp * .5 + .78;
	vec2 q = p - vec2(mix(-side, side, trip), -.02 - .10 * sin(trip * 6.2832) - .02 * voice.x);
	q = turn(.30 + .18 * cos(trip * 6.2832) - .5 * won) * q;
	vec2 size = 1.02 * vec2(1.616, 1.);
	vec2 w = q / size + .5;
	float tail = pow(1. - clamp(w.x, 0., 1.), 1.4);
	w.y += (.075 + .05 * voice.x) * sin(w.x * 4.2 - beat * 1.5708) * tail - .02 * sin(beat * 1.5708) * w.x;
	vec2 under = w - vec2(.02, .09);
	if (inside(under)) l *= 1. - .55 * textureLod(two, under, 4.).a;
	if (inside(w)) { vec4 c = texture(two, w); l = mix(l, c.r * 1.25 + .14 + (.10 * voice.x + .3 * hit.x) * c.r, c.a); }
	// Its song, in rings from its mouth.
	float r = length(q - vec2(.44, -.42) * size);
	l += smoothstep(.13, .0, abs(fract(r * 4.5 - t * 1.6) - .5)) * exp(-r * 2.6) * voice.x * step(.03, r);
	return l * (.94 + .10 * pulse);
}
"""

## Each scene: its code and its photographs.
const ALL := {
	cat = [CAT, ["cat", "nebula"]],
	bust = [BUST, ["bust"]],
	pines = [PINES, ["pines", "nebula"]],
	rain = [RAIN, ["bokeh"]],
	city = [CITY, ["city", "whale", "moon"]],
}

static var _shaders := {}
static var _plates := {}

static func plate(name_: String) -> ImageTexture:
	if not _plates.has(name_):
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/tumblr/%s.webp" % name_))
		it.generate_mipmaps()
		_plates[name_] = ImageTexture.create_from_image(it)
	return _plates[name_]

static func look(name_: String) -> ShaderMaterial:
	if not _shaders.has(name_):
		_shaders[name_] = Shader.new()
		_shaders[name_].code = HEAD + ALL[name_][0] + TAIL
	var it := ShaderMaterial.new()
	it.shader = _shaders[name_]
	var slots := ["one", "two", "three"]
	for n in ALL[name_][1].size():
		it.set_shader_parameter(slots[n], plate(ALL[name_][1][n]))
	return it
