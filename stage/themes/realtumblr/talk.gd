extends "res://themes/realtumblr/post.gd"
## The posts between the GIF sets: a text, a question, a chat, a quote, a song or a photograph.

const Scenes := preload("res://themes/realtumblr/scenes.gd")
const BARS: Array[Color] = [Color("dcdcdc"), Color("cccccc"), Color("bcbcbc"), Color("acacac")]

var it := {}

func _init(it_: Dictionary, sharp_: float) -> void:
	it = it_
	sharp = sharp_
	who = it.who
	from = it.get("from", -1)
	source = it.get("source", "")
	tags = it.tags
	notes = 340 + absi(str(it).hash()) % 61000
	fit()

func _inside(c: CanvasItem, y: float) -> float:
	y = call("_" + it.kind, c, y)
	if it.has("chain"):
		y = _chain(c, it.chain, it.chain.size() - 1, LEFT, y + (10 if it.kind == "photo" else -4))
	return y if it.kind == "photo" and not it.has("chain") else y + 6

## Everybody quotes everybody before them, so it steps to the right with each one.
func _chain(c: CanvasItem, all: Array, n: int, x: float, y: float) -> float:
	var name_: String = Copy.BLOGS[all[n][0]]
	if c:
		var wide := Kit.write(c, name_, Vector2(x, y + 15), 14, Kit.TEXT, sharp, "plain")
		c.draw_rect(Rect2(x, y + 17, wide, 1), Kit.TEXT)
		Kit.write(c, ":", Vector2(x + wide, y + 15), 14, Kit.TEXT, sharp, "plain")
	var top := y + 30
	y = _chain(c, all, n - 1, x + 29, top) + 10 if n else top
	y += Kit.para(c, all[n][1], Vector2(x + 29, y), LEFT + WIDE - x - 29, 14, 20, Kit.TEXT, sharp)
	if c:
		c.draw_rect(Rect2(x + 10, top, 4, y - top), BARS[mini(all.size() - 1 - n, 3)])
	return y

func _lines(c: CanvasItem, list: Array, y: float) -> float:
	for line in list:
		y += Kit.para(c, line, Vector2(LEFT, y), WIDE, 14, 20, Kit.TEXT, sharp) + 10
	return y - 10

func _text(c: CanvasItem, y: float) -> float:
	if it.has("title"):
		y += Kit.para(c, it.title, Vector2(LEFT, y - 4), WIDE, 22, 28, Kit.TEXT, sharp, "bold") + 6
	return _lines(c, it.text, y) if it.has("text") else y

func _ask(c: CanvasItem, y: float) -> float:
	var tall := Kit.para(null, it.question, Vector2.ZERO, WIDE - 40, 16, 23, Kit.TEXT, sharp, "bold") + 30
	if c:
		c.draw_style_box(Kit.box(Color("e7eaec"), 6), Rect2(LEFT, y, WIDE, tall))
		c.draw_colored_polygon(PackedVector2Array([Vector2(LEFT + 25, y + tall - 1), Vector2(LEFT + 39, y + tall - 1), Vector2(LEFT + 32, y + tall + 6)]), Color("e7eaec"))
		Kit.para(c, it.question, Vector2(LEFT + 20, y + 15), WIDE - 40, 16, 23, Color("454e54"), sharp, "bold")
		Kit.write(c, it.asker, Vector2(LEFT + 20, y + tall + 24), 16, Color("595d62"), sharp, "plain")
	return _lines(c, it.text, y + tall + 42)

func _chat(c: CanvasItem, y: float) -> float:
	for n in it.lines.size():
		var line: Array = it.lines[n]
		var name_ := Kit.measure(line[0], 14) + 5
		var tall := Kit.para(null, line[1], Vector2.ZERO, WIDE - 28 - name_, 14, 20, Kit.TEXT, sharp) + 18
		if c:
			c.draw_rect(Rect2(LEFT, y, WIDE, tall + 1), Color("e2e4e7"))
			c.draw_rect(Rect2(LEFT + 1, y + 1, WIDE - 2, tall - 1), Color("fafafa") if n % 2 else Color.WHITE)
			Kit.write(c, line[0], Vector2(LEFT + 14, y + 24), 14, Kit.TEXT, sharp)
			Kit.para(c, line[1], Vector2(LEFT + 14 + name_, y + 9), WIDE - 28 - name_, 14, 20, Kit.TEXT, sharp)
		y += tall
	return y + 1

func _quote(c: CanvasItem, y: float) -> float:
	y += Kit.para(c, "\u201c%s\u201d" % it.text, Vector2(LEFT, y - 4), WIDE, 22, 29, Kit.TEXT, sharp, "bold") + 4
	return y + Kit.para(c, "\u2014  " + it.by, Vector2(LEFT + 20, y), WIDE - 40, 14, 20, Kit.TEXT, sharp)

func _audio(c: CanvasItem, y: float) -> float:
	if c:
		c.draw_style_box(Kit.box(Color.WHITE, 0, 3), Rect2(LEFT, y, 150, 150))
		c.draw_texture_rect_region(Scenes.plate("nebula"), Rect2(LEFT, y, 150, 150), Rect2(200, 200, 620, 620), Color(0.80, 0.55, 0.98))
		c.draw_texture_rect_region(Scenes.plate("cat"), Rect2(LEFT, y, 150, 150), Rect2(0, 20, 700, 700), Color(0.95, 0.86, 1.0))
		var x := LEFT + 170
		c.draw_rect(Rect2(x, y, 330, 50), Color("a77dc2"))
		Kit.icon(c, Kit.PLAY, Vector2(x + 26, y + 25), 20, Color.WHITE, sharp)
		Kit.write(c, Kit.comma(it.plays) + " plays", Vector2(x + 314, y + 30), 13, Color(1, 1, 1, 0.9), sharp, "bold", HORIZONTAL_ALIGNMENT_RIGHT)
		Kit.write(c, it.track, Vector2(x, y + 80), 14, Kit.TEXT, sharp)
		Kit.write(c, it.artist, Vector2(x, y + 101), 14, Kit.TEXT, sharp, "plain")
		Kit.write(c, it.album, Vector2(x, y + 121), 12, Kit.GREY, sharp, "plain")
	return y + 150

func _photo(c: CanvasItem, y: float) -> float:
	if c:
		c.draw_texture_rect(Scenes.plate(it.photo), Rect2(LEFT, y, WIDE, 300), false)
		var over: Array = it.get("over", [])
		for n in over.size():
			for k in 2:
				Kit.write(c, over[n], Vector2(LEFT + WIDE / 2 + 1 - k, y + 158 + 44 * (n - over.size() / 2.0 + 0.5) + 1 - k), 34, Color(1, 1, 1, 0.93) if k else Color(0, 0, 0, 0.35), sharp, "serif", HORIZONTAL_ALIGNMENT_CENTER)
	return y + 300
