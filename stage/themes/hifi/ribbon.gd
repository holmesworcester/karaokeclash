extends MeshInstance2D
## Five parallel stripes along a route that turns round corners. They race in from the start, run out at the
## end, and carry the singer's voice along as a ripple and each hit as a light.

const Kit := preload("res://themes/hifi/kit.gd")
const PAST := 40
const CODE := """shader_type canvas_item;
uniform vec3 tones[5]; uniform vec2 past[40]; uniform float slip; uniform float stride; uniform float travel;
uniform float wide; uniform float head; uniform float tail; uniform float glow; uniform vec4 page; uniform bool bed;
varying vec2 at;
void vertex() { at = VERTEX; }
void fragment() {
	float s = UV.x; float v = UV.y;
	float n = clamp(s / stride - slip, 0., 38.99); int k = int(n);
	vec2 was = mix(past[k], past[k + 1], fract(n));
	float soft = fwidth(v) * .7;
	vec4 c = vec4(0.);
	if (at.x < page.x || at.y < page.y || at.x > page.z || at.y > page.w) discard;
	if (bed) c = vec4(tones[4], smoothstep(1.24, 1.24 - soft, abs(v)) * smoothstep(0., 2., head + wide * .2 - s) * smoothstep(-1., 1., s - tail));
	for (int i = 0; i < 5; i++) {
		float f = float(i);
		float mid = -1. + (f + .5) * .4;
		mid += was.x * .30 * sin((s - travel) / wide * 1.9 + f * .55) * (.6 + .4 * sin(s / wide * .7));
		float a = smoothstep(.178 + soft, .178 - soft, abs(v - mid));
		// The ends are cut in steps, like speed lines.
		float cut = f * wide * .42;
		a *= smoothstep(-1., 1., head - cut - s) * smoothstep(-1., 1., s - tail + cut);
		vec3 tone = mix(tones[i], vec3(1.), clamp(was.y, 0., 1.) * .75) * glow;
		c = mix(vec4(c.a > 0. ? c.rgb : tone, c.a), vec4(tone, 1.), a);
	}
	COLOR = c;
}"""

var total := 0.0
var wide := 0.0
var on := false
var come := 0.0          ## 0 to 1, how far the stripes have run in.
var gone := 1.0          ## 0 to 1, how far they have run out.
var quick := 0.7         ## Seconds to run in, and to run out.
var away := 0.3
var look: ShaderMaterial

## `bed` puts black under the stripes, for a figure that has to be read.
func _init(points: PackedVector2Array, wide_: float, tones: PackedVector3Array, page: Rect2, quick_: float, away_: float, bed := false) -> void:
	wide = wide_
	quick = quick_
	away = away_
	look = Kit.shader(CODE)
	look.set_shader_parameter("tones", tones)
	look.set_shader_parameter("wide", wide)
	look.set_shader_parameter("page", Vector4(page.position.x, page.position.y, page.end.x, page.end.y))
	look.set_shader_parameter("bed", bed)
	material = look
	visible = false
	_lay(bend(points, wide * 0.95))

## Round corners for a route.
static func bend(points: PackedVector2Array, r: float) -> PackedVector2Array:
	var path := PackedVector2Array([points[0]])
	for n in range(1, points.size() - 1):
		var a := (points[n - 1] - points[n]).normalized()
		var b := (points[n + 1] - points[n]).normalized()
		var half := a.angle_to(b) / 2
		var far := absf(r / tan(half))
		far = minf(far, minf(points[n].distance_to(points[n - 1]), points[n].distance_to(points[n + 1])) * 0.5)
		var from := points[n] + a * far
		var to := points[n] + b * far
		for k in 13:
			var t := k / 12.0
			# A quarter circle, near enough: a curve with its weight on the corner.
			var w := cos(PI / 2 - absf(half))
			var d := (1 - t) * (1 - t) + 2 * w * t * (1 - t) + t * t
			path.append(((1 - t) * (1 - t) * from + 2 * w * t * (1 - t) * points[n] + t * t * to) / d)
	path.append(points[-1])
	return path

func _lay(path: PackedVector2Array) -> void:
	var spots := PackedVector3Array()
	var uvs := PackedVector2Array()
	var order := PackedInt32Array()
	for n in path.size():
		var ahead := (path[mini(n + 1, path.size() - 1)] - path[maxi(n - 1, 0)]).normalized()
		if n > 0:
			total += path[n].distance_to(path[n - 1])
		for side in [-1.0, 1.0]:
			var p: Vector2 = path[n] + ahead.orthogonal() * side * wide * -0.75
			spots.append(Vector3(p.x, p.y, 0))
			uvs.append(Vector2(total, side * 1.5))
		if n > 0:
			var k := n * 2
			order.append_array([k - 2, k - 1, k, k, k - 1, k + 1])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = spots
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = order
	mesh = ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)

func run(on_: bool) -> void:
	if on_ and not on:
		come = 0.0
		gone = 0.0
	on = on_

func step(delta: float) -> void:
	if on:
		come = minf(1.0, come + delta / quick)
	else:
		gone = minf(1.0, gone + delta / away)
	visible = come > 0 and gone < 1
	if visible:
		var long := total + wide * 1.8
		look.set_shader_parameter("head", long * (1.0 - pow(1.0 - come, 3)))
		look.set_shader_parameter("tail", long * gone * gone if not on else -9.0)

func carry(past: PackedVector2Array, slip: float, stride: float, travel: float, glow: float) -> void:
	for pair in [["past", past], ["slip", slip], ["stride", stride], ["travel", travel], ["glow", glow]]:
		look.set_shader_parameter(pair[0], pair[1])
