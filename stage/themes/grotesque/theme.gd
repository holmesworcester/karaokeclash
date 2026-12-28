extends "res://core/theme.gd"
## The carved faces in the dark parts of a church. Each mic has its own corner and its own creature.

const Nook := preload("res://themes/grotesque/nook.gd")
const Carving := preload("res://themes/grotesque/carving.gd")
const Chips := preload("res://themes/grotesque/chips.gd")

var text := Lyrics.new(face("Grenze"))
var world: Node3D
var nooks := {}
var chips := Chips.new()
var puffs: Array[Dictionary] = []   ## Dust: where it is, which way it drifts, its size, color and age.
var haze: GradientTexture2D
var dust: Control
var over: Control
var rng := RandomNumberGenerator.new()

func _ready() -> void:
	big_face = "Grenze"
	text.gap = 0.16   # A word that grows must not touch the next.
	world = flat_world()
	world.add_child(chips)
	haze = GradientTexture2D.new()
	haze.fill = GradientTexture2D.FILL_RADIAL
	haze.fill_from = Vector2(0.5, 0.5)
	haze.fill_to = Vector2(0.5, 0.0)
	haze.gradient = Gradient.new()
	haze.gradient.set_color(0, Color(1, 1, 1, 0.55))
	haze.gradient.set_color(1, Color(1, 1, 1, 0))
	haze.width = 64
	haze.height = 64
	dust = sheet(3, _dust)
	over = sheet(5, _over)
	words_on_top()

func arranged() -> void:
	for it in nooks.values():
		it.queue_free()
	nooks.clear()
	for i in rects:
		var rect: Rect2 = rects[i]
		var it := Nook.new(stage.lanes[i], rect.size.x / rect.size.y, _right(i), rects.size() == 1)
		it.position = at(Vector2(rect.get_center().x, rect.position.y))
		it.scale = Vector3.ONE * rect.size.y / stage.size.y * 10.8
		world.add_child(it)
		nooks[i] = it
	while stage.feed.film and Carving.fetch():
		pass

## Where each line of words is, in the measure of a nook, with the dots before it.
func _lines(i: int) -> Array[Rect2]:
	var rect: Rect2 = rects[i]
	var got: Array[Rect2] = [Rect2(), Rect2(), Rect2(), Rect2()]
	for seen in text.spots.get(i, {}).values():
		var size := Vector2(seen[0].width, seen[0].height) / rect.size.y
		got[seen[2].row % 4] = Rect2((seen[1] - Vector2(rect.get_center().x, rect.position.y)) / rect.size.y - Vector2(size.x / 2, 0), size)
	return got

func _right(i: int) -> bool:
	return rects[i].position.y > 1

func _strip(i: int) -> bool:
	return rects[i].size.x / rects[i].size.y > 2.6

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if _strip(i):
		var side := rect.size.y * 0.90
		return Rect2(rect.position + Vector2(rect.size.x * 0.015 if _right(i) else side, rect.size.y * 0.05), Vector2(rect.size.x * 0.985 - side, rect.size.y * 0.52))
	return Rect2(rect.position + rect.size * Vector2(0.065, 0.035), rect.size * Vector2(0.87, 0.43))

## A place in a nook, counted from the middle of its top in heights of the window.
func _place(i: int, spot: Vector2) -> Vector2:
	var rect: Rect2 = rects[i]
	return Vector2(rect.get_center().x, rect.position.y) + spot * rect.size.y

func target(i: int) -> Vector2:
	return _place(i, nooks[i].asleep[0])

## The candle goes from one hand to the next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var unit: float = stage.size.y / 1080
	var path := func(u: float) -> Vector2: return a.lerp(b, u) - Vector2(0, sin(PI * u) * 120 * unit)
	var go := t * t * (3 - 2 * t)
	for k in 12:
		var u := maxf(0, go - k * 0.022)
		var r: float = (74.0 - 5.0 * k) * unit * (1.0 - after)
		var warm := Color(1, 0.75, 0.4).lerp(from.lerp(to, u), 0.25 + 0.05 * k)
		canvas.draw_texture_rect(haze, Rect2(path.call(u) - Vector2(r, r), Vector2(2 * r, 2 * r)), false, Color(warm, 0.6))
	if after > 0:
		var r := (60 + 260 * after) * unit
		canvas.draw_texture_rect(haze, Rect2(b - Vector2(r, r), Vector2(2 * r, 2 * r)), false, Color(to.lerp(Color.WHITE, 0.3), 0.8 * (1 - after)))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

func _puff(i: int, spot: Vector2, count: int, size: float, wide := 1.0) -> void:
	var tall: float = rects[i].size.y
	for n in count:
		puffs.append({at = _place(i, spot) + Vector2(rng.randf_range(-1, 1), rng.randf_range(-0.4, 0.4)) * size * tall * wide, way = Vector2(rng.randf_range(-0.12, 0.12), rng.randf_range(0.0, 0.16)) * tall,
			size = size * tall * rng.randf_range(0.5, 1.0), color = stage.lanes[i].color.lerp(Color(1, 0.93, 0.82), 0.45), age = -0.03 * n, life = rng.randf_range(0.7, 1.4)})
	while puffs.size() > 90:
		puffs.pop_front()

