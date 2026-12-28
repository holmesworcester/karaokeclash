extends MeshInstance2D
## Old hawthorn round a window. In a silence it closes in, and a voice drives it back to the edges.

const LOOK := """shader_type canvas_item;
uniform vec4 now; uniform float unit = 1.; uniform vec4 ink : source_color; uniform vec4 snow : source_color;
varying float s; varying float lamp; varying float wide; varying vec2 side; varying float along;
void vertex() {
	float t = now.x, grow = now.y, stir = now.z;
	float d = COLOR.r * 1.25;
	wide = length(UV) * clamp((grow - d) / .16, 0., 1.);
	side = normalize(UV);
	lamp = dot(side, vec2(.6, -.5)) > 0. ? 1. : -1.;
	s = wide > 0. ? (COLOR.g > .5 ? 1. : -1.) * (wide + 1.) : 0.;
	along = COLOR.a * 24.;
	VERTEX += side * s + vec2(sin(t * .7 + COLOR.b * 6.28), cos(t * .9 + COLOR.b * 6.28)) * d * d * (4. + 5. * stir) * unit;
}
void fragment() {
	float at = s / max(wide, .01);
	// Snow lies on whatever faces up, and one cut follows each limb.
	float cap = smoothstep(.12, .3, -side.y * at) * smoothstep(.9, 1.6, wide);
	float swell = sin(along * 2.1) * .5 + .5;
	float grain = abs(fract(at * wide / (7. * unit) + .5 * sin(along * .9) + .2 * sin(along * 2.7)) - .5) * 2.;
	float cut = smoothstep(.1, -.1, grain - (.12 + .34 * swell) * (.55 + .45 * at * lamp)) * smoothstep(1., .86, abs(at)) * smoothstep(3., 5., wide / unit);
	COLOR = vec4(mix(ink.rgb, snow.rgb, max(cap, cut * .7)), clamp(wide + .5 - abs(s), 0., 1.) * min(1., wide * 2.));
}"""

const MOST := 90   ## Flowers in a window.
const PETALS := """shader_type canvas_item;
uniform float opened[90]; uniform vec4 now; uniform float unit = 1.; uniform vec4 tone : source_color;
void vertex() {
	float t = now.x, grow = now.y, stir = now.z, pulse = now.w;
	float size = INSTANCE_CUSTOM.x, out_ = INSTANCE_CUSTOM.y, phase = INSTANCE_CUSTOM.z;
	float age = t - opened[INSTANCE_ID];
	float s = opened[INSTANCE_ID] < 0. || age < 0. || out_ > grow - .05 ? 0. : 11. * unit * size * (1. - exp(-age * 7.) * cos(age * 16.)) * (1. + .1 * pulse);
	float a = phase * 6. + .1 * sin(t + phase * 9.);
	VERTEX = s * vec2(VERTEX.x * cos(a) - VERTEX.y * sin(a), VERTEX.x * sin(a) + VERTEX.y * cos(a))
		+ vec2(sin(t * .7 + phase * 6.28), cos(t * .9 + phase * 6.28)) * out_ * out_ * (4. + 5. * stir) * unit;
}
void fragment() { COLOR = texture(TEXTURE, UV) * tone; }"""

var buds: Array[Dictionary] = []   ## Where blossom can open, from the root outward.
var look := ShaderMaterial.new()
var petals := ShaderMaterial.new()
var _opened := PackedFloat32Array()   ## When each bud opened, or -1.
var _dice := RandomNumberGenerator.new()
var _points := PackedVector2Array()
var _sides := PackedVector2Array()
var _colors := PackedColorArray()
var _corners := PackedInt32Array()
var _unit := 1.0
var _size := Vector2.ONE

func _init(size: Vector2, unit: float, seed_: int, color: Color, blossom: Texture2D) -> void:
	_size = size
	_unit = unit
	_dice.seed = seed_ * 7919 + 12
	for right in [false, true]:
		_tree(right)
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = _points
	parts[Mesh.ARRAY_TEX_UV] = _sides
	parts[Mesh.ARRAY_COLOR] = _colors
	parts[Mesh.ARRAY_INDEX] = _corners
	var solid := ArrayMesh.new()
	solid.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	mesh = solid
	look.shader = Shader.new()
	look.shader.code = LOOK
	look.set_shader_parameter("ink", color.darkened(0.9))
	look.set_shader_parameter("snow", color.lerp(Color.WHITE, 0.72))
	look.set_shader_parameter("unit", unit)
	material = look
	_add_flowers(color, blossom)

