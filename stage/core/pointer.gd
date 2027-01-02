extends CanvasLayer
## The old white link hand. There is one for the whole screen, and it points at the lead singer: it clicks
## the count at its dots, runs along under the word that is sung, clicks the words that land, and crosses
## to another window only when the lead has a long rest there.

const Lyrics := preload("res://core/lyrics.gd")
const HAND := ["     XX          ", "    XooX         ", "    XooX         ", "    XooX         ", "    XooX         ", "    XooXXX       ",
	"    XooXooXXX    ", "    XooXooXooXX  ", "    XooXooXooXoX ", " XX XooXooXooXooX", "XooXXooooooooXooX", "XoooXoooooooooooX", " XooXoooooooooooX",
	"  XoXoooooooooooX", "  XoooooooooooooX", "   XooooooooooooX", "   XoooooooooooX ", "    XooooooooooX ", "    XooooooooooX ", "     XooooooooX  ",
	"     XooooooooX  ", "     XXXXXXXXXX  "]
const SIZE := Vector2(17, 22)
const FINGER := Rect2(4, 0, 5, 5)   ## Nothing else of it is so high.
const TIP := Vector2(6, 0)   ## Its fingertip, in that picture.
const SHADE := Vector2(1.5, 2)
const LEAST := 13.5          ## Finger and knuckles: at least so much of it shows where the next row is close.
const DOT := 0.185           ## How large a dot of the count is, of the font size.
const EARLY := 0.25          ## Seconds: it leaves for the next row this long before anything happens there.
const MICS := [3, 0, 1, 2]   ## A, B, C and D. In an .oke, A leads.
const REST := [0.0, 2.5, 3.0]  ## It is with a mic of this rank only while the lead is still so many bars away,
const LOYAL := 1.0           ## and wherever it is, it stays that much longer.

class Hand:
	var at := Vector2.INF    ## Where the fingertip is.
	var big := 1.0           ## Points of the screen to one of the picture,
	var size := 1.0          ## and what that will be where it is going.
	var goal := ""           ## What it is after.
	var over := false        ## Whether it is crossing to another window.
	var way: Curve2D = null  ## The way there, while it travels,
	var aim := Vector2.ZERO  ## where that ends,
	var since := 0.0         ## how long it has been on it,
	var time := 1.0          ## and how long it takes.
	var knock := false       ## Whether to click as it gets there.
	var press := -9.0        ## When it last clicked, and where.
	var hit := Vector2.ZERO
	var half := false        ## Whether there was a letter over it.
	var solid := 1.0
	var show := 99.0         ## How many rows of it show. The wrist sinks away before it reaches a letter.

	## Whether it is under the words.
	func reading() -> bool:
		return goal.left(1).is_valid_int()

## What is written in one window.
class Page:
	var lines := {}          ## Line id -> where its letters are.
	var pitch := 0.0         ## From one line to the next.
	var tight := Rect2()     ## The window, if its rows turned out too close together for the hand.

var stage: Node
var on := false
var ranks := [2, 2, 2, 0]   ## Of each mic: 0 leads, 1 sings along in their own voice, 2 is a robot.
var who := -1               ## The mic it points at.
var hand := Hand.new()
var pages: Array[Page] = []
var _look: ImageTexture
var _sheet := Control.new()
var _bar := 0.0
var _frame := 0

func _ready() -> void:
	layer = 18   # Over all of the picture and under the words.
	for i in 4:
		pages.append(Page.new())
	var image := Image.create(int(SIZE.x), int(SIZE.y), false, Image.FORMAT_RGBA8)
	for y in HAND.size():
		for x in HAND[y].length():
			if HAND[y][x] != " ":
				image.set_pixel(x, y, Color.WHITE if HAND[y][x] == "o" else Color.BLACK)
	_look = ImageTexture.create_from_image(image)
	_sheet.set_anchors_preset(Control.PRESET_FULL_RECT)
	_sheet.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_sheet.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	_sheet.hide()
	_sheet.draw.connect(_draw_all)
	add_child(_sheet)

