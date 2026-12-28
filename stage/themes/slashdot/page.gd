extends RefCounted
## The front page as a visitor sees it: head, menu, stories, a poll and a gray box of links. It is painted
## once and then only moves. Stories are set as a browser sets them, around their topic's picture.

const Ink := preload("res://themes/slashdot/ink.gd")
const Posts := preload("res://themes/slashdot/posts.gd")

var node: Control
var ink: Ink
var wide: int
var large: bool
var px: int            ## Running text.
var first := 0         ## Which story is on top.
var posters := []      ## Who posts here.
var tall := 400.0      ## How far down it goes.
var bars := []         ## The poll's bars: [where, how long it can be], for whoever moves them.
var spots := []        ## Links, for the pointer.
var _canvas: Control
var _float := Rect2()  ## The picture that the text runs around.

func _init(home: Node, ink_: Ink, wide_: int, large_: bool, posters_: Array) -> void:
	ink = ink_
	wide = wide_
	large = large_
	posters = posters_
	px = 12 if large else 10
	node = Ink.layer(home, _paint)

func turn_to(first_: int) -> void:
	first = first_
	node.queue_redraw()

func _paint(canvas: Control) -> void:
	_canvas = canvas
	bars.clear()
	spots.clear()
	var y := head(canvas, ink, 0, wide, large) + 2
	var menu := 74 if large else 52
	var side := 138 if large else (124 if wide > 330 else 0)
	var gap := 6 if large else 4
	Ink.fill(canvas, 0, y, menu, 1200, ink.page.lerp(Color.WHITE, 0.45))
	var low := _menu(y, menu)
	var main := menu + gap
	var right := wide - (side + gap if side else 2)
	var here := y
	for n in 4:
		here = _story(Posts.STORIES[(first + n) % Posts.STORIES.size()], first + n, main, here, right) + 5
		if n == 1 and not side:
			here = _poll(main, here, right) + 6
	if side:
		low = maxf(low, _box(right + gap, y, side))
	tall = maxf(low, here)

## The name of the site on its own ground, and the topics beside it. Returns where it ends.
static func head(canvas: Control, ink_: Ink, y: float, wide_: int, large_: bool, motto := true) -> float:
	var high := 44 if large_ else 23
	var size := 41 if large_ else 21
	var name_ := Ink.wide("Slashdot", Ink.LOGO, size) + (30 if large_ else 16)
	Ink.title_bar(canvas, 0, y, name_, high, 18 if large_ else 10, ink_.bar)
	Ink.fill(canvas, 0, y + high, name_, 1, Color.BLACK)
	var drop := 2 if large_ else 1
	for k in [[drop, Color.BLACK], [0, Color.WHITE]]:
		Ink.type(canvas, "Slashdot", (16 if large_ else 8) + k[0], y + high - (8 if large_ else 4) + k[0], Ink.LOGO, size, k[1])
	if motto:
		Ink.type(canvas, Posts.MOTTO, 16 if large_ else 8, y + high + (13 if large_ else 10), Ink.BOLD, 12 if large_ else 9, ink_.link)
	return y + high + (18 if large_ else 13)

func _menu(y: float, w: int) -> float:
	var step := px + (2 if large else 1)
	for part in Posts.MENU:
		Ink.fill(_canvas, 0, y, w - 1, step + 1, ink.bar)
		Ink.type(_canvas, part[0], 3, y + px, Ink.PLAIN, px, Color.WHITE)
		y += step + 2
		for item: String in part[1]:
			if item.begins_with("*"):
				Ink.fill(_canvas, 0, y - 1, w - 1, step, ink.box)
			_flow(item if item.ends_with("more") or item.begins_with("*") else "[%s]" % item, 5, y + px - 2, w + 40, px)
			y += step
		y += 3
	return y

