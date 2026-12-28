extends "res://core/theme.gd"
## Four paintings by Gustav Klimt that listen. The faces are still. Everything they wear moves.

const Painting := preload("res://themes/klimt/painting.gd")
const INK := Color(0.07, 0.035, 0.02)
const GOLD := Color(1.0, 0.86, 0.46)
const SUNG := [Color(1.0, 0.42, 0.30), Color(1.0, 0.70, 0.06), Color(0.36, 0.96, 0.44), Color(0.40, 0.74, 1.0)]
const UNSUNG := Color(1, 0.99, 0.97)
const FLIGHT := {1: 0.35, 2: 0.6, 3: 1.0}   ## How much of the robe flies at the end of a phrase.

var text: Lyrics
var wall: CanvasLayer
var over: Control
var paintings := {}
var singer := Vector2()    ## Where on the screen the singing is. The sunflowers look there.

func _ready() -> void:
	big_face = "Amarante"
	wall = CanvasLayer.new()
	wall.layer = 1
	add_child(wall)
	over = sheet(5, _over)
	words_on_top()

## Amarante is drawn for books. For a wall it is made bolder and set closer.
func _type() -> Lyrics:
	var bold := FontVariation.new()
	bold.base_font = face("Amarante")
	bold.variation_embolden = 0.6
	bold.spacing_glyph = -roundi(stage.size.y / 540)
	return Lyrics.new(bold)

func arranged() -> void:
	text = _type()
	for it in paintings.values():
		it.queue_free()
	paintings.clear()
	for i in rects:
		var it := Painting.new(stage, stage.lanes[i], rects[i])
		wall.add_child(it)
		it.ease_off(level)
		paintings[i] = it

func ease_off(to: int) -> void:
	super(to)
	for it in paintings.values():
		it.ease_off(to)

func tick(delta: float) -> void:
	singer = singer.lerp(_singing(), 1.0 - exp(-delta * 2.5))
	for i in paintings:
		var it = paintings[i]
		it.singer = it.room.transform.affine_inverse() * (singer - it.position)
		it.tick(delta)
	over.queue_redraw()

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960 * 1.25)

## The words have the wide quiet field beside the figure.
func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	var side := rect.size.y * 0.44
	var far := rect.size.y * 0.05
	var from: float = rect.position.x + (far if i % 2 else side)
	return Rect2(from, rect.position.y + rect.size.y * 0.07, rect.size.x - side - far, rect.size.y * 0.595)

func target(i: int) -> Vector2:
	return paintings[i].spot(Vector2(rects[i].size.x / rects[i].size.y * 0.62, 0.775)) if paintings.has(i) else rects[i].get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

## The middle of everybody who sings now, as near as the word itself. Without a singer it is the title's place.
func _singing() -> Vector2:
	var sum := Vector2.ZERO
	var many := 0
	for i in paintings:
		var lane = stage.lanes[i]
		if lane.state == Lane.SING or lane.count > 0:
			var now := word_spot(i, lane.line.words[0].id)
			for word in lane.line.words:
				if word.from <= stage.bar:
					now = word_spot(i, word.id)
			sum += now
			many += 1
	return sum / many if many else stage.size * Vector2(0.5, 0.35)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	_tell(i, lane)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = SUNG[i] if pair.is_empty() else pair[1]
		return {base = UNSUNG, lit = tone, rim = INK, edge = 0.24, pop = 0.09, lift = 0.08}
	text.read(canvas, lane, stage, _box(i), int(86 * _unit(i)), look, alpha)

## Tells the painting where its words are, and which line to keep clear.
func _tell(i: int, lane) -> void:
	var it = paintings[i]
	var most := int(86 * _unit(i))
	var all := Rect2()
	it.busy = Vector2.ZERO
	for line in lane.shown:
		var lay := text.lay_out(line, lane, _box(i), most)
		var top: Vector2 = text.top_of(line, lane, _box(i), lay, most) - it.position
		var here := Rect2(top.x - lay.width / 2, top.y, lay.width, lay.height)
		all = all.merge(here) if all.has_area() else here
		if line.id == lane.line.get("id"):
			it.busy = Vector2(here.get_center().y, here.size.y / 2 + lay.px * 0.25) / it.size.y
	it.words = all

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not paintings.has(i):
		return
	var it = paintings[i]
	# Flowers open around the word and in the meadow below it.
	var at := Vector2(absf(word_spot(i, mark.id).x - it.spot(Vector2.ZERO).x) / rects[i].size.y, 0.88)
	match mark.kind:
		0:
			it.bloom(at, 0.45 + 0.2 * mark.grade)
		1:
			it.flare = 1.0
		2:
			it.bloom(at, 1.2)
		3:
			it.bloom(at, 1.3)
			it.glow = 1.0
			it.take_off(FLIGHT[mark.grade])

