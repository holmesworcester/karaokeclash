extends RefCounted
## Men and boys of the neighborhood. Each walks by, notices, drifts in and takes a place in a ring round
## the blender. From there he only looks up at it, swaying, and more keep coming.

const Appliance := preload("res://themes/yard/appliance.gd")
const Zap := preload("res://themes/yard/zap.gd")
const INK := Color(0.23, 0.08, 0.20)
const WORDS := 3.0      ## Words a singer lands to call one more to their window.
const IDLE := 5.0       ## Bars for one to happen by with nobody singing. So it starts with the blender alone.
const APART := 0.35     ## Bars at least between two setting out, so that they come as a stream and not a lump.
const COMING := 3.0     ## Bars from the edge of the window, past it, and back to a place in the ring.
const MOST := 40
const RINGS := [[10, 150.0, 40.0], [13, 235.0, 66.0], [17, 330.0, 94.0]]
const TAKES := 3        ## Every third one walks past and does a double take.
const BOLD := [1, 5, 10, 16]     ## These march right up to it,
const CLOSE := [Vector2(-116, 14), Vector2(120, 12), Vector2(-74, 30), Vector2(82, 30)]   ## to here.
const SKINS := [Color(0.96, 0.76, 0.60), Color(0.80, 0.55, 0.38), Color(0.55, 0.36, 0.26), Color(0.91, 0.67, 0.50), Color(0.68, 0.45, 0.30)]
## Who they are: how tall, shirt, trousers, hair, what is on the head, what they carry.
const WHO := [
	{tall = 1.0, shirt = Color(0.92, 0.92, 0.95), pants = Color(0.25, 0.28, 0.42), hair = Color(0.25, 0.16, 0.10), hat = "", has = "case"},
	{tall = 0.62, shirt = Color(1.0, 0.45, 0.30), pants = Color(0.22, 0.45, 0.80), hair = Color(0.55, 0.32, 0.14), hat = "propeller", has = ""},
	{tall = 0.95, shirt = Color(0.35, 0.68, 0.90), pants = Color(0.60, 0.50, 0.38), hair = Color(0.72, 0.72, 0.75), hat = "bald", has = "cane"},
	{tall = 1.08, shirt = Color(1.0, 0.80, 0.20), pants = Color(0.30, 0.34, 0.40), hair = Color(0.10, 0.08, 0.08), hat = "hard", has = ""},
	{tall = 0.78, shirt = Color(0.55, 0.35, 0.75), pants = Color(0.20, 0.20, 0.24), hair = Color(0.08, 0.06, 0.06), hat = "cap", has = "board"},
	{tall = 1.02, shirt = Color(0.62, 0.78, 0.95), pants = Color(0.28, 0.38, 0.62), hair = Color(0.30, 0.20, 0.12), hat = "mail", has = "bag"},
	{tall = 0.52, shirt = Color(0.40, 0.80, 0.50), pants = Color(0.70, 0.30, 0.30), hair = Color(0.95, 0.75, 0.30), hat = "cap", has = ""},
	{tall = 1.0, shirt = Color(0.85, 0.30, 0.38), pants = Color(0.75, 0.68, 0.55), hair = Color(0.45, 0.45, 0.48), hat = "", has = "mug"}]

var out := [[], [], [], []]        ## The bar at which each one in each window set out.
var called := [0.0, 0.0, 0.0, 0.0]  ## How many each window has called for.
var last := -1.0

func new_song() -> void:
	out = [[], [], [], []]
	called = [0.0, 0.0, 0.0, 0.0]
	last = -1.0

## A word landed: the singer draws them.
func word(lane: int) -> void:
	called[lane] = minf(MOST, called[lane] + 1.0 / WORDS)

func gather(stage) -> void:
	if stage.bar < last - 0.5:   # Back to an earlier part: the yard empties.
		new_song()
	var passed: float = 0.0 if last < 0.0 else maxf(0.0, stage.bar - last)
	last = stage.bar
	for i in 4:
		called[i] = minf(MOST, called[i] + passed / IDLE)
		if out[i].size() < int(called[i] + 0.001) and (out[i].is_empty() or stage.bar - out[i].back() >= APART):
			out[i].append(stage.bar)

