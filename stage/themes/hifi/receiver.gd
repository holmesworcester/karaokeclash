extends "res://themes/hifi/machine.gd"
## A receiver with a spectrum display, a row of tone sliders that ride on it, and one very large knob.

const Bars := preload("res://themes/hifi/bars.gd")
const BACK := Vector3(0, 0, -1.7)
const FRONT := Vector3(0, 0, 0.7)
const DISPLAY := Vector3(0, 0, 1.4)
const KNOB := Vector3(0, 0, 2.0)
var bars := Bars.new()
var knob: MeshInstance3D
var sliders := MultiMesh.new()

func build() -> void:
	tags = [["BOX", Vector3(1.9, 0.87, -0.4), BACK], ["WATTS", Vector3(-0.3, 0.7, 0.6), Vector3.ZERO], ["KNOB", Vector3(1.55, -0.4, 1.1), KNOB], ["LIGHTS", Vector3(-1.9, 0.7, 1.0), DISPLAY]]
	Kit.solid(self, tone, "receiver", func(kit) -> void:
		kit.away = BACK
		kit.put("black", Kit.slab(Vector3(4.6, 1.75, 1.8), 0.06))
		for x in [-1.8, 1.8]:
			kit.put("matte", Kit.rod(0.2, 0.12), Vector3(x, -0.93, 0.5))
		kit.away = Vector3(0, 0, -0.1)
		kit.innards(4.2, 1.4, 0.6)
		kit.away = FRONT
		kit.put("black", Kit.slab(Vector3(4.66, 1.62, 0.12), 0.05), Vector3(0, 0, 0.88))
		kit.put("satin", Kit.slab(Vector3(4.68, 0.05, 0.14), 0.02), Vector3(0, -0.06, 0.89))
		kit.put("matte", Kit.slab(Vector3(2.9, 0.74, 0.05), 0.03), Vector3(-0.72, 0.38, 0.935))
		kit.away = KNOB
		kit.put("chrome", Kit.ring(0.52, 0.60, 48), Vector3(1.55, 0.05, 0.95), Vector3(PI / 2, 0, 0))
		kit.put("spun", Kit.card(0.84, 0.84), Vector3(1.55, 0.05, 1.275))
		kit.away = FRONT
		for n in 12:
			kit.put("matte", Kit.slab(Vector3(0.03, 0.46, 0.02), 0.005), Vector3(-2.05 + n * 0.242, -0.44, 0.945))
		for n in 4:
			kit.put("satin", Kit.slab(Vector3(0.2, 0.09, 0.1), 0.025), Vector3(1.12 + n * 0.29, -0.68, 0.96)))
	var face := Kit.solid(shelf(FRONT), tone, "receiver face", func(kit) -> void: kit.put("paper", Kit.card(4.5, 1.56), Vector3(0, 0, 0.945)))
	var print_ := Kit.face(self, "receiver face", Vector2i(1440, 500), _face)
	face.set_surface_override_material(0, print_)
	shelf(DISPLAY).add_child(bars)
	bars.dress(tone, 12, 10, Vector2(2.76, 0.62))
	bars.position = Vector3(-0.72, 0.38, 0.965)
	knob = Kit.solid(shelf(KNOB), tone, "knob", func(kit) -> void:
		kit.put("chrome", Kit.can(0.44, 0.49, 0.34, 56), Vector3.ZERO, Vector3(PI / 2, 0, 0))
		kit.put("own", Kit.slab(Vector3(0.07, 0.24, 0.04), 0.015), Vector3(0, 0.25, 0.185)), {own = Kit.lamp(tone)})
	knob.position = Vector3(1.55, 0.05, 1.1)
	sliders.transform_format = MultiMesh.TRANSFORM_3D
	var one := Kit.new()
	one.put("chrome", Kit.slab(Vector3(0.15, 0.09, 0.13), 0.025))
	sliders.mesh = one.whole()
	sliders.instance_count = 12
	var row := MultiMeshInstance3D.new()
	row.multimesh = sliders
	row.material_override = Kit.look("chrome", tone)
	row.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	shelf(FRONT).add_child(row)

func _face(on: Control) -> void:
	var c := Vector2(1216, 234)
	for k in 11:
		var ray := Vector2.from_angle(PI * 0.75 + k * PI * 0.15)
		on.draw_line(c + ray * 200, c + ray * 214, CREAM, 5, true)
	words(on, "ADEQUON®", Vector2(1030, 40), 26, CREAM, true)
	words(on, "LESS", Vector2(1040, 420), 22, CREAM, false, true)
	words(on, "MORE", Vector2(1394, 420), 22, CREAM, false, true)
	for n in 12:
		words(on, ["31", "62", "99", "125", "250", "500", "1K", "2K", "4K", "8K", "16K", "OK"][n], Vector2(64 + n * 77.4, 494), 18, CREAM, false, true)

func work(stage: Node, lane, delta: float) -> void:
	bars.follow(stage, lane, delta)
	knob.rotation.z = 2.2 - 4.4 * clampf(0.12 + 0.35 * wake + 0.53 * loud, 0, 1)
	for n in 12:
		sliders.set_instance_transform(n, Transform3D(Basis.IDENTITY, Vector3(-2.05 + n * 0.242, -0.62 + 0.36 * bars.level[n], 1.0)))
