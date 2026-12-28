extends Control
## One mic's browser window: the bar on top, the small print around the titles, the posts below them, and
## the comments that come up while nobody sings here.

const Copy := preload("res://themes/hackernews/copy.gd")
const Type := preload("res://themes/hackernews/type.gd")
const Titles := preload("res://themes/hackernews/titles.gd")
const Mark := preload("res://themes/hackernews/mark.gd")
const Lane := preload("res://core/lane.gd")
const GRAY := Color("828282")
const ARROW := Color("999999")
const BAR := 11.0                         ## The type in the bar, in the page's points.
const RESTING := 0.66                     ## How far the page is zoomed out for the comments.
const MOST := 100000.0                    ## The number in the bar gets close to this and never there: a sixth digit would push "submit" out.

var stage: Node
var type: Type
var titles: Titles
var lane: Lane

var seat := {}
var unit := 5.0                           ## Points of the screen for one of the page.
var front := 0.0                          ## 1 while titles are up, 0 while comments are.
var card := 0.0                           ## 1 while the song itself is the post.
var posts := {}                           ## Line id -> its numbers and small print.
var karma := 1.0
var karma_shown := 1.0
var hand := Vector2.ZERO                  ## The pointer, on the screen.
var sure := 1.0                           ## How much of it there is to see.
var press := 0.0
var _swell := 0.0
var _thread := []
var _next := 0
var _count := 0                           ## Posts that have come and gone.
var _down := 0.0                          ## How many posts the page has moved.
var _down_to := 0.0
var _ink := Color.BLACK

## The mic's color, no lighter than this.
static func deep(color: Color, light: float) -> Color:
	var c := color
	while c.srgb_to_linear().get_luminance() > light:
		c = Color(c.r * 0.97, c.g * 0.97, c.b * 0.97)
	return c

## The sections of the site that fit in the bar. Those in the middle go first, and the first one last.
static func sections(type_: Type, px: float, room: float) -> Array:
	var some := Copy.NAV.duplicate()
	while some and type_.wide(" | ".join(some), px) > room:
		some.pop_at(-2 if some.size() > 2 else -1)
	return some

func _init() -> void:
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	draw.connect(_paint)

func fresh() -> void:
	posts.clear()
	karma = 1.0
	karma_shown = 1.0
	_count = lane.index * 3
	_next = [0, 9, 16, 5][lane.index]
	_down = 0.0
	_down_to = 0.0
	_fill()

func sit(rect: Rect2) -> void:
	var moved := rect.size != size
	position = rect.position
	size = rect.size
	hand = rect.position + rect.size * Vector2(0.6, 0.7)
	if moved:
		_fill()

# What happens.

func post(line: Dictionary) -> Dictionary:
	if not posts.has(line.id):
		posts[line.id] = {points = 1.0, shown = 1.0, said = 0.0, said_shown = 0.0, rank = 0.0, kick = 0.0, who = Copy.PEOPLE[(lane.lines.find(line) * 3 + lane.index) % Copy.PEOPLE.size()], age = 2 + absi(line.id) % 7}
	return posts[line.id]

func voted(mark: Dictionary) -> void:
	var worth := roundf((3.0 + 4.0 * mark.grade) * pow(1.17, minf(mark.streak, 12)))
	karma += roundf(worth * (1.0 - karma / MOST))
	if lane.line:
		var it := post(lane.line)
		it.points += worth
		it.said += 1 + mark.grade + mini(mark.streak, 12) / 4
		it.kick = 1.0
	_swell = 1.0
	if mark.kind == 3 and front > 0.4:
		_down_to += 1.0

func beat(n: int) -> void:
	if front < 0.4:
		if n % 4 == 0:
			_say(false)
		elif n % 4 == 1 and _thread:
			_newest().voted = true
			press = 1.0
	elif lane.count > 0:
		press = 1.0

