extends "res://core/lyrics.gd"
## The lyrics as titles of posts: flush left, each with room under it for its line of small print.

const CSS := 40.0 / 3    ## Points of a title on the real page. All its other sizes follow from this one.
const SMALL := 0.6       ## Room for the small print, of the type size.
const ACROSS := 250.0    ## Points that the bar needs for the name, two links and the number. Where the titles are larger than that, it is not.
const AHEAD := 8.6       ## A count takes the place of the vote arrow, so it starts this much further left, in the page's points.

var _plans := {}

## How a window is set: `px` of the type, the page's `unit`, the `bar`'s own, the `box` of the titles and the `slot` of each.
func plan(lane, rect: Rect2) -> Dictionary:
	if _known(lane, rect):
		return _plans[lane.index]
	var size := _size(lane, rect, 30)
	var px: float = size[0]
	var rows: int = maxi(1, lane.rows)
	var unit := px / CSS
	var room := rect.size.x - 30 * unit
	var bar := minf(unit, rect.size.x / ACROSS)
	var free := rect.size.y - 24 * bar - 3 * unit
	var slot := minf((51 if room / size[1] < 0.72 * px else 36) * unit, maxf((free - 9 * unit) / rows, minf((free - 4 * unit) / rows, 27 * unit)))
	var gap := clampf(free - rows * slot, 4 * unit, 10 * unit)
	return _keep(lane, rect, {px = int(px), unit = unit, bar = bar, slot = slot,
		box = Rect2(rect.position + Vector2(27 * unit, 24 * bar + gap), Vector2(room, rows * slot))})

func _known(lane, rect: Rect2) -> bool:
	return _plans.get(lane.index, {}).get("key") == [lane.pages, lane.lines.size(), lane.rows, rect]

func _keep(lane, rect: Rect2, seat: Dictionary) -> Dictionary:
	seat.key = [lane.pages, lane.lines.size(), lane.rows, rect]
	_plans[lane.index] = seat
	return seat

## The type size that sets most lines in one row beside `margin` of the page's points, and how wide the longest one is, in em.
func _size(lane, rect: Rect2, margin: float) -> Array:
	var most := minf(minf(rect.size.x * 0.07, rect.size.y * 0.13), rect.size.y / (2.4 + 1.73 * maxi(1, lane.rows)))
	var ems := []
	for line in lane.lines:
		ems.append(_widest(_wrap(_texts(line, false), _room(line), INF, 100)) / 100.0)
	ems.sort()
	var px := most
	for step in 4:
		var room := rect.size.x - margin * px / CSS
		px = clampf(room / ems[ems.size() * 7 / 8] * 0.99, 0.76 * most, most) if ems else most
	return [px, ems[-1] if ems else 1.0]

func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var lay := super(line, box, most, caps)
	if lay.has("flush"):
		return lay
	lay.flush = true
	for r in lay.rows:
		var track: Dictionary = lay.tracks[r]
		var first: float = INF
		for place in lay.places:
			if place.row == r:
				first = minf(first, place.x)
		var move: float = -lay.width / 2 - first
		if r == 0 and line.beats:
			move = -lay.width / 2 - track.x[0] - AHEAD * most / CSS
		for place in lay.places:
			if place.row == r:
				place.x += move
		for k in track.x.size():
			track.x[k] += move
		for dot in track.dots:
			dot.x += move
	return lay

func _even(_lane, _box: Rect2, most: int, _caps: bool) -> int:
	return most

func _slot(lane, box: Rect2, _most: int) -> float:
	return box.size.y / maxi(1, lane.rows)

func lay_out(line: Dictionary, lane, box: Rect2, most: int, caps := false) -> Dictionary:
	return fit(line, Vector2(box.size.x, maxf(LEAD, _slot(lane, box, most) / most - SMALL) * most), most, caps)

func top_of(line: Dictionary, lane, box: Rect2, lay: Dictionary, most: int) -> Vector2:
	return box.position + Vector2(lay.width / 2, line.row * _slot(lane, box, most))

## Where the letters of a row stand.
func foot(lay: Dictionary, row: int) -> float:
	return (row + 0.5) * lay.px * lead + lay.ascent - font.get_height(lay.px) / 2
