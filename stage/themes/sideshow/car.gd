extends RefCounted
## Cars. A body is a rounded block that is bent into shape along its length, and its shader cuts out the
## arches and the cabin and paints on what is only a line: doors, lamps, the grille. The rest is solid:
## seats, dash, wheels, pipes. The nose is at -z, and a unit is a metre.

const Solids := preload("res://themes/sideshow/solids.gd")
enum { PAINT, TRIM, CHROME, LEATHER, RUBBER, RIM, CANVAS, WHITE_LAMP, RED_LAMP, DISC, CALIPER, SKIN, DARK }
const ROLLS := 0.36         ## The radius of a wheel.

## Each kind of car: half its size, where its axles are, and how it runs from nose to tail, as [z, height].
const KINDS := {
	convertible = {half = Vector2(0.965, 2.36), axles = Vector2(-1.42, 1.36), edge = 5.5, roof = [], open = true, lamps = 0,
		top = [[-2.4, 0.74], [-2.1, 0.79], [-1.42, 0.855], [-0.7, 0.925], [0.0, 0.93], [0.7, 0.945], [1.36, 1.0], [2.0, 1.0], [2.4, 0.985]],
		low = [[-2.4, 0.13], [-1.9, 0.07], [0.0, 0.06], [1.8, 0.09], [2.4, 0.24]],
		wide = [[-2.4, 0.93], [-1.42, 0.985], [-0.5, 0.945], [0.35, 0.94], [1.36, 1.0], [2.4, 0.93]]},
	coupe = {half = Vector2(0.95, 2.34), axles = Vector2(-1.40, 1.36), edge = 5.0, roof = [Vector3(0.70, 0.27, 1.20), Vector3(0, 1.05, 0.36), 0.62, 0.40], open = false, lamps = 1,
		top = [[-2.4, 0.68], [-2.0, 0.78], [-1.40, 0.86], [-0.7, 0.95], [0.4, 0.96], [1.36, 1.02], [2.0, 1.04], [2.4, 1.0]],
		low = [[-2.4, 0.13], [-1.9, 0.07], [0.0, 0.06], [1.8, 0.09], [2.4, 0.24]],
		wide = [[-2.4, 0.94], [-1.4, 0.985], [-0.3, 0.945], [1.36, 1.0], [2.4, 0.93]]},
	boat = {half = Vector2(0.98, 2.72), axles = Vector2(-1.62, 1.55), edge = 10.0, roof = [Vector3(0.76, 0.27, 1.22), Vector3(0, 1.12, 0.36), 0.40, 0.30], open = false, lamps = 2,
		top = [[-2.8, 0.90], [-1.6, 0.97], [-0.8, 0.99], [1.0, 0.99], [1.9, 0.97], [2.8, 0.90]],
		low = [[-2.8, 0.26], [0.0, 0.20], [2.8, 0.28]],
		wide = [[-2.8, 0.97], [0.0, 1.0], [2.8, 0.97]]},
	wagon = {half = Vector2(0.99, 2.42), axles = Vector2(-1.45, 1.42), edge = 8.0, roof = [Vector3(0.80, 0.36, 1.72), Vector3(0, 1.38, 0.58), 0.42, 0.10], open = false, lamps = 3,
		top = [[-2.5, 1.02], [-1.6, 1.10], [-0.9, 1.14], [2.4, 1.14]],
		low = [[-2.5, 0.38], [0.0, 0.32], [2.5, 0.40]],
		wide = [[-2.5, 0.96], [0.0, 1.0], [2.5, 0.97]]},
}

const LOOK := """shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
uniform vec4 axles;            // Where the arches are along the car, how wide they are and how high.
uniform vec4 hole;             // The cabin of an open car: its middle, half its width and its length.
uniform float lamps;
uniform float shine = 1.;      // How bright its lamps are.
uniform float brake = 0.;
uniform vec3 cabin;
uniform float axles_far;
uniform vec3 coat : source_color = vec3(.5, .02, .4);
uniform vec3 flip : source_color = vec3(.1, .1, .8);
uniform vec3 neon : source_color = vec3(1., .2, .3);
varying vec3 p;
varying vec3 away;
varying flat float made;
varying flat float more;
varying flat vec3 own;
varying flat vec4 mine;       // Many of one kind bring their paint along.
float h1(vec2 a) { a = fract(a * vec2(123.34, 456.21)); a += dot(a, a + 45.32); return fract(a.x * a.y); }
float box(vec2 a, vec2 half_, float r) { vec2 d = abs(a) - half_ + r; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r; }
float ink(float d, float w) { float f = fwidth(d) * .8 + .0001; return smoothstep(w + f, w - f, abs(d)) * clamp(w / f * 1.4, .25, 1.); }
float fill(float d) { float f = fwidth(d) * .7 + .0001; return smoothstep(f, -f, d); }
void vertex() {
	p = VERTEX;
	away = NORMAL;
	made = floor(UV2.x + .5);
	more = UV2.y;
	own = COLOR.rgb;
	mine = INSTANCE_CUSTOM;
}
"""

