extends RefCounted
## One page of the site, set in the page's own points: boxes, type and links. It is painted once and then only moved.

const Type := preload("res://themes/kjslist/type.gd")
const Copy := preload("res://themes/kjslist/copy.gd")
const LINK := Color("0000ee")
const SEEN := Color("551a8b")      ## A link that somebody has been to.
const PRESSED := Color("ff0000")
const NEW := Color("ffffcc")
const PIC := Color("ff6600")
const SIDE := 118.0                ## The left column of the front page.
const GAP := 7.0                   ## Between its other columns, and
const LEAST := 116.0               ## the least that each needs.
const ROW := 18.0                  ## From one cell to the next.
const CELL_TYPE := 11.0           ## The type in a cell.
const CELL := Vector2(16, 16)      ## One day of the calendar.
const LEFT := 8.0                  ## Around the other pages.
const TEXT := 16.0
const LEAD := 19.0

var tall := 0.0
var wide := 0.0
var room := 0.0
var links: Array[Dictionary] = []  ## {name, text, at, px, face, wide}, for whoever clicks.
var days := Vector2.INF            ## Where the calendar's first day is.
var _boxes := []
var _texts := []

## Every gray of the site, as a tint of the mic's color.
static func tones(c: Color) -> Dictionary:
	var full := maxf(0.2, maxf(c.r, maxf(c.g, c.b)) - minf(c.r, minf(c.g, c.b)))
	var tint := func(much: float) -> Color: return Color.WHITE.lerp(c, minf(1.0, much / full))
	return {ground = tint.call(0.20), table = tint.call(0.33), cell = tint.call(0.11), head = tint.call(0.56), band = tint.call(0.38), edge = tint.call(0.6).darkened(0.25)}

func _init(wide_: float) -> void:
	wide = wide_
	room = wide - 2 * LEFT

func box(rect: Rect2, color: Color) -> void:
	_boxes.append([rect, color])

func text(said: String, at: Vector2, px: float, face := Type.SERIF, color := Color.BLACK) -> float:
	_texts.append([said, at, px, color, face])
	return at.x + Type.wide(said, px, face)

func link(name_: String, said: String, at: Vector2, px: float, face := Type.SERIF, color := LINK, line := true) -> float:
	var end := text(said, at, px, face, color)
	links.append({name = name_, text = said, at = at, px = px, face = face, wide = end - at.x, line = line})
	if line:
		box(Rect2(at.x, at.y + 0.1 * px, end - at.x, maxf(0.8, px / 16)), color)
	return end

func _middle(said: String, x: float, px: float, face: int) -> float:
	return x - Type.wide(said, px, face) / 2

func paint(canvas: CanvasItem) -> void:
	for it in _boxes:
		canvas.draw_rect(it[0], it[1])
	for it in _texts:
		Type.put(canvas, it[0], it[1], it[2], it[3], it[4])

# The front page.

static func front(wide_: float, song: String, artist: String, c: Dictionary) -> RefCounted:
	var page := new(wide_)
	page._side(c)
	var left := SIDE + GAP
	var across := wide_ - left - GAP
	page._city(Rect2(left, 6, across, 40), song, artist, c)
	var count := clampi(int((across + GAP) / (LEAST + GAP)), 1, Copy.COLUMNS.size())
	var each := (across + GAP) / count - GAP
	for n in count:
		var y := 52.0
		for part in Copy.COLUMNS[n]:
			y = page._part(part, Vector2(left + n * (each + GAP), y), each, c)
		page.tall = maxf(page.tall, y)
	page.box(Rect2(0, 0, wide_, page.tall + 2000), c.table)
	page._boxes.push_front(page._boxes.pop_back())
	return page