func step(delta: float, seat_: Dictionary, card_: float) -> void:
	seat = seat_
	_ink = deep(lane.color, 0.17)
	var up: bool = not lane.shown.is_empty() and card_ < 0.5
	var ease_ := func(from: float, to: float, speed: float) -> float: return to if absf(to - from) < 0.02 else lerpf(from, to, 1.0 - exp(-delta * speed))
	front = ease_.call(front, 1.0 if up else 0.0, 13.0 if up else 6.0)
	card = ease_.call(card, card_, 7.0)
	unit = ease_.call(unit, seat.unit * (1.0 if up else RESTING), 7.0)
	karma_shown = ease_.call(karma_shown, karma, 4.0)
	_down = ease_.call(_down, _down_to, 5.0)
	_swell *= exp(-delta * 5.0)
	press *= exp(-delta * 9.0)
	var live := {}
	var now: int = lane.shown.find(lane.line)
	for n in lane.shown.size():
		var line: Dictionary = lane.shown[n]
		var it := post(line)
		live[line.id] = it
		var rank := float(clampi(n - maxi(now, 0) + 1, 1, 9))
		it.rank = rank if it.rank == 0.0 else ease_.call(it.rank, rank, 9.0)
		it.shown = ease_.call(it.shown, it.points, 6.0)
		it.said_shown = ease_.call(it.said_shown, it.said, 5.0)
		it.kick *= exp(-delta * 5.0)
	posts = live
	_settle(delta)
	queue_redraw()

# The comments.

func _fill() -> void:
	_thread.clear()
	for n in 7:
		_say(true)
	_settle(9.0)

## One more comment: on top, or under the one that it answers.
func _say(quick: bool) -> void:
	if not seat:
		return
	var it: Array = Copy.COMMENTS[_next % Copy.COMMENTS.size()]
	_next += 1
	var u: float = seat.unit * RESTING
	var room := size.x / u
	var inset: float = it[0] * (40.0 if room > 340 else 22.0)
	var said := {who = Copy.PEOPLE[_next * 3 % Copy.PEOPLE.size()], inset = inset, rows = type.wrap(it[1], 12, room - inset - 36), age = 9.0 if quick else 0.0, y = 0.0, voted = false, ago = 2 + _next % 5}
	said.tall = 34.0 + 15.0 * said.rows.size()
	var at := 0
	if it[0] > 0 and _thread:
		at = _thread.find(_newest()) + 1
	said.y = _thread[at - 1].y + _thread[at - 1].tall if at > 0 else 0.0
	said.turn = _next
	_thread.insert(at, said)

func _newest() -> Dictionary:
	return _thread.reduce(func(a, b): return a if a.turn > b.turn else b)

func _settle(delta: float) -> void:
	var y := 0.0
	for it in _thread:
		it.y = lerpf(it.y, y, 1.0 - exp(-delta * 9.0))
		it.age += delta
		y += it.tall
	while _thread and _thread[-1].y * RESTING * seat.unit > size.y:
		_thread.pop_back()

## Where the pointer goes while nobody sings: to the vote arrow of the newest comment.
func idle_spot() -> Vector2:
	if not _thread:
		return position + size * Vector2(0.6, 0.7)
	var it := _newest()
	return position + (Vector2(20 + it.inset, _thread_top() + it.y + 9) * unit).min(size - Vector2(14, 24) * unit)

func _thread_top() -> float:
	return 34.0 + card * (_card_rows().size() * 15.5 + 24.0)

func _card_rows() -> Array[String]:
	return type.wrap(stage.song.title, 40.0 / 3, size.x / (seat.unit * RESTING) - 31)

# How it looks.

func _paint() -> void:
	if not seat:
		return
	if front > 0.02:
		_paint_list()
		_paint_small_print()
	if front < 0.98:
		_paint_thread()
	_paint_bar()

## The bar with the site's name, in the mic's color. Every beat another section is the one in white.
func _paint_bar() -> void:
	var still := minf(unit, seat.bar)
	var u: float = still * (1.0 + 0.022 * stage.thump)
	var px := BAR * u
	var foot := 16 * u
	draw_set_transform(Vector2.ZERO)
	draw_rect(Rect2(0, 0, size.x, 24 * u), lane.color)
	var x: float = Mark.letters(self, type, 2.5 * u, 24 * u) + 4 * u
	x = type.put(self, Copy.SITE, Vector2(x, foot), px, Color.BLACK, true) + 4 * u
	var room: float = size.x / (1.022 * still) - x / u - 6 - 1.05 * (type.wide("()", BAR) + type.count_wide(karma_shown, BAR))   # In the page's points.
	var you := 1.05 * type.wide("you ", BAR)
	var some := sections(type, BAR, room - you)
	var more := sections(type, BAR, room)
	var named := not some.is_empty() and some.size() >= mini(2, more.size())   # Only the first and the last section take the place of "you".
	some = some if named else more
	for n in some.size():
		if n > 0:
			x = type.put(self, " | ", Vector2(x, foot), px, Color("222222"))
		var on: bool = stage.rate > 0 and posmod(int(floor(stage.beat)), some.size()) == n
		x = type.put(self, some[n], Vector2(x, foot), px, Color.BLACK.lerp(Color.WHITE, stage.pulse if on else 0.0))
	var big := px * (1.0 + 0.05 * _swell)
	var before := "you (" if named else "("
	var at: float = size.x - 3 * u - type.wide(before + ")", big) - type.count_wide(karma_shown, big)
	at = type.put(self, before, Vector2(at, foot), big, Color.BLACK)
	at = type.roll(self, karma_shown, Vector2(at, foot), big, Color.BLACK, 0.10 * stage.pulse * front)
	type.put(self, ")", Vector2(at, foot), big, Color.BLACK)

