extends MeshInstance2D
## A clothed figure in limbs on bones: white halo, gouache, then a broken crayon line that is drawn anew eight times
## a second. One mesh and one shader, so a figure costs one draw. One unit is the height of the figure.

enum { HALO, PAINT, LINE, HEAD, GLOW }
enum { PLAIN, STRIPES, CHECKS, PATCHES, SKIN, WHITE = 6 }     ## Skin goes up to 5 where it is red.
enum { PELVIS, CHEST, SKULL, HEM_L, HEM_R, ARM_L, FORE_L, HAND_L, ARM_R, FORE_R, HAND_R, THIGH_L, SHIN_L, FOOT_L, THIGH_R, SHIN_R, FOOT_R, FINGERS_L, FINGERS_R = 27, BONES = 37 }

const UPPER := 0.185
const FORE := 0.175
const LEG := 0.25
const WAIST := Vector2(0, -0.10)
const NECK := Vector2(0, -0.295)
const HEM := Vector2(0.052, -0.055)
const SHOULDER := Vector2(0.094, -0.255)
const FLESH := Color(1.0, 0.87, 0.72)
const INK := Color(0.13, 0.08, 0.07)
## Where a finger starts on the palm, how far it opens and how long it is. Thumb first. The two in the middle stay together.
const FINGERS := [[0.024, -0.025, -0.95, 0.052], [0.062, -0.021, -0.40, 0.066], [0.068, -0.007, -0.07, 0.076], [0.065, 0.008, 0.07, 0.070], [0.055, 0.021, 0.44, 0.056]]

