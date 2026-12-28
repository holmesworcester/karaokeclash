extends RefCounted
## The cast, as puppets with their joints at the ground. An `act` says what they do: strike (0 is raised, 1 is
## contact), awake, beat, voice, top (the shield they aim at), was and soon (seconds from and to a word), duck (1 to
## keep the face below the words), since (seconds after a launch) and held (whom the goose has by the crest).

const Pen := preload("res://themes/gaul/pen.gd")
const SKIN := Color("ffd3a4")
const REACH := [258.0, 256.0, 290.0, 240.0]   ## From each hero to the shield.

## Draws the hero of a mic and answers with where the mouth is.
static func hero(kind: int, pen: Pen, on: Transform2D, act: Dictionary) -> Vector2:
	if kind != 2:
		pen.shade(on, 96)
	match kind:
		0: return _grandmother(pen, on, act)
		1: return _trumpeter(pen, on * Pen.place(Vector2.ZERO, 0, Vector2(0.9, 0.9)), act)
		2: return _boar(pen, on, act)
	return _goose(pen, on, act)

static func _breath(act: Dictionary) -> Vector2:
	var dip: float = 0.035 * (0.5 + act.awake) * cos(TAU * act.beat)
	return Vector2(1.0 + dip, 1.0 - dip)

static func eyes(pen: Pen, head: Transform2D, spots: Array, size: float, look: Vector2, open := 1.0) -> void:
	for spot in spots:
		pen.put("eye", head * Pen.place(spot, 0, Vector2(size, size * maxf(0.12, open))))
		if open > 0.3:
			pen.ball(head * Pen.place(spot, 0, Vector2(size, size * open)), look * Vector2(4, 6), 4.6, Pen.INK)

## The two or three frames in which a weapon is too fast to see.
static func _rushing(act: Dictionary) -> bool:
	return act.awake > 0.5 and (act.soon < 0.05 or act.was < 0.05)

static func _smear(pen: Pen, on: Transform2D, way: PackedVector2Array, wide: float) -> void:
	pen.brush(on, way[0], way[1], way[2], wide, Color(1, 1, 1, 0.8))

static func blink(act: Dictionary, shift: float) -> float:
	return 0.0 if fposmod(act.clock + shift, 3.7) < 0.12 else 1.0

static func mouth(pen: Pen, head: Transform2D, at: Vector2, open: float, wide := 13.0) -> void:
	if open < 0.12:
		pen.brush(head, at + Vector2(-wide, -4), at + Vector2(0, 7), at + Vector2(wide, -5), 5)
		return
	var hole := head * Pen.place(at, 0, Vector2(wide / 10, 0.35 + 1.15 * open))
	pen.ball(hole, Vector2.ZERO, 10, Pen.INK)
	pen.ball(hole, Vector2(0, 4.5), 5, Color("e8604c"))

