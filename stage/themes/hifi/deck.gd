extends "res://themes/hifi/machine.gd"
## A front-loading cassette deck. Its door opens softly while nobody sings, takes a tape when a turn comes
## near, and both needles follow the voice.

const Tape := preload("res://themes/hifi/tape.gd")
const Lane := preload("res://core/lane.gd")
const BACK := Vector3(0, 0, -1.7)
const FRONT := Vector3(0, 0, 0.8)
const KNOBS := Vector3(0, 0, 1.5)
const DOOR := Vector3(0, 0, 2.2)
var tape := Tape.new()
var door := Node3D.new()
var play: MeshInstance3D
var needles: Array[Node3D] = []
var peak: ShaderMaterial
var ajar := 0.0           ## The door, on a damped spring.
var _swing := 0.0
var drop := 0.0           ## The tape on its way in.

func build() -> void:
	tags = [["BOX", Vector3(1.9, 0.9, -0.4), BACK], ["ELECTRICITY", Vector3(-0.4, 0.7, 0.55), Vector3.ZERO], ["KNOBS", Vector3(1.86, -0.6, 1.0), KNOBS], ["DOOR", Vector3(-1.8, 0.8, 0.95), DOOR]]
	Kit.solid(self, tone, "deck", func(kit) -> void:
		kit.away = BACK
		kit.put("black", Kit.slab(Vector3(4.6, 1.8, 1.7), 0.06))
		for x in [-1.8, 1.8]:
			kit.put("matte", Kit.rod(0.2, 0.12), Vector3(x, -0.95, 0.5))
		kit.away = Vector3(0, 0, -0.1)
		kit.innards(4.2, 1.45, 0.55)
		kit.away = FRONT
		kit.put("satin", Kit.slab(Vector3(4.66, 1.66, 0.1), 0.04), Vector3(0, 0, 0.84))
		kit.put("matte", Kit.slab(Vector3(1.86, 1.18, 0.05), 0.04), Vector3(-1.26, 0.16, 0.89))
		kit.away = KNOBS
		for x in [0.42, 1.62]:
			kit.put("black", Kit.slab(Vector3(1.14, 0.74, 0.1), 0.05), Vector3(x, 0.38, 0.9))
		for n in 6:
			if n != 2:
				kit.put("black" if n else "red", Kit.slab(Vector3(0.27, 0.15, 0.18), 0.03), Vector3(-2.04 + n * 0.31, -0.64, 0.94))
		for x in [0.1, 0.62]:
			kit.put("chrome", Kit.rod(0.13, 0.2, 28), Vector3(x, -0.42, 0.98), Vector3(PI / 2, 0, 0))
			kit.put("spun", Kit.card(0.24, 0.24), Vector3(x, -0.42, 1.085))
		for x in [1.2, 1.86]:
			kit.put("chrome", Kit.rod(0.27, 0.26, 36), Vector3(x, -0.38, 1.0), Vector3(PI / 2, 0, 0))
			kit.put("spun", Kit.card(0.48, 0.48), Vector3(x, -0.38, 1.135))
			kit.put("ink", Kit.slab(Vector3(0.03, 0.16, 0.02), 0.005), Vector3(x + 0.07, -0.26, 1.145), Vector3(0, 0, -0.5)))
	var face := Kit.solid(shelf(FRONT), tone, "deck face", func(kit) -> void: kit.put("satin", Kit.card(4.5, 1.58), Vector3(0, 0, 0.893)))
	face.set_surface_override_material(0, Kit.face(self, "deck face", Vector2i(1440, 506), _face))
	var scale_ := Kit.face(self, "meter", Vector2i(512, 316), _meter)
	var knobs := shelf(KNOBS)
	for x in [0.42, 1.62]:
		var dial := Kit.solid(knobs, tone, "dial", func(kit) -> void: kit.put("paper", Kit.card(1.0, 0.61), Vector3(0, 0, 0.955)))
		dial.position = Vector3(x, 0.38, 0)
		dial.set_surface_override_material(0, scale_)
		var arm := Kit.solid(knobs, tone, "needle", func(kit) -> void: kit.put("ink", Kit.slab(Vector3(0.022, 0.46, 0.012), 0.003), Vector3(0, 0.29, 0)))
		arm.position = Vector3(x, 0.10, 0.975)
		needles.append(arm)
	peak = Kit.lamp(Color.RED)
	Kit.solid(knobs, tone, "peak", func(kit) -> void: kit.put("own", Kit.ball(0.045), Vector3(1.02, 0.62, 0.95)), {own = peak})
	play = Kit.solid(knobs, tone, "play", func(kit) -> void: kit.put("own", Kit.slab(Vector3(0.27, 0.15, 0.18), 0.03)))
	door.position = Vector3(-1.26, -0.42, 0.93)
	shelf(DOOR).add_child(door)
	Kit.solid(door, tone, "door", func(kit) -> void:
		kit.put("smoke", Kit.slab(Vector3(1.8, 1.14, 0.04), 0.02), Vector3(0, 0.58, 0.17))
		for y in [0.04, 1.12]:
			kit.put("chrome", Kit.slab(Vector3(1.84, 0.07, 0.2), 0.025), Vector3(0, y, 0.09))
		for x in [-0.9, 0.9]:
			kit.put("chrome", Kit.slab(Vector3(0.06, 1.14, 0.2), 0.025), Vector3(x, 0.58, 0.09)))
	door.add_child(tape)
	tape.dress(tone, tones)
	tape.scale = Vector3.ONE * 0.41

