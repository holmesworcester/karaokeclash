extends Node2D
## The Tree of Life. It grows out of the figure and fills the window behind the words. Each beat of
## the count uncoils a part of it, and the flowers in its coils open when a word lands.

const STEPS := 60
const LOW := [0.205, 0.175, 0.205, 0.175]   ## How high the eyes of the four low coils stand. Numbers wait there.
## A band that leaves its foot to the right and rolls up around an eye. The bud is small, tight and turned away.
const CURVE := """
uniform vec4 open; uniform float beat; uniform float pulse;
vec2 sway(vec2 p, float o, float seed) {
	float a = -.7 * (1. - o) + .035 * sin(beat * 1.5708 + seed * 6.283);
	return mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * p * mix(.18, 1., o) * (1. + .035 * pulse);
}
vec2 curve(float u, float o, float seed) {
	float turn = u * mix(12.5, 9.6, clamp(o, 0., 1.));
	float r = (.42 + .58 * exp(-turn * .95)) * exp(-.085 * turn);
	return sway(vec2(0., -1.) + r * vec2(sin(turn), cos(turn)), o, seed);
}
"""
## A gold band with an inlay. Behind words the wood is dark, and only its edge and a few stones are gold.
const PAINT := """
uniform vec3 tone; uniform float bare; uniform float heat; uniform float edge; uniform float aloft;
vec3 band(vec2 place, vec2 uv, float stones, float hidden, float o) {
	vec3 gold = mix(vec3(.66, .42, .10), vec3(1., .84, .42), .5 + .5 * sin(place.x * 7. + place.y * 5. - beat * 1.5708)) * mix(.6, 1., heat);
	float quiet = hidden * (1. - bare);
	vec3 wood = mix(gold, tone * .30, quiet);
	vec3 rim = mix(vec3(.09, .045, .02), gold * .62, quiet);
	float n = floor(uv.x * stones); vec2 q = vec2(fract(uv.x * stones) - .5, uv.y);
	float chance = fract(n * .618);
	float stone = chance < .4 ? length(q * vec2(2.6, 1.7)) : chance < .7 ? max(abs(q.x) * 3.4, abs(q.y) * 1.9) : abs(q.x) * 2.4 + abs(q.y + .1) * 1.5;
	vec3 inlay = chance < .4 ? mix(tone, vec3(1.), .12) : chance < .7 ? vec3(.10, .05, .03) : mix(tone * .55, vec3(.95, .9, .8), .35);
	inlay = mix(inlay, chance < .7 ? tone * .62 : gold * .72, quiet);
	wood = mix(wood, inlay, (1. - smoothstep(.72, .84, stone)) * smoothstep(.5, .9, o));
	return mix(wood, rim, edge);
}
"""

var wide := 1.78
var open := [0.0, 0.0, 0.0, 0.0]
var looks: Array[ShaderMaterial] = []
var _speed := [0.0, 0.0, 0.0, 0.0]
var _reach := 0.0
var _low := []            ## A coil: its foot, height, tilt, which way it rolls, its beat and whether words stand before it.

func _init(wide_: float, look: Callable, best: Array, flowers: Texture2D) -> void:
	wide = wide_
	var high := []
	var n := maxi(3, roundi((wide - 0.4) / 0.42))
	for k in n:
		var x := lerpf(0.62, wide - 0.22, (k + 0.15) / (n - 0.7))
		high.append({foot = _limb(x), size = [0.56, 0.36, 0.50][k % 3], tilt = [0.12, -0.10, 0.06][k % 3], way = -1.0, beat = mini(3, k * 4 / n), behind = 1.0})
		if k < n - 1:
			high.append({foot = _limb(x + 0.12), size = 0.17, tilt = 0.0, way = -1.0, beat = mini(3, k * 4 / n), behind = 1.0})
	for k in 4:
		var x := lerpf(0.60, wide - 0.25, k / 3.0)
		_low.append({foot = Vector2(x, 0.965), size = LOW[k], tilt = -0.05, way = 1.0, beat = k, behind = 0.0})
	_branch(look, self, high, best, flowers, true)
	_branch(look, self, _low, best, flowers, false)

