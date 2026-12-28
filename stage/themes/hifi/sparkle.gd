extends "res://core/fx.gd"
## The glint of a star filter on the lens: four thin rays and a hot middle.

func _glint(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	var grow := sin(PI * minf(1.0, pow(t, 0.6)))
	canvas.draw_set_transform(it.at, 0.18 + 0.3 * t)
	for k in 4:
		var ray: Vector2 = Vector2.from_angle(k * PI / 2) * it.size * grow * (1.0 if k % 2 == 0 else 0.62)
		var side: Vector2 = ray.orthogonal().normalized() * it.size * 0.035
		canvas.draw_polygon(PackedVector2Array([side, ray, -side]), PackedColorArray([Color(it.color, 0.9), Color(it.color, 0.0), Color(it.color, 0.9)]))
	canvas.draw_circle(Vector2.ZERO, it.size * 0.06 * grow, it.color)
	canvas.draw_set_transform(Vector2.ZERO)