func _face(on: Control) -> void:
	words(on, "ADEQUON®", Vector2(726, 492), 26, INK, true)
	for k in 6:
		words(on, ["REC", "◀◀", "PLAY", "▶▶", "STOP", "WHY"][k], Vector2(67 + k * 99, 505), 17, INK, false, true)
	words(on, "BIAS", Vector2(752, 302), 18, INK, false, true)
	words(on, "MORE BIAS", Vector2(918, 302), 18, INK, false, true)
	for c in [Vector2(1104, 375), Vector2(1315, 375)]:
		for k in 11:
			var ray := Vector2.from_angle(PI * 0.75 + k * PI * 0.15)
			on.draw_line(c + ray * 98, c + ray * 114, INK, 4, true)
	words(on, "L", Vector2(1010, 380), 26, INK)
	words(on, "R", Vector2(1212, 380), 26, INK)

func _meter(on: Control) -> void:
	on.draw_rect(Rect2(0, 0, 512, 316), Color(1.0, 0.93, 0.72))
	var c := Vector2(256, 304)
	on.draw_arc(c, 214, -PI * 0.80, -PI * 0.42, 40, INK, 5, true)
	on.draw_arc(c, 214, -PI * 0.42, -PI * 0.20, 24, Color(0.85, 0.05, 0.05), 14, true)
	for k in 11:
		var ray := Vector2.from_angle(-PI * (0.80 - 0.06 * k))
		on.draw_line(c + ray * 214, c + ray * (246 if k % 2 == 0 else 232), INK if k < 7 else Color(0.85, 0.05, 0.05), 5, true)
	words(on, "VU", Vector2(256, 170), 56, INK, false, true)
	words(on, "−", Vector2(40, 90), 60, INK)
	words(on, "+", Vector2(440, 90), 60, Color(0.85, 0.05, 0.05))

func work(stage: Node, lane, delta: float) -> void:
	var near: float = lane.to_go if lane.line else INF
	var loaded: bool = lane.state == Lane.SING or near < 2.6 or stage.rate <= 0
	var open := 0.0 if lane.state == Lane.SING or near < 1.5 else 1.0
	_swing += ((open - ajar) * 40.0 - _swing * 11.0) * delta
	ajar += _swing * delta
	drop = lerpf(drop, 1.0 if loaded else 0.0, 1.0 - exp(-delta * 6.0))
	door.rotation.x = 0.62 * ajar
	tape.position = Vector3(0, 0.58 + 1.5 * (1.0 - drop), 0.07)
	tape.visible = drop > 0.03
	tape.scale = Vector3.ONE * 0.41 * minf(1.0, 0.3 + drop)
	tape.angle = angle
	tape.wake = wake
	tape.apart = apart
	tape.lay_out()
	tape.work(stage, lane, delta)
	for n in 2:
		needles[n].rotation.z = 0.95 - 1.9 * clampf(loud * (0.94 if n else 1.0), 0, 1.05)
	peak.set_shader_parameter("body", Color(0.25, 0.02, 0.02).lerp(Color(1.6, 0.2, 0.15), clampf((loud - 0.72) * 6, 0, 1)))
	play.position = Vector3(-1.42, -0.64, 0.94 - 0.07 * clampf(speed * 3, 0, 1))
