extends "res://core/theme.gd"
## Raw paper and four large figures in the line of Egon Schiele, each with steps of their own. They fold up at rest, rise
## with the count and fill the sheet when they dance. His own drawings give the heads, the houses and the paint.

const Fx := preload("res://themes/schiele/dabs.gd")
const Figure := preload("res://themes/schiele/figure.gd")
const Dancer := preload("res://themes/schiele/dancer.gd")
const INK := Color(0.10, 0.06, 0.06)
const CREAM := Color(1.0, 0.97, 0.90)
const PRAISE := {3: "WUNDERBAR!", 2: "BRAVO!", 1: "SCHÖN!"}
const TALL := 1.05      ## Of the window, without the raised hands.
const FROM_BORDER := 0.32    ## Where they stand, in their own full height.
const TROUPE := 0.86    ## How tall those at the back are, next to the one in front.

const PAPER := """shader_type canvas_item;
uniform vec2 px; uniform vec4 rect[4]; uniform vec4 tint[4]; uniform vec4 raw[4]; uniform vec4 stand[4]; uniform int count;
uniform sampler2D grain : repeat_enable, filter_linear; uniform sampler2D houses : filter_linear;
void fragment() {
	vec2 p = UV * px;
	vec4 c = vec4(.07, .05, .05, 0.);
	for (int k = 0; k < count; k++) {
		vec4 r = rect[k];
		vec2 f = (p - r.xy) / r.zw;
		if (f.x < 0. || f.y < 0. || f.x >= 1. || f.y >= 1.) continue;
		float unit = r.w / 540.; vec2 q = (p - r.xy) / unit; vec2 at = q / 512. + float(k) * .37;
		vec3 g = texture(grain, at * 1.7).rgb; vec3 g2 = texture(grain, at * .45 + .5).rgb; float slow = texture(grain, at * .31).b;
		// A sheet with a torn edge.
		vec2 away = min(p - r.xy, r.xy + r.zw - p) / unit;
		float torn = min(away.x, away.y) - 5. - 5. * texture(grain, at * 1.3).b;
		vec3 tone = tint[k].rgb;
		vec3 sheet = mix(tone, raw[k].rgb, .38) * (.93 + .05 * slow + .07 * (g.g - .5));
		sheet *= 1. + .10 * (texture(grain, q * vec2(.0011, .012)).b - .5);
		// A wash of paint around the dancer, brushed on and left ragged.
		vec2 d = (q - stand[k].xy) / stand[k].zw;
		float edge = max(abs(d.x) * (1. + .22 * d.y), abs(d.y) * .94) + .55 * (slow - .5) + .24 * (g2.b - .5) + .12 * (g2.r - .5);
		float wash = smoothstep(1.02, .93, edge);
		vec3 brush = texture(grain, q * vec2(.0007, .0042) + float(k) * .2).rgb;
		sheet = mix(sheet, tone * (.60 + .26 * brush.r + .14 * g.r), wash * (.62 + .26 * brush.b));
		sheet = mix(sheet, vec3(.95, .91, .83), .50 * smoothstep(.055, .0, abs(edge - 1.03)) * smoothstep(.3, .7, g.r));
		// His houses, far away and low.
		vec2 h = vec2(f.x, (f.y - .70) / .30);
		if (h.y > 0.) sheet = mix(sheet, tone * .22, .62 * texture(houses, h).r * smoothstep(0., .04, h.y));
		sheet = mix(sheet, sheet * .82, smoothstep(.62, 1.05, f.y) * .5);
		c.rgb = mix(c.rgb, mix(vec3(.90, .84, .74), sheet, smoothstep(.5, 6., torn)), smoothstep(-1., .6, torn));
		// The order in which the light comes up: first around the dancer.
		c.a = clamp(1. - length((q - stand[k].xy) / vec2(r.z / unit * 1.2, 800.)) + .08 * (slow - .5), .02, 1.);
	}
	COLOR = c;
}"""