static func _grandmother(pen: Pen, on: Transform2D, act: Dictionary) -> Vector2:
	var s: float = act.strike
	var up: float = act.awake
	var body := on * Pen.place(Vector2(0, -10), lerpf(0.0, lerpf(-0.16, 0.2, s), up), _breath(act))
	var tap := maxf(0.0, sin(TAU * act.beat)) * 0.35 * (1.0 - up)
	for x in [-34, 30]:
		pen.put("clog", on * Pen.place(Vector2(x, -7), -tap if x > 0 else 0.0))
	# The ladle: a staff at rest, a mallet when there is work to do.
	var low := Vector2(72, -100)
	var far := acos(clampf((-act.top.y + low.y) / 200.0, -0.6, 0.9))
	var hand := Vector2(-86, -146).lerp(Vector2(64, -236), s).lerp(Vector2(64, -236).lerp(low, s), s)
	var tool := on * Pen.place(Vector2(78, -8).lerp(hand, up), lerpf(0.06, lerpf(-1.15, far, s), up))
	var inverse := on.affine_inverse()
	var grips := []
	for k in 2:
		grips.append(inverse * (tool * Vector2(0, -lerpf(84 + 26 * k, 4 + 32 * k, up))))
	pen.arm(on, inverse * (body * Vector2(-36, -100)), Vector2(-74, -120).lerp(grips[1], 0.35) + Vector2(-14, 26), grips[1], Vector3(26, 46, 20), SKIN)
	pen.put("granny-body", body)
	var head := on * Pen.place(inverse * (body * Vector2(6, -122)), lerpf(0.05 * sin(TAU * act.beat / 2), lerpf(-0.22, 0.24, s), up), Vector2.ONE)
	pen.put("granny-head", head)
	var look := Vector2(0.7, 0.3) if up > 0.5 else Vector2(0.3, 0.7)
	eyes(pen, head, [Vector2(20, -66), Vector2(42, -68)], 1.0, look, blink(act, 0.0) * lerpf(0.55, 1.0, up))
	mouth(pen, head, Vector2(32, -17), act.voice)
	pen.put("nose", head * Pen.place(Vector2(56, -46), 0, Vector2(0.86, 0.86)))
	var cross := lerpf(0.0, 7.0, up)
	pen.brush(head, Vector2(4, -88), Vector2(16, -94), Vector2(29, -86 + cross), 8, Color("a9a294"))
	pen.brush(head, Vector2(36, -87 + cross), Vector2(46, -95), Vector2(56, -90), 8, Color("a9a294"))
	if _rushing(act):
		_smear(pen, tool, PackedVector2Array([Vector2(0, -204).rotated(-1.25), Vector2(0, -250).rotated(-0.6), Vector2(0, -204)]), 62)
	pen.put("ladle", tool)
	pen.arm(on, inverse * (body * Vector2(34, -98)), (grips[0] + Vector2(34, -98)) / 2 + Vector2(14, 34), grips[0], Vector3(28, 52, 20), SKIN)
	for k in 2:
		pen.put("fist", tool * Pen.place(Vector2(0, -lerpf(84 + 26 * k, 4 + 32 * k, up)), PI / 2))
	return head * Vector2(56, -16)

static func _trumpeter(pen: Pen, on: Transform2D, act: Dictionary) -> Vector2:
	var s: float = act.strike
	var up: float = act.awake
	var hips := Vector2(lerpf(-8, 10, s) * up, lerpf(-60, -16, act.duck) + 4 * cos(TAU * act.beat))
	for x in [-26, 26]:
		pen.limb(on, hips + Vector2(x * 0.6, -6), Vector2(x * lerpf(1.4, 2.6, act.duck) + 8 * s, hips.y / 2), Vector2(x, -10), Vector3(30, 24, 18), pen.deep)
		pen.put("clog", on * Pen.place(Vector2(x, -7)))
	var lean := lerpf(0.02 * sin(TAU * act.beat / 2), lerpf(-0.2, 0.12, s), up)
	var body := on * Pen.place(hips, lean, _breath(act))
	var inverse := on.affine_inverse()
	var head := on * Pen.place(inverse * (body * Vector2(2, -146)), lerpf(0.0, lerpf(-0.16, 0.1, s), up))
	var tool := on * Pen.place(Vector2(84, -4).lerp(inverse * (head * Vector2(48, -20)), up), lerpf(0.05, lerpf(0.55, lerpf(1.42, 1.12, act.duck), s), up))
	var hold: Vector2 = inverse * (tool * Vector2(0, -lerpf(150, 112, up)))
	pen.arm(on, inverse * (body * Vector2(-22, -120)), hold.lerp(Vector2(-20, -150), 0.5) + Vector2(-8, 60), hold, Vector3(20, 22, 14), pen.pale)
	pen.put("horn-body", body)
	pen.put("horn-head", head)
	eyes(pen, head, [Vector2(16, -62), Vector2(36, -63)], 0.95, Vector2(0.7, 0.2), blink(act, 1.3) * lerpf(0.5, 1.0, up))
	# He fills his cheeks before a word and empties them on it.
	var full := clampf(1.0 - s, 0.0, 1.1) * up
	if act.voice > 0.12 and up < 0.5:
		mouth(pen, head, Vector2(26, -12), act.voice)
	pen.ball(head, Vector2(24, -26), 9 + 17 * full, SKIN, 2.6)
	pen.ball(head, Vector2(20, -30), 5 + 6 * full, Color("ffab8a"))
	pen.put("nose", head * Pen.place(Vector2(50, -40), 0.25, Vector2(0.95, 0.72)))
	pen.brush(head, Vector2(2, -84), Vector2(12, -92), Vector2(25, -83), 8, Color("a9a294"))
	pen.brush(head, Vector2(30, -83), Vector2(40, -92), Vector2(50, -86), 8, Color("a9a294"))
	pen.put("horn", tool)
	var near: Vector2 = inverse * (tool * Vector2(0, -lerpf(110, 56, up)))
	pen.arm(on, inverse * (body * Vector2(24, -116)), near.lerp(Vector2(30, -170), 0.5) + Vector2(6, 58), near, Vector3(22, 24, 15), pen.pale)
	for grip in [hold, near]:
		pen.put("fist", on * Pen.place(grip, on.affine_inverse().basis_xform(tool.x).angle() + 0.2, Vector2(0.82, 0.82)))
	# What comes out of the bell.
	var blast: float = minf(act.was / 0.3, act.since / 0.5)
	if blast < 1.4 and up > 0.6:
		for k in 3:
			var t := blast - k * 0.16
			if t > 0 and t < 1:
				var wide := 26 + (150 if act.since < 0.5 else 80) * t
				var mid: Vector2 = tool * Vector2(118 + 66 * t, -226)
				var side: Vector2 = tool.y.normalized() * wide * on.get_scale().y
				pen.brush(Transform2D.IDENTITY, mid - side, mid + tool.x.normalized() * wide * 0.7 * on.get_scale().y, mid + side, 9 * (1 - t) * on.get_scale().y, Color.WHITE)
	return head * Vector2(46, -18)

