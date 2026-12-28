extends RefCounted
## The paper figures. Each is laid down as a few cut-outs, and moves the way a hand under the stage would move it.

const TINT := Color.WHITE
# Where a figure's feet are in its own picture, which way it looks there, and where its hand is.
const FIGURES := {
	red = {feet = Vector2(279, 672), looks = 1, hand = Vector2(472, 400)},
	green = {feet = Vector2(242, 632), looks = 1, hand = Vector2(416, 392)},
	coyote = {feet = Vector2(229, 492), looks = 1, hand = Vector2(402, 199)},
	blue = {feet = Vector2(300, 742), looks = -1},
	pikeman = {feet = Vector2(266, 668), looks = 1, hand = Vector2(292, 205), tail = Vector2(190, 420)},
	musketeer = {feet = Vector2(210, 660), looks = 1, tail = Vector2(110, 430)},
}
const NECK := Vector2(303, 164)
# The pike drill, one posture for each beat: ground, port, charge, port. The turn of the arm, the turn of the
# pike, and how far down the pike the hand holds it.
const DRILL := [[0.30, 0.0, 199.0], [-0.12, -0.60, 330.0], [0.10, 1.22, 350.0], [-0.12, -0.60, 330.0]]
# The hoops of the crown, from the outside in: how small each is when shut, and how far it turns on a beat.
const HOOPS := [["ring_far", 0.40, TAU / 20], ["ring_mid", 0.46, -TAU / 18], ["ring_red", 0.52, TAU / 16], ["ring_near", 0.66, -TAU / 14]]
static var _cards := {}
static var _joints := {}

## A picture from the theme's folder, straight from the file.
static func card(name: String) -> Texture2D:
	if not _cards.has(name):
		var picture := Image.load_from_file(ProjectSettings.globalize_path("res://themes/conquest/art/%s.webp" % name))
		picture.generate_mipmaps()
		_cards[name] = ImageTexture.create_from_image(picture)
	return _cards[name]

## What cards.json knows of a card: how many dots it holds for each unit of its measure (`dense`), and for a
## piece of a figure where its joint is, on the card (`pin`) and in the figure (`at`).
static func joint(name: String) -> Dictionary:
	if _joints.is_empty():
		_joints = JSON.parse_string(FileAccess.get_file_as_string("res://themes/conquest/art/cards.json"))
		for it in _joints.values():
			for key in ["at", "pin"]:
				if it.has(key):
					it[key] = Vector2(it[key][0], it[key][1])
	return _joints.get(name, {dense = 1.0})

## Lay a card with its `pin` on the point `at`, turned and scaled about that pin.
static func lay(canvas: CanvasItem, m: Transform2D, name: String, at: Vector2, pin: Vector2, tone := TINT, turn := 0.0, by := Vector2.ONE) -> void:
	var dense: float = joint(name).dense
	canvas.draw_set_transform_matrix(m * Transform2D(turn, by / dense, 0, at))
	canvas.draw_texture(card(name), -pin * dense, tone)

static func middle(name: String) -> Vector2:
	return card(name).get_size() / 2 / joint(name).dense

## From one pose to the next on each beat: wait, snap past it, settle. Swings between -1 and 1.
static func swing(beat: float) -> float:
	var n := floori(beat)
	var t := clampf((beat - n) / 0.4, 0, 1) - 1
	var go := 1 + 2.7 * t * t * t + 1.7 * t * t
	return lerpf(-1.0, 1.0, go) * (1 if n % 2 == 0 else -1)

## Counts the beats, but moves on in jerks, like the hand of a clock.
static func clockwork(beat: float) -> float:
	return floorf(beat) + (1 + swing(beat) * (1 if floori(beat) % 2 == 0 else -1)) / 2

static func hop(beat: float) -> float:
	return sin(PI * clampf(fposmod(beat, 1.0) / 0.5, 0, 1))

## A blow on every other beat, dying away.
static func blow(beat: float) -> float:
	return exp(-fposmod(beat, 2.0) * 3.2)

## A throat fills over two beats and lets go just before the third.
static func breath(beat: float) -> float:
	var t := fposmod(beat, 2.0) / 2
	return sin(PI / 2 * minf(1, t / 0.7)) * (1 - smoothstep(0.84, 1.0, t))

## A foot, or whatever is lifted to come down on the beat: slowly up, quickly down.
static func stamp(beat: float, every := 1.0) -> float:
	return sin(PI * pow(clampf((fposmod(beat, every) - every + 0.65) / 0.65, 0, 1), 2.2))

## How far over somebody lies, so many seconds after the blow: down like paper, a bounce, and up again.
static func fall(age: float) -> float:
	var down := minf(1, pow(maxf(0, age) / 0.26, 2)) - 0.12 * sin(PI * clampf((age - 0.26) / 0.22, 0, 1))
	var up := clampf((age - 0.85) / 0.35, 0, 1) - 1
	return down * (1 - (1 + 2.7 * up * up * up + 1.7 * up * up))

