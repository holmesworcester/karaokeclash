extends Node2D
## One post: a white card with a GIF in it, whose it is, how many notes it has and who left the last one.

const Kit := preload("res://themes/tumblr/kit.gd")
const Copy := preload("res://themes/tumblr/copy.gd")
const Gif := preload("res://themes/tumblr/gif.gd")
const LEFT := 105.0        ## Where cards begin, beside the portraits.
const HEAD := 42.0
const FOOT := 54.0
const ROWS := 14.0         ## A picture that loads comes in so many steps.
const HIGH := HEAD + Gif.HIGH + FOOT

var gif: Gif
var wide := 540.0
var sharp := 1.0
var inks := {}
var notes := 0
var from := 0              ## Who had it before.
var tags := ""
var feed := []             ## [who, what] of the last note.
var fed := 9.0             ## Seconds since then.
var beaten := 9.0          ## Seconds since the heart was last pressed.
var strong := 0.0          ## How hard.
var liked := false
var _before: Gif          ## The picture that this one loads over, row by row,
var _take := 0.0           ## in so many seconds,
var _loading := 0.0        ## of which so many are left.
var _card: StyleBoxFlat

func _init(wide_: float, sharp_: float, inks_: Dictionary, gif_: Gif) -> void:
	wide = wide_
	sharp = sharp_
	inks = inks_
	gif = gif_
	_card = Kit.box(Kit.PAPER, 10, inks.foot)
	add_child(gif)

func open(scene: String, seed_: int) -> void:
	gif.open(scene)
	var lines: Array = Copy.POSTS[scene][1]
	tags = lines[posmod(seed_, lines.size())]
	from = posmod(seed_ * 5 + 3, Copy.BLOGS.size())
	if from == owner_():
		from = (from + 1) % Copy.BLOGS.size()
	notes = 1200 + posmod(seed_ * 7919, 48000)
	feed = [posmod(seed_ * 7 + 1, Copy.BLOGS.size()), Copy.NOTES[posmod(seed_, Copy.NOTES.size())]]
	liked = false

func owner_() -> int:
	return Copy.POSTS[gif.name_][0]

func press(much: float, many: int) -> void:
	notes += many
	liked = true
	beaten = 0.0
	strong = much

func say(who: int, what: String) -> void:
	feed = [who, what]
	fed = 0.0

func load_over(before: Gif, seconds: float) -> void:
	_before = before
	_take = seconds
	_loading = seconds

func picture() -> Rect2:
	return Rect2(LEFT - 0.4, HEAD, wide + 0.8, Gif.HIGH)

func step(delta: float) -> void:
	fed += delta
	_loading -= delta
	beaten += delta
	queue_redraw()

func _draw() -> void:
	var right := LEFT + wide
	draw_colored_polygon(PackedVector2Array([Vector2(LEFT - 9, 33), Vector2(LEFT + 1, 23), Vector2(LEFT + 1, 43)]), Kit.PAPER)
	draw_style_box(_card, Rect2(LEFT, 0, wide, HIGH))
	draw_texture_rect(gif.get_texture(), picture(), false)
	if _loading > 0:
		var here := floorf((1.0 - _loading / _take) * ROWS) / ROWS
		var rest := Rect2(0, here, 1, 1 - here)
		var all := picture()
		var old := _before.get_texture()
		draw_texture_rect_region(old, Rect2(all.position + rest.position * all.size, rest.size * all.size), Rect2(rest.position * old.get_size(), rest.size * old.get_size()))
	# Whose it is.
	var x := LEFT + 20
	for part in [[Copy.BLOGS[owner_()], true], [" reblogged ", false], [Copy.BLOGS[from], true]]:
		var long := Kit.write(self, part[0], Vector2(x, 26), 13, Kit.GREY, sharp)
		if part[1]:
			draw_rect(Rect2(x, 28, long, 1), Color(Kit.GREY, 0.8))
		x += long
	_controls(right)
	# Who was here, and what it is about.
	var y := HEAD + Gif.HIGH
	Kit.write(self, tags, Vector2(LEFT + 20, y + 42), 11.5, Kit.FAINT, sharp, "plain")
	var come := 1.0 - pow(1.0 - clampf(fed / 0.25, 0, 1), 3)
	var row := y + 20 + 9 * (1 - come)
	Kit.portrait(self, feed[0], Rect2(LEFT + 20, row - 13, 17, 17), Color(1, 1, 1, come))
	var long := Kit.write(self, Copy.BLOGS[feed[0]] + " ", Vector2(LEFT + 43, row), 12, Color(inks.link, come), sharp)
	Kit.write(self, feed[1], Vector2(LEFT + 43 + long, row), 12, Color(Kit.TEXT, 0.75 * come), sharp, "plain")

## The count, the arrows and the heart, which jumps when it is pressed.
func _controls(right: float) -> void:
	var kick := strong * exp(-beaten * 7.0)
	var heart := Vector2(right - 29, 21)
	if beaten < 0.5:
		var t := beaten / 0.5
		draw_arc(heart, 16 + 9 * (1 - pow(1 - t, 3)), 0, TAU, 40, Color(inks.link, 0.6 * (1 - t) * minf(1, strong)), 3.5 * (1 - t), true)
	Kit.icon(self, Kit.HEART, heart, 20 * (1 + 0.6 * kick), inks.link if liked else Kit.GREY)
	Kit.icon(self, Kit.REBLOG, Vector2(right - 63, 21), 20 * (1 + 0.3 * kick), Kit.GREY)
	Kit.write(self, Kit.comma(notes) + " notes", Vector2(right - 86, 26 - 3 * kick), 13, Kit.GREY.lerp(inks.link, minf(1, kick * 1.6)), sharp, "bold", HORIZONTAL_ALIGNMENT_RIGHT)