## Paint first: what is cut away, then the lines, then the lamps.
const BODY := """
	vec2 side = vec2(p.z, p.y);
	if (abs(p.x) > .5 && min(length(side - vec2(axles.x, axles.w)), length(side - vec2(axles.y, axles.w))) < axles.z) discard;
	if (hole.y > 0. && p.y > .74 && box(vec2(p.x, p.z - hole.x), hole.yz, .16) < 0.) discard;
	vec3 n = normalize(away);
	float facing = clamp(dot(NORMAL, VIEW), 0., 1.);
	float up = smoothstep(.45, .7, n.y);
	float flank = smoothstep(.5, .75, abs(n.x));
	// Candy: a deep color that turns into another one at the edges, over flakes.
	vec3 c = mix(flip_, coat_, smoothstep(.1, .85, facing));
	float flake = h1(floor(p.xz * 420.) + floor(p.y * 420.));
	c *= .82 + .5 * flake * flake;
	METALLIC = .62; ROUGHNESS = .30 - .06 * flake; CLEARCOAT = 1.; CLEARCOAT_ROUGHNESS = .03;
	vec3 glow = vec3(0.);
	float line = 0.; float black = 0.;
	if (lamps < .5) {
		// The convertible. Doors with a cut that leans, a line along the shoulder, a dark sill.
		float door = max(abs(p.z - .10 - .10 * (p.y - .5)) - .62, .27 - p.y);
		line = flank * ink(door, .0035) * step(p.y, .93);
		line = max(line, up * ink(abs(p.x) - .70 - .06 * (p.z + 1.), .0035) * step(p.z, -.78) * step(-2.02, p.z));
		line = max(line, up * ink(p.z + .78, .0035) * step(abs(p.x), .72));
		line = max(line, up * ink(box(vec2(p.x, p.z - 2.02), vec2(.70, .27), .06), .0035));
		black = flank * fill(p.y - .235);
		black = max(black, flank * fill(box(vec2(p.z - .93 - .3 * (p.y - .55), p.y - .56), vec2(.10, .085), .05)));   // It breathes behind the door.
		black = max(black, up * fill(box(vec2(abs(p.x) - .34 - .05 * (p.z + 1.4), p.z + 1.25), vec2(.055, .22), .05)) * step(p.z, -.6));
		float handle = flank * fill(box(vec2(p.z - .52, p.y - .735), vec2(.085, .012), .012));
		c = mix(c, vec3(.9), handle);
	} else {
		float rear = lamps > 2.5 ? .95 : lamps > 1.5 ? 1.0 : .62;
		float door = max(abs(p.z - .05) - rear, .30 - p.y);
		line = flank * ink(door, .0045);
		if (lamps > 1.5) line = max(line, flank * ink(p.z - .18, .0045) * step(.3, p.y));
		line = max(line, up * ink(abs(p.x) - .74, .0045) * step(p.z, -.95));
		black = flank * fill(p.y - (lamps > 2.5 ? .46 : .27));
		if (lamps > 1.5 && lamps < 2.5) { float strip = flank * ink(p.y - .62, .014); c = mix(c, vec3(.85), strip); METALLIC = mix(METALLIC, 1., strip); }
	}
	float ahead = smoothstep(.45, .7, -n.z);
	float behind = smoothstep(.45, .7, n.z);
	float x = abs(p.x);
	float nose = step(p.z, -axles_far + .55);
	float tail = step(axles_far - .55, p.z);
	if (lamps < .5) {
		// A wide dark mouth, slits for eyes that sweep up and back, and a bar of red across the tail.
		float mouth = box(vec2(p.x, p.y - .375), vec2(.66 - .5 * (p.y - .375), .115), .05);
		float mesh_ = smoothstep(.30, .12, length(fract(vec2(p.x + p.y * .5, p.y) * 34.) - .5));
		black = max(black, nose * max(ahead, .0) * fill(mouth));
		c = mix(c, vec3(.05), 0.);
		float eye = box(vec2(x - .665, p.y - .605 - .16 * (x - .66)), vec2(.215, .040), .02);
		float in_eye = nose * fill(eye);
		black = max(black, nose * fill(eye - .018));
		float brow = nose * fill(box(vec2(x - .665, p.y - .628 - .16 * (x - .66)), vec2(.205, .010), .008));
		float bulbs = in_eye * smoothstep(.034, .020, length(vec2(mod(x - .47, .105) - .0525, p.y - .592 - .16 * (x - .66))));
		glow += vec3(.80, .90, 1.) * (brow * 2.6 + bulbs * 5.) * shine;
		glow += mix(vec3(.02), vec3(.0), mesh_) * nose * fill(mouth);
		float bar_ = tail * fill(box(vec2(p.x, p.y - .80), vec2(.90, .026), .02));
		float ends = tail * fill(box(vec2(x - .66, p.y - .80), vec2(.225, .046), .02));
		float ribs = .55 + .45 * step(.25, fract(x * 14.));
		black = max(black, tail * fill(box(vec2(p.x, p.y - .80), vec2(.94, .066), .03)));
		glow += vec3(1., .0, .012) * (bar_ * .9 + ends * ribs * (1.1 + 2.2 * brake)) * (.5 + .5 * shine);
		black = max(black, tail * fill(p.y - .44) * step(.0, n.z + .4));
	} else {
		float high_ = lamps > 2.5 ? .86 : lamps > 1.5 ? .745 : .66;
		vec2 at_ = vec2(x - .70, p.y - high_);
		float eye = lamps > 1.5 && lamps < 2.5 ? box(vec2(abs(x - .70) - .098, at_.y), vec2(.082, .068), .02) : lamps > 2.5 ? length(at_) - .115 : box(at_, vec2(.18, .055), .04);
		black = max(black, nose * ahead * fill(eye - .025));
		glow += vec3(1., .90, .72) * nose * ahead * fill(eye) * 3.4 * shine * (.65 + .35 * smoothstep(.09, .0, abs(at_.y)));
		float mouth = box(vec2(p.x, p.y - high_ + (lamps < 1.5 ? .22 : .0)), vec2(.49, lamps < 1.5 ? .11 : .085), .02);
		float slat = step(.35, fract((lamps > 1.5 ? p.x : p.y) * 24.));
		float in_mouth = nose * ahead * fill(mouth);
		c = mix(c, mix(vec3(.02), vec3(.85), slat * step(1.5, lamps)), in_mouth);
		if (lamps < 1.5) black = max(black, in_mouth);
		float red_ = lamps > 2.5 ? box(vec2(x - .84, p.y - .95), vec2(.055, .18), .02) : box(vec2(x - .62, p.y - high_ - .06), vec2(.26, .055), .02);
		black = max(black, tail * behind * fill(red_ - .015));
		glow += vec3(1., .03, .02) * tail * behind * fill(red_) * (.7 + 2. * brake) * (.6 + .4 * step(.2, fract(x * 11.)));
	}
	// Pressed edges: the light turns sharply over them.
	float edge_ = lamps < .5 ? p.y - .705 - .045 * p.z : lamps < 1.5 ? p.y - .73 - .03 * p.z : 9.;
	float low_ = lamps < 1.5 ? p.y - .33 - .05 * p.z : 9.;
	float lean = sign(edge_) * exp(-abs(edge_) * 26.) * .42 - sign(low_) * exp(-abs(low_) * 30.) * .30;
	float spine = lamps < .5 ? (abs(p.x) - .30 - .05 * (p.z + 1.4)) : 9.;
	vec3 pressed = normalize(n + vec3(0., lean * flank, 0.) + vec3(sign(p.x) * sign(spine) * exp(-abs(spine) * 40.) * .20 * up * step(p.z, -.75), 0., 0.));
	NORMAL = normalize((VIEW_MATRIX * MODEL_MATRIX * vec4(pressed, 0.)).xyz) * (FRONT_FACING ? 1. : -1.);
	c = mix(c, vec3(.012), max(line * .95, black));
	ROUGHNESS = mix(ROUGHNESS, .42, black);
	METALLIC *= 1. - max(line, black);
	CLEARCOAT *= 1. - .7 * max(line, black);
	ALBEDO = c;
	EMISSION = glow;
"""