const LIT := """shader_type canvas_item;
uniform sampler2D paper : filter_linear; uniform vec4 rect[4]; uniform vec4 heat; uniform int count; uniform vec2 px;
void fragment() {
	vec4 c = texture(paper, UV); vec2 p = UV * px; float up = 0.;
	for (int k = 0; k < count; k++) {
		vec2 f = (p - rect[k].xy) / rect[k].zw;
		if (f.x >= 0. && f.y >= 0. && f.x < 1. && f.y < 1.) up = heat[k];
	}
	COLOR = vec4(c.rgb * mix(.68, 1.04, smoothstep(1. - up * 1.25, 1.25 - up * 1.25, c.a)), 1.);
}"""

var text := Lyrics.new(face("LondrinaSolid"))
var fx := Fx.new()
var dancers := {}
var echoes := {}
var counters := {}
var troupes := {}       ## Those who dance after the one in front, behind the words.
var frames := {}        ## What cuts a dancer off at the edge of the sheet.
var wet := {}           ## The paint on each sheet.
var fade := [0.0, 0.0, 0.0, 0.0]
var back := ShaderMaterial.new()
var baking: ShaderMaterial
var bath: SubViewport
var over: Control
var shade: Control
var soft: ImageTexture
var pops := {}          ## Line id -> how much its words grow.
var clouds := {}        ## Where the shade behind the words is: [rect, how dark].
var hall: CanvasLayer
var heads: Texture2D
var grain: Texture2D

static func picture(name_: String, small := false) -> Texture2D:
	var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/schiele/%s.webp" % name_))
	if small:
		image.generate_mipmaps()
	return ImageTexture.create_from_image(image)

func _ready() -> void:
	big_face = "LondrinaSolid"
	text.gap = 0.15
	heads = picture("heads", true)
	grain = picture("grain")
	fx.sheet = picture("dabs", true)
	_paper()
	hall = CanvasLayer.new()
	hall.layer = 4
	add_child(hall)
	_soft()
	shade = sheet(5, _shade)
	over = sheet(6, _over)
	words_on_top()
	for px in [40, 60, 80]:
		text.warm(px, int(px * 0.24))

func _paper() -> void:
	bath = SubViewport.new()
	bath.render_target_update_mode = SubViewport.UPDATE_DISABLED
	add_child(bath)
	baking = _cover(bath, PAPER)
	baking.set_shader_parameter("grain", grain)
	baking.set_shader_parameter("houses", picture("houses"))
	var layer := CanvasLayer.new()
	layer.layer = -10
	add_child(layer)
	back = _cover(layer, LIT)
	back.set_shader_parameter("paper", bath.get_texture())

func _cover(parent: Node, code: String) -> ShaderMaterial:
	var it := ColorRect.new()
	it.set_anchors_preset(Control.PRESET_FULL_RECT)
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = code
	it.material = look
	parent.add_child(it)
	return look

## Two singers stand side by side, as in a duet.
func plan(cast: Array[int], size: Vector2) -> Dictionary:
	return columns(cast, size) if cast.size() == 2 else super(cast, size)

## 1 if the words are to the right of the dancer. Two in a row stand back to back at the border between them.
func facing(i: int) -> float:
	return 1.0 if rects[i].position.x > 1 or rects[i].size.x > stage.size.x * 0.9 else -1.0

## Who stands on the other side of the border, or -1.
func partner(i: int) -> int:
	for k in rects:
		if k != i and facing(k) != facing(i) and is_equal_approx(rects[k].position.y, rects[i].position.y):
			return k
	return -1

func _narrow(i: int) -> bool:
	return rects[i].size.x < rects[i].size.y * 1.2

func _full(i: int) -> float:
	return rects[i].size.y * (0.90 if _narrow(i) else TALL)

## A place in a window, counted from the side the dancer has.
func place(i: int, x: float, y: float) -> Vector2:
	var rect: Rect2 = rects[i]
	return rect.position + rect.size * Vector2(x if facing(i) > 0 else 1.0 - x, y)

func _feet(i: int) -> Vector2:
	return Vector2(place(i, FROM_BORDER * _full(i) / rects[i].size.x, 0).x, rects[i].end.y + 0.05 * _full(i))

func arranged() -> void:
	for child in hall.get_children():
		child.queue_free()
	for pile in [dancers, echoes, counters, troupes, frames, wet, clouds]:
		pile.clear()
	for i in rects:
		var paint := _frame(rects[i])
		paint.draw.connect(func() -> void: fx.splash(paint, i, rects[i].position))
		wet[i] = paint
	for i in rects:
		_stage(i)
	_bake()

