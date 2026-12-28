extends RefCounted
## A photographer's studio, worked out in the shader: a large soft window high on the left, a tall
## narrow one behind on the right, a lamp on a rail that slides by, and paper in the mic's color.
## It costs no light and no shadow map.

## A soft cloud lies behind the words. Everything darkens itself there, so that the cloud has no edge.
## `at` is in points of a 1080-line screen, and `box` is the middle of the words and half their size.
const CLOUD := """
float clear(vec2 at, vec4 box, float much) {
	float far = clamp(length(max(abs(at - box.xy) - box.zw, 0.)) / 280., 0., 1.);
	return 1. - much * (1. - far * far * (3. - 2. * far));
}
"""
const STUDIO := """
uniform vec4 cloud; uniform float veil;
uniform mat4 room;        // From the world to this plinth's own studio. Its z axis points at the eye.
uniform vec3 eye; uniform vec3 ground; uniform vec3 tone; uniform float key; uniform float rail; uniform vec4 pane;
const vec3 KEY = vec3(-.52, .66, .54);
float window(vec3 p, vec3 r, vec3 c, vec3 n, vec3 u, vec2 half_, float soft) {
	float d = dot(r, n);
	if (d < .02) return 0.;
	vec3 h = p + r * (dot(c - p, n) / d) - c;
	vec2 e = smoothstep(half_ + soft, half_ - soft, abs(vec2(dot(h, u), dot(h, cross(n, u)))));
	return e.x * e.y;
}
vec3 lit(vec3 base, vec3 p, vec3 n, vec3 v, float gloss) {
	vec3 r = reflect(-v, n);
	float nv = max(dot(n, v), 0.);
	float f = .05 + .7 * pow(1. - nv, 5.);
	float d = max(dot(n, KEY) * .72 + .28, 0.); d *= d * (1.3 - .11 * length(p - KEY * 2.));
	float soft = mix(2.4, .5, gloss);
	float a = window(p, r, KEY * 9., KEY, vec3(.72, .0, .694), vec2(4.2, 2.6), soft);
#RIM
	float c = window(p, r, vec3(rail, 7., 5.), vec3(0., .81, .58), vec3(1., 0., 0.), vec2(.55, 6.), soft * .5);
	vec3 paper = tone * mix(.12, .95, smoothstep(-.5, .6, r.y));
	vec3 out_ = base * (vec3(1., .97, .92) * d * key * 1.25 + .07 + tone * (.05 + .22 * max(-n.y, 0.)));
	out_ += vec3(1., .98, .95) * (a * 1.5 * key + b * 1.5 + c * 1.1 * key) * (f + .13 * gloss);
	out_ += paper * f * .6;
	out_ += mix(tone, vec3(1.), .45) * pow(1. - nv, 3.) * smoothstep(.0, 1., n.x * .7 + n.y * .5) * .55;
	return out_;
}
"""
const PLACE := """
uniform vec3 foot; uniform vec3 up; uniform mat3 flat_; uniform vec3 disc[2];  // Each floor: where it is and half its width.
varying vec3 p; varying vec3 n;
"""
const RIM := "\tfloat b = window(p, r, vec3(8., 2.5, -3.), normalize(vec3(8., 1., -3.)), vec3(0., 1., 0.), vec2(6., .7), soft * .6);"
const PANE := """if (SCREEN_UV.y < pane.y || SCREEN_UV.y > pane.w || SCREEN_UV.x < pane.x || SCREEN_UV.x > pane.z) discard;
	float open_ = pow(clear(SCREEN_UV * VIEWPORT_SIZE * 1080. / VIEWPORT_SIZE.y, cloud, veil), 2.2);"""
