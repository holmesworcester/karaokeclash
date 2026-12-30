extends Control
## One mic's window. At rest it is a small browser with the front page in it, which somebody scrolls through.
## When words come, a page in very large type loads over it, from the top and in strips: the head with its
## dancing topics, a story for every line of the song, a comment that is voted up with every hit, and the
## microphone, which arrives as an old picture did, in four passes, one for each beat of the count.

const Lane := preload("res://core/lane.gd")
const Ink := preload("res://themes/slashdot/ink.gd")
const Page := preload("res://themes/slashdot/page.gd")
const Posts := preload("res://themes/slashdot/posts.gd")
const TURNS := [-30, -25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25, 30, 45, 60, 75, 90, 105, 120, 135, 150, 165, 180, 195, 210, 225, 240, 255, 270, 285, 300, 315]
const STRIPS := 9
const ARROW := ["X..........", "XX.........", "XoX........", "XooX.......", "XoooX......", "XooooX.....", "XoooooX....", "XooooooX...", "XoooooooX..", "XooooooooX.", "XoooooXXXXX", "XooXooX....", "XoX.XooX...", "XX..XooX...", "X....XooX..", ".....XooX..", "......XX..."]

var stage: Node
var lane: Lane
var ink: Ink
var wide: int
var high: int
var large: bool
var px: int

var head: int               ## Of the page in large type: its head, its foot, and the column on the right.
var foot: int
var side: int
var slot := 1               ## How high the room for a line and its story is.
var rows := 0

var rest: Control
var view: Control
var page: Page
var gifs: Control           ## The topics, on the page.
var frame: Control
var busy: Control
var big: Control
var still: Control
var links: Control
var base: Control
var live: Control
var bars: Control           ## The bars of the lines, from the first moment on, while the page still loads around them.
var tales := []             ## For each row: {clip, text, id, tall, story}.

var singing := false        ## Which of the two pages is wanted, and
var loaded := 1.0           ## how much of it is there.
var idle := 9.0
var scroll := 0.0
var pace := 0.0
var goal := 0.0
var mouse := Vector2(60, 60)
var aim := Vector2(60, 60)
var click := 9.0
var pressed := -1
var story := 0
var posters := []           ## Who posts in this window.
var said := []              ## The comments that fit into this window.
var reply := 0
var score := 1
var bump := 9.0
var old_reply := 0
var slide := 9.0            ## Since another comment came up.
var hits := 0
var shown_hits := 0.0
var spin := 9.0
var spin_way := 1
var topics := 0             ## Which pictures stand in the head.
var hop := 9.0
var votes := []             ## Points on their way from a word to the comment: {from, age}.
var notes := []
var voice := 0.0
var poll := [0.38, 0.61, 0.17, 0.82, 0.47]

func _init(stage_: Node, lane_: Lane, where: Rect2, first: int, window: int) -> void:
	stage = stage_
	lane = lane_
	ink = Ink.new(lane.color)
	position = where.position
	size = where.size
	wide = int(size.x)
	high = int(size.y)
	large = high >= 200 and wide >= 330
	px = 12 if large else 10
	story = first
	posters = Posts.posters(window, first)
	reply = first
	topics = first
	hits = 1200 + first * 137
	shown_hits = hits
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	head = 46 if large else 23
	foot = 30 if large else 12
	side = 96 if large else (74 if wide > 330 else 41)
	said = Posts.REPLIES.filter(func(it): return Ink.wide("%s (Score:5, %s)" % it, Ink.BOLD, px) < wide - _counter() - 12)
	rest = _sheet()
	Ink.layer(rest, func(c): Ink.fill(c, 0, 0, wide, high, ink.page))
	view = _sheet(rest)
	page = Page.new(view, ink, wide - _thumb() - 1, large, posters)
	page.turn_to(first)
	gifs = Ink.layer(page.node, _gifs)
	frame = Ink.layer(rest, _frame)
	busy = Ink.layer(rest, _busy)
	big = _sheet()
	still = Ink.layer(big, _still)
	var asks := _sheet(big)
	asks.position = Vector2(wide - side + 1, head + px + 7)
	asks.size = Vector2(side, high - foot - asks.position.y)
	links = Ink.layer(asks, _links)
	base = Ink.layer(big, _foot, true)
	base.position.y = high - foot
	base.size = Vector2(wide, foot)
	live = Ink.layer(big, _live)
	bars = Ink.layer(self, _bars)
	big.visible = false
	view.position = Vector2(0, _tools())
	view.size = Vector2(wide - _thumb(), high - _tools() - _status())

