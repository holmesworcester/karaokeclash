extends Node
## What every theme shares: where the mics go, and when to do what. A theme is a folder in
## stage/themes with a theme.gd that extends this and a theme.json that names it.

const Lyrics := preload("res://core/lyrics.gd")
const Lane := preload("res://core/lane.gd")

var stage: Node
var rects := {}             ## Lane -> Rect2. The desk's small pictures use these too.
var handoffs := true
var big_face := "Anton"   ## The loudest type it has.
var own := 0.94            ## How far the scenery takes on that color.
var _washed: Array[ShaderMaterial] = []
var level := 0              ## How much the governor has taken away.

static var _fonts := {}
static var _cjk: FontFile = null
static var _cjk_checked := false

static func _cjk_fallback() -> FontFile:
	if not _cjk_checked:
		_cjk_checked = true
		for candidate in [
			"/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
			"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
		]:
			if FileAccess.file_exists(candidate):
				var f := FontFile.new()
				f.load_dynamic_font(candidate)
				f.set_face_index(0, 2)  # Noto Sans CJK SC
				f.antialiasing = TextServer.FONT_ANTIALIASING_GRAY
				f.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
				_cjk = f
				break
	return _cjk

## Straight from the file, so the project needs no import step.
static func face(name_: String) -> FontFile:
	if not _fonts.has(name_):
		var font := FontFile.new()
		font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/%s.ttf" % name_))
		font.antialiasing = TextServer.FONT_ANTIALIASING_GRAY
		font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
		var cjk := _cjk_fallback()
		if cjk:
			font.fallbacks = [cjk] as Array[Font]
		_fonts[name_] = font
	return _fonts[name_]

func arrange() -> void:
	rects = plan(stage.cast, stage.size)
	arranged()

## Everybody gets as much room as there is. Nobody swaps sides in the middle of a song.
func plan(cast: Array[int], size: Vector2) -> Dictionary:
	var result := {}
	match cast.size():
		0:
			pass
		1:
			result[cast[0]] = Rect2(Vector2.ZERO, size)
		2:
			return columns(cast, size)
		_:
			for i in cast:
				result[i] = Rect2(Vector2(i % 2, i / 2) * size / 2, size / 2)
				if not (i ^ 1) in cast:  # Nobody beside this one, so it has the whole row.
					result[i] = Rect2(0, i / 2 * size.y / 2, size.x, size.y / 2)
	return result

## Side by side, as in a fight or a race.
func columns(cast: Array[int], size: Vector2) -> Dictionary:
	var result := {}
	for n in cast.size():
		result[cast[n]] = Rect2(n * size.x / cast.size(), 0, size.x / cast.size(), size.y)
	return result

func arranged() -> void: pass
func new_song() -> void: pass
func tick(_delta: float) -> void: pass
func on_beat(_beat: int) -> void: pass
func landed(_lane: Lane, _mark: Dictionary) -> void: pass
func ease_off(to: int) -> void: level = to

## Where this mic's first word is, for whatever flies to it.
func target(i: int) -> Vector2:
	return rects[i].get_center()

## Where a word is on the screen, for whatever bursts out of it.
func word_spot(i: int, _id: int) -> Vector2:
	return target(i)

## What is worth a click in this window now, as a place on the screen: an arrow, a heart, a button. With
## null the hand (`stage.pointer`) follows the singing.
func pointer_spot(_i: int):
	return null

func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var side := (b - a).orthogonal() * 0.12
	var path := func(u: float) -> Vector2: return a.lerp(b, u) + side * sin(PI * u)
	var go := t * t * (3 - 2 * t)
	if after <= 0:
		for k in 14:
			var u := maxf(0, go - k * 0.028)
			var size: float = (15.0 - k) * stage.size.y / 1080 * 1.6
			canvas.draw_circle(path.call(u), size, Color(from.lerp(to, u), 0.5 * (1.0 - k / 14.0)))
	else:
		canvas.draw_arc(b, stage.size.y * (0.04 + 0.12 * after), 0, TAU, 48, Color(to, 1.0 - after), 10.0 * (1 - after), true)

## Praise for the last line gives way to the count for the next one. Without `stage.callouts` there is
## none, so a theme only has to look at that for its cue words.
func hush(i: int) -> void:
	var fx = get("fx")
	if fx:
		fx.items = fx.items.filter(func(it): return it.kind != "text" or it.get("lane") != i)

func praising(i: int) -> bool:
	return get("fx").items.any(func(it): return it.kind == "text" and it.get("lane") == i)

## Words have a sheet of their own, painted last, so that no cue or flash can cover them.
const LENS := 15       ## It bends every layer below it.
const WORDS := 20
var _ghost: Control
var page: Control      ## Not for words that are solid, which have their own place in the world.

## Under them hangs a faint copy for the lens, so that an effect has letters to tear and nobody has
## to read torn letters.
func words_on_top() -> void:
	page = sheet(WORDS, func(canvas: Control) -> void:
		for i in rects:
			paint_words(canvas, i, reading(i)))
	_ghost = sheet(LENS - 1, func(canvas: Control) -> void:
		var notebook = stage.witness
		stage.witness = null
		for i in rects:
			if stage.lens.bends(i) and reading(i) > 0:
				paint_words(canvas, i, 0.85 * reading(i))
		stage.witness = notebook)

## How much of a window's words shows. The title and the commercial take their place.
func reading(i: int) -> float:
	return (1.0 - title_card()) * (1.0 - stage.takeover.opened(i))

