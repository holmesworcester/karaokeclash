extends "res://core/theme.gd"
## One desktop of 1997 with a program for each mic. It is painted small, point by point, and then shown at twice the
## size or more, without smoothing. So are the lyrics, on a sheet of their own above it.

const Desk := preload("res://themes/office/desk.gd")
const Cards := preload("res://themes/office/cards.gd")
const Tips := preload("res://themes/office/tips.gd")
const Pen := preload("res://themes/office/pen.gd")
const Type := preload("res://themes/office/type.gd")
const SPLASH := Vector2(520, 190)   ## The card with the song's name.
const PROGRAMS := [preload("res://themes/office/writer.gd"), preload("res://themes/office/painter.gd"), preload("res://themes/office/grid.gd"), preload("res://themes/office/slides.gd")]

var point := 2.0           ## Points of the screen to one of the desktop.
var whole := Vector2(960, 540)
var frames := {}           ## Mic -> its window.
var desk: Desk
var cards: Cards
var tips: Tips
var _view := SubViewport.new()
var _windows := Node2D.new()
var _splash := Node2D.new()
var _ink := SubViewport.new()
var _words := Control.new()
var _panes := {}
var _shows: Array[CanvasItem] = []
var _titles := Lyrics.new(Type.outline("LiberationSerifBold"))

func _ready() -> void:
	big_face = "LiberationSansBold"
	for view: SubViewport in [_view, _ink]:
		view.disable_3d = true
		view.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
		view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		add_child(view)
	_ink.transparent_bg = true
	desk = Desk.new(stage)
	desk.frames = frames
	cards = Cards.new(stage)
	cards.frames = frames
	tips = Tips.new(stage, self)
	tips.frames = frames
	_splash.draw.connect(_draw_splash)
	for it in [desk, _windows, cards, tips, desk.bar(), _splash]:
		_view.add_child(it)
	_shows.append(sheet(-10, func(canvas: Control) -> void: _show(canvas, _view, 1.0)))
	words_on_top()

## The same sheet as in any theme, but the letters are set on the coarse grid first.
func words_on_top() -> void:
	_ink.add_child(_words)
	_words.draw.connect(func() -> void:
		for i in rects:
			paint_words(_words, i, reading(i)))
	page = sheet(WORDS, func(canvas: Control) -> void: _show(canvas, _ink, 1.0))
	_ghost = sheet(LENS - 1, func(canvas: Control) -> void:
		for i in rects:
			if stage.lens.bends(i):
				var r := Rect2(rects[i].position / point, rects[i].size / point)
				canvas.draw_texture_rect_region(_ink.get_texture(), rects[i], r, Color(1, 1, 1, 0.85)))
	for it: Control in [page, _ghost]:
		var look := CanvasItemMaterial.new()
		look.blend_mode = CanvasItemMaterial.BLEND_MODE_PREMULT_ALPHA
		it.material = look
		_shows.append(it)

func _show(canvas: Control, view: SubViewport, alpha: float) -> void:
	canvas.draw_texture_rect(view.get_texture(), Rect2(Vector2.ZERO, whole * point), false, Color(1, 1, 1, alpha))

func paint_page() -> void:
	_words.queue_redraw()
	super()

func plan(cast: Array[int], size: Vector2) -> Dictionary:
	return super(cast, size - Vector2(0, Desk.TALL * point))

func arrange() -> void:
	var size: Vector2 = stage.size
	point = maxf(1.0, roundf(size.y / 540)) if size.y > 400 else size.y / 540
	whole = (size / point).ceil()
	for view: SubViewport in [_view, _ink]:
		view.size = Vector2i(whole)
	_words.size = whole
	for it in _shows:
		it.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST if point == roundf(point) else CanvasItem.TEXTURE_FILTER_LINEAR
		it.queue_redraw()
	super()

func pane(i: int) -> Rect2:
	return Rect2((rects[i].position / point).round(), (rects[i].size / point).round())

func arranged() -> void:
	var panes := {}
	for i in frames.keys():
		if not rects.has(i) or frames[i].pen != Pen.of(stage.lanes[i].color):
			frames[i].queue_free()
			frames.erase(i)
	for i in rects:
		panes[i] = pane(i)
		if not frames.has(i):
			frames[i] = PROGRAMS[i].new(stage, stage.lanes[i])
			_windows.add_child(frames[i])
		frames[i].settle(panes[i], rects.size() > 2 and panes[i].size.x < whole.x * 0.75, i)
	desk.settle(whole, panes)
	if panes != _panes:
		_panes = panes
		tips.settle()

