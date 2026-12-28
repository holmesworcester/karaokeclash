extends "res://core/theme.gd"
## A front page of about 2008. Every mic is the first post of its own, and the lyrics are the title.
## Every header has the same still picture of Howl.

const Type := preload("res://themes/singit/type.gd")
const Page := preload("res://themes/singit/page.gd")
const Arrow := preload("res://themes/singit/arrow.gd")
const Wit := preload("res://themes/singit/wit.gd")
const Ink := preload("res://themes/singit/ink.gd")
const EARLY := 0.55     ## Seconds before a line shows that the page is back in its place.

var text := Type.new(face("FrontPage"))
var pages := {}
var pictures := {}
var howl: ImageTexture
var table := CanvasLayer.new()
var air: Control         ## What flies from window to window.
var _passes := []

func _ready() -> void:
	big_face = "FrontPageBold"
	for post in Wit.POSTS:
		if post[4]:
			pictures[post[4]] = _picture("pics/%s.webp" % post[4])
	howl = _picture("howl.webp")
	add_child(table)
	air = sheet(9, _pass_on)
	words_on_top()

func _picture(file: String) -> ImageTexture:
	var img := Image.load_from_file(ProjectSettings.globalize_path("res://themes/singit/" + file))
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)

func arranged() -> void:
	for it in pages.values():
		it.visible = false
	for i in rects:
		if not pages.has(i):
			_open(i)
		pages[i].visible = true
		pages[i].dress(rects[i], stage.lanes[i].color)

func _open(i: int) -> void:
	var it := Page.new()
	it.singer = howl
	it.stage = stage
	it.lane = stage.lanes[i]
	it.plain = face("FrontPage")
	it.bold = face("FrontPageBold")
	it.arial = face("LiberationSans")
	it.logo = face("Poppins")
	it.pictures = pictures
	it.clip_contents = true
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	it.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	table.add_child(it)
	it.forget()
	pages[i] = it

func new_song() -> void:
	for it in pages.values():
		it.forget()

func ease_off(to: int) -> void:
	super(to)
	for it in pages.values():
		it.coarse = to

func on_beat(n: int) -> void:
	for i in rects:
		pages[i].beat(n)

func tick(delta: float) -> void:
	air.queue_redraw()
	for i in rects:
		var it: Page = pages[i]
		it.card = title_card()
		it.due = false
		_measure(i)
		if it.card > 0:
			it.foot = it.title_foot()
		it.tick(delta)

## Where the title begins and ends, a moment before a longer line needs the room. Small type moves out of its way.
func _measure(i: int) -> void:
	var it: Page = pages[i]
	it.foot = it.block().get_center().y + 0.6 * it.em / it.u
	it.brow = it.foot - 1.2 * it.em / it.u
	for line in stage.lanes[i].lines:
		if line.until > stage.bar and line.at < stage.bar + EARLY * stage.tempo:
			it.due = true
			if line.at < stage.bar + 0.25 * stage.tempo:
				var lay: Dictionary = text.lay_out(line, stage.lanes[i], _box(i), it.em)
				var top: float = text.top_of(line, stage.lanes[i], _box(i), lay, it.em).y - rects[i].position.y
				it.brow = minf(it.brow, top / it.u)
				it.foot = maxf(it.foot, (top + lay.height) / it.u)

func landed(lane: Lane, mark: Dictionary) -> void:
	pages[lane.index].landed(mark, word_spot(lane.index, mark.id) - rects[lane.index].position)

func _box(i: int) -> Rect2:
	var it: Page = pages[i]
	var room := it.block()
	return Rect2(rects[i].position + room.position * it.u, room.size * it.u)

func target(i: int) -> Vector2:
	return rects[i].position + pages[i].middle() * pages[i].u

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var ink: Ink = pages[i].ink
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Ink.LINK if pair.is_empty() else pair[0].darkened(0.55), lit = ink.letter, plate = ink.plate if pair.is_empty() else pair[1].darkened(0.2),
			rim = ink.page, edge = 0.0, pop = 0.05, lift = 0.03, dot = ink.faint, dot_lit = ink.strong, caret = ink.deep}
	Type.calm(canvas, Rect2(rects[i].position + pages[i].shade.position, pages[i].shade.size), 0.4 * pages[i].em, Color(ink.page, 0.66 * alpha * pages[i].still))
	text.read(canvas, lane, stage, _box(i), pages[i].em, look, alpha)

## The core's own sheet only adds light, which does not show on a pale page.
func draw_handoff(_canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	_passes.append([a, b, t, after, from, to])

## The turn goes over as a string of votes.
func _pass_on(canvas: Control) -> void:
	var big: float = stage.size.y * 0.055
	for it in _passes:
		var a: Vector2 = it[0]
		var b: Vector2 = it[1]
		var go: float = it[2] * it[2] * (3 - 2 * it[2])
		if it[3] > 0:
			Arrow.draw(canvas, b, big * (1.0 + 3.0 * it[3]), Color(it[5], 0.7 * (1.0 - it[3])))
			continue
		for k in 6:
			var v := maxf(0, go - k * 0.05)
			var at := a.lerp(b, v) + (b - a).orthogonal() * 0.12 * sin(PI * v)
			Arrow.draw(canvas, at, big * (1.0 - 0.13 * k), Color(it[4].lerp(it[5], v), 0.9 - 0.14 * k))
	_passes.clear()
