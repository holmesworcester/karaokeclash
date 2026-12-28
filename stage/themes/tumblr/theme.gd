extends "res://core/theme.gd"
## Four dashboards of about 2012, one in each mic's color. The big photo post is the karaoke picture: an
## animated GIF with the lyrics as its caption. The next one comes on a bar line.

const Kit := preload("res://themes/tumblr/kit.gd")
const Scenes := preload("res://themes/tumblr/scenes.gd")
const Board := preload("res://themes/tumblr/board.gd")
const INK := Color(0.02, 0.02, 0.03)

var text: Lyrics
var label := Lyrics.new(Kit.type("bold"))
var home := CanvasLayer.new()
var boards := {}
var on := {}               ## Lane -> the GIF on its page.
var past := {}             ## Lane -> GIF -> when it had it last.
var cloud := _soft()
var shade: Control
var over: Control
var warm: Array = Scenes.ALL.keys()   ## GIFs that the graphics chip has not seen yet.
var stove := SubViewport.new()

func _ready() -> void:
	big_face = "ArchivoItalic"
	home.layer = 1
	add_child(home)
	stove.size = Vector2i(4, 4)
	stove.render_target_update_mode = SubViewport.UPDATE_DISABLED
	stove.add_child(ColorRect.new())
	add_child(stove)
	text = Lyrics.new(_caption())
	text.gap = 0.085
	shade = sheet(2, _shade)
	over = sheet(5, _over)
	words_on_top()

## How GIFs were captioned: a bold slanted sans in white with a dark rim.
func _caption() -> Font:
	var it := FontVariation.new()
	it.base_font = face("ArchivoItalic")
	var server := TextServerManager.get_primary_interface()
	it.variation_opentype = {server.name_to_tag("wght"): 740, server.name_to_tag("wdth"): 92}
	return it

func arranged() -> void:
	for it in boards.values():
		it.queue_free()
	boards.clear()
	on.clear()
	for i in rects:
		boards[i] = Board.new(stage, stage.lanes[i], rects[i], _pick.bind(i))
		boards[i].ease_off(level)
		home.add_child(boards[i])

func new_song() -> void:
	past.clear()
	for it in boards.values():
		it.new_song()

func ease_off(to: int) -> void:
	super(to)
	for it in boards.values():
		it.ease_off(to)

## The GIF that this page has not had for longest, and that no other page shows now.
func _pick(i: int) -> String:
	var mine: Dictionary = past.get_or_add(i, {})
	var names := Scenes.ALL.keys()
	var best := ""
	for k in names.size():
		var name_: String = names[(k + i) % names.size()]
		if name_ in on.values():
			continue
		if not best or mine.get(name_, -1) < mine.get(best, -1):
			best = name_
	mine[best] = mine.size() + mine.values().reduce(func(a, b): return maxi(a, b), 0) + 1
	on[i] = best
	return best

func tick(delta: float) -> void:
	if warm:
		stove.get_child(0).material = Scenes.look(warm.pop_back())
		stove.get_child(0).size = Vector2(4, 4)
		stove.render_target_update_mode = SubViewport.UPDATE_ONCE
	for i in boards:
		boards[i].step(delta, _free(i))
	shade.queue_redraw()
	over.queue_redraw()

## Whether a window has nothing to read, now and in the next bar.
func _free(i: int) -> bool:
	var lane = stage.lanes[i]
	return lane.shown.is_empty() and not lane.lines.any(func(line): return line.until > stage.bar and line.at < stage.bar + 0.7)

func landed(lane: Lane, mark: Dictionary) -> void:
	if boards.has(lane.index):
		boards[lane.index].landed(mark)

func target(i: int) -> Vector2:
	return boards[i].face() if boards.has(i) else rects[i].get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

func _box(i: int) -> Rect2:
	var it: Rect2 = boards[i].picture()
	return it.grow_individual(-0.016 * it.size.x, -0.03 * it.size.y, -0.016 * it.size.x, -0.05 * it.size.y)

func _px(i: int) -> int:
	return int(minf(rects[i].size.y * 0.155, rects[i].size.x * 0.070))

## The mic's own color, light enough for its dark picture. No other singer's.
static func _sung(tone: Color) -> Color:
	var gold := tone.h > 0.08 and tone.h < 0.2
	var blue := tone.h > 0.5 and tone.h < 0.7
	return Color.from_hsv(tone.h - (0.035 if blue else 0.0), 0.93 if gold else 0.56 if blue else 0.70 if tone.h > 0.2 and tone.h < 0.5 else 0.62, 1.0)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var sung := _sung(lane.color)
	var rim: Color = lane.color.darkened(0.93)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.35), lit = sung if pair.is_empty() else pair[1], rim = rim, edge = 0.22, pop = 0.035, lift = 0.06}
	text.read(canvas, lane, stage, _box(i), _px(i), look, alpha)

## One soft cloud behind the lines, so that they read the same on every picture and while the page moves.
func _shade(canvas: Control) -> void:
	for i in boards:
		var lane = stage.lanes[i]
		var alpha := reading(i)
		if alpha <= 0:
			continue
		var box := _box(i)
		for line in lane.shown:
			var lay := text.lay_out(line, lane, box, _px(i))
			var top := text.top_of(line, lane, box, lay, _px(i))
			var room := Rect2(top.x - lay.width / 2, top.y, lay.width, lay.height).grow_individual(lay.px * 1.1, lay.px * 0.75, lay.px * 1.1, lay.px * 0.75)
			# It ends where the picture ends, unless the page is on the move.
			var seen := room if boards[i].moving() else room.intersection(boards[i].picture())
			var part := Rect2((seen.position - room.position) / room.size * cloud.get_size(), seen.size / room.size * cloud.get_size())
			canvas.draw_texture_rect_region(cloud, seen, part, Color(lane.color.darkened(0.93), 0.80 * alpha * Lyrics.presence(line, lane, stage)))
		boards[i].pop(canvas)

