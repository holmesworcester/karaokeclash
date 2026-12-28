extends "res://themes/schiele/figure.gd"
## A dancer: what each of the four wears, and how a body gets from one pose to the next.

const Lane := preload("res://core/lane.gd")
const HEADS := [
	{cell = Vector2(0, 0), pivot = Vector2(0.498, 0.722), face = 0.3255, tall = 0.160, at = Vector2(0, -0.070), mouth = Vector4(0.485, 0.645, 0.036, 0.050)},
	{cell = Vector2(1, 0), pivot = Vector2(0.522, 0.900), face = 0.8323, tall = 0.182, at = Vector2(0, 0.012), mouth = Vector4(0.514, 0.744, 0.058, 0.090)},
	{cell = Vector2(0, 1), pivot = Vector2(0.447, 0.900), face = 0.8803, tall = 0.180, at = Vector2(0, 0.008), mouth = Vector4(0.722, 0.742, 0.055, 0.085)},
	{cell = Vector2(1, 1), pivot = Vector2(0.517, 0.905), face = 0.8517, tall = 0.186, at = Vector2(0, 0.010), mouth = Vector4(0.742, 0.748, 0.050, 0.085)}]
const DARK := Color(0.20, 0.17, 0.19)
const RUST := Color(0.74, 0.30, 0.18)
const OCHRE := Color(0.84, 0.60, 0.26)

const Steps := preload("res://themes/schiele/steps.gd")

var lane: Lane
var kind := 0                   ## Which of the four.
var rise := 0.0
var paired := false             ## Whether the partner across the border sings too,
var hold := Vector2.ZERO        ## and where the two hands meet.
var thrown := [0.0, 0.0]        ## What a hit adds to each arm.
var _push := [0.0, 0.0]
var face := Vector2.ZERO        ## Where the middle of the face is.
var tied := 0.0                 ## How firmly the hand is held.
var past := []                  ## [when, bones, warp] of the last seconds, for those who dance after.
var _time := 0.0
var _leapt := 9.0               ## Seconds since the last leap.
var _long := 0.0
var _flare := 0.0
var _sway := [Vector2.ZERO, Vector2.ZERO]   ## The hem on each side: angle and speed.
var _tilt := Vector2.ZERO
var _was := PackedFloat32Array()
var _gap := PackedFloat32Array()            ## What is left of the old dance when a new one starts.
var _two := false

func _init(lane_: Lane, kind_: int, heads: Texture2D, grain: Texture2D, tall: float) -> void:
	super()
	lane = lane_
	kind = kind_
	_bold = clampf(1.8 / (tall * 0.0052), 1.0, 1.7)
	_was.resize(Steps.SIZE)
	_gap.resize(Steps.SIZE)
	var tone := lane.color.lerp(Color(0.40, 0.25, 0.14), 0.26).darkened(0.05)
	dress(heads, grain, tone.lerp(Color(1.0, 0.95, 0.85), 0.8))
	match kind:
		0: _gown(tone, STRIPES, 0.355, 0.150)
		1: _suit(tone)
		2: _robe(tone)
		3: _gown(tone, PLAIN, 0.325, 0.135)
	finish()

func _legs(cloth: Color, pattern: int, fat: float, shoe: Color) -> void:
	for s in [-1, 1]:
		var thigh := THIGH_L if s < 0 else THIGH_R
		tube([[-0.03, 0.040 * fat, 0.040 * fat, 0], [0.08, 0.042 * fat, 0.040 * fat, 0], [0.19, 0.029 * fat, 0.031 * fat, 0], [0.235, 0.031 * fat, 0.034 * fat, 0.35], [0.265, 0.031 * fat, 0.034 * fat, 0.65],
			[0.31, 0.028 * fat, 0.026 * fat, 1], [0.38, 0.032 * fat, 0.022 * fat, 1], [0.47, 0.017 * fat + 0.003, 0.018 * fat + 0.003, 1]], [thigh, thigh + 1], cloth, pattern, s)
		stroke([Vector3(0.225, -0.014 * s, 0.4), Vector3(0.250, 0.006 * s, 0.5), Vector3(0.243, 0.022 * s, 0.4)], [thigh, thigh + 1], 0.0030)
		limb([[s * -0.022, -0.028, s * 0.016, -0.034, 0], [s * -0.030, 0.004, s * 0.026, -0.018, 0], [s * -0.028, 0.026, s * 0.052, -0.002, 0], [s * 0.02, 0.029, s * 0.082, 0.009, 0], [s * 0.088, 0.030, s * 0.100, 0.022, 0]], [FOOT_L if s < 0 else FOOT_R], shoe)

