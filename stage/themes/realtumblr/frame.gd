extends Node2D
## The page around the posts: the site's name and its signs, the row of post types and the column on the right.

const Kit := preload("res://themes/realtumblr/kit.gd")
const Copy := preload("res://themes/realtumblr/copy.gd")
const Scenes := preload("res://themes/realtumblr/scenes.gd")
const WIDE := 900.0
const TOP := 72.0          ## Where the dark panel begins.
const SIDE := 215.0
const RIGHT := WIDE - 20 - SIDE
const PALE := Color(1, 1, 1, 0.69)
const FAINT := Color(1, 1, 1, 0.34)

var sharp := 1.0
var tone := Color.WHITE
var own := 0               ## Whose dashboard it is: a mic has no name, but a portrait in its color.
var liked := 4620
var fresh := 3             ## New posts, in the red bubble.
var turn := 0

func _draw() -> void:
	# The ground is a little lighter at the top.
	draw_polygon(PackedVector2Array([Vector2(-3000, -60), Vector2(3000, -60), Vector2(3000, 450), Vector2(-3000, 450)]), PackedColorArray([Kit.SKY, Kit.SKY, Kit.PAGE, Kit.PAGE]))
	draw_rect(Rect2(-3000, 449, 6000, 90000), Kit.PAGE)
	draw_style_box(Kit.box(Kit.PAGE, 14), Rect2(0, TOP, WIDE, 800))
	_signs()
	_types()
	var y := _own(TOP + 20)
	y = _list(y + 18, [[Kit.HEART, "Liked %s posts" % Kit.comma(liked), ""], [Kit.PERSON, "Following 587 blogs", ""], [Kit.MORE, "Find blogs", ""]])
	y = _blogs(y + 18)
	_radar(y + 40)

func _signs() -> void:
	Kit.write(self, "tumblr.", Vector2(15, 54), 46, Color(0, 0, 0, 0.28), sharp, "logo")
	Kit.write(self, "tumblr.", Vector2(15, 53), 46, Color.WHITE, sharp, "logo")
	for n in 5:
		Kit.icon(self, Kit.HOME + n, Vector2(342 + 57 * n, 36), 22, Color.WHITE if n == 0 else Color(1, 1, 1, 0.55), sharp)
	draw_colored_polygon(PackedVector2Array([Vector2(331, TOP + 1), Vector2(342, TOP - 9), Vector2(353, TOP + 1)]), Kit.PAGE)
	var wide := maxf(17, Kit.measure(str(fresh), 11) + 10)
	draw_style_box(Kit.box(Color("e53f29"), 2), Rect2(349, 7, wide, 16))
	draw_colored_polygon(PackedVector2Array([Vector2(352, 22), Vector2(359, 22), Vector2(352, 28)]), Color("e53f29"))
	Kit.write(self, str(fresh), Vector2(349 + wide / 2, 19), 11, Color.WHITE, sharp, "bold", HORIZONTAL_ALIGNMENT_CENTER)
	draw_style_box(Kit.box(Color(0, 0, 0, 0.17), 6), Rect2(RIGHT, 22, SIDE, 28))
	Kit.icon(self, Kit.SEARCH, Vector2(RIGHT + 17, 36), 14, Color(1, 1, 1, 0.45), sharp)
	Kit.write(self, "Search tags & blogs", Vector2(RIGHT + 33, 41), 14, Color(1, 1, 1, 0.37), sharp)

func _types() -> void:
	draw_style_box(Kit.box(Color.WHITE, 6, 5), Rect2(105, TOP + 20, 540, 100))
	draw_colored_polygon(PackedVector2Array([Vector2(97, TOP + 53), Vector2(106, TOP + 44), Vector2(106, TOP + 62)]), Color.WHITE)
	draw_style_box(Kit.box(Color("0a2939"), 5, 4), Rect2(21, TOP + 21, 62, 62))
	Kit.portrait(self, own, Rect2(20, TOP + 20, 64, 64), tone.lerp(Color.WHITE, 0.12))
	for n in 7:
		var x := 112 + 75.0 * (n + 0.5)
		if n:
			for k in 6:
				draw_rect(Rect2(x - 37.5, TOP + 32 + 12.6 * k, 1, 12.6), Color(0, 0, 0, 0.075 * sin(PI * (k + 0.5) / 6)))
			Kit.icon(self, Kit.CAMERA + n - 1, Vector2(x, TOP + 58), 38, Color.WHITE, sharp)
		else:
			Kit.write(self, "Aa", Vector2(x, TOP + 72), 34, Kit.TEXT, sharp, "bold", HORIZONTAL_ALIGNMENT_CENTER)
		Kit.write(self, Copy.LABELS[n], Vector2(x, TOP + 97), 14, Color("575d69"), sharp, "plain", HORIZONTAL_ALIGNMENT_CENTER)

