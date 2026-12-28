extends Control
## One window: a rating page of 2001 in its mic's color, laid out in the points of a page 540 high.
## Somebody is reading it. Their hand scrolls down to the picture as the count runs, and rates every word.

const Lane := preload("res://core/lane.gd")
const Type := preload("res://themes/hotornot/type.gd")
const Copy := preload("res://themes/hotornot/copy.gd")
const Led := preload("res://themes/hotornot/led.gd")
const Photo := preload("res://themes/hotornot/photo.gd")
const BLUE := Color("0000ff")
const AMBER := Color("ffcc33")
const BAR := 64.0            ## What scrolls away: the strip that tells how it works.
const TOP := 102.0           ## Where the picture starts once it has.
const FOOT := 20.0
const SIDE := 124.0          ## The column on the left.
const FLIGHT := 0.62         ## Seconds that a rating takes to the average.
const SCALE := ["204080", "202f70", "3f2060", "5f2050", "7f1f4f", "90103f", "b0102f", "cf0f1f", "e0000f", "f00000"]   ## From NOT to HOT.

var stage: Node
var lane
var photo: Photo
var unit := 1.0              ## Points of the screen to one of the page.
var wide := 960.0            ## The page is this wide,
var right := 0.0             ## and has a second column of this width where there is room.
var picture := Rect2()       ## In the page, once it has scrolled.
var votes := 1284.0
var rating := 8.6
var _sheet := Control.new()
var _still := Control.new()
var _print := ColorRect.new()
var _live := Control.new()
var _snaps := []
var _snap := 0
var _rolled := 0.0           ## The votes as shown.
var _scroll := 0.0
var _roll := 0.0
var _want := 0.0             ## Which part of the scroll the reader has asked for.
var _picked := 0             ## The button that was clicked last, or none.
var _pick_at := -9.0
var _press_at := -9.0
var _rated := 9
var _at := Vector2(860, 60)
var _rush := Vector2.ZERO
var _due := false
var _shot := false
var _swap_bar := -99.0
var _swap_beat := -99.0
var _fly_at := -99.0
var _young := 0              ## Frames since it was made: the first picture has to be taken before it can be small.
var _dice := RandomNumberGenerator.new()
var _count := 0
var _asked := 0.0            ## How much shade the words need.
var _thrown := []            ## Ratings on their way from a button to the average: [number, when].
var _added_at := -9.0

func _init(stage_: Node, lane_) -> void:
	stage = stage_
	lane = lane_
	_dice.seed = lane.index + 5
	votes = 1284.0 + 417 * lane.index
	_rolled = votes
	clip_contents = true
	mouse_filter = MOUSE_FILTER_IGNORE
	photo = Photo.new(lane.color)
	add_child(photo)
	photo.invite((lane.index + 3) % 6)
	for n in 2:
		_snaps.append(_snapper())
	add_child(_sheet)
	for part in [_still, _print, _live]:
		_sheet.add_child(part)
	_print.material = photo.look
	for part in [_sheet, _still, _print, _live]:
		part.mouse_filter = MOUSE_FILTER_IGNORE
	_still.draw.connect(_draw_still)
	_live.draw.connect(_draw_live)

## Takes a still of the picture, for the small frame.
func _snapper() -> SubViewport:
	var view := SubViewport.new()
	view.disable_3d = true
	view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	var paper := TextureRect.new()
	paper.texture = photo.get_texture()
	paper.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	paper.set_anchors_preset(Control.PRESET_FULL_RECT)
	view.add_child(paper)
	add_child(view)
	return view