## Every line is reported as it is painted, on the screen or on whatever else a theme writes.
func saw(canvas: Node, lane, line: Dictionary, lay: Dictionary, top: Vector2, alpha: float) -> void:
	var captions: bool = canvas is Control and canvas.get_parent() == stage.takeover.captions
	if alpha < 0.05 or captions != stage.takeover.covers(lane.index):
		return
	var by := 1.0
	var from := Vector2.ZERO
	if canvas is Control:
		by = stage.size.y / canvas.get_viewport_rect().size.y
		from = canvas.get_global_transform().origin
	var at := (from + top) * by
	var page := pages[lane.index]
	var known: Dictionary = page.lines.get(line.id, {})
	if known and known.at.is_equal_approx(at) and is_same(known.lay, lay):
		known.frame = _frame
		return
	var tall: float = lay.height / lay.rows * by
	var rows := []
	for r in lay.rows:
		rows.append({words = [], marks = [], box = Rect2(), middle = at.y + (r + 0.5) * tall})
	for n in lay.places.size():
		var place: Dictionary = lay.places[n]
		var row: Dictionary = rows[place.row]
		var ink: PackedVector2Array = lay.ink[n]
		var letters: Array[Rect2] = []
		for k in ink.size():
			if place.text[k] != " ":
				letters.append(Rect2(at.x + (place.x + place.chars[k]) * by, row.middle + ink[k].x * by, (place.chars[k + 1] - place.chars[k]) * by, (ink[k].y - ink[k].x) * by))
		var box: Rect2 = letters.reduce(func(all, letter): return all.merge(letter), letters[0])
		row.box = row.box.merge(box) if row.words else box
		row.words.append({box = box, letters = letters, from = line.words[n].from, to = line.words[n].to})
	for r in lay.rows:   # It keeps off the dots as well.
		rows[r].marks = rows[r].words.duplicate()
		for dot in lay.tracks[r].dots:
			var spot := Rect2(at.x + (dot.x + 0.12 * lay.px) * by, rows[r].middle + 0.03 * lay.px * by, 0, 0).grow(DOT * lay.px * by)
			rows[r].marks.append({box = spot, letters = [spot]})
			rows[r].box = rows[r].box.merge(spot)
	var it := {line = line, lay = lay, at = at, by = by, px = lay.px * by, rows = rows, frame = _frame, middle = at.y + lay.height * by / 2}
	page.lines[line.id] = it
	for other in page.lines.values():
		if other.line.row != line.row:
			page.pitch = (other.middle - it.middle) / (other.line.row - line.row)

func landed(lane, mark: Dictionary) -> void:
	if on and mark.kind == 0 and lane.index == who and not hand.over:
		_click()

func _click() -> void:
	hand.press = stage.clock
	hand.hit = hand.at
	hand.half = hand.reading()

func _process(delta: float) -> void:
	_sheet.visible = on and stage.theme != null and not stage.theme.rects.is_empty()
	if not _sheet.visible:
		who = -1
		return
	_frame += 1
	for page in pages:
		for id in page.lines.keys():
			if page.lines[id].frame < _frame - 3:
				page.lines.erase(id)
	_move(delta)
	_bar = stage.bar
	_sheet.queue_redraw()

## Whose turn it is to be pointed at: the lead's, but in a long rest of theirs it is whoever sings then.
func _leader() -> int:
	var shown := MICS.filter(func(i): return stage.theme.rects.has(i))
	shown.sort_custom(func(a, b): return ranks[a] < ranks[b])
	var best: int = who if who in shown else shown[0]
	var least := INF
	for i in shown:
		var due: float = _due(i) + REST[ranks[i]] - (LOYAL if i == who else 0.0)
		if due < least:
			best = i
			least = due
	return best

## Bars until this mic sings, and none while it does.
func _due(i: int) -> float:
	return stage.lanes[i].lines.reduce(func(least, line): return minf(least, maxf(0, line.from - stage.bar)) if line.to > stage.bar else least, INF)

