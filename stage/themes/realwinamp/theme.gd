extends "res://core/theme.gd"
## A PC of about 2001 for every mic, as real as it goes. The desks are drawn on one sheet at their own points, the
## words on another at the coarse points of a karaoke disc, and both are enlarged without smoothing.

const Crash := preload("res://themes/realwinamp/crash.gd")
const Disc := preload("res://themes/realwinamp/disc.gd")
const Desk := preload("res://themes/realwinamp/desk.gd")

var text := Disc.new(Desk.crisp("ArchivoHeavy"))
var desks := {}
var room := SubViewport.new()     ## All desks, one point to a point of their screens.
var disc := SubViewport.new()     ## All words, one point to a point of the disc.
var board := Control.new()
var fine := 1.0                   ## Points of the stage to one of a desk, and
var coarse := 3.0                 ## to one of the disc.
var _room_view := TextureRect.new()
var _disc_look := ShaderMaterial.new()
var _rests := []                  ## Which windows halt, and when. See crash.gd.
var _known := []

func _ready() -> void:
	text.gap = 0.14
	text.lead = 1.04
	big_face = "ArchivoHeavy"
	room.disable_3d = true
	room.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	room.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(room)
	disc.disable_3d = true
	disc.transparent_bg = true
	disc.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	disc.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(disc)
	board.draw.connect(_board)
	disc.add_child(board)
	var under := CanvasLayer.new()
	under.layer = -5
	add_child(under)
	_room_view.texture = room.get_texture()
	_room_view.stretch_mode = TextureRect.STRETCH_SCALE
	_room_view.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_room_view.mouse_filter = Control.MOUSE_FILTER_IGNORE
	under.add_child(_room_view)
	var top := CanvasLayer.new()
	top.layer = WORDS
	add_child(top)
	page = ColorRect.new()
	page.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_disc_look.shader = Shader.new()
	# A disc knows sixteen steps of each color, and a point is there or it is not.
	_disc_look.shader.code = """shader_type canvas_item;
uniform sampler2D disc : filter_nearest, repeat_disable;
void fragment() {
	vec4 c = textureLod(disc, UV, 0.);
	COLOR = vec4(floor(c.rgb / max(c.a, .01) * 15. + .5) / 15., step(.5, c.a));
}"""
	_disc_look.set_shader_parameter("disc", disc.get_texture())
	page.material = _disc_look
	top.add_child(page)

func arranged() -> void:
	for it in desks.values():
		it.queue_free()
	desks.clear()
	if rects.is_empty():
		return
	var tall: float = rects.values()[0].size.y
	# Whole points only. Below 540 lines there is no such thing as a real size, so there it is scaled.
	fine = maxf(1.0, floorf(tall / 540)) if tall >= 540 else tall / 540
	coarse = maxf(1.0, floorf(tall / 180)) if tall >= 540 else tall / 180
	room.size = Vector2i((stage.size / fine).ceil())
	disc.size = Vector2i((stage.size / coarse).ceil())
	board.size = disc.size
	_room_view.size = Vector2(room.size) * fine
	_room_view.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST if fine >= 1 else CanvasItem.TEXTURE_FILTER_LINEAR
	page.size = Vector2(disc.size) * coarse
	for i in rects:
		var it := Desk.new(stage, i, Rect2(rects[i].position / fine, rects[i].size / fine), coarse / fine)
		room.add_child(it)
		desks[i] = it

## The words' part of a disc's picture, in points of the disc.
func _box(i: int) -> Rect2:
	var field := _field(i)
	return field.grow_individual(-8, -8, -8, -8)

func _field(i: int) -> Rect2:
	var it: Desk = desks[i]
	return Rect2((it.position + it.field.position) * fine / coarse, it.field.size * fine / coarse)

## The pointer flies to a window's title bar, clear of the words.
func target(i: int) -> Vector2:
	var field := _field(i)
	return Vector2(field.get_center().x, field.position.y) * coarse - Vector2(0, (Desk.HEAD - 15) * fine)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known * coarse if known != null else _field(i).get_center() * coarse

func landed(lane: Lane, mark: Dictionary) -> void:
	desks[lane.index].landed(mark)

func tick(delta: float) -> void:
	var card := title_card()
	var news := [desks.keys(), stage.tempo, desks.keys().map(func(i): return stage.lanes[i].pages)]
	if news != _known:
		_known = news
		_rests = Crash.plan(stage.lanes, desks.keys(), stage.tempo)
	for i in desks:
		var rest := _rests.filter(func(it): return it[0] == i and stage.bar >= it[1] and stage.bar < it[3])
		desks[i].step(delta, card, rest[0] if rest else [])
	board.queue_redraw()

