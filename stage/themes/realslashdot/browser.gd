extends Control
## One window. The sizes and places are those of a screenshot of 640 by 480 dots, less its frame. At
## rest all of the browser is there, and so it is for one singer alone. Where singers share the screen,
## the page of whoever sings is in a window without buttons, as sites opened them.

const Ink := preload("res://themes/slashdot/ink.gd")
const Lane := preload("res://core/lane.gd")
const Mouse := preload("res://themes/slashdot/site.gd")
const Posts := preload("res://themes/realslashdot/posts.gd")
const Editors := preload("res://themes/slashdot/posts.gd")
const LIGHT := Color("c6c6c6")
const GREY := Color("8c8c8c")
const DARK := Color("5a5a5a")
const STATUS := 14      ## How high the status line is,
const PAGE := 128       ## where the page starts under all the buttons,
const COLUMNS := 76     ## and where, on the page, its columns do.
const NEWS := 73        ## Where the columns start in a window without buttons.
const STORY := 104      ## The left edge of the story, right of the menu.
const BOX := 190        ## The box on the right.

static var _pictures := {}

var stage: Node
var lane: Lane
var ink: Ink
var wide: int
var high: int
var whole: bool             ## Whether there is room for song and buttons.
var song := ""
var post: int               ## Which of the stories stands under the name of the song.
var posters := []           ## Who posts in this window.
var tales := []             ## For each row: {id, story}, the line that it had last and the story under it.
var rows := 0               ## Of the song, and
var slot := 1               ## how high each of them may be.
var singing := false
var hits := 0
var scroll := 0
var tall := 0               ## The whole page.
var loading := 9.0          ## Seconds since the page was asked for.
var mouse := Vector2.ZERO
var aim := Vector2.ZERO
var seen := []              ## What the moving parts were last painted with.

var full: Control           ## With its buttons, and
var bare: Control           ## without.
var page: Control
var busy: Control
var stories: Control
var counts: Control

func _init(stage_: Node, lane_: Lane, where: Rect2, first: int, window: int) -> void:
	stage = stage_
	lane = lane_
	ink = Ink.new(lane.color)
	position = where.position
	size = where.size
	wide = int(size.x)
	high = int(size.y)
	whole = high > 400
	post = first
	posters = Editors.posters(window, first)
	clip_contents = true
	full = _sheet(self, size)
	var view := _sheet(full, Vector2(wide - 17, high - PAGE - STATUS))
	view.position.y = PAGE
	page = Ink.layer(view, _page)
	Ink.layer(full, _buttons)
	busy = Ink.layer(full, _busy)
	bare = _sheet(self, size)
	Ink.layer(bare, _news).visible = not whole
	stories = Ink.layer(bare, _stories)
	counts = Ink.layer(bare, _counts)
	mouse = Vector2(293, 238)
	aim = mouse

func _sheet(home: Node, much: Vector2) -> Control:
	var it := Control.new()
	it.clip_contents = true
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	it.size = much
	home.add_child(it)
	return it

static func picture(name_: String) -> ImageTexture:
	if not _pictures.has(name_):
		_pictures[name_] = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/realslashdot/%s.png" % name_)))
	return _pictures[name_]

func _clip(c: CanvasItem, name_: String, cell: int, n: int, x: float, y: float) -> void:
	c.draw_texture_rect_region(picture(name_), Rect2(x, y, cell, cell), Rect2(n * cell, 0, cell, cell), Color(lane.color, 2.0))

static func pointer(c: CanvasItem, at: Vector2) -> void:
	for y in Mouse.ARROW.size():
		for x in 11:
			if Mouse.ARROW[y][x] != ".":
				Ink.fill(c, roundf(at.x) + x, roundf(at.y) + y, 1, 1, Color.BLACK if Mouse.ARROW[y][x] == "X" else Color.WHITE)

## Where the story ends on the right.
func _edge() -> int:
	if whole or wide >= 700 and not singing:
		return wide - 26 - BOX
	return 389 if not singing else wide - 2 if wide < 700 else wide - 64

## Where the headlines start.
func _top() -> int:
	return PAGE + COLUMNS if whole else NEWS