## Which way in: -1 from the left, 1 from the right. The street runs off the sides of the screen, so
## nobody walks in over the line between two windows.
static func entry(rect: Rect2, width: float, liked: float) -> float:
	var left := rect.position.x < 1.0
	var right := rect.end.x > width - 1.0
	return liked if left == right else (-1.0 if left else 1.0)

## Where the k-th to arrive will stand: an angle and a ring. Nearest ring first, and never square in front.
func _place(k: int) -> Array:
	var left := k
	for ring in RINGS:
		if left < ring[0]:
			var a: float = TAU * fposmod(left * 0.618 + 0.04, 1.0)
			if absf(angle_difference(a, PI / 2)) < 0.55:
				a += 1.1 if cos(a) >= 0 else -1.1
			return [a, ring[1], ring[2]]
		left -= ring[0]
	return []

func paint(canvas: CanvasItem, stage, rect: Rect2, u: float, lane: int, in_front: bool, most: int) -> void:
	var middle := Appliance.spot(rect, u)
	var drawn := []
	for k in mini(most, out[lane].size()):
		var place := _place(k)
		var age: float = stage.bar - out[lane][k]
		if age <= 0.0:
			continue
		var f := minf(1.0, age / COMING)
		var bold := BOLD.find(k)
		var goal: Vector2 = middle + (CLOSE[bold] if bold >= 0 else Vector2(cos(place[0]) * place[1], sin(place[0]) * place[2])) * u
		goal.x = clampf(goal.x, rect.position.x + 26 * u, rect.end.x - 26 * u)
		var side := -1.0 if goal.x < middle.x else 1.0
		if k % TAKES == 0:
			side = -1.0   # The long walk, so that there is room to go past.
		side = entry(rect, stage.size.x, side)
		var toward := signf(middle.x - goal.x)
		var start := Vector2(rect.position.x - 40 * u if side < 0 else rect.end.x + 40 * u, rect.end.y - 8 * u)
		var act := {at = goal, face = toward, walking = false, there = f >= 1.0, sees = true, bang = 0.0, hop = 0.0}
		if bold >= 0:   # No hesitation at all.
			var by := Vector2(goal.x - toward * 90 * u, start.y)
			if f < 0.55:
				act.at = start.lerp(by, f / 0.55)
				act.face = -side
			else:
				act.at = by.lerp(goal, minf(1.0, (f - 0.55) / 0.3))
			act.walking = f < 0.85
			act.there = f >= 0.85
		elif k % TAKES == 0:   # Walks on by. Looks. Walks on. LOOKS.
			var past := Vector2(clampf(middle.x - side * (110 + 12 * (k % 4)) * u, rect.position.x + 30 * u, rect.end.x - 30 * u), start.y)
			if f < 0.52:
				act.at = start.lerp(past, f / 0.52)
				act.face = -side
				act.walking = true
				act.sees = f > 0.34 and f < 0.40
				if act.sees:
					act.face = signf(middle.x - act.at.x)
			elif f < 0.68:
				act.at = past
				act.face = side
				act.bang = 1.0
				act.hop = sin(PI * minf(1.0, (f - 0.52) / 0.07))
			else:
				act.at = past.lerp(goal, smoothstep(0.68, 1.0, f))
				act.walking = f < 1.0
		else:   # Means to pass, gets a little way beyond, and is had.
			var past := Vector2(middle.x - side * (40 + 18 * (k % 5)) * u, start.y)
			if f < 0.5:
				act.at = start.lerp(past, f / 0.5)
				act.face = -side
				act.walking = true
				act.sees = false
			elif f < 0.64:
				act.at = past
				act.bang = 1.0
				act.face = signf(middle.x - past.x)
			else:
				act.at = past.lerp(goal, smoothstep(0.64, 1.0, f))
				act.walking = f < 1.0
		drawn.append([act.at, k, act])
	drawn.sort_custom(func(a, b): return a[0].y < b[0].y)
	for it in drawn:
		var at: Vector2 = it[0]
		if (at.y > middle.y + 4 * u) != in_front:
			continue
		if at.x > rect.position.x and at.x < rect.end.x:
			_man(canvas, stage, at, u * (0.90 + 0.22 * clampf((at.y - middle.y) / (90 * u), -1.0, 1.0)), it[1] + lane * 3, it[2], middle)

