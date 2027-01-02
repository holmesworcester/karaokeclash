extends SceneTree
## Headless unit tests for stage/themes/laserdisc/warps.gd (Gravity Blast).

const Warps := preload("res://themes/laserdisc/warps.gd")

var failures := 0

func _expect(cond: bool, msg: String) -> void:
	if not cond:
		printerr("FAIL: ", msg)
		failures += 1

func _init() -> void:
	var w := Warps.new()
	var dt := 1.0 / 60.0
	var silent := PackedFloat32Array([0.0, 0.0, 0.0, 0.0])

	# 1. Silence stays completely calm even with Gravity Blast enabled.
	for _i in 60:
		w.tick(dt, silent, 0.0, 0.0, true)
	_expect(not w.active_any, "Silence must not activate Gravity Blast")
	_expect(w.blasts.is_empty(), "Silence must not spawn blasts")
	_expect(w.petal_kick(Vector2(0.5, 0.5), 16.0 / 9.0, dt) == Vector2.ZERO, "Silence must not kick petals")

	# 2. A strong bass hit spawns a Gravity Blast.
	var kick := PackedFloat32Array([0.88, 0.55, 0.30, 0.80])
	w.tick(dt, kick, 1.0, 1.0, true)
	_expect(w.active_any, "Bass hit should activate Gravity Blast")
	_expect(w.blasts.size() == 1, "Bass hit should spawn a Gravity Blast")

	# 3. Cooldown prevents duplicate spam on the immediately following frame.
	w.tick(dt, kick, 0.9, 0.9, true)
	_expect(w.blasts.size() == 1, "Blast cooldown should prevent next-frame duplicate")

	# 4. Uniform arrays always have exact shader sizes.
	var u := {}
	for pair in w.uniforms():
		u[pair[0]] = pair[1]
	_expect((u.blast_a as Array).size() == Warps.MAX_BLASTS, "blast_a uniform length")
	_expect((u.blast_b as Array).size() == Warps.MAX_BLASTS, "blast_b uniform length")

	# 5. Petal kick pulls inward during blast vacuum inhale, then blasts outward on the shockwave.
	w.reset()
	w.spawn_blast(Vector2(0.5, 0.5), 1.0)
	w.blasts[0].age = 0.04  # Inhale phase
	w.active_any = true
	var inhale_kick := w.petal_kick(Vector2(0.55, 0.5), 16.0 / 9.0, dt)
	_expect(inhale_kick.x < -0.1, "Blast inhale should pull nearby petal inward")
	w.blasts[0].age = 0.35  # Expanding shockfront
	var t_norm := float(w.blasts[0].age) / float(w.blasts[0].life)
	var radius := float(w.blasts[0].max_r) * pow((t_norm - 0.05) / 0.95, 0.72)
	var outward_kick := w.petal_kick(Vector2(0.5 + radius / (16.0 / 9.0), 0.5), 16.0 / 9.0, dt)
	_expect(outward_kick.x > 0.5, "Blast shockfront should push petal radially outward")

	# 6. Turning Gravity Blast off clears active instances immediately.
	w.tick(dt, kick, 1.0, 1.0, false)
	_expect(not w.active_any and w.blasts.is_empty(), "Disabling Gravity Blast must immediately clear active blasts")

	print("laserdisc_warps failures ", failures)
	quit(1 if failures else 0)
