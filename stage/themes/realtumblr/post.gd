extends Node2D
## One post on the page: whose portrait it stands beside, the white card, its header, its tags, and at the
## foot its notes and three signs. What is in it, `_inside` draws.

const Kit := preload("res://themes/realtumblr/kit.gd")
const Copy := preload("res://themes/realtumblr/copy.gd")
const CARD := 105.0        ## Where cards begin, beside the portraits,
const LEFT := 125.0        ## and where what is in them begins.
const WIDE := 500.0
const HEAD := 46.0
const TAGS := 28.0
const FOOT := 44.0

var who := 0
var from := -1             ## Who had it before,
var source := ""           ## and whose it was at first.
var tags := []
var notes := 0
var sharp := 1.0           ## Points of the screen in one point of the page.
var high := 0.0
var sunk := 0.0           ## How far the portrait has come down beside the card, to stay in view.
var tone := Kit.GREY       ## Of the heart, once it is pressed.
var _liked := false
var _shared := false
var _card := Kit.box(Color.WHITE, 6, 5)
var _frame := Kit.box(Color("0a2939"), 5, 4)

## How high the card is, by a round of drawing on nothing.
func fit() -> void:
	high = roundf(_inside(null, HEAD) + (TAGS if tags else 0.0) + FOOT)
	queue_redraw()

## Draws what is in the card, from `y` down, and answers where it ends. Without a canvas it only measures.
func _inside(_c: CanvasItem, y: float) -> float:
	return y

func _draw() -> void:
	draw_style_box(_card, Rect2(CARD, 0, WIDE + 40, high))
	draw_colored_polygon(PackedVector2Array([Vector2(CARD - 8, 33 + sunk), Vector2(CARD + 1, 24 + sunk), Vector2(CARD + 1, 42 + sunk)]), Color.WHITE)
	draw_style_box(_frame, Rect2(21, 1 + sunk, 62, 62))
	_portrait(Rect2(20, sunk, 64, 64))
	_header()
	var y := _inside(self, HEAD)
	if tags:
		_tags(y + TAGS - 7)
	_foot(high - FOOT)

func _portrait(at: Rect2) -> void:
	Kit.portrait(self, who, at)

func _header() -> void:
	var x := LEFT + Kit.write(self, Copy.BLOGS[who], Vector2(LEFT, 28), 13, Kit.GREY, sharp)
	if from >= 0:
		Kit.icon(self, Kit.REBLOG, Vector2(x + 13, 24), 13, Kit.GREY, sharp)
		x += 26 + Kit.write(self, Copy.BLOGS[from], Vector2(x + 26, 28), 13, Kit.GREY, sharp)
		Kit.icon(self, Kit.PLUS, Vector2(x + 13, 23), 12, Kit.GREY, sharp)
	if source:
		Kit.write(self, "Source: " + source, Vector2(LEFT + WIDE, 28), 13, Color(Kit.GREY, 0.85), sharp, "plain", HORIZONTAL_ALIGNMENT_RIGHT)

func _tags(y: float) -> void:
	var x := LEFT
	for tag: String in tags:
		if x + Kit.measure(tag, 13, "plain") > LEFT + WIDE:
			break
		x += 7 + Kit.write(self, tag, Vector2(x, y), 13, Kit.GREY, sharp, "plain")

## `kick` is how far the heart is in its jump.
func _foot(y: float, kick := 0.0) -> void:
	Kit.write(self, Kit.comma(notes) + " notes", Vector2(LEFT, y + 27), 13, Kit.GREY, sharp)
	Kit.icon(self, Kit.SHARE, Vector2(LEFT + WIDE - 85, y + 22), 21, Kit.GREY, sharp)
	Kit.icon(self, Kit.REBLOG, Vector2(LEFT + WIDE - 49, y + 23), 21, Kit.DONE if _shared else Kit.GREY, sharp)
	Kit.icon(self, Kit.HEART, Vector2(LEFT + WIDE - 13, y + 23), 21, tone if _liked else Kit.GREY, sharp, 1.0 + 0.45 * kick)