## Rank, vote arrow, points and comments of every title that is up.
func _paint_small_print() -> void:
	var u: float = seat.unit
	for line in lane.shown:
		var it: Dictionary = posts.get(line.id, {})
		if not it:
			continue
		var lay: Dictionary = titles.lay_out(line, lane, seat.box, seat.px)
		var top: Vector2 = titles.top_of(line, lane, seat.box, lay, seat.px) - position
		var alpha: float = front * titles.presence(line, lane, stage)
		var first: float = top.y + titles.foot(lay, 0)
		var on: float = clampf(2.0 - it.rank, 0, 1)
		var tone := GRAY.lerp(_ink, on)
		var x := 13 * u - type.wide("1.", seat.px)
		x = type.roll(self, it.rank, Vector2(x, first), seat.px, Color(tone, alpha))
		type.put(self, ".", Vector2(x, first), seat.px, Color(tone, alpha))
		if not line.beats:
			Mark.arrow(self, Vector2(20 * u, first - 1.6 * u), u * (1.0 + 0.35 * it.kick), Color(ARROW.lerp(lane.color, clampf(it.points - 1, 0, 1)), alpha))
		var low: float = top.y + titles.foot(lay, lay.rows - 1)
		var slot: float = top.y + seat.slot
		var foot := minf(low + 13.8 * u, slot - 1.2 * u)
		var high := foot - low - 3.4 * u   # From the selection down to where the small print stands.
		if high > 6 * u:   # Where it is tight, only the title that is sung has any.
			_paint_points(it, Vector2(27 * u, foot), u, high, alpha * lerpf(smoothstep(7.5, 9.0, high / u), 1.0, on), on)

func _paint_points(it: Dictionary, at: Vector2, u: float, high: float, alpha: float, on: float) -> void:
	var px := 28.0 / 3 * u
	var big: float = px * (1.0 + 0.10 * clampf(log(it.shown) / log(10) - 1, 0, 4) + 0.22 * it.kick)   # A large number is set larger.
	big = minf(big, maxf(px, high / Type.CAPS))
	var tone := Color(GRAY.lerp(_ink, on * clampf(it.points / 40.0, 0, 1)), alpha * lerpf(0.7, 1.0, on))
	var gray := Color(GRAY, alpha * lerpf(0.7, 1.0, on))
	var x: float = type.roll(self, it.shown, at, big, tone, 0.12 * stage.pulse * on)
	x = type.put(self, " point" if it.shown < 1.5 else " points", Vector2(x, at.y), px, tone)
	var left := size.x - 4 * u - type.wide(" | 0000 comments", px)
	for more in [" by " + it.who, " %d minutes ago" % it.age, " | hide"]:
		if x + type.wide(more, px) < left:
			x = type.put(self, more, Vector2(x, at.y), px, gray)
	x = type.put(self, " | ", Vector2(x, at.y), px, gray)
	if it.said_shown < 1:
		type.put(self, "discuss", Vector2(x, at.y), px, gray)
	else:
		x = type.roll(self, it.said_shown, Vector2(x, at.y), px, gray)
		type.put(self, " comments", Vector2(x, at.y), px, gray)

