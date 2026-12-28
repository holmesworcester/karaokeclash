extends "res://themes/hotornot/cast/guest.gd"
## A tambourine. It only knows two and four, and it is thrilled about both.

var drum := Node3D.new()
var coins := []

func build() -> void:
	swing = 0.5
	body.add_child(drum)
	drum.position = Vector3(0, 1.66, 0)
	var wood := paint(Color(0.72, 0.42, 0.18), {gloss = 0.55, PRINT = "c *= .78 + .35 * grain(vec2(atan(at.x, at.z) * 3., at.y * 26. + 3. * grain(at.xz * 4.)));"})
	var skin := paint(Color(0.86, 0.77, 0.62), {gloss = 0.25, PRINT = "c *= .80 + .16 * grain(at.xz * 2.5) + .12 * grain(at.xz * 9.) - .28 * smoothstep(.70, 1.08, length(at.xz));"})
	var brass := paint(Color(0.93, 0.80, 0.52), {gloss = 0.75, metal = 0.55})
	var turn := Vector3(PI / 2, 0, 0)
	Shape.solid(drum, Shape.keep("hoop", func() -> Mesh: return Shape.turned([Vector2(1.10, -0.20), Vector2(1.25, -0.20), Vector2(1.27, -0.17), Vector2(1.27, 0.17), Vector2(1.25, 0.20), Vector2(1.10, 0.20), Vector2(1.08, 0.17), Vector2(1.08, -0.17), Vector2(1.10, -0.20)], 72)), wood, Vector3.ZERO, Vector3.ONE, turn)
	Shape.solid(drum, Shape.keep("skin", func() -> Mesh: return Shape.turned([Vector2(1.12, 0.10), Vector2(1.10, 0.14), Vector2(0.6, 0.155), Vector2(0, 0.16)], 72)), skin, Vector3.ZERO, Vector3.ONE, turn)
	var dark := paint(Color(0.10, 0.05, 0.03))
	for k in 8:
		var a := TAU * (k + 0.5) / 8
		var spot := Node3D.new()
		spot.position = Vector3(sin(a), cos(a), 0) * 1.19
		spot.rotation.z = -a
		drum.add_child(spot)
		Shape.solid(spot, Shape.keep("slot", func() -> Mesh: return Shape.block(Vector3(0.24, 0.10, 0.12), 0.05)), dark, Vector3.ZERO)
		for s in [-1, 1]:
			var coin := Shape.solid(spot, Shape.keep("coin", func() -> Mesh: return Shape.turned([Vector2(0, 0), Vector2(0.235, 0), Vector2(0.24, 0.015), Vector2(0.235, 0.03), Vector2(0.15, 0.022), Vector2(0.135, 0.034), Vector2(0.115, 0.022), Vector2(0.075, 0.022), Vector2(0.05, 0.06), Vector2(0, 0.065)])), brass, Vector3(0, 0.05, 0.205 + 0.05 * s), Vector3.ONE, turn)
			coins.append(coin)
	face.reparent(drum, false)
	face.position = Vector3(0, 0.26, 0.17)
	face.build(tone, tone.lerp(Color(0.93, 0.88, 0.77), 0.3), 0.31, 0.43, 0.60, 0.36, 0.0)

func perform(beat: float, heat: float, voice: float, cheer: float) -> void:
	var t := fposmod(beat * 2, 1.0)
	var shake := exp(-t * 5.0) * sin(t * 26.0) * (0.35 + 0.65 * (posmod(floori(beat), 2)))
	drum.rotation.z = 0.10 * shake * heat + 0.05 * voice * sin(beat * TAU * 4)
	for k in coins.size():
		var off := shake * (0.10 + 0.06 * cheer) * heat
		coins[k].position.y = 0.05 + off * (1 if k % 2 else -1)
		coins[k].rotation.x = PI / 2 + (0.5 * heat * shake + 0.12) * (1 if k % 2 else -1)
