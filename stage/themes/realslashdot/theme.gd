extends "res://themes/slashdot/theme.gd"
## The photograph that asked for these themes, as strictly as it goes: Slashdot in the small browser of
## a QNX floppy disk, dot for dot. Only the headlines change, and they are the song.

const Browser := preload("res://themes/realslashdot/browser.gd")
const Headlines := preload("res://themes/realslashdot/titles.gd")
const TALL := 540.0   ## The screen has at least so many dots from top to bottom.

var grain := 2.0      ## Points of the screen to a dot: a whole number, or on a tiny screen a half.

func _init() -> void:
	text = Headlines.new()

func _ready() -> void:
	super()
	big_face = Ink.BOLD

func arranged() -> void:
	for i in sites.keys():
		sites[i].queue_free()
	sites.clear()
	var much: float = stage.size.y / TALL
	grain = floorf(much) if much >= 1 else 1 / ceilf(1 / much)
	for screen in [art, board]:
		screen.size = Vector2i((stage.size / grain).ceil())
	for glass: TextureRect in find_children("*", "TextureRect", true, false):
		glass.size = Vector2(art.size) * grain
		glass.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST if much >= 1 else CanvasItem.TEXTURE_FILTER_LINEAR
	words.size = board.size
	for i in rects:
		sites[i] = Browser.new(stage, stage.lanes[i], _low(rects[i]), first + i, sites.size())
		art.add_child(sites[i])

func _low(rect: Rect2) -> Rect2:
	var from := (rect.position / grain).round()
	return Rect2(from, (rect.end / grain).round() - from)

func landed(lane: Lane, _mark: Dictionary) -> void:
	sites[lane.index].hits += 1

func target(i: int) -> Vector2:
	return (sites[i].room().position + Vector2(100, 20)) * grain

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known * grain if known != null else target(i)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var site: Browser = sites[i]
	if site.singing and alpha >= 0.5:
		text.read(canvas, stage.lanes[i], stage, site.room(), site.slot, _wear.bind(stage.lanes[i], site.ink.bar))

func _wear(line: Dictionary, lane: Lane, bar: Color) -> Dictionary:
	var look := {base = Color.WHITE, block = Color.WHITE, ink = bar, been = Color.BLACK, bar = bar, hit = func(id: int) -> bool: return lane.marks.has(id)}
	var pair: Array = lane.role_colors(line.role)
	if pair:
		look.base = pair[0].lightened(0.5)
		look.block = pair[1].lightened(0.7)
		look.ink = pair[1].darkened(0.6)
	return look

func headline(lane: Lane, line: Dictionary) -> Dictionary:
	return text.lay_out(line, lane, sites[lane.index].room(), sites[lane.index].slot)

## The count in the list and the status line say who is next. A mouse would only run over the words.
func draw_handoff(_canvas: CanvasItem, _a: Vector2, _b: Vector2, _t: float, _after: float, _from: Color, _to: Color) -> void:
	pass