func place(rect: Rect2, level: int) -> void:
	position = rect.position
	size = rect.size
	unit = rect.size.y / 540.0
	if absf(unit - roundf(unit)) < 0.06:
		unit = roundf(unit)
	wide = rect.size.x / unit
	right = 214.0 if wide > 1300 else 0.0
	picture = Rect2(SIDE, TOP, wide - SIDE - 20 - right, 540 - TOP - FOOT)
	_sheet.size = Vector2(rect.size.x, rect.size.y + BAR * unit)
	for part in [_still, _live]:
		part.size = _sheet.size
	var hole := _box(picture)
	_print.position = hole.position + Vector2(0, _px(BAR))
	_print.size = hole.size
	photo.look.set_shader_parameter("px", picture.size * maxf(1.0, unit * 0.75))
	photo.widen(picture.size.x / picture.size.y)
	sharpen(level)
	for snap in _snaps:
		snap.size = Vector2i(picture.size * unit * 0.5)
	_young = 0
	_still.queue_redraw()

func sharpen(level: int) -> void:
	photo.size = Vector2i((picture.size * unit * [0.85, 0.7, 0.6, 0.5, 0.4][level]).max(Vector2(16, 16)))
	photo.msaa_3d = Viewport.MSAA_4X if level == 0 else Viewport.MSAA_2X if level < 3 else Viewport.MSAA_DISABLED

func fresh() -> void:
	votes = 1284.0 + 417 * lane.index
	_rolled = votes
	rating = 8.6
	_due = false

## Where the words go, on the window.
func words() -> Rect2:
	var box := Rect2(picture.position.x + 8, picture.position.y + 0.425 * picture.size.y, picture.size.x - 16, 0.525 * picture.size.y)
	return Rect2(box.position * unit, box.size * unit)

## The row of buttons, on the window.
func buttons() -> Vector2:
	return Vector2(_box_left() + 234, 38) * unit

func _box_left() -> float:
	return picture.get_center().x - 234

func _radio(n: int) -> Vector2:
	return Vector2(_box_left() + 53 + 37.0 * (n - 1) + 7, 36)

# What happens.

func hit(mark: Dictionary) -> void:
	votes += _dice.randi_range(3, 9) * (1 + mark.grade)
	rating = minf(9.94, rating + (9.99 - rating) * 0.0025 * (1 + mark.grade))
	if mark.kind != 3:
		_thrown.append([clampi(7 + mark.grade, 8, 10), stage.clock])
	match mark.kind:
		0:
			_click(clampi(7 + mark.grade, 8, 10))
			if mark.grade == 3:
				photo.pop(0.35, stage.clock)
		1, 2:
			_click(10)
			photo.pop(0.6, stage.clock)
		3:
			_click(clampi(7 + mark.grade, 8, 10))
			photo.pop(1.0, stage.clock)
			photo.guest.pose(stage.beat)
	if mark.grade >= 2 and absf(stage.bar - _swap_bar) > (1.4 if mark.kind == 3 else 2.4):
		_due = true

func since_pick() -> float:
	return stage.clock - _pick_at

func _click(n: int) -> void:
	_picked = n
	_rated = n
	_pick_at = stage.clock

func act(delta: float, next: Callable) -> void:
	_young += 1
	if _young == 4:
		_take()
	elif _young == 6:
		photo.invite(next.call(photo.who))
		_still.queue_redraw()
	_turn_page(next)
	_scroll_down(delta)
	_reach(delta)
	photo.act(delta, stage, lane)
	_rolled += (votes - _rolled) * (1.0 - exp(-delta * 7.0))
	var load_ := clampf((stage.beat - _swap_beat) / 1.25, 0, 1) if stage.rate > 0 else 1.0
	photo.look.set_shader_parameter("load", load_ if _young > 6 else 0.0)
	var box := words()
	var y := _scroll
	var mid := (box.get_center() / unit + Vector2(0, y - picture.position.y - BAR)) - Vector2(picture.position.x, 0)
	photo.look.set_shader_parameter("cloud", Vector4(mid.x / picture.size.x, mid.y / picture.size.y, 0.62, 0.36))
	photo.look.set_shader_parameter("shade", smoothstep(0.0, 1.0, _asked))
	photo.frame((box.position.y / unit + 4 + y - picture.position.y - BAR) / picture.size.y, smoothstep(0.0, 1.0, _asked))
	_asked = move_toward(_asked, 0.0 if lane.shown.is_empty() else 1.0, delta * 2.5)
	_live.queue_redraw()