func paint_page() -> void:
	if page:
		page.queue_redraw()
	if _ghost:
		_ghost.queue_redraw()

func paint_words(_canvas: Control, _i: int, _alpha: float) -> void:
	pass

## A layer that covers the screen, drawn by one function.
func sheet(z: int, painter: Callable, add := false) -> Control:
	var layer := CanvasLayer.new()
	layer.layer = z
	add_child(layer)
	var it := Control.new()
	it.set_anchors_preset(Control.PRESET_FULL_RECT)
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if add:
		var look := CanvasItemMaterial.new()
		look.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
		it.material = look
	it.draw.connect(painter.bind(it))
	layer.add_child(it)
	return it

## Scenery in the colors of whoever sings in front of it: the same picture, from a dark shade of the
## mic's color to a pale one. A singer knows their window without a word on it.
const WASH := """
uniform vec4 own_rect[4]; uniform vec3 own_tone[4]; uniform float own_heat[4]; uniform int own_count; uniform float own_much; uniform vec2 own_px;
vec3 in_color(vec3 c, vec2 at) {
	for (int k = 0; k < own_count; k++) {
		vec2 f = (at - own_rect[k].xy) / own_rect[k].zw;
		if (f.x < 0. || f.y < 0. || f.x > 1. || f.y > 1.) continue;
		float l = clamp(dot(c, vec3(.34, .46, .20)), 0., 1.);
		vec3 tone = own_tone[k];
		// Even the darkest corner is dark red, not black, and dark gold must not turn into brown.
		vec3 duo = l < .4 ? mix(tone * .27, tone * .70, l * 2.5) : mix(tone * .70, mix(tone, vec3(1.), .45), (l - .4) / .6);
		c = mix(c, duo * (.86 + .14 * own_heat[k]), own_much);
		break;
	}
	return c;
}
"""

static func in_color(code: String) -> String:
	var head := code.find(";") + 1
	if code.substr(head).strip_edges().begins_with("render_mode"):
		head = code.find(";", head) + 1
	return code.substr(0, head) + WASH + code.substr(head).replace("COLOR = vec4(c", "COLOR = vec4(in_color(c, UV / own_px)")

func color_in() -> void:
	var boxes := []
	var tones := []
	var heats := []
	for i in rects:
		var r: Rect2 = rects[i]
		var c: Color = stage.lanes[i].color
		boxes.append(Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
		tones.append(Vector3(c.r, c.g, c.b))
		heats.append(stage.lanes[i].heat)
	while boxes.size() < 4:
		boxes.append(Vector4(0, 0, 1, 1))
		tones.append(Vector3.ZERO)
		heats.append(0.0)
	for look in _washed:
		for pair in [["own_rect", boxes], ["own_tone", tones], ["own_heat", heats], ["own_count", rects.size()], ["own_much", own], ["own_px", Vector2.ONE / stage.size]]:
			look.set_shader_parameter(pair[0], pair[1])

## A full-screen shader behind everything.
func backdrop(code: String, z := -10) -> ShaderMaterial:
	var layer := CanvasLayer.new()
	layer.layer = z
	add_child(layer)
	var it := ColorRect.new()
	it.set_anchors_preset(Control.PRESET_FULL_RECT)
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = in_color(code)
	_washed.append(look)
	it.material = look
	layer.add_child(it)
	return look

## Solids in front of the backdrop, in the same places as type: 1 unit is 100 points of a
## 1080-line screen, and at(point) says where in the world that point is.
## With a `depth`, the eye stands that far back, and only what is at depth 0 lines up with type.
func flat_world(tilt := 0.0, depth := 0.0) -> Node3D:
	var world := Node3D.new()
	add_child(world)
	var air := WorldEnvironment.new()
	air.environment = Environment.new()
	air.environment.background_mode = Environment.BG_CANVAS
	air.environment.background_canvas_max_layer = -1
	air.environment.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	world.add_child(air)
	var eye := Camera3D.new()
	if depth > 0:
		eye.fov = rad_to_deg(2 * atan(5.4 / depth))
		eye.position = Vector3(0, 0, depth)
	else:
		eye.projection = Camera3D.PROJECTION_ORTHOGONAL
		eye.size = 10.8
		eye.position = Vector3(0, 0, 40)
	eye.far = 90
	world.set_meta("eye", eye)
	world.set_meta("air", air.environment)
	world.set_meta("sun", null)
	world.add_child(eye)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-42, 28 + tilt, 0)
	sun.light_energy = 1.0
	world.add_child(sun)
	return world

func at(point: Vector2, z := 0.0) -> Vector3:
	var unit: float = 1080.0 / stage.size.y / 100.0
	return Vector3((point.x - stage.size.x / 2) * unit, (stage.size.y / 2 - point.y) * unit, z)

## 1 while the title should be on show, easing to 0 as the first singer gets ready.
func title_card() -> float:
	if stage.song.title.is_empty():
		return 0.0
	var soonest := INF
	for i in stage.cast:
		var lane = stage.lanes[i]
		if lane.line:
			soonest = minf(soonest, lane.to_go)
		if not lane.lines.is_empty() and lane.lines[0].from < stage.bar and lane.lines[0].to > stage.bar - 8:
			soonest = 0
	# Words come before a title. They are up from four bars before the first one.
	var show := clampf((soonest - 4.0) * 2.0, 0, 1)
	return show * clampf((stage.clock - stage.song_at) * 3.0, 0, 1)

func hash01(text: String) -> float:
	return absi(text.hash()) % 1000 / 1000.0