const SHADER := """shader_type canvas_item;
uniform vec4 bone[37]; uniform float seed; uniform float echo = 0.; uniform vec3 tone; uniform float dim = 1.; uniform vec4 far;
uniform vec4 mouth; uniform float voice;
uniform vec4 warp;    // Turned, wrung, bent, and around which x.
uniform sampler2D heads : filter_linear_mipmap; uniform sampler2D grain : repeat_enable, filter_linear;
varying flat float kind; varying vec4 more; varying vec2 rest; varying float side;
vec2 put(float k, vec2 p) { vec4 b = bone[int(k + .5)]; return b.xy + vec2(p.x * b.z - p.y * b.w, p.x * b.w + p.y * b.z); }
void vertex() {
	kind = CUSTOM0.w; more = CUSTOM1; rest = VERTEX;
	vec2 q = rest * 46. + seed * vec2(5.3, 8.9) + more.z;
	vec2 p = rest + .0021 * vec2(sin(q.y * 1.3) + sin(q.x * 2.1 + 1.), sin(q.x * 1.1 + 2.) + sin(q.y * 1.9));
	vec2 at = mix(put(CUSTOM0.x, p), put(CUSTOM0.y, p), CUSTOM0.z);
	// The whole figure is paper: it turns about its own axis, the shoulders ahead of the feet, and bends like a reed.
	float turn = warp.x + warp.y * (-at.y - .35);
	side = cos(turn);
	float x = (at.x - warp.w) * side, a = -at.y * warp.z;
	VERTEX = abs(warp.z) < .001 ? vec2(warp.w + x, at.y) : vec2(warp.w + (1. - cos(a)) / warp.z + x * cos(a), -sin(a) / warp.z + x * sin(a));
}
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
void fragment() {
	int k = int(kind + .5);
	float v = abs(more.x), u = more.y, id = k == 1 && more.w > 3.5 && more.w < 5.5 ? 3. : more.z;
	vec3 mix_ = texture(grain, rest * 1.9 + id * .37).rgb;
	vec4 c = vec4(0.);
	if (k == 0) {
		float n = texture(grain, rest * 2.7 + id * .31 + seed * .003).b;
		c = vec4(.97, .95, .90, smoothstep(1., .72, v + (n - .5) * .8) * (.74 + .26 * smoothstep(.15, .5, mix_.r)));
	} else if (k == 1) {
		int kind_ = more.w > 3.5 && more.w < 5.5 ? 4 : int(more.w + .5);
		float low = texture(grain, rest * 1.1 + id * .53).b;
		vec3 paper = vec3(.94, .89, .79);
		vec3 paint = COLOR.rgb;
		if (kind_ == 1) paint = mix(paint, paper, step(.66, fract(more.x * 2.5 + .2 + .06 * (low - .5))) * .85);
		if (kind_ == 2) {
			vec2 w = abs(fract(vec2(more.x * 2.6, u * 26.)) - .5);
			paint *= 1. - .42 * step(.34, max(w.x, w.y));
		}
		if (kind_ == 3) {
			vec2 w = vec2(more.x * 2.3 + .35 * sin(u * 17.), u * 19. + .25 * sin(more.x * 3.));
			vec2 cell = floor(w); vec2 f = abs(fract(w) - .5); float h = h1(cell + id);
			paint = h < .42 ? paint : h < .56 ? vec3(.80, .33, .20) : h < .70 ? vec3(.88, .63, .24) : h < .82 ? vec3(.24, .30, .42) : h < .91 ? paper : paint * .55;
			paint = mix(paint, vec3(.16, .10, .09), .8 * smoothstep(.40, .47, max(f.x, f.y)));
		}
		paint *= .74 + .46 * mix_.r;
		if (kind_ == 4) {
			// Red where the bone is under the skin, and a little of his cold green in the hollows.
			paint = mix(paint, vec3(.84, .33, .22), clamp(.85 * more.w - 3.4 + .45 * smoothstep(.58, .82, low), 0., 1.) * (.45 + .55 * mix_.r));
			paint = mix(paint, vec3(.60, .66, .58), .30 * smoothstep(.34, .14, low));
		}
		// Paint stops short of the line here and there, and the paper shows.
		float bare = smoothstep(.30, .12, low + .5 * (1. - v) + (mix_.r - .5) * .3);
		if (kind_ == 6) { paint = vec3(.97, .95, .90) * (.90 + .1 * mix_.r); bare = 0.; }
		c = vec4(mix(paint, paper, bare), smoothstep(1.02, 1. - fwidth(v), v) * COLOR.a);
	} else if (k == 2) {
		float tooth = texture(grain, FRAGCOORD.xy / 512.).g;
		float press = texture(grain, vec2(u * .55 + id * .29 + seed * .013, id * .177)).b;
		float a = smoothstep(.55 + .5 * press, .15 + .4 * press, v) * smoothstep(.10, .26, press) * smoothstep(-.1, .42, tooth * .6 + press * .75);
		c = vec4(COLOR.rgb, a);
	} else if (k == 3) {
		// The mouth opens with the voice, and the chin gives way.
		vec2 d = UV - mouth.xy; float open = voice * mouth.w * max(0., 1. - pow(d.x / mouth.z, 2.));
		vec2 from = vec2(UV.x, d.y > 0. ? mouth.y + max(0., d.y - open * exp(-d.y * 9.)) : UV.y);
		c = texture(heads, from, -.9);
		if (d.y > 0. && d.y < open) c.rgb = mix(vec3(.24, .05, .06), vec3(.70, .20, .17), smoothstep(.45, 1., d.y / open) * .8);
	} else {
		float n = texture(grain, rest * 2.7 + seed * .003).b;
		c = vec4(.97, .95, .90, .95 * smoothstep(.10, .24, textureLod(heads, UV, 4.6).a + (n - .5) * .22));
	}
	if (echo > 0.) {
		if (k != 2) discard;
		c = vec4(tone, c.a * echo);
	}
	c.rgb = mix(c.rgb, far.rgb * (.40 + .42 * c.g), far.a);     // Those at the back sink into the color of the paper.
	c.rgb *= mix(vec3(1.), vec3(.60, .58, .60), 1. - dim) * (.66 + .34 * smoothstep(0., .75, abs(side)));
	COLOR = c;
}"""

static var _shader: Shader

var bones := PackedVector4Array()
var origin := PackedVector2Array()   ## Where each bone starts in the drawing.
var look := ShaderMaterial.new()
var warp := Vector4(0, 0, 0, 0)
var _first := {}                     ## Halos go under everything.
var _last := {}
var _ids := 0
var _bold := 1.0                     ## Lines grow a little on a small figure, or they would be lost.

func _init() -> void:
	bones.resize(BONES)
	origin.resize(BONES)
	for b in BONES:
		bones[b] = Vector4(0, 0, 1, 0)
	origin[CHEST] = WAIST
	for s in [-1, 1]:
		origin[HEM_L if s < 0 else HEM_R] = Vector2(s * HEM.x, HEM.y)
		var arm := ARM_L if s < 0 else ARM_R
		origin[arm + 1] = Vector2(UPPER, 0)
		origin[arm + 2] = Vector2(UPPER + FORE, 0)
		origin[SHIN_L if s < 0 else SHIN_R] = Vector2(LEG, 0)
		for f in 5:
			var it: Array = FINGERS[f]
			var from := Vector2(UPPER + FORE + it[0], it[1] * s)
			var b := (FINGERS_L if s < 0 else FINGERS_R) + f * 2
			origin[b] = from
			origin[b + 1] = from + Vector2(it[3] * 0.5, 0)
	if not _shader:
		_shader = Shader.new()
		_shader.code = SHADER
	look.shader = _shader
	material = look
	for part in 2:
		var pile := {at = PackedVector2Array(), uv = PackedVector2Array(), color = PackedColorArray(), a = PackedFloat32Array(), b = PackedFloat32Array(), tri = PackedInt32Array()}
		if part == 0: _first = pile
		else: _last = pile

