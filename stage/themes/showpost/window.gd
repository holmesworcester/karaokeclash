extends Control
## One mic's browser window on the page of one post. On top the post itself, below it the thread: the singer's
## comments are the lyrics, and between them and in the breaks the others argue.

const Copy := preload("res://themes/hackernews/copy.gd")
const Mark := preload("res://themes/hackernews/mark.gd")
const Page := preload("res://themes/hackernews/window.gd")
const Type := preload("res://themes/hackernews/type.gd")
const Titles := preload("res://themes/hackernews/titles.gd")
const Lane := preload("res://core/lane.gd")
const Strip := preload("res://themes/showpost/strip.gd")
const Book := preload("res://themes/showpost/book.gd")
const SOON := 0.3         ## Seconds before a line comes that the others make room for it.
const HELD := 0.6         ## Bars that a note lasts before anybody argues about its length.

var stage: Node
var type: Type
var titles: Titles
var lane: Lane
var book: Book

var seat := {}
var post := -1
var front := 0.0          ## 1 while lyrics are up, 0 while the thread has the page.
var card := 0.0           ## 1 while the title of the song is up.
var quiet := 0.0          ## Seconds without a lyric.
var hand := Vector2.ZERO  ## The pointer, on the screen.
var sure := 1.0           ## How much of it there is to see.
var press := 0.0
var _points := 1.0
var _points_shown := 1.0
var _said := 0.0
var _said_shown := 0.0
var _kick := 0.0
var _new := 0.0           ## 1 as another post opens.
var _ink := Color.BLACK
var _thread := Strip.new()
var _strips: Array[Strip] = []
var _low: Array[float] = []   ## The lower end of each strip.
var _up := {}             ## Line id -> each line that is up.
var _votes := {}          ## Line id -> [the points of that comment, as many as are shown yet].
var _told := {}           ## Which chain of the post comes next.
var _last := ""           ## What the line before brought on.
var _chains := 0

func _init() -> void:
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	draw.connect(_paint)
	for n in 4:
		_strips.append(Strip.new())
		_low.append(0.0)

func fresh() -> void:
	_up.clear()
	_last = ""
	if post >= 0:
		turn(post)

func sit(rect: Rect2) -> void:
	position = rect.position
	size = rect.size
	hand = idle_spot()
	_fit()
	for r in lane.rows:
		_low[r] = _floor(r)

## Open another post.
func turn(to: int) -> void:
	post = to
	_points = 40.0 + absi(title().hash()) % 300
	_points_shown = _points
	_said = 17.0 + absi(title().hash()) % 60
	_said_shown = _said
	_new = 1.0
	_told.clear()
	for strip in _strips + [_thread]:
		strip.type = type
		strip.said.clear()
		strip.todo.clear()
	_fit()
	for n in 6:
		_fill(_thread, _chain("rest" if n % 3 == 2 else ""), 0)
	for strip in _strips:
		_fill(strip, _chain(""), 1)

func title() -> String:
	return book.posts[post].title if post < book.posts.size() else ""

func singer(role := 0) -> String:
	return book.singers[(lane.index + 4 * role) % book.singers.size()]

func _fit() -> void:
	if not seat:
		return
	var s: float = seat.small
	_thread.fit(1.08 * s, size.x - 2 * _left(), true)
	for strip in _strips:
		var rows: float = (seat.slot - 1.26 * seat.px - 1.65 * s) / (Strip.LEAD * s)   # Above a line that takes one row.
		strip.fit(s, size.x - _left() - 4 * seat.unit, rows > 4.7, maxi(1, roundi(rows)))

# What the others write.

func _chain(kind: String) -> Array:
	var pool: Array = book.answers.get(kind, [])
	if not pool:
		pool = book.thread(post, lane.index)
	if not pool:
		return []
	var told: Dictionary = book.told if kind else _told   # No window repeats what another one has just said.
	var turn_: int = told.get(kind, 0)
	told[kind] = turn_ + 1
	_chains += 1
	return _cast(pool[turn_ % pool.size()])

## Two people argue, and a third one if somebody answers beside the other.
func _cast(chain: Array) -> Array:
	var first := absi(str(chain[0][1], lane.index).hash())
	return range(chain.size()).map(func(n: int) -> Array:
		var beside: bool = n > 0 and chain[n - 1][0] == chain[n][0]
		return [chain[n][0], chain[n][1], book.names[(first + chain[n][0] % 2 * 11 + (5 if beside else 0)) % book.names.size()]])

func _fill(strip: Strip, chain: Array, deeper: int) -> void:
	for it in chain:
		strip.say(it[0] + deeper, it[1], it[2])
	strip.settle()

func _ask(strip: Strip, chain: Array, deeper: int) -> void:
	strip.todo = chain.map(func(it: Array) -> Array: return [it[0] + deeper, it[1], it[2]])

func voted(mark: Dictionary) -> void:
	var worth := roundf((3.0 + 4.0 * mark.grade) * pow(1.06, minf(mark.streak, 50)) + mark.streak)
	_points += worth
	_kick = 1.0
	if lane.line:
		_votes.get_or_add(lane.line.id, [0.0, 0.0])[0] += worth

