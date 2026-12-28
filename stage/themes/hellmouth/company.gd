extends RefCounted
## What goes on in hell. Every piece stands on (0, 0), is about 460 tall, faces the great mouth on its right, and keeps the beat.

const Paint := preload("res://themes/hellmouth/paint.gd")
const Imp := preload("res://themes/hellmouth/imp.gd")
const SETS := [["pot", "bellows"], ["great", "pans"], ["barrow", "ladder"], ["horn", "drums"]]
const LEATHER := Color(0.40, 0.13, 0.09)

var canvas: CanvasItem
var home: Transform2D
var now := 0.0      ## Seconds.
var beat := 0.0
var on := false     ## Whether the song runs.
var zeal := 0.0     ## 0 dozes, 1 gives it all.
var voice := 0.0

func play(piece: String) -> void:
	call(piece)
	canvas.draw_set_transform(Vector2.ZERO)

## 1 on the beat, after a quick swing up to it, and then it settles.
func strike(at: float, sharp := 7.0) -> float:
	var from := fposmod(at, 1.0)
	return maxf(exp(-from * sharp), pow(clampf((from - 0.70) / 0.30, 0, 1), 3)) * zeal if on else 0.0

## Up and down once a beat, as in a hop.
func hop(at: float) -> float:
	return absf(sin(PI * at)) * zeal if on else 0.0

func imp(head: String, hip: Vector2, body := "lean") -> Imp:
	var it := Imp.new(canvas, home)
	it.head = head
	it.body = body
	it.hip = hip
	it.doze = 1 - zeal
	it.nod = (1 - zeal) * (0.30 + 0.03 * sin(now * 1.4)) + 0.09 * sin(PI * beat) * zeal
	it.wag = 0.5 * sin(now * 1.1 + hip.x) + 0.45 * sin(PI * beat) * zeal
	return it

func put(name: String, at: Transform2D, tint := Color.WHITE) -> void:
	Paint.put(canvas, name, home * at, tint)

## A soul keeps its own colors. `at` is where the hem of its shirt is.
func soul(kind: int, at: Vector2, size: float, glad := true, turn := 0.0, alpha := 1.0) -> void:
	put("soul%d%s" % [posmod(kind, 4), "!" if glad else ""], Transform2D(turn, Vector2(size, size), 0, at), Paint.true_(Color(1, 1, 1, alpha)))

func fire(at: Vector2, wide: float, tall: float, kind: int) -> void:
	Paint.flame(canvas, home, at, wide, tall * (0.85 + 0.15 * sin(now * 7 + kind * 2.3)), kind, now * 3.3 + kind * 1.7, Paint.true_())

## A hot bath, in shirts. The cook looks in from behind.
func pot() -> void:
	var rise := hop(beat / 2 + 0.25)
	var cook := imp("tusk", Vector2(0, -150 - 62 * rise))
	cook.hands = [Vector2(-104, -238), Vector2(104, -238)]
	cook.grip = ["fist", "fist"]
	cook.open = rise > 0.6
	cook.trunk()
	cook.skull()
	put("pot-back", Transform2D(0, Vector2(0, -208)))
	for k in 3:
		var up := hop(beat / 2 + k / 3.0)
		soul(k, Vector2((k - 1) * 82, -46 - 66 * up - 8 * sin(now + k)), 0.62, up > 0.35, 0.12 * sin(PI * beat / 2 + k * 2))
	cook.arm(0)
	cook.arm(1)
	for k in 5:
		fire(Vector2((k - 2) * 58, 4), 80, 70 + 60 * zeal + 26 * strike(beat), k)
	put("pot", Transform2D(0.02 * sin(PI * beat) * zeal, Vector2(0, -208)))
	for k in 4:
		fire(Vector2((k - 1.5) * 74, 14), 74, 34 + 42 * zeal + 24 * strike(beat), k + 1)