func _over(canvas: Control) -> void:
	for i in rects:
		_frame(canvas, rects[i], stage.lanes[i])
		_count(canvas, i)
	var card := title_card()
	if card > 0:
		_title(canvas, card)

## A narrow gold frame with a chequer in each corner, as the Vienna workshops made them.
func _frame(canvas: Control, rect: Rect2, lane) -> void:
	var u: float = stage.size.y / 1080
	var gold: Color = Color(0.93, 0.72, 0.30).lerp(lane.color, 0.25) * (0.6 + 0.4 * lane.heat)
	gold.a = 1
	var box := rect.grow(-4 * u)
	canvas.draw_rect(box, Color(INK, 0.9), false, 8 * u)
	canvas.draw_rect(box, gold, false, 3 * u)
	var s := 7 * u
	for corner in [box.position, Vector2(box.end.x, box.position.y), box.end, Vector2(box.position.x, box.end.y)]:
		var way: Vector2 = (rect.get_center() - corner).sign()
		canvas.draw_rect(Rect2(corner, way * s * 3).abs(), INK)
		for n in 9:
			if n % 2 == 0:
				canvas.draw_rect(Rect2(corner + way * Vector2(n % 3, n / 3) * s, way * s).abs(), gold)

## The number stands in the coil that opens on its beat.
func _count(canvas: Control, i: int) -> void:
	var lane = stage.lanes[i]
	if lane.count > 0:
		var it = paintings[i]
		var tall: float = rects[i].size.y
		var grow := 1.0 + 0.9 * exp(-lane.into * 9)
		text.say(canvas, str(lane.count), it.spot(it.tree.eye(4 - lane.count)), int(tall * 0.17), GOLD, INK, int(tall * 0.04), Vector2.ONE * grow)

func _flower(canvas: CanvasItem, at: Vector2, wide: float, cell: int, turn: float, alpha: float) -> void:
	canvas.draw_set_transform(at, turn)
	canvas.draw_texture_rect_region(Painting.picture("flowers"), Rect2(-wide / 2, -wide / 2, wide, wide), Rect2(cell % 8 * 256, cell / 8 * 256, 256, 256), Color(1, 1, 1, alpha))
	canvas.draw_set_transform(Vector2.ZERO)

## A garland flies from one painting to the next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	super(canvas, a, b, t, after, from.lerp(GOLD, 0.6), to.lerp(GOLD, 0.6))
	if after > 0:
		return
	var side := (b - a).orthogonal() * 0.12
	var go := t * t * (3 - 2 * t)
	for k in range(6, -1, -1):
		var u := maxf(0, go - k * 0.05)
		var cells: Array = Painting.SCENES[k % 4].cells
		_flower(canvas, a.lerp(b, u) + side * sin(PI * u), stage.size.y * (0.075 - 0.007 * k), cells[k], t * 6 + k, 1)

func _title(canvas: Control, alpha: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	var px := int(150 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.76:
		px = int(px * 0.92)
	var half := Vector2(maxf(text.width(stage.song.title, px) / 2 + 90 * u, 420 * u), 190 * u)
	var box := Rect2(mid - half, half * 2)
	canvas.draw_rect(box, Color(INK, 0.92 * alpha))
	canvas.draw_rect(box.grow(-12 * u), Color(GOLD, alpha), false, 3 * u)
	canvas.draw_rect(box.grow(-22 * u), Color(GOLD, 0.6 * alpha), false, 1.5 * u)
	text.say(canvas, stage.song.title, mid - Vector2(0, 36 * u), px, Color(GOLD, alpha))
	text.say(canvas, stage.song.artist, mid + Vector2(0, 98 * u), int(56 * u), Color(1, 0.98, 0.93, alpha))