func dress(heads: Texture2D, grain: Texture2D, tone: Color) -> void:
	look.set_shader_parameter("heads", heads)
	look.set_shader_parameter("grain", grain)
	look.set_shader_parameter("tone", Vector3(tone.r, tone.g, tone.b))

func finish() -> void:
	var made := ArrayMesh.new()
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	var under: int = _first.at.size()
	for i in _last.tri.size():
		_last.tri[i] += under
	for pair in [[Mesh.ARRAY_VERTEX, "at"], [Mesh.ARRAY_TEX_UV, "uv"], [Mesh.ARRAY_COLOR, "color"], [Mesh.ARRAY_CUSTOM0, "a"], [Mesh.ARRAY_CUSTOM1, "b"], [Mesh.ARRAY_INDEX, "tri"]]:
		arrays[pair[0]] = _first[pair[1]] + _last[pair[1]]
	made.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, [], {},
		(Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT) | (Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM1_SHIFT))
	made.custom_aabb = AABB(Vector3(-2, -2, -1), Vector3(4, 4, 2))
	mesh = made
	_first = {}
	_last = {}

func put(b: int, where: Vector2, angle: float, size := 1.0) -> void:
	var turn := Vector2.from_angle(angle) * size
	var o := origin[b]
	bones[b] = Vector4(where.x - (o.x * turn.x - o.y * turn.y), where.y - (o.x * turn.y + o.y * turn.x), turn.x, turn.y)

func spot(b: int, p: Vector2) -> Vector2:
	var it := bones[b]
	return Vector2(it.x + p.x * it.z - p.y * it.w, it.y + p.x * it.w + p.y * it.z)

## Where a point goes when the paper turns and bends: the same as in the shader.
func warped(p: Vector2) -> Vector2:
	var x := (p.x - warp.w) * cos(warp.x + warp.y * (-p.y - 0.35))
	var a := -p.y * warp.z
	if absf(warp.z) < 0.001:
		return Vector2(warp.w + x, p.y)
	return Vector2(warp.w + (1.0 - cos(a)) / warp.z + x * cos(a), -sin(a) / warp.z + x * sin(a))

func show_pose(drawing: float) -> void:
	look.set_shader_parameter("warp", warp)
	look.set_shader_parameter("bone", bones)
	look.set_shader_parameter("seed", drawing)

# Drawing. A point is Vector3(x, y, t): t counts along `chain`, a list of bones.

func _dot(pile: Dictionary, p: Vector3, chain: Array, kind: int, v: float, u: float, id: float, color: Color, extra := 0.0, uv := Vector2.ZERO) -> void:
	var k := clampi(floori(p.z), 0, chain.size() - 1)
	var next := mini(k + 1, chain.size() - 1)
	pile.at.append(Vector2(p.x, p.y))
	pile.uv.append(uv)
	pile.color.append(color)
	pile.a.append_array([chain[k], chain[next], clampf(p.z - k, 0, 1), kind])
	pile.b.append_array([v, u, id, extra])

func _strip(pile: Dictionary, pairs: int) -> void:
	var from: int = pile.at.size() - pairs * 2
	for i in pairs - 1:
		var a := from + i * 2
		pile.tri.append_array([a, a + 1, a + 2, a + 1, a + 3, a + 2])

## The paint of a limb: a grid of points, row by row.
func _weave(down: int, wide: int) -> void:
	var from: int = _last.at.size() - down * wide
	for i in down - 1:
		for k in wide - 1:
			var a := from + i * wide + k
			_last.tri.append_array([a, a + 1, a + wide, a + 1, a + wide + 1, a + wide])