const ROOF := """
	// A cabin is glass all round, with a painted lid and posts.
	vec3 n = normalize(away);
	float lid = smoothstep(.62, .80, more);
	float post = 0.;
	float along = (p.z - cabin.x) / cabin.y;
	post = max(post, smoothstep(.055, .035, abs(abs(p.x) / max(cabin.z, .01) - .86)) * step(.45, abs(n.z)));
	post = max(post, smoothstep(.04, .025, abs(along - .10)) * step(.6, abs(n.x)));
	post = max(post, smoothstep(.70, .80, abs(along)) * step(.6, abs(n.x)));
	float solid = max(max(lid, post), smoothstep(.10, .04, more));
	float facing = clamp(dot(NORMAL, VIEW), 0., 1.);
	ALBEDO = mix(vec3(.012, .014, .02), mix(flip_, coat_, smoothstep(.1, .85, facing)), solid);
	METALLIC = .6 * solid; ROUGHNESS = mix(.05, .3, solid); CLEARCOAT = solid; CLEARCOAT_ROUGHNESS = .03;
	SPECULAR = .7;
"""

const REST := """
	int kind = int(made);
	if (kind == 0) { %s }
	else if (kind == 11) { %s }
	else if (kind == 12) { ALBEDO = vec3(.003); ROUGHNESS = 1.; SPECULAR = .0; }
	else if (kind == 1) { ALBEDO = vec3(.018); ROUGHNESS = .45; }
	else if (kind == 2) { ALBEDO = vec3(.93, .94, .96); METALLIC = 1.; ROUGHNESS = .08; }
	else if (kind == 3) {
		// Leather, with a quilt stitched into it.
		vec2 q = vec2(p.x + p.y + p.z * .3, p.x - p.y - p.z * .3) * 11.;
		vec2 f = abs(fract(q) - .5);
		float seam = smoothstep(.46, .5, max(f.x, f.y)) * more;
		ALBEDO = own * (1. - .55 * seam) * (abs(p.x) > .755 ? .05 : 1.);
		ROUGHNESS = .42; SPECULAR = .5;
		EMISSION = own * .035 + neon * .05;
	}
	else if (kind == 4) { ALBEDO = vec3(.022); ROUGHNESS = .78; }
	else if (kind == 5) { ALBEDO = own; METALLIC = 1.; ROUGHNESS = .16; }
	else if (kind == 6) { ALBEDO = vec3(.03, .03, .036); ROUGHNESS = .9; }
	else if (kind == 7) { ALBEDO = vec3(.1); EMISSION = own * 3. * shine; }
	else if (kind == 8) { ALBEDO = vec3(.2, .0, .0); EMISSION = vec3(1., .03, .02) * (.8 + 3. * brake); }
	else if (kind == 9) { ALBEDO = vec3(.30); METALLIC = .9; ROUGHNESS = .35; }
	else { ALBEDO = own; ROUGHNESS = .35; EMISSION = own * .12; }
	if (kind != 0 && kind != 11 && !FRONT_FACING) discard;
	if (kind == 0 && !FRONT_FACING) { ALBEDO = vec3(.008); EMISSION = vec3(0.); METALLIC = 0.; ROUGHNESS = .9; CLEARCOAT = 0.; }
"""

