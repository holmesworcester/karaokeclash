extends MultiMeshInstance2D
## The chalk horse. Asleep it lies in the hill as it was cut three thousand years ago. Awake, the same loose strokes
## gallop, and their ends blow away as snow. The strokes bend in the shader, so a stride costs the script nothing.

const Pictures := preload("res://themes/oldmagic/pictures.gd")
## The old outline at Uffington: x, y and half the width of a stroke. From the tail to an ear.
const SPINE := [Vector3(78, 467, 1.5), Vector3(120, 405, 5), Vector3(165, 357, 9), Vector3(215, 322, 10), Vector3(270, 303, 11), Vector3(335, 300, 13), Vector3(400, 298, 20),
	Vector3(460, 291, 29), Vector3(512, 289, 26), Vector3(550, 278, 15), Vector3(577, 250, 12), Vector3(604, 220, 11), Vector3(645, 197, 9), Vector3(692, 188, 8), Vector3(718, 180, 10), Vector3(742, 154, 1)]
## Two legs hang on the body and two do not touch it.
const LEGS := [
	[Vector3(270, 312, 9), Vector3(277, 352, 11), Vector3(238, 394, 15), Vector3(211, 425, 10), Vector3(203, 482, 4)],
	[Vector3(368, 381, 2), Vector3(330, 374, 9), Vector3(304, 405, 12), Vector3(306, 440, 8), Vector3(322, 469, 3)],
	[Vector3(572, 288, 10), Vector3(600, 328, 11), Vector3(640, 365, 12), Vector3(684, 383, 9), Vector3(706, 419, 3)],
	[Vector3(668, 311, 2), Vector3(703, 306, 8), Vector3(745, 325, 9), Vector3(790, 355, 6), Vector3(829, 363, 2)]]
## A gallop, traced from Muybridge's photographs of 1887: four joints of a hind leg, eight times in a stride. Then of a fore leg.
const KEYS := [41, -25, 34, -18.5, 43, -13.5, 44, -8.5, 45, -25, 42.5, -18, 52, -11, 57, -6, 44, -24, 40.5, -13.5, 48, -3, 50.5, 0, 38, -23, 25, -14, 25, -2.5, 28, 0,
	34, -23, 19, -16, 12, -6, 7.5, -4, 32, -23, 19, -19.5, 10, -13.5, 4.5, -13, 35, -23, 22, -23, 23, -12, 18, -9, 38, -23, 28, -20, 35, -12, 34, -7,
	64, -23.5, 63.5, -10, 56, -11, 51, -14.5, 68, -23, 74, -16, 70, -9, 64, -7, 71, -22.5, 81, -18.5, 82.5, -10.5, 83, -5.5, 73, -22, 82, -14, 90, -7.5, 94, -5.5,
	72, -23, 78, -13, 83, -4, 85.5, 0, 67, -22.5, 61.5, -12.5, 59, -2.5, 61.5, 0, 63, -22, 56, -12, 48, -7, 41, -5, 61, -21, 57.5, -9, 52, -10.5, 46, -14]
const MID := Vector2(440, 330)
const SOLE := 162.0        ## From there down to the ground.
const MUZZLE := Vector2(806, 250)
const NECK := Vector2(530, 284)     ## Where it bends to run with its head low,
const HEAD := Vector2(722, 186)     ## and what it carries there.
const TALL := 310.0        ## From the ground to the highest flame of the mane, then.
const FINE := 7            ## Steps from one joint to the next.
const ROUND := 5           ## Steps of a quarter turn at the end of a stroke.
## The horse, and what the wind tears off it: how much later, how far behind, how thin, how pale.
const ECHOES := [Color(0, 0, 0, 1), Color(0.5, 60, 0.50, 0.30), Color(1.1, 130, 0.62, 0.22)]