## White in the middle and gone at the edge, broad enough for a line of words.
static func _soft() -> ImageTexture:
	var it := Image.create_empty(64, 32, false, Image.FORMAT_RGBA8)
	for y in 32:
		for x in 64:
			var side := smoothstep(0.0, 0.24, minf(x, 63 - x) / 63.0)
			var high := smoothstep(0.0, 0.5, minf(y, 31 - y) / 31.0)
			it.set_pixel(x, y, Color(1, 1, 1, side * high))
	return ImageTexture.create_from_image(it)

func _over(canvas: Control) -> void:
	var card := title_card()
	if card > 0:
		_title(canvas, card)

## The song's name is an audio post of its own, over all pages.
func _title(canvas: Control, card: float) -> void:
	var size: Vector2 = stage.size
	canvas.draw_rect(Rect2(Vector2.ZERO, size), Color(INK, 0.62 * card))
	var u := size.y / 1080
	var wide := 1240 * u
	var tall := 400 * u
	var drop := pow(1.0 - clampf((stage.clock - stage.song_at) * 1.6, 0, 1), 3) * 140 * u
	var at_ := Vector2((size.x - wide) / 2 + 60 * u, (size.y - tall) / 2 + drop)
	var white := Color(1, 1, 1, card)
	canvas.draw_style_box(Kit.box(Color(0, 0, 0, 0.35 * card), 26 * u), Rect2(at_ + Vector2(0, 12 * u), Vector2(wide, tall)))
	canvas.draw_style_box(Kit.box(white, 26 * u), Rect2(at_, Vector2(wide, tall)))
	canvas.draw_colored_polygon(PackedVector2Array([at_ + Vector2(-20, 74) * u, at_ + Vector2(2, 52) * u, at_ + Vector2(2, 96) * u]), white)
	Kit.portrait(canvas, 0, Rect2(at_ + Vector2(-172, 0) * u, Vector2(140, 140) * u), white)
	var art := Rect2(at_ + Vector2(46, 46) * u, Vector2(308, 308) * u)
	canvas.draw_texture_rect_region(Scenes.plate("nebula"), art, Rect2(200, 200, 620, 620), Color(0.72, 0.42, 0.95, card))
	canvas.draw_texture_rect_region(Scenes.plate("cat"), art, Rect2(0, 20, 700, 700), Color(0.93, 0.80, 1.0, card))
	var x := at_.x + 400 * u
	var room := wide - 446 * u
	var bar := Rect2(x, at_.y + 46 * u, room, 82 * u)
	canvas.draw_style_box(Kit.box(Color("a77dc2", card), 10 * u), bar)
	Kit.icon(canvas, Kit.PLAY, bar.position + Vector2(46, 41) * u, 40 * u, white)
	var gone := clampf((stage.clock - stage.song_at) / 12, 0, 1)
	canvas.draw_rect(Rect2(bar.position + Vector2(92, 36) * u, Vector2(room - 330 * u, 10 * u)), Color(0, 0, 0, 0.18 * card))
	canvas.draw_rect(Rect2(bar.position + Vector2(92, 36) * u, Vector2((room - 330 * u) * gone, 10 * u)), white)
	Kit.write(canvas, "%s plays" % Kit.comma(41200 + int(stage.clock * 7)), bar.position + Vector2(room - 24 * u, 51 * u), 27 * u, white, 1.0, "bold", HORIZONTAL_ALIGNMENT_RIGHT)
	var px := int(104 * u)
	while px > 24 and label.width(stage.song.title, px) > room:
		px = int(px * 0.94)
	var name_: String = stage.song.title
	label.say(canvas, name_, Vector2(x + label.width(name_, px) / 2, at_.y + 214 * u), px, Color(0.13, 0.13, 0.15, card))
	if stage.song.artist:
		var small := int(48 * u)
		label.say(canvas, stage.song.artist, Vector2(x + label.width(stage.song.artist, small) / 2, at_.y + 312 * u), small, Color(0.47, 0.49, 0.53, card))

## Reblogged from one singer to the next: the two arrows fly over, turning, and land on a portrait.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var path := func(k: float) -> Vector2: return a.lerp(b, k) + (b - a).orthogonal() * 0.10 * sin(PI * k)
	if after <= 0:
		var go := t * t * (3 - 2 * t)
		for n in 7:
			var k := maxf(0, go - n * 0.045)
			canvas.draw_circle(path.call(k), (30 - 3.6 * n) * u, Color(from.lerp(to, k), 0.30 * (1 - n / 7.0)))
		canvas.draw_set_transform(path.call(go), go * TAU)
		Kit.icon(canvas, Kit.REBLOG, Vector2.ZERO, (110 + 60 * sin(PI * go)) * u, from.lerp(to, go).lightened(0.55))
		canvas.draw_set_transform(Vector2.ZERO)
	else:
		for n in 2:
			var grow := (150 + (190 + 70 * n) * after) * u
			canvas.draw_style_box(_frame(Color(to.lightened(0.35), 1 - after), 12 * u * (1 - after)), Rect2(b - Vector2.ONE * grow / 2, Vector2.ONE * grow))

static func _frame(color: Color, thick: float) -> StyleBoxFlat:
	var it := StyleBoxFlat.new()
	it.draw_center = false
	it.border_color = color
	it.set_border_width_all(maxi(1, roundi(thick)))
	it.set_corner_radius_all(10)
	return it
