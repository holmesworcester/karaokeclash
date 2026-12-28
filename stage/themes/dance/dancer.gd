extends RefCounted
## A paper dancer: cut out, thin as a card, and always on the beat.

const INK := Color(0.07, 0.03, 0.14)
# Hands, feet and hips in body heights from the hips. One pose a beat.
const STEPS := [
	{l = Vector2(-0.34, -0.5), r = Vector2(0.3, 0.02), a = Vector2(-0.2, 0.42), b = Vector2(0.16, 0.42), h = Vector2(-0.05, 0.02)},
	{l = Vector2(-0.3, 0.02), r = Vector2(0.34, -0.5), a = Vector2(-0.16, 0.42), b = Vector2(0.2, 0.42), h = Vector2(0.05, 0.02)},
	{l = Vector2(-0.3, -0.62), r = Vector2(0.3, -0.62), a = Vector2(-0.26, 0.42), b = Vector2(0.26, 0.42), h = Vector2(0, 0.07)},
	{l = Vector2(-0.22, -0.02), r = Vector2(0.22, -0.02), a = Vector2(-0.08, 0.42), b = Vector2(0.3, 0.22), h = Vector2(-0.04, -0.03)},
	{l = Vector2(-0.42, -0.24), r = Vector2(0.42, -0.24), a = Vector2(-0.3, 0.22), b = Vector2(0.08, 0.42), h = Vector2(0.04, -0.03)},
	{l = Vector2(-0.12, -0.72), r = Vector2(0.36, -0.1), a = Vector2(-0.24, 0.42), b = Vector2(0.12, 0.42), h = Vector2(-0.07, 0.04)},
	{l = Vector2(-0.36, -0.1), r = Vector2(0.12, -0.72), a = Vector2(-0.12, 0.42), b = Vector2(0.24, 0.42), h = Vector2(0.07, 0.04)},
	{l = Vector2(-0.4, -0.55), r = Vector2(0.4, 0.05), a = Vector2(-0.3, 0.42), b = Vector2(0.3, 0.42), h = Vector2(0, 0.1)},
]
const REST_ := {l = Vector2(-0.18, 0.06), r = Vector2(0.18, 0.06), a = Vector2(-0.12, 0.42), b = Vector2(0.12, 0.42), h = Vector2.ZERO}

