extends Control
## The site's own white bar on top of every window: search, name, menus, and the row of categories
## where there is room for it. It is only drawn again when something on it changes.

const Sheet := preload("res://themes/pinterest/sheet.gd")
const QUERIES := ["songs with no high part", "mic stand but cute", "how to sing quieter diy", "duet partner free shipping", "mason jar karaoke", "is humming allowed"]
const PAPER := 0.10     ## How much of the window's color is in the white.

var _sheet: Sheet
var _views := {}
var _tones := {}
var _typed := {}        ## Lane -> what stands in the search field.

func _init(sheet_: Sheet) -> void:
	_sheet = sheet_
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE

## In a small window the row of categories makes way for the words.
func high(box: Rect2, unit: float) -> float:
	return (44.0 + (33.0 if box.size.y > 800 * unit else 0.0)) * unit * 0.92

func dress(views: Dictionary, stage: Node) -> void:
	_views = views
	_tones.clear()
	for i in views:
		_tones[i] = stage.lanes[i].color
	queue_redraw()

## Somebody types into every search field, a letter on each eighth of a beat.
func tick(views: Dictionary, stage: Node) -> void:
	for i in views:
		var at: float = stage.beat / 32.0 + i * 0.37
		var query: String = QUERIES[posmod(floori(at) + i * 2, QUERIES.size())]
		var shown := query.substr(0, int(fposmod(at, 1.0) * 32 * 3))
		if _typed.get(i) != shown or _tones.get(i) != stage.lanes[i].color:
			_typed[i] = shown
			_tones[i] = stage.lanes[i].color
			queue_redraw()

func _draw() -> void:
	for i in _views:
		_one(_views[i].box, _views[i].unit * 0.92, _tones[i], _typed.get(i, ""), high(_views[i].box, _views[i].unit))

func _one(box: Rect2, u: float, tone: Color, typed: String, tall: float) -> void:
	var white := Color("faf7f7").lerp(tone, PAPER)
	var grey := Color("524d4d").lerp(tone.darkened(0.6), 0.5)
	var line := Color("cfcaca").lerp(tone, 0.3)
	var o := box.position
	for k in 4:
		draw_rect(Rect2(o.x, o.y + tall, box.size.x, (1.0 + 1.3 * k) * u), Color(0.13, 0.1, 0.1, 0.13))
	draw_rect(Rect2(o, Vector2(box.size.x, tall)), white)
	var px := int(13 * u)
	var side := 15.0 * u
	# The field and its magnifying glass.
	var field := Rect2(o + Vector2(side, 8 * u), Vector2(190, 28) * u)
	draw_rect(field, Color.WHITE.lerp(tone, 0.04))
	draw_rect(field, line.darkened(0.1), false, u)
	draw_string(_sheet.plain, field.position + Vector2(8, 18.5) * u, typed, HORIZONTAL_ALIGNMENT_LEFT, 176 * u, px, grey)
	var glass := Rect2(field.position + Vector2(190, 0) * u, Vector2(32, 28) * u)
	draw_rect(glass, white)
	draw_rect(glass, line.darkened(0.1), false, u)
	draw_arc(glass.get_center() + Vector2(-1.5, -1.5) * u, 4.6 * u, 0, TAU, 20, grey, 2 * u, true)
	draw_line(glass.get_center() + Vector2(2, 2) * u, glass.get_center() + Vector2(6.5, 6.5) * u, grey, 2.6 * u, true)
	# The name, in the middle.
	var big := int(36 * u)
	var w := _sheet.script_.get_string_size("Pinterest", HORIZONTAL_ALIGNMENT_LEFT, -1, big).x
	var at := o + Vector2(box.size.x / 2 - w / 2, 33 * u)
	var red := tone.darkened(0.12)
	draw_string_outline(_sheet.script_, at + Vector2(0, u), "Pinterest", HORIZONTAL_ALIGNMENT_LEFT, -1, big, int(1.6 * u), Color(1, 1, 1, 0.9))
	draw_string_outline(_sheet.script_, at, "Pinterest", HORIZONTAL_ALIGNMENT_LEFT, -1, big, int(1.2 * u), red)
	draw_string(_sheet.script_, at, "Pinterest", HORIZONTAL_ALIGNMENT_LEFT, -1, big, red)
	# The menus.
	var x := o.x + box.size.x - side
	for word in ["About", "Add  +"]:
		x -= _sheet.bold.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x + (13 * u if word == "About" else 0.0)
		draw_string(_sheet.bold, Vector2(x, o.y + 27 * u), word, HORIZONTAL_ALIGNMENT_LEFT, -1, px, grey)
		if word == "About":
			_arrow(Vector2(o.x + box.size.x - side - 5 * u, o.y + 23 * u), 3.4 * u, grey)
		x -= 24 * u
	if tall < 60 * u:
		return
	_up(box, u, white, line, grey)
	draw_line(o + Vector2(0, 44 * u), o + Vector2(box.size.x, 44 * u), line, u)
	var words := ["Everything", "Ballads", "Duets", "Songs You Know One Line Of", "Popular", "Gifts"]
	var wide := 0.0
	for word in words:
		wide += _sheet.plain.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x + 26 * u
	x = o.x + (box.size.x - wide) / 2
	for word in words:
		var font: Font = _sheet.bold if word == "Everything" else _sheet.plain
		draw_string(font, Vector2(x, o.y + 65 * u), word, HORIZONTAL_ALIGNMENT_LEFT, -1, px, grey)
		x += font.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x
		if word in ["Everything", "Gifts"]:
			_arrow(Vector2(x + 7 * u, o.y + 61 * u), 2.8 * u, grey)
		if word != "Gifts":
			draw_circle(Vector2(x + 15 * u, o.y + 61 * u), 1.3 * u, grey)
		x += 26 * u

## "Scroll to Top", half off the page, as it was.
func _up(box: Rect2, u: float, white: Color, line: Color, grey: Color) -> void:
	var it := Rect2(box.end - Vector2(87, 58) * u, Vector2(72, 80) * u)
	var style := StyleBoxFlat.new()
	style.bg_color = white
	style.border_color = line
	style.set_border_width_all(maxi(1, int(u)))
	style.set_corner_radius_all(int(5 * u))
	style.shadow_color = Color(0.13, 0.1, 0.1, 0.4)
	style.shadow_size = int(4 * u)
	draw_style_box(style, it)
	for n in 2:
		draw_string(_sheet.bold, it.position + Vector2(0, 24 + 18 * n) * u, ["Scroll to", "Top"][n], HORIZONTAL_ALIGNMENT_CENTER, it.size.x, int(14 * u), grey)

func _arrow(at: Vector2, r: float, color: Color) -> void:
	draw_colored_polygon(PackedVector2Array([at + Vector2(-r, -r * 0.5), at + Vector2(r, -r * 0.5), at + Vector2(0, r * 0.7)]), color)