## The rest of the page: titles that somebody has read already, so they are gray.
func _paint_list() -> void:
	var u: float = seat.unit
	var top: float = seat.box.end.y - position.y
	var y := top + (1.0 - front) * size.y * 0.3
	var n := int(_down)
	y -= (_down - n) * _tall(n)
	while y < size.y:
		var it := _read(n)
		var rows := _title_rows(n)
		var alpha := 0.62 * clampf(front * 1.6 - 0.6, 0, 1) * clampf((y - top) / (5 * u) + 1.0, 0, 1)
		var foot := y + 14.7 * u
		var rank := "%d." % (lane.rows + 1 + n)
		type.put(self, rank, Vector2(maxf(0.0, 13 * u - type.wide(rank, 40.0 / 3 * u)), foot), 40.0 / 3 * u, Color(GRAY, alpha))
		Mark.arrow(self, Vector2(20 * u, foot - 1.6 * u), u, Color(ARROW, alpha))
		for row in rows:
			var x := type.put(self, row, Vector2(27 * u, foot), 40.0 / 3 * u, Color(GRAY, alpha))
			if row == rows[-1] and x + type.wide(it[1], 32.0 / 3 * u) < size.x:
				type.put(self, it[1], Vector2(x, foot), 32.0 / 3 * u, Color(GRAY, alpha))
			foot += 15 * u
		var points := absi((it[0] + str(n)).hash()) % 400 + 12 + int(stage.bar + 64)
		type.put(self, "%d points by %s | %d comments" % [points, Copy.PEOPLE[(n * 3 + _count) % Copy.PEOPLE.size()], points / 3], Vector2(27 * u, foot - 1.2 * u), 28.0 / 3 * u, Color(GRAY, alpha))
		y += _tall(n)
		n += 1

func _read(n: int) -> Array:
	return Copy.POSTS[(n + _count) % Copy.POSTS.size()]

func _title_rows(n: int) -> Array[String]:
	return type.wrap(_read(n)[0], 40.0 / 3, size.x / seat.unit - 31)

func _tall(n: int) -> float:
	return (21 + 15 * _title_rows(n).size()) * seat.unit

func _paint_thread() -> void:
	var u: float = unit * (1.0 + 0.008 * stage.thump)
	var alpha := clampf(1.0 - front * 1.6, 0, 1)
	var push := -front * front * size.y
	var top := _thread_top()
	if card > 0.01:
		_paint_card(u, push, alpha * card)
	for it in _thread:
		var y: float = (top + it.y) * u + push
		if y > size.y or alpha <= 0:
			continue
		var x: float = (14 + it.inset) * u
		var shown := alpha * clampf(it.age * 6, 0, 1)
		Mark.arrow(self, Vector2(x + 6 * u, y + 13 * u), u, Color(lane.color.darkened(0.1) if it.voted else ARROW, shown))
		var head := "%s %d minutes ago [–]" % [it.who, it.ago]
		if x + 14 * u + type.wide(head, 32.0 / 3 * u) > size.x:
			head = it.who
		type.put(self, head, Vector2(x + 14 * u, y + 13.4 * u), 32.0 / 3 * u, Color(GRAY, shown))
		var tone := Color(Copy.GRAYS[clampi(int(it.age * 14), 0, 9)])
		for r in it.rows.size():
			type.put(self, it.rows[r], Vector2(x + 14 * u, y + (32 + 15 * r) * u), 12 * u, Color(tone, shown))

## Before the first singer and in long breaks the song is the post.
func _paint_card(u: float, push: float, alpha: float) -> void:
	var foot := 48.7 * u + push
	type.put(self, "1.", Vector2(13 * u - type.wide("1.", 40.0 / 3 * u), foot), 40.0 / 3 * u, Color(GRAY, alpha))
	Mark.arrow(self, Vector2(20 * u, foot - 1.6 * u), u, Color(ARROW, alpha))
	var x := 0.0
	for row in _card_rows():
		x = type.put(self, row, Vector2(27 * u, foot), 40.0 / 3 * u, Color(0, 0, 0, alpha))
		foot += 15.5 * u
	if stage.song.artist and x + type.wide(" (%s)" % stage.song.artist, 32.0 / 3 * u) < size.x:
		type.put(self, " (%s)" % stage.song.artist, Vector2(x, foot - 15.5 * u), 32.0 / 3 * u, Color(GRAY, alpha))
	x = type.roll(self, karma_shown, Vector2(27 * u, foot - 1.7 * u), 28.0 / 3 * u, Color(GRAY, alpha))
	type.put(self, "%s | %d comments" % [" point" if karma_shown < 1.5 else " points", _next + 40], Vector2(x, foot - 1.7 * u), 28.0 / 3 * u, Color(GRAY, alpha))