## Some coils with their flowers. First the edge of all of it, then the wood, so the joins are clean.
func _branch(look: Callable, under: Node2D, coils: Array, best: Array, flowers: Texture2D, limb: bool) -> void:
	var band := _many(coils, best, _strip(func(u: float) -> Vector2: return Vector2(u, 0), true))
	for edge in [1.0, 0.0]:
		if limb:
			_limb_of(look, under, edge)
		_coils_of(look, under, edge, band)
	_flowers_of(look, under, _many(coils, best, _square()), flowers)

func _show(it: Node2D, under: Node2D, edge := 0.0) -> void:
	it.material.set_shader_parameter("edge", edge)
	looks.append(it.material)
	under.add_child(it)

func _limb_of(look: Callable, under: Node2D, edge: float) -> void:
	var limb := MeshInstance2D.new()
	limb.mesh = _strip(func(u: float) -> Vector2: return _limb(lerpf(0.12, wide - 0.13, u)), false)
	limb.material = look.call("shader_type canvas_item; varying vec2 at; uniform float reach;" + CURVE + PAINT + """
void vertex() {
	at = VERTEX;
	VERTEX += CUSTOM0.xy * UV.y * (mix(.030, .012, UV.x) + .004 * edge) * (1. - smoothstep(reach - .16, reach, UV.x));
}
void fragment() { COLOR = vec4(band(at, UV, 26., 1., 1.), step(UV.x, reach) * (1. - .75 * aloft)); }""")
	_show(limb, under, edge)

func _coils_of(look: Callable, under: Node2D, edge: float, band: MultiMesh) -> void:
	var coils := MultiMeshInstance2D.new()
	coils.multimesh = band
	coils.material = look.call("shader_type canvas_item; varying vec2 at; varying float behind; varying float grown; uniform float reach; uniform float wide;" + CURVE + PAINT + """
void vertex() {
	float k = mod(INSTANCE_CUSTOM.x, 4.); behind = step(4., INSTANCE_CUSTOM.x);
	float o = dot(open, vec4(equal(vec4(k), vec4(0., 1., 2., 3.)))); float seed = fract(INSTANCE_CUSTOM.y);
	float u = VERTEX.x; grown = o; at = INSTANCE_CUSTOM.zw;
	vec2 p = curve(u, o, seed); vec2 q = curve(u + .004, o, seed);
	vec2 along = normalize(q - p);
	float thick = mix(.066, .026, u) * smoothstep(-.02, .05, u) * sqrt(1. - pow(u, 24.)) * mix(.5, 1., clamp(o, 0., 1.)) + .012 * edge * step(u, .995);
	// Nothing hangs where the limb has not come yet.
	float there = smoothstep(.02, .14, reach - behind * (at.x - .12) / (wide - .25));
	VERTEX = (p + vec2(-along.y, along.x) * UV.y * thick) * there;
}
void fragment() { COLOR = vec4(band(at, UV, 30., behind, grown), 1. - .75 * aloft * behind); }""")
	_show(coils, under, edge)

func _flowers_of(look: Callable, under: Node2D, many: MultiMesh, flowers: Texture2D) -> void:
	var blooms := MultiMeshInstance2D.new()
	blooms.multimesh = many
	blooms.texture = flowers
	blooms.material = look.call("""shader_type canvas_item; varying float behind; varying float hot;
uniform vec3 tone; uniform float bare; uniform float heat; uniform float aloft; uniform float reach; uniform float wide; uniform vec4 hits[4];""" + CURVE + """
void vertex() {
	float k = mod(INSTANCE_CUSTOM.x, 4.); behind = step(4., INSTANCE_CUSTOM.x);
	float o = dot(open, vec4(equal(vec4(k), vec4(0., 1., 2., 3.)))); float seed = fract(INSTANCE_CUSTOM.y);
	vec2 eye = sway(vec2(0., -1.), o, seed);
	hot = 0.;
	for (int n = 0; n < 4; n++) {
		float off = (length(hits[n].xy - INSTANCE_CUSTOM.zw) - hits[n].z * 1.7) / .28;
		hot += hits[n].w * exp(-off * off) * exp(-hits[n].z * 1.1);
	}
	hot = min(hot, 1.);
	float a = seed * 6. + beat * .12 + hot * 1.1;
	vec2 p = VERTEX * mix(.62, .46, behind) * smoothstep(.2, 1., o) * (.80 + .08 * pulse + .40 * hot);
	float there = smoothstep(.02, .14, reach - behind * (INSTANCE_CUSTOM.z - .12) / (wide - .25));
	VERTEX = (eye + vec2(p.x * cos(a) - p.y * sin(a), p.x * sin(a) + p.y * cos(a))) * there;
	float cell = floor(INSTANCE_CUSTOM.y);
	UV = (UV + vec2(mod(cell, 8.), floor(cell / 8.))) / vec2(8., 4.);
}
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	float l = dot(c.rgb, vec3(.34, .46, .20));
	c.rgb = mix(c.rgb, mix(tone * .35, tone * 1.15, l), .62 * behind * (1. - bare) * (1. - .4 * hot)) * mix(.7, 1., heat);
	c.a *= 1. - .7 * aloft * behind;
	COLOR = c;
}""")
	_show(blooms, under)