## Room for the song, in the dots of the whole screen.
func room() -> Rect2:
	return Rect2(position + Vector2(STORY + 1, _top()), Vector2(_edge() - STORY - 2, slot * rows))

# What happens

func step(delta: float) -> void:
	if rows != lane.rows:
		rows = lane.rows
		tales = range(rows).map(func(r): return {id = -1, story = post + r - rows})
	slot = (high - STATUS - _top()) / rows
	loading += delta
	var words: bool = not lane.shown.is_empty() or (lane.line and lane.line.at - stage.bar < 0.1)
	var sing: bool = words and stage.theme.title_card() < 0.5
	if sing != singing or song != stage.song.title:
		singing = sing
		song = stage.song.title
		_reload()
	full.visible = whole or not singing
	bare.visible = singing
	mouse = mouse.lerp(aim, 1 - exp(-delta * 5))
	page.position.y = -scroll
	var now := [singing, song, hits, _said(), int(loading * 8) if loading < 1 else 8, scroll, mouse.round(), rows]
	for r in rows:
		var id: int = _line(r).get("id", -1)
		if id >= 0 and id != tales[r].id:
			tales[r] = {id = id, story = tales[r].story + rows}
		now.append(id)
	if now != seen:
		seen = now
		for part in [busy, stories, counts]:
			part.queue_redraw()

func _reload() -> void:
	loading = 0.0
	scroll = 0 if whole or singing else 21 * (_headline().size() - 1)
	page.queue_redraw()

## Whoever waits reads on: a few lines further every two bars, and then the page again.
func on_beat(beat: int) -> void:
	if singing or stage.theme.title_card() > 0:
		return
	if posmod(beat, 8) == 0:
		scroll += 30
		if scroll > tall - (high - PAGE - STATUS):
			_reload()
	if posmod(beat, 8) == 4:
		aim = Vector2(130 + posmod(beat * 13 + post * 57, 200), PAGE + 40 + posmod(beat * 7 + post * 31, 70))

## The line that has a row now, for as long as its words are painted.
func _line(r: int) -> Dictionary:
	for line in lane.shown:
		if line.row == r and stage.theme.text.presence(line, lane, stage) >= 0.5:
			return line
	return {}

func _said() -> String:
	if not singing and loading >= 1 or lane.state == Lane.SING:
		return "Document: Done"
	if singing:
		return "Document: %d%% of 48K" % ((5 - lane.count) * 25 if lane.count else 0)
	return "Document: %d%% of 48K" % int(loading * 100)

# The browser

func _title(c: Control) -> void:
	Ink.fill(c, 0, 0, wide, 20, ink.bar)
	Ink.fill(c, 0, 20, wide, 1, DARK)
	_clip(c, "knobs", 18, 0, 2, 1)
	for n in 3:
		_clip(c, "knobs", 18, n + 1, wide - [63, 43, 20][n], 1)
	var name_ := "Slashdot: News for nerds, songs that matter"
	Ink.type(c, name_, (wide - 46 - Ink.wide(name_, Ink.BOLD, 13)) / 2, 15, Ink.BOLD, 13, Color.BLACK)

func _buttons(c: Control) -> void:
	_title(c)
	Ink.fill(c, 0, 21, wide, 31, LIGHT)
	Ink.fill(c, 0, 21, wide, 2, Color.WHITE)
	Ink.fill(c, 0, 50, wide, 2, DARK)
	for it in [["File", 8], ["Go", 49], ["Options", 86], ["Help", 152]]:
		var first := Ink.wide(it[0][0], Ink.BOLD, 13)
		Ink.type(c, it[0], it[1], 40, Ink.BOLD, 13, Color.BLACK)
		Ink.fill(c, it[1], 41, first, 1, Color.WHITE)
		Ink.fill(c, it[1], 42, first, 1, DARK)
	Ink.fill(c, 0, 52, wide, PAGE - 52, GREY)
	for n in 8:
		var x: int = [5, 54, 103, 159, 208, 263, 312, 361][n]
		var label: String = ["Back", "Forward", "Home", "Reload", "Stop", "Font+", "Hotlist", "Add HL"][n]
		_clip(c, "buttons", 34, n, x, 54)
		_struck(c, label, x + 17 - (Ink.wide(label, Ink.PLAIN, 11) + label.length()) / 2, 98, Color.WHITE)
	Ink.type(c, "Site:", 11, 116, Ink.PLAIN, 13, Color.BLACK)
	Ink.fill(c, 42, 101, wide - 47, 21, DARK)
	Ink.fill(c, 43, 102, wide - 48, 20, Color.WHITE)
	Ink.type(c, "http://slashdot.org/", 45, 116, Ink.PLAIN, 13, Color.BLACK)
	_button(c, wide - 21, 103, 15, 18)
	_wedge(c, wide - 14, 109, 5, 1)
	Ink.fill(c, 0, PAGE - 2, wide, 2, DARK)
	Ink.fill(c, wide - 17, PAGE, 1, high - PAGE - STATUS, DARK)
	Ink.checks(c, wide - 16, PAGE, 16, high - PAGE - STATUS, LIGHT, GREY)
	_wedge(c, wide - 8, PAGE + 4, 8, -1)
	_wedge(c, wide - 8, high - STATUS - 12, 8, 1)
	_status(c)