func _move(delta: float) -> void:
	var last := who
	who = _leader()
	if last < 0:   # It comes in from the edge.
		hand.at = Vector2(stage.theme.rects[who].end.x - 1, stage.theme.rects[who].get_center().y)
		hand.goal = ""
	hand.over = last >= 0 and (who != last or hand.over)
	var want := _wish(who)
	if want[0] != hand.goal or who != last:
		hand.goal = want[0]
		hand.aim = want[1]
		hand.size = want[2]
		hand.way = _path(hand.at, hand.aim, maxf(hand.big, hand.size))
		hand.since = 0.0
		hand.time = clampf(0.32 + 0.3 * hand.way.get_baked_length() / stage.size.y, 0.36, 0.6)
		hand.knock = hand.goal == "spot"
	if hand.way:
		hand.since += delta
		var u := hand.since / hand.time
		hand.at = _along(u) + (want[1] - hand.aim) * clampf(_ease(u), 0, 1)
		hand.big = lerpf(hand.big, hand.size, 1 - exp(-delta * 14))
		if u > 0.5 and hand.knock:
			hand.knock = false
			_click()
		if u >= 1:
			hand.way = null
			hand.over = false
	else:
		hand.at = hand.at.lerp(want[1], 1 - exp(-delta * 24))
		if hand.reading():   # Under a word it keeps up with the light.
			hand.at.x = want[1].x
	var row := _row(who)
	if row and not hand.over:
		if not hand.way and _touches([who], hand.at, hand.big, FINGER.end.y * 2):
			hand.at.y = maxf(hand.at.y, _under(row.it, row.r, hand.at.x, hand.big, 0).y)
		for dot in row.it.lay.tracks[row.r].dots:
			if _bar < dot.time and stage.bar >= dot.time:
				_click()
	var deep := _depth(hand.at, hand.big)
	hand.show = minf(deep, lerpf(minf(hand.show, SIZE.y + 4), deep, 1 - exp(-delta * 12)))
	hand.solid = 0.25 if _touches(_around(), hand.at, hand.big, hand.show) else lerpf(hand.solid, 1.0, 1 - exp(-delta * 20))

## Rows of the hand between its fingertip and the next letters below it.
func _depth(at: Vector2, big: float) -> float:
	var next := INF
	var box := _box(at, big)
	for row in _rows([who]):
		if row.get_center().y > at.y + 0.25 * row.size.y and row.position.x < box.end.x and row.end.x > box.position.x:
			next = minf(next, row.position.y)
	return clampf((next - at.y) / big - 1, 0, SIZE.y + 4)

func _box(at: Vector2, big: float) -> Rect2:
	return Rect2(at - TIP * big, SIZE * big)

## The finger, and the rest of what shows.
func _shape(at: Vector2, big: float, show: float) -> Array[Rect2]:
	var low := clampf(show, 0, SIZE.y) * big
	var high := FINGER.end.y * big
	var from := at - TIP * big
	return [Rect2(from.x + FINGER.position.x * big, from.y, FINGER.size.x * big, minf(high, low)), Rect2(from.x, from.y + high, SIZE.x * big, maxf(0, low - high))]

## The windows whose letters are in the way: its own, or all of them while it crosses.
func _around() -> Array:
	return stage.theme.rects.keys() if hand.over else [who]

## What it is after, where that is, and how large the hand is there.
func _wish(i: int) -> Array:
	var page := pages[i]
	# A narrow column has small words, however tall it is.
	var pane: Vector2 = stage.theme.rects[i].size
	var full: float = clampf(minf(pane.y, pane.x * stage.size.y / stage.size.x) * 0.0037, stage.size.y * 0.0024, stage.size.y * 0.0037)
	var spot = null if stage.takeover.covers(i) else stage.theme.pointer_spot(i)
	if spot != null:
		return ["spot", spot, full]
	var row := _row(i)
	if not row:
		return _edge(i, full)
	var key := "%d/%d" % [row.it.line.id, row.r]
	var size := hand.size if hand.goal == key else minf(full, _room(i, row.it, row.r))
	if size < 0.75 * full:
		page.tight = stage.theme.rects[i]
	if page.tight == stage.theme.rects[i]:
		return ["beside " + key, _beside(i, row.it.rows[row.r], full), full]
	return [key, _finger(row.it, row.r, size), size]