static var _shaders := {}
static var _made := {}

## One shader for a car on its own, one for many of a kind, which bring their paint along.
static func shader(many: bool) -> Shader:
	if not _shaders.has(many):
		var it := Shader.new()
		var code := LOOK
		code += "void fragment() {\n"
		code += "	vec3 coat_ = mine.rgb; vec3 flip_ = mix(mine.rgb.gbr, mine.rgb, .5) * .6;\n" if many else "	vec3 coat_ = coat; vec3 flip_ = flip;\n"
		code += REST % [BODY, ROOF] + "}\n"
		it.code = code
		_shaders[many] = it
	return _shaders[many]

static func look(kind: String, many := false) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = shader(many)
	var what: Dictionary = KINDS[kind]
	it.set_shader_parameter("axles", Vector4(what.axles.x, what.axles.y, ROLLS + 0.055, ROLLS + 0.005))
	it.set_shader_parameter("hole", Vector4(0.42, 0.70, 0.98, 0) if what.open else Vector4.ZERO)
	it.set_shader_parameter("lamps", float(what.lamps))
	it.set_shader_parameter("axles_far", what.half.y)
	if what.roof:
		it.set_shader_parameter("cabin", Vector3(what.roof[1].z, what.roof[0].z, what.roof[0].x))
	return it

static func _run(list: Array, z: float) -> float:
	for k in range(1, list.size()):
		if z <= list[k][0] or k == list.size() - 1:
			var t := clampf((z - list[k - 1][0]) / (list[k][0] - list[k - 1][0]), 0.0, 1.0)
			var before: float = list[maxi(k - 2, 0)][1]
			var after: float = list[mini(k + 1, list.size() - 1)][1]
			return cubic_interpolate(list[k - 1][1], list[k][1], before, after, t)
	return list[-1][1]

static func _hill(x: float, wide: float) -> float:
	return exp(-x * x / (wide * wide))

