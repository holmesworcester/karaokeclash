extends "res://core/fx.gd"
## The marks of a hit, where the scraps of paper are hearts that break in two.

var half: Texture2D

func _paper(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	for k in it.ways.size():
		var pair: int = k / 2
		var side := 1.0 if k % 2 else -1.0
		var way: Vector2 = it.ways[pair * 2]
		var s: float = it.size * (.20 + .06 * (pair % 3)) * (1.0 - t * t * t)
		var apart := smoothstep(.15, .9, t)
		var lean: float = .35 * sin(it.turn + pair * 1.7)
		var at: Vector2 = it.at + way * it.size * .16 + _along(way, t, it.size, it.size * 1.3)
		at += Vector2(side * s * (.27 + .6 * apart), 0).rotated(lean)
		canvas.draw_set_transform(at, lean + side * .7 * apart, Vector2(side * s, s))
		canvas.draw_texture_rect(half, Rect2(-.35, -.5, .7, 1), false, it.color if pair % 3 else Color(1, .16, .24))
	canvas.draw_set_transform(Vector2.ZERO)