func _module(y: float, tall: float) -> void:
	draw_style_box(Kit.box(Color(0, 0, 0, 0.18), 6), Rect2(RIGHT, y, SIDE, tall))
	draw_style_box(Kit.box(Color("39536c"), 5), Rect2(RIGHT + 1, y + 1, SIDE - 2, tall - 2))

func _rule(y: float) -> void:
	draw_rect(Rect2(RIGHT + 1, y, SIDE - 2, 1), Color(0, 0, 0, 0.17))
	draw_rect(Rect2(RIGHT + 1, y + 1, SIDE - 2, 1), Color(1, 1, 1, 0.04))

func _own(y: float) -> float:
	_module(y, 47 + 4 * 37)
	Kit.write(self, Copy.BLOGS[own], Vector2(RIGHT + 13, y + 20), 14, PALE, sharp)
	Kit.write(self, Copy.BLOGS[own] + ".tumblr.com", Vector2(RIGHT + 13, y + 36), 11, Color("8a9bb0"), sharp, "plain")
	Kit.icon(self, Kit.DOWN, Vector2(RIGHT + 194, y + 24), 15, FAINT, sharp)
	var rows := [[Kit.POSTS, "Posts", "2,311"], [Kit.GRAPH, "Followers", "87"], [Kit.DRAFT, "Drafts", "14"], [Kit.CLOCK, "Queue", "300"]]
	for n in 4:
		_rule(y + 47 + 37 * n)
		_row(y + 47 + 37 * n, rows[n])
	return y + 47 + 4 * 37

func _list(y: float, rows: Array) -> float:
	_module(y, rows.size() * 37)
	for n in rows.size():
		if n:
			_rule(y + 37 * n)
		_row(y + 37 * n, rows[n])
	return y + rows.size() * 37

func _row(y: float, row: Array) -> void:
	Kit.icon(self, row[0], Vector2(RIGHT + 21, y + 19), 16, Color(1, 1, 1, 0.5), sharp)
	Kit.write(self, row[1], Vector2(RIGHT + 40, y + 24), 14, PALE, sharp)
	Kit.write(self, row[2], Vector2(RIGHT + SIDE - 11, y + 23), 12, FAINT, sharp, "bold", HORIZONTAL_ALIGNMENT_RIGHT)

func _blogs(y: float) -> float:
	_module(y, 3 * 41)
	for n in 3:
		var at := y + 41 * n
		var who := posmod(turn * 3 + n * 5 + own, 12)
		if n:
			_rule(at)
		Kit.portrait(self, who, Rect2(RIGHT + 1, at + 1, 40, 40))
		Kit.write(self, Copy.BLOGS[who], Vector2(RIGHT + 50, at + 18), 12, PALE, sharp)
		Kit.write(self, "Suggested by a neighbor", Vector2(RIGHT + 50, at + 33), 11, Color("879cb1"), sharp, "plain")
		draw_style_box(Kit.box(Color(0, 0, 0, 0.22), 3), Rect2(RIGHT + SIDE - 27, at + 10, 19, 19))
		draw_rect(Rect2(RIGHT + SIDE - 23, at + 18, 11, 3), Color(1, 1, 1, 0.6))
		draw_rect(Rect2(RIGHT + SIDE - 19, at + 14, 3, 11), Color(1, 1, 1, 0.6))
	Kit.write(self, "Spotlight", Vector2(RIGHT + 5, y + 3 * 41 + 17), 11, FAINT, sharp, "plain")
	return y + 3 * 41

func _radar(y: float) -> void:
	draw_style_box(Kit.box(Color.WHITE, 4, 4), Rect2(RIGHT, y, SIDE, 137))
	draw_texture_rect(Scenes.plate(["reeds", "sea", "drops"][posmod(turn + own, 3)]), Rect2(RIGHT + 4, y + 4, SIDE - 8, 129), false)
	Kit.portrait(self, posmod(turn + 2, 12), Rect2(RIGHT + 5, y + 145, 25, 25))
	Kit.write(self, Copy.BLOGS[posmod(turn + 2, 12)], Vector2(RIGHT + 40, y + 156), 11, PALE, sharp)
	Kit.write(self, "Radar", Vector2(RIGHT + 40, y + 169), 11, FAINT, sharp, "plain")