func beat(n: int) -> void:
	var slow := maxi(2, ceili(1.7 * stage.tempo * 4))   # Beats that it takes to read a reply.
	if front > 0.5:
		for r in lane.rows:
			var strip := _strips[r]
			if _sung_now(r):
				continue
			if not strip.todo and lane.state != Lane.SING and posmod(n + 3 * r, 3 * slow) == 0:
				_ask(strip, _chain("rest" if _chains % 2 else ""), 1)
				strip.pace = slow
			_said += float(strip.next())
	else:
		if not _thread.todo and quiet > 1.0:
			_ask(_thread, _chain("rest" if _chains % 2 else ""), 0)
			_thread.pace = slow
		_said += float(_thread.next())
	if lane.count > 0:
		press = 1.0

## Nothing moves next to a line while it is sung.
func _sung_now(r: int) -> bool:
	return lane.shown.any(func(line: Dictionary) -> bool: return line.row == r and stage.bar > line.from - 0.25)

## A line is over: it gets small, and somebody has an opinion.
func _answer(line: Dictionary) -> void:
	var strip := _strips[line.row]
	var words := " ".join(line.words.map(func(w: Dictionary) -> String: return w.text))
	var lay := titles.lay_out(line, lane, seat.box, seat.px)
	strip.say(0, words, singer(line.role), {px = float(lay.px), at = titles.top_of(line, lane, seat.box, lay, seat.px) - position + Vector2(lay.places[0].x, titles.foot(lay, 0))})
	var chain := _chain(_why(line))
	_ask(strip, chain, 1)
	strip.pace = clampi(int((line.to - line.from) * 4 * (lane.rows - 1) / maxi(1, chain.size())), 2, 4)
	strip.wait = 2

## What this line brings on, but never the same twice in a row.
func _why(line: Dictionary) -> String:
	var cause := _cause(line)
	_last = "" if cause == _last else cause
	return _last

## Hits are praised, long notes disputed, and nobody ever says a word about a miss.
func _cause(line: Dictionary) -> String:
	var good := 0
	for word in line.words:
		var mark: Dictionary = lane.marks.get(word.id, {})
		good += int(mark.get("grade", 0) >= 2)
		if mark and word.to - word.from >= HELD:
			return "long"
	if _handed_over(line):
		return "handoff"
	return "hit" if good * 2 >= line.words.size() else ""

func _handed_over(line: Dictionary) -> bool:
	var next: Dictionary = lane.after if lane.line.get("id") == line.id else lane.line
	if next and next.from < line.to + 1.0:
		return false
	return stage.cast.any(func(i: int) -> bool:
		var other: Lane = stage.lanes[i]
		return other != lane and not other.line.is_empty() and other.line.entry and other.line.from > line.to - 1.0 and other.line.from < line.to + 2.0)

func step(delta: float, seat_: Dictionary, card_: float) -> void:
	seat = seat_
	_fit()
	_ink = Page.deep(lane.color, 0.11)
	var up: bool = not lane.shown.is_empty() and card_ < 0.5
	var ease_ := func(from: float, to: float, speed: float) -> float: return to if absf(to - from) < 0.02 else lerpf(from, to, 1.0 - exp(-delta * speed))
	front = ease_.call(front, 1.0 if up else 0.0, 14.0 if up else 5.0)
	card = ease_.call(card, card_, 7.0)
	quiet = 0.0 if up else quiet + delta
	_points_shown = ease_.call(_points_shown, _points, 5.0)
	_said_shown = ease_.call(_said_shown, _said, 6.0)
	_new *= exp(-delta * 4.0)
	_kick *= exp(-delta * 5.0)
	press *= exp(-delta * 9.0)
	var now := {}
	for line in lane.shown:
		now[line.id] = line
	for id in _votes.keys():
		_votes[id][1] = ease_.call(_votes[id][1], _votes[id][0], 7.0)
		if not now.has(id):
			_votes.erase(id)
	for id in _up:
		if not now.has(id) and stage.bar >= _up[id].to and stage.bar < _up[id].to + 1.0:
			_answer(_up[id])
	_up = now
	_thread.step(delta)
	for r in lane.rows:
		_strips[r].step(delta)
		_low[r] = lerpf(_low[r], _floor(r), 1.0 - exp(-delta * 16.0))
	queue_redraw()

## Where the strip of a row ends: above the line that is in it, or is about to come.
func _floor(r: int) -> float:
	var end: float = seat.box.position.y - position.y + (r + 1) * seat.slot
	for line in lane.lines:
		if line.row == r and stage.bar > line.at - SOON * stage.tempo and stage.bar < line.until:
			return end - titles.lay_out(line, lane, seat.box, seat.px).height - 0.14 * seat.px - 1.45 * seat.small
	return end - 0.3 * seat.small

## The pointer rests beside the post, where nothing is written.
func idle_spot() -> Vector2:
	return position + Vector2(size.x - 3.5 * seat.small, 2.4 * seat.small) if seat else position

