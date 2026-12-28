extends "res://core/theme.gd"
## The rating site that everybody was on in 2001, with a song in the picture. Each mic has a page in its
## own color. See page.gd for the page, photo.gd for the picture and cast/ for who is in it.

const Type := preload("res://themes/hotornot/type.gd")
const Page := preload("res://themes/hotornot/page.gd")

var text := Lyrics.new(Type.bold())
var pages := {}          ## Lane -> its page.
var home := CanvasLayer.new()
var over: Control

func _ready() -> void:
	big_face = "DejaVuSans-Bold"
	add_child(home)
	over = sheet(5, _over)
	words_on_top()
	text.gap = 0.10

func arranged() -> void:
	for i in pages.keys():
		if not rects.has(i):
			pages[i].queue_free()
			pages.erase(i)
	for i in rects:
		if not pages.has(i):
			pages[i] = Page.new(stage, stage.lanes[i])
			home.add_child(pages[i])
		if Rect2(pages[i].position, pages[i].size) != rects[i]:
			pages[i].place(rects[i], level)

func new_song() -> void:
	for it in pages.values():
		it.fresh()

func ease_off(to: int) -> void:
	super(to)
	for it in pages.values():
		it.sharpen(to)

func tick(delta: float) -> void:
	for it in pages.values():
		it.act(delta, _next)
	over.queue_redraw()

## Somebody who is not on another page.
func _next(who: int) -> int:
	var busy: Array = pages.values().map(func(it): return it.photo.who)
	for k in range(1, 6):
		if not (who + k) % 6 in busy:
			return (who + k) % 6
	return who

func landed(lane: Lane, mark: Dictionary) -> void:
	pages[lane.index].hit(mark)

func target(i: int) -> Vector2:
	return rects[i].position + pages[i].buttons()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else rects[i].position + pages[i].words().get_center()

## The hand of whoever reads this page: on the ten buttons, on the scroll bar, or idly over the picture.
## The hand votes. In the count it is with the words.
func pointer_spot(i: int):
	return null if stage.lanes[i].state in [Lane.READY, Lane.COUNT] else pages[i].hand()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var box: Rect2 = pages[i].words()
	box.position += rects[i].position
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		return {base = Color.WHITE, lit = tone.lerp(Color.WHITE, [0.10, 0.0, 0.08, 0.22][i]), rim = tone.darkened(0.9), edge = 0.26, pop = 0.055, lift = 0.05,
			shade = Color(0, 0, 0, 0.45), drop = Vector2(0.03, 0.07)}
	text.read(canvas, lane, stage, box, int((62 if pages[i].right > 0 else 52) * rects[i].size.y / 540), look, alpha)

## The title is what is being rated until somebody sings.
func _over(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var u: float = stage.size.y / 540
	var big := 60
	while big > 16 and Type.bold().get_string_size(stage.song.title, HORIZONTAL_ALIGNMENT_LEFT, -1, big).x > 760:
		big -= 1
	var wide := maxf(520, Type.bold().get_string_size(stage.song.title, HORIZONTAL_ALIGNMENT_LEFT, -1, big).x + 70)
	var box := Rect2(480 - wide / 2, 196 - 14 * (1 - card), wide, 148)
	var fill := func(r: Rect2, c: Color) -> void: canvas.draw_rect(Rect2((r.position * u).round(), (r.size * u).round()), Color(c, c.a * card))
	var say := func(font: Font, px: int, x: float, y: float, words: String, c: Color, align: float) -> void:
		var far := font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, int(px * u)).x
		font.draw_string(canvas.get_canvas_item(), Vector2(x * u - far * align + (stage.size.x - 960 * u) / 2, y * u).round(), words, HORIZONTAL_ALIGNMENT_LEFT, -1, int(px * u), Color(c, card))
	box.position.x += (stage.size.x / u - 960) / 2
	fill.call(box.grow(4), Color.BLACK)
	fill.call(box, Page.AMBER)
	box.position.x -= (stage.size.x / u - 960) / 2
	say.call(Type.bold(), 13, 480, box.position.y + 20, "Please select a singer to hear the next song.", Color.BLACK, 0.5)
	say.call(Type.bold(), big, 480, box.position.y + 30 + big, stage.song.title, Color.BLACK, 0.5)
	say.call(Type.bold(), 13, box.position.x + 10, box.end.y - 30, "NOT", Color("006699"), 0.0)
	say.call(Type.bold(), 13, box.end.x - 10, box.end.y - 30, "HOT", Color("cc3300"), 1.0)
	for n in 10:
		var far := (wide - 104) / 10
		fill.call(Rect2(box.position.x + 52 + far * n + (stage.size.x / u - 960) / 2, box.end.y - 37, far + 0.5, 6), Color(Page.SCALE[n]))
	say.call(Type.plain(), 13, 480, box.end.y - 11, stage.song.artist, Color.BLACK, 0.5)