func _sheet(home: Node = self) -> Control:
	var it := Control.new()
	it.clip_contents = true
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	it.size = size
	home.add_child(it)
	return it

func _tools() -> int: return 72 if large else 33
func _status() -> int: return 15 if large else 12
func _thumb() -> int: return 12 if large else 9
func _step() -> int: return px + (3 if large else 1)
func _counter() -> int: return 70 if large else 46

## Room for the words, in the dots of the whole screen.
func room() -> Rect2:
	var edge := 8 if large else 5
	return Rect2(position + Vector2(edge, head + 1), Vector2(wide - side - edge - 3, slot * rows))

func set_rows(n: int) -> void:
	if n == rows:
		return
	rows = n
	slot = (high - head - foot - 1) / rows
	for it in tales:
		it.clip.queue_free()
	tales.clear()
	for r in rows:
		var clip := _sheet(big)
		clip.position = Vector2(0, head + 1 + r * slot)
		clip.size = Vector2(wide - side, slot)
		var it := {clip = clip, id = -1, tall = 0.0, story = story + r, on = 0.0}
		it.text = Ink.layer(clip, _tale.bind(it))
		tales.append(it)
	big.move_child(base, -1)
	big.move_child(live, -1)
	still.queue_redraw()

# What happens

func step(delta: float) -> void:
	set_rows(lane.rows)
	var words: bool = not lane.shown.is_empty() or (lane.line and lane.line.at - stage.bar < 0.4)
	idle = 0.0 if words else idle + delta
	if singing != (idle < 1.2):
		singing = not singing
		loaded = 0.0
		move_child(big if singing else rest, -1)
		move_child(bars, -1)
		if not singing:
			_reload()
	loaded = minf(1.0, loaded + delta / (0.3 if singing else 1.1))
	var top := big if singing else rest
	var under := rest if singing else big
	top.size.y = ceilf(ceilf(loaded * STRIPS) * high / STRIPS)
	top.visible = true
	under.size.y = high
	under.visible = loaded < 1.0
	bars.visible = singing and loaded < 1.0
	for clock in ["click", "bump", "slide", "spin", "hop"]:
		set(clock, get(clock) + delta)
	voice = lerpf(voice, clampf(lane.voice.get("voice", 0.0) * 1.25, 0, 1) if lane.state == Lane.SING else 0.0, 1 - exp(-delta * 18))
	shown_hits = move_toward(shown_hits, hits, delta * maxf(6.0, (hits - shown_hits) * 5))
	for it in votes:
		it.age += delta
		if it.age >= 0.42 and not it.done:
			it.done = true
			_vote()
	votes = votes.filter(func(it): return it.age < 0.45)
	if rest.visible:
		_read(delta)
		busy.queue_redraw()
		if scroll < 64:
			gifs.queue_redraw()
	if big.visible:
		var turn: float = stage.bar + lane.index * 0.25
		links.position.y = -roundf(_step() * fposmod(floorf(turn) + Ink.back(fposmod(turn, 1.0) / 0.2), Posts.ASK.size()))
		_follow_lines(delta)
		_sing_notes(delta)
		base.queue_redraw()
		live.queue_redraw()
		bars.queue_redraw()

## A new front page, from its top.
func _reload() -> void:
	story += 1
	page.turn_to(story)
	scroll = 0
	pace = 0
	goal = 0
	pressed = 3
	click = 0

