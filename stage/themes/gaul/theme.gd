extends "res://core/theme.gd"
## A page of an album, one picture to a singer. The words are lettered over the fight.

const Pen := preload("res://themes/gaul/pen.gd")
const Panel_ := preload("res://themes/gaul/panel.gd")
const PAPER := Color("fffbf4")

var text := Lyrics.new(face("Boogaloo"))
var loud := Lyrics.new(face("LondrinaSolid"))
var back: ShaderMaterial
var frames: Control
var paper: Texture2D
var easel := CanvasLayer.new()
var panels := {}
var pens := {}

func _ready() -> void:
	big_face = "LondrinaSolid"
	text.gap = 0.07  # The word being sung grows into it.
	back = backdrop(FileAccess.get_file_as_string("res://themes/gaul/sky.gdshader"))
	easel.layer = 3
	add_child(easel)
	paper = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/gaul/art/paper.png")))
	frames = sheet(5, _frames)
	frames.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
	words_on_top()

func arranged() -> void:
	for it in panels.values():
		it.visible = false
	for i in rects:
		var lane = stage.lanes[i]
		if not pens.has(i) or pens[i].own != lane.color:
			pens[i] = Pen.new(lane.color, loud.font)
		if not panels.has(i):
			panels[i] = Panel_.new()
			panels[i].clip_contents = true
			panels[i].texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
			panels[i].stage = stage
			panels[i].lane = lane
			easel.add_child(panels[i])
		panels[i].pen = pens[i]
		panels[i].visible = true
		var rect: Rect2 = rects[i]
		panels[i].dress(rect, rect.get_center().x > stage.size.x / 2 + 1 or (rects.size() == 2 and rect.position.y > 1))

func ease_off(to: int) -> void:
	super(to)
	for pen in pens.values():
		pen.coarse = to > 1

func new_song() -> void:
	for it in panels.values():
		it.forget()

func tick(delta: float) -> void:
	var boxes := []
	var tints := []
	var moods := []
	var centers := []
	for i in rects:
		var it: Control = panels[i]
		var rect: Rect2 = rects[i]
		it.words = Rect2(_box(i).position - rect.position, _box(i).size)
		it.reading = it.lane.shown.reduce(func(most, line): return maxf(most, Lyrics.presence(line, it.lane, stage)), 0.0)
		it.tick(delta)
		var mid: Vector2 = it.contact() + Vector2(0, -70)
		boxes.append(Vector4(rect.position.x, rect.position.y, rect.size.x, rect.size.y))
		tints.append(Vector4(it.lane.color.r, it.lane.color.g, it.lane.color.b, it.flip))
		moods.append(Vector4(it.lane.heat, smoothstep(0.1, 0.8, it.feast), it.burst, it.ground))
		centers.append(Vector4(mid.x, mid.y, it.zoom, 0))
	while boxes.size() < 4:
		for list in [boxes, tints, moods, centers]:
			list.append(Vector4(0, 0, 1, 1))
	for pair in [["px", stage.size], ["t", stage.clock], ["rect", boxes], ["tint", tints], ["mood", moods], ["center", centers], ["count", rects.size()]]:
		back.set_shader_parameter(pair[0], pair[1])
	frames.queue_redraw()

func landed(lane: Lane, mark: Dictionary) -> void:
	panels[lane.index].landed(mark)

func target(i: int) -> Vector2:
	return rects[i].position + panels[i].lips

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else rects[i].get_center()

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	var tall := 0.375 if stage.lanes[i].rows < 3 else 0.465
	var box := Rect2(rect.position + rect.size * Vector2(0.065, 0.035), rect.size * Vector2(0.87, tall))
	return box

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	# Paler than the sky behind it, but never so pale that it looks like a word still to come.
	var sung: Color = lane.color.lerp(Color.WHITE, clampf(1.05 - 1.4 * lane.color.get_luminance(), 0.0, 0.42))
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = PAPER if pair.is_empty() else pair[0].lightened(0.3), lit = sung if pair.is_empty() else pair[1],
			rim = Pen.INK, edge = 0.25, halo = Color(Pen.INK, 0.35), halo_edge = 0.42, pop = 0.05, lift = 0.06}
	text.read(canvas, lane, stage, _box(i), int(minf(rect.size.y * 0.155, rect.size.x * 0.078) * (0.8 if rects.size() == 1 else 1.0)), look, alpha)

## White paper between the pictures, and a line of ink round each that no ruler has touched.
func _frames(canvas: Control) -> void:
	canvas.draw_texture_rect(paper, Rect2(Vector2.ZERO, stage.size), true)
	var u: float = stage.size.y / 1080
	var gap := 7 * u
	for i in rects:
		var r: Rect2 = rects[i]
		for side in [Rect2(r.position, Vector2(r.size.x, gap)), Rect2(r.position, Vector2(gap, r.size.y)),
				Rect2(r.position + Vector2(0, r.size.y - gap), Vector2(r.size.x, gap)), Rect2(r.position + Vector2(r.size.x - gap, 0), Vector2(gap, r.size.y))]:
			canvas.draw_rect(side, PAPER)
		var inner := r.grow(-gap)
		var corners := [inner.position, Vector2(inner.end.x, inner.position.y), inner.end, Vector2(inner.position.x, inner.end.y)]
		for k in 4:
			var a: Vector2 = corners[k]
			var b: Vector2 = corners[(k + 1) % 4]
			var way := (b - a).normalized()
			var side := way.orthogonal()
			var thick: float = [3.5, 6.5, 7.5, 4.0][k] * u
			canvas.draw_colored_polygon(PackedVector2Array([a - way * 3 * u, a.lerp(b, 0.5) + side * 1.5 * u, b + way * 4 * u, b - side * thick, a.lerp(b, 0.4) - side * thick * 0.75, a - side * thick]), Pen.INK)
	var card := title_card()
	if card > 0:
		_title(canvas, card, u)

## Paper and ink only: a color would belong to somebody.
func _title(canvas: Control, show: float, u: float) -> void:
	var mid: Vector2 = stage.size / 2
	var name_: String = stage.song.title
	var px := int(170 * u)
	while px > 40 and loud.width(name_, px) > stage.size.x * 0.74:
		px = int(px * 0.92)
	var wide := loud.width(name_, px) / 2 + 160 * u
	var grow: float = show * (1 + 0.03 * stage.pulse)
	for pass_ in 3:
		var shape := PackedVector2Array()
		for k in 44:
			var far: float = (1.0 if k % 2 == 0 else 0.8) * (1 + 0.07 * sin(k * 5.1)) * grow
			shape.append(mid + Vector2.from_angle(TAU * k / 44) * (Vector2(wide, 255 * u) * far + Vector2.ONE * [30.0, 16.0, 0.0][pass_] * u) + (Vector2(4, 8) * u if pass_ == 1 else Vector2.ZERO))
		canvas.draw_colored_polygon(shape, Color([PAPER, Pen.INK, PAPER][pass_], show))
	loud.say(canvas, name_, mid + Vector2(6, 2) * u, px, Color(Pen.INK, show), Color(Pen.INK, show), int(px * 0.3), Vector2.ONE * grow, -0.04)
	loud.say(canvas, name_, mid + Vector2(0, -8) * u, px, Color(PAPER, show), Color(Pen.INK, show), int(px * 0.14), Vector2.ONE * grow, -0.04)
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, 0.62 * px + 30 * u), int(64 * u), Color(Pen.INK, show), Color.TRANSPARENT, 0, Vector2.ONE * grow, -0.04)
