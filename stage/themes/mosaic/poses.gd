extends RefCounted
## How each figure moves. A rig is two vectors for every part: pivot, turn and squash, then shift, wave and phase.

const PARTS := 12

static func _still() -> PackedVector4Array:
	var rig := PackedVector4Array()
	rig.resize(PARTS * 2)
	return rig

static func _part(rig: PackedVector4Array, n: int, pivot: Vector2, turn := 0.0, squash := 0.0, shift := Vector2.ZERO, wave := 0.0, phase := 0.0) -> void:
	rig[2 * n] = Vector4(pivot.x, pivot.y, turn, squash)
	rig[2 * n + 1] = Vector4(shift.x, shift.y, wave, phase)

## `m` holds what the room and the mic do now: beat, bar, t, open (the mouth), high (the pitch), cheer, blink, heat, gaze.
static func rig(name_: String, m: Dictionary) -> PackedVector4Array:
	var it := _still()
	var sway := sin(m.bar * PI)
	match name_:
		"comic", "reveller", "elder", "heroine":
			# The upper lip stays under the nose and the jaw comes up to it, or the shut mouth would look like a muzzle.
			_part(it, 1, Vector2(0, {comic = 0.17, reveller = 0.16, elder = 0.155, heroine = 0.165}[name_]), 0.0, 0.88 * (1.0 - m.open))
			_part(it, 2, Vector2.ZERO, 0.0, 0.0, Vector2(0, -0.075 * (1.0 - m.open)))
			_part(it, 3, Vector2.ZERO, 0.0, 0.0, Vector2(0, -0.030 * m.high - 0.030 * m.cheer + 0.022 * (1.0 - m.heat)))
			_part(it, 4, Vector2(0, -0.05), 0.0, m.blink * 0.85, Vector2(0.026 * m.gaze, -0.012 * m.heat))
		"dolphin", "leaper":
			_part(it, 1, Vector2(-0.12, -0.12), 0.16 * sin(m.beat * PI / 2 - 0.6), 0.0, Vector2.ZERO, 0.10, m.beat * PI / 2)
			_part(it, 3, Vector2(-0.16, 0.0), 0.28 * sin(m.beat * PI / 2))
		"octopus":
			for k in 8:
				var side := 1.0 if k < 4 else -1.0
				_part(it, k + 1, Vector2(-0.08 * side, 0.03), side * (0.13 * sin(m.beat * PI / 2 + (k % 4) * 0.9) + 0.10 * m.hit), 0.0, Vector2.ZERO, side * 0.20, m.beat * PI / 2 + (k % 4) * 1.3)
			_part(it, 9, Vector2(0, 0.0), 0.07 * sway, -0.06 * m.hit)
			_part(it, 10, Vector2(0, -0.10), 0.0, m.blink * 0.9, Vector2(0.022 * sway, 0.0))
		"panther":
			var walk: float = m.beat * PI / 2
			for k in 4:
				_part(it, k + 1, [Vector2(-0.34, 0.02), Vector2(-0.24, 0.04), Vector2(0.44, 0.0), Vector2(0.54, 0.0)][k], 0.20 * sin(walk + [0.0, PI, PI, 0.0][k]))
			_part(it, 5, Vector2(0.62, -0.14), 0.16 * sin(walk * 0.5), 0.0, Vector2.ZERO, 0.30, walk)
			_part(it, 6, Vector2(-0.52, -0.05), 0.07 * sin(walk * 0.5 + 0.8), 0.0, Vector2(0, 0.012 * sin(walk * 2)))
			it[14] = it[12]
			it[15] = it[13]
		"horse":
			var run: float = m.beat * PI / 2
			for k in 4:
				_part(it, k + 1, [Vector2(-0.32, 0.06), Vector2(-0.24, 0.08), Vector2(0.38, 0.04), Vector2(0.46, 0.02)][k], 0.26 * sin(run + [0.0, 0.9, PI, PI + 0.9][k]), 0.0, Vector2.ZERO, 0.10, run)
			_part(it, 5, Vector2(0.50, -0.10), 0.10 * sin(run), 0.0, Vector2.ZERO, 0.22, run)
			_part(it, 6, Vector2(-0.36, -0.06), 0.08 * sin(run + 0.6))
			_part(it, 7, Vector2(-0.12, -0.12), 0.24 * sin(run) + 0.12 * m.hit, 0.0, Vector2.ZERO, 0.16, run)
		"chariot":
			var run: float = m.beat * PI
			var wild: float = 0.45 + 0.55 * m.heat
			for k in 4:
				_part(it, k + 1, [Vector2(-0.59, 0.19), Vector2(-0.09, 0.16), Vector2(-0.69, 0.11), Vector2(-0.19, 0.08)][k], 0.34 * wild * sin(run + [0.0, PI * 0.8, 0.8, PI * 0.8 + 0.8][k]), 0.0, Vector2.ZERO, 0.12, run)
			_part(it, 5, Vector2(-0.03, 0.05), 0.10 * sin(run), 0.0, Vector2.ZERO, 0.24, run)
			_part(it, 6, Vector2(-0.66, 0.10), 0.10 * wild * sin(run + 0.6))
			_part(it, 7, Vector2(-0.76, 0.02), 0.10 * wild * sin(run + 1.4))
			_part(it, 8, Vector2(0.66, 0.31), -fposmod(m.beat * PI * 0.6, TAU))
			_part(it, 9, Vector2(0.66, 0.12), 0.05 * sin(run) - 0.09 * m.heat)
			_part(it, 10, Vector2(0.62, -0.36), 0.08 * sin(run), 0.0, Vector2.ZERO, 0.30, run)
		"owl":
			_part(it, 1, Vector2(0, -0.14), 0.17 * sway)
			_part(it, 2, Vector2(0, -0.295), 0.17 * sway, m.blink * 0.9, Vector2(0.155 * sin(0.17 * sway), 0))
			_part(it, 3, Vector2(-0.24, -0.12), 0.05 + 0.22 * m.hit)
			_part(it, 4, Vector2(0.24, -0.12), -0.05 - 0.22 * m.hit)
			_part(it, 5, Vector2(0.40, 0.42), 0.07 * sin(m.bar * PI + 1.0), 0.0, Vector2.ZERO, 0.05, m.beat)
	return it