## Somebody scrolls and points at links.
func _read(delta: float) -> void:
	pace += ((goal - scroll) * 130.0 - pace * 17.0) * delta
	scroll += pace * delta
	page.node.position.y = -roundf(scroll)
	mouse = mouse.lerp(aim, 1 - exp(-delta * 6))
	for n in poll.size():
		var level: float = [stage.music[0], stage.music[1], stage.music[2], stage.music[3], stage.pulse][n]
		poll[n] = lerpf(poll[n], clampf(0.16 + 0.11 * n + 0.8 * level * (0.6 + 0.4 * stage.pulse), 0.08, 1.0), 1 - exp(-delta * 10))

## On every beat. The page moves on by a notch with every bar, as under a wheel.
func on_beat(beat: int) -> void:
	hop = 0.0
	if singing or loaded < 1.0:
		return
	if posmod(beat, 4) == 0:
		goal += 26 if large else 17
		pressed = -1
		if goal > page.tall - view.size.y * 0.8:
			loaded = 0.0
			_reload()
	elif posmod(beat, 8) == 2:
		var near := page.spots.filter(func(it): return it.y > goal + 6 and it.y < goal + view.size.y - 14 and it.x < wide - 24)
		if near:
			aim = view.position + near[posmod(beat * 7 + story, near.size())] - Vector2(0, goal)
	elif posmod(beat, 8) == 6:
		click = 0.0

## Which line has which row, and how high its title is.
func _follow_lines(delta: float) -> void:
	for r in tales.size():
		var it: Dictionary = tales[r]
		var line := {}
		for other in lane.lines:
			if other.row == r and stage.bar < other.until and stage.bar > other.at - 0.12:
				line = other
				break
		# One dot of the page always shows between two titles.
		var want: float = minf(stage.theme.title_height(lane, line), slot - 1) if line else 0.0
		var near := 1.0 if line and line.id == lane.line.get("id") else 0.0
		if line and line.id != it.id:
			if it.id < 0 and stage.bar > line.at:   # The window is new, but its words are not.
				it.tall = want
				it.on = near
			it.id = line.id
			it.story += rows
			it.text.queue_redraw()
		it.line = line
		it.tall = lerpf(it.tall, want, 1 - exp(-delta * (30.0 if want > it.tall else 9.0)))
		if absf(it.tall - want) < 0.6:
			it.tall = want
		it.on = lerpf(it.on, near, 0.2)
		it.text.position.y = roundf(it.tall)
		# Only whole lines of the story show.
		var step_ := px + (2 if large else 1)
		it.clip.size.y = roundf(it.tall) + 4 + floorf(maxf(0, slot - it.tall - 5) / step_) * step_

func _sing_notes(delta: float) -> void:
	for it in notes:
		it.age += delta
	notes = notes.filter(func(it): return it.age < 1.5)
	if voice > 0.25 and (not notes or notes[-1].age > 0.42 - 0.24 * voice):
		notes.append({age = 0.0, x = randf_range(-0.5, 0.5), kind = randi() % 2})

func hit(mark: Dictionary, from: Vector2) -> void:
	match mark.kind:
		0, 1, 2:
			hits += 10 + 7 * mark.grade
			votes.append({from = Vector2(wide - side + 6, clampf(from.y - position.y, head, high - foot)), age = 0.0, done = false})
		3:
			hits += 256 * mark.grade
			spin = 0.0
			topics += 1
			spin_way = -spin_way
			_next_reply()

## A point for the comment. Votes only ever go up.
func _vote() -> void:
	bump = 0.0
	if score >= 5:
		_next_reply()
	score += 1

func _next_reply() -> void:
	old_reply = reply
	reply += 1
	score = 1
	slide = 0.0

# What one sees at rest

