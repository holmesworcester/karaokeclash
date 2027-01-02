extends Control
## One mic's window. While somebody sings it is a list, close up: the lines are the titles, and under each are its price
## and where it is. In a rest a reader goes from the front page to a section, to a posting, and back.

const Lane := preload("res://core/lane.gd")
const Copy := preload("res://themes/kjslist/copy.gd")
const Rows := preload("res://themes/kjslist/rows.gd")
const Sheet := preload("res://themes/kjslist/sheet.gd")
const Type := preload("res://themes/kjslist/type.gd")
const ZOOM := 1.9          ## Of the page in a rest, in a quarter of a 1080-line screen.
const NOTCH := 46.0        ## What one click of a mouse wheel scrolls.
const LOAD := 0.4          ## Seconds until a page is there, from top to bottom.
const FIRST := 5.0         ## The asking price before anybody sings, in dollars, and
const MOST := 9900000.0    ## the most that anybody asks.
const SMALL := 0.56        ## The type of the price, of the titles'.
const READ := 0.5          ## The type of the postings under the lines, of the titles'.
enum { FRONT, LIST, POST }

var stage: Node
var rows: Rows
var lane: Lane

var seat := {}
var front := -1.0          ## 1 while somebody sings, 0 in a rest, below that not known yet.
var offers := {}           ## Line id -> {price, shown, kick, place, pic}.
var best := 0              ## Lines that were sung to the end.
var mails := 0             ## Replies, one for each hit.
var unit := 2.0            ## Points of the screen for one of the page in a rest.

var _mail := ""            ## The newest one, and
var _mail_age := 9.0       ## for how many beats it has been there.
var _tones := {}
var _kind := FRONT
var _turn := 0             ## Postings that the reader has seen.
var _beats := 0            ## Since this page was opened.
var _age := LOAD           ## The same in seconds.
var _aim := -1             ## The link that the reader goes to, and
var _aimed := 0            ## since which beat.
var _song := false         ## Whether the page shows the song's title.
var _scroll := 0.0
var _scroll_to := 0.0
var _down := 0.0           ## How far the list under the lines has moved.
var _sheet: Sheet
var _paper := Control.new()   ## Painted once for each page, and then only moved.
var _live := Control.new()    ## What changes on it: tonight's date and the link that is pressed.
var _veil := Control.new()    ## Hides what has not loaded.
var _close := Control.new()

func _init() -> void:
	clip_contents = true
	for it in [self, _paper, _live, _veil, _close]:
		it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	for it in [_paper, _live]:   # Or it would be gone once its corner is off the screen.
		RenderingServer.canvas_item_set_custom_rect(it.get_canvas_item(), true, Rect2(-100, -100, 9000, 9000))
	add_child(_paper)
	_paper.add_child(_live)
	add_child(_veil)
	add_child(_close)
	draw.connect(func(): draw_rect(Rect2(Vector2.ZERO, size), _ground()))
	_paper.draw.connect(func(): _sheet.paint(_paper))
	_live.draw.connect(_paint_live)
	_veil.draw.connect(_paint_veil)
	_close.draw.connect(_paint_close)

## The page blushes a little with every word that lands.
func _ground() -> Color:
	return _tones.ground.lerp(_tones.head, 0.26 * smoothstep(0.0, 0.5, lane.cheer) * maxf(0.0, front))

# What happens.

func fresh() -> void:
	_tones = Sheet.tones(lane.color)
	offers.clear()
	front = -1.0
	best = 0
	mails = 0
	_mail = ""
	_turn = 0
	_song = false
	if seat:
		_open([FRONT, LIST, POST, LIST][lane.index])

func sit(rect: Rect2) -> void:
	var same := rect.size == size and _sheet
	position = rect.position
	size = rect.size
	unit = ZOOM * seat.s
	if not same:
		if not _tones:
			_tones = Sheet.tones(lane.color)
		_open(_kind)
		_age = LOAD

func section() -> Dictionary:
	return Copy.SECTIONS[(lane.index + _turn / 2) % Copy.SECTIONS.size()]

func _which() -> int:
	return (_turn + lane.index) % section().posts.size()

func _open(kind: int) -> void:
	_kind = kind
	var wide := size.x / unit
	match kind:
		FRONT: _sheet = Sheet.front(wide, stage.song.title if stage.song.title else Copy.NO_SONG, stage.song.artist, _tones)
		LIST: _sheet = Sheet.listing(wide, section(), _tones)
		POST: _sheet = Sheet.posting(wide, section(), _which(), _tones)
	_beats = 0
	_age = 0.0
	_aim = -1
	_scroll = 0.0
	_scroll_to = 0.0
	_paper.queue_redraw()
	_live.queue_redraw()

func offer(line: Dictionary) -> Dictionary:
	if not offers.has(line.id):
		var n := lane.lines.find(line) + lane.index * 3
		offers[line.id] = {price = FIRST, shown = FIRST, kick = 0.0, place = Copy.PLACES[n % Copy.PLACES.size()], pic = n % 3 != 1}
	return offers[line.id]