## A warrior or a soldier with his feet at the origin of `m`. `life` is how much he has to do, 0 to 1. He stamps,
## first one foot, then the other, and what he carries comes down with it. `leap` throws him in the air.
static func figure(canvas: CanvasItem, m: Transform2D, kind: String, faces: int, beat: float, life: float, leap: float, tone: Color) -> void:
	var it: Dictionary = FIGURES[kind]
	var ahead: int = it.looks
	var lift := stamp(beat) * life
	var hit := exp(-fposmod(beat, 1.0) * 7) * life
	m = m * Transform2D(0, Vector2(faces * ahead, 1), 0, Vector2.ZERO) * Transform2D(0.028 * swing(beat) * life, Vector2(1, 1 - 0.03 * hit), 0, Vector2(0, -70 * leap))
	var put := func(part: String, turn := 0.0, off := Vector2.ZERO, by := Vector2.ONE) -> void:
		var name := kind + part
		lay(canvas, m, name, joint(name).at - it.feet + off, joint(name).pin, tone, turn, by)
	if it.has("tail"):
		lash(canvas, m, it.tail - it.feet, beat, life, tone)
	for n in 2:
		var up := stamp(beat + n, 2.0) * life
		put.call(["_leg_a", "_leg_b"][n], ahead * (0.45 * leap * (1 - 2 * n) - 0.34 * up), Vector2(ahead * 10, -30) * up)
	if kind + "_plume" in ["red_plume", "green_plume"]:
		put.call("_plume", 0.11 * swing(beat - 0.10) * life - 0.25 * leap, Vector2.ZERO, Vector2.ONE * (1 + 0.08 * hit))
	put.call("_body")
	put.call("_head", ahead * (0.09 * hit - 0.10 * lift - 0.22 * leap))
	var arm := ahead * (-0.20 * lift - 0.70 * leap)
	if kind == "pikeman":
		arm = pike(canvas, m, it, beat, life, leap, tone)
	elif kind == "blue":  # The club goes up over two beats and comes down on the third.
		arm = -0.12 * life - 0.85 * life * smoothstep(0.0, 1.0, minf(fposmod(beat, 4.0) / 1.5, (4 - fposmod(beat, 4.0)) / 0.3)) - 0.8 * leap
	elif kind == "musketeer":
		arm = 0.30 * swing(beat) * life - 0.9 * leap
	else:
		var hand := _hand(it, kind, arm)
		var stand: float = (it.feet.y - it.hand.y) / 0.68
		lay(canvas, m, "staff", hand, Vector2(74, 684 - stand), tone, 0.05 * lift + 0.25 * leap, Vector2.ONE * 0.68)
	put.call("_arm", arm)
	if kind in ["red", "green", "coyote", "blue"]:
		# A blow on every other beat. A round shield turns over once in a bar, a fringed one swings.
		var strike := blow(beat) * life
		var over := smoothstep(0.0, 0.7, fposmod(beat, 4.0) - 3) if life > 0.3 and kind != "blue" else 0.0
		var wide := cos(TAU * over)
		put.call("_shield", ahead * (0.14 * strike + 0.5 * leap), Vector2(ahead * 26, -8) * strike, Vector2(wide if absf(wide) > 0.08 else 0.08, 1) * (1 + 0.12 * strike))

static func _hand(it: Dictionary, kind: String, arm: float) -> Vector2:
	var at: Vector2 = joint(kind + "_arm").at
	return at + (it.hand - at).rotated(arm) - it.feet

## The pike snaps from posture to posture. Who has nothing to do keeps it grounded. Gives back the turn of the arm.
static func pike(canvas: CanvasItem, m: Transform2D, it: Dictionary, beat: float, life: float, leap: float, tone: Color) -> float:
	var t := clampf(fposmod(beat, 1.0) / 0.38, 0, 1) - 1
	var go := 1 + 2.7 * t * t * t + 1.7 * t * t
	var now := []
	for k in 3:
		var pose := lerpf(DRILL[posmod(floori(beat) - 1, 4)][k], DRILL[posmod(floori(beat), 4)][k], go)
		now.append(lerpf(DRILL[0][k], pose, clampf(life * 2 - 0.4, 0, 1)))
	var arm: float = now[0] - 0.5 * leap
	lay(canvas, m, "pike", _hand(it, "pikeman", arm), Vector2(61, now[2]), tone, now[1] + 0.3 * leap)
	return arm

## A tail is one strip of scales, bent into a wave that runs down it like the crack of a whip.
static func lash(canvas: CanvasItem, m: Transform2D, root: Vector2, beat: float, life: float, tone: Color) -> void:
	const BITS := 12
	var points := PackedVector2Array()
	var spots := PackedVector2Array()
	var bits := PackedInt32Array()
	var turn := PI - 0.35
	for k in BITS + 1:
		var part := k / float(BITS)
		var side := Vector2.from_angle(turn).orthogonal() * lerpf(30, 5, part)
		points.append_array([root - side, root + side])
		spots.append_array([Vector2(part, 0), Vector2(part, 1)])
		if k < BITS:
			bits.append_array([2 * k, 2 * k + 1, 2 * k + 2, 2 * k + 1, 2 * k + 3, 2 * k + 2])
		turn += (-0.30 + 0.20 * sin(part * 5.0) + 0.24 * part * swing(beat - 0.30 * part) * (0.25 + life))
		root += Vector2.from_angle(turn) * 440 / BITS
	canvas.draw_set_transform_matrix(m)
	RenderingServer.canvas_item_add_triangle_array(canvas.get_canvas_item(), bits, points, PackedColorArray([tone]), spots, PackedInt32Array(), PackedFloat32Array(), card("lash").get_rid())