func _frame(c: Control) -> void:
	var title := 15 if large else 12
	ink.bevel(c, 0, 0, wide, title, ink.bar)
	var name_ := "Slashdot: News for throats" + (", stuff that carries" if wide > 300 else "")
	Ink.type(c, name_, (wide - Ink.wide(name_, Ink.BOLD, px)) / 2, title - (4 if large else 3), Ink.BOLD, px, Color.WHITE)
	var y := (title - 1) / 2.0
	for x in [y + 1, wide - y - 2, wide - 3.2 * y - 2, wide - 5.4 * y - 2]:
		c.draw_circle(Vector2(roundf(x), roundf(y)), y - 1, Color.BLACK)
		c.draw_circle(Vector2(roundf(x) - 0.5, roundf(y) - 0.5), y - 2.2, ink.face_)
		Ink.fill(c, roundf(x) - 1, roundf(y) - 1, 3, 2, Color.BLACK)
	ink.bevel(c, 0, title, wide, _tools() - title, ink.mid)
	var cell := 28 if large else 17
	var labels := ["Back", "Forward", "Home", "Reload", "Stop", "Font+"]
	for n in 6:
		var spot := _button(n)
		if large:
			Ink.type(c, labels[n], spot.x + (cell - Ink.wide(labels[n], Ink.BOLD, 10)) / 2, spot.y + cell + 8, Ink.BOLD, 10, Color.WHITE)
	# The address.
	var x := 34 if large else 120
	var line := Rect2(x, 55, wide - x - 5, 15) if large else Rect2(x, title + 3, wide - x - 27, 14)
	if large:
		Ink.type(c, "Site:", 5, line.position.y + 11, Ink.PLAIN, 12, Color.BLACK)
	ink.bevel(c, line.position.x, line.position.y, line.size.x, line.size.y, Color.WHITE.lerp(ink.page, 0.4), false)
	Ink.type(c, "http://slashdot.org/", line.position.x + 4, line.position.y + (11 if large else 10), Ink.PLAIN, px, Color.BLACK)
	# The rail of the scroll bar, and the line of news below.
	Ink.checks(c, wide - _thumb(), _tools(), _thumb(), view.size.y, ink.light, ink.mid)
	ink.bevel(c, 0, high - _status(), wide, _status(), ink.face_)
	ink.bevel(c, 2, high - _status() + 2, wide * 0.62, _status() - 3, ink.face_, false)
	ink.bevel(c, wide * 0.62 + 4, high - _status() + 2, wide * 0.38 - 6, _status() - 3, ink.face_, false)

func _gifs(c: Control) -> void:
	_topics(c, 58 if large else 31, wide - _thumb(), 0.0)

func _button(n: int) -> Vector2:
	return Vector2(6 + n * 38 + (10 if n > 2 else 0), 17) if large else Vector2(3 + n * 19 + (2 if n > 2 else 0), 14)

func _busy(c: Control) -> void:
	var cell := Vector2(28, 28) if large else Vector2(17, 17)
	for n in 6:
		ink.clip(c, "tools-l" if large else "tools-s", cell, n, _button(n) + Vector2.ONE * float(n == pressed and click < 0.5))
	# The globe turns with the beat, and faster while something loads.
	var globe := 40 if large else 20
	var turn := int(fposmod((stage.beat + 0.15 * sin(TAU * stage.beat)) * (3.0 if loaded >= 1 else 12.0), 12.0))
	ink.clip(c, "globe-l" if large else "globe-s", Vector2(globe, globe), turn, Vector2(wide - globe - 4, 16 if large else 12))
	var rail := view.size.y
	var long := maxf(12, rail * rail / page.tall)
	var y := _tools() + clampf(scroll / maxf(1, page.tall - rail), 0, 1) * (rail - long)
	ink.bevel(c, wide - _thumb(), y, _thumb(), long, ink.face_)
	for n in page.bars.size():
		var bar: Rect2 = page.bars[n]
		var at := bar.position.y + _tools() - roundf(scroll)
		if at > _tools() and at < high - _status() - 8:
			Ink.fill(c, bar.position.x, at, bar.size.x * poll[n], bar.size.y, ink.bar)
			Ink.fill(c, bar.position.x, at, bar.size.x * poll[n], 1, ink.pale)
	var news := "Document: Done" if loaded >= 1 else "Document: %d%% of 48K" % int(loaded * 100)
	if loaded >= 1 and mouse.distance_to(aim) < 4 and int(stage.beat) % 8 in [4, 5, 6, 7]:
		news = ("http://" if large else "") + "slashdot.org/~%s" % posters[story % posters.size()]
	Ink.type(c, news, 6, high - 3, Ink.PLAIN, px, Color.BLACK)
	Ink.type(c, "%d hits" % int(shown_hits), wide * 0.62 + 8, high - 3, Ink.PLAIN, px, Color.BLACK)
	if click < 0.25:
		var r := roundf(3 + click * 40)
		for k in 8:
			var spot := mouse + Vector2.from_angle(k * TAU / 8) * r
			Ink.fill(c, spot.x, spot.y, 2, 2, ink.bar)
	_arrow(c, mouse + Vector2.ONE * float(click < 0.12))

