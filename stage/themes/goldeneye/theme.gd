extends "res://core/couch.gd"
## License to Kill, slappers only. Nobody has a gun, and one slap is enough. The words are the square
## letters of the watch, and the count goes through the cross-hairs.

func _init() -> void:
	super()
	var bold := FontVariation.new()
	bold.base_font = face("Oxanium")
	bold.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): 800}
	text = Lines.new(bold)
	text.dot = sight
	text.gap = 0.08
	big_face = "SairaSemiCondensed"
	size = 1.10
	rows = 360
	edge = 0.18
	print_ = {chunky = 1.0, steps = 31.0, ramp = Vector4(0.10, 0.12, 0.0, 0.0), glow = 0.30, shadow = 0.55, wrap = 0.35}
	grade = Vector3(1.12, 1.25, 1.32)

static func sight(canvas: CanvasItem, at_: Vector2, r: float, color: Color, since: float, alpha: float, _clock: float) -> void:
	canvas.draw_set_transform_matrix(Transform2D(0, at_))
	var tone := Color(color.lerp(Color.WHITE, 0.55 if since < 0 else 0.6 * exp(-since * 7)), alpha)
	for pass_ in 2:
		var ink := tone if pass_ else Color(0.02, 0.02, 0.05, alpha)
		var wide := r * (0.24 if pass_ else 0.62)
		canvas.draw_arc(Vector2.ZERO, r * 0.86, 0, TAU, 20, ink, wide)
		for k in 4:
			var way := Vector2.from_angle(k * PI / 2)
			canvas.draw_line(way * r * 0.5, way * r * 1.35, ink, wide)
	if since >= 0:
		canvas.draw_circle(Vector2.ZERO, r * 0.55, tone)