## Between angular and round: corners stay, but nothing is ruled.
static func _wire(points: Array, steps := 4) -> Array[Vector3]:
	var result: Array[Vector3] = []
	for i in points.size() - 1:
		var a: Vector3 = points[maxi(i - 1, 0)]
		var b: Vector3 = points[i]
		var c: Vector3 = points[i + 1]
		var d: Vector3 = points[mini(i + 2, points.size() - 1)]
		for k in steps:
			var u := k / float(steps)
			var p := b.lerp(c, u).lerp(b.cubic_interpolate(c, a, d, u), 0.55)
			p.z = lerpf(b.z, c.z, u)
			result.append(p)
	result.append(points[-1])
	return result

func stroke(points: Array, chain: Array, wide := 0.0052, ink := INK, steps := 4) -> void:
	_ribbon(_wire(points, steps), chain, wide, ink)

func _ribbon(wire: Array[Vector3], chain: Array, wide: float, ink: Color) -> void:
	_ids += 1
	var u := 0.0
	for i in wire.size():
		var before := wire[maxi(i - 1, 0)]
		var after := wire[mini(i + 1, wire.size() - 1)]
		var way := Vector2(after.x - before.x, after.y - before.y).normalized().orthogonal()
		if i > 0:
			u += Vector2(wire[i].x - before.x, wire[i].y - before.y).length()
		var end := minf(i, wire.size() - 1 - i) / 2.0
		var half := wide * _bold * (0.80 + 0.32 * sin(u * 55.0 + _ids * 2.3)) * (0.55 + 0.45 * minf(1.0, end))
		var off := Vector3(way.x, way.y, 0) * half
		_dot(_last, wire[i] - off, chain, LINE, -1, u, _ids, ink)
		_dot(_last, wire[i] + off, chain, LINE, 1, u, _ids, ink)
	_strip(_last, wire.size())

## A limb between two contours. A row is [left x, left y, right x, right y, t] or, with a t on each side, one more.
## A bud grows out of the limb under it: the first row has no paint yet, and no line.
func limb(rows: Array, chain: Array, paint: Color, pattern := PLAIN, closed := true, wide := 0.0052, halo := 0.024, bud := false) -> void:
	var left := []
	var right := []
	for row in rows:
		left.append(Vector3(row[0], row[1], row[4]))
		right.append(Vector3(row[2], row[3], row[5] if row.size() > 5 else row[4]))
	var a := _wire(left)
	var b := _wire(right)
	_ids += 1
	var across := 1 if rows[0].size() < 6 else 6     # Cloth between two bones bends in between.
	var ring: Array[Vector3] = a.duplicate()
	for k in range(1, across):
		ring.append(a[-1].lerp(b[-1], k / float(across)))
	for i in b.size():
		ring.append(b[b.size() - 1 - i])
	var turn := 0.0
	for i in ring.size():
		var p := ring[i]
		var q := ring[(i + 1) % ring.size()]
		turn += p.x * q.y - q.x * p.y
	ring.append(ring[0])
	if halo > 0:
		for i in ring.size():
			var before := ring[i - 1] if i > 0 else ring[ring.size() - 2]
			var after := ring[i + 1] if i < ring.size() - 1 else ring[1]
			var way := Vector2(after.x - before.x, after.y - before.y).normalized().orthogonal() * signf(turn)
			_dot(_first, ring[i], chain, HALO, 0, 0, _ids, Color.WHITE)
			_dot(_first, ring[i] + Vector3(way.x, way.y, 0) * halo, chain, HALO, 1, 0, _ids, Color.WHITE)
		_strip(_first, ring.size())
	var u := 0.0
	for i in a.size():
		if i > 0:
			u += ((a[i] + b[i]) / 2 - (a[i - 1] + b[i - 1]) / 2).length()
		var flush := 4.0 * fposmod(a[i].z, 1.0) * (1.0 - fposmod(a[i].z, 1.0)) if pattern == SKIN else 0.0
		for k in across + 1:
			_dot(_last, a[i].lerp(b[i], k / float(across)), chain, PAINT, k * 2.0 / across - 1.0, u, _ids, Color(paint, minf(1.0, i / 4.0) if bud else 1.0), pattern + flush)
	_weave(a.size(), across + 1)
	_ribbon(a.slice(4) if bud else a, chain, wide, INK)
	_ribbon(b.slice(4) if bud else b, chain, wide, INK)
	if closed:
		_ribbon(_wire([a[-1], (a[-1] + b[-1]) / 2, b[-1]], 2), chain, wide, INK)

## A limb that lies along x: rows of [x, half above, half below, t].
func tube(rows: Array, chain: Array, paint: Color, pattern := PLAIN, side := 1.0, closed := true, wide := 0.0052, halo := 0.024) -> void:
	limb(rows.map(func(r): return [r[0], -r[1] * side, r[0], r[2] * side, r[3]]), chain, paint, pattern, closed, wide, halo)