func _side(c: Dictionary) -> void:
	var mid := SIDE / 2 + 2
	link("home", Copy.SITE, Vector2(_middle(Copy.SITE, mid, 39, Type.SERIF), 34), 39, Type.SERIF, SEEN, false)
	var said := "post to classifieds"
	var x := _middle(said, mid, 12, Type.SANS)
	box(Rect2(x - 5, 47, Type.wide(said, 12, Type.SANS) + 10, 17), NEW)
	link("", said, Vector2(x, 60), 12, Type.SANS, LINK, false)
	link("", "my account", Vector2(_middle("my account", mid, 12, Type.SANS), 79), 12, Type.SANS, LINK, false)
	link("", "event calendar", Vector2(_middle("event calendar", mid, 12, Type.SANS_BOLD), 101), 12, Type.SANS_BOLD, LINK, false)
	var corner := Vector2(mid - 3.5 * CELL.x, 107)
	box(Rect2(corner, Vector2(7, 5) * CELL + Vector2(1, 1)), c.edge)
	days = corner + Vector2(0, CELL.y)
	for n in 7:
		box(Rect2(corner + Vector2(n, 0) * CELL, CELL + Vector2(1, 0)), c.head)
		text("SMTWTFS"[n], Vector2(_middle("SMTWTFS"[n], corner.x + (n + 0.5) * CELL.x + 0.5, 11, Type.SANS), corner.y + 12), 11, Type.SANS)
	for n in 28:
		box(Rect2(day_at(n), CELL - Vector2(1, 1)), c.cell)
		text(day(n), Vector2(_middle(day(n), day_at(n).x + CELL.x / 2 - 0.5, 11, Type.SANS), day_at(n).y + 11.5), 11, Type.SANS, LINK)
	var y := corner.y + 5 * CELL.y + 24
	for it in Copy.SIDE:
		link("", it, Vector2(_middle(it, mid, 11.5, Type.SANS), y), 11.5, Type.SANS, LINK, false)
		y += 22
	tall = y

static func day(n: int) -> String:
	var number := Copy.FIRST_DAY + n
	return str(number if number <= Copy.MAY else number - Copy.MAY)

func day_at(n: int) -> Vector2:
	return days + Vector2(n % 7, n / 7) * CELL + Vector2(1, 0)

## The song stands where the name of the city would be, and the artist where its parts would.
func _city(rect: Rect2, song: String, artist: String, c: Dictionary) -> void:
	box(rect, c.head)
	box(Rect2(rect.position, Vector2(rect.size.x, 1)), c.edge)
	box(Rect2(rect.position + Vector2(0, rect.size.y - 1), Vector2(rect.size.x, 1)), c.edge)
	var more := Type.wide(artist, 12, Type.SANS) + 20 if artist else 0.0
	if more > rect.size.x * 0.45:
		more = 0.0
	var px := minf(30.0, 30.0 * (rect.size.x - 16 - more) / Type.wide(song, 30, Type.SERIF_BOLD))
	var x := rect.get_center().x - (Type.wide(song, px, Type.SERIF_BOLD) + more) / 2
	x = text(song, Vector2(x, rect.get_center().y + 0.33 * px), px, Type.SERIF_BOLD)
	if more:
		box(Rect2(x + 8, rect.position.y + 12, more - 8, 17), c.cell)
		link("", artist, Vector2(x + 14, rect.position.y + 25), 12, Type.SANS, LINK, false)

func _part(part: Array, at: Vector2, each: float, c: Dictionary) -> float:
	box(Rect2(at, Vector2(each, ROW + 1)), c.head)
	text(part[0], at + Vector2(_middle(part[0], each / 2, 13.5, Type.SANS_BOLD), 14), 13.5, Type.SANS_BOLD)
	var y := at.y + ROW + 3.5
	var across: int = part[1]
	var cell := (each + 2) / across - 2
	var down := ceili(part[2].size() / float(across))
	for n in part[2].size():
		var here := Vector2(at.x + n / down * (cell + 2), y + n % down * ROW)
		box(Rect2(here, Vector2(cell, ROW - 2)), c.cell)
		link(part[2][n], part[2][n], here + Vector2(3, 12), CELL_TYPE, Type.SANS, LINK, false)
	return y + down * ROW + 6