const BODY := """shader_type spatial;
render_mode unshaded, world_vertex_coords, fog_disabled, %s;
uniform sampler2D labels : source_color, filter_linear_mipmap;
uniform float beat; uniform float ripple; uniform float typing; uniform float burst;
uniform float level; uniform float power; uniform vec3 spill; uniform vec3 mouth;
varying float down;
varying flat float part;
float h1(float x) { return fract(sin(x * 78.233) * 43758.5); }
void vertex() {
	down = 0.; part = UV2.x;
	if (part > -.5 && part < 50.) {
		float a = fract(beat) * 1.7 - .25 - part;
		float b = abs(part - .6) - burst * 1.3;
		down = max(ripple * exp(-a * a * 55.), step(.01, burst) * (1. - burst) * exp(-b * b * 50.));
		down = max(down, typing * step(.86, h1(floor(beat * 2.) + part * 17.)) * smoothstep(1., .5, fract(beat * 2.)));
		VERTEX -= MODEL_MATRIX[1].xyz * down * .07;
	}
	p = (room * vec4(VERTEX, 1.)).xyz;
	n = mat3(room) * NORMAL;
#MIRROR
}
void fragment() {
	#PANE
	vec3 base = COLOR.rgb;
	if (base.r > .99 && base.g < .01 && base.b > .99) base = tone; else base = pow(base, vec3(2.2));
	float lum = dot(base, vec3(.3, .6, .1));
	vec4 print = texture(labels, UV);
	base = mix(base, lum > .30 ? vec3(.02) : vec3(.72, .70, .64), print.a * .92);
	base *= mix(part > -.5 && part < 50. ? .22 : .72, 1., smoothstep(0., .8, UV2.y));
	if (part < -1.5) {  // Where the two halves of the case meet.
		float far = UV2.y - .5;
		float thin = max(fwidth(UV2.y), .012);
		base *= 1. - .8 * smoothstep(thin * 1.6, thin * .6, abs(far));
		base += .10 * smoothstep(thin, 0., abs(far + thin * 2.));
	}
	vec3 at_eye = eye;
#CLIP
	vec3 c = lit(base, p, normalize(n), normalize(at_eye - p), COLOR.a);
	vec3 to_mouth = mouth - p;
	c += (base + .02) * spill * exp(-length(to_mouth) * .8) * (dot(normalize(n), normalize(to_mouth)) * .5 + .5);
	c = c * (1. + down * .8) + tone * down * .22;
	if (part >= 100.) {
		float k = part - 100.;
		float on = k < 1. ? power : k < 2. ? step(.5, fract(beat * 2.)) * power : step((k - 9.5) / 8., level);
		c = mix(c, pow(COLOR.rgb, vec3(2.2)) * 3., on);
	}
#FADE
	ALBEDO = c * open_;
}"""
## The machine again, upside down in the polish of the plinth.
const MIRROR := {
	"#MIRROR": "\tVERTEX -= up * dot(VERTEX - foot, up) * 2.;",
	"#CLIP": """	at_eye = eye - ground * dot(eye, ground) * 2.;
	vec3 seen = p - ground * dot(p, ground) * 2.;
	vec3 hit = eye + (seen - eye) * dot(eye, ground) / dot(eye - seen, ground);
	vec2 down_ = (flat_ * hit).xz;
	if (dot(p, ground) < 0. || (length(down_ - disc[0].xy) > disc[0].z && length(down_ - disc[1].xy) > disc[1].z)) discard;""",
	"#FADE": "\tc *= exp(-dot(p, ground) * .55);",
}
const PLAIN := {"#MIRROR": "", "#CLIP": "", "#FADE": ""}

