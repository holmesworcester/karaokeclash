extends RefCounted
## What hangs in the air and what stays on the ground: tire smoke, sparks and fireworks, the shine around
## lamps, their beams, and the rubber. A puff or a spark is placed once, and from then on the shader knows
## where it is from its age.

const Kitten := preload("res://themes/sideshow/kitten.gd")
const PUFFS := 340
const LIFE := 3.8           ## Seconds that a puff lasts.
const SPARKS := 900
const REACH := 12.0         ## Metres of rubber to each side of the middle.
const FINE := 1024

const PUFF := """shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;
%s
uniform sampler2D cloud : repeat_enable, filter_linear_mipmap;
uniform float t;
uniform float life;
uniform vec4 car;
uniform vec4 nose;
uniform float pops;
varying vec3 at;
varying flat vec4 who;
varying flat float age;
varying flat vec3 tone;
varying vec2 turned;
void vertex() {
	who = INSTANCE_CUSTOM;              // When it came, a number of its own, how large and how thick.
	float old = t - who.x;
	age = clamp(old / life, 0., 1.);
	vec3 mid = MODEL_MATRIX[3].xyz;
	vec3 way = MODEL_MATRIX[0].xyz;     // Where it was thrown.
	mid += way * (1. - exp(-old * 1.7)) / 1.7;
	mid += vec3(.32, 0., .14) * old * old * .22;       // The wind off the bay.
	float big = who.z * (.34 + 1.75 * (1. - exp(-old * .85)));
	mid.y += .10 * big + old * .20 + .06 * old * old;
	mid += .22 * age * vec3(sin(t * .7 + who.y * 40.), 0., cos(t * .6 + who.y * 70.));
	if (old < 0. || age >= 1.) big = 0.;
	vec2 c = VERTEX.xy;
	float a = who.y * 40. + old * (fract(who.y * 7.) - .5) * 1.2;
	turned = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * c;
	vec3 right = INV_VIEW_MATRIX[0].xyz;
	vec3 up = INV_VIEW_MATRIX[1].xyz;
	at = mid + (right * c.x + up * c.y) * big;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(at, 1.);
	tone = tones[window_of(CAMERA_POSITION_WORLD)].rgb;
}
void fragment() {
	float r = length(turned) ;
	vec2 uv = turned * .23 + vec2(who.y * 7., who.y * 13.);
	float thick = texture(cloud, uv).r;
	float curl = texture(cloud, uv * 2.6 + vec2(0., t * .02)).r;
	float body = smoothstep(1., .15, r + (thick - .5) * 1.1 + (curl - .5) * .45);
	float a = body * who.w * smoothstep(0., .06, age) * pow(1. - age, 2.1);
	a *= smoothstep(-.02, .38, at.y);
	float eye = distance(CAMERA_POSITION_WORLD, at);
	a *= smoothstep(1.5, 6.5, eye);     // Never a wall right before the lens.
	// Lit from above by the searchlight, from below by the neon, and by the street all round.
	vec3 lean = normalize(INV_VIEW_MATRIX[0].xyz * turned.x + INV_VIEW_MATRIX[1].xyz * turned.y + INV_VIEW_MATRIX[2].xyz * .7);
	float relief = .62 + .75 * (thick - .5) + .5 * (curl - .5);
	vec2 to = at.xz - car.xz;
	float near = dot(to, to);
	vec3 c = vec3(.040, .033, .050) + vec3(1., .50, .18) * .040;
	c += vec3(.80, .90, 1.) * car.w * (.27 + .30 * lean.y) * exp(-near * .055);
	c += tone * nose.w * 1.35 * exp(-near * .085) * exp(-max(at.y, 0.) * 1.05);
	c += tone * .040;
	float fore = dot(normalize(to + .001), nose.xy);
	c += vec3(.85, .93, 1.) * nose.z * .50 * smoothstep(.72, .97, fore) * exp(-near * .02) * exp(-at.y * .5);
	c += vec3(1., .45, .10) * pops * 1.5 * exp(-near * .18);
	ALBEDO = c * relief * 1.25;
	ALPHA = clamp(a, 0., .92);
}
"""

