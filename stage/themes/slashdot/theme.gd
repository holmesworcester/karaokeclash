extends "res://core/theme.gd"
## A web page of 2003 on a tiny screen: every window is a browser that shows the site in its mic's color.
## All of it is drawn on 270 lines and scaled up by whole numbers, so every dot is a square.

const Ink := preload("res://themes/slashdot/ink.gd")
const Titles := preload("res://themes/slashdot/titles.gd")
const Site := preload("res://themes/slashdot/site.gd")
const LINES := 270.0

var text := Titles.new()
var dot := 4               ## Points of the screen to a dot.
var art: SubViewport       ## The pages, and
var board: SubViewport     ## the words above them, a point to a dot.
var words: Control
var sites := {}            ## Lane -> Site.
var cards := []            ## The song's name, once for each window that it lies across.
var titled := false
var first := 0

func _ready() -> void:
	big_face = "PollerOne"
	art = _screen(false)
	board = _screen(true)
	words = Ink.layer(board, _words)
	_show(art, -10)
	page = _show(board, WORDS)
	_ghost = sheet(LENS - 1, _torn)
	_ghost.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST

func _screen(clear: bool) -> SubViewport:
	var it := SubViewport.new()
	it.disable_3d = true
	it.transparent_bg = clear
	it.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	it.snap_2d_transforms_to_pixel = true
	it.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(it)
	return it

## A small screen on the large one, dot by dot.
func _show(screen: SubViewport, z: int) -> TextureRect:
	var layer := CanvasLayer.new()
	layer.layer = z
	add_child(layer)
	var glass := TextureRect.new()
	glass.texture = screen.get_texture()
	glass.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	glass.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	glass.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(glass)
	return glass

func arranged() -> void:
	dot = maxi(1, roundi(stage.size.y / LINES))
	for screen in [art, board]:
		screen.size = Vector2i((stage.size / dot).ceil())
	for glass: TextureRect in find_children("*", "TextureRect", true, false):
		glass.size = Vector2(art.size) * dot
	words.size = board.size
	for it in cards:
		it.queue_free()
	cards.clear()
	for i in sites.keys():
		sites[i].queue_free()
	sites.clear()
	for i in rects:
		sites[i] = Site.new(stage, stage.lanes[i], _low(rects[i]), first + i * 3, sites.size())
		art.add_child(sites[i])
		cards.append(Ink.layer(board, _title.bind(sites[i]), true))
		cards[-1].position = sites[i].position
		cards[-1].size = sites[i].size

func _low(rect: Rect2) -> Rect2:
	var from := (rect.position / dot).round()
	return Rect2(from, (rect.end / dot).round() - from)

func new_song() -> void:
	first = int(hash01(stage.song.id) * 97)
	arranged()

func tick(delta: float) -> void:
	for site in sites.values():
		site.step(delta)
	words.queue_redraw()
	if title_card() > 0 or titled:
		for it in cards:
			it.queue_redraw()
	titled = title_card() > 0

func on_beat(beat: int) -> void:
	for site in sites.values():
		site.on_beat(beat)

func landed(lane: Lane, mark: Dictionary) -> void:
	sites[lane.index].hit(mark, word_spot(lane.index, mark.id) / dot)

func target(i: int) -> Vector2:
	var room: Rect2 = sites[i].room()
	return (room.position + Vector2(room.size.x * 0.3, room.size.y * 0.2)) * dot

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known * dot if known != null else target(i)

func _words(canvas: Control) -> void:
	for i in rects:
		if reading(i) > 0:
			paint_words(canvas, i, reading(i))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var site: Site = sites[i]
	if site.rows == 0:
		return
	var lane: Lane = stage.lanes[i]
	text.read(canvas, lane, stage, site.room(), site.slot, _look.bind(lane, site.ink), alpha)

func _look(line: Dictionary, lane: Lane, ink: Ink) -> Dictionary:
	var pair: Array = lane.role_colors(line.role)
	var look := {base = Color.WHITE, block = ink.pale, ink = ink.deep, bar = ink.bar if line.id == lane.line.get("id") else ink.dim, shade = ink.deep,
		hit = func(id: int) -> bool: return lane.marks.has(id)}
	if pair:
		look.base = pair[0].lightened(0.3)
		look.block = pair[1].lerp(Color.WHITE, 0.5)
		look.ink = pair[1].darkened(0.8)
	return look

## How high the bar of a line is.
func title_height(lane: Lane, line: Dictionary) -> float:
	var site: Site = sites[lane.index]
	return text.lay_out(line, lane, site.room(), site.slot).height + (3 if site.large else 0)

## The lens gets letters of its own to bend.
func _torn(canvas: Control) -> void:
	for i in rects:
		if stage.lens.bends(i):
			canvas.draw_texture_rect_region(board.get_texture(), rects[i], _low(rects[i]), Color(1, 1, 1, 0.85))

## The song's name in a window of its own, which opens as windows did: an outline first. Where it lies
## across several pages it takes on the color of each.
func _title(c: Control, site: Site) -> void:
	var card := title_card()
	if card <= 0:
		return
	var ink: Ink = site.ink
	var name_: String = stage.song.title
	var px := 44
	while px > 14 and Ink.wide(name_, Ink.BOLD, px) > board.size.x * 0.8 - 24:
		px -= 2
	var full := Vector2(maxf(Ink.wide(name_, Ink.BOLD, px) + 28, board.size.x * 0.5), px + 60).round()
	var middle := Vector2(board.size) / 2 - site.position
	if card < 1:
		for k in 3:
			var box := full * maxf(0.05, card - k * 0.12)
			c.draw_rect(Rect2((middle - box / 2).round(), box.round()), Color.WHITE if k % 2 else Color.BLACK, false, 1)
		return
	var at := (middle - full / 2).round()
	Ink.fill(c, at.x + 4, at.y + 4, full.x, full.y, Color.BLACK)
	ink.bevel(c, at.x, at.y, full.x, full.y, ink.face_)
	Ink.title_bar(c, at.x + 4, at.y + 4, full.x - 8, px + 12, 14, ink.bar)
	Ink.type(c, name_, at.x + 16, at.y + 7 + px * 0.86, Ink.BOLD, px, Color.BLACK)
	Ink.type(c, name_, at.x + 14, at.y + 5 + px * 0.86, Ink.BOLD, px, Color.WHITE)
	if stage.song.artist:
		Ink.type(c, "%s. Posted by %s" % [stage.song.artist, Site.Posts.POSTERS[0][0]], at.x + 10, at.y + px + 33, Ink.BOLD, 16, Color.BLACK)
	Ink.type(c, "from the next-on-the-playlist dept.", at.x + 10, at.y + px + 48, Ink.BOLD, 12, Color.BLACK)

## A mouse with a tail of older mice runs over to whoever sings next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, _from: Color, to: Color) -> void:
	for k in 6:
		var u := Ink.ease_(t - k * 0.07 + after * 0.4)
		var at := ((a.lerp(b, u) - Vector2(0, sin(PI * u) * stage.size.y * 0.08)) / dot).round() * dot
		for y in Site.ARROW.size():
			for x in 11:
				if Site.ARROW[y][x] == "X":
					canvas.draw_rect(Rect2(at + Vector2(x, y) * dot, Vector2.ONE * dot), to.lerp(Color.WHITE, 0.4) * (1.0 - k / 6.0) * (1.0 - after))