## Where a point of the unit cube ends up on the body.
static func _bend(what: Dictionary, c: Vector3) -> Vector3:
	var a := c.abs()
	var e: float = what.edge
	var q := c / pow(pow(a.x, e) + pow(a.y, e) + pow(a.z, e), 1.0 / e)
	var z: float = q.z * what.half.y
	var front: float = what.axles.x
	var back: float = what.axles.y
	var h := (q.y + 1.0) / 2
	var top := _run(what.top, z)
	var low := _run(what.low, z)
	var x: float = q.x * what.half.x * _run(what.wide, z)
	var sleek: float = what.get("sleek", 1.0 if what.edge < 8 else 0.25)
	# It leans in towards the top and tucks under at the foot.
	x *= 1.0 - (0.10 * smoothstep(0.62, 1.0, h) + 0.075 * smoothstep(0.35, 0.0, h)) * lerpf(0.5, 1.0, sleek)
	# Muscle over the wheels, and a hollow along the door.
	var at_wheel := _hill(z - back, 0.52) + 0.6 * _hill(z - front, 0.45)
	x += signf(q.x) * sleek * absf(q.x) * (0.050 * at_wheel * _hill(h - 0.68, 0.32) - 0.034 * _hill(z - 0.05, 0.75) * _hill(h - 0.42, 0.17))
	var y := lerpf(low, top, h)
	var crest := _hill(absf(q.x) - 0.78, 0.20)
	y += sleek * h * h * (crest * (0.045 * _hill(z - back, 0.60) + 0.050 * _hill(z - front, 0.55)) - 0.02 * (1.0 - absf(q.x)) * _hill(z - back, 0.5))
	y += sleek * h * h * h * 0.022 * _hill(absf(q.x) - 0.28, 0.13) * smoothstep(-0.5, -1.0, z) * smoothstep(-2.3, -1.7, z)   # The bulge in the hood.
	# The nose hangs over its mouth and the tail ends in a lip.
	if z < 0:
		z += smoothstep(0.72, 1.0, -q.z) * (0.16 * smoothstep(0.55, 1.0, h) + 0.09 * smoothstep(0.3, 0.0, h)) * lerpf(0.3, 1.0, sleek)
	else:
		z -= smoothstep(0.80, 1.0, q.z) * (0.13 * _hill(h - 0.35, 0.28) + 0.10 * smoothstep(0.25, 0.0, h)) * sleek
		y += sleek * 0.035 * smoothstep(0.86, 1.0, q.z) * smoothstep(0.8, 1.0, h)
	return Vector3(x, y, z)

static func _shell(s: Solids, what: Dictionary, across: int, up: int, along: int) -> void:
	s.made_of = PAINT
	s.also = 0
	var bend := func(c: Vector3) -> Array:
		var here := _bend(what, c)
		# The way out, from two steps to the side on the same face.
		var u := Vector3.ZERO
		var v := Vector3.ZERO
		if absf(c.y) == 1.0:
			u = Vector3(0, 0, 0.02)
			v = Vector3(0.02, 0, 0) * signf(c.y)
		elif absf(c.x) == 1.0:
			u = Vector3(0, 0.02, 0)
			v = Vector3(0, 0, 0.02) * signf(c.x)
		else:
			u = Vector3(0.02, 0, 0)
			v = Vector3(0, 0.02, 0) * signf(c.z)
		return [here, (_bend(what, c + u) - _bend(what, c - u)).cross(_bend(what, c + v) - _bend(what, c - v)).normalized()]
	s.cube(bend, across, up, along)

## How far out the side of a body is at a height and a place along it.
static func flank(what: Dictionary, y: float, z: float) -> float:
	var c := Vector3(1, 0, clampf(z / what.half.y, -0.98, 0.98))
	for k in 6:
		var got := _bend(what, c)
		c.y = clampf(c.y + (y - got.y) * 2.2, -1, 1)
		c.z = clampf(c.z + (z - got.z) / what.half.y, -0.99, 0.99)
	return _bend(what, c).x

static func _roof(s: Solids, what: Dictionary) -> void:
	if not what.roof:
		return
	s.made_of = SKIN
	var half: Vector3 = what.roof[0]
	var mid: Vector3 = what.roof[1]
	var rake: float = what.roof[2]
	var back: float = what.roof[3]
	var bend := func(c: Vector3) -> Vector3:
		var a := c.abs()
		var q := c / pow(pow(a.x, 9) + pow(a.y, 9) + pow(a.z, 9), 1.0 / 9)
		var h := (q.y + 1) / 2
		var z := q.z * half.z
		z += h * (rake if q.z < 0 else -back) * absf(q.z)
		return mid + Vector3(q.x * half.x * (1.12 - 0.22 * h), q.y * half.y + 0.03 * h * (1 - q.x * q.x), z)
	s.cube(func(c: Vector3) -> Array:
		var u := Vector3(0, 0, 0.02) if absf(c.y) == 1.0 else Vector3(0, 0.02, 0) if absf(c.x) == 1.0 else Vector3(0.02, 0, 0)
		var v := Vector3(0.02, 0, 0) * signf(c.y) if absf(c.y) == 1.0 else Vector3(0, 0, 0.02) * signf(c.x) if absf(c.x) == 1.0 else Vector3(0, 0.02, 0) * signf(c.z)
		var here: Vector3 = bend.call(c)
		s.also = clampf((here.y - mid.y + half.y) / (2 * half.y), 0, 1)
		return [here, (bend.call(c + u) - bend.call(c - u) as Vector3).cross(bend.call(c + v) - bend.call(c - v)).normalized()], 10, 10, 18)

