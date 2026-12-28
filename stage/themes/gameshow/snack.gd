extends Node3D
## A snack with a face, arms and opinions. One unit is its height.

const Toon := preload("res://core/toon.gd")
const Puff := preload("res://themes/gameshow/puff.gd")

var body := Node3D.new()
var arms := []
var feet := []
var eyes := []
var mouth: MeshInstance3D
var tongue: MeshInstance3D

func _init(kind: int, tone: Color) -> void:
	add_child(body)
	var skin := Color(1, 0.98, 0.95)
	match kind % 4:
		0:  # Onigiri.
			Toon.solid(body, Puff.mesh(Puff.curve([Vector2(0, 0.44), Vector2(0.24, 0.12), Vector2(0.42, -0.26), Vector2(0.3, -0.4), Vector2(-0.3, -0.4), Vector2(-0.42, -0.26), Vector2(-0.24, 0.12)]), 0.17), Vector3.ZERO, Toon.paint(skin, 0.022, 0.2))
			Toon.solid(body, Puff.mesh(Puff.curve([Vector2(0.17, -0.14), Vector2(0.18, -0.44), Vector2(-0.18, -0.44), Vector2(-0.17, -0.14)]), 0.205, 0.1), Vector3(0, 0.0, 0), Toon.paint(Color(0.06, 0.16, 0.12), 0.012, 0.6))
		1:  # A strawberry.
			skin = Color(1, 0.2, 0.32)
			Toon.solid(body, Puff.mesh(Puff.curve([Vector2(0, 0.3), Vector2(0.34, 0.27), Vector2(0.37, 0.0), Vector2(0.17, -0.34), Vector2(0, -0.44), Vector2(-0.17, -0.34), Vector2(-0.37, 0.0), Vector2(-0.34, 0.27)]), 0.24, 0.45), Vector3.ZERO, Toon.paint(skin, 0.022, 0.8))
			for k in 5:
				var leaf := Toon.solid(body, Toon.ball(0.1), Vector3(sin((k - 2) * 0.7) * 0.2, 0.34 + 0.03 * cos((k - 2) * 1.4), 0.06), Toon.paint(Color(0.25, 0.8, 0.35), 0.03), Vector3(0.75, 1.9, 0.5))
				leaf.rotation.z = -(k - 2) * 0.75
			for p in [[-0.24, 0.18], [0.24, 0.18], [-0.26, -0.08], [0.26, -0.08], [-0.12, -0.27], [0.12, -0.27], [0, 0.24]]:
				Toon.solid(body, Toon.ball(0.016), Vector3(p[0], p[1], 0.19), Toon.paint(Color(1, 0.9, 0.5), 0), Vector3(1, 1.6, 1))
		2:  # Toast.
			skin = Color(1, 0.9, 0.66)
			var crust := Puff.curve([Vector2(-0.36, 0.38), Vector2(0, 0.42), Vector2(0.36, 0.38), Vector2(0.43, 0.2), Vector2(0.35, 0.03), Vector2(0.35, -0.38), Vector2(0, -0.4), Vector2(-0.35, -0.38), Vector2(-0.35, 0.03), Vector2(-0.43, 0.2)])
			Toon.solid(body, Puff.mesh(crust, 0.13, 0.12), Vector3.ZERO, Toon.paint(Color(0.82, 0.48, 0.2), 0.022))
			Toon.solid(body, Puff.mesh(crust, 0.145, 0.14), Vector3.ZERO, Toon.paint(skin, 0), Vector3(0.87, 0.87, 1))
			Toon.solid(body, Puff.mesh(Puff.curve([Vector2(-0.12, 0.09), Vector2(0.12, 0.09), Vector2(0.12, -0.09), Vector2(-0.12, -0.09)]), 0.06), Vector3(0.1, 0.27, 0.15), Toon.paint(Color(1, 0.92, 0.3), 0.012, 0.9)).rotation.z = 0.3
		3:  # An egg, sunny side up.
			skin = Color(1, 0.99, 0.97)
			Toon.solid(body, Puff.mesh(Puff.round_(48, func(a: float) -> float: return 0.41 + 0.045 * sin(a * 5) + 0.03 * sin(a * 3 + 1)), 0.12, 0.25), Vector3.ZERO, Toon.paint(skin, 0.022, 0.4))
			Toon.solid(body, Toon.ball(0.24), Vector3(0, 0.0, 0.08), Toon.paint(Color(1, 0.72, 0.1), 0.014, 0.9), Vector3(1, 1, 0.62))
	var face := 0.0 if kind % 4 != 0 else 0.05
	var front: float = [0.17, 0.235, 0.15, 0.225][kind % 4]
	for s in [-1, 1]:
		var eye := Node3D.new()
		eye.position = Vector3(s * 0.115, face + 0.05, front)
		body.add_child(eye)
		Toon.solid(eye, Toon.ball(0.052), Vector3.ZERO, Toon.paint(Color(0.05, 0.02, 0.08), 0, 0), Vector3(1, 1.3, 0.5))
		Toon.solid(eye, Toon.ball(0.02), Vector3(0.016, 0.025, 0.024), Toon.paint(Color.WHITE, 0, 0, 1), Vector3(1, 1, 0.5))
		eyes.append(eye)
		Toon.solid(body, Toon.ball(0.045), Vector3(s * 0.2, face - 0.035, front - 0.02), Toon.paint(Color(1, 0.45, 0.55), 0, 0, 0.2), Vector3(1.2, 0.7, 0.4))
		var arm := Node3D.new()
		arm.position = Vector3(s * 0.37, -0.04, 0)
		body.add_child(arm)
		Toon.solid(arm, Toon.pill(0.038, 0.3), Vector3(s * 0.1, 0, 0), Toon.paint(tone, 0.018)).rotation.z = PI / 2
		Toon.solid(arm, Toon.ball(0.068), Vector3(s * 0.25, 0, 0), Toon.paint(Color.WHITE, 0.018))
		arms.append(arm)
		var foot := Node3D.new()
		foot.position = Vector3(s * 0.15, -0.4, 0)
		add_child(foot)
		Toon.solid(foot, Toon.pill(0.04, 0.24), Vector3(0, -0.05, 0), Toon.paint(tone, 0.018))
		Toon.solid(foot, Toon.ball(0.08), Vector3(s * 0.02, -0.17, 0.05), Toon.paint(tone.lightened(0.2), 0.018), Vector3(1.1, 0.7, 1.4))
		feet.append(foot)
	mouth = Toon.solid(body, Toon.ball(0.08), Vector3(0, face - 0.045, front), Toon.paint(Color(0.4, 0.02, 0.1), 0, 0), Vector3(1, 0.3, 0.35))
	tongue = Toon.solid(body, Toon.ball(0.05), Vector3(0, face - 0.09, front + 0.014), Toon.paint(Color(1, 0.4, 0.5), 0, 0.3, 0.2), Vector3(1, 0.5, 0.4))

