extends "res://core/theme.gd"
## Four blog dashboards of late 2013, each with a set of animated GIFs in its mic's color. The lines of the
## song are the captions of the set, as people cut films up into sentences then.

const Kit := preload("res://themes/realtumblr/kit.gd")
const Scenes := preload("res://themes/realtumblr/scenes.gd")
const Board := preload("res://themes/realtumblr/board.gd")
const Captions := preload("res://themes/realtumblr/captions.gd")
const INK := Color(0.02, 0.02, 0.03)

var texts := {}            ## Lane -> its captions.
var label := Lyrics.new(Kit.type("bold"))
var home := CanvasLayer.new()
var boards := {}
var on := {}               ## Lane -> the GIF on its page.
var past := {}             ## Lane -> GIF -> when it had it last.
var over: Control
var sent := []             ## Arrows on their way: [where, how large, color].
var warm := []             ## Photographs that the graphics chip has not seen yet.
var stove := SubViewport.new()

func _ready() -> void:
	big_face = "LiberationSansBoldItalic"
	home.layer = 1
	add_child(home)
	stove.size = Vector2i(4, 4)
	stove.render_target_update_mode = SubViewport.UPDATE_DISABLED
	stove.add_child(ColorRect.new())
	stove.get_child(0).material = Scenes.look(5.0)
	for shot in range(0, 7, 2):
		for kind in Scenes.ALL:
			warm.push_front([kind, [shot, (shot + 1) % 7]])
	add_child(stove)
	over = sheet(5, _over)
	words_on_top()

## How GIFs were captioned: Arial, bold and slanted, in white with a thin dark edge, and squeezed a little.
func _captions(i: int) -> Captions:
	var it := FontVariation.new()
	it.base_font = Kit.type("slant")
	it.variation_transform = Transform2D(Vector2(0.90, 0), Vector2(0, 1), Vector2.ZERO)
	it.spacing_glyph = -int(_px(i) * 0.0485)
	var lines := Captions.new(it)
	lines.strip = boards[i].strip
	return lines

func arranged() -> void:
	for it in boards.values():
		it.queue_free()
	boards.clear()
	on.clear()
	for i in rects:
		boards[i] = Board.new(stage, stage.lanes[i], rects[i], _pick.bind(i))
		boards[i].ease_off(level)
		home.add_child(boards[i])
		texts[i] = _captions(i)

func new_song() -> void:
	past.clear()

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
		var next: Array = warm.pop_back()
		Scenes.develop(stove.get_child(0).material, next[0], next[1])
		stove.get_child(0).size = Vector2(4, 4)
		stove.render_target_update_mode = SubViewport.UPDATE_ONCE
	for i in boards:
		boards[i].step(delta, _free(i))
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
	var known = texts[i].spot(i, id) if texts.has(i) else null
	return known if known != null else _box(i).get_center()

func _box(i: int) -> Rect2:
	var it: Rect2 = boards[i].strip(0).merge(boards[i].strip(stage.lanes[i].rows - 1))
	return it.grow_individual(-0.008 * it.size.x, 0, -0.008 * it.size.x, 0)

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
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.35), lit = sung if pair.is_empty() else pair[1], rim = rim, edge = 0.17, pop = 0.035, lift = 0.06}
	texts[i].read(canvas, lane, stage, _box(i), _px(i), look, alpha)

func _over(canvas: Control) -> void:
	var u: float = stage.size.y / 1080
	for it in sent:
		var mid: Vector2 = it[0] + Vector2(42, 42) * u
		canvas.draw_circle(mid + Vector2(0, 2) * u, 29 * u * it[1], Color(0, 0, 0, 0.35 * it[2].a), true, -1, true)
		canvas.draw_circle(mid, 28 * u * it[1], Color(1, 1, 1, it[2].a), true, -1, true)
		canvas.draw_circle(mid, 24 * u * it[1], it[2], true, -1, true)
		Kit.icon(canvas, Kit.REBLOG, mid, 30 * u, Color(1, 1, 1, it[2].a), 1.0, it[1])
	sent.clear()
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
	canvas.draw_style_box(Kit.box(white, 14 * u, roundi(11 * u)), Rect2(at_, Vector2(wide, tall)))
	canvas.draw_colored_polygon(PackedVector2Array([at_ + Vector2(-20, 74) * u, at_ + Vector2(2, 52) * u, at_ + Vector2(2, 96) * u]), white)
	Kit.portrait(canvas, 0, Rect2(at_ + Vector2(-172, 0) * u, Vector2(140, 140) * u), white)
	var art := Rect2(at_ + Vector2(46, 46) * u, Vector2(308, 308) * u)
	canvas.draw_texture_rect_region(Scenes.plate("nebula"), art, Rect2(200, 200, 620, 620), Color(0.72, 0.42, 0.95, card))
	canvas.draw_texture_rect_region(Scenes.plate("cat"), art, Rect2(0, 20, 700, 700), Color(0.93, 0.80, 1.0, card))
	var x := at_.x + 400 * u
	var room := wide - 446 * u
	var bar := Rect2(x, at_.y + 46 * u, room, 82 * u)
	canvas.draw_style_box(Kit.box(Color("a77dc2", card), 0), bar)
	Kit.icon(canvas, Kit.PLAY, bar.position + Vector2(46, 41) * u, 40 * u, white, 1.0)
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

## Reblogged from one singer to the next: the badge goes over from the corner of one portrait to that of the other, and
## leaves the count to be read. The canvas that is handed in adds light, which white paper swallows, so `_over` draws it.
func draw_handoff(_canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var go := t * t * (3 - 2 * t)
	if after > 0:
		sent.append([b, 1.0 + 0.5 * after, Color(to.darkened(0.12), 1.0 - after)])
	else:
		sent.append([a.lerp(b, go) + (b - a).orthogonal() * 0.10 * sin(PI * go), 1.0, from.lerp(to, go).darkened(0.12)])