## The row it belongs to, or nothing in a pause. It leaves one a little early, to be in time for the next.
func _row(i: int) -> Dictionary:
	var best := {}
	var last := {}
	if stage.rate <= 0:
		return best
	for line in [stage.lanes[i].line, stage.lanes[i].after]:
		var it: Dictionary = pages[i].lines.get(line.get("id"), {})
		if not it:
			break
		for r in it.rows.size():
			var words: Array = it.rows[r].words
			var dots: Array = it.lay.tracks[r].dots
			var due: float = minf(words[0].from, dots[0].time) if dots else words[0].from
			var leave: float = due - (0.5 if r == 0 and line.entry else EARLY * stage.tempo)
			if r == 0 and not line.entry and line == stage.lanes[i].line:
				leave = -INF   # The line before it has gone already, so there is no use in going away.
			if last:
				leave = maxf(leave, lerpf(last.from, last.to, 0.4))
			if stage.bar >= leave:
				best = {it = it, r = r}
			last = words[-1]
	return best

## Where the fingertip belongs in a row: just under a dot, hopping from one to the next, or under the letters.
func _finger(it: Dictionary, r: int, size: float) -> Vector2:
	var row: Dictionary = it.rows[r]
	var stops := []   # [when, where, whether it is a dot]
	for dot in it.lay.tracks[r].dots:
		stops.append([dot.time, it.at.x + (dot.x + 0.12 * it.lay.px) * it.by, true])
	for word in row.words:
		stops.append([word.from, word.box.position.x, false])
	stops.sort_custom(func(a, b): return a[0] < b[0])
	var n := 0
	while n + 1 < stops.size() and stops[n + 1][0] <= stage.bar:
		n += 1
	if not stops[n][2]:
		return _under(it, r, it.at.x + Lyrics.edge(it.lay.tracks[r], stage.bar) * it.by if stage.bar > stops[n][0] else stops[n][1], size)
	var next: Array = stops[mini(n + 1, stops.size() - 1)]
	var go := smoothstep(0.4, 0.95, clampf((stage.bar - stops[n][0]) / maxf(0.01, next[0] - stops[n][0]), 0, 1))
	return _under(it, r, lerpf(stops[n][1], next[1], go), size)

func _under(it: Dictionary, r: int, x: float, size: float, ahead := 0.5) -> Vector2:
	var row: Dictionary = it.rows[r]
	var low: float = row.middle + 0.3 * it.px
	for part in _shape(Vector2(x, 0), size, SIZE.y):
		part.size.x += ahead * it.px   # It makes way for a "g" before it gets there.
		for word in row.words:
			if word.box.end.x > part.position.x and word.box.position.x < part.end.x:
				for letter in word.letters:
					if letter.end.x > part.position.x and letter.position.x < part.end.x:
						low = maxf(low, letter.end.y - part.position.y)
	return Vector2(x, low + 0.07 * it.px)

## The largest hand whose finger and knuckles fit between this row and the next.
func _room(i: int, it: Dictionary, r: int) -> float:
	var row: Dictionary = it.rows[r]
	var next: float = stage.theme.rects[i].end.y
	if pages[i].pitch > 0 and it.line.row + 1 < stage.lanes[i].rows and r + 1 == it.rows.size():
		next = minf(next, row.middle + pages[i].pitch - 0.42 * it.px)   # That line may still come.
	for other in _rows([i]):
		if other.get_center().y > row.box.end.y:
			next = minf(next, other.position.y)
	var low: float = row.words.reduce(func(most, word): return maxf(most, word.box.end.y), row.middle + 0.3 * it.px)   # Under the lowest "g".
	return (next - low - 0.07 * it.px) / LEAST