static func draw(canvas: CanvasItem, at: Vector2, tall: float, kind: int, color: Color, beat: float, energy: float, voice: float, leap: float) -> void:
	var n := floori(beat)
	var t := clampf((beat - n) / 0.42, 0, 1)
	t = 1 + 2.7 * pow(t - 1, 3) + 1.7 * pow(t - 1, 2)  # Past the pose, then back into it.
	var from: Dictionary = STEPS[posmod((n - 1) * 5 + kind * 3, 8)]
	var to: Dictionary = STEPS[posmod(n * 5 + kind * 3, 8)]
	var p := {}
	for key in to:
		p[key] = (from[key] as Vector2).lerp(to[key], t).lerp(REST_[key], 1.0 - energy)
	# Turned over like a card on every fourth beat.
	var flip := 1.0 if (floori(beat / 4) + kind) % 2 == 0 else -1.0
	var four := fposmod(beat, 4.0)
	if four < 0.45 and energy > 0.4:
		flip *= -cos(PI * four / 0.45)
	if absf(flip) < 0.06:
		flip = 0.06
	var dip := 0.05 * (1.0 - absf(sin(PI * beat))) * (0.4 + energy)
	canvas.draw_set_transform(at - Vector2(0, tall * (0.42 + 0.22 * leap)), 0.05 * sin(PI * beat) * energy, Vector2(flip * tall, tall))
	var hips: Vector2 = p.h + Vector2(0, dip)
	var chest := hips + Vector2(p.h.x * 0.4, -0.2)
	var head := chest + Vector2(-p.h.x * 0.6, -0.27 + 0.02 * sin(PI * beat * 2))
	for layer in 3:  # White paper, ink, then paint.
		var grow: float = [0.052, 0.022, 0.0][layer]
		var tone: Color = [Color.WHITE, INK, color][layer]
		var skin: Color = tone if layer < 2 else Color(1, 0.96, 0.88)
		for pair in [[hips + Vector2(-0.05, 0), p.a], [hips + Vector2(0.05, 0), p.b]]:
			var knee: Vector2 = (pair[0] + pair[1]) / 2 + Vector2(signf(pair[1].x) * 0.05, -0.02)
			_limb(canvas, [pair[0], knee, pair[1]], 0.075 + grow * 2, tone.darkened(0.35) if layer == 2 else tone)
			_blob(canvas, pair[1] + Vector2(signf(pair[1].x) * 0.03, 0), Vector2(0.095, 0.05) + Vector2.ONE * grow, Color.WHITE if layer == 2 else tone)
		for pair in [[chest + Vector2(-0.08, -0.02), chest + p.l * 0.9 + Vector2(0, 0.1)], [chest + Vector2(0.08, -0.02), chest + p.r * 0.9 + Vector2(0, 0.1)]]:
			var elbow: Vector2 = (pair[0] + pair[1]) / 2 + Vector2(signf(pair[1].x) * 0.06, 0.05)
			_limb(canvas, [pair[0], elbow, pair[1]], 0.06 + grow * 2, tone)
			_blob(canvas, pair[1], Vector2.ONE * (0.055 + grow), Color.WHITE if layer == 2 else tone)
		_limb(canvas, [hips, chest], 0.2 + grow * 2, tone)
		_ears(canvas, head, kind, grow, skin)
		_blob(canvas, head, Vector2(0.21, 0.185) + Vector2.ONE * grow, skin)
	# Headphones, eyes and a mouth that sings when the mic does.
	canvas.draw_arc(head, 0.205, PI * 1.1, PI * 1.9, 20, INK, 0.04)
	for s in [-1, 1]:
		_blob(canvas, head + Vector2(s * 0.205, 0.0), Vector2(0.045, 0.08), INK)
		_blob(canvas, head + Vector2(s * 0.21, 0.0), Vector2(0.03, 0.06), color)
		_blob(canvas, head + Vector2(s * 0.075, -0.015), Vector2(0.026, 0.042 if fposmod(beat, 16) > 0.25 else 0.008), INK)
		_blob(canvas, head + Vector2(s * 0.125, 0.055), Vector2(0.03, 0.018), Color(1, 0.5, 0.55, 0.7))
	var open := clampf(voice, 0, 1)
	_blob(canvas, head + Vector2(0, 0.075 + 0.02 * open), Vector2(0.035 + 0.02 * open, 0.008 + 0.055 * open), INK)
	if open > 0.25:
		_blob(canvas, head + Vector2(0, 0.095 + 0.03 * open), Vector2(0.026, 0.022 * open), Color(1, 0.35, 0.4))
	canvas.draw_set_transform(Vector2.ZERO)

static func _limb(canvas: CanvasItem, joints: Array, wide: float, tone: Color) -> void:
	for k in joints.size():
		canvas.draw_circle(joints[k], wide / 2, tone)
		if k > 0:
			canvas.draw_line(joints[k - 1], joints[k], tone, wide)

static func _blob(canvas: CanvasItem, at: Vector2, half: Vector2, tone: Color) -> void:
	var shape := PackedVector2Array()
	for k in 28:
		shape.append(at + Vector2(cos(TAU * k / 28), sin(TAU * k / 28)) * half)
	canvas.draw_colored_polygon(shape, tone)

static func _ears(canvas: CanvasItem, head: Vector2, kind: int, grow: float, tone: Color) -> void:
	for s in [-1, 1]:
		match kind % 4:
			0:  # A cat.
				var tip := head + Vector2(s * 0.17, -0.3 - grow * 1.6)
				canvas.draw_colored_polygon(PackedVector2Array([head + Vector2(s * (0.03 - grow), -0.12), tip, head + Vector2(s * (0.21 + grow), -0.04)]), tone)
			1:  # A rabbit.
				_blob(canvas, head + Vector2(s * 0.085, -0.3), Vector2(0.05, 0.17) + Vector2.ONE * grow, tone)
			2:  # A bear.
				_blob(canvas, head + Vector2(s * 0.155, -0.15), Vector2(0.075, 0.075) + Vector2.ONE * grow, tone)
			3:  # A dog in a hurry.
				_blob(canvas, head + Vector2(s * 0.2, -0.07), Vector2(0.06, 0.13) + Vector2.ONE * grow, tone)
