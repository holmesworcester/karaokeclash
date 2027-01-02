extends RefCounted
## Audio-reactive Gravity Blast simulation for the Karaoke laserdisc theme.
## Tracks bass transients from stage.music[0] and spawns Cloud Atlas spherical gravitational
## shockwaves (brief vacuum inhale pinch -> expanding lensing shell with harmonic wake)
## that bend the video fabric and physically kick nearby cherry blossom petals.

const MAX_BLASTS := 6

var dice := RandomNumberGenerator.new()
var blasts: Array[Dictionary] = []
var active_any := false

var _bass_prev := 0.0
var _bass_slow := 0.0
var _blast_cd := 0.0
var _last_spots: Array[Vector2] = []

func _init() -> void:
	dice.seed = 4207

func reset() -> void:
	blasts.clear()
	active_any = false
	_bass_prev = 0.0
	_bass_slow = 0.0
	_blast_cd = 0.0
	_last_spots.clear()
	dice.seed = 4207

func tick(delta: float, music: PackedFloat32Array, pulse: float, thump: float, blast_on: bool) -> void:
	if not blast_on:
		blasts.clear()
		active_any = false
		_bass_prev = 0.0
		_bass_slow = 0.0
		_blast_cd = 0.0
		return

	var bass: float = clampf(music[0], 0.0, 1.0) if music.size() > 0 else 0.0
	var bass_rise := maxf(0.0, bass - _bass_prev)
	var bass_peak := maxf(0.0, bass - _bass_slow)
	var bass_flux := bass_rise * 2.6 + bass_peak * 1.15

	_bass_prev = bass
	_bass_slow = lerpf(_bass_slow, bass, 1.0 - exp(-delta * 2.6))
	_blast_cd = maxf(0.0, _blast_cd - delta)

	if bass >= 0.30:
		var punch := (_blast_cd <= 0.0 and (bass_rise >= 0.085 or bass_flux >= 0.30 or (bass >= 0.68 and pulse > 0.72)))
		var drop := (_blast_cd <= 0.12 and bass >= 0.78 and bass_rise >= 0.16)
		if punch or drop:
			var strength := clampf(0.58 + bass * 0.56 + bass_rise * 0.85 + thump * 0.18, 0.52, 1.35)
			spawn_blast(_pick_spot(0.16, 0.84, 0.15, 0.68), strength)
			_blast_cd = 0.27

	for it in blasts:
		it.age += delta
	blasts = blasts.filter(func(it): return it.age < it.life)
	active_any = not blasts.is_empty()

func spawn_blast(at: Vector2, strength: float) -> void:
	if blasts.size() >= MAX_BLASTS:
		blasts.pop_front()
	var t := clampf((strength - 0.5) / 0.85, 0.0, 1.0)
	blasts.append({
		at = at,
		age = 0.0,
		life = lerpf(0.95, 1.28, t),
		strength = strength,
		max_r = lerpf(0.78, 1.42, t),
		swirl = 1.0 if dice.randf() > 0.5 else -1.0,
		hue = dice.randf_range(0.0, 1.0),
	})

func _pick_spot(x0: float, x1: float, y0: float, y1: float) -> Vector2:
	var best := Vector2(dice.randf_range(x0, x1), dice.randf_range(y0, y1))
	var best_dist := -1.0
	for _k in 6:
		var cand := Vector2(dice.randf_range(x0, x1), dice.randf_range(y0, y1))
		var nearest := 9.0
		for prev in _last_spots:
			nearest = minf(nearest, cand.distance_to(prev))
		if nearest > best_dist:
			best_dist = nearest
			best = cand
	_last_spots.append(best)
	if _last_spots.size() > 3:
		_last_spots.pop_front()
	return best

## Physical impulse imparted to a petal at normalized screen coords `uv` in [0, 1]^2.
func petal_kick(uv: Vector2, aspect: float, delta: float) -> Vector2:
	if not active_any:
		return Vector2.ZERO
	var push := Vector2.ZERO
	for it in blasts:
		var t: float = clampf(float(it.age) / float(it.life), 0.0, 1.0)
		var d := Vector2((uv.x - float(it.at.x)) * aspect, uv.y - float(it.at.y))
		var r := d.length()
		if r < 1e-4:
			continue
		var dir := d / r
		if t < 0.09:
			var inhale := sin(t / 0.09 * PI) * exp(-r * r / 0.04)
			push -= dir * inhale * 420.0 * float(it.strength) * delta
		else:
			var radius: float = float(it.max_r) * pow(clampf((t - 0.05) / 0.95, 0.0, 1.0), 0.72)
			var band := exp(-pow((r - radius) / 0.085, 2.0)) * (1.0 - t)
			push += dir * band * 1150.0 * float(it.strength) * delta
	return push

func uniforms() -> Array:
	var ba := []
	var bb := []
	for k in MAX_BLASTS:
		if k < blasts.size():
			var it := blasts[k]
			ba.append(Vector4(it.at.x, it.at.y, clampf(it.age / it.life, 0.0, 1.0), it.strength))
			bb.append(Vector4(it.max_r, it.swirl, it.hue, 1.0))
		else:
			ba.append(Vector4.ZERO)
			bb.append(Vector4.ZERO)
	return [
		["warp_on", 1.0 if active_any else 0.0],
		["blast_a", ba],
		["blast_b", bb],
	]
