extends RefCounted
## The dove that hovers at a singer's hand. For a great moment it flies around the window.

const TILE := Vector2(528, 768)       ## Body, upper wing and lower wing lie side by side in one frame.
const MID := Vector2(255, 459)
const HEAD := Vector2(60, 465)
const SHOULDERS := [Vector2.ZERO, Vector2(195, 432), Vector2(219, 549)]
const TRIP := 3.4                     ## Seconds.

var way := 0.0                        ## 0 at the hand, 1 when it is back.
var flap := 0.0
var trail := []

func step(delta: float, go: bool, beats: float, home: Vector2, room: Vector2) -> void:
	if go or way > 0:
		way += delta / TRIP * minf(1.0, 0.3 + way * 6)
		if way >= 1:
			way = way - 1 if go else 0.0
	flap += delta * 3.2 if way > 0 else beats
	for dot in trail:
		dot[1] += delta
	trail = trail.filter(func(dot): return dot[1] < 1.3)
	var spot := path(way, home, room)
	if way > 0 and (trail.is_empty() or trail[-1][0].distance_to(spot) > 0.035 * room.y):
		trail.append([spot, 0.0])

## Up and out over the words, and back below them.
static func path(t: float, home: Vector2, room: Vector2) -> Vector2:
	var rise := sin(TAU * t)
	return home + Vector2(-(home.x - 0.16 * room.y) * (1 - cos(TAU * t)) / 2, -rise * room.y * (0.32 if rise > 0 else 0.14))

func draw(canvas: CanvasItem, picture: Texture2D, home: Vector2, room: Vector2, unit: float, tone: Color, shade: Callable) -> void:
	for dot in trail:
		canvas.draw_circle(dot[0], room.y * 0.006 * (1.3 - dot[1]), Color(tone, (1.3 - dot[1]) * shade.call(dot[0])))
	var spot := path(way, home, room)
	var course := path(way + 0.004, home, room) - path(way - 0.004, home, room)
	var free := smoothstep(0.0, 0.12, way) * smoothstep(1.0, 0.88, way)
	# It is drawn flying to the left. On the way back the paper turns over.
	var turn := lerp_angle(0.0, course.angle() - PI, free)
	var over := lerpf(1.0, clampf(-course.normalized().x * 4, -1, 1), free)
	var base := Transform2D(turn, Vector2(1, over) * unit * (1 + 2.4 * sin(PI * way)), 0, spot + Vector2(0, 0.01 * room.y * sin(flap * TAU) * (1 - free)))
	var light: float = shade.call(spot)
	var color := Color(tone.r * light, tone.g * light, tone.b * light)
	var beat := sin(flap * TAU)
	for k in [2, 0, 1]:
		var wing := Transform2D.IDENTITY
		if k > 0:
			var side := 1 if k == 1 else -1
			var joint: Vector2 = SHOULDERS[k] - MID
			wing = Transform2D(0, joint) * Transform2D(side * 0.28 * beat, Vector2(1, 0.72 + 0.34 * beat), 0, Vector2.ZERO) * Transform2D(0, -joint)
		canvas.draw_set_transform_matrix(base * wing)
		canvas.draw_texture_rect_region(picture, Rect2(-MID, TILE), Rect2(Vector2(TILE.x * k, 0), TILE), color)
	canvas.draw_set_transform_matrix(base)
	for k in 18:
		canvas.draw_circle(HEAD - MID + Vector2.from_angle(k * TAU / 18 + flap * 0.4) * 112, 6, color)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
