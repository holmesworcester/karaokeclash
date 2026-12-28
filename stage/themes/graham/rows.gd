extends "res://core/lyrics.gd"
## The lyrics as sentences of the essay: flush left in its column, each a paragraph of its own. A long one goes on in a
## second row and keeps its size. The marks of the count are footnote numbers.

const MARK := 0.86       ## Room for one of them, of the type size.
const GAP := 0.2         ## Between two paragraphs, of the type size.
const ZOOM := 1.85       ## Of the page while somebody sings, in a quarter of a 1080-line screen.
const LEFT := 5.0        ## How far the page is scrolled to the right, and
const DOWN := 71.0       ## down, to where the title stands at the top of the window.
const COLUMN := 103.0
const HEAD := 99.0       ## Where the first sentence starts.
const ESSAY := 45.0      ## What stays free under the last one, for the essay itself.
const BAR := 13.0        ## The scroll bar, in points of that quarter.

var _plans := {}

## How a window is set: `px` of the type, the page's `unit`, the `box` of the sentences, the `foot` of the last one,
## and `s`, the size of the window.
func plan(lane, rect: Rect2) -> Dictionary:
	var key := [lane.pages, lane.lines.size(), lane.rows, rect]
	var known: Dictionary = _plans.get(lane.index, {})
	if known and known.key == key:
		return known
	var rows: int = maxi(1, lane.rows)
	var s := minf(rect.size.x / 960, rect.size.y / 540)
	var unit := ZOOM * s * (1.1 if rect.size.x > 2.4 * rect.size.y else 1.0)
	var from := Vector2(COLUMN - LEFT, HEAD - DOWN) * unit
	var room := rect.size.x - from.x - (BAR + 8) * s
	var slot := (rect.size.y - from.y - ESSAY * unit) / rows
	var most := minf(rect.size.x * 0.068, rect.size.y * 0.135)
	var longest := 1.0   # In heights of the type.
	var used := 1
	for line in lane.lines:
		longest = maxf(longest, _widest(_wrap(_texts(line, false), _room(line), INF, 100)) / 100.0)
		used = maxi(used, line.row + 1)
	var px := 0.0
	var tall := 1
	for n in [1, 2]:   # Two rows for a sentence, if that lets the type be larger.
		var could := minf(minf(most, slot / (n * lead + GAP)), room / longest * (1.0 if n == 1 else 1.7))
		if could > px * 1.05:
			px = could
			tall = n
	slot = px * (tall * lead + GAP)
	_plans[lane.index] = {key = key, px = int(px), unit = unit, s = s,
		box = Rect2(rect.position + from, Vector2(room, slot * rows)), foot = rect.position.y + from.y + slot * used}
	return _plans[lane.index]

func _room(line: Dictionary) -> Array:
	var room := super(line)
	room[0][0] = MARK * line.beats.size() + 0.1 if line.beats else 0.0
	return room

func fit(line: Dictionary, box: Vector2, most: int, caps := false) -> Dictionary:
	var full := _widest(_wrap(_texts(line, caps), _room(line), INF, most))
	if full * 0.9 > box.x and box.y >= 2 * most * lead:   # Two rows, where one would have to be much smaller.
		box.x = minf(box.x, 0.71 * full)
	var lay := super(line, box, most, caps)
	if lay.has("flush"):
		return lay
	lay.flush = true
	for r in lay.rows:
		var track: Dictionary = lay.tracks[r]
		var first: float = lay.places.reduce(func(least, place): return minf(least, place.x) if place.row == r else least, INF)
		if r == 0 and line.beats:
			first = track.x[0]
		var move: float = -lay.width / 2 - first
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

func top_of(line: Dictionary, lane, box: Rect2, lay: Dictionary, most: int) -> Vector2:
	return box.position + Vector2(lay.width / 2, line.row * _slot(lane, box, most))

## Where the letters of a row stand.
func foot(lay: Dictionary, row: int) -> float:
	return (row + 0.5) * lay.px * lead + lay.ascent - font.get_height(lay.px) / 2
