extends RefCounted
## The road through the plain. Rows of things stand one beat apart, so the land passes in time.

const BEAT := 10.0      ## Of road in a beat.
const NEAR := 5         ## Rows in which the small posts are seen.
var _rows := {}

static func road(s: float) -> float:
	return 30 * sin(s * 0.011) + 12 * sin(s * 0.022 + 1)

static func heading(s: float) -> float:
	return atan(0.33 * cos(s * 0.011) + 0.264 * cos(s * 0.022 + 1))

## What stands in one row: [the thing, where, its turn, its light, its size].
func row(n: int, models) -> Array:
	if _rows.has(n):
		return _rows[n]
	if _rows.size() > 400:
		_rows.clear()
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(n)
	var things := []
	var put := func(thing, x: float, turn: float, light: float, size := 1.0) -> void:
		things.append([thing, Vector3(road(n * BEAT) + x, 0, -n * BEAT + rng.randf_range(-2, 2) * int(absf(x) > 12)), turn, light, size])
	var along := heading(n * BEAT)
	if n % 4 == 0:
		put.call(models.arch, 0, -along, 0.9)
	else:
		for s in [-1, 1]:
			put.call(models.post, s * 10.0, -along, 0.6, 1.3)
	if posmod(n, 64) >= 36 and posmod(n, 64) < 54:
		if n % 4:
			for s in [-1, 1]:
				put.call(models.towers[rng.randi() % 5], s * rng.randf_range(17, 23), -along, 0.8)
	elif rng.randf() < 0.62:
		var side := 1 if rng.randf() < 0.5 else -1
		put.call(models.scenery[rng.randi() % models.scenery.size()], side * rng.randf_range(17, 27), rng.randf() * TAU, 0.9, 1.5)
		if rng.randf() < 0.6:
			put.call(models.scenery[rng.randi() % models.scenery.size()], -side * rng.randf_range(28, 62), rng.randf() * TAU, 0.8, 1.7)
	_rows[n] = things
	return things