static func _arrow(c: Control, at: Vector2) -> void:
	for y in ARROW.size():
		for x in 11:
			if ARROW[y][x] != ".":
				Ink.fill(c, roundf(at.x) + x, roundf(at.y) + y, 1, 1, Color.BLACK if ARROW[y][x] == "X" else Color.WHITE)

# What one sees while somebody sings

func _still(c: Control) -> void:
	Ink.fill(c, 0, 0, wide, high, ink.page)
	var x := wide - side
	Ink.fill(c, x + 1, head, side, high, ink.box)
	Ink.fill(c, x + 1, head + 1, side, px + 5, ink.bar)
	Ink.type(c, "Ask Slashdot", x + 4, head + px + 2, Ink.BOLD, px + (2 if large else 0), Color.WHITE)

## Links that move up by one with every bar.
func _links(c: Control) -> void:
	if side < 50:
		return   # There is room for the microphone and no more.
	for n in Posts.ASK.size() * 2:
		var y := (n + 1) * _step()
		Ink.type(c, "· " + Posts.ASK[n % Posts.ASK.size()], 4, y, Ink.PLAIN, px, ink.link)
		Ink.fill(c, 10, y + 1, side, 1, ink.link)

## The story under a title.
func _tale(c: Control, it: Dictionary) -> void:
	var tale: Dictionary = Posts.STORIES[it.story % Posts.STORIES.size()]
	var body := RegEx.create_from_string("[\\[\\]{}*]").sub(tale.body, "", true)
	var y := px + 1
	var room := wide - side - 12
	for part in [["Posted by %s on %s" % [posters[it.story % posters.size()], Posts.date(it.story)], Ink.BOLD], ["from the %s dept." % tale.dept, Ink.BOLD], [body, Ink.PLAIN]]:
		for row in Page._break(part[0], part[1], px, room):
			if y > slot:
				return
			Ink.type(c, row, 6, y, part[1], px, Color.BLACK)
			y += px + (2 if large else 1)

func _live(c: Control) -> void:
	_head(c)
	_bars(c)
	_mic(c)
	for it in votes:
		var t: float = clampf(it.age / 0.42, 0, 1)
		var at: Vector2 = it.from.lerp(Vector2(wide - side - 12, high - foot), t * t) + Vector2(sin(PI * t) * side * 0.3, 0)
		ink.bevel(c, at.x - 8, at.y - 6, 19 if large else 15, 13 if large else 11, ink.pale)
		Ink.type(c, "+1", at.x - 5, at.y + (4 if large else 3), Ink.BOLD, px, ink.deep)

func _bars(c: Control) -> void:
	for it in tales:
		if it.tall >= 1:
			Ink.title_bar(c, 0, it.clip.position.y, wide - side, roundf(it.tall), 10 if large else 7, ink.dim.lerp(ink.bar, snappedf(it.on, 0.25)))