func _board() -> void:
	var card := title_card()
	for i in desks:
		if stage.takeover.opened(i) < 1 and not desks[i].halted():
			_words(i, reading(i))
			if card > 0.5:
				_card(i)

func _words(i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var box := _box(i)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var lit: Color = lane.color if pair.is_empty() else pair[1]
		var first: bool = line.id == lane.line.get("id") or lane.line.is_empty()
		return {base = Color.WHITE if first else Color(0.80, 0.80, 0.80), lit = lit.lerp(Color.WHITE, 0.22), rim = Color.BLACK, edge = 0.13,
			shade = Color.BLACK, drop = Vector2(0.10, 0.12), pop = 0.0, lift = 0.0}
	text.read(board, lane, stage, box, 16 if box.size.x < 260 else 24, look, alpha, true)
	# How long the band plays alone. The discs had it, and it is worth knowing.
	if lane.shown.is_empty() and lane.line and stage.rate > 0 and alpha > 0.5:
		var left := ceili(lane.to_go / stage.tempo)
		if left > 0 and left < 100:
			var mid := _field(i).get_center().round()
			text.say(board, str(left), mid, 48, Color.WHITE, Color.BLACK, 5)
			if stage.callouts:
				text.say(board, "INSTRUMENTAL", mid - Vector2(0, 36), 14, lane.color.lerp(Color.WHITE, 0.4), Color.BLACK, 2)

## The first picture on a disc: a loud flat color and the name of the song.
func _card(i: int) -> void:
	var field := _field(i)
	var mid := field.get_center().round()
	var rows := _broken(stage.song.title.to_upper(), field.size.x - 24)
	var px: int = rows[0]
	for k in rows[1].size():
		var at := mid + Vector2(0, roundf((k - rows[1].size() / 2.0 + 0.5) * px * 1.1) - 12)
		text.say(board, rows[1][k], at + Vector2(2, 2), px, Color.BLACK, Color.BLACK, 4)
		text.say(board, rows[1][k], at, px, Color.WHITE, Color.BLACK, 4)
	if stage.song.artist:
		var who: String = stage.song.artist.to_upper().replace(" ", "  ")
		var small := 12
		while small > 8 and text.width(who, small) > field.size.x - 20:
			small -= 1
		text.say(board, who, Vector2(mid.x, roundf(field.end.y - 22)), small, Color.BLACK)

## A title in one row or two, as large as it goes: [size, rows].
func _broken(title: String, wide: float) -> Array:
	var words := title.split(" ", false)
	var best := [0, [title]]
	for cut in maxi(1, words.size()):
		var rows := ["  ".join(words.slice(0, words.size() - cut))]
		if cut:
			rows.append("  ".join(words.slice(words.size() - cut)))
		var px := 34
		while px > 9 and rows.any(func(row): return text.width(row, px) > wide):
			px -= 1
		if px > best[0]:
			best = [px, rows]
	return best

## The pointer carries the turn to the next desk, with the trail that one could switch on.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, _from: Color, _to: Color) -> void:
	var go := t * t * (3 - 2 * t)
	var unit := maxf(1.0, fine) * 2
	var way := PackedVector2Array([a, b])
	if desks.keys().any(func(i): return desks[i].halted() and rects[i].has_point(a)):
		return
	for i in rects:   # To another row it takes the way down over the player, not over the words.
		if absf(a.y - b.y) > 1 and rects[i].has_point(a if a.x <= b.x else b):
			var x := _field(i).end.x * coarse + 36 * fine
			way = [a, Vector2(x, a.y), Vector2(x, b.y), b]
	for k in 6 if after <= 0 else 1:
		canvas.draw_set_transform(_along(way, maxf(0, go - k * 0.05)).round(), 0, Vector2.ONE * unit)
		Desk.pointer(canvas, (1.0 - k / 6.0) * (1.0 - after))
	canvas.draw_set_transform(Vector2.ZERO)

## The point at a part of a way with corners.
static func _along(way: PackedVector2Array, part: float) -> Vector2:
	var long := 0.0
	for k in way.size() - 1:
		long += way[k].distance_to(way[k + 1])
	var left := long * part
	for k in way.size() - 1:
		var step := way[k].distance_to(way[k + 1])
		if left <= step:
			return way[k].move_toward(way[k + 1], left)
		left -= step
	return way[-1]