func _frame(rect: Rect2) -> Control:
	var frame := Control.new()
	frame.clip_contents = true
	frame.mouse_filter = Control.MOUSE_FILTER_IGNORE
	frame.position = rect.position
	frame.size = rect.size
	hall.add_child(frame)
	return frame

func _stage(i: int) -> void:
	var rect: Rect2 = rects[i]
	frames[i] = _frame(rect)
	var inside := Control.new()
	inside.mouse_filter = Control.MOUSE_FILTER_IGNORE
	frames[i].add_child(inside)
	var it := Dancer.new(stage.lanes[i], i, heads, grain, _full(i))
	troupes[i] = []
	if rect.size.x > stage.size.x * 0.9:
		for k in int(rect.size.x / rect.size.y / 0.55 - 0.8):
			var one := _twin(it)
			one.material.set_shader_parameter("far", Vector4(_tone(i).r, _tone(i).g, _tone(i).b, 0.62))
			inside.add_child(one)
			troupes[i].append(one)
	echoes[i] = _twin(it)
	counters[i] = Counter.new(stage.lanes[i], heads, grain)
	dancers[i] = it
	for node in [echoes[i], it, counters[i]]:
		inside.add_child(node)

func _twin(it: Dancer) -> MeshInstance2D:
	var twin := MeshInstance2D.new()
	twin.mesh = it.mesh
	twin.material = it.look.duplicate()
	return twin

## From below, under the words, and in a narrow window from the side above the words.
func _place_counter(i: int) -> void:
	var rect: Rect2 = rects[i]
	var it: Counter = counters[i]
	var size_ := 0.42 * rect.size.y
	it.position = place(i, 0.68, 1.0) - rect.position
	it.rotation = 0
	if _narrow(i):
		size_ = 0.40 * rect.size.x
		it.position = place(i, 1.0, 0.20) - rect.position
		it.rotation = -facing(i) * 1.15
	it.scale = Vector2(facing(i), 1) * size_ / 0.190

## A dancer ends at the edge of the sheet, but a hand that is held reaches over the border.
func _cut(i: int) -> void:
	var over_: float = dancers[i].tied * 0.50 * _full(i)
	var left := over_ if facing(i) > 0 else 0.0
	frames[i].position = rects[i].position - Vector2(left, 0)
	frames[i].size = rects[i].size + Vector2(over_, 0)
	frames[i].get_child(0).position.x = left

## Muted along its own hue: mixed with brown, green would turn to olive.
func _tone(i: int) -> Color:
	var own_: Color = stage.lanes[i].color
	return Color.from_hsv(own_.h, own_.s * 0.76, own_.v * 0.80)

func _bake() -> void:
	bath.size = Vector2i(stage.size)
	var boxes := []
	var tints := []
	var raws := []
	var stands := []
	for i in rects:
		var rect: Rect2 = rects[i]
		var unit := rect.size.y / 540
		var own_: Color = stage.lanes[i].color
		var tone := _tone(i)
		var pale := Color(0.82, 0.72, 0.56).lerp(Color.from_hsv(own_.h, 0.40, 0.72), 0.50)
		var mid: Vector2 = Vector2(_feet(i).x - rect.position.x, rect.size.y - 0.47 * _full(i)) / unit
		boxes.append(Vector4(rect.position.x, rect.position.y, rect.size.x, rect.size.y))
		tints.append(Vector4(tone.r, tone.g, tone.b, 1))
		raws.append(Vector4(pale.r, pale.g, pale.b, 1))
		stands.append(Vector4(mid.x, mid.y, 0.36 * _full(i) / unit, 0.56 * _full(i) / unit))
	while boxes.size() < 4:
		for pile in [boxes, tints, raws, stands]:
			pile.append(Vector4.ONE)
	for pair in [["px", stage.size], ["rect", boxes], ["tint", tints], ["raw", raws], ["stand", stands], ["count", rects.size()]]:
		baking.set_shader_parameter(pair[0], pair[1])
	for pair in [["px", stage.size], ["rect", boxes], ["count", rects.size()]]:
		back.set_shader_parameter(pair[0], pair[1])
	bath.render_target_update_mode = SubViewport.UPDATE_ONCE

