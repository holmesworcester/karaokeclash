extends "res://themes/office/frame.gd"
## The slide program. The lyrics are the title of a slide on a stippled shade of the mic's color. Every line has its own
## slide, which comes in as a checkerboard, as blinds or as a dissolve, and every hit flies in a new shape.

const SIDE := 27
const GROUND := """shader_type canvas_item;
uniform vec3 tone; uniform vec2 size; uniform int was; uniform int now; uniform float through; uniform int way; uniform float strip; uniform float glow;
""" + Pen.STIPPLE + """
const float DOT = 3.;   // Points of the desktop to a dot of the shade: to be seen from the sofa.
float h(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
// From 0, the dark end, to 1. The bright end is always at the foot, below the lyrics.
float shade(int n, vec2 f) {
	if (n == 1) return (f.x + f.y) * .5;
	if (n == 2) return 1. - distance(f, vec2(0., 1.)) / 1.414;
	if (n == 3) return (1. - f.x + f.y) * .5;
	return f.y;
}
void fragment() {
	vec2 p = floor(UV * size);
	vec2 cell = floor(p / DOT);
	float there = through;
	if (way == 0) { vec2 g = cell / 13.; g.x += .5 * mod(floor(g.y), 2.); there = step(fract(g.x), through); }
	else if (way == 1) there = step(fract(cell.y / 11.), through);
	else if (way == 2) there = step(h(cell), through);
	else { vec2 q = abs(p / size - .5) * 2.; there = step(max(q.x, q.y), through); }
	// Seven plain colors, and between two of them a zone where their dots mix. The voice pushes the bright ones up.
	float v = shade(there > .5 ? now : was, (cell + .5) * DOT / size) * 7. - .5 + glow * .4;
	v = clamp(floor(v) + step(bayer(cell), clamp(fract(v) * 2. - .5, 0., 1.)), 0., 6.) / 6.;
	vec3 c = mix(tone * .07, tone, v);
	float d = p.y - strip;   // A ruled line between the title and the rest.
	if (d >= 0. && d < 4.) c = d < 2. ? mix(tone, vec3(1.), .65) : tone * .07;
	COLOR = vec4(c, 1.);
}"""
const KINDS := ["star", "arrow", "burst", "heart", "bolt", "cube", "smile", "moon"]
const POINTS := ["Lungs and microphone: a merger", "Third quarter target: the high note", "Questions will be answered in song"]

var _ground := ColorRect.new()
var _sheet: Node2D
var _shapes: Node2D
var _items := []        ## {kind, age, out, tone}
var _next := 0
var _slide := 0
var _seen_line := -1
var _through := 1.0
var _cheer := 9.0

func _init(stage_: Node, lane_: Lane) -> void:
	super(stage_, lane_)
	var ground := ShaderMaterial.new()
	ground.shader = Shader.new()
	ground.shader.code = GROUND
	ground.set_shader_parameter("tone", _rgb(pen.tone))
	_ground.material = ground
	body.add_child(_ground)
	_sheet = layer(_draw_sheet)
	_shapes = layer(_draw_shapes)
	_shapes.reparent(_ground, false)   # They come and go at the edge of the slide.
	_ground.clip_contents = true

## Slides were set in the regular weight. In a small window its strokes are two dots wide, too thin for a room, so there it is bold.
func settle(pane: Rect2, small_: bool, turn: int) -> void:
	super(pane, small_, turn)
	heavy = small
	var face := Type.outline("LiberationSerifBold" if heavy else "LiberationSerif", true)
	if not text or text.font != face:
		text = Lyrics.new(face)

func program() -> String: return "Baritone Podium"
func paper_name() -> String: return "Encore.ppt"
func badge() -> String: return "slide"
func menus() -> Array: return ["File", "Edit", "View", "Insert", "Format", "Tools", "Encore", "Window", "Help"]
func tools() -> Array: return ["new", "open", "save", "", "print", "spell", "", "cut", "copy", "paste", "", "undo", "", "chart", "mic", "", "bold", "italic", "under", "", "left", "center"]

func inside(whole: Vector2) -> Rect2:
	var top := BORDER + TITLE + MENU + TOOLS + 1
	return Rect2(BORDER, top, whole.x - 2 * BORDER, whole.y - top - BORDER)

## The slide, in points of the body, for a window of this size.
func _place(whole: Vector2) -> Rect2:
	var r := inside(whole)
	if home.size.y > 300:
		return Rect2(SIDE + 14, 10, r.size.x - SIDE - 30, r.size.y - 22)
	return Rect2(SIDE + 1, 1, r.size.x - SIDE - 3, r.size.y - 3)

func _low() -> float:
	return 150.0 if home.size.y > 300 else 44.0 if small else 8.0

func words_box() -> Rect2:
	var r := _place(home.size)
	return Rect2(home.position + inside(home.size).position + r.position + Vector2(4, 4), r.size - Vector2(8, 8 + _low()))