## A wheel, its hub on the origin and its face to +x.
static func wheel(rim: Color, spokes := 10, big := 0.268) -> Solids:
	var s := Solids.new()
	s.made_of = RUBBER
	s.turned(PackedVector2Array([Vector2(0.125, big), Vector2(0.142, big + 0.02), Vector2(0.142, 0.325), Vector2(0.120, 0.352), Vector2(0.09, ROLLS),
		Vector2(-0.09, ROLLS), Vector2(-0.120, 0.352), Vector2(-0.142, 0.325), Vector2(-0.142, 0.24)]), 40)
	s.made_of = RIM
	s.paint = Color(0.92, 0.93, 0.96)
	s.turned(PackedVector2Array([Vector2(0.10, big - 0.028), Vector2(0.135, big - 0.012), Vector2(0.138, big + 0.004), Vector2(0.125, big + 0.004)]), 40)
	s.turned(PackedVector2Array([Vector2(-0.13, big - 0.03), Vector2(0.10, big - 0.028)]), 40)
	s.paint = rim
	for k in spokes:   # In pairs, dished towards the hub.
		var a := TAU * (k / 2) / (spokes / 2) + (0.15 if k % 2 else -0.15)
		var foot := TAU * (k / 2) / (spokes / 2) + (0.24 if k % 2 else -0.24)
		var way := Vector3(0, sin(a), cos(a))
		var from := Vector3(0.045, 0, 0) + Vector3(0, sin(foot), cos(foot)) * 0.055
		var to := Vector3(0.112, 0, 0) + way * (big - 0.02)
		var along := (to - from).normalized()
		var out := (Vector3.RIGHT - along * along.x).normalized()
		s.block((from + to) / 2, Vector3(0.016, 0.017, from.distance_to(to) / 2 + 0.01), 5, Basis(out, along.cross(out), along), 2)
	s.turned(PackedVector2Array([Vector2(0.076, 0.0), Vector2(0.074, 0.045), Vector2(0.062, 0.066), Vector2(0.03, 0.075)]), 20)
	s.made_of = DISC
	s.turned(PackedVector2Array([Vector2(-0.02, 0.10), Vector2(0.012, 0.10), Vector2(0.012, 0.205), Vector2(-0.012, 0.205)]), 32)
	return s

## What does not turn with the wheel.
static func brake_shoe(color: Color) -> Solids:
	var s := Solids.new()
	s.made_of = CALIPER
	s.paint = color
	s.block(Vector3(0.0, 0.06, 0.165), Vector3(0.05, 0.085, 0.042), 5, Basis(Vector3.RIGHT, -0.35), 4)
	return s

static func _arches(s: Solids, what: Dictionary) -> void:
	s.made_of = PAINT
	var roll: float = what.get("roll", ROLLS)
	for side in [-1.0, 1.0]:
		for z in [what.axles.x] if what.get("skirts", false) else [what.axles.x, what.axles.y]:
			var path := PackedVector3Array()
			for k in 19:
				var a := lerpf(-0.18, PI + 0.18, k / 18.0)
				var y: float = roll + 0.005 + sin(a) * (roll + 0.058)
				var at_z: float = z + cos(a) * (roll + 0.058)
				path.append(Vector3(side * (flank(what, y, at_z) - 0.004), y, at_z))
			s.made_of = TRIM
			s.pipe(path, 0.017, 7)

static func _underneath(s: Solids, what: Dictionary) -> void:
	s.made_of = DARK
	var long: float = what.half.y
	s.block(Vector3(0, 0.27, 0), Vector3(0.74, 0.10, long - 0.25), 8, Basis.IDENTITY, 4)
	s.block(Vector3(0, 0.42, what.axles.x + 0.05), Vector3(0.62, 0.24, 0.60), 8, Basis.IDENTITY, 3)
	s.block(Vector3(0, 0.50, what.axles.y + 0.45), Vector3(0.62, 0.27, 0.32), 8, Basis.IDENTITY, 3)

