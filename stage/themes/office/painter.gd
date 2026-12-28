extends "res://themes/office/frame.gd"
## The painting program. Somebody paints a sun that sings. Every hit pours a new color into one of its rays, the beat
## changes the tool, and the voice opens its mouth and sprays.

const RAYS := 18
const TOOLBOX := ["star", "select", "eraser", "fill", "picker", "zoom", "pencil", "paintbrush", "spray", "text", "line", "ellipse"]
const COLORS := ["000000", "808080", "800000", "808000", "008000", "008080", "000080", "800080", "808040", "004040", "0080ff", "004080", "4000ff", "804000",
	"ffffff", "c0c0c0", "ff0000", "ffff00", "00ff00", "00ffff", "0000ff", "ff00ff", "ffff80", "00ff80", "80ffff", "8080ff", "ff0080", "ff8040"]
const EACH := 25

var _canvas: Node2D
var _box: Node2D
var _rays := []           ## The color of each ray, and
var _pour := []           ## how far it has run into it.
var _under := []
var _turn := 0
var _tool := "pencil"
var _drops := []          ## What the spray can has left: [where, when, color].
var _cheer := 9.0
var _spin := 0.0

func _init(stage_: Node, lane_: Lane) -> void:
	super(stage_, lane_)
	text = Lyrics.new(Type.outline("LiberationSansBold"))
	for k in RAYS:
		_rays.append(_paint(k % 2))
		_under.append(_paint(k % 2))
		_pour.append(1.0)
	_canvas = layer(_draw_canvas)
	_box = layer(_draw_box)

func program() -> String: return "Vibrato Easel"
func paper_name() -> String: return "Sunrise.bmp"
func badge() -> String: return "brush"
func menus() -> Array: return ["File", "Edit", "View", "Colors", "Options", "Help"]
func has_tools() -> bool: return false

func _paint(n: int) -> Color:
	var tone := pen.tone
	return [Color.WHITE.lerp(tone, 0.24), Color.WHITE.lerp(tone, 0.55), tone.lerp(Color8(255, 128, 64), 0.30), tone, Color.WHITE.lerp(tone, 0.38), tone.darkened(0.14)][posmod(n, 6)]

func inside(whole: Vector2) -> Rect2:
	var top := BORDER + TITLE + MENU + 1
	return Rect2(BORDER, top, whole.x - 2 * BORDER, whole.y - top - 34 - BORDER)

func _side() -> float:
	return (EACH * 2 if home.size.y > 300 else EACH) + 6.0

func _place(whole: Vector2) -> Rect2:
	var r := inside(whole)
	return Rect2(_side(), 0, r.size.x - _side(), r.size.y)

func words_box() -> Rect2:
	var r := _place(home.size)
	var low := 170.0 if home.size.y > 300 else 40.0 if small else 14.0
	return Rect2(home.position + inside(home.size).position + r.position + Vector2(6, 5), r.size - Vector2(12, 8 + low))

func look(line: Dictionary) -> Dictionary:
	var pair: Array = lane.role_colors(line.role)
	var tone: Color = pen.tone if pair.is_empty() else pair[1]
	return {base = Color.WHITE, lit = tone, rim = pen.tone.darkened(0.93), edge = 0.32, pop = 0.0, lift = 0.05}

func furnish(c: CanvasItem) -> void:
	var y := size.y - BORDER - 32.0
	pen.edge(c, Rect2(BORDER + 2, y + 1, 30, 30), pen.shade, pen.white)
	c.draw_texture_rect(pen.weave, Rect2(BORDER + 3, y + 2, 28, 28), true)
	pen.button(c, Rect2(BORDER + 15, y + 14, 14, 14))
	c.draw_rect(Rect2(BORDER + 17, y + 16, 10, 10), Color.WHITE)
	pen.button(c, Rect2(BORDER + 7, y + 6, 14, 14))
	c.draw_rect(Rect2(BORDER + 9, y + 8, 10, 10), pen.tone)
	for k in COLORS.size():
		var r := Rect2(BORDER + 34 + (k % 14) * 16, y + 1 + (k / 14) * 15, 15, 14)
		if r.end.x > size.x - 8:
			continue
		pen.well(c, r, Color.html(COLORS[k]))
	var say_ := Rect2(BORDER + 34 + 14 * 16 + 8, y + 7, 0, 18)
	say_.size.x = size.x - BORDER - say_.position.x - 4
	if say_.size.x > 60:
		pen.edge(c, say_, pen.shade, pen.white)
		pen.say(c, say_.position + Vector2(5, 4), pen.cut("For Help, sing louder.", say_.size.x - 8))

func arrange() -> void:
	_box.queue_redraw()

func _draw_box(c: CanvasItem) -> void:
	c.draw_rect(Rect2(0, 0, _side() - 2, body.size.y), pen.face)
	var across := 2 if home.size.y > 300 else 1
	var rows := int(body.size.y / EACH)
	var list := TOOLBOX if across == 2 else ["select", "fill", "pencil", "paintbrush", "spray", "text", "ellipse"]
	for k in mini(list.size(), rows * across):
		var at := Vector2(2 + (k % across) * EACH, 1 + (k / across) * EACH)
		pen.button(c, Rect2(at, Vector2(EACH, EACH)), list[k] == _tool)
		pen.icon(c, list[k], at + Vector2(4, 4))
	pen.edge(c, Rect2(_side() - 2, 0, body.size.x - _side() + 2, body.size.y), pen.shade, pen.white)