func look(line: Dictionary) -> Dictionary:
	var pair: Array = lane.role_colors(line.role)
	var tone: Color = pen.tone if pair.is_empty() else pair[1]
	return {base = Color.WHITE, lit = tone.lerp(Color.WHITE, 0.45), rim = Color.BLACK, edge = 0.0, tile = _shadow, pop = 0.0, lift = 0.05}

## A thin rim and a hard black shadow in whole dots. The gray on top keeps a line that waits, and so is half
## transparent, from going dark.
func _shadow(c: CanvasItem, _word: Dictionary, place: Dictionary, px: int, alpha: float) -> void:
	var at := Vector2(-place.w / 2, text.font.get_ascent(px) - text.font.get_height(px) / 2)
	c.draw_string_outline(text.font, at, place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, 3, Color(0, 0, 0, alpha))
	for k in range(maxi(2, roundi(px * 0.065)), -1, -1):
		c.draw_string(text.font, at + Vector2(k, k), place.text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color(Color.BLACK if k else Color.DIM_GRAY, alpha))

func furnish(c: CanvasItem) -> void:
	var r := inside(size)
	c.draw_rect(r, pen.shade)

func arrange() -> void:
	var r := _place(size)
	_ground.position = r.position
	_shapes.position = -r.position
	_ground.size = r.size
	_ground.material.set_shader_parameter("size", r.size)
	_ground.material.set_shader_parameter("strip", r.size.y - _low() + 1 if home.size.y > 300 or small else -99.0)
	_sheet.queue_redraw()

func _draw_sheet(c: CanvasItem) -> void:
	c.draw_rect(Rect2(0, 0, SIDE, body.size.y), pen.face)
	var y := 1.0
	for name_ in ["arrow", "text", "line", "box", "ellipse", "star", "fill", "paintbrush", "zoom"]:
		if y + 22 > body.size.y:
			break
		pen.tool(c, name_, Vector2(2, y), name_ == "arrow")
		y += 22
	var r := _place(size)
	pen.edge(c, r.grow(1), Color.BLACK, Color.BLACK)
	if home.size.y > 300:
		c.draw_rect(Rect2(r.position.x + 4, r.end.y + 1, r.size.x, 4), Color.BLACK)
		c.draw_rect(Rect2(r.end.x + 1, r.position.y + 4, 4, r.size.y + 1), Color.BLACK)
		var face := Type.outline("LiberationSerif", true)
		for n in POINTS.size():
			var at := Vector2(r.position.x + 36, r.end.y - _low() + 42 + n * 32)
			for k in 2:
				var tint := Color.BLACK if k == 0 else Color.WHITE
				c.draw_circle(at + Vector2(-12, -7) + Vector2.ONE * 2 * (1 - k), 4, tint if k == 0 else pen.tone.lightened(0.5))
				c.draw_string(face, at + Vector2.ONE * 2 * (1 - k), POINTS[n], HORIZONTAL_ALIGNMENT_LEFT, -1, 25, tint)

func work(delta: float) -> void:
	_cheer += delta
	_through = minf(1.0, _through + delta * 2.2)
	var line: int = lane.line.id if lane.line and lane.state == Lane.SING else _seen_line
	if line != _seen_line:
		_seen_line = line
		_turn()
	_ground.material.set_shader_parameter("through", _through)
	_ground.material.set_shader_parameter("glow", clampf(loud + 0.4 * stage.pulse * lane.heat, 0, 1))
	for it in _items:
		it.age += delta
		if it.out >= 0:
			it.out += delta
	_items = _items.filter(func(it): return it.out < 0.5)
	_shapes.queue_redraw()

func _turn() -> void:
	var look_: ShaderMaterial = _ground.material
	look_.set_shader_parameter("was", _slide % 4)
	_slide += 1
	look_.set_shader_parameter("now", _slide % 4)
	look_.set_shader_parameter("way", _slide % 4)
	_through = 0.0

func _most() -> int:
	return 6 if small else 7 if home.size.y > 300 else 8

func landed(mark: Dictionary) -> void:
	if mark.kind == 3:
		_cheer = 0.0
		return
	if mark.kind != 0:
		return
	var live := _items.filter(func(it): return it.out < 0)
	if live.size() >= _most():
		for it in live:
			it.out = 0.0
		live = []
	_items.append({kind = KINDS[_next % KINDS.size()], age = 0.0, out = -1.0, slot = live.size(), tone = [pen.tone.lightened(0.35), Color8(255, 255, 0), Color8(0, 255, 204)][_next % 3]})
	_next += 1
	click()

