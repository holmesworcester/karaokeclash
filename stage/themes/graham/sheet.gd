extends RefCounted
## One page of the site, set in the page's own points: a title, a column of small type, notes, thanks and links.

const Type := preload("res://themes/graham/type.gd")
const Shop := preload("res://themes/graham/shop.gd")
const Essays := preload("res://themes/graham/essays.gd")
const COLUMN := 103.0
const WIDE := 435.0      ## Of the column.
const TITLE := 74.0      ## Where the title's picture starts, and
const TEXT := 110.0      ## the first row of type.

static var _titles := {}

var tall := 0.0
var title := ""
var links: Array[Dictionary] = []   ## {text, x, y, wide}, for the pointer.
var _runs: Array[Dictionary] = []
var _bullets: Array[Vector2] = []
var _rule := -1.0

static func essay(it: Dictionary, title_: String, before := "") -> RefCounted:
	var page := new()
	page.title = title_
	var y := page._text(it.date, TEXT)
	for part in ([before] if before else []) + it.text:
		y = page._text(part, y)
	y = page._text("*Notes*", y)
	for part in it.notes + [it.thanks]:
		y = page._text(part, y)
	y += 21
	for n in it.links.size():
		page._link(it.links[n], Vector2(COLUMN + 14 + 225 * n, y), 13)
	page._rule = y + 79
	page.tall = y + 98
	return page

static func list(it: Dictionary) -> RefCounted:
	var page := new()
	page.title = it.title
	var y: float = page._text(it.lead, TEXT) + 23
	for name_ in it.names:
		page._link(name_, Vector2(COLUMN + 12, y), 11)
		y += 21
	page.tall = y + 40
	return page

## One paragraph and the empty row after it. The answer is where the next one starts.
func _text(text: String, y: float) -> float:
	var words := Type.words(text.replace(" [", "\u00a0["), WIDE)   # A mark stays with its sentence.
	for run in Type.runs(words):
		run.x += COLUMN
		run.y = y + run.row * Type.LEAD
		_runs.append(run)
	return y + (words[-1].row + 2) * Type.LEAD

func _link(text: String, at: Vector2, back: float) -> void:
	links.append({text = text, x = at.x, y = at.y, wide = Type.wide(text)})
	_bullets.append(at + Vector2(-back, 5))

## The picture of a title. Each one is made only once.
static func picture(text: String, ink: Color, ground: Color) -> ImageTexture:
	var key := [text, ink, ground]
	if not _titles.has(key):
		if _titles.size() > 60:
			_titles.clear()
		_titles[key] = Shop.title(text, ink, ground)
	return _titles[key]

## Whatever is between two heights, with the page's corner at `from`. `on` is the link that is pressed.
func paint(canvas: CanvasItem, from: Vector2, top: float, down: float, ink: Color, ground: Color, link: Color, on := -1, pressed := Color.BLACK) -> void:
	if down > TITLE:
		put_title(canvas, from, title, ink, ground)
	for run in _runs:
		if run.y < down and run.y > top - 20:
			Type.put(canvas, run.text, from + Vector2(run.x, run.y + Type.FOOT), link if run.style == Type.LINK else Color.BLACK, run.style)
	for n in links.size():
		if links[n].y < down:
			canvas.draw_rect(Rect2(from + _bullets[n], Vector2(4, 4)), Color("666666"))
			Type.put(canvas, links[n].text, from + Vector2(links[n].x, links[n].y + Type.FOOT), pressed if n == on else link, Type.LINK)
	if _rule > 0 and _rule < down:
		canvas.draw_rect(Rect2(from + Vector2(COLUMN, _rule), Vector2(WIDE, 1)), Color("9a9a9a"))
		canvas.draw_rect(Rect2(from + Vector2(COLUMN, _rule + 1), Vector2(WIDE, 1)), Color("eeeeee"))

static func put_title(canvas: CanvasItem, from: Vector2, text: String, ink: Color, ground: Color) -> void:
	var it := picture(text, ink, ground)
	canvas.draw_texture_rect(it, Rect2(from + Vector2(COLUMN, TITLE), it.get_size() / Shop.SOFT), false)