func landed(mark: Dictionary) -> void:
	if not lane.line:
		return
	var it := offer(lane.line)
	it.price = minf(MOST, it.price * (1.35 + 0.12 * mark.grade + 0.04 * mini(mark.streak, 12)))
	it.kick = 1.0
	mails += 1
	if _mail_age >= 2.0:
		_mail = Copy.REPLIES[(mails + lane.index * 5) % Copy.REPLIES.size()]
		_mail_age = 0.0
	if mark.kind == 3:
		best += 1

func beat() -> void:
	_mail_age += 1.0
	_live.queue_redraw()
	if front < 0.3 and not _song:
		_read()

## What the reader does on a beat: look, scroll, find a link, press it.
func _read() -> void:
	_beats += 1
	var view := size.y / unit
	var end := maxf(0.0, _sheet.tall - view)
	if _aim >= 0:
		if _beats - _aimed == 4:
			_follow()
	elif _beats >= [7, 9, 15][_kind] + lane.index:
		_aim = _pick()
		_aimed = _beats
		var y: float = _sheet.links[_aim].at.y
		if y < _scroll_to + 24 or y > _scroll_to + view - 12:
			_scroll_to = clampf(y - 0.6 * view, 0.0, end)
	elif _kind != FRONT and _beats > 3 and _beats % 2 == 0:
		_scroll_to = minf(end, _scroll_to + NOTCH)

## The link to what comes next: from the front page to the section, from there to a posting, and back.
func _pick() -> int:
	var name_: String = [section().name, str(_which()), "home" if _turn % 2 else "section"][_kind]
	for n in _sheet.links.size():
		if _sheet.links[n].name == name_:
			return n
	return 0

func _follow() -> void:
	if _kind == POST:
		_turn += 1
		_open(LIST if _turn % 2 else FRONT)
	else:
		_open(_kind + 1)

## Where the hand should be in this window, or null.
func aim():
	if front > 0.3 or _song or _aim < 0:
		return null
	var it := _sheet.links[_aim]
	return position + _paper.position + (it.at + Vector2(minf(it.wide * 0.5, 60), -0.2 * it.px)) * unit

func step(delta: float, seat_: Dictionary, card: float) -> void:
	seat = seat_
	if (card > 0.5) != _song and (card > 0.5 or front > 0.5):
		_song = card > 0.5
		if _song:
			_open(FRONT)
	var up: bool = not lane.shown.is_empty() and card < 0.5
	if front < 0:
		front = 1.0 if up else 0.0
	front = move_toward(lerpf(front, 1.0 if up else 0.0, 1.0 - exp(-delta * (11.0 if up else 7.0))), 1.0 if up else 0.0, delta * 0.2)
	_age += delta
	_scroll = lerpf(_scroll, _scroll_to, 1.0 - exp(-delta * 16.0))
	_down = lerpf(_down, best, 1.0 - exp(-delta * 6.0))
	var live := {}
	for line in lane.shown:
		var it := offer(line)
		it.shown = lerpf(it.shown, it.price, 1.0 - exp(-delta * 9.0))
		it.kick *= exp(-delta * 5.0)
		live[line.id] = it
	offers = live
	_paper.scale = Vector2.ONE * unit
	_paper.position = Vector2(0, -_scroll * unit)
	_paper.modulate.a = clampf(1.0 - front * 2.5, 0, 1)
	_paper.visible = _paper.modulate.a > 0
	_veil.visible = _paper.visible and _age < LOAD + delta
	_close.modulate.a = clampf(front * 2.5 - 1.2, 0, 1)
	_close.visible = _close.modulate.a > 0
	_veil.queue_redraw()
	if _close.visible:
		_close.queue_redraw()
	queue_redraw()

# How it looks.

func _paint_veil() -> void:
	var there := minf(1.0, _age / LOAD)
	_veil.draw_rect(Rect2(0, size.y * there * there, size.x, size.y), Color(_tones.ground, _paper.modulate.a))

func _paint_live() -> void:
	if _kind == FRONT:   # The yellow day goes on with the beat, from tonight.
		var n := posmod(Copy.TODAY + int(floor(stage.beat)), 28)
		var said := Sheet.day(n)
		_live.draw_rect(Rect2(_sheet.day_at(n), Sheet.CELL - Vector2(1, 1)), Color("ffff66"))
		Type.put(_live, said, _sheet.day_at(n) + Vector2(Sheet.CELL.x / 2 - 0.5 - Type.wide(said, 11, Type.SANS) / 2, 11.5), 11, Sheet.LINK, Type.SANS)
	if _aim >= 0 and _beats - _aimed >= 3:
		var it := _sheet.links[_aim]
		Type.put(_live, it.text, it.at, it.px, Sheet.PRESSED, it.face)
		if it.line:
			_live.draw_rect(Rect2(it.at.x, it.at.y + 0.1 * it.px, it.wide, maxf(0.8, it.px / 16)), Sheet.PRESSED)