## The hero: a modern four-seater with its top down.
static func convertible() -> ArrayMesh:
	if _made.has("convertible"):
		return _made.convertible
	var what: Dictionary = KINDS.convertible
	var s := Solids.new()
	_shell(s, what, 30, 20, 76)
	_arches(s, what)
	_underneath(s, what)
	s.made_of = TRIM
	# A blade under the chin, sills, and fins at the back between the pipes.
	s.block(Vector3(0, 0.185, -1.98), Vector3(0.84, 0.018, 0.30), 5, Basis.IDENTITY, 8)
	for side in [-1.0, 1.0]:
		s.block(Vector3(side * 0.865, 0.175, -0.03), Vector3(0.05, 0.035, 0.92), 6, Basis.IDENTITY, 4)
	for k in 5:
		s.block(Vector3((k - 2) * 0.17, 0.27, 1.98), Vector3(0.008, 0.085, 0.20), 6, Basis.IDENTITY, 3)
	for x in [-0.66, -0.53, 0.53, 0.66]:
		s.made_of = CHROME
		var pipe := Solids.new()
		pipe.made_of = CHROME
		pipe.turned(PackedVector2Array([Vector2(-0.12, 0.042), Vector2(0.006, 0.046), Vector2(0.0, 0.052), Vector2(-0.20, 0.050)]), 20)
		s.add(pipe, Transform3D(Basis(Vector3.UP, -PI / 2), Vector3(x, 0.33, 2.20)))
	# The lip around the cabin, and the tub in it.
	s.made_of = TRIM
	var rim := PackedVector3Array()
	for k in 64:
		var a := TAU * k / 64
		var x := signf(cos(a)) * pow(absf(cos(a)), 0.32) * 0.705
		var z := 0.42 + signf(sin(a)) * pow(absf(sin(a)), 0.24) * 0.985
		rim.append(Vector3(x, _deck(what, x, z) + 0.004, z))
	s.pipe(rim, 0.024, 8, true)
	s.made_of = LEATHER
	s.also = 0.0
	s.paint = Color(0.10, 0.09, 0.10)
	for side in [-1.0, 1.0]:
		s.block(Vector3(side * 0.722, 0.57, 0.44), Vector3(0.045, 0.27, 0.97), 8, Basis.IDENTITY, 6)
	s.block(Vector3(0, 0.36, 0.42), Vector3(0.80, 0.03, 1.04), 8, Basis.IDENTITY, 3)
	s.block(Vector3(0, 0.60, 1.40), Vector3(0.72, 0.33, 0.06), 8, Basis.IDENTITY, 4)
	# Dash, screen, tunnel and wheel.
	s.block(Vector3(0, 0.78, -0.47), Vector3(0.72, 0.14, 0.17), 4, Basis(Vector3.RIGHT, 0.12), 8)
	s.block(Vector3(0, 0.50, 0.25), Vector3(0.10, 0.12, 0.75), 6, Basis.IDENTITY, 5)
	s.made_of = WHITE_LAMP
	s.paint = Color(0.10, 0.32, 0.42)
	s.block(Vector3(0.02, 0.90, -0.335), Vector3(0.15, 0.075, 0.008), 8, Basis(Vector3.RIGHT, -0.22), 3)
	s.block(Vector3(-0.36, 0.90, -0.345), Vector3(0.13, 0.045, 0.008), 8, Basis(Vector3.RIGHT, -0.22), 3)
	s.made_of = TRIM
	s.pipe(PackedVector3Array([Vector3(-0.36, 0.80, -0.42), Vector3(-0.36, 0.86, -0.22)]), 0.03, 8)
	# Four seats: cushions, backs with wings, and head rests, in pale leather.
	var pale := Color(0.93, 0.86, 0.76)
	for seat in [[-0.37, 0.16, 0.56], [0.37, 0.16, 0.56], [-0.36, 0.98, 0.60], [0.36, 0.98, 0.60]]:
		s.made_of = LEATHER
		s.paint = pale
		s.also = 1.0
		s.block(Vector3(seat[0], seat[2], seat[1]), Vector3(0.245, 0.085, 0.26), 4.5, Basis(Vector3.RIGHT, 0.08), 9)
		s.block(Vector3(seat[0], seat[2] + 0.25, seat[1] + 0.27), Vector3(0.235, 0.29, 0.070), 4.5, Basis(Vector3.RIGHT, 0.20), 9)
		s.also = 0.0
		s.paint = Color(0.62, 0.10, 0.16)
		for side in [-1.0, 1.0]:
			s.block(Vector3(seat[0] + side * 0.215, seat[2] + 0.055, seat[1]), Vector3(0.048, 0.075, 0.25), 3.5, Basis(Vector3.RIGHT, 0.08), 6)
			s.block(Vector3(seat[0] + side * 0.205, seat[2] + 0.24, seat[1] + 0.235), Vector3(0.045, 0.25, 0.075), 3.5, Basis(Vector3.RIGHT, 0.20), 6)
		s.paint = pale
		s.block(Vector3(seat[0], seat[2] + 0.585, seat[1] + 0.355), Vector3(0.12, 0.070, 0.045), 4, Basis(Vector3.RIGHT, 0.12), 6)
	# The top lies folded behind the seats.
	s.made_of = CANVAS
	for k in 3:
		s.block(Vector3(0, 1.005 + 0.012 * k, 1.52 + 0.09 * k), Vector3(0.70 - 0.02 * k, 0.045, 0.085), 4, Basis.IDENTITY, 8)
	# The frame of the windscreen, and mirrors on the doors.
	s.made_of = TRIM
	var frame := PackedVector3Array()
	for p in screen_edge():
		frame.append(p)
	s.pipe(frame, 0.020, 8)
	for side in [-1.0, 1.0]:
		s.made_of = TRIM
		s.pipe(PackedVector3Array([Vector3(side * 0.86, 0.90, -0.40), Vector3(side * 0.98, 0.965, -0.42)]), 0.016, 6)
		s.made_of = PAINT
		s.also = 0.0
		s.made_of = CALIPER
		s.paint = Color(0.02, 0.02, 0.03)
		s.block(Vector3(side * 1.04, 0.99, -0.42), Vector3(0.105, 0.062, 0.06), 3.5, Basis(Vector3.UP, side * 0.15), 7)
	_made.convertible = s.mesh()
	return _made.convertible

