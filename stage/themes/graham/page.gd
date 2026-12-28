extends Control
## One mic's browser window. While somebody sings it stands still, close up, and an essay grows under the sentences.
## In a rest it shows a whole page, and a reader scrolls down and goes on to the next one.

const Lane := preload("res://core/lane.gd")
const Rows := preload("res://themes/graham/rows.gd")
const Type := preload("res://themes/graham/type.gd")
const Shop := preload("res://themes/graham/shop.gd")
const Sheet := preload("res://themes/graham/sheet.gd")
const Draft := preload("res://themes/graham/draft.gd")
const Essays := preload("res://themes/graham/essays.gd")
const Pointer := preload("res://themes/graham/pointer.gd")
const RESTING := 0.95    ## The zoom in a rest, of the one while somebody sings.
const NOTCH := 48.0      ## What one click of a mouse wheel scrolls.
const LOAD := 0.45       ## Seconds until a page is there, from top to bottom.
const TINT := 0.24       ## How far the white of the page leans to the mic's color.
const PURPLE := Color("666699")   ## What is the same on every page of such a site: its buttons,
const INK := Color("6e1414")      ## its titles, and
const LINK := Color("000099")     ## its links.

var stage: Node
var rows: Rows
var lane: Lane

var seat := {}
var front := 0.0         ## 1 while somebody sings, 0 in a rest.
var unit := 2.0          ## Points of the screen for one of the page.
var down := 0.0          ## How far the page is scrolled.
var hand := Vector2.ZERO ## The pointer in a rest, in points of the window.

var _sheet: Sheet        ## The page in a rest.
var _turn := 0           ## How many the reader has opened.
var _age := LOAD         ## Seconds since this one was opened, and
var _beats := 0          ## beats.
var _scroll := 0.0
var _scroll_to := 0.0
var _aim := -1           ## The link that the pointer goes to, and
var _pressed := false
var _song := false       ## Whether this page is about the song itself.
var _drafts: Draft
var _written := 0.0      ## Words so far, for the scroll bar.
var _written_shown := 0.0
var _focus := 3          ## The button that has the dotted line around it.
var _all_until := -1.0   ## A very good line selects the pictures too.

var _paper := Control.new()   ## Everything that zooms. Its points are the page's. It scrolls by drawing from `_from`,
var _from := Vector2.ZERO     ## because a node whose corner is off the screen is not drawn at all.
var _rest := Control.new()
var _close := Control.new()
var _over := Control.new()
var _name: Texture2D
var _buttons: Texture2D

func _init() -> void:
	clip_contents = true
	for it in [self, _paper, _rest, _close, _over]:
		it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_paper)
	_paper.add_child(_rest)
	_paper.add_child(_close)
	add_child(_over)
	draw.connect(func(): draw_rect(Rect2(Vector2.ZERO, size), ground(lane.color)))
	_paper.draw.connect(_paint_fixed)
	_rest.draw.connect(_paint_rest)
	_close.draw.connect(_paint_close)
	_over.draw.connect(_paint_over)

# Colors. The paper and what is selected have the mic's.

static func ground(c: Color) -> Color:
	return Color.WHITE.lerp(c, TINT / maxf(0.2, maxf(c.r, maxf(c.g, c.b)) - minf(c.r, minf(c.g, c.b))))

## What selected words stand on. Gold would turn brown before white shows on it, so it keeps black letters.
static func block(c: Color) -> Color:
	if c.get_luminance() > 0.68:
		return c.darkened(0.03)
	while c.srgb_to_linear().get_luminance() > 0.22:
		c = Color(c.r * 0.97, c.g * 0.97, c.b * 0.97)
	return c

static func on_block(c: Color) -> Color:
	return Color.BLACK if c.get_luminance() > 0.68 else Color.WHITE

# What happens.

func fresh() -> void:
	var c := lane.color
	_buttons = Shop.buttons(Essays.BUTTONS, PURPLE)
	_name = Shop.name_on_top(Essays.NAME, ground(c).lerp(PURPLE, 0.1), ground(c))
	_drafts = Draft.new(lane.index * 5, Essays.SONG[lane.index].date, Essays.SONG[lane.index].text[0])
	_written = 0.0
	front = -1.0   # Not known yet.
	_turn = lane.index * 3
	_song = false
	_open()
	queue_redraw()

func sit(rect: Rect2) -> void:
	position = rect.position
	size = rect.size
	hand = size * Vector2(0.55, 0.6)