func _many(coils: Array, best: Array, mesh: ArrayMesh) -> MultiMesh:
	var many := MultiMesh.new()
	many.use_custom_data = true
	many.mesh = mesh
	many.instance_count = coils.size()
	for k in coils.size():
		var it: Dictionary = coils[k]
		var turn := Transform2D(it.tilt, Vector2.ZERO)
		many.set_instance_transform_2d(k, Transform2D(turn.x * it.size, turn.y * it.size * it.way, it.foot))
		var eye_: Vector2 = it.foot + turn * Vector2(0, -it.size * it.way)
		many.set_instance_custom_data(k, Color(it.beat + 4 * it.behind, best[k % best.size()] + fposmod(k * 0.618, 0.95), eye_.x, eye_.y))
	return many

## The limb leaves the figure's back and runs over the top of the window.
func _limb(x: float) -> Vector2:
	var far := clampf((x - 0.12) / 0.62, 0, 1)
	return Vector2(x, lerpf(0.50, 0.045, sin(far * PI / 2)) + 0.018 * sin(x * 4.0))

## A band of triangles along a path. `UV.y` runs from -1 to 1 across it.
static func _strip(path: Callable, flat: bool) -> ArrayMesh:
	var points := PackedVector2Array()
	var places := PackedVector2Array()
	var sides := PackedFloat32Array()
	var index := PackedInt32Array()
	for n in STEPS + 1:
		var u := float(n) / STEPS
		var here: Vector2 = path.call(u)
		var side: Vector2 = Vector2.ZERO if flat else (path.call(u + 0.01) - here).normalized().orthogonal()
		for way in [-1.0, 1.0]:
			points.append(here)
			places.append(Vector2(u, way))
			sides.append_array([side.x, side.y, 0.0, 0.0])
		if n > 0:
			var k := n * 2
			index.append_array([k - 2, k - 1, k, k - 1, k + 1, k])
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = points
	parts[Mesh.ARRAY_TEX_UV] = places
	parts[Mesh.ARRAY_CUSTOM0] = sides
	parts[Mesh.ARRAY_INDEX] = index
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts, [], {}, Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT)
	return mesh

static func _square() -> ArrayMesh:
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = PackedVector2Array([Vector2(-0.5, -0.5), Vector2(0.5, -0.5), Vector2(0.5, 0.5), Vector2(-0.5, 0.5)])
	parts[Mesh.ARRAY_TEX_UV] = PackedVector2Array([Vector2(0, 0), Vector2(1, 0), Vector2(1, 1), Vector2(0, 1)])
	parts[Mesh.ARRAY_INDEX] = PackedInt32Array([0, 1, 2, 0, 2, 3])
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return mesh

## Where the number of a beat stands: the eye of its low coil.
func eye(k: int) -> Vector2:
	return _low[k].foot + Vector2(0, -LOW[k]).rotated(_low[k].tilt)

func tick(stage: Node, lane, delta: float) -> void:
	_reach = lerpf(_reach, 0.0 if lane.state == lane.REST else 1.02, 1.0 - exp(-delta * (5.0 if lane.count > 0 else 1.8)))
	for k in 4:
		var awake: bool = lane.state == lane.SING or (lane.state == lane.COUNT and 4 - k >= lane.count)
		# A spring, so that it swings past and settles.
		_speed[k] += ((1.0 if awake else 0.0) - open[k]) * (130.0 if awake else 14.0) * delta
		_speed[k] *= exp(-delta * 9.0)
		open[k] += _speed[k] * delta
	for it in looks:
		it.set_shader_parameter("open", Vector4(open[0], open[1], open[2], open[3]))
		it.set_shader_parameter("pulse", stage.pulse * lane.heat)
		it.set_shader_parameter("reach", _reach)
