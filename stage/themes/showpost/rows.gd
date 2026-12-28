extends "res://themes/hackernews/titles.gd"
## The lyrics as comments: each stands at the lower end of its row, with its small gray line above it. What is left
## of the row, up to the line before, belongs to those who answer that one.

const MARGIN := 16.0     ## Left of the comments, in the page's points. The count begins there.

var tall := 1080.0       ## Of the whole screen.

func plan(lane, rect: Rect2) -> Dictionary:
	if _known(lane, rect):
		return _plans[lane.index]
	var px: float = _size(lane, rect, MARGIN + 4)[0]
	var unit := px / CSS
	var rows: int = maxi(1, lane.rows)
	var wide := rect.size.x > 2.6 * rect.size.y   # Then the numbers of the post stand beside its title.
	var heads := 3.7 if wide else 5.0
	# Small enough for two replies above each line, but not too small to read.
	var small := clampf(minf(px * 0.36, (rect.size.y / rows - 1.26 * px) / (4.2 + heads / rows)), 0.0155 * tall, 0.0270 * tall)
	var head := heads * small
	return _keep(lane, rect, {px = int(px), unit = unit, small = small, head = head, wide = wide, slot = (rect.size.y - head) / rows,
		box = Rect2(rect.position + Vector2(MARGIN * unit, head), Vector2(rect.size.x - (MARGIN + 4) * unit, rect.size.y - head))})

func _above(lane) -> float:
	return 1.3 * _plans[lane.index].small

func lay_out(line: Dictionary, lane, box: Rect2, most: int, caps := false) -> Dictionary:
	return fit(line, Vector2(box.size.x, maxf(LEAD * most, _slot(lane, box, most) - _above(lane) - 0.16 * most)), most, caps)

func top_of(line: Dictionary, lane, box: Rect2, lay: Dictionary, most: int) -> Vector2:
	return box.position + Vector2(lay.width / 2, (line.row + 1) * _slot(lane, box, most) - lay.height - 0.14 * most)