## The next picture comes on the bar line, and the old one goes to the small frame on the left.
func _turn_page(next: Callable) -> void:
	if not _due or stage.rate <= 0 or _young < 8:
		return
	var left: float = 1.0 - fposmod(stage.bar, 1.0)
	if not _shot and left < 0.12 * stage.tempo / 0.5:
		_shot = true
		_swap_bar = ceilf(stage.bar + 0.001)
		_take()
	elif _shot and stage.bar >= _swap_bar:
		_shot = false
		_due = false
		_swap_beat = _swap_bar * 4
		_fly_at = stage.clock
		photo.invite(next.call(photo.who))
		_still.queue_redraw()

func _take() -> void:
	_snap = 1 - _snap
	_snaps[_snap].render_target_update_mode = SubViewport.UPDATE_ONCE

func _scroll_down(delta: float) -> void:
	match lane.state:
		Lane.SING:
			_want = 1.0
		Lane.COUNT:
			_want = maxf(_want, (5 - lane.count) / 4.0)
			if lane.count != _count:
				_press_at = stage.clock
		Lane.REST:
			_want = 0.0
	_count = lane.count
	if stage.rate <= 0 and not lane.line:
		_want = 0.0
	_roll += ((_want * BAR - _scroll) * 420.0 - _roll * 27.0) * delta
	_scroll += _roll * delta
	_sheet.position.y = -_px(_scroll)

## Where the reader's hand is, on the screen.
func hand() -> Vector2:
	return position + _at * unit

## And where it is going.
func _reach(delta: float) -> void:
	var beat: int = floori(stage.beat)
	var to := Vector2(wide - 90 + 26 * sin(stage.clock * 0.5), 300 + 60 * sin(stage.clock * 0.37 + lane.index))
	if lane.state == Lane.SING:
		to = _radio(_picked if since_pick() < 0.5 else [9, 10, 9, 8][posmod(beat, 4)]) + Vector2(3, 5)
	if stage.rate <= 0:
		to = Vector2(wide - 110, 300)
	_rush += ((to - _at) * 520.0 - _rush * 38.0) * delta
	_at += _rush * delta

# How it is drawn. Everything is in points of the page.

func _px(y: float) -> float:
	return roundf(y * unit)

func _box(r: Rect2) -> Rect2:
	var a := (r.position * unit).round()
	return Rect2(a, ((r.end * unit).round() - a).max(Vector2.ONE))

func _fill(on: Control, x: float, y: float, w: float, h: float, color: Color) -> void:
	on.draw_rect(_box(Rect2(x, y, w, h)), color)

## Sunken and raised edges, as every window had them.
func _edge(on: Control, x: float, y: float, w: float, h: float, up: bool, face: Color) -> void:
	var light := Color.WHITE
	var dark := face.darkened(0.45)
	_fill(on, x, y, w, h, Color(0.1, 0.1, 0.1) if up else light)
	_fill(on, x, y, w - 1, h - 1, light if up else dark)
	_fill(on, x + 1, y + 1, w - 2, h - 2, dark if up else face.lightened(0.3))
	_fill(on, x + 1, y + 1, w - 3, h - 3, face if up else Color(0.25, 0.25, 0.25))
	_fill(on, x + 2, y + 2, w - 4, h - 4, face if up else light)

## Type on its line. `align` 0, 0.5 or 1 puts x at its start, middle or end. Answers how wide it is.
func _say(on: Control, font: Font, px: int, x: float, y: float, text: String, color: Color, align := 0.0) -> float:
	var real := maxi(1, roundi(px * unit))
	var far := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, real).x
	font.draw_string(on.get_canvas_item(), Vector2(roundf(x * unit - far * align), _px(y)), text, HORIZONTAL_ALIGNMENT_LEFT, -1, real, color)
	return far / unit

func _wide(font: Font, px: int, text: String) -> float:
	return font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, maxi(1, roundi(px * unit))).x / unit