static func _boar(pen: Pen, on: Transform2D, act: Dictionary) -> Vector2:
	# He paws the ground, takes a run of two steps and is there on the word.
	var up: float = act.awake
	var size := 1.12
	var there: float = act.top.x / size - 188
	var far := lerpf(0.0, lerpf(-52, there, act.strike), up)
	var bump: float = exp(-act.was * 13) * up
	on = on * Pen.place(Vector2.ZERO, 0, Vector2(size, size))
	pen.shade(on * Pen.place(Vector2(far, 0)), 100)
	var body := on * Pen.place(Vector2(far, -76 - 8 * absf(sin(far * 0.06)) * up), lerpf(0.0, lerpf(0.07, -0.05, act.strike), up), _breath(act) * Vector2(1 - 0.13 * bump, 1 + 0.12 * bump))
	for k in 4:
		var x: float = [-58, 48, -30, 74][k]
		var foot := Vector2(x + 24 * sin(far * 0.07 + k * 1.7) * up, 70)
		if k == 3 and act.soon > 0.3:
			var scrape := fposmod(act.beat * 2, 1.0)
			foot += Vector2(18 - 40 * scrape, -14 * sin(PI * scrape))
		pen.limb(body, Vector2(x * 0.9, 30), Vector2(x, 50), foot - Vector2(0, 10), Vector3(34, 26, 20), Color("643a29") if k < 2 else Color("8b5a3c"))
		pen.put("hoof", body * Pen.place(foot - Vector2(0, 7)))
		if k == 1:
			pen.brush(body, Vector2(-96, -10), Vector2(-138, -30 - 20 * bump), Vector2(-122, -48), 13)
			pen.put("boar-body", body)
	var head := body * Pen.place(Vector2(72, -26), lerpf(0.12 + 0.05 * sin(TAU * act.beat / 2), lerpf(0.34, -0.06, act.strike), up))
	pen.put("boar-head", head)
	eyes(pen, head, [Vector2(20, -38), Vector2(38, -36)], 0.8, Vector2(0.6, 0.5), blink(act, 2.1) * lerpf(0.45, 1.0, up))
	pen.brush(head, Vector2(4, -58), Vector2(18, -62), Vector2(30, -50 + 5 * up), 9)
	pen.brush(head, Vector2(33, -50 + 5 * up), Vector2(42, -58), Vector2(52, -52), 9)
	if act.voice > 0.12:
		mouth(pen, head, Vector2(48, 20), act.voice, 15)
	if _rushing(act):
		for y in [-104, -70, -36]:
			pen.brush(on, Vector2(far - 120, y), Vector2(far - 170, y), Vector2(far - 230 - y * 0.3, y), 10, Color(1, 1, 1, 0.8))
	return head * Vector2(100, 8)