func hand(s: int, skin := FLESH) -> void:
	var palm := HAND_L if s < 0 else HAND_R
	var x := UPPER + FORE
	tube([[x - 0.016, 0.014, 0.014, 0], [x + 0.006, 0.015, 0.014, 0], [x + 0.030, 0.027, 0.021, 0], [x + 0.052, 0.029, 0.028, 0], [x + 0.066, 0.025, 0.026, 0], [x + 0.074, 0.014, 0.014, 0]], [palm], skin, SKIN, s, false, 0.0034)
	for f in [4, 3, 2, 1, 0]:
		_finger(s, f, skin)
	for f in [1, 2, 3, 4]:
		var y: float = FINGERS[f][1] * s
		stroke([Vector3(x + 0.036, y * 0.62, 0), Vector3(x + 0.050, y * 0.86, 0), Vector3(x + 0.066, y, 0)], [palm], 0.0024, INK, 2)
	stroke([Vector3(x + 0.010, 0.004 * s, 0), Vector3(x + 0.026, 0.012 * s, 0), Vector3(x + 0.040, 0.011 * s, 0)], [palm], 0.0026, INK, 2)

func _finger(s: int, f: int, skin: Color) -> void:
	var tips := FINGERS_L if s < 0 else FINGERS_R
	var it: Array = FINGERS[f]
	var o := Vector2(UPPER + FORE + it[0], it[1] * s)
	var long: float = it[3]
	var fat := 0.0092 if f == 0 else 0.0080
	var rows := []
	for r in [[-0.36, 0.80, 0.0], [-0.04, 0.98, 0.0], [0.22, 0.84, 0.0], [0.40, 1.02, 0.25], [0.52, 1.18, 0.5], [0.64, 0.98, 0.9], [0.84, 0.80, 1.0], [0.97, 0.62, 1.0], [1.04, 0.22, 1.0]]:
		rows.append([o.x + r[0] * long, o.y - r[1] * fat, o.x + r[0] * long, o.y + r[1] * fat, r[2]])
	limb(rows, [tips + f * 2, tips + f * 2 + 1], skin, SKIN, true, 0.0028, 0.018, true)
	if _bold < 1.4:
		for k in 2:
			stroke([Vector3(o.x + long * (0.46 + 0.10 * k), o.y - fat * 0.55, 0.4 + 0.2 * k), Vector3(o.x + long * (0.49 + 0.10 * k), o.y + fat * 0.45, 0.4 + 0.2 * k)], [tips + f * 2, tips + f * 2 + 1], 0.0022, INK, 2)
		stroke([Vector3(o.x + long * 0.90, o.y - fat * 0.40, 1), Vector3(o.x + long * 0.99, o.y - fat * 0.05, 1), Vector3(o.x + long * 0.90, o.y + fat * 0.40, 1)], [tips + f * 2, tips + f * 2 + 1], 0.0020, INK, 2)

func fingers(s: int, where: Vector2, angle: float, spread: float, curl: float, size := 1.0, up := [1, 1, 1, 1, 1]) -> void:
	var palm := HAND_L if s < 0 else HAND_R
	put(palm, where, angle, size)
	for f in 5:
		var b := (FINGERS_L if s < 0 else FINGERS_R) + f * 2
		var open: float = up[f]
		var a: float = angle + FINGERS[f][2] * spread * s * (0.4 + 0.6 * open)
		put(b, spot(palm, origin[b]), a, size * (0.45 + 0.55 * open))
		put(b + 1, spot(b, origin[b + 1]), a + s * lerpf(2.9, curl, open), size * (0.55 + 0.45 * open))

## A head from a drawing: its place on the sheet, the point on it where the neck starts, and how tall the face is there.
func head(cell: Vector2, pivot: Vector2, face_: float, tall: float, at: Vector2) -> void:
	_ids += 1
	var scale_ := tall / face_
	for pile in [_first, _last]:
		var from: int = pile.at.size()
		for y in 7:
			for x in 7:
				var f := Vector2(x, y) / 6.0
				var p := at + (f - pivot) * scale_
				_dot(pile, Vector3(p.x, p.y, 0), [SKULL], GLOW if pile == _first else HEAD, 0, 0, 3, Color.WHITE, 0, (cell + f.clampf(0.004, 0.996)) * 0.5)
				if x < 6 and y < 6:
					var a := from + y * 7 + x
					pile.tri.append_array([a, a + 1, a + 7, a + 1, a + 8, a + 7])