# How it looks.

func _left() -> float:
	return seat.box.position.x - position.x

func _paint() -> void:
	if not seat or post < 0:
		return
	if front > 0.02:
		for r in lane.rows:
			var top: float = seat.box.position.y - position.y + r * seat.slot + 0.2 * seat.small
			_strips[r].paint(self, Rect2(_left(), top, size.x, _low[r] - top), clampf(front * 1.5 - 0.5, 0, 1) * (1.0 - _new))
		for line in lane.shown:
			_paint_name(line)
	if front < 0.98:
		_paint_open(clampf(1.0 - front * 1.6, 0, 1))
	_paint_head()

## The small gray line above a lyric: whose it is, and when it comes.
func _paint_name(line: Dictionary) -> void:
	var s: float = seat.small
	var lay := titles.lay_out(line, lane, seat.box, seat.px)
	var top := titles.top_of(line, lane, seat.box, lay, seat.px) - position
	var alpha := front * titles.presence(line, lane, stage)
	if not line.beats:
		var now := float(line == lane.line)
		Mark.arrow(self, Vector2(_left() - 7 * seat.unit, top.y + titles.foot(lay, 0) - 1.6 * seat.unit), seat.unit * (1.0 + 0.25 * _kick * now), Color(Page.ARROW.lerp(lane.color, now), alpha))
	var left := ceili((line.from - stage.bar) / maxf(0.01, stage.tempo))
	var when := " just now" if left <= 0 else " in %d second%s" % [left, "" if left == 1 else "s"]
	var x := type.put(self, singer(line.role), Vector2(_left(), top.y - 0.36 * s), s, Color(_ink, alpha))
	x = type.put(self, when + " [–]", Vector2(x, top.y - 0.36 * s), s, Color(Page.GRAY, alpha))
	if _votes.has(line.id):
		var big := s * (1.12 + 0.2 * _kick)
		x = type.roll(self, _votes[line.id][1], Vector2(x + 0.7 * s, top.y - 0.36 * s), big, Color(_ink, alpha))
		type.put(self, " points", Vector2(x, top.y - 0.36 * s), s, Color(_ink, alpha))

## The thread has the page to itself. Before the first singer the song is the text of the post.
func _paint_open(alpha: float) -> void:
	var s: float = seat.small
	var top: float = seat.head
	if card > 0.01:
		var px: float = 0.8 * seat.px
		var rows := type.wrap(stage.song.title, px, size.x - 1.6 * _left())
		for r in rows.size():
			type.put(self, rows[r], Vector2(_left(), top + (0.95 + 1.15 * r) * px), px, Color(0, 0, 0, alpha * card))
		top += card * (rows.size() * 1.15 + 0.3) * px
		if stage.song.artist:
			type.put(self, stage.song.artist, Vector2(_left(), top + 0.5 * s), 1.2 * s, Color(Page.GRAY, alpha * card))
			top += card * 1.6 * s
	_thread.paint(self, Rect2(_left(), top + 0.3 * s, size.x, size.y - top - 0.9 * s), alpha * (1.0 - _new))

## The bar in the mic's color, and the post with its points and the number of comments.
func _paint_head() -> void:
	var s: float = seat.small
	var tall := 1.72 * s
	draw_set_transform(Vector2.ZERO)
	draw_rect(Rect2(0, 0, size.x, tall), lane.color)
	var x: float = maxf(_left(), Mark.letters(self, type, maxf(0.2 * s, _left() - Mark.SIDE * tall - 0.4 * s), tall) + 0.4 * s)
	x = type.put(self, Copy.SITE, Vector2(x, 1.2 * s), s, Color.BLACK, true) + 0.5 * s
	type.put(self, " | ".join(Page.sections(type, s, size.x - x - 0.5 * s)), Vector2(x, 1.2 * s), s, Color("222222"))
	var shown := 1.0 - _new
	var px := minf(1.45 * s, (size.x - _left() - s) / type.wide(title(), 1.0))
	Mark.arrow(self, Vector2(_left() - 0.9 * s, 3.18 * s), 0.09 * s * (1.0 + 0.35 * _kick), Page.ARROW.lerp(lane.color, clampf(_points - 341, 0, 1)))
	var end := type.put(self, title(), Vector2(_left(), 3.25 * s), px, Color(0, 0, 0, shown))
	var at := Vector2(end + 1.4 * s, 3.25 * s) if seat.wide else Vector2(_left(), 4.5 * s)
	var tone := Color(Page.GRAY.lerp(_ink, clampf(front + _kick, 0, 1)), shown)
	x = type.roll(self, _points_shown, at, s * (1.0 + 0.25 * _kick), tone)
	x = type.put(self, " points", Vector2(x, at.y), s, tone)
	x = type.put(self, " by %s 3 hours ago | " % singer(), Vector2(x, at.y), s, Color(Page.GRAY, shown))
	x = type.roll(self, _said_shown, Vector2(x, at.y), s, Color(Page.GRAY, shown))
	type.put(self, " comments", Vector2(x, at.y), s, Color(Page.GRAY, shown))