static func _goose(pen: Pen, on: Transform2D, act: Dictionary) -> Vector2:
	var s: float = act.strike
	var up: float = act.awake
	for x in [-22, 26]:
		pen.limb(on, Vector2(x * 0.8, -56), Vector2(x, -36), Vector2(x, -12), Vector3(12, 10, 10), Color("ff9d2e"))
		pen.put("goose-foot", on * Pen.place(Vector2(x, -8), -0.25 * maxf(0, sin(TAU * act.beat)) * (1 - up) if x > 0 else 0.0))
	var body := on * Pen.place(Vector2(0, lerpf(-98, -84, act.duck)), lerpf(0.0, lerpf(-0.18, 0.16, s), up), _breath(act))
	var inverse := on.affine_inverse()
	pen.put("goose-body", body)
	var root: Vector2 = inverse * (body * Vector2(50, -28))
	# The neck is drawn in while words are up, and shoots out like a spring.
	var high := Vector2(lerpf(18, 34, act.duck), lerpf(-262, -176, act.duck) + 5 * sin(TAU * act.beat / 2))
	var rest := Vector2(70, lerpf(-236, -178, act.duck) + 6 * cos(TAU * act.beat))
	var aim: Vector2 = act.top + Vector2(-86, -46)
	var spot: Vector2 = rest.lerp(high.lerp(aim, s), up)
	var turn := lerpf(0.04, lerpf(-0.3, 0.46, s), up)
	if act.held != null:
		spot = act.held + Vector2(-60 if act.held.x > 0 else 60, -30)
		turn = 0.2
	var bend := Vector2(maxf(100, spot.x * 0.6), lerpf(root.y, spot.y, 0.35))
	pen.limb(on, root, bend, spot, Vector3(62, 28, 38), Color.WHITE)
	pen.ball(on, root + Vector2(-1, 7), 31, Color.WHITE)
	# A scarf in the mic's color, with its ends in the wind.
	var flap: float = maxf(exp(-act.was * 9) * up, 0.25 * up * absf(sin(PI * act.beat)))
	for k in 2:
		pen.limb(on, root + Vector2(-30, -22), root + Vector2(-58, -16 + 16 * k), root + Vector2(-92 + 14 * k, -26 + 26 * k - 34 * flap + 5 * sin(act.beat * PI + k)), Vector3(12, 20, 17), pen.own if k else pen.deep)
	pen.limb(on, root + Vector2(-32, -26), root + Vector2(4, 4), root + Vector2(38, -26), Vector3(17, 22, 17), pen.own)
	var head := on * Pen.place(spot, turn, Vector2(1.05, 1.05))
	if _rushing(act) and act.held == null:
		_smear(pen, on, PackedVector2Array([high + Vector2(34, 6), high.lerp(aim, 0.5) + Vector2(20, -26), spot]), 58)
	var gape: float = maxf(act.voice, 0.7 * up * clampf(1.0 - s, 0, 1))
	pen.put("goose-jaw", head * Pen.place(Vector2(28, 2), 0.5 * gape))
	pen.put("goose-head", head)
	eyes(pen, head, [Vector2(4, -30), Vector2(24, -32)], 0.85, Vector2(0.7, 0.4), blink(act, 0.7) * lerpf(0.5, 1.0, up))
	pen.brush(head, Vector2(-10, -48), Vector2(4, -52), Vector2(15, -40), 7)
	pen.brush(head, Vector2(20, -40), Vector2(28, -52), Vector2(38, -48), 7)
	pen.put("goose-wing", body * Pen.place(Vector2(18, -18), 0.75 * flap, Vector2(1, 1 - 0.2 * flap)))
	return head * Vector2(80, 0)