## The pictures beside the name of the site. They hop on the beat as far as `heat` goes.
func _topics(c: Control, floor_: int, right: int, heat: float) -> void:
	var cell := 52 if large else 26
	var step_ := cell + (6 if large else 1)
	var from := Ink.wide("Slashdot", Ink.LOGO, 41 if large else 21) + (34 if large else 18)
	for n in maxi(1, (right - from) / step_):
		# After a good line each of them comes down as another one.
		var kind := posmod(n * 3 + topics - int(spin < n * 0.07 + 0.2), 8)
		var beat: float = stage.beat + n * 0.5
		var up := absf(sin(PI * beat)) * heat * (9 if large else 4)
		if spin < 0.8:   # It goes through the row like a wave.
			up += sin(PI * clampf((spin - n * 0.07) / 0.4, 0, 1)) * (22 if large else 11)
		ink.clip(c, "icons-l" if large else "icons-s", Vector2(cell, cell), kind * 8 + int(fposmod(beat / 2, 1.0) * 8), Vector2(from + n * step_, floor_ - cell - up))

func _head(c: Control) -> void:
	Ink.fill(c, 0, 0, wide, head, ink.page)
	_topics(c, head + 3, wide - (0 if large else side - 18), lane.heat)
	c.draw_set_transform(Vector2(0, head - 46 if large else head - 24))
	Page.head(c, ink, 0, wide, large, false)
	c.draw_set_transform(Vector2.ZERO)

func _foot(c: Control) -> void:
	var y := 0 if large else -1
	ink.bevel(c, 0, 0, wide, foot, ink.box)
	var room := wide - _counter() - 4
	if lane.state == Lane.COUNT or lane.state == Lane.READY:
		# The page still loads: a block for every beat of the count.
		var there := (4 - lane.count + lane.into) if lane.count > 0 else 0.0
		Ink.type(c, "Document: %d%%" % int(there * 25), 5, y + px, Ink.BOLD, px, Color.BLACK)
		var x := 100 if large else 84
		var each := (room - x) / 4 - 2
		for n in 4:
			ink.bevel(c, x + n * (each + 2), 2, each, foot - 4, ink.mid, false)
			Ink.fill(c, x + n * (each + 2) + 1, 3, (each - 2) * clampf(there - n, 0, 1), foot - 6, ink.bar)
	else:
		var up := roundf((1 - Ink.ease_(slide / 0.22)) * foot)
		_reply(c, reply, score, y + up)
		if up > 0:
			_reply(c, old_reply, 5, y + up - foot)
	# The counter that every page had.
	var digits := str(int(shown_hits)).lpad(6, "0")
	var w := 11 if large else 7
	var h := 16 if large else 10
	for n in 6:
		var at := wide - (6 - n) * w - 3
		Ink.fill(c, at, (foot - h) / 2, w - 1, h, Color.BLACK)
		Ink.type(c, digits[n], at + 1, (foot - h) / 2 + h - (3 if large else 1), Ink.BOLD, 15 if large else 10, ink.pale)

func _reply(c: Control, n: int, points: int, y: float) -> void:
	if said.is_empty():
		return
	var it: Array = said[n % said.size()]
	var jump := roundf(3 * exp(-bump * 12))
	var text: String = it[0]
	var x := 5 + Ink.wide(text + " ", Ink.BOLD, px)
	Ink.type(c, text, 5, y + px, Ink.BOLD, px, ink.link)
	Ink.type(c, "(Score:%d%s)" % [points, ", " + it[1] if points > 1 else ""], x, y + px - jump, Ink.BOLD, px, Color.BLACK)
	if large:
		Ink.type(c, "by %s on %s" % [Posts.PEOPLE[n % Posts.PEOPLE.size()], Posts.date(n)], 5, y + 25, Ink.PLAIN, 11, Color.BLACK)