func _paint_close() -> void:
	var s: float = seat.s
	_paint_list()
	for line in lane.shown:
		_paint_offer(line)
	var tall: float = 54 * s * (1.0 + 0.025 * stage.thump)
	_close.draw_rect(Rect2(0, 0, size.x, tall), _tones.head)
	var foot := tall - 16 * s
	var px := 37 * s
	var x := _link(Copy.SITE, Vector2(Rows.SIDE * s, foot), px, Sheet.LINK)
	x = Type.put(_close, " > ", Vector2(x, foot), px, Color.BLACK)
	x = _link(section().title, Vector2(x, foot), px, Sheet.LINK)
	var count := "best-of: %d" % best
	var at := size.x - Rows.SIDE * s - Type.wide(count, px)
	if at > x + 20 * s:
		_link(count, Vector2(at, foot), px, Sheet.LINK)
	_close.draw_rect(Rect2(0, tall, size.x, (Rows.TOP - 8) * s - tall), _tones.band)
	foot = (Rows.TOP - 18) * s
	Type.put(_close, Copy.DATES[0], Vector2(Rows.SIDE * s, foot), 28 * s, Color.BLACK, Type.SERIF_BOLD)
	if _mail:
		count = "1 reply" if mails == 1 else "%d replies" % mails
		at = size.x - Rows.SIDE * s - Type.wide(count, 28 * s)
		Type.put(_close, count, Vector2(at, foot), 28 * s, Color.BLACK)
		_link(_mail, Vector2(at - 10 * s - Type.wide(_mail, 28 * s), foot), 28 * s, Sheet.LINK)
	if seat.form:
		var words := clampf(stage.beat / 4.0 - floorf(stage.beat / 4.0) + 0.25, 0, 1) if lane.heat < 0.3 else 1.0
		Sheet.form(func(rect, color): _close.draw_rect(rect, color), func(said, here, px_, face): Type.put(_close, said, here, px_, Color.BLACK, face),
				Vector2(Rows.SIDE, Rows.TOP + 34) * s, 1.9 * s, size.x - 2 * Rows.SIDE * s, section(), words)

func _link(said: String, at: Vector2, px: float, color: Color, alpha := 1.0) -> float:
	var end := Type.put(_close, said, at, px, Color(color, alpha))
	_close.draw_rect(Rect2(at.x, at.y + 0.1 * px, end - at.x, maxf(1.0, px / 18)), Color(color, alpha))
	return end

## The price of one line, where it is, and that there is a picture.
func _paint_offer(line: Dictionary) -> void:
	if line.get("shadow", "") != "":   # There it has its second language.
		return
	var lay := rows.lay_out(line, lane, seat.box, seat.px)
	var top := rows.top_of(line, lane, seat.box, lay, seat.px) - position
	var it := offer(line)
	var alpha: float = rows.presence(line, lane, stage)
	var px: float = SMALL * seat.px
	var foot: float = top.y + lay.height + 0.56 * seat.px
	var big: float = px * (1.0 + 0.05 * log(it.shown / FIRST) / log(10) + 0.16 * it.kick)
	var left: float = seat.box.position.x - position.x
	var end: float = left + seat.box.size.x
	var x := Type.put(_close, "- $", Vector2(left, foot), big, Color(0, 0, 0, alpha), Type.SERIF_BOLD)
	x = Type.put(_close, Type.grouped(roundi(round_price(it.shown))), Vector2(x, foot), big, Color(0, 0, 0, alpha), Type.SERIF_BOLD)
	for more in [[" " + terms(it.shown), Color.BLACK, 1.0], [" (%s)" % it.place, Color.BLACK, 0.84], [" pic" if it.pic else "", Sheet.PIC.darkened(0.12), 0.84]]:
		if x + Type.wide(more[0], px * more[2]) < end:
			x = Type.put(_close, more[0], Vector2(x, foot), px * more[2], Color(more[1], alpha))

## No more than two digits that are not 0, as people ask for.
static func round_price(value: float) -> float:
	var step_ := pow(10, maxi(0, str(int(value)).length() - 2))
	return roundf(value / step_) * step_

static func terms(price: float) -> String:
	for it in Copy.TERMS:
		if price >= it[0]:
			return it[1]
	return ""

## The rest of the page: postings that somebody has read already. It goes on by one with every good line.
func _paint_list() -> void:
	var px: float = READ * seat.px
	var lead := 1.75 * px
	var posts: Array = section().posts
	var n := int(_down)
	var top: float = seat.box.end.y - position.y + 0.3 * px
	var y := top + px - (_down - n) * lead
	while y < size.y:
		var post: Array = posts[n % posts.size()]
		var alpha := clampf((y - top) / px, 0, 1)
		var x := _link(post[0], Vector2(Rows.SIDE * seat.s, y), px, Sheet.SEEN, alpha)
		if x + Type.wide(" (%s)" % post[2], 0.84 * px) < size.x:
			Type.put(_close, " (%s)" % post[2], Vector2(x, y), 0.84 * px, Color(0, 0, 0, alpha))
		y += lead
		n += 1
