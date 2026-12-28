extends RefCounted
## The helper: a microphone with eyebrows. It is drawn from its foot up, in points of its own size.

const DARK := Color(0.10, 0.09, 0.11)

var tone: Color
var up := 0.0          ## How high it is, and how fast it rises.
var _fast := 0.0
var _press := 0.0      ## Below 0 it is squashed.
var _pace := 0.0
var brow := 0.0
var gaze := Vector2.ZERO
var tap := 0.0

func _init(tone_: Color) -> void:
	tone = tone_

func hop(much: float) -> void:
	if up < 5:   # Not from the air.
		_fast = maxf(_fast, much)
		_pace += 2.0

func knock() -> void:
	tap = 1.0

func step(delta: float, eager: float, to: Vector2) -> void:
	up += _fast * delta
	_fast -= 520.0 * delta
	if up <= 0:
		if _fast < -40:
			_pace -= absf(_fast) * 0.03
		up = 0
		_fast = maxf(0, _fast)
	_pace += (-_press * 320.0 - _pace * 16.0) * delta
	_press += _pace * delta
	brow = lerpf(brow, eager, 1 - exp(-delta * 9))
	gaze = gaze.lerp(to, 1 - exp(-delta * 8))
	tap *= exp(-delta * 9)

func paint(c: CanvasItem, foot: Vector2, scale: float, blink: bool, lean: float) -> void:
	var tall := clampf(1.0 + _press, 0.7, 1.3)
	var near := 1.0 + 0.16 * tap   # It comes up to the glass to knock.
	var stand := Transform2D(lean, Vector2(scale * near / sqrt(tall), scale * near * tall), 0, foot - Vector2(0, up * scale))
	# The cable is its foot, and stays on the ground.
	var cable := PackedVector2Array()
	for k in 15:
		var u := k / 14.0
		cable.append(foot + scale * Vector2(3 + 17 * u + 3 * sin(u * 5), -3 * absf(sin(u * 7.0)) - 1))
	cable.insert(0, stand * Vector2(0, -8))
	c.draw_polyline(cable, DARK, 3.0 * scale)
	c.draw_set_transform_matrix(stand)
	c.draw_colored_polygon(PackedVector2Array([Vector2(-5, -7), Vector2(5, -7), Vector2(9, -33), Vector2(-9, -33)]), DARK)
	c.draw_colored_polygon(PackedVector2Array([Vector2(-3.4, -8.5), Vector2(3.4, -8.5), Vector2(7.2, -32), Vector2(-7.2, -32)]), Color(0.36, 0.35, 0.40))
	c.draw_colored_polygon(PackedVector2Array([Vector2(-2.6, -9), Vector2(-1.0, -9), Vector2(-3, -32), Vector2(-6, -32)]), Color(0.66, 0.65, 0.71))
	c.draw_rect(Rect2(1, -27, 3, 7), DARK)
	c.draw_rect(Rect2(1.6, -26 if brow < 0.5 else -23.6, 1.8, 2.8), tone.lightened(0.35))
	c.draw_rect(Rect2(-11, -38, 22, 6), DARK)
	c.draw_rect(Rect2(-10, -37, 20, 4), tone)
	var head := Vector2(0, -50)
	c.draw_circle(head, 15.5, DARK)
	c.draw_circle(head, 14, Color(0.70, 0.70, 0.74))
	c.draw_circle(head + Vector2(-2.5, -3), 9.5, Color(0.86, 0.86, 0.89))
	for k in range(-2, 3):
		var off := k * 5.2
		var half := sqrt(maxf(0, 13.6 * 13.6 - off * off))
		for side in [-1, 1]:
			var way := Vector2(side, 1).normalized()
			var mid: Vector2 = head + way.orthogonal() * off
			c.draw_line(mid - way * half, mid + way * half, Color(0.48, 0.47, 0.53), 1.0)
	for side in [-1, 1]:
		var eye := head + Vector2(6.2 * side, -1)
		c.draw_circle(eye, 5.8, DARK)
		c.draw_circle(eye, 4.6, Color.WHITE if not blink else Color(0.70, 0.70, 0.74))
		if blink:
			c.draw_rect(Rect2(eye - Vector2(4, 0), Vector2(8, 1.4)), DARK)
		else:
			c.draw_circle(eye + gaze.limit_length(1) * 2.1, 2.4, DARK)
		var lift := -9.0 - 4.5 * brow
		c.draw_line(eye + Vector2(-5 * side, lift - 1.5 * brow), eye + Vector2(4.5 * side, lift + 1.5 - 1.5 * brow), DARK, 2.6)
	c.draw_set_transform_matrix(Transform2D.IDENTITY)
	if tap > 0.15:   # Where it knocks on the glass.
		var spot := foot + scale * Vector2(-22, -56)
		for k in 5:
			var way := Vector2.from_angle(PI + (k - 2) * 0.55)
			c.draw_line(spot + way * scale * 3, spot + way * scale * (3 + 8 * tap), DARK, maxf(1, 1.6 * scale))