func _link(on: Control, font: Font, px: int, x: float, y: float, text: String, align := 0.0, color := BLUE) -> float:
	var far := _say(on, font, px, x, y, text, color, align)
	_fill(on, x - far * align, y + (1 if px < 12 else 2), far, 1 if px < 18 else 2, color)
	return far

func ground() -> Color:
	return Color.WHITE.lerp(lane.color, 0.30)

## The site's own red, in this mic's color, dark enough for white type.
func accent() -> Color:
	var c: Color = lane.color
	return Color.from_hsv(c.h, minf(1.0, c.s * 1.15), minf(c.v, [0.80, 0.70, 0.52, 0.80][lane.index]))

func _draw_still() -> void:
	var on := _still
	var bold := Type.bold()
	var plain := Type.plain()
	var red := accent()
	_fill(on, 0, 0, wide, 540 + BAR + 2, ground())
	# How it works.
	_fill(on, 0, 0, wide - 16, 60, red)
	var mid := (wide - 16) / 2
	_say(on, bold, 24, mid - 272, 29, "How It Works", Color.WHITE)
	for n in 3:
		_say(on, bold, 13, mid - 68, 19 + 16 * n, Copy.STEPS[n], Color.WHITE)
	# The head.
	var y := BAR
	var x := 8.0
	x += _say(on, bold, 32, x, y + 34, "HOT", red) + 7
	x += _say(on, bold, 24, x, y + 34, "or", Color.BLACK) + 7
	x += _say(on, bold, 32, x, y + 34, "NOT", Color("006699")) + 7
	_say(on, bold, 24, x, y + 34, "?", Color.BLACK)
	for n in 2:
		_say(on, bold, 10, 9, y + 51 + 13 * n, Copy.SEEN[n], red)
	# The rating box.
	x = _box_left()
	_fill(on, x, y + 2, 468, 74, Color.BLACK)
	_fill(on, x + 3, y + 5, 462, 68, AMBER)
	_say(on, bold, 13, x + 234, y + 20, "Please select a rating to see the next picture.", Color.BLACK, 0.5)
	for n in range(1, 11):
		_button(on, _radio(n) + Vector2(0, y))
		_say(on, plain, 10, _radio(n).x + 9, y + 40, str(n), Color.BLACK)
	_say(on, bold, 13, x + 9, y + 64, "NOT", Color("006699"))
	_say(on, bold, 13, x + 459, y + 64, "HOT", Color("cc3300"), 1.0)
	for n in 10:
		_fill(on, x + 46 + 37.6 * n, y + 57, 38, 5, Color(SCALE[n]))
	# Beside it.
	if wide - 20 - x - 468 > 150:
		var at := (x + 468 + wide - 20) / 2 + 4
		_say(on, bold, 18, at, y + 26, "How HOT are", red, 0.5)
		var far := _say(on, Type.slanted(), 18, at - 6, y + 46, "you", red, 0.5)
		_say(on, bold, 18, at + far / 2 + 2, y + 46, "?", red)
		_link(on, bold, 13, at, y + 66, "Submit your song", 0.5)
	_draw_choices(on, y + 80)
	# Under the picture.
	var guest: Dictionary = Copy.CAST[photo.who]
	var line := "You can share this picture with a friend:  "
	var far := _wide(plain, 10, line)
	var url := "http://www.hotornot.com/r/?eid=%s&key=%s" % [guest.id, ["EMR", "NNL", "WMV", "HJX"][lane.index]]
	var both := far + _wide(bold, 13, url)
	var from := picture.get_center().x - both / 2
	_say(on, plain, 10, from, 534 + BAR, line, Color.BLACK)
	_say(on, bold, 13, from + far, 534 + BAR, url, red)
	_fill(on, picture.position.x - 1, picture.position.y + BAR - 1, picture.size.x + 2, picture.size.y + 2, red)
	_draw_column(on)
	if right > 0:
		_draw_praise(on)