const SPARK := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
uniform float t;
varying flat vec4 who;
varying flat float age;
varying vec2 q;
vec3 place(vec3 from, vec3 way, float old, float drag, float fall) {
	return from + way * (1. - exp(-old * drag)) / drag - vec3(0., fall * old * old * .5, 0.);
}
void vertex() {
	who = INSTANCE_CUSTOM;          // When it came, how long it lasts, its color and its size.
	float old = t - who.x;
	age = old / who.y;
	vec3 from = MODEL_MATRIX[3].xyz;
	vec3 way = MODEL_MATRIX[0].xyz;
	float drag = MODEL_MATRIX[1].x;
	float fall = MODEL_MATRIX[1].y;
	vec3 now = place(from, way, old, drag, fall);
	vec3 was = place(from, way, max(0., old - MODEL_MATRIX[1].z), drag, fall);
	if (MODEL_MATRIX[2].x > .5 && now.y < .03) { now.y = .03; was.y = .03; }
	q = VERTEX.xy;
	vec3 eye = CAMERA_POSITION_WORLD;
	vec3 along = now - was + vec3(0., .0001, 0.);
	vec3 side = normalize(cross(along, eye - now));
	float thin = who.w * max(1., distance(eye, now) * .0016 / who.w);
	vec3 a = mix(was, now, q.y * .5 + .5) + side * q.x * thin + normalize(along) * q.y * thin;
	if (old < 0. || age > 1.) a = vec3(0., -99., 0.);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(a, 1.);
}
void fragment() {
	vec3 c = .5 + .5 * cos(6.2832 * (who.z + vec3(0., .33, .67)));
	c = who.z > 1.5 ? vec3(1., .44, .09) : c;
	float hot = exp(-age * 5.) * (who.z > 1.5 ? .16 : 1.);
	float a = smoothstep(1., .1, abs(q.x)) * smoothstep(-1.1, 1., q.y) * (1. - age * age);
	if (who.w > .05 && who.z > 1.5) a = exp(-dot(q, q) * 3.2) * (1. - age) * .8;   // Fire has no edges.
	a *= mix(1., .55 + .45 * sin(t * 60. + who.x * 900. + who.w * 5000.), smoothstep(.4, .8, age));
	ALBEDO = mix(c * 1.5, vec3(2.), hot) * a;
}
"""

## The shine around a lamp, as the lens sees it: strongest where the lamp looks into it.
const HALO := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
%s
uniform float lamps;
uniform float beat;
varying flat vec4 who;
varying vec2 q;
varying flat float much;
void vertex() {
	who = INSTANCE_CUSTOM;          // Its color, and whether it looks one way (1), all round (0) or has the mic's color (2).
	vec3 mid = MODEL_MATRIX[3].xyz;
	vec3 to = CAMERA_POSITION_WORLD - mid;
	float far = length(to); to /= far;
	float big = length(MODEL_MATRIX[0].xyz);
	much = 1.;
	if (who.w > .5 && who.w < 1.5) {
		float facing = max(0., dot(to, -normalize(MODEL_MATRIX[2].xyz)));
		much = (.08 * step(.05, facing) + .55 * pow(facing, 9.) + .55 * pow(facing, 60.)) * lamps;
		big *= .55 + .75 * pow(facing, 14.);
	}
	if (who.w > 1.5) who.rgb = tones[window_of(CAMERA_POSITION_WORLD)].rgb;
	mid += to * min(.45, far * .2);
	q = VERTEX.xy;
	vec3 a = mid + (INV_VIEW_MATRIX[0].xyz * q.x + INV_VIEW_MATRIX[1].xyz * q.y) * big;
	much *= smoothstep(.8, 4., far);
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(a, 1.);
}
void fragment() {
	float r = length(q);
	float core = exp(-r * r * 42.) * 1.1;
	float bloom = pow(max(0., 1. - r), 3.) * .30;
	float star = exp(-abs(q.y) * 46.) * pow(max(0., 1. - abs(q.x)), 3.) * .55;
	star += exp(-abs(q.x) * 60.) * pow(max(0., 1. - abs(q.y) * 1.7), 3.) * .20;
	ALBEDO = who.rgb * (core + bloom + star) * much * smoothstep(1., .8, r);
}
"""