## The height of the deck where the cabin was cut out.
static func _deck(what: Dictionary, x: float, z: float) -> float:
	var c := Vector3(x / what.half.x, 1, z / what.half.y)
	for k in 5:
		var got := _bend(what, c)
		c.x = clampf(c.x + (x - got.x) / what.half.x, -1, 1)
		c.z = clampf(c.z + (z - got.z) / what.half.y, -1, 1)
	return _bend(what, c).y

## Up one post, over the top and down the other.
static func screen_edge() -> PackedVector3Array:
	var path := PackedVector3Array()
	for k in 25:
		path.append(screen(lerpf(-1, 1, (k - 2) / 20.0), 1.0) if k > 2 and k < 22 else screen(-1.0 if k <= 2 else 1.0, [0.0, 0.5, 0.92][k if k <= 2 else 24 - k]))
	return path

## The windscreen: from pillar to pillar (-1 to 1) and up from the hood (0 to 1).
static func screen(x: float, h: float) -> Vector3:
	var bow := 1.0 - x * x
	return Vector3(x * lerpf(0.735, 0.585, h), lerpf(0.92, 1.365, h) + 0.025 * bow, lerpf(-0.50, 0.02, h) - lerpf(0.17, 0.07, h) * bow)

static func windscreen() -> ArrayMesh:
	var s := Solids.new()
	for y in 9:
		for x in 25:
			var a := screen(x / 12.0 - 1, y / 8.0)
			var u := screen(x / 12.0 - 1 + 0.02, y / 8.0) - a
			var v := screen(x / 12.0 - 1, y / 8.0 + 0.02) - a
			s.stuff.append(Vector2(x / 24.0, y / 8.0))
			s.points.append(a)
			s.normals.append(v.cross(u).normalized())
			s.colors.append(Color.WHITE)
	s.net(0, 25, 9)
	return s.mesh()

## The wheel in the driver's paws, around the origin, its face to +z.
static func helm() -> ArrayMesh:
	var s := Solids.new()
	s.made_of = TRIM
	var ring := PackedVector3Array()
	for k in 32:
		ring.append(Vector3(cos(TAU * k / 32), sin(TAU * k / 32), 0) * 0.165)
	s.pipe(ring, 0.017, 8, true)
	s.block(Vector3.ZERO, Vector3(0.055, 0.045, 0.022), 4, Basis.IDENTITY, 5)
	s.made_of = CHROME
	for a in [0.0, PI, -PI / 2]:
		s.pipe(PackedVector3Array([Vector3(cos(a), sin(a), 0) * 0.05, Vector3(cos(a), sin(a), 0) * 0.16]), 0.011, 6)
	return s.mesh()

## A car of the crowd, wheels and all.
static func parked(kind: String) -> ArrayMesh:
	if _made.has(kind):
		return _made[kind]
	var what: Dictionary = KINDS[kind]
	var s := Solids.new()
	_shell(s, what, 14, 12, 36)
	_roof(s, what)
	_arches(s, what)
	_underneath(s, what)
	var turn := wheel(Color(0.95, 0.80, 0.42) if kind == "boat" else Color(0.85, 0.87, 0.92), 10, 0.285 if kind == "boat" else 0.268)
	for side in [-1.0, 1.0]:
		for z in [what.axles.x, what.axles.y]:
			s.add(turn, Transform3D(Basis(Vector3.UP, 0.0 if side > 0 else PI), Vector3(side * (what.half.x - 0.125), ROLLS, z)))
	s.made_of = CHROME
	for z in [-what.half.y - 0.0, what.half.y + 0.0]:
		if kind == "boat":
			s.block(Vector3(0, 0.50, z), Vector3(0.93, 0.055, 0.07), 6, Basis.IDENTITY, 6)
	if kind == "wagon":
		s.made_of = TRIM
		for x in [-0.62, 0.62]:
			s.pipe(PackedVector3Array([Vector3(x, 1.80, -0.6), Vector3(x, 1.80, 1.9)]), 0.022, 6)
	_made[kind] = s.mesh()
	return _made[kind]
