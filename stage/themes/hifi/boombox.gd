extends "res://themes/hifi/machine.gd"
## A portable stereo. The aerial rises for a turn, the cones jump, the tuner follows the pitch.

const Tape := preload("res://themes/hifi/tape.gd")
const Bars := preload("res://themes/hifi/bars.gd")
const BACK := Vector3(0, 0, -1.4)
const FRONT := Vector3(0, 0, 0.9)
const CONES := Vector3(0, 0, 2.1)
var tape := Tape.new()
var bars := Bars.new()
var cones: Array[Node3D] = []
var aerial := Node3D.new()
var tuner: MeshInstance3D
var tuned := 0.0

func build() -> void:
	tags = [["HANDLE", Vector3(0.8, 1.6, 0), BACK], ["BATTERIES", Vector3(1.6, -0.8, 0.1), Vector3.ZERO], ["LOUD", Vector3(1.42, -0.8, 0.5), CONES], ["ALSO LOUD", Vector3(-1.42, 0.45, 0.5), CONES]]
	Kit.solid(self, tone, "box", func(kit) -> void:
		kit.away = BACK
		kit.put("satin", Kit.slab(Vector3(4.6, 2.2, 0.95), 0.14))
		kit.away = Vector3(0, 0, -0.1)
		kit.innards(3.9, 1.7, 0.1)
		kit.away = FRONT
		kit.put("black", Kit.slab(Vector3(4.44, 2.02, 0.12), 0.05), Vector3(0, 0, 0.44))
		for x in [-1.0, 1.0]:
			kit.away = BACK
			kit.put("satin", Kit.rod(0.06, 0.62), Vector3(1.9 * x, 1.32, 0))
			kit.away = FRONT
			kit.put("chrome", Kit.ring(0.72, 0.84, 48), Vector3(1.42 * x, -0.2, 0.52), Vector3(PI / 2, 0, 0))
			kit.put("matte", Kit.rod(0.74, 0.02, 40), Vector3(1.42 * x, -0.2, 0.5), Vector3(PI / 2, 0, 0))
			kit.put("chrome", Kit.ring(0.15, 0.2, 24), Vector3(1.98 * x, 0.72, 0.51), Vector3(PI / 2, 0, 0))
			kit.put("spun", Kit.card(0.28, 0.28), Vector3(1.98 * x, 0.72, 0.53))
		kit.away = BACK
		kit.put("satin", Kit.rod(0.09, 3.94), Vector3(0, 1.6, 0), Vector3(0, 0, PI / 2))
		kit.put("matte", Kit.rod(0.12, 2.0), Vector3(0, 1.6, 0), Vector3(0, 0, PI / 2))
		kit.away = FRONT
		for n in 5:
			kit.put("satin", Kit.slab(Vector3(0.17, 0.1, 0.14), 0.025), Vector3(-0.44 + n * 0.22, -0.88, 0.54))
		for n in 4:
			kit.put("chrome", Kit.rod(0.085, 0.16, 20), Vector3(0.75 + n * 0.27, 0.84, 0.54), Vector3(PI / 2, 0, 0)))
	var face := Kit.solid(shelf(FRONT), tone, "box face", func(kit) -> void: kit.put("paper", Kit.card(2.3, 0.26), Vector3(-0.58, 0.72, 0.505)))
	face.set_surface_override_material(0, Kit.face(self, "tuner", Vector2i(1024, 116), _dial))
	var noise := shelf(CONES)
	for x in [-1.42, 1.42]:
		var cone := Kit.solid(noise, tone, "cone", func(kit) -> void:
			kit.put("cone", Kit.can(0.66, 0.2, 0.26, 40, false), Vector3(0, 0, -0.02), Vector3(PI / 2, 0, 0))
			for r in [0.36, 0.50]:
				kit.put("black", Kit.ring(r, r + 0.05, 40), Vector3(0, 0, r * 0.52 - 0.23), Vector3(PI / 2, 0, 0))
			kit.put("satin", Kit.ring(0.60, 0.68, 40), Vector3(0, 0, 0.12), Vector3(PI / 2, 0, 0))
			kit.put("own", Kit.ball(0.24), Vector3(0, 0, 0.11), Vector3.ZERO, Vector3(1, 1, 0.55)))
		cone.position = Vector3(x, -0.2, 0.5)
		cones.append(cone)
	tuner = Kit.solid(shelf(FRONT), tone, "tuner", func(kit) -> void: kit.put("red", Kit.slab(Vector3(0.035, 0.28, 0.03), 0.005), Vector3(0, 0.72, 0.52)))
	shelf(FRONT * 1.6).add_child(tape)
	tape.dress(tone, tones)
	tape.scale = Vector3(0.27, 0.27, 0.27)
	tape.position = Vector3(0, -0.02, 0.47)
	shelf(FRONT).add_child(bars)
	bars.dress(tone, 10, 4, Vector2(1.06, 0.26))
	bars.position = Vector3(0, -0.6, 0.512)
	aerial.position = Vector3(1.7, 1.1, -0.35)
	aerial.rotation.z = -0.75
	shelf(BACK).add_child(aerial)
	Kit.solid(aerial, tone, "aerial", func(kit) -> void:
		kit.put("chrome", Kit.rod(0.03, 1.2, 12), Vector3(0, 0.6, 0))
		kit.put("chrome", Kit.ball(0.06), Vector3(0, 1.2, 0)))

func _dial(on: Control) -> void:
	on.draw_rect(Rect2(0, 0, 1024, 116), Color(0.02, 0.03, 0.04))
	for k in 41:
		on.draw_line(Vector2(32 + k * 24, 50), Vector2(32 + k * 24, 30 if k % 5 == 0 else 40), CREAM, 3)
	for k in 8:
		words(on, str(88 + k * 3), Vector2(48 + k * 132, 102), 42, CREAM, false, true)
	on.draw_rect(Rect2(20, 50, 984, 4), tone)

func work(stage: Node, lane, delta: float) -> void:
	bars.follow(stage, lane, delta)
	tape.angle = angle
	tape.wake = wake
	tape.apart = apart
	tape.lay_out()
	tape.work(stage, lane, delta)
	var push: float = 0.05 * stage.pulse * wake + 0.10 * loud + 0.06 * kick
	for cone in cones:
		cone.position.z = 0.44 + push
		cone.scale = Vector3.ONE * (1.0 + 0.5 * push)
	var pitch: float = lane.voice.get("pitch", -1.0)
	if pitch > 0 and lane.voice.get("clarity", 0.0) > 0.3:
		tuned = clampf((pitch - 57.0) / 14.0, -1, 1)
	tuner.position.x = lerpf(tuner.position.x, -0.58 + 1.05 * tuned, 1.0 - exp(-delta * 9.0))
	aerial.scale.y = lerpf(aerial.scale.y, 0.25 + 0.75 * wake, 1.0 - exp(-delta * 5.0))
	aerial.rotation.z = -0.75 + 0.05 * stage.pulse * wake
