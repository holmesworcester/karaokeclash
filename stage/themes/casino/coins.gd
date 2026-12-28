extends MultiMeshInstance3D
## A purse of coins. Each one is thrown once and falls by itself.

const ROOM := 220
var thrown: Array[Dictionary] = []
var next := 0
var rng := RandomNumberGenerator.new()

func _init() -> void:
	var gold := StandardMaterial3D.new()
	gold.albedo_color = Color(1.0, 0.74, 0.2)
	gold.metallic = 0.9
	gold.roughness = 0.22
	gold.emission_enabled = true
	gold.emission = Color(0.55, 0.3, 0.02)
	var coin := CylinderMesh.new()
	coin.top_radius = 0.17
	coin.bottom_radius = 0.17
	coin.height = 0.045
	coin.radial_segments = 20
	coin.rings = 1
	coin.material = gold
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.mesh = coin
	multimesh.instance_count = ROOM
	for k in ROOM:
		thrown.append({age = 9.0, life = 1.0})
		multimesh.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ZERO), Vector3.ZERO))
	cast_shadow = SHADOW_CASTING_SETTING_OFF

func throw(at: Vector3, count: int, force: float) -> void:
	for n in count:
		thrown[next] = {age = -0.012 * n, life = rng.randf_range(0.8, 1.3), at = at,
			way = Vector3(rng.randf_range(-1, 1) * 2.6, rng.randf_range(0.6, 1.25) * 5.4, rng.randf_range(0.4, 3.0)) * force,
			axis = Vector3(rng.randf_range(-1, 1), rng.randf_range(-0.3, 0.3), rng.randf_range(-1, 1)).normalized(), spin = rng.randf_range(9, 22), size = rng.randf_range(0.8, 1.25)}
		next = (next + 1) % ROOM

func step(delta: float) -> void:
	for k in ROOM:
		var it := thrown[k]
		if it.age > it.life:
			continue
		it.age += delta
		var t: float = it.age
		var size: float = 0.0 if t < 0 or t > it.life else it.size * minf(1.0, (it.life - t) * 6)
		var place := Vector3.ZERO if size == 0 else (it.at + it.way * t + Vector3(0, -8.5 * t * t, 0)) as Vector3
		multimesh.set_instance_transform(k, Transform3D(Basis(it.axis if size > 0 else Vector3.UP, it.get("spin", 0.0) * t).scaled(Vector3.ONE * size), place))