## asleep and awake: x, y, half the width; then how far a jaw opens, and how a joint follows the body (0 not at all, 1 with
## it, more for the nod of the head). sway: how high it waves and how late; then which leg it belongs to, and which joint.
const LOOK := """shader_type canvas_item;
const vec2 KEYS[64] = {%s};
uniform vec4 asleep[%d]; uniform vec4 awake[%d]; uniform vec4 sway[%d]; uniform vec2 bow[%d]; uniform float low;
uniform vec4 now;   // How far it is up, where in its stride, how open its mouth, how solid.
uniform vec4 dull : source_color; uniform vec4 chalk : source_color; uniform vec4 dusk : source_color; uniform vec2 dim = vec2(-2., -1.);
varying vec2 q; varying float r; varying float room; varying float high; varying float along; varying float fray; varying float px; varying flat float pale;
vec2 key(int pair, int j, float at) {
	int n = int(at);
	float t = at - float(n);
	pair = pair * 32 + j;
	vec2 a = KEYS[pair + ((n + 7) & 7) * 4], b = KEYS[pair + (n & 7) * 4], c = KEYS[pair + ((n + 1) & 7) * 4], d = KEYS[pair + ((n + 2) & 7) * 4];
	return .5 * (2. * b + (c - a) * t + (2. * a - 5. * b + 4. * c - d) * t * t + (3. * b - a - 3. * c + d) * t * t * t);
}
vec2 leg(int n, int j, float stride) {
	bool hind = n < 2, near = (n & 1) == 0;
	int pair = hind ? 0 : 1;
	float at = mod(stride - (near ? 0. : hind ? 1. : 1.8) + 16., 8.);
	vec2 root = hind ? vec2(272., 310.) : vec2(568., 296.);
	vec2 from = (hind ? vec2(270. - 34. * 7.4, 492.) : vec2(572. - 68. * 7.4, 492.)) + (near ? vec2(0.) : vec2(14., -8.));
	vec2 scale = vec2(7.4, 6.1);
	if (near && j == 0) return root;
	if (j < 2) {
		vec2 knee = from + key(pair, 0, at) * scale;
		if (near) return knee;
		return j == 0 ? mix(root, knee, .85) + vec2(6., 12.) : mix(knee, from + key(pair, 1, at) * scale, .4);
	}
	vec2 p = from + key(pair, j - 1, at) * scale;
	return j < 4 ? p : p + (p - from - key(pair, 2, at) * scale) * .25;
}
vec3 joint(int k, vec2 ends, float stride) {
	k = clamp(k, int(ends.x), int(ends.y));
	vec4 a = asleep[k], b = awake[k], w = sway[k];
	vec2 p = w.z < 0. ? b.xy + bow[k] * low : leg(int(w.z), int(w.w), stride);
	float turn = stride * .7854, swing = sin(turn - 2.356);
	p.y += w.x * sin(turn - w.y) + a.w * now.z;
	if (b.w > .5) {
		vec2 d = p - vec2(440., 330.), lean = vec2(cos(.055 * swing), -sin(.055 * swing));
		p = vec2(d.x * lean.x - d.y * lean.y, d.x * lean.y + d.y * lean.x) + vec2(440., 330. + 9. * sin(turn - .314) + (b.w - 1.) * swing);
	}
	return mix(a.xyz, vec3(p, b.z), now.x);
}
void vertex() {
	float awake_ = clamp(now.x, 0., 1.);
	float stride = now.y - INSTANCE_CUSTOM.x;
	int n = int(VERTEX.x);
	float t = fract(VERTEX.x);
	vec3 a = joint(n - 1, UV, stride), b = joint(n, UV, stride), c = joint(n + 1, UV, stride), d = joint(n + 2, UV, stride);
	vec3 p = .5 * (2. * b + (c - a) * t + (2. * a - 5. * b + 4. * c - d) * t * t + (3. * b - a - 3. * c + d) * t * t * t);
	vec2 way = .5 * (c - a + 2. * (2. * a - 5. * b + 4. * c - d) * t + 3. * (3. * b - a - 3. * c + d) * t * t).xy;
	way = length(way) > .001 ? normalize(way) : vec2(1., 0.);
	px = length(MODEL_MATRIX[0].xy);
	r = max(p.z, 0.) * mix(1.8, 1., smoothstep(.12, .42, px));   // Thin lines get lost in a small horse.
	room = r > .2 ? 6. + 13. * COLOR.a * awake_ : 0.;
	q = vec2(COLOR.r * 2. - 1., VERTEX.y) * (r + room);
	along = VERTEX.x;
	float s = clamp((VERTEX.x - UV.x) / max(UV.y - UV.x, 1.), 0., 1.);
	fray = awake_ * (COLOR.g * smoothstep(.34, 0., s) + COLOR.b * smoothstep(.45, 1., s) + INSTANCE_CUSTOM.z);
	pale = now.w * mix(1., INSTANCE_CUSTOM.w * smoothstep(.6, 1., now.x), step(.001, INSTANCE_CUSTOM.x));
	VERTEX = p.xy + way * q.x + vec2(-way.y, way.x) * q.y - vec2(INSTANCE_CUSTOM.y * awake_, 0.);
	high = (MODEL_MATRIX * vec4(VERTEX, 0., 1.)).y;
}
float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5); }
float grain(vec2 p) {
	vec2 n = floor(p), t = fract(p);
	t = t * t * (3. - 2. * t);
	return mix(mix(h(n), h(n + vec2(1., 0.)), t.x), mix(h(n + vec2(0., 1.)), h(n + 1.), t.x), t.y);
}
void fragment() {
	// Chalk: rough at the edge, and streaks that the wind draws out toward the ends.
	float out_ = length(q), n = grain(vec2(along * 2.6 + now.y * .5, q.y * .16 + along * .3));
	float edge = r - min(2.6, .3 * r) * grain(vec2(along * 7., q.y < 0. ? 3. : 9.)) * clamp(now.x, 0., 1.);
	float solid = clamp((edge - out_) * px + .5, 0., 1.) * smoothstep(fray - .12, fray + .10, n + .11);
	float shine = clamp(1. - (out_ - r) / max(room - 1., 1.), 0., 1.);
	vec3 tone = mix(dull.rgb, chalk.rgb, clamp(now.x * 1.6, 0., 1.));
	COLOR = vec4(mix(dusk.rgb, tone, .25 + .75 * smoothstep(dim.x, dim.y, high)), pale * max(solid, .26 * now.x * shine * shine * (1. - .8 * fray)));
}"""