func _limb(canvas: CanvasItem, a: Vector2, b: Vector2, wide: float, color: Color) -> void:
	for pass_ in [[wide + minf(wide * 0.45, 6.0 * wide / (wide + 8.0)), INK], [wide, color]]:
		canvas.draw_line(a, b, pass_[1], pass_[0], true)
		canvas.draw_circle(a, pass_[0] / 2, pass_[1])
		canvas.draw_circle(b, pass_[0] / 2, pass_[1])

func _dot(canvas: CanvasItem, at: Vector2, r: float, color: Color) -> void:
	canvas.draw_circle(at, r * 1.16, INK)
	canvas.draw_circle(at, r, color)

## Seen right through: all black, flung out stiff, and every bone showing.
func _skeleton(canvas: CanvasItem, foot: Vector2, s: float, clock: float, k: int, who: Dictionary) -> void:
	var glow := Color(1.0, 0.93, 0.35)
	var dark := Color(0.07, 0.03, 0.12)
	var bone := Color(0.98, 0.98, 0.92)
	var jit := Vector2(sin(clock * 47 + k * 3), cos(clock * 39 + k)) * 2.5 * s
	var hip := foot + Vector2(0, -46 * s) + jit
	var chest := hip + Vector2(0, -34 * s)
	var head := chest + Vector2(0, -34 * s)
	var limbs := []
	for side in [-1, 1]:
		var shoulder := chest + Vector2(side * 14, -10) * s
		var elbow := shoulder + Vector2(side * 24, 6) * s
		limbs.append([shoulder, elbow, elbow + Vector2(side * 12, -24) * s])
		limbs.append([hip + Vector2(side * 8, 0) * s, hip + Vector2(side * 24, 20) * s, foot + Vector2(side * 30, -4) * s])
	for pass_ in [[8.0, glow], [0.0, dark]]:
		for limb in limbs:
			canvas.draw_polyline(PackedVector2Array(limb), pass_[1], (17 + pass_[0]) * s, true)
			canvas.draw_circle(limb[2], (9 + pass_[0] / 2) * s, pass_[1])
		canvas.draw_line(chest + Vector2(0, -6) * s, hip, pass_[1], (38 + pass_[0]) * s, true)
		canvas.draw_circle(head, (24 + pass_[0] / 2) * s, pass_[1])
		for n in 7:   # Hair on end.
			var a := PI * (1.12 + 0.127 * n)
			canvas.draw_line(head + Vector2.from_angle(a) * 20 * s, head + Vector2.from_angle(a) * (34 + 5 * (n % 2) + pass_[0] / 2) * s, pass_[1], (5 + pass_[0] / 2) * s, true)
	for limb in limbs:
		for n in 2:
			var a: Vector2 = limb[n]
			var b: Vector2 = limb[n + 1]
			var in_ := (b - a).normalized() * 3.5 * s
			canvas.draw_line(a + in_, b - in_, bone, 5 * s, true)
			for end in [a + in_, b - in_]:
				canvas.draw_circle(end, 4 * s, bone)
		for toe in [-1, 0, 1]:
			canvas.draw_line(limb[2], limb[2] + (limb[2] - limb[1]).normalized().rotated(toe * 0.5) * 8 * s, bone, 2.5 * s, true)
	canvas.draw_line(chest + Vector2(0, -16) * s, hip, bone, 5 * s, true)
	for n in 4:
		var y := chest + Vector2(0, -11 + 8 * n) * s
		canvas.draw_polyline(PackedVector2Array([y + Vector2(-15 + n, 5) * s, y + Vector2(-8, 0) * s, y, y + Vector2(8, 0) * s, y + Vector2(15 - n, 5) * s]), bone, 3.5 * s, true)
	canvas.draw_colored_polygon(PackedVector2Array([hip + Vector2(-13, -5) * s, hip + Vector2(13, -5) * s, hip + Vector2(5, 8) * s, hip + Vector2(-5, 8) * s]), bone)
	# The skull, with the one thing that still says who he was.
	canvas.draw_circle(head + Vector2(0, -3) * s, 17 * s, bone)
	canvas.draw_rect(Rect2(head + Vector2(-10, 6) * s, Vector2(20, 13) * s), bone)
	for eye in [-1, 1]:
		canvas.draw_circle(head + Vector2(eye * 7, -3) * s, 6.5 * s, dark)
		canvas.draw_circle(head + Vector2(eye * 7, -3) * s, 2 * s, bone)
	canvas.draw_colored_polygon(PackedVector2Array([head + Vector2(0, 3) * s, head + Vector2(-3, 9) * s, head + Vector2(3, 9) * s]), dark)
	canvas.draw_line(head + Vector2(-10, 13) * s, head + Vector2(10, 13) * s, dark, 2 * s)
	for tooth in [-6, -2, 2, 6]:
		canvas.draw_line(head + Vector2(tooth, 9) * s, head + Vector2(tooth, 18) * s, dark, 1.5 * s)
	if who.hat != "" and who.hat != "bald":
		var hat := head + Vector2(10, -38) * s   # Blown clean off.
		canvas.draw_set_transform(hat, 0.5)
		canvas.draw_arc(Vector2.ZERO, 10 * s, PI, TAU, 12, who.shirt, 10 * s, true)
		canvas.draw_line(Vector2(-18, 2) * s, Vector2(18, 2) * s, who.shirt, 5 * s, true)
		canvas.draw_set_transform(Vector2.ZERO)