## A stone face in its crown, at the origin. The crown is four hoops of featherwork, and each quarter of
## `open_` throws one more of them out from behind the face. The jaw drops as far as the voice is loud,
## and the eyes go where `gaze` points.
static func mask(canvas: CanvasItem, m: Transform2D, stone: String, beat: float, heat: float, open_: float, voice: float, gaze: Vector2, tone: Color) -> void:
	var awake := (heat > 0.2 or voice > 0.15) and fposmod(beat, 23.0) > 0.3
	for n in HOOPS.size():
		var out := clampf(open_ * 4 - (HOOPS.size() - 1 - n), 0, 1) - 1
		if out > -1:
			var size := lerpf(HOOPS[n][1], 1.0, 1 + out * out * (2.7 * out + 1.7)) * (1 + 0.03 * blow(beat + n % 2) * heat)
			lay(canvas, m, HOOPS[n][0], Vector2.ZERO, middle(HOOPS[n][0]), tone, HOOPS[n][2] * clockwork(beat), Vector2.ONE * size)
	m = m * Transform2D(0.025 * swing(beat) * heat, Vector2.ONE * (1 + 0.05 * voice), 0, Vector2(0, 8 * (1 - hop(beat)) * heat))
	for s in [-1, 1]:
		lay(canvas, m, "spool", Vector2(s * 172, 34), Vector2(81, 81), tone, 0.3 * swing(beat) * heat, Vector2.ONE * 0.82)
	var from := Vector2(198, 236)
	var drop := 50 * voice - (0 if awake else 12)
	lay(canvas, m, stone + "_jaw", Vector2(31 + 28, 304 + drop / 2) - from, Vector2.ZERO, tone.darkened(0.78), 0, Vector2(0.83, 1))
	lay(canvas, m, stone + "_maw", Vector2(86, 275 + 14 * voice) - from, Vector2.ZERO, tone)
	lay(canvas, m, stone + "_jaw", Vector2(31, 304 + drop) - from, Vector2.ZERO, tone)
	var lift := Vector2(0, -6 * voice)
	lay(canvas, m, stone + ("_face" if awake else "_asleep"), Vector2(4, -7) + lift - from, Vector2.ZERO, tone)
	if awake:
		for s in [-1, 1]:
			lay(canvas, m, "iris", Vector2(s * 73, -32) + lift + gaze * Vector2(15, 4), middle("iris"), tone, 0, Vector2.ONE * (0.50 + 0.05 * voice))

## The frilled captain, his neck at the origin. His body goes behind the ship and his head in front.
static func captain_body(canvas: CanvasItem, m: Transform2D, faces: float, beat: float, heat: float, tone: Color) -> void:
	lay(canvas, m * Transform2D(0.02 * swing(beat) * heat, Vector2(faces, 1), 0, Vector2.ZERO), "captain_body", Vector2.ZERO, NECK + Vector2(29, -241), tone)

static func captain_head(canvas: CanvasItem, m: Transform2D, faces: float, beat: float, heat: float, open_: float, voice: float, tone: Color) -> void:
	m = m * Transform2D(0, Vector2(faces, 1), 0, Vector2(5 * swing(beat) * heat, 26 * (1 - heat) - 9 * hop(beat) * heat))
	var spread := Vector2(lerpf(0.40, 1.0, open_), lerpf(0.74, 1.0, open_)) * (1 + 0.05 * blow(beat) * heat)
	lay(canvas, m, "captain_frill", Vector2.ZERO, NECK + Vector2(19, 8), tone, 0.02 * swing(beat) * heat, spread)
	var nod := 0.16 * (1 - heat)
	var hinge := NECK - Vector2(0, 12)
	var big := Vector2.ONE * 1.35
	lay(canvas, m, "captain_jaw", Vector2.ZERO, hinge - Vector2(262, 98), tone, nod + 0.16 * voice, big)
	lay(canvas, m, "captain_head", Vector2.ZERO, hinge - Vector2(73, -119), tone, nod + lerpf(0.28, -0.12, voice), big)

## A toad blows up its throat as far as `puff` goes. `high` is how far off the ground it is.
static func toad(canvas: CanvasItem, m: Transform2D, faces: float, puff: float, high: float, tone: Color) -> void:
	m = m * Transform2D(0, Vector2(faces * (1 + 0.10 * puff - 0.10 * high), 1 - 0.06 * puff + 0.14 * high), 0, Vector2(0, -190 * high))
	lay(canvas, m, "toad", Vector2.ZERO, Vector2(254, 291), tone)
	lay(canvas, m, "sac", Vector2(-26, -72), joint("sac").pin, tone, 0.06 * puff, Vector2(1.25, 0.95) * lerpf(0.25, 1.45, puff))