## A legionary. `how`: press (how far he is pushed down, 0 to 1), fear, look, roof and plate (his shields),
## brace (his shield in front of him), run (his legs are a wheel), bare (no sandals), hit (1 at a blow, falling to 0).
static func soldier(pen: Pen, on: Transform2D, how: Dictionary) -> void:
	var press: float = how.get("press", 0.0)
	if not how.get("bare", false):
		pen.shade(on, 62)
	var hips := Vector2(0, -lerpf(48, 13, press))
	var fat := Vector2(1 + 0.42 * press, 1 - 0.46 * press)
	var foot := Color("b9773a")
	if how.has("run"):
		_wheel(pen, on, how.run)
	else:
		for x in [-17, 17]:
			var far: float = x * (1 + 0.9 * press)
			var lift: float = how.get("step", 0.0) * (1 if x > 0 else -1)
			var toe := Vector2(far, -8 - maxf(0, lift) * 16)
			pen.limb(on, hips + Vector2(x * 0.8, -4), Vector2(far * 1.3 + 10, (hips.y + toe.y) / 2), toe, Vector3(17, 15, 11), SKIN, 3.6)
			if how.get("bare", false):
				pen.ball(on, toe + Vector2(6, 0), 9, SKIN, 3)
			else:
				pen.put("sandal", on * Pen.place(toe))
	var body := on * Pen.place(hips, how.get("lean", 0.0), fat)
	var inverse := on.affine_inverse()
	var neck: Vector2 = inverse * (body * Vector2(2, -80))
	var head := on * Pen.place(neck, how.get("nod", 0.0), Vector2(1 + 0.14 * press, 1 - 0.2 * press))
	var top := crown(press)
	var hands := [Vector2(-52, top.y + 8), Vector2(54, top.y + 8)]
	if not how.get("roof", false):
		var wave: float = how.get("wave", 0.0)
		hands = [neck + Vector2(-46, -40 - 24 * sin(wave)), neck + Vector2(52, -40 + 24 * sin(wave))]
	var hit: float = how.get("hit", 0.0)
	var plate := Vector2(60 - 16 * hit, -74)
	if how.get("brace", false):
		hands = [plate + Vector2(-2, 16), plate + Vector2(-4, -20)]
	pen.arm(on, neck + Vector2(24, 14), Vector2(80, (hands[1].y + neck.y) / 2 + 12), hands[1], Vector3(20, 17, 12), SKIN, 3.6)
	pen.put("legion-body", body)
	pen.put("legion-head", head)
	var fear: float = how.get("fear", 0.5)
	eyes(pen, head, [Vector2(17, -48), Vector2(38, -49)], 0.86 + 0.3 * fear + 0.5 * hit, how.get("look", Vector2(-0.7, -0.3)) * (1.0 - 0.3 * fear))
	pen.put("nose", head * Pen.place(Vector2(42, -26), 0, Vector2(0.72, 0.72)))
	if fear > 0.6:
		mouth(pen, head, Vector2(20, -4), 0.35 + 0.6 * hit, 12)
	else:
		pen.brush(head, Vector2(6, 0), Vector2(20, -12), Vector2(34, 1), 4)
	pen.arm(on, neck + Vector2(-28, 16), Vector2(-76, (hands[0].y + neck.y) / 2 + 12), hands[0], Vector3(20, 17, 12), SKIN, 3.6)
	for hand in hands:
		pen.put("fist" if how.get("roof", false) else "palm", on * Pen.place(hand, 0.0, Vector2(0.68, 0.68)))
	if how.get("roof", false):
		pen.put("roof-hit" if hit > 0.3 else "roof-dent" if press > 0.6 else "roof", on * Pen.place(top, how.get("tilt", 0.0)))
	if how.get("brace", false):
		pen.put("shield-hit" if hit > 0.3 else "shield", on * Pen.place(plate, -0.1 + how.get("tilt", 0.0), Vector2(0.72, 1.05)))
	if how.get("plate", false):
		pen.put("shield", on * Pen.place(Vector2(6, -72 - how.get("lift", 0.0)), how.get("tilt", 0.0)))

## The middle of the shield that he holds over his head.
static func crown(press: float) -> Vector2:
	return Vector2(0, -lerpf(48, 13, press) - 80 * (1 - 0.46 * press) - 104 * (1 - 0.2 * press))