var _asleep := PackedVector4Array()
var _awake := PackedVector4Array()
var _sway := PackedVector4Array()
var _bow := PackedVector2Array()   ## How far a joint moves when the neck goes down.
var _low := 0.0
var _parts := []             ## [first joint, last joint, how it frays at its start, at its end, how much it glows].

func _init(dull: Color, chalk: Color, dusk: Color) -> void:
	_draw_strokes()
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_2D
	multimesh.use_custom_data = true
	multimesh.mesh = _solid()
	multimesh.instance_count = ECHOES.size()
	for k in ECHOES.size():
		multimesh.set_instance_transform_2d(k, Transform2D.IDENTITY)
		multimesh.set_instance_custom_data(k, ECHOES[k])
	var keys := []
	for k in range(0, KEYS.size(), 2):
		keys.append("vec2(%.1f, %.1f)" % [KEYS[k], KEYS[k + 1]])
	var many := _asleep.size()
	material = Pictures.shaded(LOOK % [", ".join(keys), many, many, many, many], {asleep = _asleep, awake = _awake, sway = _sway, bow = _bow, dull = dull, chalk = chalk, dusk = dusk})
	RenderingServer.canvas_item_set_custom_rect(get_canvas_item(), true, Rect2(-500, -200, 1700, 1000))

## It loses its glare between these two heights of the screen, where the words are.
func dim(from: float, to: float) -> void:
	material.set_shader_parameter("dim", Vector2(from, to))

## With its neck stretched out low, 1, or held high, 0.
func reach(low: float) -> void:
	_low = low
	material.set_shader_parameter("low", low)

func mouth() -> Vector2:
	return transform * (MUZZLE + _low * _bowed(HEAD))

func ease_off(level: int) -> void:
	multimesh.visible_instance_count = [3, 2, 1, 1][clampi(level, 0, 3)]

## `up` goes from 0, asleep, to 1. `beat` drives one stride a beat, and `mouth` is the singer's voice.
func ride(place: Transform2D, up: float, beat: float, mouth: float, solid := 1.0) -> void:
	# On the hill it is foreshortened, as from the valley. Then it stands up out of the turf.
	transform = place * Transform2D(Vector2(1, 0), Vector2(-0.22 * (1.0 - up), lerpf(0.60, 1.0, up)), Vector2.ZERO) * Transform2D(0, -MID)
	material.set_shader_parameter("now", Vector4(up, fposmod(beat * 8.0 + 3.6, 8.0) + 8.0, mouth, solid))

## How far a place on the neck moves when that goes down.
static func _bowed(at: Vector2) -> Vector2:
	var out := at - NECK
	return out.rotated(0.38 * smoothstep(0, 110, out.x)) * 1.05 - out if out.x > 0 else Vector2.ZERO

## `held` is where on the neck all of a stroke hangs. Without it each joint is a part of the neck, or of the head.
func _stroke(old: Array, new: Array, follow: Array, sway := [], fray := Vector2.ZERO, shine := 1.0, gape := [], held := Vector2.ZERO) -> void:
	_parts.append([_asleep.size(), _asleep.size() + new.size() - 1, fray.x, fray.y, shine])
	for k in new.size():
		var a: Vector3 = old[k] if old else Vector3(new[k].x, new[k].y, -30)   # Too thin to be there.
		_asleep.append(Vector4(a.x, a.y, a.z, gape[k] if gape else 0.0))
		_awake.append(Vector4(new[k].x, new[k].y, new[k].z, follow[mini(k, follow.size() - 1)]))
		_sway.append(sway[k] if sway else Vector4(0, 0, -1, 0))
		_bow.append(_bowed(held if held else HEAD if new[k].x > 700 else Vector2(new[k].x, new[k].y)))