func _status(c: Control) -> void:
	var y := high - STATUS
	var cut := int(wide * 0.69)
	Ink.fill(c, 0, y, wide, STATUS, LIGHT)
	for box in [[0, cut], [cut + 3, wide - 17]]:
		Ink.fill(c, box[0], y, box[1] - box[0], 1, DARK)
		Ink.fill(c, box[0], y, 1, STATUS, DARK)
		Ink.fill(c, box[1], y, 1, STATUS, Color.WHITE)
	Ink.type(c, "No encoding", cut + 6, high - 2, Ink.PLAIN, 11, Color.BLACK)
	_button(c, wide - 16, y + 1, 15, STATUS)
	_wedge(c, wide - 9, y + 4, 4, -1)

## Small bold type of those years: every letter of the plain one printed twice.
func _struck(c: Control, text: String, x: int, y: int, tone: Color) -> void:
	for letter in text:
		Ink.type(c, letter, x, y, Ink.PLAIN, 11, tone)
		Ink.type(c, letter, x + 1, y, Ink.PLAIN, 11, tone)
		x += Ink.wide(letter, Ink.PLAIN, 11) + 1

func _button(c: Control, x: int, y: int, w: int, h: int) -> void:
	Ink.fill(c, x, y, w, h, DARK)
	Ink.fill(c, x, y, w - 1, h - 1, Color.WHITE)
	Ink.fill(c, x + 1, y + 1, w - 2, h - 2, LIGHT)

## The outline of an arrow head, light from above. `way` is 1 for one that points down.
func _wedge(c: Control, x: int, y: int, h: int, way: int) -> void:
	for k in h:
		var half := (h - 1 - k if way > 0 else k) / 2 + (1 if h < 6 else 0)
		Ink.fill(c, x - half, y + k, 1, 1, DARK if way > 0 else Color.WHITE)
		Ink.fill(c, x + half, y + k, 1, 1, Color.WHITE if way > 0 else DARK)
	Ink.fill(c, x - h / 2, y if way > 0 else y + h - 1, h / 2 * 2 + 1, 1, DARK)

## What moves in a window at rest: the ball that turns while something loads, the page, the mouse.
func _busy(c: Control) -> void:
	_clip(c, "ball", 48, int(loading * 8) % 8 if loading < 1 else 0, wide - 53, 53)
	Ink.type(c, _said(), 4, high - 2, Ink.PLAIN, 11, Color.BLACK)
	var path := high - PAGE - STATUS - 44
	_button(c, wide - 13, PAGE + 15 + path * scroll / maxi(1, tall), 10, 14)
	if not singing:
		pointer(c, mouse)

# The page

