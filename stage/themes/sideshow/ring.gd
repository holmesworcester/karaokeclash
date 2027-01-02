extends Node3D
## Everybody around the pit: rows of kittens who jump on the beat, film and wave, and behind them a ring
## of cars with their lamps on it. The long ones are lowriders and hop.

const Car := preload("res://themes/sideshow/car.gd")
const Kitten := preload("res://themes/sideshow/kitten.gd")
const FAR := 15.4           ## From the middle to a parked car.
const KINDS := ["coupe", "boat", "wagon", "boat", "coupe", "wagon", "boat", "coupe", "wagon", "boat", "coupe", "boat"]
const PAINTS := [Color(0.85, 0.32, 0.02), Color(0.02, 0.42, 0.40), Color(0.75, 0.75, 0.80), Color(0.62, 0.02, 0.05), Color(0.10, 0.55, 0.06), Color(0.06, 0.07, 0.10),
	Color(0.40, 0.06, 0.62), Color(0.95, 0.62, 0.02), Color(0.10, 0.20, 0.70), Color(0.90, 0.16, 0.42), Color(0.80, 0.80, 0.72), Color(0.02, 0.28, 0.62)]
const TOPS := {coupe = 1.33, boat = 1.40, wagon = 1.76}

const HOP := 0.22           ## How far a lowrider's nose comes up, in radians.
const SECTORS := 14
const HERE := 9.5           ## Closer than this to the camera they have all their hairs.

var fur: ShaderMaterial
var smooth: ShaderMaterial  ## Without hairs, for far away and for puddles.
var looks: Array[ShaderMaterial] = []
var spots := []             ## Of each car: [where it stands, kind, its place among its kind].
var lamps: Array[Transform3D] = []   ## Two to a car, looking out of it.
var _many := {}
var _near: Array[MultiMeshInstance3D] = []
var _far: Array[MultiMeshInstance3D] = []

func _init(real: int, glass: int) -> void:
	var dice := RandomNumberGenerator.new()
	dice.seed = 880
	var per := {}
	for k in KINDS.size():   # Three to a corner, so that the four streets stay open.
		var a: float = (floorf(k / 3.0) + 0.5) * PI / 2 + (k % 3 - 1) * 0.385 + dice.randf_range(-0.03, 0.03)
		var far := FAR + dice.randf_range(-0.2, 0.6)
		var turn := Basis(Vector3.UP, PI / 2 - a + dice.randf_range(-0.16, 0.16))   # The nose is at -z and looks at the middle.
		var where := Transform3D(turn, Vector3(cos(a), 0, sin(a)) * far)
		var kind: String = KINDS[k]
		per[kind] = per.get(kind, 0) + 1
		spots.append([where, kind, per[kind] - 1])
		var what: Dictionary = Car.KINDS[kind]
		for x in [-0.70, 0.70]:
			lamps.append(where * Transform3D(Basis.IDENTITY, Vector3(x, 0.72 if kind != "wagon" else 0.86, -what.half.y - 0.02)))
	for kind in per:
		var many := MultiMesh.new()
		many.transform_format = MultiMesh.TRANSFORM_3D
		many.use_custom_data = true
		many.mesh = Car.parked(kind)
		many.instance_count = per[kind]
		var look := Car.look(kind, true)
		looks.append(look)
		var it := MultiMeshInstance3D.new()
		it.multimesh = many
		it.material_override = look
		it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		it.custom_aabb = AABB(Vector3(-22, -1, -22), Vector3(44, 6, 44))
		add_child(it)
		_many[kind] = many
	for k in spots.size():
		_many[spots[k][1]].set_instance_transform(spots[k][2], spots[k][0])
		_many[spots[k][1]].set_instance_custom_data(spots[k][2], PAINTS[k])
	fur = Kitten.look()
	smooth = Kitten.look()
	smooth.set_shader_parameter("plain", true)
	var all := []
	# The ones on the cars first: on the hood, on the roof, and out of the window.
	for k in spots.size():
		var where: Transform3D = spots[k][0]
		var kind: String = spots[k][1]
		var roof: float = TOPS[kind]
		for n in dice.randi_range(1, 3):
			all.append(_one(where * Transform3D(Basis(Vector3.UP, dice.randf_range(-0.3, 0.3)), Vector3((n - 1) * 0.62 + dice.randf_range(-0.05, 0.05), roof, 0.35 + dice.randf_range(-0.2, 0.3))), dice))
		if dice.randf() < 0.7:
			all.append(_one(where * Transform3D(Basis(Vector3.UP, dice.randf_range(-0.3, 0.3)), Vector3(dice.randf_range(-0.4, 0.4), 1.12 if kind == "wagon" else 0.97, -1.15)), dice))
	# Then three rows, thinner towards the streets.
	for row in 4:
		var far: float = [10.15, 10.95, 11.8, 12.7][row]
		var room := 0.70 + 0.05 * row
		var count := int(TAU * far / room)
		for n in count:
			var a := TAU * (n + 0.5 * (row % 2)) / count + dice.randf_range(-0.012, 0.012)
			var street := absf(sin(2 * a))           # 0 where a street comes in.
			if dice.randf() > [0.93, 0.86, 0.72, 0.50][row] * clampf(0.35 + street * 1.6, 0.0, 1.0):
				continue
			var at := Vector3(cos(a), 0, sin(a)) * (far + dice.randf_range(-0.18, 0.18))
			all.append(_one(Transform3D(Basis(Vector3.UP, PI / 2 - a + dice.randf_range(-0.25, 0.25)), at), dice))
	# In sectors, so that no camera draws the ones behind it.
	var parts := []
	for k in SECTORS:
		parts.append([])
	for one in all:
		var at: Vector3 = one[0].origin
		parts[int(fposmod(atan2(at.z, at.x) / TAU, 1.0) * SECTORS) % SECTORS].append(one)
	for part in parts.filter(func(it): return not it.is_empty()):
		_near.append(Kitten.litter(Kitten.mesh(4, 5), fur, part, real))
		_near[-1].visibility_range_end = HERE
		_far.append(Kitten.litter(Kitten.mesh(3, 4), fur, part, real))
		_far[-1].visibility_range_begin = HERE
		for it in [_near[-1], _far[-1], Kitten.litter(Kitten.mesh(1, 4), smooth, part, glass)]:
			add_child(it)