func _arm(s: int, cloth: Color, pattern: int, cuff: float, white := false) -> void:
	var arm := ARM_L if s < 0 else ARM_R
	hand(s)
	var end := UPPER + FORE
	if white:
		tube([[end - 0.03, 0.017, 0.017, 1], [end + 0.004, 0.019, 0.019, 1]], [arm, arm + 1], Color.WHITE, WHITE, s, true, 0.0036)
	tube([[-0.030, 0.012, 0.026, 0], [-0.012, 0.032, 0.036, 0], [0.05, 0.036, 0.033, 0], [0.13, 0.026, 0.029, 0], [0.165, 0.028, 0.026, 0.2], [0.19, 0.035, 0.025, 0.5], [0.215, 0.027, 0.028, 0.9],
		[0.27, 0.025, 0.027 + cuff * 0.3, 1], [end - 0.012, 0.020 + cuff * 0.25, 0.021 + cuff, 1]], [arm, arm + 1], cloth, pattern, s)
	stroke([Vector3(0.166, -0.010 * s, 0.2), Vector3(0.188, 0.004 * s, 0.5), Vector3(0.182, 0.018 * s, 0.4)], [arm, arm + 1], 0.0030)
	stroke([Vector3(0.196, -0.006 * s, 0.6), Vector3(0.222, 0.010 * s, 1)], [arm, arm + 1], 0.0026)

func _skirt(cloth: Color, pattern: int, long: float, wide: float, pleats: int) -> void:
	_long = long
	var rows := []
	for k in 6:
		var u := k / 5.0
		var half := lerpf(0.060, wide, pow(u, 0.75)) + 0.010 * sin(u * 7.0)
		rows.append([-half, -0.075 + (long + 0.075) * u, half * 0.97, -0.075 + (long + 0.068) * u, 0, 1])
	limb(rows, [HEM_L, HEM_R], cloth, pattern)
	for k in pleats:
		var q := (k + 0.7) / (pleats + 0.4) + 0.03 * sin(k * 5.0)
		var from := 0.02 + 0.10 * absf(sin(k * 2.3))
		var line := []
		for n in 4:
			var u := lerpf(from / long, 0.97 - 0.1 * absf(cos(k * 1.9)), n / 3.0)
			var half := lerpf(0.060, wide, pow(u, 0.75))
			line.append(Vector3((q * 2 - 1) * half + 0.004 * sin(n * 2.6 + k), -0.075 + (long + 0.07) * u, q))
		stroke(line, [HEM_L, HEM_R], 0.0034)

func _trunk(cloth: Color, pattern: int, waist: float, hips: float) -> void:
	limb([[-hips, 0.030, hips, 0.034, 0], [-waist - 0.004, -0.070, waist + 0.003, -0.076, 0.35], [-waist - 0.012, -0.120, waist + 0.013, -0.128, 1], [-0.082, -0.185, 0.084, -0.190, 1], [-0.100, -0.232, 0.102, -0.236, 1],
		[-0.108, -0.264, 0.104, -0.258, 1], [-0.070, -0.284, 0.066, -0.282, 1], [-0.026, -0.300, 0.026, -0.299, 1]], [PELVIS, CHEST], cloth, pattern)

func _neck() -> void:
	limb([[-0.023, 0.016, 0.024, 0.014, 0], [-0.020, -0.03, 0.021, -0.028, 0], [-0.022, -0.09, 0.022, -0.09, 0]], [SKULL], FLESH, SKIN, false, 0.004)

func _crown() -> void:
	var it: Dictionary = HEADS[kind]
	head(it.cell, it.pivot, it.face, it.tall, it.at)
	look.set_shader_parameter("mouth", Vector4((it.cell.x + it.mouth.x) / 2, (it.cell.y + it.mouth.y) / 2, it.mouth.z / 2, it.mouth.w / 2))