const GLASS := """shader_type spatial;
render_mode unshaded, world_vertex_coords, fog_disabled, %s;
uniform sampler2D live : filter_linear, repeat_disable;
uniform vec4 crop; uniform vec3 ink; uniform vec3 paper; uniform float back; uniform float power; uniform float lamp;
void vertex() {
	p = (room * vec4(VERTEX, 1.)).xyz;
	n = mat3(room) * NORMAL;
#MIRROR
}
float dot_at(vec2 g, vec2 w) {
	vec2 s = floor(g + .5);
	return texture(live, (s + clamp((g - s) / w, -.5, .5)) / vec2(textureSize(live, 0))).r;
}
void fragment() {
	#PANE
	vec2 g = crop.xy + UV * crop.zw;
	vec2 w = max(fwidth(g), vec2(.001));
	float on = dot_at(g, w);
	vec2 cell = abs(fract(g) - .5);
	float grid = smoothstep(.5, .36, max(cell.x, cell.y));
	grid = mix(grid, .85, smoothstep(.12, .4, w.x));
	vec2 q = UV - .5;
	vec3 c;
	if (back > .5) {  // Light comes from outside, and each dot throws a shadow on the back of the glass.
		float under = dot_at(g - vec2(.5, .6), w);
		// The voice switches a light on behind the dots.
		c = mix(paper * (.55 + .45 * key), vec3(.50, .92, .42) * (.75 + .5 * lamp), lamp) * (1. - .22 * under) * (1. - .05 * grid);
		c = mix(c, ink, on * mix(grid, 1., .5) * .96);
	} else {
		float halo = 0.;
		for (int k = 0; k < 6; k++) { float a = float(k) * 1.047; halo += dot_at(g + vec2(cos(a), sin(a)) * 1.7, w * 2.); }
		c = paper + ink * (on * grid * 1.9 + halo * .06 + .035) * mix(.12, 1., power);
		c *= 1. - 1.1 * dot(q, q);
	}
	c *= smoothstep(.5, .485, abs(q.x)) * smoothstep(.5, .48, abs(q.y)) * .75 + .25;
	vec3 at_eye = eye;
#CLIP
	c += lit(vec3(0.), p, normalize(n), normalize(at_eye - p), .92) * .4;
#FADE
	// A pale panel goes darker still behind the words, so that they read as well as on a dark one.
	ALBEDO = c * open_ * (back > .5 ? pow(open_, .55) : 1.);
}"""
const PLINTH := """shader_type spatial;
render_mode unshaded, world_vertex_coords, fog_disabled;
uniform vec2 middle; uniform float wide; uniform float turn; uniform float full; uniform float level; uniform float beat; uniform float joy;
uniform vec4 stand[2];  // What stands on it: half its width and depth, its turn, its height.
uniform vec2 spot[2]; uniform vec3 glow[2];  // Where it is, and the light of its screen on the floor.
void vertex() {
	p = (room * vec4(VERTEX, 1.)).xyz;
	n = mat3(room) * NORMAL;
}
void fragment() {
	#PANE
	vec3 q = flat_ * p;     // Seen from above.
	vec2 on_floor = q.xz;
	q.xz -= middle;
	vec3 m = normalize(n);
	vec3 base = tone * .30;
	float a = atan(q.x, q.z);
	float r = length(q.xz);
	if (q.y > -.02) {
		float shade = 0.;
		for (int k = 0; k < 2; k++) {
			float high = stand[k].w;
			float c = cos(stand[k].z); float s = sin(stand[k].z);
			vec2 o = on_floor - spot[k] - vec2(.35, .12) * (high + .25);
			vec2 h = abs(vec2(o.x * c - o.y * s, o.x * s + o.y * c)) - stand[k].xy + .2;
			float far = length(max(h, 0.)) - .2 + min(max(h.x, h.y), 0.);
			float soft = .32 + high * 1.1;
			shade = max(shade, smoothstep(soft, -soft * .7, far) / (1. + high * .6) * step(.01, stand[k].x));
		}
		// Marks around the edge, as on a record deck, so that the turning shows.
		float cell = fract((a + turn) / 6.28318 * 72.) - .5;
		float w = fwidth(r);
		float mark = smoothstep(.30, .22, abs(cell)) * smoothstep(.05 + w, .05, abs(r - wide + .2));
		float round_ = abs(a) / 3.14159;  // They light up from the front to the back as the turn comes nearer.
		base = mix(base, mix(tone * 1.2 + .1, vec3(2.6), step(round_, max(full, level * .8)) * step(.001, full + level)), mark * .8);
		vec3 lit_ = lit(base, p, m, normalize(eye - p), .55);
		ALBEDO = lit_ * (1. - .82 * shade) + tone * joy * exp(-abs(r - (1. - joy) * wide) * 3.) * 1.6;
		for (int k = 0; k < 2; k++) {
			vec2 o = on_floor - spot[k] - vec2(sin(stand[k].z), cos(stand[k].z)) * (stand[k].y + .7);
			ALBEDO += glow[k] * exp(-dot(o, o) * .9);
		}
		ALBEDO *= open_;
		ALPHA = mix(.74, .9, shade);
	} else {
		vec3 c = lit(base, p, m, normalize(eye - p), .8);
		// A ring of lamps. They close in on the front as the turn comes nearer, and then show the voice.
		float n_ = floor(wide * 20.);
		float at = a / 6.28318 * n_;
		float near = 1. - abs(floor(at) + .5) / n_ * 2.;
		vec2 h = abs(vec2(fract(at) - .5, (q.y + .30) * n_ / 6.28318 / wide)) - vec2(.24, .30);
		float bulb = smoothstep(.12, .02, length(max(h, 0.)));
		float on = max(step(near, .42 + .6 * full) * step(.001, full), step(1. - level * .62, near));
		on = max(on, joy * step(.5, fract((floor(at) + floor(beat * 4.)) * .25)));
		c = mix(c, mix(tone * .12, mix(tone, vec3(1.), .38) * 1.5, on), bulb);
		c += tone * on * smoothstep(.34, .0, abs(q.y + .30)) * .25;
		ALBEDO = c * smoothstep(-.9, -.3, q.y) * open_;
	}
}"""