func tick(delta: float) -> void:
	fx.step(delta)
	var heat := [0.0, 0.0, 0.0, 0.0]
	var n := 0
	for i in rects:
		var lane = stage.lanes[i]
		heat[n] = lane.heat
		n += 1
		var other := partner(i)
		dancers[i].paired = other >= 0 and lane.state == Lane.SING and stage.lanes[other].state == Lane.SING
		dancers[i].dance(stage, delta)
		_stand(i)
		_place_counter(i)
		_follow(i)
		_cut(i)
		dancers[i].look.set_shader_parameter("dim", 0.35 + 0.65 * lane.heat)
		counters[i].count(stage, delta)
		fade[i] = maxf(0, fade[i] - delta * 1.9)
		echoes[i].visible = fade[i] > 0
		echoes[i].material.set_shader_parameter("echo", 0.85 * fade[i])
		wet[i].queue_redraw()
	back.set_shader_parameter("heat", Vector4(heat[0], heat[1], heat[2], heat[3]))
	over.queue_redraw()
	shade.queue_redraw()

## They may bend and leap as they like, but stand so that the face stays in sight: not under the words, not cut off.
func _stand(i: int) -> void:
	var it: Dancer = dancers[i]
	var tall := _full(i)
	var feet: Vector2 = _feet(i) - rects[i].position
	var low: float = (_box(i).position.y if _narrow(i) else rects[i].end.y) - rects[i].position.y - 0.09 * tall
	var aside := clampf(it.face.x, -0.20, 0.05) - it.face.x
	it.scale = Vector2(facing(i), 1) * tall
	it.position = Vector2(feet.x + aside * tall * facing(i), clampf(feet.y + it.face.y * tall, 0.115 * tall, low) - it.face.y * tall)
	it.hold = Vector2(-FROM_BORDER * _full(i) / tall - aside, (feet.y - it.position.y) / tall - 0.76 + 0.05 * cos(PI * stage.beat))

## The troupe comes up from below, one after the other, and does each step half a beat after the last in line.
func _follow(i: int) -> void:
	var tall := _full(i) * TROUPE
	var from := 0.95 * _full(i)
	var each: float = (rects[i].size.x - from + 0.22 * tall) / maxi(1, troupes[i].size())
	for k in troupes[i].size():
		var one: MeshInstance2D = troupes[i][k]
		var up := smoothstep(0.12 * k, 0.55 + 0.12 * k, stage.lanes[i].heat)
		one.visible = up > 0.01
		if not one.visible:
			continue
		var was: Array = dancers[i].before(0.125 * (k + 1) / stage.tempo)
		one.position = Vector2(from + each * k, rects[i].size.y + 0.05 * tall + (1.0 - up) * 1.2 * tall)
		one.scale = Vector2(-1.0 if k % 2 == 0 else 1.0, 1) * tall
		one.material.set_shader_parameter("bone", was[1])
		one.material.set_shader_parameter("warp", was[2])
		one.material.set_shader_parameter("seed", floorf(stage.clock * 8.0) + k)

## Where a dancer's hand is on the screen.
func _hand(i: int, side: int) -> Vector2:
	var it: Dancer = dancers[i]
	return rects[i].position + it.position + it.warped(it.spot(Figure.HAND_L if side == 0 else Figure.HAND_R, Vector2(Figure.UPPER + Figure.FORE + 0.09, 0))) * it.scale

## A hit throws a hand out, leaves the last pose behind in thin crayon and puts paint on the paper. A good line is a
## leap in a burst of paint. The longer the streak, the longer it all stays, so a good run fills the sheet.
func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not dancers.has(i):
		return
	var it: Dancer = dancers[i]
	var power: float = [0.45 + 0.18 * mark.grade, 0.8, 1.0, 1.0][mark.kind]
	var spot := _hand(i, it.throw(power))
	if fade[i] < 0.35:
		fade[i] = 1.0
		echoes[i].position = it.position
		echoes[i].scale = it.scale
		echoes[i].material.set_shader_parameter("bone", it.bones)
		echoes[i].material.set_shader_parameter("warp", it.warp)
	var chest := _feet(i) - Vector2(0, 0.74 * _full(i))
	if mark.kind == 3:
		it.leap()
		_burst(i, chest, 5 + 3 * mark.grade)
		fx.add("text", place(i, 0.66, 0.80), CREAM, 92 * _unit(i), 1.1, {lane = i, text = PRAISE[mark.grade], look = _shout})
		return
	for k in [mark.grade, 1, 2][mark.kind]:
		_stroke(i, spot, (spot - chest).angle() + (k - 0.5) * 0.5, (0.16 + 0.09 * power) * _full(i), mark.streak + k)

