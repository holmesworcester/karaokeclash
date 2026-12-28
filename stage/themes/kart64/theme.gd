extends "res://core/couch.gd"
## A race from its starting lights, another one for each song, and then Rainbow Road. The words are the
## letters of the ranking after a race, and the count is the lamps before it.

func _init() -> void:
	super()
	text = Lines.new(face("CarterOne"))
	text.dot = lamp
	big_face = "CarterOne"
	rows = 360
	lean = 0.13
	zoom = 2.06
	text.gap = 0.14
	edge = 0.22
	place = Rect2(0.04, 0.09, 0.92, 0.53)   # Over the sky: the game counts the laps below.
	print_ = {chunky = 1.0, steps = 31.0, ramp = Vector4(0.0, 0.10, 0.42, 0.20), shadow = 0.55}
	grade = Vector3(1.04, 1.08, 0.96)

static func lamp(canvas: CanvasItem, at_: Vector2, r: float, color: Color, since: float, alpha: float, _clock: float) -> void:
	canvas.draw_set_transform_matrix(Transform2D(0, at_))
	canvas.draw_circle(Vector2.ZERO, r * 1.35, Color(0.02, 0.02, 0.05, alpha))
	canvas.draw_circle(Vector2.ZERO, r * 1.12, Color(0.55, 0.56, 0.62, alpha))
	canvas.draw_circle(Vector2.ZERO, r * 0.90, Color(color.darkened(0.62), alpha))
	if since >= 0:
		canvas.draw_circle(Vector2.ZERO, r * 0.90, Color(color.lerp(Color.WHITE, 0.8 * exp(-since * 7)), alpha))
	canvas.draw_circle(Vector2(-0.28, -0.32) * r, r * 0.24, Color(1, 1, 1, (0.9 if since >= 0 else 0.35) * alpha))