## He keeps the fire going, one squeeze a beat.
func bellows() -> void:
	var shut := strike(beat, 4.0)
	var gape := 0.08 + 0.40 * (1 - shut) * (0.35 + 0.65 * zeal)
	var tip := Vector2(98, -176 + 10 * shut)
	var top := Transform2D(gape, Vector2(0.80, 0.34), 0, tip)
	var low := Transform2D(-0.20, Vector2(0.80, 0.34), 0, tip)
	var it := imp("puff", Vector2(-122 + 14 * shut, -178 + 14 * shut))
	it.lean = 0.10 + 0.14 * shut
	it.open = shut > 0.45
	it.hands = [top * Vector2(-236, 0), low * Vector2(-236, 0)]
	it.grip = ["fist", "fist"]
	it.elbows = [-1.0, -1.0]
	it.feet = [Vector2(-186, 0), Vector2(-62, 0)]
	it.tail()
	it.leg(0)
	it.leg(1)
	it.trunk()
	it.skull()
	it.arm(1)
	# The leather between the boards, fold by fold.
	var folds := []
	for k in 8:
		var x := -34.0 - k * 24.0
		var up := top * Vector2(x, 10)
		var down := low * Vector2(x, -10)
		folds.append([up, up.lerp(down, 0.5) - Vector2(16 if k % 2 else 0, 0), down])
	canvas.draw_set_transform_matrix(home)
	for k in 7:
		var shade := Paint.true_(LEATHER.darkened(0.3 * (k % 2)))
		for n in 2:
			canvas.draw_primitive([folds[k][n], folds[k + 1][n], folds[k + 1][n + 1], folds[k][n + 1]], [shade, shade, shade, shade], [])
	for fold in folds:
		canvas.draw_polyline(fold, Paint.true_(Paint.INK), 3)
	put("board", low)
	put("board", top)
	put("nozzle", Transform2D(0.04, Vector2(0.9, 0.9), 0, tip))
	it.arm(0)
	for k in 3:
		Paint.flame(canvas, home * Transform2D(PI / 2 + (k - 1) * 0.16, tip + Vector2(74, 2)), Vector2.ZERO, 58, 170 * shut * (1 - 0.18 * absf(k - 1)), k, now * 9 + k, Paint.true_())

## The great devil. He has an endless supper: whoever goes in at the top comes out at the belly, laughing.
func great() -> void:
	home = home * Transform2D(0, Vector2(0.88, 0.88), 0, Vector2(-8, 0))
	var t := fposmod(beat / 4, 1.0) if on else 0.0
	var who := int(floorf(beat / 4))
	var gape := (smoothstep(0.10, 0.20, t) - smoothstep(0.31, 0.37, t)) * zeal
	var chew := absf(sin(TAU * 4 * t)) * float(t > 0.40 and t < 0.66) * 0.16
	var push := (smoothstep(0.58, 0.66, t) - smoothstep(0.86, 0.94, t)) * zeal
	var full := sin(PI * clampf((t - 0.36) / 0.4, 0, 1)) * zeal
	var bob := 7 * strike(beat, 5.0)
	var neck := Vector2(0, -292 + bob)
	var lip := neck + Vector2(0, -34 - 34 * gape + 3 * sin(now * 1.4))
	var it := imp("great", neck + Vector2(0, 150), "round")
	put("rock", Transform2D(0, Vector2(0, -74)))
	it.tail()
	put("round2" if push > 0.4 else "round", Transform2D(0, Vector2(1.22 + 0.10 * full, 1.20 - 0.03 * full), 0, neck))
	for side in [-1, 1]:
		var hip := neck + Vector2(side * 62, 196)
		var foot := Vector2(side * 128, -36)
		var knee := Vector2(side * (132 + 5 * strike(beat + side * 0.5)), neck.y + 118)
		it.put("foot", Transform2D(0, Vector2(side * 1.15, 1.15), 0, foot))
		it.bone("shin", knee, foot, 104)
		it.bone("thigh", hip, knee, 108)
	# What comes out slides off his belly and hops away.
	if push > 0.0 and t < 0.94:
		var u := clampf((t - 0.62) / 0.30, 0, 1)
		var way := Vector2(0, neck.y + 226).lerp(Vector2(196, 0), u) - Vector2(0, 130 * sin(PI * u))
		if u > 0:
			soul(who, way, 0.26 + 0.30 * u, true, 0.9 * sin(PI * u))
	put("jaw", Transform2D(0, Vector2(0.58, 0.58), 0, lip + Vector2(0, -56 + 58 * (gape + chew))))
	var mouth := lip + Vector2(0, 30)
	var hand := Vector2(150, neck.y + 150)
	var meal := clampf((t - 0.02) / 0.24, 0, 1)
	var lift := smoothstep(0, 1, meal) * (1 - smoothstep(0.30, 0.55, t))
	hand = hand.lerp(lip + Vector2(92, 20), lift) + Vector2(50 * sin(PI * lift), 0)
	var next := t < 0.30
	var gulp := smoothstep(0.25, 0.30, t)
	if next and gulp > 0:
		soul(who, mouth + Vector2(0, 60 * (1 - gulp)), 0.5 * (1 - 0.7 * gulp), true, 0, 1 - gulp * gulp)
	put("great", Transform2D(0.05 * sin(PI * beat / 2) * zeal, Vector2(0.58, 0.58), 0, lip))
	it.hands = [Vector2(-138, neck.y + 128 - 26 * strike(beat, 5.0)), hand]
	it.grip = ["fist", "open"]
	put("bone", Transform2D(-PI / 2 - 0.12, Vector2(1.5, 1.5), 0, it.hands[0] + Vector2(4, 34)))
	it.elbows = [-1.0, lerpf(1, -1, lift)]
	it.arm(0)
	if next and gulp <= 0:
		soul(who, hand + Vector2(-10 - 36 * lift, 74), 0.5, true, 0.10 * sin(now * 9))
	it.arm(1)