# The other pages.

## Where somebody is on the site. The answer is how low that bar reaches.
func _crumbs(way: Array, c: Dictionary, extra: String) -> float:
	box(Rect2(0, 0, wide, 27), c.head)
	var x := link("home", Copy.SITE, Vector2(LEFT, 19), TEXT)
	for n in way.size():
		x = text(" > ", Vector2(x, 19), TEXT)
		x = link("section", way[n], Vector2(x, 19), TEXT) if n + 1 < way.size() or way.size() == 1 else text(way[n], Vector2(x, 19), TEXT)
	var end := wide - LEFT - Type.wide("[ %s ]" % extra, 13)
	if end > x + 12:
		x = text("[ ", Vector2(end, 19), 13)
		x = link("", extra, Vector2(x, 19), 13)
		text(" ]", Vector2(x, 19), 13)
	return 27.0

static func listing(wide_: float, section: Dictionary, c: Dictionary) -> RefCounted:
	var page := new(wide_)
	var y := page._crumbs([section.title], c, "post")
	page._boxes.append([Rect2(0, y, wide_, 32), c.band])
	form(func(rect, color): page.box(rect, color), func(said, at, px, face): page.text(said, at, px, face), Vector2(LEFT, y + 21), 1.0, page.room, section, 1.0)
	y += 52
	var x: float = (wide_ - Copy.MENU.reduce(func(sum, it): return sum + Type.wide("[ %s ]" % it, 13) + 14, -14.0)) / 2
	for it in Copy.MENU:
		x = page.text("[ ", Vector2(x, y), 13)
		x = page.link("", it, Vector2(x, y), 13)
		x = page.text(" ]", Vector2(x, y), 13) + 14
	y += 10
	for n in Copy.DATES.size() * 6:
		if n % 6 == 0:
			page.box(Rect2(0, y, wide_, 22), c.band)
			page.text(Copy.DATES[n / 6], Vector2(page._middle(Copy.DATES[n / 6], wide_ / 2, TEXT, Type.SERIF_BOLD), y + 16), TEXT, Type.SERIF_BOLD)
			y += 43
		var at: int = n % section.posts.size()
		y = page._post(section.posts[at], "" if n >= section.posts.size() else str(at), y)
	page.tall = y
	return page

## One row of the list. A posting without a name has been read already.
func _post(post: Array, name_: String, y: float) -> float:
	var x := link(name_, post[0], Vector2(LEFT, y), TEXT, Type.SERIF, LINK if name_ else SEEN)
	if post[1]:
		x = text(" - " + post[1], Vector2(x, y), TEXT)
	if x + Type.wide(" (%s) pic" % post[2], 13) < wide - LEFT:
		x = text(" (%s)" % post[2], Vector2(x, y), 13)
		if post[3]:
			text(" pic", Vector2(x, y), 13, Type.SERIF, PIC)
	return y + 29

