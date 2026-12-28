extends MultiMeshInstance3D
## Chips of stone and oak. Each one is knocked off once and falls by itself.

const ROOM := 360
var thrown: Array[Dictionary] = []
var next := 0
var rng := RandomNumberGenerator.new()

func _init() -> void:
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = """shader_type spatial;
render_mode unshaded, shadows_disabled;
varying vec3 n;
void vertex() { n = normalize(mat3(MODEL_MATRIX) * NORMAL); }
void fragment() { ALBEDO = COLOR.rgb * (.22 + .9 * max(0., dot(normalize(n), normalize(vec3(.4, -.3, .8))))); }"""
	var chip := SphereMesh.new()   # So few sides that it is a splinter.
	chip.radius = 0.5
	chip.height = 0.7
	chip.radial_segments = 5
	chip.rings = 1
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_colors = true
	multimesh.mesh = chip
	multimesh.instance_count = ROOM
	material_override = look
	extra_cull_margin = 40
	cast_shadow = SHADOW_CASTING_SETTING_OFF
	for k in ROOM:
		thrown.append({age = 9.0, life = 1.0})
		multimesh.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ZERO), Vector3.ZERO))

## None falls below `low`, where somebody else's window begins.
func knock(at: Vector3, count: int, force: float, color: Color, low: float) -> void:
	for n in count:
		var a := rng.randf_range(-0.25, PI + 0.25)
		var out := Vector3(cos(a), sin(a) * 0.75, rng.randf_range(0.2, 0.9))
		thrown[next] = {age = 0.0, life = rng.randf_range(0.6, 1.1), at = at + out * force * 0.10, way = out * rng.randf_range(0.5, 1.25) * force,
			axis = Vector3(rng.randf_range(-1, 1), rng.randf_range(-1, 1), 0.3).normalized(), spin = rng.randf_range(6, 20), fall = force * 2.4, low = low,
			size = Vector3(rng.randf_range(0.6, 1.4), rng.randf_range(0.5, 1.0), rng.randf_range(0.5, 0.9)) * force * 0.046}
		multimesh.set_instance_color(next, color * rng.randf_range(0.55, 1.0))
		next = (next + 1) % ROOM

func step(delta: float) -> void:
	for k in ROOM:
		var it := thrown[k]
		if it.age > it.life:
			continue
		it.age += delta
		var t: float = it.age
		var spot: Vector3 = it.at + it.way * t + Vector3(0, -it.fall * t * t, 0)
		var small := clampf(minf((it.life - t) * 6, (spot.y - it.low) * 8), 0, 1)
		multimesh.set_instance_transform(k, Transform3D(Basis(it.axis, it.spin * t) * Basis.from_scale(it.size * small), spot))