func pose(beat: float, clock: float, heat: float, voice: float, joy: float, turn: float) -> void:
	var hop := absf(sin(PI * beat))
	var land := exp(-fposmod(beat, 1.0) * 7) * (0.35 + 0.65 * heat)
	body.scale = Vector3(1 + 0.13 * land, 1 - 0.17 * land, 1 + 0.1 * land)
	body.position.y = 0.09 * hop * heat + 0.42 * joy * absf(sin(clock * 9))
	body.rotation = Vector3(0, turn + 0.16 * sin(PI * beat * 0.5), 0.14 * sin(PI * beat) * (0.3 + heat) )
	var wave := 0.45 * sin(PI * beat) * heat
	arms[0].rotation.z = -lerpf(-0.75, 0.75 + wave, clampf(heat + joy, 0, 1))
	arms[1].rotation.z = lerpf(-0.75, 0.75 - wave, clampf(heat + joy, 0, 1))
	for k in 2:
		feet[k].position.y = -0.4 + 0.3 * joy * absf(sin(clock * 9)) + maxf(0, sin(PI * beat + PI * k)) * 0.07 * heat
		eyes[k].scale.y = 0.12 if fposmod(clock * 0.37 + position.x, 1.0) > 0.965 else 1.0 + 0.15 * joy
	mouth.scale = Vector3(1.0 + 0.25 * voice, 0.22 + 1.15 * voice, 0.35)
	tongue.visible = voice > 0.25
