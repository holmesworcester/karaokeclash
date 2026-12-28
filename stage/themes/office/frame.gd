extends Node2D
## One program's window: border, title, menu and buttons. It fills its pane while somebody sings there and is smaller
## at rest. What a program does with the song is in the scripts that extend this.

const Pen := preload("res://themes/office/pen.gd")
const Type := preload("res://themes/office/type.gd")
const Lane := preload("res://core/lane.gd")
const Lyrics := preload("res://core/lyrics.gd")
const BORDER := 4
const TITLE := 18
const MENU := 19
const TOOLS := 27
const GLOW := """shader_type canvas_item;
uniform vec3 a; uniform vec3 b; uniform vec2 size; uniform float on;
""" + Pen.STIPPLE + """
void fragment() {
	vec2 p = floor(UV * size);
	float much = clamp(p.x / size.x * 1.25 - .12, 0., 1.) * 2.;
	vec3 c = mix(a, b, (floor(much) + step(bayer(p), fract(much))) / 2.);
	COLOR = vec4(c, on > p.x / size.x ? 1. : 0.);
}"""

var stage: Node
var lane: Lane
var pen: Pen
var text: Lyrics            ## The type of its lyrics.
var home := Rect2()         ## Its place while somebody sings, in points of the desktop.
var rest := Rect2()         ## And while nobody does.
var size := Vector2.ZERO
var small := false          ## One of three or four.
var open := 0.0
var bump := 0.0             ## Points that the last beat has pushed it down.
var loud := 0.0             ## The voice, eased.
var fresh := true
var body := Control.new()   ## What is inside, cut off at its edge.
var front := Node2D.new()   ## What stands before the window.
var _pull := 0.0
var _awake := 0.0           ## How far the title has filled with color.
var _seen := []
var _bar := ColorRect.new()
var heavy := true            ## Its lyrics are bold. A lighter face is set larger.
var _name := Node2D.new()
var _tools := []            ## [name, where] of every button in the bar.
var _hand := Vector2(60, 60) ## Where the mouse is, and
var _reach := Vector2.ZERO   ## how fast it goes.
var _click := 0.0
var _past := []             ## Where the window has just been.
var _trail := Node2D.new()

func _init(stage_: Node, lane_: Lane) -> void:
	stage = stage_
	lane = lane_
	pen = Pen.of(lane.color)
	texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
	var look_ := ShaderMaterial.new()
	look_.shader = Shader.new()
	look_.shader.code = GLOW
	_bar.material = look_
	look_.set_shader_parameter("a", _rgb(lane.color.darkened(0.88)))
	look_.set_shader_parameter("b", _rgb(lane.color.darkened(0.16)))
	body.clip_contents = true
	_trail.show_behind_parent = true
	_trail.draw.connect(_draw_trail)
	add_child(_trail)
	for it: CanvasItem in [_bar, _name, body, front]:
		add_child(it)
	_name.draw.connect(_draw_name)
	front.draw.connect(_draw_front)

static func _rgb(c: Color) -> Vector3:
	return Vector3(c.r, c.g, c.b)

## A sheet of its own inside the window, painted by one function.
func layer(painter: Callable) -> Node2D:
	var it := Node2D.new()
	it.draw.connect(painter.bind(it))
	body.add_child(it)
	return it

# What each program answers.
func program() -> String: return ""
func paper_name() -> String: return ""
func badge() -> String: return ""
func menus() -> Array: return []
func tools() -> Array: return []
func has_tools() -> bool: return true
func inside(_whole: Vector2) -> Rect2: return Rect2()        ## Where its body is in a window of this size.
func words_box() -> Rect2: return Rect2()                    ## In points of the desktop.
func look(_line: Dictionary) -> Dictionary: return {}
func under_words(_canvas: CanvasItem, _alpha: float) -> void: pass
func furnish(_canvas: CanvasItem) -> void: pass              ## The bars that only this program has.
func arrange() -> void: pass                                 ## The body has another size.
func work(_delta: float) -> void: pass                       ## Every frame.
func beat(_n: int) -> void: pass
func landed(_mark: Dictionary) -> void: pass
func before(_canvas: CanvasItem) -> void: pass               ## In front of the window.
func mouse() -> String: return ""                            ## What the mouse looks like, and
func mouse_to() -> Vector2: return size / 2                  ## where it wants to be, in points of the window.