static func _one(where: Transform3D, dice: RandomNumberGenerator) -> Array:
	var has := 0
	var does := Kitten.CHEER
	if dice.randf() < 0.34:
		has += Kitten.HAS_PHONE
		does = Kitten.FILM
	if dice.randf() < 0.14:
		has += Kitten.HAS_SHADES
	if dice.randf() < 0.12:
		has += Kitten.HAS_CHAIN
	if dice.randf() < 0.24:
		has += Kitten.HAS_HAT
	where.basis = where.basis.scaled(Vector3.ONE * dice.randf_range(0.92, 1.18))
	return [where, [0, 1, 2, 3, 4, 5, 6, 7, 0, 1, 4, 7][dice.randi() % 12], dice.randf(), has, does]

## Fewer hairs when the GPU is needed elsewhere.
func fuss(level: int) -> void:
	for it in _near:
		it.multimesh.mesh = Kitten.mesh([4, 4, 3, 3, 2][level], [5, 4, 4, 4, 4][level])
	for it in _far:
		it.multimesh.mesh = Kitten.mesh([4, 3, 2, 1, 1][level], 4)
		it.material_override = fur if level < 3 else smooth

## Where the lowriders stand, as angles round the pit.
func lowriders() -> Array:
	return spots.filter(func(it): return it[1] == "boat").map(func(it): return atan2(it[0].origin.z, it[0].origin.x))

## The lowriders hop on the beat, one side of the ring and then the other, and the rest shake with their engines.
func step(clock: float, beat: float, loud: float, playing: bool) -> void:
	for k in spots.size():
		var where: Transform3D = spots[k][0]
		var up := 0.0
		if spots[k][1] == "boat" and playing:
			var on := beat + (0.0 if k % 2 else 1.0)
			var f := fposmod(on / 2.0, 1.0) * 2.0
			up = HOP * loud * maxf(0.0, 4 * f * (1 - f)) if f < 1 else 0.03 * loud * absf(sin(f * 12.0)) * (2 - f)
		var rev := 0.004 * loud * sin(clock * 38.0 + k * 2.0)
		var back := Vector3(0, 0.36, 1.5)
		var lift := Transform3D(Basis(Vector3.RIGHT, up) * Basis(Vector3.BACK, rev), back) * Transform3D(Basis.IDENTITY, -back)
		_many[spots[k][1]].set_instance_transform(spots[k][2], where * lift)