## A trunk that hugs the side of the window and boughs that reach across the sky.
func _tree(right: bool) -> void:
	var from := Vector2(_size.x * _dice.randf_range(0.012, 0.03), _size.y * 1.03)
	var trunk := _limb(from, -PI / 2, 15 * _unit, _size.y * 1.12, 0.0, 0.26, right, 0.0, 0.10)
	var n := 6
	for k in n:
		var spot: Vector3 = trunk[int(trunk.size() * lerpf(0.36, 0.97, float(k) / (n - 1)))]
		var reach := _size.x * _dice.randf_range(0.25, 0.42) * (0.8 if k == 0 else 1.0)
		_bough(Vector2(spot.x, spot.y), lerpf(-0.75, 0.2, float(k) / (n - 1)) + _dice.randf_range(-0.2, 0.2), 6.5 * _unit, reach, spot.z, right, 0)

func _bough(at: Vector2, aim: float, wide: float, long: float, from: float, right: bool, deep: int) -> void:
	var to := minf(1.05, from + 0.78 * long / (_size.x * 0.4))
	var limb := _limb(at, aim, wide, long, from, to, right, _dice.randf_range(-0.5, 0.75), 0.34)
	if deep == 2:
		return
	var many := 5 if deep == 0 else 3
	for k in many:
		var spot := limb[int(limb.size() * lerpf(0.08, 0.86, (k + _dice.randf() * 0.6) / many))]
		var side := 1.0 if k % 2 == 0 else -1.0
		_bough(Vector2(spot.x, spot.y), aim + side * _dice.randf_range(0.5, 1.1), wide * 0.52, long * _dice.randf_range(0.26, 0.46), spot.z, right, deep + 1)

## One crooked limb. Returns its points as x, y and how far out they are.
func _limb(at: Vector2, aim: float, wide: float, long: float, from: float, to: float, right: bool, bend: float, crook: float) -> Array[Vector3]:
	var path: Array[Vector3] = []
	var step := 11.0 * _unit
	var many := maxi(4, int(long / step))
	step = long / many
	var phase := _dice.randf()
	var kink := 0.0
	var base := _points.size()
	for k in many + 1:
		var u := float(k) / many
		path.append(Vector3(at.x, at.y, lerpf(from, to, u)))
		if k % 3 == 0:
			kink = _dice.randf_range(-crook, crook)
		var way := aim + bend * u + kink
		var side := Vector2.from_angle(way).orthogonal() * wide * pow(1.0 - u, 0.8) * (1.0 + 0.13 * sin(k * 1.9 + phase * 9))
		if side.length() < 0.05:
			side = Vector2.from_angle(way).orthogonal() * 0.05
		var mirror := Vector2(-1 if right else 1, 1)
		var spot := Vector2(_size.x - at.x if right else at.x, at.y)
		for s in 2:
			_points.append(spot)
			_sides.append(side * mirror)
			_colors.append(Color(path[-1].z / 1.25, s, phase, pingpong(k * step / (24.0 * 16.0 * _unit), 1.0)))
		if k > 0:
			var c := base + k * 2
			_corners.append_array(PackedInt32Array([c - 2, c - 1, c, c - 1, c + 1, c]))
		if path[-1].z < 0.34 and wide < 14 * _unit and k > 0 and _dice.randf() < 0.45 and not _calm(at):
			buds.append({at = spot + side * mirror * _dice.randf_range(-1.5, 1.5), out = path[-1].z, phase = phase, size = _dice.randf_range(0.7, 1.25)})
		at += Vector2.from_angle(way) * step
	return path

## Where words may be. No blossom there.
func _calm(at: Vector2) -> bool:
	return at.x > _size.x * 0.062 and at.y > _size.y * 0.09 and at.y < _size.y * 0.56

## A flower for every bud, closed until its time comes.
func _add_flowers(color: Color, blossom: Texture2D) -> void:
	buds.resize(mini(buds.size(), MOST))
	_opened.resize(MOST)
	var card := QuadMesh.new()
	card.size = Vector2(2, 2)
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_2D
	many.use_custom_data = true
	many.mesh = card
	many.instance_count = buds.size()
	for k in buds.size():
		many.set_instance_transform_2d(k, Transform2D(0, buds[k].at))
		many.set_instance_custom_data(k, Color(buds[k].size, buds[k].out, buds[k].phase))
	var flowers := MultiMeshInstance2D.new()
	flowers.multimesh = many
	flowers.texture = blossom
	petals.shader = Shader.new()
	petals.shader.code = PETALS
	petals.set_shader_parameter("unit", _unit)
	petals.set_shader_parameter("tone", color.lerp(Color.WHITE, 0.88))
	flowers.material = petals
	add_child(flowers)
	close()

func open(k: int, clock: float) -> void:
	_opened[k] = clock
	petals.set_shader_parameter("opened", _opened)

func close() -> void:
	_opened.fill(-1.0)
	petals.set_shader_parameter("opened", _opened)

func how_many_open() -> int:
	return buds.size() - _opened.slice(0, buds.size()).count(-1.0)

func breathe(t: float, grow: float, stir: float, pulse: float) -> void:
	var now := Vector4(t, grow, stir, pulse)
	look.set_shader_parameter("now", now)
	petals.set_shader_parameter("now", now)