func _draw_strokes() -> void:
	# The tail streams out behind, and the back runs on into the neck and an ear.
	var back := [Vector3(-96, 316, 1), Vector3(4, 292, 6), Vector3(104, 268, 10), Vector3(196, 276, 9)]
	for it in SPINE.slice(4):   # Leaner than on the hill.
		back.append(Vector3(it.x, it.y, it.z * 0.78))
	var wave := []
	for k in back.size():
		wave.append(Vector4([46, 32, 18, 7][k], 3.4 - 0.9 * k, -1, 0) if k < 4 else Vector4(0, 0, -1, 0))
	_stroke(SPINE, back, [0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6], wave, Vector2(0.95, 0))
	for s in 2:
		var strand := []
		wave = []
		for k in 5:
			strand.append(Vector3([204, 148, 80, 6, -78][k] + 34 * s, 286 + (3 + 8 * k) * (s + 1), [0.5, 3.5, 5.5, 4, 0.5][k]))
			wave.append(Vector4([3, 11, 24, 36, 50][k], 0.9 + 0.8 * k + 0.5 * s, -1, 0))
		_stroke([], strand, [0], wave, Vector2(0, 0.95))
	for s in 5:   # The mane, like flames.
		var t := s / 4.0
		var root := Vector2(690 - 128 * t, 172 + 66 * pow(t, 1.2))
		var strand := []
		wave = []
		for k in 4:
			strand.append(Vector3(root.x - [0, 40, 96, 172][k] * (1.1 - 0.25 * t), root.y - [0, 21, 24, 14][k], [1, 5, 4, 0.4][k]))
			wave.append(Vector4([0, 5, 12, 22][k], 0.8 * k + 0.5 * s, -1, 0))
		_stroke([], strand, [1 + 3 * (1 - t)], wave, Vector2(0, 0.9), 1.0, [], root)
	for n in 4:
		var joints := []
		for k in 5:
			joints.append(Vector4(0, 0, n, k))
		var lean: Array = LEGS[n].map(func(it): return Vector3(it.x, it.y, it.z * 0.80))
		_stroke(LEGS[n], lean, [1, 1 if n < 2 else 0, 0], joints, Vector2(0, 0.55))
	# The ring of the eye, a cheek, the other ear and the beak.
	var ring := []
	for k in 13:
		var a := TAU * k / 12 + 2.6
		ring.append(Vector3(769 + 28 * cos(a), 213 + 29 * sin(a), 5.0 + 1.5 * sin(a)))
	_stroke(ring, ring, [7], [], Vector2.ZERO, 0.2)
	for it in [[[Vector3(722, 188, 8), Vector3(738, 196, 7), Vector3(745, 204, 5)], [6], []], [[Vector3(758, 187, 2), Vector3(774, 182, 8), Vector3(785, 168, 1)], [7], []],
			[[Vector3(776, 230, 5), Vector3(782, 234, 7), Vector3(795, 243, 4.5), Vector3(801, 250, 3), Vector3(806, 256, 1.5)], [8], [-1, -2, -4, -6, -8]],
			[[Vector3(768, 234, 5), Vector3(772, 238, 7), Vector3(782, 247, 4), Vector3(785, 264, 1.5)], [8], [1, 4, 11, 20]]]:
		_stroke(it[0], it[0], it[1], [], Vector2.ZERO, 0.4, it[2])

## Every stroke as a ribbon with round ends. The shader bends it along its joints.
func _solid() -> ArrayMesh:
	var points := PackedVector2Array()
	var ends := PackedVector2Array()
	var kinds := PackedColorArray()
	var corners := PackedInt32Array()
	for part in _parts:
		var rows := []   # Where along the joints, how wide, how far beyond the end.
		for k in ROUND:
			rows.append([part[0], sin(PI * k / 2 / ROUND), -cos(PI * k / 2 / ROUND)])
		for k in range(part[0], part[1]):
			for n in FINE:
				rows.append([k + float(n) / FINE, 1.0, 0.0])
		for k in range(ROUND, -1, -1):
			rows.append([part[1] - 0.001, sin(PI * k / 2 / ROUND), cos(PI * k / 2 / ROUND)])
		for n in rows.size():
			for side in [-1, 1]:
				points.append(Vector2(rows[n][0], rows[n][1] * side))
				ends.append(Vector2(part[0], part[1]))
				kinds.append(Color(rows[n][2] * 0.5 + 0.5, part[2], part[3], part[4]))
			if n > 0:
				var c := points.size() - 4
				corners.append_array(PackedInt32Array([c, c + 1, c + 2, c + 1, c + 3, c + 2]))
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = points
	parts[Mesh.ARRAY_TEX_UV] = ends
	parts[Mesh.ARRAY_COLOR] = kinds
	parts[Mesh.ARRAY_INDEX] = corners
	var solid := ArrayMesh.new()
	solid.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return solid
