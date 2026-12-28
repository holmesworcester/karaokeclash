extends "res://core/film_lines.gd"
## As on every karaoke disc: the first line starts at the left, and the next one ends at the right.

func top_of(line: Dictionary, lane, box: Rect2, lay: Dictionary, most: int) -> Vector2:
	var top := super(line, lane, box, lay, most)
	return top + Vector2((box.size.x - lay.width) / 2 * (-1.0 if line.row % 2 == 0 else 1.0), 0)