func _gown(tone: Color, pattern: int, long: float, wide: float) -> void:
	_legs(DARK, PLAIN, 0.80, RUST.darkened(0.35))
	_arm(-1, tone, PLAIN, 0.004, true)
	_neck()
	_trunk(tone, pattern, 0.052, 0.050)
	_skirt(tone, pattern, long, wide, 7)
	if pattern == STRIPES:
		limb([[-0.060, -0.092, 0.058, -0.098, 0.5], [-0.064, -0.064, 0.063, -0.070, 0.3]], [PELVIS, CHEST], DARK, PLAIN, true, 0.004, 0)
		limb([[-0.030, -0.318, 0.031, -0.316, 1], [-0.036, -0.288, 0.036, -0.286, 1]], [PELVIS, CHEST], Color.WHITE, WHITE, true, 0.004, 0)
	else:
		limb([[-0.062, -0.300, -0.018, -0.306, 1], [-0.056, -0.262, -0.004, -0.262, 1], [-0.018, -0.216, 0.002, -0.214, 1]], [PELVIS, CHEST], Color.WHITE, WHITE, true, 0.0040, 0)
		limb([[0.018, -0.306, 0.062, -0.298, 1], [0.004, -0.262, 0.054, -0.262, 1], [-0.002, -0.214, 0.016, -0.216, 1]], [PELVIS, CHEST], Color.WHITE, WHITE, true, 0.0040, 0)
		limb([[-0.060, -0.092, 0.058, -0.098, 0.5], [-0.064, -0.070, 0.063, -0.076, 0.3]], [PELVIS, CHEST], OCHRE, PLAIN, true, 0.004, 0)
	for k in 4:
		var y := -0.118 - 0.024 * k
		stroke([Vector3(-0.004, y, 1), Vector3(0.004, y - 0.004, 1), Vector3(0.002, y + 0.004, 1)], [PELVIS, CHEST], 0.0040, INK, 2)
	_crown()
	_arm(1, tone, PLAIN, 0.004, true)

func _suit(tone: Color) -> void:
	_legs(DARK.lerp(tone, 0.16), PLAIN, 1.0, Color(0.30, 0.16, 0.10))
	_arm(-1, tone, CHECKS, 0.004, true)
	_trunk(tone, CHECKS, 0.062, 0.056)
	_skirt(tone, CHECKS, 0.125, 0.096, 0)
	limb([[-0.066, -0.088, 0.064, -0.092, 0.5], [-0.068, -0.066, 0.067, -0.070, 0.3]], [PELVIS, CHEST], tone.darkened(0.45), PLAIN, true, 0.004, 0)
	limb([[-0.030, -0.298, 0.030, -0.297, 1], [-0.022, -0.24, 0.024, -0.24, 1], [-0.004, -0.168, 0.004, -0.168, 1]], [PELVIS, CHEST], RUST, PLAIN, true, 0.004, 0)
	for s in [-1, 1]:
		limb([[s * 0.030, -0.304, s * 0.060, -0.288, 1], [s * 0.034, -0.262, s * 0.070, -0.250, 1], [s * 0.026, -0.215, s * 0.046, -0.222, 1], [s * 0.001, -0.160, s * 0.006, -0.158, 1]], [PELVIS, CHEST], tone.darkened(0.22), PLAIN, true, 0.0046, 0)
	stroke([Vector3(0.001, -0.160, 1), Vector3(0.004, -0.10, 0.6), Vector3(0.000, -0.02, 0), Vector3(0.012, 0.09, 0)], [PELVIS, CHEST], 0.0046)
	for k in 3:
		var y := -0.135 + 0.04 * k
		stroke([Vector3(0.010, y, 0.5), Vector3(0.017, y - 0.003, 0.5), Vector3(0.014, y + 0.004, 0.5)], [PELVIS, CHEST], 0.0052, INK, 2)
	_crown()
	_arm(1, tone, CHECKS, 0.004, true)

