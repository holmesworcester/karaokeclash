extends "res://core/lyrics.gd"
## The words as the captions of a GIF set: each line at the lower edge of its own GIF.

var strip: Callable        ## Row -> where that GIF is on the screen.

func _slot(lane, _box: Rect2, _most: int) -> float:
	return strip.call(0).size.y * 0.94

func top_of(line: Dictionary, lane, _box: Rect2, lay: Dictionary, _most: int) -> Vector2:
	var at: Rect2 = strip.call(line.row)
	return Vector2(at.get_center().x, at.end.y - lay.height - 0.17 * lay.px)