## Who to show, and what this one is into.
func _draw_choices(on: Control, y: float) -> void:
	var guest: Dictionary = Copy.CAST[photo.who]
	var x := picture.position.x
	x += _say(on, Type.plain(), 13, x, y + 14, "Show me", Color.BLACK) + 5
	for words_: String in [guest.list, "of any age"]:
		var far := _wide(Type.system(), 13, words_) + 28
		_edge(on, x, y - 1, far, 20, false, Color(0.83, 0.82, 0.78))
		_edge(on, x + far - 18, y + 1, 16, 16, true, Color(0.83, 0.82, 0.78))
		var tip := Vector2(x + far - 10, y + 11) * unit
		on.draw_colored_polygon(PackedVector2Array([tip, tip + Vector2(-3.5, -3.5) * unit, tip + Vector2(3.5, -3.5) * unit]), Color.BLACK)
		_say(on, Type.system(), 13, x + 5, y + 13.5, words_, Color.BLACK)
		x += far + 5
	var end := picture.end.x
	for n in range(guest.keys.size() - 1, -1, -1):
		var far := _wide(Type.plain(), 10, guest.keys[n]) + 6
		_fill(on, end - far, y + 2, far, 15, AMBER)
		_link(on, Type.plain(), 10, end - far + 3, y + 13, guest.keys[n])
		end -= far + 5
	_say(on, Type.plain(), 10, end - 2, y + 13, "My keywords:", Color.BLACK, 1.0)

func _button(on: Control, at: Vector2) -> void:
	var c := at * unit
	on.draw_circle(c, 6.5 * unit, Color(0.45, 0.42, 0.35), true, -1, true)
	on.draw_circle(c + Vector2(0.6, 0.6) * unit, 5.9 * unit, Color(1, 1, 0.97), true, -1, true)
	on.draw_circle(c + Vector2(0.2, 0.2) * unit, 5.2 * unit, Color(0.25, 0.24, 0.22), true, -1, true)
	on.draw_circle(c + Vector2(0.4, 0.4) * unit, 4.7 * unit, Color.WHITE, true, -1, true)

func _draw_column(on: Control) -> void:
	var y := TOP + BAR
	var red := accent()
	var pale := ground().lerp(Color.WHITE, 0.55)
	_fill(on, 5, y - 1, 113, 212, red)
	_fill(on, 6, y, 111, 210, pale)
	_say(on, Type.bold(), 10, 61.5, y + 14, "Official Rating", red, 0.5)
	_say(on, Type.plain(), 10, 61.5, y + 59, "based on", Color.BLACK, 0.5)
	# The way in, for singers who have been here before.
	y += 220
	_fill(on, 5, y, 113, 87, red)
	_fill(on, 6, y + 15, 111, 71, ground().lerp(lane.color, 0.22))
	_say(on, Type.bold(), 10, 61.5, y + 11, "User Login", Color.WHITE, 0.5)
	for n in 2:
		_say(on, Type.plain(), 10, 9, y + 30 + 21 * n, ["Username", "Password"][n], Color.BLACK)
		_edge(on, 64, y + 18 + 21 * n, 51, 18, false, Color(0.83, 0.82, 0.78))
	_edge(on, 36, y + 61, 50, 21, true, Color(0.83, 0.82, 0.78))
	_say(on, Type.system(), 13, 61, y + 76, "Login", Color.BLACK, 0.5)
	for n in Copy.LINKS.size():
		_link(on, Type.plain(), 10, 61.5, y + 104 + 14 * n, Copy.LINKS[n], 0.5)