func _open(list := false) -> void:
	if _song:
		var title: String = Essays.ABOUT[lane.index] % stage.song.title
		if Shop.wide(title) > Sheet.WIDE:
			title = stage.song.title
		_sheet = Sheet.essay(Essays.SONG[lane.index], title, Essays.HEARD % stage.song.artist if stage.song.artist else "")
	elif list:
		_sheet = Sheet.list(Essays.LIST)
	else:
		var it: Dictionary = Essays.ESSAYS[_turn % Essays.ESSAYS.size()]
		_sheet = Sheet.essay(it, it.title)
	_age = LOAD
	_beats = 0
	_aim = -1
	_pressed = false
	_scroll = 0.0
	_scroll_to = 0.0

func landed(mark: Dictionary) -> void:
	if front < 0.4:
		return
	var beat: float = 0.25 / stage.tempo
	match mark.kind:
		3:
			_drafts.finish(stage.clock + 1.5 * beat)
			_all_until = stage.clock + beat if mark.streak >= 8 else -1.0
			_written += 12
		2:
			_drafts.go_on(3, stage.clock + beat)
			_written += 3
		_:
			var much: int = 1 + mark.grade
			_drafts.go_on(much, stage.clock + beat)
			_written += much

func beat(n: int) -> void:
	if lane.heat > 0.3 or n % 4 == 0:
		var first := ceili((down - 8.0) / Shop.BUTTON.y)
		var last := mini(Essays.BUTTONS.size(), floori((down - 8.0 + size.y / unit) / Shop.BUTTON.y)) - 1
		_focus = _focus + 1 if _focus >= first and _focus < last else first
	if front < 0.3:
		_read()

## What the reader does on a beat: look, scroll, go to a link, press it.
func _read() -> void:
	_beats += 1
	var end := maxf(0.0, _sheet.tall - size.y / unit)
	if _beats < 6 + lane.index:
		return
	if _aim < 0 and _scroll_to < end - 1 and not (_sheet.title == "Essays" and _scroll_to > 0):
		if _beats % 2 == lane.index % 2:
			_scroll_to = minf(end, _scroll_to + NOTCH)
	elif _aim < 0:
		_aim = _pick()
		_beats = 100
	elif _beats == 103:
		_pressed = true
	elif _beats > 103:
		_song = false
		_turn += 1
		_open(_turn % 3 == 0)
		_age = 0.0

## A link that is in sight.
func _pick() -> int:
	var seen := range(_sheet.links.size()).filter(func(n): return _sheet.links[n].y > _scroll_to + 20 and _sheet.links[n].y < _scroll_to + size.y / unit - 24)
	return seen[(_turn * 5 + 1) % seen.size()] if seen else 0

func step(delta: float, seat_: Dictionary, card: float) -> void:
	seat = seat_
	if (card > 0.5) != _song and (card > 0.5 or front > 0.5):
		_song = card > 0.5
		_open()
	var up: bool = not lane.shown.is_empty() and card < 0.5
	if front < 0:
		front = 1.0 if up else 0.0
	var was := front
	front = move_toward(lerpf(front, 1.0 if up else 0.0, 1.0 - exp(-delta * (11.0 if up else 7.0))), 1.0 if up else 0.0, delta * 0.2)
	if up and was < 0.5 and front >= 0.5 and not _song:   # Another page will be there after this turn.
		_turn += 1
		_open()
	_age += delta
	_scroll = lerpf(_scroll, _scroll_to, 1.0 - exp(-delta * 18.0))
	_written_shown = lerpf(_written_shown, _written, 1.0 - exp(-delta * 9.0))
	unit = seat.unit * lerpf(RESTING, 1.0, front)
	down = lerpf(_scroll, Rows.DOWN, front)
	_paper.scale = Vector2.ONE * unit
	_from = Vector2(-Rows.LEFT, -down)
	_paper.queue_redraw()
	_drafts.step(delta, _room_rows())
	_rest.modulate.a = clampf(1.0 - front * 2.5, 0, 1)
	_close.modulate.a = clampf(front * 2.5 - 1.2, 0, 1)
	_rest.visible = _rest.modulate.a > 0
	_close.visible = _close.modulate.a > 0
	var to := size * Vector2(0.24 + 0.2 * (_beats % 4), 0.44 + 0.1 * (_beats / 4 % 4))   # Along the lines, as some people read.
	if _aim >= 0:
		var it := _sheet.links[_aim]
		to = (Vector2(it.x + minf(it.wide * 0.6, 90) - Rows.LEFT, it.y + 9 - down)) * unit
	hand = hand.lerp(to, 1.0 - exp(-delta * 6.0))
	if _rest.visible:
		_rest.queue_redraw()
	if _close.visible:
		_close.queue_redraw()
	_over.queue_redraw()