func work(delta: float) -> void:
	_cheer += delta
	for k in RAYS:
		_pour[k] = minf(1.0, _pour[k] + delta * 3.2)
	# The rays move on by one place in every bar, in a short turn with weight.
	_spin = floorf(stage.bar) + smoothstep(0.0, 0.22, fposmod(stage.bar, 1.0))
	if loud > 0.35 and stage.rate > 0:
		var r := _place(size)
		_drops.append([Vector2(randf_range(r.position.x, r.end.x), r.end.y - 20 - randf() * r.size.y * 0.5), stage.clock, _paint(randi() % 4 + 2)])
	_drops = _drops.filter(func(it): return stage.clock - it[1] < 1.4 and it[1] <= stage.clock)
	_canvas.queue_redraw()

func beat(n: int) -> void:
	if lane.heat > 0.3:
		_take(["pencil", "paintbrush", "spray", "ellipse"][posmod(n, 4)])

func _take(tool_: String) -> void:
	if tool_ != _tool:
		_tool = tool_
		_box.queue_redraw()

func landed(mark: Dictionary) -> void:
	if mark.kind == 3:
		_cheer = 0.0
	_take("fill")
	click()
	for n in 1 + mark.get("grade", 0):
		_turn = (_turn + 7) % RAYS
		_under[_turn] = _rays[_turn]
		_rays[_turn] = _paint(randi() % 6)
		_pour[_turn] = 0.0

## The tool in use follows the ray that it has filled last.
func mouse() -> String: return _tool
func mouse_to() -> Vector2:
	var r := _place(size)
	var side := 1.0 if _turn % 2 else -1.0
	return inside(size).position + Vector2(r.get_center().x + side * r.size.x * (0.22 + 0.2 * fposmod(_turn * 0.37, 1.0)) - 8, r.end.y - 26 - 5 * sin(stage.beat * PI))

func _draw_canvas(c: CanvasItem) -> void:
	var r := _place(size)
	c.draw_rect(r, pen.paper)
	var big := home.size.y > 300
	var sun := Vector2(r.get_center().x, r.end.y + (8.0 if big else 14.0))
	var round_: float = (150.0 if big else 54.0) * (1.0 + 0.05 * stage.pulse * lane.heat + 0.07 * loud)
	var far: float = r.size.length()
	var on := float(_cheer < 0.9) * sin(minf(1, _cheer / 0.9) * PI)
	for k in RAYS:
		var a := PI + PI * 2 * (k + fposmod(_spin, RAYS)) / RAYS
		var b := a + TAU / RAYS
		var from: float = round_ * 0.9
		_wedge(c, sun, a, b, from, far, _under[k])
		_wedge(c, sun, a, b, from, lerpf(from, far, _pour[k]), _rays[k] if on < 0.1 else _rays[k].lerp(Color.WHITE, 0.5 * on))
	for k in RAYS:
		var way := Vector2.from_angle(PI + TAU * (k + fposmod(_spin, RAYS)) / RAYS)
		c.draw_line(sun + way * round_, sun + way * far, Color.BLACK, 1.0)
	for it in _drops:
		var age: float = (stage.clock - it[1]) / 1.4
		for n in 14:
			var way := Vector2.from_angle(n * 2.4 + it[1] * 9) * sqrt(n / 14.0) * (12.0 if not big else 26.0)
			if n / 14.0 < 1.2 - age:
				c.draw_rect(Rect2((it[0] + way).round(), Vector2(2, 2)), it[2].darkened(0.25))
	_draw_sun(c, sun, round_)

func _wedge(c: CanvasItem, mid: Vector2, a: float, b: float, near: float, far: float, tone: Color) -> void:
	if far - near < 2:
		return
	c.draw_colored_polygon(PackedVector2Array([mid + Vector2.from_angle(a) * near, mid + Vector2.from_angle(a) * far, mid + Vector2.from_angle(b) * far, mid + Vector2.from_angle(b) * near]), tone)

## Drawn with the mouse: thick black lines and flat colors.
func _draw_sun(c: CanvasItem, mid: Vector2, r: float) -> void:
	c.draw_circle(mid, r + 2, Color.BLACK)
	c.draw_circle(mid, r, pen.tone)
	c.draw_circle(mid + Vector2(-r * 0.04, r * 0.05), r * 0.90, pen.tone.lerp(Color(1, 1, pen.tone.b), 0.45))
	var blink := fposmod(stage.clock, 4.3) < 0.12 or lane.heat < 0.2
	for side in [-1, 1]:
		var eye := mid + Vector2(r * 0.30 * side, -r * 0.66 - r * 0.05 * loud)
		if blink:
			c.draw_arc(eye, r * 0.10, 0.2, PI - 0.2, 8, Color.BLACK, maxf(2, r * 0.035))
		else:
			c.draw_circle(eye, r * 0.115, Color.BLACK)
			c.draw_circle(eye + Vector2(-r * 0.03, -r * 0.04), r * 0.04, Color.WHITE)
		c.draw_circle(mid + Vector2(r * 0.52 * side, -r * 0.44), r * 0.10, pen.tone.lerp(Color8(255, 128, 64), 0.55))
	var wide := r * (0.20 + 0.04 * loud)
	var tall := r * (0.03 + 0.20 * loud)
	var lips := PackedVector2Array()
	for k in 20:
		lips.append(mid + Vector2(0, -r * 0.40) + Vector2.from_angle(TAU * k / 20) * Vector2(wide, tall))
	c.draw_colored_polygon(lips, Color8(128, 0, 0))
	lips.append(lips[0])
	c.draw_polyline(lips, Color.BLACK, maxf(1, r * 0.03))