## The strip of a machine that prints. `at` is across it, -1 to 1, and along it from the mouth.
const PAPER := """shader_type spatial;
render_mode unshaded, world_vertex_coords, fog_disabled, cull_disabled;
uniform vec2 path[18]; uniform vec3 size; uniform float rows[40]; uniform vec2 run; uniform float loose; uniform float wave;
varying vec2 at;
void vertex() {
	at = vec2(UV.x * 2. - 1., UV.y * run.x);
	float k = at.y / size.y * 17.;
	int i = clamp(int(k), 0, 16);
	vec2 way = mix(path[i], path[i + 1], k - float(i));
	vec2 along = mix(path[min(i + 1, 17)] - path[max(i - 1, 0)], path[min(i + 2, 17)] - path[i], k - float(i));
	float t = at.y - run.x * .5;
	way = mix(way, vec2(1.1 + t, -.3 + .2 * sin(t * 2.6 - wave)), loose);
	along = normalize(mix(normalize(along), vec2(1., .52 * cos(t * 2.6 - wave)), loose));
	VERTEX = (MODEL_MATRIX * vec4(at.x * size.x * .5, way.y, way.x, 1.)).xyz;
	p = (room * vec4(VERTEX, 1.)).xyz;
	n = mat3(room) * mat3(MODEL_MATRIX) * vec3(0., along.x, -along.y);
}
void fragment() {
	#PANE
	float teeth = .07 * abs(fract(at.x * 5.) - .5) * 2.;
	if (at.y > run.x - teeth || at.y < teeth * step(.0005, loose)) discard;
	vec3 to_eye = normalize(eye - p);
	vec3 m = normalize(n);
	vec3 base = vec3(.86, .82, .72);
	if (dot(m, to_eye) < 0.) m = -m; else {  // Only one side is printed.
		float u = (run.y - at.y) / size.z;
		float loud = rows[clamp(int(floor(run.y / size.z)) - int(floor(u)), 0, 39)];
		loud = .04 + .80 * loud * (.62 + .38 * sin(floor(u) * 2.4 + 2. * sin(floor(u) * .7)));
		vec2 w = fwidth(vec2(at.x, u)) * .7;
		float bar = smoothstep(loud + w.x, loud - w.x, abs(at.x)) * smoothstep(.36 + w.y, .36 - w.y, abs(fract(u) - .5));
		base = mix(base, tone * .42, bar);
	}
	ALBEDO = lit(base, p, m, to_eye, .1) * open_;
}"""

static var _shaders := {}

static func rgb(c: Color) -> Vector3:
	return Vector3(c.r, c.g, c.b)

static func solid(parent: Node3D, mesh: Mesh, look: Material) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	it.material_override = look
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	if parent:
		parent.add_child(it)
	return it

## A material of a kind, or the same one for the mirror image.
static func paint(kind: String, mirrored := false) -> ShaderMaterial:
	var look := ShaderMaterial.new()
	look.set_meta("kind", [kind, mirrored])
	refine(look, true)
	return look

## With every lamp, or for a small window without the narrow one behind.
static func refine(look: ShaderMaterial, fine: bool) -> void:
	var kind: Array = look.get_meta("kind")
	look.shader = _shader(kind[0], kind[1], fine)

static func _shader(kind: String, mirrored: bool, fine: bool) -> Shader:
	var name_ := [kind, mirrored, fine]
	if not _shaders.has(name_):
		var code: String = {body = BODY, glass = GLASS, plinth = PLINTH, paper = PAPER}[kind]
		if kind in ["body", "glass"]:
			code = code % ("cull_front" if mirrored else "cull_back")
			var changes: Dictionary = MIRROR if mirrored else PLAIN
			for mark in changes:
				code = code.replace(mark, changes[mark])
		var head := code.find(";", code.find("render_mode")) + 1
		code = code.replace("#PANE", PANE)
		_shaders[name_] = Shader.new()
		_shaders[name_].code = code.substr(0, head) + CLOUD + STUDIO.replace("#RIM", RIM if fine else "\tfloat b = 0.;") + PLACE + code.substr(head)
	return _shaders[name_]
