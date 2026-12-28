extends "res://core/couch.gd"
## Four goats and a town that did nothing to deserve them. The words are what the game shouts when a goat
## has done something, and the count is on the hoof. They stay in the upper half, because the game writes in the lower one.

func _init() -> void:
	super()
	text = Lines.new(face("Anton"))
	text.dot = hoof
	big_face = "Anton"
	size = 1.16
	rows = 900
	edge = 0.13
	place = Rect2(0.04, 0.13, 0.92, 0.50)
	print_ = {ramp = Vector4(0.0, 0.10, 0.0, 0.0), shadow = 0.75, wrap = 0.25}
	grade = Vector3(1.02, 1.05, 0.96)

static func hoof(canvas: CanvasItem, at_: Vector2, r: float, color: Color, since: float, alpha: float, _clock: float) -> void:
	var tone := Color(color.lerp(Color.WHITE, 0.72) if since < 0 else color.lerp(Color.WHITE, 0.7 * exp(-since * 7)), alpha)
	var turn := 0.22 * (1 if int(at_.x / maxf(1.0, r * 3)) % 2 else -1)
	for pass_ in 2:
		for side in [-1, 1]:
			var points := PackedVector2Array()
			for k in 14:
				var a := k * TAU / 14
				var wide := 0.42 * (1.0 - 0.30 * sin(a))
				points.append(Vector2(side * 0.50 + cos(a) * wide, -sin(a) * 1.05) * r * (1.0 if pass_ else 1.0) + (Vector2.ZERO if pass_ else Vector2(cos(a), -sin(a)) * r * 0.32))
			canvas.draw_set_transform_matrix(Transform2D(turn + side * 0.10, at_))
			canvas.draw_colored_polygon(points, tone if pass_ else Color(0.02, 0.02, 0.05, alpha))
