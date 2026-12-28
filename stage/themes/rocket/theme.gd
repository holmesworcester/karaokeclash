extends "res://core/couch.gd"
## Two cars against two, and one very large ball. The words glow like the signs of the arena, and the
## count is a row of boost pads.

func _init() -> void:
	super()
	var heavy := FontVariation.new()
	heavy.base_font = face("ChakraPetch")
	heavy.variation_embolden = 0.75
	text = Lines.new(heavy)
	text.dot = pad
	text.gap = 0.08
	big_face = "ChakraPetch"
	size = 1.06
	rows = 720
	edge = 0.20
	print_ = {ramp = Vector4(0.20, 0.10, 0.0, 0.0), glow = 0.75, shadow = 0.60, wrap = 0.30}
	grade = Vector3(1.05, 1.08, 1.0)

static func pad(canvas: CanvasItem, at_: Vector2, r: float, color: Color, since: float, alpha: float, clock: float) -> void:
	canvas.draw_set_transform_matrix(Transform2D(0, at_))
	canvas.draw_circle(Vector2.ZERO, r * 1.30, Color(0.02, 0.02, 0.05, alpha))
	if since < 0:
		canvas.draw_circle(Vector2.ZERO, r * (0.62 + 0.06 * sin(clock * 6 + at_.x)), Color(color.lerp(Color.WHITE, 0.55), alpha))
		canvas.draw_arc(Vector2.ZERO, r * 1.0, 0, TAU, 24, Color(color.lerp(Color.WHITE, 0.3), 0.8 * alpha), r * 0.16, true)
	else:
		# Taken: the ring of the boost gauge fills up.
		canvas.draw_arc(Vector2.ZERO, r * 0.92, -PI / 2, -PI / 2 + TAU * clampf(since / 0.25, 0.05, 1), 24, Color(color.lerp(Color.WHITE, 0.7 * exp(-since * 7)), alpha), r * 0.34, true)