## Where there is no room between the rows, it clicks at the end of the one that is sung.
func _beside(i: int, row: Dictionary, size: float) -> Vector2:
	var right: float = row.box.end.x
	for other in _rows([i]):
		if other.end.y > row.box.position.y and other.position.y < row.middle + SIZE.y * size:
			right = maxf(right, other.end.x)
	return Vector2(minf(right + (TIP.x + 4) * size, stage.theme.rects[i].end.x - (SIZE.x - TIP.x) * size), row.middle)

## In a pause it lies at the edge of the window, wherever no words are, and is hardly ever quite still.
func _edge(i: int, full: float) -> Array:
	var pane: Rect2 = stage.theme.rects[i]
	var away: Vector2 = Vector2(sin(stage.clock * 0.5 + i) * 0.006, sin(stage.clock * 0.37 + i * 2) * 0.012) * stage.size.y
	var fidget := fposmod(stage.clock + i * 3.7, 13.0) / 0.6
	if fidget < 1:
		away.x += sin(fidget * TAU * 3) * sin(fidget * PI) * 0.014 * stage.size.y
	var spot := Vector2(pane.end.x - pane.size.x * 0.02 - (SIZE.x - TIP.x) * full, 0)
	for high in [0.66, 0.84, 0.45, 0.25]:
		spot.y = pane.position.y + pane.size.y * high
		if not _rows([i]).any(func(row): return row.intersects(_box(spot, full).grow(0.02 * stage.size.y))):
			return ["edge%d" % (high * 100), spot + away, full]
	return ["edge", spot + away, full]

## The rows of letters in these windows.
func _rows(lanes: Array) -> Array:
	var found := []
	for i in lanes:
		for it in pages[i].lines.values():
			for row in it.rows:
				found.append(row.box)
	return found

func _touches(lanes: Array, at: Vector2, big: float, show: float) -> bool:
	for part in _shape(at, big, show):
		var meets := func(it) -> bool: return it.box.intersects(part)
		for i in lanes:
			for it in pages[i].lines.values():
				for row in it.rows.filter(meets):
					for mark in row.marks.filter(meets):
						if mark.letters.any(func(letter): return letter.intersects(part)):
							return true
	return false

## Straight there, or along the gap and round the end of the rows, whichever keeps off the letters.
func _path(a: Vector2, b: Vector2, big: float) -> Curve2D:
	var rows := _rows(_around())
	var tall := SIZE.y * big
	var low := [a.y, b.y]
	var left := INF
	var right := -INF
	for row in rows:
		for k in 2:   # Clear of the lowest letter all along the row.
			var y: float = [a.y, b.y][k]
			if row.get_center().y < y and row.end.y > low[k]:
				low[k] = row.end.y
		if row.end.y > minf(a.y, b.y) and row.position.y < maxf(a.y, b.y) + tall:
			left = minf(left, row.position.x)
			right = maxf(right, row.end.x)
	var ways := [[a, b]]
	if left < right:
		for x in [left - (SIZE.x - TIP.x + 2) * big, right + (TIP.x + 2) * big]:
			ways.append([a, Vector2(x, low[0]), Vector2(x, low[1]), b])
	var best: Curve2D
	var least := INF
	for corners in ways:
		var way := _round(corners, tall / 2)
		var cost := way.get_baked_length()
		for k in 24:
			var box := _box(way.sample_baked(way.get_baked_length() * k / 23), big)
			for row in rows:
				if row.intersects(box):
					cost += stage.size.x
		if cost < least:
			least = cost
			best = way
	return best