func _robe(tone: Color) -> void:
	_legs(DARK, PLAIN, 0.85, Color(0.33, 0.20, 0.12))
	_arm(-1, tone, PATCHES, 0.040)
	_trunk(tone, PATCHES, 0.066, 0.058)
	_skirt(tone, PATCHES, 0.345, 0.155, 3)
	limb([[-0.034, -0.302, -0.006, -0.300, 1], [-0.022, -0.20, 0.012, -0.20, 1], [-0.012, -0.10, 0.020, -0.10, 0.6], [-0.014, -0.03, 0.016, -0.03, 0]], [PELVIS, CHEST], tone.darkened(0.45), PLAIN, true, 0.004, 0)
	limb([[-0.072, -0.098, 0.070, -0.104, 0.5], [-0.074, -0.066, 0.073, -0.072, 0.3]], [PELVIS, CHEST], RUST, PLAIN, true, 0.0046, 0)
	_crown()
	_arm(1, tone, PATCHES, 0.040)

# Motion.

## Throws out the arm that is free, and says which: 0 or 1.
func throw(amount: float) -> int:
	var arm := 0 if thrown[0] <= thrown[1] and tied < 0.5 else 1
	thrown[arm] = maxf(thrown[arm], amount)
	return arm

func leap() -> void:
	if _leapt > 0.5:
		_leapt = 0.0

func dance(stage: Node, delta: float) -> void:
	_stand_up(stage, delta)
	var p := _steps(stage, delta)
	_wait(p, stage)
	_answer(p, stage, delta)
	_solve(p, delta)
	look.set_shader_parameter("voice", clampf(lane.voice.get("voice", 0.0) * 1.3 - 0.1, 0, 1) * rise)
	show_pose(floorf(stage.clock * 8.0))
	_time += delta
	past.append([_time, bones.duplicate(), warp])
	while past[0][0] < _time - 2.5:
		past.pop_front()

## The pose of a moment ago.
func before(seconds: float) -> Array:
	var k := past.size() - 1
	while k > 0 and past[k][0] > _time - seconds:
		k -= 1
	return past[k]

## Down at rest, up a step with every count, and all the way for the first word.
func _stand_up(stage: Node, delta: float) -> void:
	var want := 0.0
	match lane.state:
		Lane.READY: want = 0.15 + 0.05 * sin(PI * stage.beat)
		Lane.COUNT: want = [1.0, 0.94, 0.72, 0.52, 0.34][lane.count] - 0.10 * smoothstep(0.62, 0.95, lane.into)
		Lane.SING: want = 1.0
	if stage.rate <= 0:
		want = minf(want, 0.3)
	rise = lerpf(rise, want, 1.0 - exp(-delta * (17.0 if want > rise else 5.0)))

## Where the dance is now, between two poses. Hands lead, the body follows, and head and fingers come last.
func _steps(stage: Node, delta: float) -> PackedFloat32Array:
	var it: Dictionary = Steps.TIMING[kind]
	var beat: float = stage.beat / (it.beats * (2 if stage.tempo > 0.66 else 1))      # A fast song gets half the poses.
	var parts := []
	var turn := 0.0
	var wring := 0.0
	for lead in [0.045, 0.0, -0.05]:
		var b: float = beat + it.wind + it.way + lead
		var n := floori(b)
		var to := Steps.at(kind, n, paired)
		parts.append([Steps.at(kind, n - 1, paired)[0], to[0], Steps.way(kind, b - n)])
		if lead == 0.0:
			var u := smoothstep(0.0, 0.94, b - n)
			turn = TAU * lerpf(to[1], to[2], u)
			wring = 1.5 * sin(PI * u) * signf(to[2] - to[1])
			tied = lerpf(tied, float(to[3]) * float(rise > 0.7), 1.0 - exp(-delta * 13.0))
	var p := PackedFloat32Array()
	p.resize(Steps.SIZE)
	var dancing := 1.0 if lane.state == Lane.SING else 0.0
	for k in Steps.SIZE:
		var part: Array = parts[Steps.LED_BY[k]]
		p[k] = lerpf(Steps.RISE[k], lerpf(part[0][k], part[1][k], part[2]), dancing)
	for foot in [15, 18]:      # A foot that goes somewhere is lifted on the way.
		p[foot + 1] += 0.05 * sin(PI * clampf(parts[1][2], 0, 1)) * minf(1.0, 5.0 * absf(parts[1][0][foot] - parts[1][1][foot])) * dancing
	var hop := fposmod(beat + it.wind + it.way, 1.0) / 0.9
	p[21] *= maxf(0.0, 4.0 * hop * (1.0 - hop))
	p[4] += it.tick * 13.0 * exp(-fposmod(beat + 0.5, 1.0) * 9.0) * (1 if floori(beat) % 2 else -1)
	if paired != _two:
		_two = paired
		for k in Steps.SIZE:
			_gap[k] = _was[k] - p[k]
	for k in Steps.SIZE:
		_gap[k] *= exp(-delta * 9.0)
		p[k] = p[k] + _gap[k]
		_was[k] = p[k]
		p[k] = lerpf(Steps.RESTS[kind][k], p[k], rise)
	warp = Vector4(_flip(turn) * dancing * rise, (p[23] + wring * dancing) * rise * (1.0 - tied), p[22] * (1.0 - tied), 0)
	_flare = absf(wring) * 0.42 * dancing * rise
	return p

