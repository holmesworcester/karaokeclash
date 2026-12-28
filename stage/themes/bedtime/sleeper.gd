extends RefCounted
## Somebody who should be asleep. A set of cut-out parts on joints: under the blanket, up on the bed, and
## singing into whatever was at hand.

const Lane := preload("res://core/lane.gd")
const NECK := Vector2(0, -200)
const HATS := [["cap", Vector2(-6, -126), -0.2], ["mask", Vector2(-10, -122), -0.06], ["bow", Vector2(-18, -142), -0.3], []]

var room                         ## Draws the parts.
var lane: Lane
var stage: Node
var up := 0.0                    ## 0 under the blanket, 1 on both feet.
var _rise := 0.0
var zest := 0.0                  ## How wildly it goes.
var mouth := 0.0
var hold := 0.0                  ## 1 in a long note.
var air := 0.0                   ## How high it is, in units, and
var roof := 130.0                ## how high it may go.
var _nod := 0.0
var _nodding := 0.0
var _drag := 0.0                 ## The end of the cap, dragged along.
var _swing := 0.0
var _arm := 0.4
var _word := -1
var _down_at := -99.0            ## When it last dived under the blanket.
var hide := 0.0                  ## How far the blanket is over its head.
var proud := 0.0                 ## After a good line.

func tick(delta: float) -> void:
	var want: float = [0.0, 0.16, [1.0, 1.0, 1.0, 0.72, 0.42][lane.count], 1.0][lane.state]
	if want == 0.0 and up > 0.5 and _down_at < stage.clock - 1.5:
		_down_at = stage.clock
	var pull := 150.0 if want > up else 210.0
	_rise += ((want - up) * pull - _rise * (15.0 if want > up else 24.0)) * delta
	up = clampf(up + _rise * delta, -0.05, 1.12)
	# In one jump, blanket over the head, a giggle, and then very slowly out again: fast asleep, of course.
	var down: float = stage.clock - _down_at
	hide = smoothstep(0.10, 0.28, down) * (1 - smoothstep(1.5, 2.3, down)) if want == 0.0 else 0.0
	var sings: bool = lane.state == Lane.SING
	var voice: float = lane.voice.get("voice", 0.0)
	proud = maxf(0.0, proud - delta * 0.45)
	zest = lerpf(zest, (0.35 + 0.4 * clampf(voice * 1.4, 0, 1) + 0.25 * clampf(lane.streak / 8.0, 0, 1) + 0.4 * proud) if sings else 0.0, 1 - exp(-delta * 5))
	mouth = lerpf(mouth, clampf(voice * 1.5, 0, 1) if sings or lane.count == 1 else 0.0, 1 - exp(-delta * (26.0 if voice > mouth else 13.0)))
	var word := {}
	if sings:
		for it in lane.line.words:
			if it.from <= stage.bar and stage.bar < it.to:
				word = it
	hold = lerpf(hold, 1.0 if word and word.to - word.from > 0.36 else 0.0, 1 - exp(-delta * 9))
	if word and word.id != _word:
		_nodding += 5.5
	_word = word.get("id", -1)
	_nodding += (-_nod * 260 - _nodding * 17) * delta
	_nod += _nodding * delta
	var f := fposmod(stage.beat, 1.0)
	var high := 1.35 if posmod(floori(stage.beat), 4) == 3 else 1.0
	# Where three lines are up, it jumps lower, so that its face stays under them.
	roof = lerpf(roof, clampf(446 - room.words.end.y, 52, 130) if lane.shown else 130.0, 1 - exp(-delta * 3))
	air = 4 * f * (1 - f) * minf(roof, (16 + 82 * zest) * high) * smoothstep(0.8, 1.0, up) * (1 - 0.6 * hold) if sings else 0.0
	_drag = lerpf(_drag, (f - 0.5) * 2.2 * zest, 1 - exp(-delta * 12))
	_swing = lerpf(_swing, sin(PI * stage.beat) * zest, 1 - exp(-delta * 7))
	var wave: float = [0.5, -2.35][posmod(floori(stage.beat), 2)] if sings and zest > 0.45 else 0.45
	_arm = lerpf(_arm, lerpf(wave, -2.7, hold) if up > 0.6 else 0.9, 1 - exp(-delta * 10))

## Where its feet are, and how it leans and stretches.
func _stand(feet: Vector2) -> Transform2D:
	var flat := 1.0 - smoothstep(0.1, 0.85, up)
	var f := fposmod(stage.beat, 1.0)
	var land := exp(-f * 9.0) * zest * 0.16
	var tall := 1.0 - land + 0.09 * zest * sin(PI * f) + clampf(_rise * 0.02, -0.12, 0.16)
	if lane.count == 1:
		tall -= 0.13 * sin(PI * minf(1.0, lane.into * 1.2))
	var lean := lerpf(0.075 * sin(PI * stage.beat) * zest - 0.10 * hold, -1.42, flat)
	var leap := 170 * sin(PI * flat) if _rise < 0 else 0.0
	var spot := feet + Vector2(sin(PI * stage.beat * 0.5) * 30 * zest, -air).lerp(Vector2(-96, -18), flat) - Vector2(0, leap)
	return Transform2D(lean, Vector2(2.0 - tall, tall) * 0.93, 0, spot)