const BEAM := """shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
uniform sampler2D cloud : repeat_enable, filter_linear_mipmap;
uniform float t;
uniform float power = 1.;
uniform vec3 color : source_color = vec3(1., .92, .78);
uniform vec4 car;
uniform vec4 nose;
varying vec3 at;
varying vec3 n;
varying float along;
void vertex() {
	at = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz;
	n = normalize(transpose(inverse(mat3(MODEL_MATRIX))) * NORMAL);   // It is drawn out a lot.
	along = .5 - VERTEX.y;                // From 0 at the lamp to 1.
}
void fragment() {
	vec3 view = normalize(CAMERA_POSITION_WORLD - at);
	float edge = pow(abs(dot(normalize(n), view)), 2.2);
	float dust = .45 + 1.1 * texture(cloud, at.xz * .06 + vec2(at.y * .09 - t * .015, t * .02)).r;
	float eye = distance(CAMERA_POSITION_WORLD, at);
	// It thins out before the car, so there is no seam where the two meet.
	vec2 to = at.xz - car.xz;
	vec2 past = max(abs(vec2(dot(to, vec2(-nose.y, nose.x)), dot(to, nose.xy))) - vec2(.9, 2.2), 0.);
	dust *= smoothstep(0., 1.3, length(vec3(past, max(at.y - 1.7, 0.))));
	ALBEDO = color * edge * dust * power * pow(1. - along, 1.6) * smoothstep(0., .02, along) * smoothstep(.6, 3., eye) * smoothstep(0., .25, at.y);
}
"""

var puffs: MultiMesh
var sparks: MultiMesh
var halos: MultiMesh
var looks: Array[ShaderMaterial] = []   ## All of them, for what changes in every frame.
var glare: ShaderMaterial
var rubber: SubViewport
var _brush: Control
var _strokes: Array = []
var _next := 0
var _spark := 0
var _fade := 0
var _dice := RandomNumberGenerator.new()

func _init(on: Node3D, lamps: Array) -> void:
	_dice.seed = 88
	puffs = _many(on, PUFFS, _look(PUFF % Kitten.WINDOWS), 2)
	sparks = _many(on, SPARKS, _look(SPARK), 3)
	glare = _look(HALO % Kitten.WINDOWS)
	halos = _many(on, lamps.size(), glare, 4)
	for k in lamps.size():
		halo(k, lamps[k][0], lamps[k][1])
	for many in [puffs, sparks]:
		for k in many.instance_count:
			many.set_instance_custom_data(k, Color(-999, 0.5, 1, 1))
	rubber = SubViewport.new()
	rubber.size = Vector2i(FINE, FINE)
	rubber.disable_3d = true
	rubber.render_target_clear_mode = SubViewport.CLEAR_MODE_ONCE
	rubber.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_brush = Control.new()
	_brush.size = Vector2(FINE, FINE)
	_brush.draw.connect(_paint)
	rubber.add_child(_brush)
	on.add_child(rubber)
	_old_rings()

func _look(code: String) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = code
	it.set_shader_parameter("life", LIFE)
	looks.append(it)
	return it

func _many(on: Node3D, count: int, look: Material, order: int) -> MultiMesh:
	var card := QuadMesh.new()
	card.size = Vector2(2, 2)
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.use_custom_data = true
	many.mesh = card
	many.instance_count = count
	var it := MultiMeshInstance3D.new()
	it.multimesh = many
	it.material_override = look
	it.custom_aabb = AABB(Vector3.ONE * -300, Vector3.ONE * 600)
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	look.render_priority = order
	on.add_child(it)
	return many

func halo(k: int, where: Transform3D, color: Color) -> void:
	halos.set_instance_transform(k, where)
	halos.set_instance_custom_data(k, color)

func puff(at: Vector3, way: Vector3, clock: float, size: float, thick: float) -> void:
	puffs.set_instance_transform(_next, Transform3D(Basis(way, Vector3.UP, Vector3.BACK), at))
	puffs.set_instance_custom_data(_next, Color(clock, _dice.randf(), size, thick))
	_next = (_next + 1) % PUFFS