## Where the growing essay starts, in points of the page.
func _draft_top() -> float:
	return Rows.DOWN + (seat.foot - position.y) / seat.unit

func _room_rows() -> float:
	return maxf(1.0, (Rows.DOWN + size.y / seat.unit - _draft_top() - 3.0) / Type.LEAD)

# How it looks.

## The buttons and the name, which are the same on every page.
func _paint_fixed() -> void:
	_paper.draw_texture_rect(_name, Rect2(_from + Vector2(Sheet.COLUMN, 8), Vector2(410, 45)), false)
	_paper.draw_texture_rect(_buttons, Rect2(_from + Vector2(8, 8), Vector2(Shop.BUTTON.x, Shop.BUTTON.y * Essays.BUTTONS.size())), false)

func _paint_rest() -> void:
	var there := minf(1.0, _age / LOAD)
	_sheet.paint(_rest, _from, down, down + size.y / unit * there * there, INK, ground(lane.color), LINK, _aim if _pressed else -1, lane.color.darkened(0.3))

func _paint_close() -> void:
	var c := lane.color
	var title: String = Essays.ABOUT[lane.index] % stage.song.title
	for other in [stage.song.title, Essays.ESSAYS[lane.index].title]:
		if stage.song.title.is_empty() or Shop.wide(title) > Sheet.WIDE:
			title = other
	Sheet.put_title(_close, _from, title, INK, ground(c))
	_drafts.paint(_close, _from + Vector2(Sheet.COLUMN, _draft_top()), stage.clock, LINK, block(c), on_block(c), 1.0)

func _paint_over() -> void:
	var c := lane.color
	if stage.clock < _all_until:
		_over.draw_rect(Rect2((_from + Vector2(8, 8)) * unit, Vector2(Shop.BUTTON.x, Shop.BUTTON.y * Essays.BUTTONS.size()) * unit), Color(block(c), 0.5))
	_paint_focus()
	_paint_bar()
	if front < 0.5:
		Pointer.paint(_over, "hand" if _aim >= 0 and _beats > 101 else "arrow", hand, 1.5 * seat.s, 1.0 - front * 2)

## The dotted line that goes from link to link when somebody presses the tab key.
func _paint_focus() -> void:
	var box := Rect2((_from + Vector2(8, 8 + Shop.BUTTON.y * _focus)) * unit, Vector2(Shop.BUTTON) * unit)
	for side in [[box.position, Vector2.RIGHT, box.size.x], [box.position + Vector2(0, box.size.y - unit), Vector2.RIGHT, box.size.x],
			[box.position, Vector2.DOWN, box.size.y], [box.position + Vector2(box.size.x - unit, 0), Vector2.DOWN, box.size.y]]:
		for k in int(side[2] / unit):
			_over.draw_rect(Rect2(side[0] + side[1] * k * unit, Vector2.ONE * unit), Color.WHITE if k % 2 else Color.BLACK)

func _paint_bar() -> void:
	var wide: float = Rows.BAR * seat.s
	var x := size.x - wide
	_over.draw_rect(Rect2(x, 0, wide, size.y), Color("f1f1f1"))
	for end in [[0.0, -1.0], [size.y - wide, 1.0]]:
		var mid := Vector2(x + wide / 2, end[0] + wide / 2)
		_over.draw_colored_polygon(PackedVector2Array([mid + Vector2(-0.24, -0.12 * end[1]) * wide, mid + Vector2(0.24, -0.12 * end[1]) * wide, mid + Vector2(0, 0.14 * end[1]) * wide]), Color("505050"))
	var view := size.y / unit
	var part := lerpf(minf(1.0, view / _sheet.tall), 0.10 + 0.5 / (1.0 + _written_shown / 60.0), front)
	var how := lerpf(clampf(_scroll / maxf(1.0, _sheet.tall - view), 0, 1), _written_shown / (_written_shown + 90.0), front)
	var track := size.y - 2 * wide
	var moving := absf(_scroll - _scroll_to) > 1.0 or _written - _written_shown > 0.5
	_over.draw_rect(Rect2(x + wide * 0.1, wide + track * (1.0 - part) * how, wide * 0.8, track * part), Color("888888" if moving else "c1c1c1"))