func _draw_shapes(c: CanvasItem) -> void:
	var r := _place(size)
	var half := 27.0 if home.size.y > 300 else 15.0 if small else 24.0
	for it in _items:
		# It flies in from below, goes a little too far and settles. At the end it leaves on the right.
		var come := clampf(it.age / 0.34, 0, 1)
		var over := 1.0 + 2.7 * pow(come - 1, 3) + 1.7 * pow(come - 1, 2)
		var to := _slot(r, it.slot)
		var x: float = to.x + (r.size.x * 1.2 * pow(it.out / 0.5, 2) if it.out >= 0 else 0.0)
		var y := lerpf(r.end.y + 40, to.y, over)
		var hop := absf(sin(PI * stage.beat)) * 5 * lane.heat * float((it.slot + int(stage.beat)) % 2)
		hop += 16.0 * maxf(0, 1 - absf(_cheer * 9 - it.slot) / 1.6)
		var spin := TAU * smoothstep(0.0, 0.5, _cheer - it.slot * 0.1) if _cheer < 2 else 0.0
		_shape(c, it.kind, Vector2(x, y - hop).round(), half, spin + 0.12 * sin(PI * stage.beat / 2 + it.slot), it.tone)

## Where the shapes stand: in a row under the title, or on both sides of it where the slide is long.
func _slot(r: Rect2, n: int) -> Vector2:
	if home.size.y > 300:
		return Vector2(r.end.x - 30 - (_most() - n - 0.5) * 60, r.end.y - 45)
	if small:
		return Vector2(r.position.x + 8 + (n + 0.5) * (r.size.x - 12) / _most(), r.end.y - 20)
	var side := 1 if n % 2 else -1
	return r.get_center() + Vector2(side * (r.size.x / 2 - 42 - 58 * (n / 2 % 2)), (n / 4) * 74 - 34)

func mouse() -> String: return "point"
func mouse_to() -> Vector2:
	var r := _place(size)
	var live := _items.filter(func(it): return it.out < 0)
	return inside(size).position + (_slot(r, live[-1].slot) + Vector2(6, 6) if live else r.end - Vector2(40, 30))

func _shape(c: CanvasItem, kind: String, at: Vector2, r: float, turn: float, tone: Color) -> void:
	var points := PackedVector2Array()
	match kind:
		"star", "burst":
			var n := 5 if kind == "star" else 12
			for k in n * 2:
				points.append(Vector2.from_angle(-PI / 2 + PI * k / n) * (1.0 if k % 2 == 0 else 0.42 if n == 5 else 0.68))
		"arrow":
			points = PackedVector2Array([Vector2(-1, -0.35), Vector2(0.1, -0.35), Vector2(0.1, -0.85), Vector2(1, 0), Vector2(0.1, 0.85), Vector2(0.1, 0.35), Vector2(-1, 0.35)])
		"heart":
			for k in 24:
				var a := TAU * k / 24
				points.append(Vector2(16 * pow(sin(a), 3), -13 * cos(a) + 5 * cos(2 * a) + 2 * cos(3 * a) + cos(4 * a)) / 17.0)
		"bolt":
			points = PackedVector2Array([Vector2(-0.5, -1), Vector2(0.25, -0.75), Vector2(0.1, -0.3), Vector2(0.55, -0.15), Vector2(0.35, 0.2), Vector2(0.95, 1), Vector2(-0.1, 0.35), Vector2(0.1, 0.15), Vector2(-0.45, -0.1), Vector2(-0.2, -0.35), Vector2(-0.95, -0.6)])
		"cube":
			points = PackedVector2Array([Vector2(-0.85, -0.4), Vector2(-0.4, -0.85), Vector2(0.85, -0.85), Vector2(0.85, 0.4), Vector2(0.4, 0.85), Vector2(-0.85, 0.85)])
		"moon":
			for k in 13:
				points.append(Vector2.from_angle(PI / 2 + PI * k / 12) * Vector2(1, 1))
			for k in range(1, 12):
				points.append(Vector2.from_angle(PI * 1.5 - PI * k / 12) * Vector2(0.45, 1))
		"smile":
			for k in 24:
				points.append(Vector2.from_angle(TAU * k / 24))
	var place := Transform2D(turn, Vector2(r, r), 0, at)
	c.draw_colored_polygon(Transform2D(turn, Vector2(r, r), 0, at + Vector2(3, 3)) * points, Color(0, 0, 0, 0.75))
	var shape := place * points
	c.draw_colored_polygon(shape, tone)
	shape.append(shape[0])
	c.draw_polyline(shape, Color.BLACK, 1.0)
	if kind == "cube":
		c.draw_polyline(place * PackedVector2Array([Vector2(-0.85, -0.4), Vector2(0.4, -0.4), Vector2(0.85, -0.85)]), Color.BLACK, 1.0)
		c.draw_polyline(place * PackedVector2Array([Vector2(0.4, -0.4), Vector2(0.4, 0.85)]), Color.BLACK, 1.0)
	elif kind == "smile":
		for side in [-1, 1]:
			c.draw_circle(place * Vector2(0.35 * side, -0.3), maxf(1, r * 0.11), Color.BLACK)
		var grin := PackedVector2Array()
		for k in 9:
			grin.append(place * (Vector2.from_angle(PI * (0.12 + 0.76 * k / 8.0)) * 0.6))
		c.draw_polyline(grin, Color.BLACK, 1.0)