func _man(canvas: CanvasItem, stage, foot: Vector2, u: float, k: int, act: Dictionary, middle: Vector2) -> void:
	var who: Dictionary = WHO[posmod(k * 3 + 1, WHO.size())]
	var skin: Color = SKINS[posmod(k * 2 + 1, SKINS.size())]
	var s: float = u * who.tall
	var there: bool = act.there
	var walking: bool = act.walking
	var stride: float = stage.beat * PI * 0.8 + k
	# Once there: a slow sway, all together. That is what makes it a congregation.
	var sway: float = sin(stage.beat * PI * 0.5) * 6 * s if there else 0.0
	var bob := absf(sin(stride)) * 5 * s if walking else 0.0
	# Front row we see from behind.
	var behind := there and foot.y > middle.y + 4 * u
	var turned: float = clampf((middle.x - foot.x) / (220 * u), -1.0, 1.0) if there else act.face
	if Zap.bones(stage.clock):
		_skeleton(canvas, foot, s, stage.clock, k, who)
		return
	foot.y -= act.hop * 26 * s
	var hip := foot + Vector2(sway * 0.4, -38 * s - bob)
	var chest := hip + Vector2(sway, -34 * s)
	var head := chest + Vector2(sway * 0.4 + turned * 5 * s, -28 * s - (4 * s if there else 0.0))
	canvas.draw_set_transform(foot, 0, Vector2(1, 0.25))
	canvas.draw_circle(Vector2.ZERO, 26 * s, Color(0.1, 0.05, 0.1, 0.3))
	canvas.draw_set_transform(Vector2.ZERO)
	for leg in [-1, 1]:
		var step_: float = sin(stride) * leg * 17 * s if walking else 0.0
		_limb(canvas, hip + Vector2(leg * 9 * s, 0), foot + Vector2(leg * 11 * s + step_, -4 * s - maxf(0.0, cos(stride) * leg) * 7 * s * float(walking)), 12 * s, who.pants)
	if who.has == "board":
		_limb(canvas, chest + Vector2(-24, -6) * s, hip + Vector2(-30, 16) * s, 11 * s, Color(0.30, 0.75, 0.85))
	# Arms swing on the way and then hang. All he does is watch.
	for arm in [-1, 1]:
		var shoulder := chest + Vector2(arm * 19 * s, -10 * s)
		var hand := shoulder + Vector2(arm * 7 * s + (sin(stride) * -arm * 13 * s if walking else 0.0), 33 * s)
		_limb(canvas, shoulder, hand, 9 * s, who.shirt)
		_dot(canvas, hand, 5.5 * s, skin)
		if arm == 1:
			match who.has:
				"cane":
					canvas.draw_line(hand, Vector2(hand.x + 7 * s, foot.y), Color(0.45, 0.28, 0.18), 5 * s, true)
				"case":
					canvas.draw_rect(Rect2(hand - Vector2(13, 0) * s, Vector2(28, 20) * s), Color(0.45, 0.26, 0.16))
				"mug":
					canvas.draw_rect(Rect2(hand - Vector2(5, 9) * s, Vector2(13, 15) * s), Color.WHITE)
	_limb(canvas, chest + Vector2(0, -3) * s, hip + Vector2(0, -5) * s, 30 * s, who.shirt)
	if who.has == "bag":
		canvas.draw_rect(Rect2(chest + Vector2(4, 4) * s, Vector2(24, 22) * s), Color(0.60, 0.42, 0.25))
		canvas.draw_line(chest + Vector2(-16, -14) * s, chest + Vector2(16, 6) * s, Color(0.45, 0.30, 0.18), 5 * s)
	_dot(canvas, head, 21 * s, skin)
	if behind:
		for ear in [-1, 1]:
			_dot(canvas, head + Vector2(ear * 21, 2) * s, 6 * s, skin)
		if who.hat != "bald":
			canvas.draw_circle(head + Vector2(0, -5) * s, 18 * s, who.hair)
	else:
		if who.hat != "bald":
			canvas.draw_arc(head, 17 * s, PI * 1.08, PI * 1.92, 14, who.hair, 11 * s, true)
		else:
			for ear in [-1, 1]:
				canvas.draw_circle(head + Vector2(ear * 18, -2) * s, 7 * s, who.hair)
		# Eyes like saucers, chin up, mouth open.
		var look_ := Vector2(turned * 7, -4 if there else 0) * s
		var awed: bool = act.sees
		for eye in [-1, 1]:
			var at := head + Vector2(eye * 8, -3) * s + look_
			_dot(canvas, at, (6.0 if awed else 4.0) * s, Color.WHITE)
			canvas.draw_circle(at + Vector2(turned * 2, -2 if there else 0) * s, 2.8 * s, INK)
		canvas.draw_set_transform(head + Vector2(0, 10) * s + look_, 0, Vector2(1, 1.3 if awed else 0.45))
		canvas.draw_circle(Vector2.ZERO, 4.5 * s, Color(0.40, 0.10, 0.16))
		canvas.draw_set_transform(Vector2.ZERO)
	match who.hat:
		"cap":
			canvas.draw_arc(head + Vector2(0, -6) * s, 15 * s, PI, TAU, 14, who.shirt.darkened(0.35), 13 * s, true)
			canvas.draw_line(head + Vector2(turned * 8, -12) * s, head + Vector2(turned * 32, -10) * s, who.shirt.darkened(0.35), 7 * s, true)
		"mail":
			canvas.draw_rect(Rect2(head + Vector2(-19, -28) * s, Vector2(38, 15) * s), Color(0.22, 0.34, 0.62))
			canvas.draw_line(head + Vector2(-23, -13) * s, head + Vector2(23, -13) * s, INK, 5 * s, true)
		"hard":
			canvas.draw_arc(head + Vector2(0, -8) * s, 14 * s, PI, TAU, 16, Color(1.0, 0.62, 0.1), 16 * s, true)
			canvas.draw_line(head + Vector2(-27, -9) * s, head + Vector2(27, -9) * s, Color(1.0, 0.62, 0.1), 6 * s, true)
		"propeller":
			canvas.draw_arc(head + Vector2(0, -8) * s, 13 * s, PI, TAU, 14, Color(0.95, 0.25, 0.30), 13 * s, true)
			var spin := cos(stage.clock * (22.0 if there else 8.0))
			canvas.draw_line(head + Vector2(-20 * spin, -31) * s, head + Vector2(20 * spin, -31) * s, Color(1.0, 0.85, 0.2), 7 * s, true)
			canvas.draw_line(head + Vector2(0, -20) * s, head + Vector2(0, -31) * s, INK, 3 * s)
	var cooled := Zap.ago(stage.clock) - Zap.LASTS
	if cooled > 0.0 and cooled < Zap.SMOKE:   # Still smoking.
		var gone := cooled / Zap.SMOKE
		for n in 3:
			canvas.draw_circle(head + Vector2(sin(cooled * 5 + n * 2 + k) * 8, -24 - 18 * n - 30 * gone) * s, (7 + 2 * n + 6 * gone) * s, Color(0.75, 0.72, 0.76, 0.75 * (1.0 - gone)))
	if act.bang > 0.0:   # Hang on.
		var at := head + Vector2(0, -52) * s
		canvas.draw_line(at + Vector2(0, -14) * s, at + Vector2(0, 2) * s, Color.WHITE, 9 * s, true)
		canvas.draw_circle(at + Vector2(0, 14) * s, 5.5 * s, Color.WHITE)