## Two pans, one over his head and one time out in front, as hard as he can.
func pans() -> void:
	var hit := strike(beat, 6.0)
	var high := posmod(int(floorf(beat + 0.30)), 2) == 0
	var it := imp("gigas", Vector2(0, -184 + (-14 if high else 26) * hit))
	it.grip = ["fist", "fist"]
	it.feet = [Vector2(-66, 0), Vector2(66, 0)]
	it.tail()
	it.leg(0)
	it.leg(1)
	it.trunk()
	it.skull()
	var meet := Vector2(0, -486) if high else Vector2(0, -196)
	for n in 2:
		var side := 2 * n - 1
		var idle := Vector2(side * 92, -150)
		var ready := Vector2(side * 128, -306)
		var clash := meet + Vector2(side * 104, 104 if high else 40)
		it.hands[n] = idle.lerp(ready, zeal).lerp(clash, hit)
		it.elbows[n] = side * (1 if high and hit > 0.5 else -1)
		var aim := Vector2(side * 0.25, 1).lerp(Vector2(side * 0.42, -1), zeal).lerp(meet + Vector2(side * 9, 0) - clash, hit)
		put("pan", Transform2D(aim.angle() + PI / 2, Vector2(lerpf(1, 0.42, hit), 1), 0, it.hands[n]), Paint.true_())
		it.arm(n)
	var ring := exp(-fposmod(beat, 1.0) * 6) * zeal if on else 0.0
	if ring > 0.08:
		canvas.draw_set_transform_matrix(home)
		for k in 9:
			var way := Vector2.from_angle(TAU * k / 9 + 0.2)
			canvas.draw_line(meet + way * (62 + 40 * (1 - ring)), meet + way * (74 + 78 * (1 - ring) + 24 * (k % 2)), Paint.true_(Color(1, 0.84, 0.36, ring)), 7 * ring)

## A ride in the barrow, straight to the mouth.
func barrow() -> void:
	var step := beat / 2 if on else 0.0
	var roll := 26 * sin(PI * beat / 4) * zeal
	var jolt := 7 * strike(beat, 6.0)
	home = home * Transform2D(0, Vector2(roll, 0))
	var axle := Vector2(120, -44)
	var cart := Transform2D(0.05 - 0.05 * zeal, Vector2(0.70, 0.70), 0, axle + Vector2(0, -jolt))
	var it := imp("tusk", Vector2(-138, -182 - 8 * hop(beat)))
	it.lean = 0.24
	it.open = strike(beat) > 0.3 or voice > 0.5
	it.hands = [cart * Vector2(-300, -56), cart * Vector2(-292, -48)]
	it.grip = ["fist", "fist"]
	it.elbows = [-1.0, -1.0]
	it.knees = [1.0, 1.0]
	for n in 2:
		var u := fposmod(step + 0.5 * n, 1.0)
		var stride := (u * 2 if u < 0.5 else 2 - u * 2) * 2 - 1
		it.feet[n] = Vector2(-138 + 58 * stride * zeal - 22 * (2 * n - 1) * (1 - zeal), -30 * maxf(0, sin(TAU * u)) * zeal)
	it.tail()
	it.arm(0)
	it.leg(0)
	it.leg(1)
	it.trunk()
	it.skull()
	for k in 3:
		var up := hop(beat + 0.5 * k)
		soul(k + 1, cart * Vector2(-164 + k * 50, 14) - Vector2(0, 16 * up), 0.52, up > 0.4, 0.10 * sin(PI * beat + k * 2))
	put("wheel", Transform2D(step * TAU * 0.5 + roll / 44, Vector2(0.70, 0.70), 0, axle))
	put("barrow", cart)
	it.arm(1)