func mouth_at(feet: Vector2) -> Vector2:
	return _stand(feet) * (NECK + Vector2(110, -40))

## `before` is behind the blanket, the rest in front of it.
func paint(feet: Vector2, before: bool) -> void:
	var body := _stand(feet)
	var flat := 1.0 - smoothstep(0.1, 0.85, up)
	var i := lane.index
	var glow := 0.92 * smoothstep(0.1, 0.5, room.lamp)     ## Whoever sings stands in the light.
	if not before:
		if flat > 0.02 and hide < 0.4:
			_sing_arm(body, flat, glow)
		return
	if i == 3 and flat < 0.9:
		room.put("tail", body * Transform2D(0.25 * _swing - 0.3 * _drag, Vector2(-34, -44)), glow)
	for side in [-1, 1]:
		var kick: float = 0.5 * clampf(air / 80, 0, 1) * side
		room.put("foot", body * Transform2D(kick, Vector2(side * 38 - 2, 2 - 7 * absf(kick))), glow)
	room.put("arm", body * Transform2D(_arm, Vector2(-44, -172)), glow)
	room.put("shirt", body * Transform2D(0, Vector2(1 + 0.05 * _drag, 1), 0.05 * _swing, Vector2(0, -24)), glow)
	var tilt := lerpf(_nod - 0.20 * hold - 0.06 + 0.06 * _swing, 1.10, flat)
	var head := body * Transform2D(tilt, NECK)
	room.put("jaw", head * Transform2D(0.72 * mouth, Vector2(52, -28)), glow)
	room.put("head", head, glow)
	_eyes(head, flat, glow)
	if HATS[i]:
		var hat: Array = HATS[i]
		if i == 0:
			var hang := head * Transform2D(0.95 - body.get_rotation() * 0.6 - tilt * 0.6 - 0.55 * _drag + 0.2 * _swing, Vector2(-36, -186))
			var tip := hang * Transform2D(-0.55 - 0.7 * _drag, Vector2(0, 76))
			room.put("cap_tip", tip, glow)
			room.put("cap_end", hang, glow)
		room.put(hat[0], head * Transform2D(hat[2], hat[1]), glow)
	if flat <= 0.02:
		_sing_arm(body, flat, glow)

func _sing_arm(body: Transform2D, flat: float, glow: float) -> void:
	var turn := lerpf(0.10 - 0.10 * mouth - 0.22 * hold + 0.05 * _swing, 1.75, flat)
	room.put("sing_arm", body * Transform2D(turn, Vector2(34, -170)), glow)
	if lane.index == 3:
		var wick := body * Transform2D(turn, Vector2(34, -170)) * Vector2(110, -148)
		if room.lamp > 0.3:
			room.put("drop", Transform2D(-0.25 * _swing + 0.1 * sin(stage.clock * 9), Vector2.ONE * (0.9 + 0.5 * mouth), 0, wick), 1.0)

## Shut, but not both of them.
func _eyes(head: Transform2D, flat: float, glow: float) -> void:
	var near := "eye"
	var far := "eye"
	var blink: bool = fposmod(stage.clock * 0.31 + 0.27 * lane.index, 1.0) < 0.035
	if flat > 0.6 and lane.state == Lane.REST:
		# Now and then one eye opens, white in the dark, and looks to see who is singing.
		var t := fposmod(stage.clock + 1.7 * lane.index, 7.0)
		if stage.clock - _down_at < 7.0:
			t = stage.clock - _down_at - 2.6
		var wide := smoothstep(0.0, 0.18, t) * (1 - smoothstep(3.0, 3.15, t)) * (1 - pulse_(t, 1.5))
		if wide > 0.15:
			var there := head * Transform2D(-head.get_rotation(), Vector2(1, wide) * 1.25, 0, Vector2(40, -86))
			room.put("peek", there, 1.0)
			room.put("eye", there * Transform2D(0, Vector2.ONE * 0.9, 0, Vector2(8 * signf(1.5 - t), 3)), 0.6)
			room.put("shut", head * Transform2D(0, Vector2(80, -89)), glow)
			return
		near = "shut"
		far = "shut"
	elif (hold > 0.5 and mouth > 0.3) or proud > 0.75:
		near = "glad"
		far = "glad"
	elif blink:
		near = "shut"
		far = "shut"
	room.put(near, head * Transform2D(0, Vector2(36, -84)), glow)
	room.put(far, head * Transform2D(0, Vector2(0.72, 0.86) * (1 + 0.45 * flat), 0, Vector2(80, -89)), glow)

## A blink: 1 for a moment at `when`.
func pulse_(t: float, when: float) -> float:
	return 1 - smoothstep(0.05, 0.12, absf(t - when))
