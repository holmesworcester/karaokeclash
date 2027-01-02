extends "res://themes/graham/rows.gd"
## The lyrics as titles of postings: flush left, each with room under it for its price. The marks of the count are prices too.

const SMALL := 0.66      ## Room for the price, of the type size.
const TOP := 100.0       ## The bar and the date above the titles, in points of a quarter of a 1080-line screen.
const FORM := 62.0       ## The row with the search form, where there is space for it.
const SIDE := 20.0
const PRICE := 0.7       ## Room for each price of the count, of the type size.
const ONE_ROW := 0.8     ## A title takes two rows if one row would be smaller than this.

## How a window is set: `px` of the titles, the `box` they are in, the `slot` of each, the window's scale `s`, and whether
## the search `form` is there.
func plan(lane, rect: Rect2) -> Dictionary:
	var key := [lane.pages, lane.lines.size(), lane.rows, rect]
	var known: Dictionary = _plans.get(lane.index, {})
	if known and known.key == key:
		return known
	var s := minf(rect.size.x / 960, rect.size.y / 540)
	var count: int = maxi(1, lane.rows)
	var room := rect.size.x - 2 * SIDE * s
	var free := rect.size.y - (TOP + 6) * s
	var ems := []
	for line in lane.lines:
		ems.append(_widest(_wrap(_texts(line, false), _room(line), INF, 100)) / 100.0)
	ems.sort()
	var long: float = ems[ems.size() * 7 / 8] if ems else 1.0   # The few longest ones may be smaller than the rest.
	var most := minf(rect.size.x * 0.1, rect.size.y * 0.155)
	var px := 0.0
	var tall := 1
	for n in [1, 2]:
		var could := minf(minf(most, free / count / (n * lead + SMALL)), room / long * (1.0 if n == 1 else 1.7))
		if could * (1.0 if n == 1 else ONE_ROW) > px:
			px = could
			tall = n
	var slot := minf(free / count, px * (tall * lead + SMALL + 0.3))
	var form := free - slot * count > (FORM + 12) * s
	var top := (TOP + (FORM if form else 0.0)) * s
	top += clampf((rect.size.y - top - slot * count) * 0.5, 0, 14 * s)
	_plans[lane.index] = {key = key, px = int(px), s = s, slot = slot, form = form,
		box = Rect2(rect.position + Vector2(SIDE * s, top), Vector2(room, slot * count))}
	return _plans[lane.index]

func _room(line: Dictionary) -> Array:
	var room := super(line)
	room[0][0] = PRICE * line.beats.size() + 0.1 if line.beats else 0.0
	return room

## The plan has the last word on the size, in any number of windows.
func lay_out(line: Dictionary, lane, box: Rect2, _most: int, caps := false) -> Dictionary:
	var px: int = _plans[lane.index].px
	return fit(line, Vector2(box.size.x, maxf(lead, _slot(lane, box, px) / px - SMALL) * px), px, caps)