## Up the ladder, one rung a beat, and off into the mouth.
func ladder() -> void:
	var lean := Transform2D(0.10, Vector2(0.80, 0.80), 0, Vector2(48, 0))
	for k in 4:
		put("ladder", lean * Transform2D(0, Vector2(0, -160 * (k + 1))))
	var from := fposmod(beat, 1.0)
	var rung := (floorf(beat) + smoothstep(0.55, 1.0, from)) if on else 0.0
	for k in 3:
		var n := fposmod(rung + k * 3, 9.0)
		var who := k + int(floorf((rung + k * 3) / 9)) * 3
		if n > 7:
			var u := (n - 7) / 2
			var way := (lean * Vector2(0, -560)).lerp(Vector2(300, -60), u) - Vector2(0, 70 * sin(PI * u))
			soul(who, way, 0.50 * (1 - 0.55 * u), true, 2.4 * u, minf(1, (1 - u) * 4))
		else:
			soul(who, lean * Vector2(0, -80 * n + 26), 0.50, true, 0.10 + 0.09 * sin(PI * rung), minf(1, n * 2))
	var it := imp("beak", Vector2(-112, -186 - 16 * hop(beat)))
	var wave := strike(beat, 4.0)
	it.open = wave > 0.4
	var cheers := hop(beat / 2)
	it.hands = [Vector2(-190, -190).lerp(Vector2(-222, -400), cheers), Vector2(-30, -210).lerp(Vector2(4, -390), wave)]
	it.elbows = [lerpf(-1, 1, cheers), lerpf(1, -1, wave)]
	it.feet = [Vector2(-160, 0), Vector2(-72, 0)]
	it.whole()

## A long horn. It lifts on the beat, and a loud singer sets it on fire.
func horn() -> void:
	var lift := 0.16 + 0.34 * strike(beat / 2, 3.0) + 0.42 * voice * zeal
	var it := imp("boar", Vector2(-70, -186 + 10 * strike(beat)))
	it.lean = -0.14 * zeal
	it.open = false
	var lips := it.chest() * (Vector2(26, -30))
	var pipe := Transform2D(lerpf(0.75, -lift, zeal), Vector2(0.84, 0.84), 0, lips)
	it.nod = -0.06 * zeal + 0.25 * (1 - zeal)
	it.hands = [pipe * Vector2(70, 6), pipe * Vector2(172, 8)]
	it.grip = ["fist", "fist"]
	it.elbows = [-1.0, -1.0]
	it.feet = [Vector2(-128, 0), Vector2(-16 + 22 * strike(beat / 2, 3.0), -16 * hop(beat / 2))]
	it.tail()
	it.leg(0)
	it.leg(1)
	it.trunk()
	it.skull()
	var blow := clampf(voice + 0.5 * strike(beat / 2, 4.0), 0, 1) * zeal
	for k in 3:
		Paint.flame(canvas, home * pipe * Transform2D(PI / 2 + (k - 1) * 0.30, Vector2(296, 0)), Vector2.ZERO, 74, 150 * blow * (1 - 0.2 * absf(k - 1)), k, now * 8 + k, Paint.true_())
	put("horn", pipe)
	it.arm(0)
	it.arm(1)

## Two little kettle drums and two bones. The tongue is for the off-beat.
func drums() -> void:
	var it := imp("toad", Vector2(-30, -172 + 8 * strike(beat)), "round")
	var lick := strike(beat + 0.5, 3.5)
	it.open = lick > 0.12
	it.feet = [Vector2(-104, 0), Vector2(44, 0)]
	it.tail()
	it.leg(0)
	it.leg(1)
	it.trunk()
	it.skull()
	if it.open:
		var root := it.chest() * Vector2(2, -16)
		var tongue := PackedVector2Array()
		for k in 18:
			var u := k / 17.0
			tongue.append(root + Vector2(225 * u, 70 * u * u - 70 * sin(PI * u) + 9 * u * sin(now * 14 + u * 5)) * lick)
		canvas.draw_set_transform_matrix(home)
		for coat in [[11.5, Paint.INK], [8, Color(0.95, 0.34, 0.26)]]:
			for k in 18:
				canvas.draw_circle(tongue[k], coat[0] * (1 + 0.5 * float(k > 15)), Paint.true_(coat[1]))
			canvas.draw_polyline(tongue, Paint.true_(coat[1]), 2 * coat[0])
	it.grip = ["fist", "fist"]
	for n in 2:
		var hit := strike((beat + n) / 2, 4.5) if zeal > 0 else 0.0
		var skin := Vector2(-92 + 146 * n, -116)
		put("drum", Transform2D(0.06 * (2 * n - 1) + 0.05 * hit, Vector2(1.0, 1.0 - 0.06 * hit), 0, skin + Vector2(0, 5 * hit)))
		it.hands[n] = (skin + Vector2(-46 + 92 * n, -56)).lerp(skin + Vector2(-60 + 120 * n, -170), (1 - hit) * zeal)
		it.elbows[n] = 2 * n - 1
		var aim: Vector2 = skin + Vector2(0, -8) - it.hands[n]
		put("bone", Transform2D(lerp_angle(aim.angle(), -PI / 2 - 0.5 + n, 0.55 * (1 - hit) * zeal), Vector2(0.95, 0.95), 0, it.hands[n]))
		it.arm(n)