func _draw_praise(on: Control) -> void:
	var x := picture.end.x + 10
	var y := TOP + BAR
	var red := accent()
	_fill(on, x - 1, y - 1, right - 16, 419, red)
	_fill(on, x + 2, y + 25, right - 22, 390, ground().lerp(Color.WHITE, 0.55))
	_say(on, Type.bold(), 16, x + right / 2 - 9, y + 18, "What Users Say", Color.WHITE, 0.5)
	y += 44
	for said: Array in Copy.SAY:
		var row := ""
		for word: String in said[0].split(" ") + PackedStringArray(["\n"]):
			if word == "\n" or _wide(Type.plain(), 13, row + word) > right - 36:
				_say(on, Type.plain(), 13, x + 9, y, row, Color.BLACK)
				row = ""
				y += 16
			row += word + " "
		_say(on, Type.bold(), 13, x + 9, y + 4, said[1], Color.BLACK)
		y += 34
	_fill(on, x + 8, TOP + BAR + 376, right - 34, 30, Color.BLACK)
	_fill(on, x + 11, TOP + BAR + 379, right - 40, 24, ground().lerp(Color.WHITE, 0.8))
	_link(on, Type.bold(), 13, x + right / 2 - 9, TOP + BAR + 395, "More testimonials...", 0.5)

func _draw_live() -> void:
	var on := _live
	var since: float = stage.clock - _pick_at
	# The dot in the button that was clicked, with a kick, and the bar under it answers.
	if _picked:
		var at := (_radio(_picked) + Vector2(0.4, BAR + 0.4)) * unit
		var kick := exp(-since * 9.0)
		on.draw_circle(at, (2.3 + 2.4 * kick) * unit, Color.BLACK, true, -1, true)
		on.draw_arc(at, (7 + 16 * (1 - kick)) * unit, 0, TAU, 32, Color(Color.BLACK, kick), 2.0 * unit, true)
		var from := _box_left() + 46 + 37.6 * (_picked - 1)
		_fill(on, from, BAR + 57 - 5 * kick, 38, 5 + 10 * kick, Color(SCALE[_picked - 1]).lightened(0.3 * kick))
	_draw_rating(on)
	_draw_stamp(on)
	_draw_thrown(on)
	_draw_scrollbar()

func _frame() -> Rect2:
	return Rect2(10, TOP + BAR + 77, 103, 112)

func _draw_rating(on: Control) -> void:
	var y := TOP + BAR
	var red := accent()
	var kick := exp(-(stage.clock - _added_at) * 8.0)
	_say(on, Type.bold(), 32, 61.5, y + 44 - 5 * kick, "%.1f" % rating, red.lerp(Color.BLACK, 0.4 * kick), 0.5)
	_say(on, Type.plain(), 10, 61.5, y + 71, "%s votes" % _commas(int(_rolled)), Color.BLACK, 0.5)
	_say(on, Type.bold(), 10, 61.5, y + 203, "You rated it: %d" % _rated, Color.BLACK, 0.5)
	var age: float = stage.clock - _fly_at
	var go := 1.0 - pow(1.0 - clampf(age / 0.5, 0, 1), 3)
	var land := maxf(0, age - 0.42)      # It drops into its frame and gives a little.
	var give := 7.0 * exp(-land * 11.0) * sin(land * 26.0)
	var small := _frame()
	_fill(on, small.position.x - 1, small.position.y - 1, small.size.x + 2, small.size.y + 2, Color.BLACK)
	if go < 1 or _shot:
		_draw_snap(on, 1 - _snap, small, 1.0, Color.WHITE)
	if _young < 6 or _shot:
		return
	var big := Rect2(picture.position + Vector2(0, BAR), picture.size)
	var now := Rect2(big.position.lerp(small.position, go), big.size.lerp(small.size, go)).grow(-maxf(0, give))
	_fill(on, now.position.x - 1, now.position.y - 1, now.size.x + 2, now.size.y + 2, Color.BLACK)
	_draw_snap(on, _snap, now, go, Color.WHITE.lerp(Color(0.45, 0.45, 0.45), clampf(1.0 - 1.6 * go, 0, 1)))

## The middle of a still, cut to the shape of its frame.
func _draw_snap(on: Control, n: int, r: Rect2, close: float, shade: Color) -> void:
	var whole := Vector2(_snaps[n].size)
	var tall := whole.y * lerpf(1.0, 0.72, close)
	var cut := Vector2(minf(whole.x, tall * r.size.x / r.size.y), tall)
	on.draw_texture_rect_region(_snaps[n].get_texture(), _box(r), Rect2((whole.x - cut.x) / 2, whole.y * 0.03 * close, cut.x, cut.y), shade)