static func posting(wide_: float, section: Dictionary, n: int, c: Dictionary) -> RefCounted:
	var page := new(wide_)
	var post: Array = section.posts[n]
	var number := 478200000 + absi(post[0].hash()) % 99999
	page._crumbs([section.title, post[2]], c, "email to a friend")
	var flags := Rect2(wide_ - LEFT - 128, 35, 128, 17.0 * (Copy.FLAGS.size() + 1) + 6)
	page.box(flags, c.edge)
	page.box(flags.grow(-1), c.cell)
	page.text("please flag with care:", flags.position + Vector2(6, 15), 12, Type.SANS)
	for k in Copy.FLAGS.size():
		page.link("", Copy.FLAGS[k], flags.position + Vector2(6, 32 + 17 * k), 12, Type.SANS)
	var y := 56.0
	for row in Type.wrap(post[0] + (" - " + post[1] if post[1] else ""), 21, flags.position.x - LEFT - 12, Type.SERIF_BOLD):
		page.text(row, Vector2(LEFT, y), 21, Type.SERIF_BOLD)
		y += 24
	page.text("Reply to: ", Vector2(LEFT, y + 2), TEXT)
	page.link("", "sing-%d@%s" % [number, Copy.SITE], Vector2(LEFT + Type.wide("Reply to: ", TEXT), y + 2), TEXT)
	page.text("Date: 2007-06-02, 11:%02dPM" % (number % 60), Vector2(LEFT, y + 21), TEXT)
	y = maxf(y + 31, flags.end.y + 8)
	page.box(Rect2(LEFT, y, page.room, 1), c.edge)
	y += 25
	for part in post[4]:
		for row in Type.wrap(part, TEXT, page.room):
			page.text(row, Vector2(LEFT, y), TEXT)
			y += LEAD
		y += LEAD * 0.6
	for it in ["Location: " + post[2], Copy.RULE]:
		page.box(Rect2(LEFT + 18, y - 8, 5, 5), Color.BLACK)
		page.text(it, Vector2(LEFT + 32, y), TEXT)
		y += LEAD
	y += 14
	page.text("PostingID: %d" % number, Vector2(LEFT, y), 13)
	page.box(Rect2(LEFT, y + 12, page.room, 1), c.edge)
	page.text("copyright © 2007 kjslist, inc", Vector2(LEFT, y + 30), 13)
	page.tall = y + 42
	return page

## The search form in the gray of old buttons, with `typed` of its words there. `at` is where its type stands.
static func form(box_: Callable, text_: Callable, at: Vector2, s: float, room_: float, section: Dictionary, typed: float) -> void:
	var up := func(rect: Rect2, light: Color, dark: Color, fill: Color) -> void:
		box_.call(rect, dark)
		box_.call(Rect2(rect.position, rect.size - Vector2(s, s)), light)
		box_.call(rect.grow(-s), fill)
	var x := at.x
	var say := func(said: String, x_: float, face := Type.SERIF, px := 16.0) -> float:
		text_.call(said, Vector2(x_, at.y), px * s, face)
		return x_ + Type.wide(said, px * s, face)
	var high := at.y - 15 * s
	x = say.call("search for: ", x)
	var field := 112 * s
	up.call(Rect2(x, high, field, 21 * s), Color("7b7b7b"), Color("e8e8e8"), Color.WHITE)
	var words: String = section.search
	say.call(words.left(ceili(words.length() * typed)), x + 5 * s, Type.SANS, 13.0)
	x = say.call(" in: ", x + field + 2 * s)
	var choice := Type.wide(section.title, 13 * s, Type.SANS) + 30 * s
	up.call(Rect2(x, high, choice, 21 * s), Color("7b7b7b"), Color("e8e8e8"), Color.WHITE)
	say.call(section.title, x + 5 * s, Type.SANS, 13.0)
	up.call(Rect2(x + choice - 18 * s, high + 2 * s, 16 * s, 17 * s), Color.WHITE, Color("5a5a5a"), Color("d4d0c8"))
	for k in 4:
		box_.call(Rect2(x + choice - (13.5 - k) * s, high + (8.5 + k) * s, (7 - 2 * k) * s, s), Color.BLACK)
	x += choice + 8 * s
	if x + 62 * s < at.x + room_:
		up.call(Rect2(x, high - s, 58 * s, 23 * s), Color.WHITE, Color("5a5a5a"), Color("d4d0c8"))
		say.call("Search", x + 9 * s, Type.SANS, 13.0)
		x += 72 * s
	for it in ["only search choruses", "has cape"]:
		if x + 20 * s + Type.wide(it, 14 * s) > at.x + room_:
			return
		up.call(Rect2(x, high + 4 * s, 13 * s, 13 * s), Color("7b7b7b"), Color("e8e8e8"), Color.WHITE)
		x = say.call(it, x + 18 * s, Type.SERIF, 14.0) + 14 * s