func _story(it: Dictionary, n: int, x: int, y: float, right: int) -> float:
	var size := 18 if large else 14
	var rows := _break(it.title, Ink.BOLD, size, right - x - (16 if large else 10))
	Ink.title_bar(_canvas, x, y, right - x, rows.size() * size + 4, 10 if large else 7, ink.bar)
	for r in rows.size():
		Ink.type(_canvas, rows[r], x + ((13 if large else 9) if r == 0 else 3), y + (r + 1) * size - size / 6, Ink.BOLD, size, Color.WHITE)
	y += rows.size() * size + 5
	var cell := Vector2(52, 52) if large else Vector2(26, 26)
	var name_ := "icons-l" if large else "icons-s"
	if it.art == 0 or n == first:   # The microphone is the topic of the day.
		name_ = "pic-l" if large else "pic-s"
		cell = Vector2(50, 93) if large else Vector2(29, 56)
	_float = Rect2(right - cell.x - 6, y + 3, cell.x + 6, cell.y + 3)
	ink.clip(_canvas, name_, cell, 0 if name_.begins_with("pic") else it.art * 8, _float.position + Vector2(3, 0))
	y = _flow("*Posted by* [%s] *on %s*" % [posters[n % posters.size()], Posts.date(n)], x, y + px, right, px + (1 if large else 0))
	y = _flow("*from the %s dept.*" % it.dept, x, y + px + 1, right, px)
	y = _flow(it.body, x, y + px + 2, right, px)
	y = _flow("*(* [*Read More...*] | [*%d* of *%d*] comments *)*" % [it.more, it.of], x, y + px + 5, right, px)
	y = maxf(y, _float.end.y)
	_float = Rect2()
	return y + 6

func _poll(x: int, y: float, right: int) -> float:
	Ink.fill(_canvas, x, y, right - x, px + 4, ink.bar)
	Ink.type(_canvas, "Slashdot Poll", x + 3, y + px, Ink.BOLD, px, Color.WHITE)
	y += px + 4
	var high: int = (Posts.POLL[1].size() * 2 + 1) * (px + 1) + 6
	Ink.fill(_canvas, x, y, right - x, high, ink.box)
	Ink.type(_canvas, Posts.POLL[0], x + 3, y + px, Ink.BOLD, px, Color.BLACK)
	y += px + 3
	for option in Posts.POLL[1]:
		Ink.type(_canvas, option, x + 3, y + px - 1, Ink.PLAIN, px, Color.BLACK)
		bars.append(Rect2(x + 3, y + px + 1, right - x - 8, px - 3))
		y += 2 * (px + 1)
	return y + 4

func _box(x: int, y: float, w: int) -> float:
	y = _poll(x, y, x + w) + 4
	Ink.fill(_canvas, x, y, w, px + 6, ink.bar)
	Ink.type(_canvas, "Ask Slashdot", x + 3, y + px + 1, Ink.BOLD, px + 2, Color.WHITE)
	y += px + 6
	Ink.fill(_canvas, x, y, w, Posts.ASK.size() * (px + 3) + 6, ink.box)
	for ask in Posts.ASK:
		_flow("· [%s]" % ask, x + 3, y + px + 1, x + w + 60, px)
		y += px + 3
	return y + 6

static func _break(text: String, face: String, size: int, room: int) -> Array[String]:
	var rows: Array[String] = [""]
	for word in text.split(" "):
		var longer := (rows[-1] + " " + word).strip_edges()
		if Ink.wide(longer, face, size) > room and rows[-1]:
			rows.append(word)
		else:
			rows[-1] = longer
	return rows

## Running text from the line that stands on `y`. Returns the line it ends on.
func _flow(text: String, x: float, y: float, right: float, size: int) -> float:
	var at := x
	var bold := false
	var quote := false
	var tied := false       ## Inside a link.
	var space := Ink.wide("a a", Ink.PLAIN, size) - Ink.wide("aa", Ink.PLAIN, size)
	var word := []          ## Pieces that no line may part: [text, face, link].
	var piece := ""
	var was := false
	for c in text + " ":
		if not c in "[]{}* ":
			piece += c
			continue
		if piece:
			word.append([piece, Ink.BOLD if bold else Ink.ITALIC if quote else Ink.PLAIN, tied])
			piece = ""
		match c:
			"[": tied = true
			"]": tied = false
			"{": quote = true
			"}": quote = false
			"*": bold = not bold
			" ":
				var long := 0
				for it in word:
					long += Ink.wide(it[0], it[1], size)
				var edge := _float.position.x if y - size < _float.end.y and y > _float.position.y else right
				if at > x and at + long > edge:
					at = x
					y += size + (2 if large else 1)
				elif at > x and was and word and word[0][2]:
					Ink.fill(_canvas, at - space, y + 1, space, 1, ink.link)
				for it in word:
					var w := Ink.wide(it[0], it[1], size)
					Ink.type(_canvas, it[0], at, y, it[1], size, ink.link if it[2] else Color.BLACK)
					if it[2]:
						Ink.fill(_canvas, at, y + 1, w, 1, ink.link)
						spots.append(Vector2(at + w / 2.0, y))
					at += w
				was = tied
				at += space
				word = []
	return y