func _header(c: Control, y: int, all: bool) -> void:
	var foot := y + 48
	Ink.fill(c, 0, y - 4, wide, 52, Color.BLACK)
	Ink.fill(c, 276, y, wide, 49 if not all else COLUMNS - 4, Color.WHITE)
	Ink.title_bar(c, 1, y, 274, 48, 37, ink.bar)
	for it in [[2, Color.BLACK], [1, Color.BLACK], [0, Color.WHITE]]:
		Ink.type(c, "Slashdot", 26 + it[0], foot - 4 + mini(1, it[0]), Ink.LOGO, 45, it[1])
	Ink.fill(c, 1, foot, 275, 1, Color.BLACK)
	if all:
		Ink.fill(c, 1, foot + 1, wide, COLUMNS - 53, Color.WHITE)
		for it in [[1, DARK], [0, ink.bar]]:
			Ink.type(c, "News for Nerds.  Songs that matter.", 24 + it[0], y + 64 + it[0], Ink.BOLD, 14, it[1])
	for n in 5:
		if all:
			_clip(c, "icons-l", 72, n, [271, 345, 423, 487, 551][n], y - 1)
		else:
			_clip(c, "icons-s", 46, n, [277, 327, 379, 425, 470][n], y + 1)

func _menu(c: Control, y: int, more: bool) -> void:
	Ink.fill(c, 0, y, 4, 2000, Color.BLACK)
	for it in Posts.MENU:
		var line: int = y + it[1]
		if it[2] == "head" or it[2] == "here":
			Ink.fill(c, 4, line - 14, 97, 18, ink.bar if it[2] == "head" else LIGHT)
		if it[2] == "more":
			if more:
				_struck(c, it[0], 12, line, Color.BLACK)
			continue
		var tone: Color = {"head": Color.WHITE, "here": Color.BLACK, "link": ink.bar}[it[2]]
		var face := Ink.BOLD if it[2] == "here" else Ink.PLAIN
		var px := 13 if it[2] == "link" else 15
		var x := 7 if it[2] == "link" else 8
		Ink.type(c, it[0], x, line, face, px, tone)
		if it[0] != "Sections":
			Ink.fill(c, x, line + 2, Ink.wide(it[0], face, px), 1, tone)

func _box(c: Control, x: int, y: int) -> void:
	Ink.fill(c, x, y, wide, 21, ink.bar)
	Ink.fill(c, x, y + 21, wide, 2000, LIGHT)
	Ink.type(c, "Ask Slashdot", x + 1, y + 18, Ink.BOLD, 19, Color.WHITE)
	Ink.fill(c, x, y + 20, Ink.wide("Ask Slashdot", Ink.BOLD, 19), 1, Color.WHITE)
	var line := y + 35
	for it in Posts.ASK:
		Ink.fill(c, x + 1, line - 4, 1, 1, Color.BLACK)
		line = _flow(c, "[%s]" % it, x + 7, line, [x, x + BOX, 9999], 13, 15) + 15

func _page(c: Control) -> void:
	var right := _edge()
	Ink.fill(c, 0, 0, wide, 2000, Color.WHITE)
	_header(c, 4, true)
	_menu(c, COLUMNS, not singing)
	_box(c, right + 9, COLUMNS)
	if singing:
		return
	var y := COLUMNS
	var lines := _headline()
	_bar(c, y, right, lines.size() * 21 + 1)
	for n in lines.size():
		Ink.type(c, lines[n], STORY + (13 if n == 0 else 1), y + 18 + n * 21, Ink.BOLD, 19, Color.WHITE)
	y += lines.size() * 21 + 1
	var art := picture("topic")
	c.draw_texture_rect(art, Rect2(Vector2(right - 11 - art.get_width(), y + 12), art.get_size()), false, Color(lane.color, 2.0))
	var edge := [STORY + 1, right, 9999, right - 19 - art.get_width(), y + 82]
	y = _story(c, _posted(c, y, edge, post), edge, post, Posts.ARTIST % stage.song.artist + " " if stage.song.artist else "")
	tall = maxi(y + 24, 330)

## The bar of a headline, with the picture of a round corner in it.
func _bar(c: Control, y: int, right: int, h: int) -> void:
	Ink.title_bar(c, STORY, y, right - STORY, h, 13, ink.bar)
	for k in 12:
		var x := 13 - int(sqrt(169 - (12.5 - k) ** 2))
		Ink.fill(c, STORY + x - 1, y + k, 1 if k > 2 else 3, 1, GREY if k % 2 else DARK)

## The name of the song, as often broken as the bar asks for.
func _headline() -> Array[String]:
	var much := _edge() - STORY
	var lines: Array[String] = [""]
	for word in (song if song else "Ask Slashdot: What to Sing Next?").split(" "):
		var longer := (lines[-1] + " " + word).strip_edges()
		if lines[-1] and Ink.wide(longer, Ink.BOLD, 19) > much - (13 if lines.size() == 1 else 2):
			lines.append(word)
		else:
			lines[-1] = longer
	return lines