## Legs that go too fast to count.
static func _wheel(pen: Pen, on: Transform2D, turn: float) -> void:
	var hub := Vector2(0, -34)
	for k in 5:
		var way := Vector2.from_angle(turn + TAU * k / 5) * Vector2(40, 26)
		pen.limb(on, hub, hub + way * 0.6 + Vector2(8, 0), hub + way, Vector3(14, 12, 9), SKIN, 3.4)
		pen.put("sandal", on * Pen.place(hub + way, 0.3 * sin(turn + k)))
	for k in 3:
		var from := turn * 0.7 + k * 2.1
		pen.brush(on, hub + Vector2.from_angle(from) * 50, hub + Vector2.from_angle(from + 0.5) * 62, hub + Vector2.from_angle(from + 1.0) * 50, 4)

## Somebody at the table, with a mug in the air on every other beat.
static func guest(kind: int, pen: Pen, on: Transform2D, beat: float, clock: float) -> void:
	var lift := pow(maxf(0.0, sin(PI * (beat / 2 + kind * 0.5))), 0.6)
	var act := {strike = 0.0, awake = 0.0, beat = beat + kind * 0.5, voice = lift * 0.6, clock = clock + kind}
	var bob := on * Pen.place(Vector2(0, -8 * lift), 0.05 * sin(PI * beat / 2 + kind))
	var hand := Vector2(66 + 14 * lift, -92 - 104 * lift)
	match kind:
		2:
			bob = bob * Pen.place(Vector2(-14, 0), 0, Vector2(0.84, 0.84))
			pen.put("boar-body", bob * Pen.place(Vector2(-34, -60), -0.5))
			var head := bob * Pen.place(Vector2(16, -108), -0.1 - 0.2 * lift)
			pen.put("boar-head", head)
			eyes(pen, head, [Vector2(20, -38), Vector2(38, -36)], 0.8, Vector2(0.5, 0), 0.25 + 0.75 * blink(act, 2))
			mouth(pen, head, Vector2(48, 20), act.voice, 15)
			return
		3:
			pen.limb(bob, Vector2(-6, -10), Vector2(-16, -90), Vector2(0, -158), Vector3(72, 40, 34), Color.WHITE)
			pen.limb(bob, Vector2(-38, -64), Vector2(-6, -40), Vector2(24, -68), Vector3(17, 22, 17), pen.own)
			var head := bob * Pen.place(Vector2(0, -160), -0.35 * lift)
			pen.put("goose-jaw", head * Pen.place(Vector2(28, 2), 0.5 * act.voice))
			pen.put("goose-head", head)
			eyes(pen, head, [Vector2(4, -30), Vector2(24, -32)], 0.85, Vector2(0.7, 0.2), blink(act, 1))
			return
	pen.put(["granny-body", "horn-body", "", "", "legion-body"][kind], bob * Pen.place(Vector2(0, [0, -20, 0, 0, -26][kind])))
	var head := bob * Pen.place(Vector2(4, [-118, -158, 0, 0, -106][kind]), -0.14 * lift)
	pen.put(["granny-head", "horn-head", "", "", "legion-head"][kind], head)
	eyes(pen, head, [[Vector2(20, -66), Vector2(42, -68)], [Vector2(16, -62), Vector2(36, -63)], [], [], [Vector2(17, -48), Vector2(38, -49)]][kind], 0.95, Vector2(0.4, 0), blink(act, 0))
	mouth(pen, head, [Vector2(32, -17), Vector2(26, -12), Vector2.ZERO, Vector2.ZERO, Vector2(20, -4)][kind], act.voice)
	pen.put("nose", head * Pen.place([Vector2(56, -46), Vector2(50, -40), Vector2.ZERO, Vector2.ZERO, Vector2(42, -26)][kind], 0, Vector2(0.8, 0.76)))
	pen.arm(bob, Vector2(30, -92), Vector2(74, -70), hand, Vector3(24, 24, 14), [SKIN, pen.pale, SKIN, SKIN, SKIN][kind])
	pen.put("mug", bob * Pen.place(hand + Vector2(14, -2), 0.3 * lift - 0.05, Vector2(1.5, 1.5)))
	pen.put("fist", bob * Pen.place(hand, 0, Vector2(0.8, 0.8)))