func click() -> void:
	_click = 1.0

## Where words are, in points of the desktop: a box for every row, from the first dot of its count to its last letter.
func taken() -> Array[Rect2]:
	var found: Array[Rect2] = []
	for seen in text.spots.get(lane.index, {}).values():
		var px: float = seen[0].px
		for r in seen[0].rows:
			var light: PackedFloat32Array = seen[0].tracks[r].x
			found.append(Rect2(seen[1] + Vector2(light[0], r * px * text.lead), Vector2(light[-1] - light[0], px * text.lead)).grow(px * 0.25))
	return found

func settle(pane: Rect2, small_: bool, turn: int) -> void:
	small = small_
	var gap := 9.0 if small or pane.size.y < 300 else 14.0
	home = Rect2(pane.position + Vector2(gap, gap), pane.size - Vector2(gap, gap) * 2)
	rest.size = (pane.size * Vector2(0.72, 0.74)).floor()
	rest.position = (pane.position + (pane.size - rest.size) * [Vector2(0.80, 0.55), Vector2(0.86, 0.40), Vector2(0.74, 0.35), Vector2(0.88, 0.62)][turn]).floor()
	if fresh:
		open = _goal()
	size = Vector2.ZERO

func _goal() -> float:
	return 1.0 if not lane.shown.is_empty() or lane.line and lane.line.at - stage.bar < 0.4 else 0.0

func singing() -> bool:
	return lane.state == Lane.SING or lane.state == Lane.COUNT

func step(delta: float) -> void:
	fresh = false
	delta = minf(delta, 0.04)
	_pull += ((_goal() - open) * 190.0 - _pull * 21.0) * delta
	open += _pull * delta
	bump *= exp(-delta * 13.0)
	loud = lerpf(loud, clampf(lane.voice.get("voice", 0.0) * 1.2, 0, 1) if lane.state == Lane.SING else 0.0, 1 - exp(-delta * 16))
	_awake = clampf(_awake + delta * (3.5 if lane.heat > 0.3 else -3.5), 0, 1)
	var now := Rect2(rest.position.lerp(home.position, open), rest.size.lerp(home.size, open))
	position = now.position.round() + Vector2(0, roundf(bump))
	if _past or absf(_pull) > 0.6:
		_past.append(now)
		if _past.size() > 14 or absf(_pull) < 0.6:
			_past = _past.slice(1 if absf(_pull) > 0.6 else 2)
		_trail.queue_redraw()
	if now.size.round() != size:
		size = now.size.round()
		var r := inside(size)
		body.position = r.position
		body.size = r.size
		_bar.position = Vector2(BORDER, BORDER)
		_bar.size = Vector2(size.x - BORDER * 2, TITLE)
		_bar.material.set_shader_parameter("size", _bar.size)
		arrange()
		queue_redraw()
	_bar.material.set_shader_parameter("on", _awake * _awake * (3 - 2 * _awake))
	var seen := [size, _awake > 0.4, flash(), paper_name()]
	if seen != _seen:
		_seen = seen
		_name.queue_redraw()
	work(delta)
	_reach += ((mouse_to() - _hand) * 120.0 - _reach * 17.0) * delta
	_hand += _reach * delta
	_click *= exp(-delta * 10)
	front.queue_redraw()

## A window that wants attention blinks its title, once a beat of the count.
func flash() -> bool:
	return lane.count > 0 and lane.into > 0.5

## A window that changes its size leaves copies behind, as on a computer with too much to do.
func _draw_trail() -> void:
	for k in range(0, _past.size(), 2):
		var r := Rect2(_past[k].position.round() - position, _past[k].size.round())
		pen.box(_trail, r)
		_trail.draw_rect(Rect2(r.position + Vector2(BORDER, BORDER), Vector2(r.size.x - 2 * BORDER, TITLE)), pen.deep)