func _knock(i: int, spot: Vector2, count: int, force: float) -> void:
	if _box(i).has_point(_place(i, spot)):   # Nothing flies up behind the words.
		return
	var tall: float = rects[i].size.y / stage.size.y * 10.8
	chips.knock(at(_place(i, spot), 0.42 * tall), count, force * tall, stage.lanes[i].color.lerp(Color(0.95, 0.88, 0.75), 0.4), at(rects[i].end).y)

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not nooks.has(i):
		return
	var it: Nook = nooks[i]
	var who = it.lead
	var face_ := Vector2(who.home.x, -who.home.y)
	var big: float = who.size
	match mark.kind:
		0:
			it.hop = maxf(it.hop, 0.15 + 0.10 * mark.grade)
			var side := 1.0 if rng.randf() < 0.5 else -1.0
			_knock(i, face_ + Vector2(side * 0.42, -0.10) * big, 2 + 2 * mark.grade, 0.9)
			_puff(i, face_ + Vector2(side * 0.45, 0.0) * big, 1 + mark.grade, 0.07)
		1:
			_knock(i, face_ + Vector2(0, -0.30) * big, 6, 0.9)
		2:
			it.hop = 1.0
			for side in [-1, 1]:
				_knock(i, face_ + Vector2(0.55 * side, 0) * big, 8, 1.0)
			_puff(i, face_ + Vector2(0, 0.35) * big, 5, 0.12, 2.0)
		3:
			it.hop = 1.3
			for head in it.choir + it.spouts:
				_knock(i, Vector2(head.home.x, -head.home.y), 2 + mark.grade, 0.7)
				_puff(i, Vector2(head.home.x, -head.home.y + 0.05), 2, 0.09)

## Stone breaks: a shove, a face that comes through, or the whole wall.
func _broke(i: int, spot: Vector3, much: float) -> void:
	var it: Nook = nooks[i]
	var wide: float = it.lead.size * 0.55 if much > 0.45 else 0.06
	for k in (12 if much > 1 else 5):
		var a := rng.randf() * TAU
		var from := Vector2(spot.x, -spot.y) + Vector2(cos(a), sin(a)) * wide
		_knock(i, from, 4 if much > 1 else 2, 0.5 + 0.5 * much)
		_puff(i, from, 2 if much > 1 else 1, 0.05 + 0.06 * much)

func tick(delta: float) -> void:
	Carving.fetch()
	chips.step(delta)
	for i in nooks:
		var it: Nook = nooks[i]
		var rect: Rect2 = rects[i]
		it.lines = _lines(i)
		it.tick(stage, delta)
		for piece in it.news:
			_broke(i, piece[0], piece[1])
		it.news.clear()
		# Stone that turns on stone.
		if it.lead.grind > 0.55 and rng.randf() < delta * 9:
			_puff(i, Vector2(it.lead.home.x + rng.randf_range(-0.4, 0.4) * it.lead.size, 0.94), 1, 0.06)
	for it in puffs:
		it.age += delta
	puffs = puffs.filter(func(it): return it.age < it.life)
	dust.queue_redraw()
	over.queue_redraw()

func _dust(canvas: Control) -> void:
	for it in puffs:
		if it.age < 0:
			continue
		var t: float = it.age / it.life
		var r: float = it.size * (0.5 + 1.1 * sqrt(t))
		canvas.draw_texture_rect(haze, Rect2(it.at + it.way * it.age - Vector2(r, r), Vector2(2 * r, 2 * r)), false, Color(it.color, 0.42 * (1 - t) * minf(1, t * 8)))

func _over(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var unit: float = stage.size.y / 1080
	canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0.02, 0.01, 0.0, 0.30 * card))
	var px := int(150 * unit)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.86:
		px = int(px * 0.92)
	var mid: Vector2 = stage.size * Vector2(0.5, 0.34)
	for part in [[Vector2(0, 0.045), Color(0, 0, 0, 0.8 * card)], [Vector2.ZERO, Color(1, 0.95, 0.84, card)]]:
		text.say(canvas, stage.song.title, mid + part[0] * px, px, part[1], Color(0.06, 0.03, 0.02, card), int(px * 0.12))
	text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.80), int(58 * unit), Color(1, 0.88, 0.66, card), Color(0.06, 0.03, 0.02, card), int(8 * unit))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var lit: Color = lane.color if pair.is_empty() else pair[1]
		lit = lit.lerp(Color.WHITE, clampf(0.78 - lit.get_luminance(), 0, 0.60))   # Paler than any wall in its own color.
		return {base = Color(1, 0.98, 0.93) if pair.is_empty() else pair[0].lightened(0.3), lit = lit, rim = Color(0.03, 0.02, 0.02), edge = 0.25, pop = 0.045, lift = 0.05}
	var most := rect.size.y * (0.155 if rects.size() == 1 else 0.185)
	text.read(canvas, lane, stage, _box(i), int(minf(most, rect.size.x * 0.085)), look, alpha)