## `hue` runs once round the colors from 0 to 1, and 2 is fire. `drag` slows it and `fall` pulls it down.
func spark(at: Vector3, way: Vector3, clock: float, life: float, hue: float, size: float, drag := 1.2, fall := 9.0, trail := 0.05, floor_ := true) -> void:
	sparks.set_instance_transform(_spark, Transform3D(Basis(way, Vector3(drag, fall, trail), Vector3(1.0 if floor_ else 0.0, 0, 1)), at))
	sparks.set_instance_custom_data(_spark, Color(clock, life, hue, size))
	_spark = (_spark + 1) % SPARKS

## A shell over the roofs.
func firework(at: Vector3, clock: float, hue: float, big: float) -> void:
	for k in 90:
		var way := Vector3(_dice.randfn(), _dice.randfn(), _dice.randfn()).normalized() * big * _dice.randf_range(0.82, 1.0)
		spark(at, way, clock + 0.002 * k, _dice.randf_range(1.5, 2.3), hue + (0.08 if k % 3 else 0.5), 0.16, 1.7, 3.2, 0.16, false)
	for k in 14:
		spark(at, Vector3(_dice.randfn(), _dice.randfn(), _dice.randfn()) * big * 0.12, clock, 0.5, 2, 0.4, 2.0, 0.0, 0.02, false)

# Rubber

func skid(from: Vector3, to: Vector3, wide: float, dark: float) -> void:
	_strokes.append([_on_sheet(from), _on_sheet(to), wide / (2 * REACH) * FINE, dark])

static func _on_sheet(at: Vector3) -> Vector2:
	return (Vector2(at.x, at.z) / (2 * REACH) + Vector2(0.5, 0.5)) * FINE

## Somebody has been here before.
func _old_rings() -> void:
	for n in 13:
		var mid := Vector3(_dice.randf_range(-3, 3), 0, _dice.randf_range(-3, 3))
		var wide := _dice.randf_range(2.0, 5.0)
		var from := _dice.randf() * TAU
		var long := _dice.randf_range(2.5, 6.2)
		for apart in [0.0, 1.45]:
			for k in 120:
				var a := from + long * k / 120.0
				var b := from + long * (k + 1) / 120.0
				var r: float = wide + apart + 0.10 * sin(k * 0.07 + n)
				skid(mid + Vector3(cos(a), 0, sin(a)) * r, mid + Vector3(cos(b), 0, sin(b)) * r, 0.22, 0.62 * sin(PI * (k + 1) / 122.0))

func draw_rubber(playing: bool) -> void:
	_fade += 1
	_brush.queue_redraw()
	if not playing:
		_fade = 1

func _paint() -> void:
	if _fade % 40 == 0:   # It wears off, very slowly.
		_brush.draw_rect(Rect2(0, 0, FINE, FINE), Color(0, 0, 0, 0.022))
	for it in _strokes:
		var way: Vector2 = (it[1] - it[0]).normalized()
		var side: Vector2 = way.orthogonal() * it[2] / 2
		var over: Vector2 = way * 0.4
		var soft := Color(1, 1, 1, it[3] * 0.65)
		var hard := Color(1, 1, 1, it[3])
		# Two dark edges and a paler middle, as a tire that is pushed sideways leaves.
		_brush.draw_colored_polygon(PackedVector2Array([it[0] - side - over, it[1] - side + over, it[1] + side + over, it[0] + side - over]), soft)
		for edge in [-0.72, 0.72]:
			_brush.draw_colored_polygon(PackedVector2Array([it[0] + side * (edge - 0.26) - over, it[1] + side * (edge - 0.26) + over, it[1] + side * (edge + 0.26) + over, it[0] + side * (edge + 0.26) - over]), hard)
	_strokes.clear()

## The light of a lamp in the haze: a cone that hangs from its tip.
static func cone(wide: float) -> CylinderMesh:
	var it := CylinderMesh.new()
	it.top_radius = 0.02
	it.bottom_radius = wide
	it.height = 1.0
	it.radial_segments = 24
	it.rings = 6
	it.cap_top = false
	it.cap_bottom = false
	return it