## Under a headline: who sent it, and when. `edge` is as for `_flow`.
func _posted(c: Control, y: int, edge: Array, n: int) -> int:
	var it: Dictionary = Posts.STORIES[posmod(n, Posts.STORIES.size())]
	y = _flow(c, "*Posted by [%s] on %s*" % [posters[posmod(n, posters.size())], it.on], STORY + 1, y + 14, edge, 15, 17)
	return _flow(c, "*from the %s dept.*" % it.dept, STORY + 1, y + 15, edge, 13, 15)

## And then the story.
func _story(c: Control, y: int, edge: Array, n: int, before := "") -> int:
	var it: Dictionary = Posts.STORIES[posmod(n, Posts.STORIES.size())]
	y = _flow(c, before + it.text, STORY + 1, y + 17, edge, 15, 17)
	return _flow(c, "( *[Read More...]* | *%d* of *%d* comments )" % [it.seen, it.all], STORY + 1, y + 26, edge, 15, 17)

## Text with [links], {quotes} and *bold* words. `edge` is where its rows start and end, the last
## height at which one may stand, and where they end above a certain height. Answers with its last row.
func _flow(c: Control, text: String, x: int, y: int, edge: Array, px: int, down: int) -> int:
	var on := {}
	for word in text.split(" "):
		var parts := []
		for k in word:
			if k in "[]{}*":
				on[k] = not on.get(k, false)
				on["["] = on.get("[", false) and k != "]"
				on["{"] = on.get("{", false) and k != "}"
				parts.append("")
			else:
				if not parts or parts[-1] is String and parts[-1] == "":
					parts.append(["", Ink.BOLD if on.get("*") else Ink.ITALIC if on.get("{") else Ink.PLAIN, on.get("[", false)])
				parts[-1][0] += k
		parts = parts.filter(func(it): return it is Array)
		var long: int = parts.reduce(func(sum, it): return sum + Ink.wide(it[0], it[1], px), 0)
		if x > edge[0] + 8 and x + long > (edge[3] if edge.size() > 3 and y < edge[4] else edge[1]):
			x = edge[0]
			y += down
		for it in parts:
			var w := Ink.wide(it[0], it[1], px)
			if y + 3 <= edge[2]:
				Ink.type(c, it[0], x, y, it[1], px, ink.bar if it[2] else Color.BLACK)
				if it[2]:
					Ink.fill(c, x, y + 2, w + (4 if on.get("[") else 0), 1, ink.bar)
			x += w
		x += 5 if px > 13 else 4
	return y

# The page while somebody sings

func _news(c: Control) -> void:
	Ink.fill(c, 0, 0, wide, high, Color.WHITE)
	_header(c, 23, false)
	_menu(c, NEWS, false)
	if wide >= 700:
		_box(c, _edge() + 9, NEWS)
	_title(c)
	_status(c)

func _stories(c: Control) -> void:
	var posted := false
	var top := 0
	for r in rows:
		var y := _top() + r * slot
		var line := _line(r)
		var under := y
		if line:
			var lay: Dictionary = stage.theme.headline(lane, line)
			under += mini(int(lay.height) + 1 + 2 * stage.theme.text.air(lay, slot), slot - 1)
			_bar(c, y, _edge(), under - y)
		var edge := [STORY + 1, _edge(), y + slot]
		if line or not posted:
			top = r
		# A row without a headline goes on with the story above it.
		_story(c, _posted(c, under, edge, tales[r].story) if top == r else under, edge, tales[top].story)
		posted = y + slot - under >= 17

## The sections count what is new in them, and the status line how much of the page is there.
func _counts(c: Control) -> void:
	for it in Posts.MENU:
		if it[2] == "more" and _top() + it[1] < high - STATUS - 2:
			_struck(c, "%d more" % (int(it[0]) + hits) if it[0] == "4 more" else it[0], 12, _top() + it[1], Color.BLACK)
	Ink.type(c, _said(), 4, high - 2, Ink.PLAIN, 11, Color.BLACK)