func _draw() -> void:
	pen.box(self, Rect2(Vector2.ZERO, size))
	draw_rect(Rect2(BORDER, BORDER, size.x - 2 * BORDER, TITLE), pen.shade)
	var x := float(BORDER + 6)
	for word: String in menus():
		if x + pen.wide(word) > size.x - 8:
			break
		pen.say(self, Vector2(x, BORDER + TITLE + 4), word)
		draw_rect(Rect2(x, BORDER + TITLE + 14, pen.wide(word[0]) - 1, 1), Color.BLACK)
		x += pen.wide(word) + 12
	var y := BORDER + TITLE + MENU
	_tools.clear()
	if has_tools():
		pen.groove(self, BORDER, y - 1, size.x - 2 * BORDER)
		x = BORDER + 2
		for name_: String in tools():
			if x > size.x - 30:
				break
			if name_:
				pen.tool(self, name_, Vector2(x, y + 2), name_ == "bold" and heavy)
				_tools.append([name_, Vector2(x, y + 2)])
			x += 23.0 if name_ else 7.0
	furnish(self)

func _draw_name() -> void:
	var dim := _awake <= 0.4
	var at := Vector2(BORDER + 2, BORDER + 1)
	pen.icon(_name, badge(), at)
	var tint := pen.face if dim or flash() else Color.WHITE
	pen.say(_name, at + Vector2(20, 3), pen.cut("%s - %s" % [program(), paper_name()], size.x - 90, true), tint, true)
	for k in 3:
		var r := Rect2(size.x - BORDER - 18 - (2 if k else 0) - k * 16, BORDER + 2, 16, 14)
		pen.button(_name, r)
		var p := r.position
		match k:
			0:
				for n in 7:
					_name.draw_rect(Rect2(p + Vector2(4 + n, 3 + n), Vector2(2, 1)), Color.BLACK)
					_name.draw_rect(Rect2(p + Vector2(10 - n, 3 + n), Vector2(2, 1)), Color.BLACK)
			1:
				pen.edge(_name, Rect2(p + Vector2(3, 2), Vector2(9, 9)), Color.BLACK, Color.BLACK)
				_name.draw_rect(Rect2(p + Vector2(3, 3), Vector2(9, 1)), Color.BLACK)
			2:
				_name.draw_rect(Rect2(p + Vector2(4, 9), Vector2(6, 2)), Color.BLACK)

func _draw_front() -> void:
	if lane.heat > 0.3 and _tools and stage.rate > 0:   # The buttons go down one after the other, two to a beat.
		var it: Array = _tools[posmod(int(floorf(stage.beat * 2)), _tools.size())]
		pen.tool(front, it[0], it[1], true)
	before(front)
	_draw_wait()
	if mouse() and open > 0.5:
		pen.icon(front, mouse(), (_hand + Vector2.ONE * 2 * _click).round())
		if _click > 0.2:
			for k in 5:
				var way := Vector2.from_angle(PI * 0.75 + k * PI / 4)
				front.draw_line(_hand + way * 4, _hand + way * (5 + 7 * (1 - _click)), Color.BLACK, 1.0)

## A small box counts a new entry in: blocks fill up, then there is a number for each beat.
func _draw_wait() -> void:
	if lane.state != Lane.READY and lane.state != Lane.COUNT or lane.to_go > 2.0 or open < 0.8:
		return
	var come := clampf((2.0 - lane.to_go) * 8.0, 0, 1)
	var tall := 34.0 if small or size.y < 300 else 52.0
	var r := Rect2(roundf(size.x / 2 - 74), size.y - tall - 6, 148, tall)
	if come < 1:   # A window opens as four lines that grow.
		pen.edge(front, Rect2(r.get_center() - r.size * come / 2, r.size * come).abs(), Color.BLACK, Color.BLACK)
		return
	pen.box(front, r)
	var y := r.position.y + tall / 2
	if lane.count > 0:
		var hop := roundf(4 * exp(-lane.into * 5))
		front.draw_string(Type.outline("LiberationSansBold"), Vector2(r.position.x + 12, y + 9 - hop), str(lane.count), HORIZONTAL_ALIGNMENT_LEFT, -1, 26, pen.deep)
	else:
		pen.icon(front, "wait" if int(stage.beat) % 2 else "tock", Vector2(r.position.x + 12, y - 9))
	var bar := Rect2(r.position.x + 38, y - 8, 100, 16)
	pen.edge(front, bar, pen.shade, pen.white)
	for k in int(ceilf(12 * clampf(1 - lane.to_go / 2, 0, 1))):
		front.draw_rect(Rect2(bar.position + Vector2(2 + k * 8, 2), Vector2(6, 12)), pen.deep)