## The microphone: a sharp picture while somebody sings, stripes that get finer before that.
func _mic(c: Control) -> void:
	var name_ := "mic-l" if large else "mic-s"
	var cell := 256 if large else 118
	var half := cell * 0.475
	var stand := Vector2(wide - side / 2.0 + (1 if large else -1), high - foot + (3 if large else 2))
	var into := fposmod(stage.beat, 1.0)
	var side_ := 1.0 if posmod(int(floorf(stage.beat)), 2) else -1.0
	# It leans away from the words, not over them.
	var lean := lane.heat * (8.0 * lerpf(-side_, side_, Ink.back(into / 0.42)) - 2.0) if lane.state == Lane.SING else 0.0
	var up := absf(sin(PI * stage.beat)) * lane.heat * (7 if large else 4) + voice * (6 if large else 3) if lane.state == Lane.SING else 0.0
	if spin < 0.75:
		var t := Ink.ease_(spin / 0.75)
		lean += spin_way * 360.0 * t
		up += sin(PI * t) * high * 0.10
	var angle := fposmod(lean + 180, 360) - 180
	var n := _turn(angle)
	var shown: float = TURNS[n]
	var middle := stand + Vector2(0, -half - up) + Vector2(-sin(deg_to_rad(shown)), -cos(deg_to_rad(shown)) + 1) * half * (0.0 if spin < 0.75 else 1.0)
	middle.x += _clear(middle.x, deg_to_rad(shown), half)
	var corner := middle - Vector2(cell, cell) / 2
	for it in notes:
		var t: float = it.age / 1.5
		_note(c, Vector2(stand.x + it.x * side * 0.9 + 3 * sin(it.age * 7), stand.y - half * 1.7 - t * high * 0.5), it.kind)
	if lane.state == Lane.SING or lane.state == Lane.REST:
		ink.clip(c, name_, Vector2(cell, cell), n, corner)
		return
	var sheet := Ink.art(name_)
	var from := Vector2(n % 8, n / 8) * cell
	var coarse := 16 if lane.count == 0 else 16 >> (4 - lane.count)
	var line := int(lane.into * cell) if lane.count > 0 else 0
	var y := 0
	while y < cell and corner.y + y < stand.y - 2:
		var step_ := maxi(1, coarse / 2 if y < line else coarse)
		var tall := minf(step_, stand.y - 2 - corner.y - y)
		c.draw_texture_rect_region(sheet, Rect2(corner.round() + Vector2(0, y), Vector2(cell, tall)), Rect2(from + Vector2(0, y), Vector2(cell, 1)), Color(ink.own, 2.0))
		y += step_

## How far to the right the microphone has to go so that neither of its ends is over the words.
func _clear(x: float, angle: float, half: float) -> float:
	var top := x + sin(angle) * half * 0.72 - half * 0.28
	var tail := x - sin(angle) * half * 0.95 - half * 0.12
	return maxf(0, wide - side - minf(top, tail))

static func _turn(angle: float) -> int:
	var best := 0
	for n in TURNS.size():
		if absf(angle_difference(deg_to_rad(TURNS[n]), deg_to_rad(angle))) < absf(angle_difference(deg_to_rad(TURNS[best]), deg_to_rad(angle))):
			best = n
	return best

func _note(c: Control, at: Vector2, kind: int) -> void:
	var u := 2 if large else 1
	for k in [[1, Color.BLACK], [0, ink.own]]:
		var x: float = at.x + k[0]
		var y: float = at.y + k[0]
		Ink.fill(c, x, y, 4 * u, 3 * u, k[1])
		Ink.fill(c, x + 3 * u, y - 7 * u, u, 8 * u, k[1])
		Ink.fill(c, x + 4 * u, y - 7 * u, 3 * u, u * (1 + kind), k[1])
		if kind:
			Ink.fill(c, x + 6 * u, y - 7 * u, u, 7 * u, k[1])
			Ink.fill(c, x + 4 * u, y - u, 3 * u, 3 * u, k[1])