## Every rating flies out of its button, over the top of the picture, and into the average.
func _draw_thrown(on: Control) -> void:
	var font := Type.bold()
	var px := int(40 * unit)
	for it: Array in _thrown:
		var t: float = (stage.clock - it[1]) / FLIGHT
		if t >= 1:
			_added_at = stage.clock
			continue
		var go := t * t * (3 - 2 * t)
		var from := _radio(it[0]) + Vector2(0, BAR)
		var to := Vector2(61, TOP + BAR + 32)
		var low := Vector2(lerpf(from.x, to.x, 0.45), to.y + 70)
		var at := from.lerp(low, go).lerp(low.lerp(to, go), go)
		var big := lerpf(0.4, 1.3, minf(1, t * 4)) * lerpf(1.0, 0.2, smoothstep(0.6, 1.0, t))
		var fade := 1.0 - smoothstep(0.72, 0.94, t)
		on.draw_set_transform(at * unit, 0.4 * (1 - go) * sin(t * 9), Vector2.ONE * big)
		var text := str(it[0])
		var pos := Vector2(-font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / 2, 0.36 * px)
		font.draw_string_outline(on.get_canvas_item(), pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, int(12 * unit), Color(1, 1, 1, fade))
		font.draw_string(on.get_canvas_item(), pos, text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color(accent(), fade))
	on.draw_set_transform(Vector2.ZERO)
	_thrown = _thrown.filter(func(it: Array) -> bool: return stage.clock - it[1] < FLIGHT)

static func _commas(n: int) -> String:
	return "%d,%03d" % [n / 1000, n % 1000] if n > 999 else str(n)

## The date in the corner of the print, and the self-timer above the contestant.
func _draw_stamp(on: Control) -> void:
	var text: String = Copy.CAST[photo.who].stamp
	var tall := 12.0 * unit
	var at := Vector2(picture.end.x - 12, picture.end.y + BAR - 18) * unit - Vector2(Led.width(text, tall), 0)
	Led.draw(on, text, at, tall, Color(1.0, 0.25, 0.0, 0.30), 0.12, 0.10)
	Led.draw(on, text, at, tall, Color(1.0, 0.62, 0.22))
	if lane.count > 0 and stage.rate > 0:
		var kick := exp(-lane.into * 7.0)
		var high := 118.0 * unit * (1.0 + 0.16 * kick)
		var spot := Vector2(picture.end.x - 96, picture.position.y + BAR + 84) * unit - Vector2(0.31, 0.5) * high
		var c: Color = lane.color
		Led.draw(on, str(lane.count), spot, high, c.darkened(0.88), 0.15, 0.055)
		Led.draw(on, str(lane.count), spot, high, c.lerp(Color.WHITE, 0.35 + 0.5 * kick), 0.15)

func _draw_scrollbar() -> void:
	var on := _live
	var face := Color(0.83, 0.82, 0.78).lerp(lane.color, 0.12)
	var x := wide - 16
	var y := _scroll
	_fill(on, x, y, 16, 540, face.lightened(0.45))
	var room := 540.0 - 32 - 190
	_edge(on, x, y + 16 + room * _scroll / BAR * 0.5, 16, 190, true, face)
	for n in 2:
		var top := y + 524 * n
		var down: bool = n == 1 and stage.clock - _press_at < 0.1 and lane.state == Lane.COUNT
		_edge(on, x, top, 16, 16, not down, face)
		var mid := Vector2(x + 8, top + 8.5) * unit
		var way := unit * (1 if n else -1)
		on.draw_colored_polygon(PackedVector2Array([mid + Vector2(0, 2.5 * way), mid + Vector2(-4, -2 * way), mid + Vector2(4, -2 * way)]), Color.BLACK)