## A line through these points that takes its corners in a curve.
func _round(corners: Array, soft: float) -> Curve2D:
	var way := Curve2D.new()
	var points := [corners[0]]
	for point in corners.slice(1):
		if point.distance_to(points[-1]) > 1:
			points.append(point)
	if points.size() == 1:   # It is there already.
		points.append(points[0] + Vector2.RIGHT)
	way.add_point(points[0])
	for k in range(1, points.size() - 1):
		var back: Vector2 = points[k - 1] - points[k]
		var on_: Vector2 = points[k + 1] - points[k]
		back = back.limit_length(minf(soft, back.length() / 2))
		on_ = on_.limit_length(minf(soft, on_.length() / 2))
		way.add_point(points[k] + back, Vector2.ZERO, -back * 0.55)
		way.add_point(points[k] + on_, -on_ * 0.55, Vector2.ZERO)
	way.add_point(points[-1])
	return way

## A quick start, a little too far, and back: how a wrist does it. It first gets there halfway through.
static func _ease(u: float) -> float:
	return 1 - exp(-6.5 * u) * (cos(5.2 * u) + 1.25 * sin(5.2 * u)) if u > 0 else 0.0

func _along(u: float) -> Vector2:
	var go := _ease(u)
	var far := hand.way.get_baked_length()
	var at := hand.way.sample_baked(far * minf(go, 1))
	if go > 1:   # Too far along the row, never into it.
		at.x += signf(hand.aim.x - hand.way.sample_baked(far * 0.98).x) * (go - 1) * far
	return at

func _draw_all() -> void:
	if hand.over and hand.way:   # With the trail that everybody switched on once.
		for k in range(9, 0, -1):
			var was := _along(hand.since / hand.time - 0.03 * k)
			_stamp(was, hand.big, Color(1, 1, 1, (0.55 - 0.05 * k) * _spared(was, hand.big)), SIZE.y + 4)
	var age: float = stage.clock - hand.press
	if age < 0.35:
		var out := age / 0.35
		var left := (1 - out) * _spared(hand.hit, hand.big)
		for ring in [[Color(0, 0, 0, 0.55 * left), 2.4], [Color(1, 1, 1, left), 1.2]]:
			_sheet.draw_arc(hand.hit, (3 + 6 * sqrt(out)) * hand.big, 0.2 if hand.half else 0.0, PI - 0.2 if hand.half else TAU, 40, ring[0], ring[1] * hand.big * (1 - 0.6 * out), true)
	var big := hand.big * (1 - 0.2 * exp(-11 * age))
	var solid := hand.solid * _spared(hand.at, hand.big) * smoothstep(5, 9, hand.show)   # A mere fingertip is only a speck.
	_stamp(hand.at + SHADE * hand.big, big, Color(0, 0, 0, 0.3 * solid), hand.show - SHADE.y)
	_stamp(hand.at, big, Color(1, 1, 1, solid), hand.show)

func _stamp(at: Vector2, big: float, tint: Color, show: float) -> void:
	for y in int(SIZE.y):
		var much := clampf((show - y) / 3, 0, 1)
		if much > 0:
			_sheet.draw_texture_rect_region(_look, Rect2(at + (Vector2(0, y) - TIP) * big, Vector2(SIZE.x, 1) * big), Rect2(0, y, SIZE.x, 1), Color(tint, tint.a * much))

## How much of it the crowd leaves: nothing where their words are.
func _spared(at: Vector2, big: float) -> float:
	return 1.0 - stage.crowd.solid if stage.crowd.now.grow(0.02 * stage.size.y).intersects(_box(at, big)) else 1.0

## Whether it points at this line instead of the light.
func follows(lane, line: Dictionary) -> bool:
	return on and lane.index == who and not hand.over and hand.goal.begins_with("%d/" % line.id)

## For a test: where the hand is, and whether anybody sees it.
func notes() -> Dictionary:
	if who < 0:
		return {}
	var parts := _shape(hand.at, hand.big, hand.show).map(func(part): return [part.position.x, part.position.y, part.end.x, part.end.y])
	return {lane = who, tip = [hand.at.x, hand.at.y], parts = parts, big = hand.big, solid = hand.solid * _spared(hand.at, hand.big), goal = hand.goal, moving = hand.way != null, clicked = hand.press}
