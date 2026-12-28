extends "res://themes/hotornot/cast/guest.gd"
## A karaoke machine. It knows every song, and it will tell you.

const CLOTH := """
	vec2 q = at.xz * 15.;
	q.x += .5 * floor(mod(q.y, 2.));
	float hole = smoothstep(.36, .28, length(fract(q) - .5));
	c *= mix(1., .12, hole * (1. - clamp(fwidth(q.x), 0., 1.)));
"""
var cones := []
var leds := []

func build() -> void:
	swing = 0.22
	var case_ := paint(Color(0.13, 0.13, 0.15), {gloss = 0.5})
	var silver := paint(Color(0.74, 0.75, 0.78), {gloss = 0.6, metal = 0.35})
	var dark := paint(Color(0.045, 0.045, 0.055), {gloss = 0.7})
	Shape.solid(body, Shape.keep("machine", func() -> Mesh: return Shape.block(Vector3(1.55, 1.14, 0.55), 0.13)), case_, Vector3(0, 1.24, 0))
	Shape.solid(body, Shape.keep("panel", func() -> Mesh: return Shape.block(Vector3(1.42, 0.40, 0.05), 0.045)), silver, Vector3(0, 1.88, 0.54))
	Shape.solid(body, Shape.keep("deck", func() -> Mesh: return Shape.block(Vector3(0.40, 0.42, 0.05), 0.04)), silver, Vector3(0, 0.84, 0.54))
	Shape.solid(body, Shape.keep("tape door", func() -> Mesh: return Shape.block(Vector3(0.31, 0.20, 0.03), 0.03)), dark, Vector3(0, 0.98, 0.59))
	for s in [-1, 1]:
		var hub := paint(Color(0.9, 0.9, 0.88))
		Shape.solid(body, Shape.donut(0.045, 0.085), hub, Vector3(s * 0.13, 0.98, 0.625), Vector3.ONE, Vector3(PI / 2, 0, 0))
		var at := Vector3(s * 0.95, 0.88, 0.55)
		Shape.solid(body, Shape.donut(0.45, 0.57), silver, at, Vector3(1, 0.7, 1), Vector3(PI / 2, 0, 0))
		var cone := Node3D.new()
		cone.position = at
		cone.rotation.x = PI / 2
		body.add_child(cone)
		Shape.solid(cone, Shape.keep("cone", func() -> Mesh: return Shape.turned([Vector2(0.47, 0.02), Vector2(0.40, 0.05), Vector2(0.36, 0.0), Vector2(0.17, -0.10), Vector2(0.15, -0.03), Vector2(0.08, 0.02), Vector2(0, 0.03)])), paint(Color(0.24, 0.24, 0.26), {gloss = 0.3}))
		cones.append(cone)
		Shape.solid(body, Shape.keep("post", func() -> Mesh: return Shape.block(Vector3(0.09, 0.16, 0.09), 0.04)), silver, Vector3(s * 1.0, 2.48, 0))
		_spare(s)
	Shape.solid(body, Shape.keep("handle", func() -> Mesh: return Shape.block(Vector3(1.12, 0.075, 0.10), 0.07)), dark, Vector3(0, 2.66, 0))
	for k in 5:
		Shape.solid(body, Shape.rod(0.055, 0.06, 0.07), dark, Vector3(-0.28 + 0.14 * k, 0.56, 0.60), Vector3.ONE, Vector3(PI / 2, 0, 0))
	for s in [-1, 1]:
		for k in 5:
			var led := paint(tone.lerp(Color.WHITE, 0.15), {gloss = 0.6})
			leds.append(led)
			Shape.solid(body, Shape.keep("led", func() -> Mesh: return Shape.block(Vector3(0.055, 0.045, 0.02), 0.018)), led, Vector3(s * (0.78 + 0.135 * k), 1.88, 0.60))
	face.position = Vector3(0, 1.95, 0.60)
	face.build(tone, Color(0.52, 0.53, 0.56), 0.27, 0.37, 0.50, 0.30, 0.12)

## The spare mics hang at its sides like arms.
func _spare(s: int) -> void:
	var arm := Node3D.new()
	arm.position = Vector3(s * 1.66, 1.75, 0.1)
	arm.rotation.z = s * 0.14
	body.add_child(arm)
	Shape.solid(arm, Shape.rod(0.12, 0.07, 0.75), paint(Color(0.12, 0.12, 0.14), {gloss = 0.6}), Vector3(0, -0.40, 0))
	Shape.solid(arm, Shape.ball(0.19), paint(tone, {gloss = 0.5}), Vector3(0, 0.10, 0))

func perform(beat: float, heat: float, voice: float, _cheer: float) -> void:
	var t := fposmod(beat, 1.0)
	for cone in cones:
		cone.scale = Vector3.ONE * (1.0 + 0.05 * voice)
		cone.position.z = 0.55 + 0.05 * heat * exp(-t * 9.0) + 0.06 * voice
	var loud := (0.35 * exp(-t * 4.0) * heat + voice) * 5.5
	for k in leds.size():
		leds[k].set_shader_parameter("glow", 1.3 if k % 5 < loud else 0.05)