## Paper that turns is quickly past its edge.
func _flip(turn: float) -> float:
	return turn - 0.32 * sin(2.0 * turn)

## Folded up, but alive: a breath, and a look now and then, longer and higher as the turn comes near.
func _wait(p: PackedFloat32Array, stage: Node) -> void:
	var still := 1.0 - rise
	var breath := 0.5 - 0.5 * cos(TAU * stage.beat / 8.0)
	var part := fposmod(stage.beat + kind * 2.5, 8.0) / 8.0
	var near := clampf(1.0 - lane.to_go / 6.0, 0, 1)
	var peek := smoothstep(0.50, 0.62, part) * (1.0 - smoothstep(0.84, 0.97, part)) * (0.45 + 0.55 * near) * still
	p[1] -= (0.016 * breath + 0.035 * peek) * still
	p[2] -= 3.0 * breath * still
	p[3] -= 16.0 * peek
	p[4] -= 5.0 * breath * still + 52.0 * peek
	for wrist in [9, 14]:
		p[wrist] += 0.7 * near * stage.pulse * still

## What a hit does: an arm flies out. A good line: up in the air, once around.
func _answer(p: PackedFloat32Array, stage: Node, delta: float) -> void:
	p[1] += 0.022 * (1.0 - exp(-stage.pulse * 1.4)) * rise
	for k in 2:
		_push[k] = lerpf(_push[k], thrown[k], 1.0 - exp(-delta * 30.0))
		thrown[k] *= exp(-delta * 5.0)
		var push: float = _push[k] * rise
		var o: int = 5 + 5 * k
		p[o] = lerpf(p[o], Steps.WIDE[o] + 24 * sin(floorf(stage.beat) * 2.1 + k), 0.75 * push)
		p[o + 1] = lerpf(p[o + 1], 1.0, push)
		p[o + 2] *= 1.0 - 0.7 * push
		p[o + 3] = lerpf(p[o + 3], -16, push)
		p[o + 4] = lerpf(p[o + 4], 1.7, push)
		p[3] += (9.0 if k == 0 else -9.0) * push
	_leapt += delta
	var u := _leapt / 0.66
	if u < 1.0:
		var high := 4.0 * u * (1.0 - u)
		for k in Steps.SIZE:
			p[k] = lerpf(p[k], Steps.WIDE[k], minf(1.0, high * 1.6))
		p[21] = 0.24 * high
		if kind != 1 and tied < 0.5:
			warp.x += _flip(TAU * smoothstep(0.0, 1.0, u))
			warp.y += 1.2 * sin(PI * u)
			_flare = maxf(_flare, 0.6 * high)

func _solve(p: PackedFloat32Array, delta: float) -> void:
	var lean := deg_to_rad(p[2])
	var chest := lean + deg_to_rad(p[3])
	var hip := Vector2(p[0], -LEG * 2 - 0.024 + p[1] - p[21])
	warp.w = hip.x
	put(PELVIS, hip, lean)
	put(CHEST, spot(PELVIS, WAIST), chest)
	_tilt.y += ((chest + deg_to_rad(p[4]) - _tilt.x) * 420.0 - _tilt.y * 24.0) * minf(delta, 0.02)
	_tilt.x += _tilt.y * minf(delta, 0.02)
	put(SKULL, spot(CHEST, NECK), _tilt.x)
	face = warped(spot(SKULL, Vector2(0, -0.08)))
	for s in [-1, 1]:
		_put_leg(s, p, 15 if s < 0 else 18)
		_put_arm(s, p, 5 if s < 0 else 10)
	_drape(delta, lean)

