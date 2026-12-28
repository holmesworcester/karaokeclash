extends "res://core/fx.gd"
## Strokes of paint on the paper, pulled out of a hand and dried up.

var sheet: Texture2D

## The strokes of one mic, on a canvas that starts at `corner`.
func splash(canvas: CanvasItem, lane: int, corner: Vector2) -> void:
	for it in items:
		if it.kind == "dab" and it.lane == lane:
			_dab(canvas, it, it.age / it.life, corner)

func _dab(canvas: CanvasItem, it: Dictionary, t: float, corner: Vector2) -> void:
	var out := 1.0 - pow(1.0 - minf(1.0, t * 3.2), 3)
	var long: float = it.size * 1.5
	var wide: float = it.size * (0.62 - 0.12 * t)
	canvas.draw_set_transform(it.at - corner + Vector2.from_angle(it.way) * it.size * 0.25, it.way)
	canvas.draw_texture_rect_region(sheet, Rect2(0, -wide / 2, long * out, wide), Rect2(it.cell * 256, 0, 256, 256), Color(it.color, 0.95 * (1.0 - t * t)))
	canvas.draw_set_transform(Vector2.ZERO)