func _stroke(i: int, spot: Vector2, way: float, size_: float, n: int) -> void:
	var tone: Color = [CREAM, stage.lanes[i].color, Color(0.86, 0.60, 0.22), Color(0.80, 0.28, 0.16)][n % 4]
	fx.add("dab", spot, tone, size_, 0.9 + 0.12 * minf(stage.lanes[i].streak, 14), {way = way, cell = n % 4, lane = i})

func _burst(i: int, chest: Vector2, many: int) -> void:
	for k in many:
		var way := TAU * (k + 0.35 * sin(k * 7.0)) / many
		_stroke(i, chest + Vector2.from_angle(way) * 0.16 * _full(i), way, (0.34 + 0.10 * sin(k * 5.0)) * _full(i), k)

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960 * (1.4 if _narrow(i) else 1.0))

## The words are beside the face in a wide window and below it in a narrow one.
func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if _narrow(i):
		var low := rect.end.y - 0.035 * rect.size.y
		return Rect2(rect.position.x + 0.04 * rect.size.x, low - 0.38 * rect.size.y, 0.92 * rect.size.x, 0.38 * rect.size.y)
	var from := 0.465 * _full(i)
	var wide := rect.size.x - from - 0.030 * rect.size.x
	var x := rect.position.x + (from if facing(i) > 0 else rect.size.x - from - wide)
	return Rect2(x, rect.position.y + 0.07 * rect.size.y, wide, 0.56 * rect.size.y)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = CREAM, lit = _pale(lane.color) if pair.is_empty() else pair[1], rim = INK, edge = 0.27, pop = _pop(line), lift = 0.10, tilt = 0.03}
	text.read(canvas, lane, stage, _box(i), int((86 if _narrow(i) else 82) * _unit(i)), look, alpha)

## A word that is sung grows, but never into its neighbor: the longer the words, the less.
func _pop(line: Dictionary) -> float:
	if not pops.has(line.id):
		var widest := 1.0
		for word in line.words:
			widest = maxf(widest, text.width(word.text, 40) / 40)
		pops[line.id] = 0.09 / widest
	return pops[line.id]

func new_song() -> void:
	pops.clear()

## Sung words are paler than the paper, which has the same color. Only the colors that are light by themselves stay rich,
## or they would look like the words to come.
static func _pale(c: Color) -> Color:
	return Color.from_hsv(c.h, c.s * clampf(remap(c.get_luminance(), 0.49, 0.72, 0.60, 0.98), 0.60, 0.98), 1.0)

## A dark cloud with soft edges, to be stretched behind the lines.
func _soft() -> void:
	var image := Image.create_empty(128, 128, false, Image.FORMAT_LA8)
	for y in 128:
		for x in 128:
			var d := Vector2(absf(x - 63.5), absf(y - 63.5)) / 63.5
			image.set_pixel(x, y, Color(1, 1, 1, smoothstep(1.0, 0.45, d.x) * smoothstep(1.0, 0.30, d.y)))
	soft = ImageTexture.create_from_image(image)

## One cloud for all the lines that show. It takes the light and the contrast out of whatever dances there.
func _shade(canvas: Control) -> void:
	for i in rects:
		var all := Rect2()
		for seen in text.spots.get(i, {}).values():
			var it := Rect2(seen[1] - Vector2(seen[0].width / 2, 0), Vector2(seen[0].width, seen[0].height))
			all = all.merge(it) if all.has_area() else it
		if not clouds.has(i):
			clouds[i] = [all, 0.0]
		var cloud: Array = clouds[i]
		if all.has_area():
			all = all.grow_individual(0.17 * all.size.x, 0.13 * rects[i].size.y, 0.17 * all.size.x, 0.13 * rects[i].size.y)
			cloud[0] = all if cloud[1] < 0.02 else Rect2(cloud[0].position.lerp(all.position, 0.12), cloud[0].size.lerp(all.size, 0.12))
		cloud[1] = lerpf(cloud[1], 0.74 * float(all.has_area()), 0.12)
		canvas.draw_texture_rect(soft, cloud[0], false, Color(_tone(i).darkened(0.82), cloud[1] * reading(i)))