func _bend(from: Vector2, to: Vector2, a: float, b: float, way: float) -> Vector2:
	var line := to - from
	var long := clampf(line.length(), 0.02, a + b - 0.001)
	var d := line.normalized()
	var along := (a * a - b * b + long * long) / (2 * long)
	return from + d * along + Vector2(d.y, -d.x) * sqrt(maxf(0.0, a * a - along * along)) * way

func _put_leg(s: int, p: PackedFloat32Array, o: int) -> void:
	var from := spot(PELVIS, Vector2(s * 0.036, 0.0))
	var thigh := THIGH_L if s < 0 else THIGH_R
	var lift := maxf(0.0, p[o + 1]) + p[21] * 0.8
	var to := from + (Vector2(p[o], -0.030 - lift) - from).limit_length(LEG * 2 - 0.002)
	var knee := _bend(from, to, LEG, LEG, p[o + 2])
	put(thigh, from, (knee - from).angle(), (knee - from).length() / LEG)
	put(thigh + 1, knee, (to - knee).angle(), (to - knee).length() / LEG)
	# A lifted foot points on from the shin.
	var point := (to - knee).angle() + (0.0 if s > 0 else PI)
	put(thigh + 2, to, lerp_angle(0.0, point, clampf(lift * 4.0, 0, 0.75)))

func _put_arm(s: int, p: PackedFloat32Array, o: int) -> void:
	var a := deg_to_rad(p[o])
	var arm := ARM_L if s < 0 else ARM_R
	var lift := smoothstep(1.4, 3.0, a) * 0.022
	var from := spot(CHEST, Vector2(s * (SHOULDER.x - lift * 0.4), SHOULDER.y - lift))
	var to := from + Vector2(s * sin(a), cos(a)) * (UPPER + FORE) * clampf(p[o + 1], 0.1, 1.0)
	# A hand goes around the face, not across it.
	var away := to - Vector2(0, 0.06) - spot(SKULL, Vector2(0, -0.09)) + Vector2(s * 0.02, 0)
	if to.y < from.y + 0.05 and away.length() < 0.175:
		to += away.normalized() * (0.175 - away.length())
	var held := tied if s < 0 else 0.0
	to = to.lerp(hold + Vector2(0.085, 0), held)
	var pull := maxf(1.0, from.distance_to(to) / (UPPER + FORE - 0.001))      # Paper arms stretch.
	var elbow := _bend(from, to, UPPER * pull, FORE * pull, p[o + 2] * s)
	var out := (to - elbow).angle()
	put(arm, from, (elbow - from).angle(), (elbow - from).length() / UPPER)
	put(arm + 1, elbow, out, (to - elbow).length() / FORE)
	fingers(s, to, lerp_angle(out + s * deg_to_rad(p[o + 3]), (hold - to).angle(), held * 0.8), lerpf(p[o + 4], 0.45, held), 0.28 - 0.2 * p[o + 4], 1.24)

## The cloth follows the legs and swings on after them.
func _drape(delta: float, lean: float) -> void:
	for k in 2:
		var s := -1 if k == 0 else 1
		var far := _flare
		for thigh in [THIGH_L, THIGH_R]:
			var knee := spot(thigh, Vector2(LEG, 0))
			var ankle := spot(thigh + 1, Vector2(LEG * 2, 0))
			var from := spot(PELVIS, Vector2(s * HEM.x, 0.0))
			for q in [knee, knee.lerp(ankle, 0.5)]:
				var way: Vector2 = q - from
				far = maxf(far, (atan2(way.x * s, maxf(0.02, way.y)) - 0.10) * 0.86)
		var now: Vector2 = _sway[k]
		var step := minf(delta, 0.02)
		now.y += ((-s * far + lean * 0.35 - now.x) * 260.0 - now.y * 15.0) * step
		now.x += now.y * step
		# It may swing wider than the legs, but never leaves a knee outside.
		now.x = clampf(-s * maxf(-s * now.x, far * 0.95), -2.0, 2.0)
		_sway[k] = now
		var top := spot(PELVIS, Vector2(s * HEM.x, HEM.y))
		put(HEM_L if s < 0 else HEM_R, top, now.x, minf(1.0, (-0.014 - top.y) / maxf(0.03, (_long + 0.06) * cos(now.x))))