func tick(delta: float) -> void:
	desk.step()
	for i in frames:
		frames[i].step(delta)
	cards.step()
	tips.step(delta)
	_splash.queue_redraw()

func on_beat(n: int) -> void:
	for i in frames:
		if stage.lanes[i].heat > 0.4:
			frames[i].bump = 3.0 if posmod(n, 4) == 0 else 1.6
		frames[i].beat(n)

func landed(lane: Lane, mark: Dictionary) -> void:
	if not frames.has(lane.index):
		return
	frames[lane.index].landed(mark)
	if mark.kind == 3 and frames[lane.index].open > 0.5:
		cards.deal(pane(lane.index), frames[lane.index], 1 if frames[lane.index].small else 2)

func type_size(i: int) -> int:
	var r := pane(i)
	return int(minf(r.size.y * 0.16, r.size.x * 0.066) * (0.85 if rects.size() == 1 else 1.0) * (1.0 if frames[i].heavy else 1.12))

func _box(i: int) -> Rect2:
	var r: Rect2 = frames[i].words_box()
	return Rect2(r.position * point, r.size * point)

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = frames[i].text.spot(i, id)
	return known * point if known != null else target(i)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	if alpha <= 0:
		return
	var it: Node2D = frames[i]
	it.under_words(canvas, alpha)
	it.text.read(canvas, stage.lanes[i], stage, it.words_box(), type_size(i), it.look, alpha)

## Sheets of paper fly from one program to the next, as if a file were being copied.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	if after > 0:
		return
	var dot := Vector2.ONE * point
	for k in 4:
		var u := clampf(t * 1.6 - k * 0.2, 0, 1)
		if u <= 0 or u >= 1:
			continue
		var ease_ := u * u * (3 - 2 * u)
		var spot := ((a.lerp(b, ease_) - Vector2(0, sin(PI * u) * 60 * point)) / point).round() * point
		canvas.draw_rect(Rect2(spot - Vector2(10, 13) * point, Vector2(20, 26) * point), from.lerp(to, u).darkened(0.35))
		canvas.draw_rect(Rect2(spot - Vector2(10, 13) * point + dot, Vector2(18, 24) * point), Color.WHITE, false, 2 * point)
		for n in 4:
			canvas.draw_rect(Rect2(spot + Vector2(-6, -7 + n * 4) * point, Vector2(12 - n % 2 * 4, 2) * point), Color.WHITE)

## While nobody has to read, the song's name is on a card like the one a program shows as it starts.
func _draw_splash() -> void:
	var card := title_card()
	if card <= 0:
		return
	var gray: Pen = Pen.of(Desk.PLAIN)
	var r := Rect2(((whole - SPLASH) / 2).round(), SPLASH)
	r = Rect2((r.get_center() - r.size * card / 2).round(), (r.size * card).round())
	gray.box(_splash, r)
	if card < 1:
		return
	_splash.draw_rect(r.grow(-5), Color.WHITE)
	for k in 4:   # A stripe for every mic, and one of them in front.
		_splash.draw_rect(Rect2(r.position + Vector2(5 + k * 26, 5), Vector2(26, r.size.y - 30)), stage.lanes[k].color)
	_splash.draw_texture_rect(gray.large("mic"), Rect2(r.position + Vector2(9, 36), Vector2(96, 96)), false)
	var room := r.size.x - 160
	var px := 46
	while px > 15 and _titles.width(stage.song.title, px) > room:
		px -= 1
	var mid := r.position.x + 130 + room / 2
	_titles.say(_splash, stage.song.title, Vector2(mid, r.position.y + 78), px, Color.BLACK)
	if stage.song.artist:
		_titles.say(_splash, stage.song.artist, Vector2(mid, r.position.y + 124), 20, Color8(0, 0, 128))
	_splash.draw_rect(Rect2(r.position + Vector2(5, r.size.y - 25), Vector2(r.size.x - 10, 20)), Color8(0, 0, 128))
	gray.say(_splash, r.position + Vector2(14, r.size.y - 20), "This song is licensed to: Everybody in the room", Color.WHITE)