func _shout(canvas: CanvasItem, word: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	text.say(canvas, word, spot, px, Color(color, alpha), Color(INK, alpha), int(px * 0.26), Vector2.ONE * scale, -0.04)

func _over(canvas: Control) -> void:
	fx.paint(canvas, ["text"])
	var card := title_card()
	if card <= 0:
		return
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	var px := int(170 * u)
	var name_: String = stage.song.title.to_upper()
	while px > 40 and text.width(name_, px) > stage.size.x * 0.52:
		px = int(px * 0.92)
	var half := Vector2(maxf(text.width(name_, px) / 2 + 60 * u, 300 * u), px * 0.62 + 74 * u)
	canvas.draw_colored_polygon(_torn(mid + Vector2(5, 8) * u, half, u), Color(INK, 0.85 * card))
	canvas.draw_colored_polygon(_torn(mid, half, u), Color(0.93, 0.87, 0.76, card))
	text.say(canvas, name_, mid - Vector2(0, 38 * u), px, Color(INK, card))
	text.say(canvas, stage.song.artist.to_upper(), mid + Vector2(0, half.y - 62 * u), int(58 * u), Color(0.72, 0.24, 0.14, card))

## A slip of paper, torn by hand.
func _torn(mid: Vector2, half: Vector2, u: float) -> PackedVector2Array:
	var edge := PackedVector2Array()
	for side in 4:
		var from: Vector2 = [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)][side] * half
		var to: Vector2 = [Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1), Vector2(-1, -1)][side] * half
		var steps := 22 if side % 2 == 0 else 7
		for k in steps:
			var rough := (4.0 * sin(k * 2.7 + side) + 3.0 * sin(k * 5.3)) * u
			edge.append(mid + from.lerp(to, k / float(steps)) + (to - from).normalized().orthogonal() * rough)
	return edge

## A great hand that comes up under the words and counts on its fingers.
class Counter extends "res://themes/schiele/figure.gd":
	var lane: Lane
	var _open := [1.0, 1.0, 1.0, 1.0, 1.0]
	var _high := 0.0

	func _init(lane_: Lane, heads: Texture2D, grain: Texture2D) -> void:
		super()
		lane = lane_
		dress(heads, grain, lane.color)
		hand(1)
		tube([[0.0, 0.040, 0.044, 0], [0.12, 0.032, 0.036, 0], [0.24, 0.026, 0.030, 0], [0.34, 0.024, 0.028, 0]], [FORE_R], lane.color.darkened(0.12), STRIPES)
		tube([[0.325, 0.020, 0.021, 0], [0.365, 0.021, 0.022, 0]], [FORE_R], Color.WHITE, WHITE)
		finish()

	func count(stage: Node, delta: float) -> void:
		var want := 1.0 if lane.count > 0 and stage.rate > 0 else 0.0
		_high = lerpf(_high, want, 1.0 - exp(-delta * (20.0 if want > 0 else 9.0)))
		visible = _high > 0.02
		if not visible:
			return
		for f in 5:
			var up := 1.0 if f > 0 and f <= maxi(lane.count, 1) else 0.0
			_open[f] = lerpf(_open[f], up, 1.0 - exp(-delta * 24.0))
		var hit := exp(-lane.into * 7.0) * float(lane.count > 0)
		var from := Vector2(0, 0.56 - 0.22 * _high - 0.008 * hit)      # Only the hand and its cuff show.
		var lean := -PI / 2 + 0.10 * hit * (1 if lane.count % 2 else -1)
		put(FORE_R, from + Vector2.from_angle(lean) * UPPER, lean)
		fingers(1, spot(FORE_R, origin[HAND_R]), lean, 0.85 + 0.35 * hit, 0.06, 1.0, _open)
		show_pose(floorf(stage.clock * 8.0))
