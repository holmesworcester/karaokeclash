extends "res://core/theme.gd"
## A race on an Irish strand. It starts as a woodcut on colored paper. A singer turns it into thick
## paint, stroke by stroke, and other riders come along.

const Ride := preload("res://themes/yeats/ride.gd")
const Inks := preload("res://themes/yeats/inks.gd")
const CELL := Vector2(448, 344)
const UNIT := 0.00130        ## Window heights in one unit of the horse's drawing.
const SAND := 0.93           ## Where hooves touch the ground.
const HOST := [[-0.56, 0.835, 0.72], [0.55, 0.815, 0.62], [-0.92, 0.805, 0.58], [0.93, 0.835, 0.70], [-1.35, 0.835, 0.72], [1.40, 0.81, 0.62]]

var text := Lyrics.new(face("AlfaSlabOne"))
var strand: ShaderMaterial
var rides := {}
var slaps: Array[Dictionary] = []
var wood: ImageTexture
var dabs: ImageTexture
var looks: Array[ShaderMaterial] = []
var sheets: Array[Control] = []
var posts: Array[Control] = []
var tint := PackedVector3Array()     ## Five flat inks for each mic: sky, dark, light, sand, black.
var rng := RandomNumberGenerator.new()

func _ready() -> void:
	big_face = "AlfaSlabOne"
	handoffs = false
	strand = backdrop(Inks.STRAND)
	for name_ in ["sky", "strand", "folk"]:
		for kind in ["wood", "paint"]:
			strand.set_shader_parameter("%s_%s" % [name_, kind], _picture("%s-%s" % [name_, kind]))
	wood = _picture("horse-wood")
	dabs = _picture("dabs")
	var horse := _look(Inks.HORSE)
	horse.set_shader_parameter("in_paint", _picture("horse-paint"))
	var slap := _look(Inks.SLAP)
	for it in [[1, _far, horse], [2, func(_canvas): pass, null], [3, _on_sand, slap], [4, _near, horse], [5, _in_air, slap], [6, _bill, null], [7, _runners, horse]]:
		var canvas := sheet(it[0], it[1])
		canvas.material = it[2]
		canvas.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		sheets.append(canvas)
	for i in 4:       # A post never leaves its own window.
		var pane := Control.new()
		pane.clip_contents = true
		pane.draw.connect(_post.bind(pane, i))
		sheets[1].add_child(pane)
		posts.append(pane)
	looks.append(strand)
	words_on_top()

func _picture(name_: String) -> ImageTexture:
	var picture := Image.load_from_file(ProjectSettings.globalize_path("res://themes/yeats/%s.webp" % name_))
	picture.generate_mipmaps()
	return ImageTexture.create_from_image(picture)

func _look(code: String) -> ShaderMaterial:
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = code
	looks.append(look)
	return look

func arranged() -> void:
	tint.clear()
	for lane in stage.lanes:
		tint.append_array(Inks.tints(lane.color))
	var ramps := Inks.ramps(stage.lanes.map(func(lane): return lane.color))
	var boxes := []
	for i in 4:
		var r: Rect2 = rects.get(i, Rect2(0, 0, 1, 1))
		boxes.append(Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
	for look in looks:
		look.set_shader_parameter("tint", tint)
		look.set_shader_parameter("pigment", Inks.pigments())
		look.set_shader_parameter("ramps", ramps)
		look.set_shader_parameter("box", boxes)
	var mics := PackedInt32Array(rects.keys())
	mics.resize(4)
	strand.set_shader_parameter("mics", mics)
	for i in 4:
		posts[i].visible = rects.has(i)
		if rects.has(i):
			posts[i].position = rects[i].position
			posts[i].size = rects[i].size
			if not rides.has(i):
				rides[i] = Ride.new()

func new_song() -> void:
	slaps.clear()
	for ride in rides.values():
		ride.forget()

func tick(delta: float) -> void:
	var state := []
	for i in rects:
		var ride: Ride = rides[i]
		ride.step(stage.lanes[i], stage, delta)
		state.append(Vector4(ride.paint, ride.gone, 0, 0))
	state.resize(4)
	for k in range(rects.size(), 4):
		state[k] = Vector4.ZERO
	strand.set_shader_parameter("ride", state)
	strand.set_shader_parameter("beat", stage.beat)
	slaps = slaps.filter(func(it): return rects.has(it.lane) and stage.clock - it.at < it.life)
	for canvas in sheets + posts:
		canvas.queue_redraw()

func ease_off(to: int) -> void:
	super(to)
	sheets[0].visible = to < 3

## A place in a window: across from its middle, and down from its top, in window heights.
func _at(i: int, x: float, y: float) -> Vector2:
	var r: Rect2 = rects[i]
	return Vector2(r.get_center().x + x * r.size.y, r.position.y + y * r.size.y)

func _lead(i: int) -> float:
	return -0.03 + 0.025 * sin(stage.bar * 0.8 + i) * rides[i].speed + 0.05 * stage.lanes[i].cheer

# --- What answers a singer.

func on_beat(beat: int) -> void:
	for i in rects:
		var ride: Ride = rides[i]
		if ride.speed > 0.5:
			_splash(i, _lead(i) - 0.17, -2.75, 1.25 if beat % 4 == 0 else 0.9)
			_splash(i, _lead(i) + 0.19, -2.2, 1.0 if beat % 4 == 0 else 0.7)
			if ride.paint > 0.6:       # At full speed the paint comes off the horse.
				for k in 2:
					_slap(i, "air", _lead(i) - 0.34, rng.randf_range(0.63, 0.78), rng.randf_range(0.22, 0.34), 0.05, [0, 3][k], 0.55, {way = Vector2(-0.6, rng.randf_range(-0.05, 0.03))})

## Water that a hoof throws up: a fan of strokes, and drops that fly on.
func _splash(i: int, x: float, aim: float, size: float) -> void:
	for k in 5:
		var out := Vector2.from_angle(aim + 0.34 * k)
		var long := (0.14 - 0.012 * k) * size
		_slap(i, "air", x + out.x * long * 0.6, SAND + out.y * long * 0.6, long, 0.05 * size, 0 if k == 1 else 3, 0.34, {way = out * 0.25, turn = out.angle()})
	for k in 5:
		var way := Vector2.from_angle(aim + rng.randf_range(0.0, 1.5)) * rng.randf_range(0.45, 0.95) * size
		_slap(i, "drop", x, SAND - 0.02, 0.055 * size, 0.026 * size, 3, 0.5, {way = way})

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	rides[i].hit(mark)
	var x := _lead(i)
	match mark.kind:
		0:
			_slap(i, "sand", x + rng.randf_range(0.10, 0.34), rng.randf_range(0.90, 0.985), 0.30 + 0.12 * mark.grade, 0.07 + 0.014 * mark.grade, rng.randi() % 4, 3.0)
		1:
			_slap(i, "sand", x + rng.randf_range(0.0, 0.3), rng.randf_range(0.77, 0.86), 0.34, 0.03, 1, 3.0)
		2:
			_slap(i, "air", x - 0.42, 0.68, 0.75, 0.12, 1, 1.0, {way = Vector2(-0.25, -0.03), turn = 0.05})
		3:
			for k in 5:
				_slap(i, "air", x - 0.30 - 0.05 * k, 0.86 - 0.05 * k, 0.62 - 0.05 * k, 0.10, [1, 3, 0, 2, 3][k], 0.9, {way = Vector2(-0.7, -0.05 * k), turn = 0.10 * k - 0.1, late = 0.04 * k})

func _slap(i: int, where: String, x: float, y: float, long: float, wide: float, hue: int, life: float, more := {}) -> void:
	var it := {lane = i, where = where, x = x, y = y, long = long, wide = wide, hue = hue, life = life, at = stage.clock, gone = rides[i].gone, dab = rng.randi() % 8, way = Vector2.ZERO, turn = rng.randf_range(-0.06, 0.06), late = 0.0}
	it.merge(more, true)
	slaps.append(it)
	if slaps.size() > 160:
		slaps.pop_front()

# --- Drawing, from far to near.

func _horse(canvas: Control, i: int, frame: int, x: float, y: float, size: float, kind: float, alpha: float) -> void:
	_stamp(canvas, i, frame, _at(i, x, y), rects[i].size.y * size, kind, rides[i].paint, alpha)

## `high` is the height of the window that a horse of this size belongs in.
func _stamp(canvas: Control, i: int, frame: int, foot: Vector2, high: float, kind: float, paint: float, alpha: float) -> void:
	var tall := high * UNIT * 500.0 / CELL.x
	canvas.draw_set_transform(foot, 0, Vector2(tall, -tall * 0.55 if kind == 0.5 else tall))
	canvas.draw_texture_rect_region(wood, Rect2(-Vector2(248, 366) * CELL.x / 500.0, CELL), Rect2(Vector2(frame % 8, frame / 8) * CELL, CELL), Color(i / 4.0, paint, kind, alpha))

func _far(canvas: Control) -> void:
	for i in rects:
		var ride: Ride = rides[i]
		for n in HOST.size():
			var show := clampf(ride.host - n, 0, 1) * smoothstep(0.3, 0.6, ride.paint)
			var spot: Array = HOST[n]
			if show > 0 and absf(spot[0]) < rects[i].size.x / rects[i].size.y * 0.5 + 0.1:
				var sway := 0.03 * sin(stage.bar * 0.9 + n * 2.1)
				_horse(canvas, i, (ride.frame + 5 * n + 3) % 24, spot[0] + sway - 0.5 * (1 - show), spot[1], spot[2], 1.0, 0.85 * show)
		_horse(canvas, i, ride.frame, _lead(i), SAND + 0.008, 1.0, 0.5, 0.7)
	canvas.draw_set_transform(Vector2.ZERO)

func _near(canvas: Control) -> void:
	for i in rects:
		_horse(canvas, i, rides[i].frame, _lead(i), SAND, 1.0, 0.0, 1.0)
		if rides[i].blend > 0:
			_horse(canvas, i, 24 + (rides[i].frame - 23) % 8, _lead(i), SAND, 1.0, 0.0, rides[i].blend)
	canvas.draw_set_transform(Vector2.ZERO)

func _on_sand(canvas: Control) -> void:
	_strokes(canvas, "sand")

func _in_air(canvas: Control) -> void:
	_strokes(canvas, "air")
	_strokes(canvas, "drop")

func _strokes(canvas: Control, where: String) -> void:
	for it in slaps:
		if it.where != where:
			continue
		var ride: Ride = rides[it.lane]
		var age: float = stage.clock - it.at - it.late
		if age < 0:
			continue
		var high: float = rects[it.lane].size.y
		var x: float = it.x
		var y: float = it.y
		var turn: float = it.turn
		if where == "sand":       # It lies where it fell, and the sand takes it along.
			x -= (ride.gone - it.gone) * (y - 0.45) / 0.48
		else:
			x += it.way.x * age
			y += it.way.y * age
		var part := Rect2(0, it.dab * 128, 512, 128)
		if where == "drop":
			y += 1.5 * age * age
			turn = atan2(it.way.y + 3.0 * age, it.way.x)
			part.position.y = 8 * 128
		canvas.draw_set_transform(_at(it.lane, x, y), turn, Vector2.ONE * high)
		canvas.draw_texture_rect_region(dabs, Rect2(-it.long / 2, -it.wide / 2, it.long, it.wide), part,
			Color((it.lane * 4 + it.hue) / 16.0, ride.paint, clampf(age / 0.13, 0, 1), clampf((it.life - age) * 4, 0, 1)))
	canvas.draw_set_transform(Vector2.ZERO)

func _tint(i: int, which: int) -> Color:
	var c := tint[i * 5 + which]
	return Color(c.x, c.y, c.z)

## The starting post counts the last beats, and is left behind.
func _post(pane: Control, i: int) -> void:
	var ride: Ride = rides[i]
	var lane = stage.lanes[i]
	var x := 0.60 - (ride.gone - ride.post_at if ride.galloping else 0.0)
	if ride.post < 0.02 or absf(x) > 2.0:
		return
	var high := pane.size.y
	var foot := Vector2(pane.size.x / 2 + x * high, (SAND - 0.02) * high)
	var hit := exp(-lane.into * 9) if lane.count > 0 else 0.0
	var turn := 0.06 * hit * (1 if lane.count % 2 else -1)
	pane.draw_set_transform(foot, turn, Vector2(high, high * ride.post))
	_board(pane, Rect2(-0.010, -0.18, 0.020, 0.18), _tint(i, 1), _tint(i, 4), 0.005)
	_board(pane, Rect2(-0.085, -0.325, 0.17, 0.15), _tint(i, 2), _tint(i, 4), 0.009)
	if lane.count > 0:
		text.say(pane, str(lane.count), foot + Vector2(0, -0.25 * high).rotated(turn), int(high * 0.13), _tint(i, 4), Color.TRANSPARENT, 0, Vector2.ONE * (1.0 + 0.45 * hit), turn)
	else:       # A horseshoe, for luck.
		pane.draw_arc(Vector2(0, -0.255), 0.040, PI * 0.68, PI * 2.32, 20, _tint(i, 4), 0.020)
	pane.draw_set_transform(Vector2.ZERO)

## A piece of wood or paper with a printed rule around it, heavier below.
func _board(canvas: Control, r: Rect2, fill: Color, ink: Color, line: float) -> void:
	canvas.draw_rect(Rect2(r.position - Vector2.ONE * line * 0.8, r.size + Vector2.ONE * line * 2.6), ink)
	canvas.draw_rect(r, fill)

## The title is a handbill, and everybody who sings runs across the top of it.
func _bill_at() -> Vector2:
	return stage.size / 2 + Vector2(0, stage.size.y * 0.9 * pow(1 - title_card(), 3))

func _bill(canvas: Control) -> void:
	if title_card() <= 0:
		return
	var high: float = stage.size.y
	var mid := _bill_at()
	var paper := Color(0.955, 0.945, 0.915)
	var ink := Color(0.07, 0.05, 0.06)
	canvas.draw_set_transform(mid, 0, Vector2.ONE * high)
	_board(canvas, Rect2(-0.60, -0.28, 1.20, 0.56), paper, ink, 0.006)
	_board(canvas, Rect2(-0.57, -0.25, 1.14, 0.50), paper, ink, 0.007)
	for y in [-0.055, 0.145]:
		canvas.draw_rect(Rect2(-0.53, y, 1.06, 0.007), ink)
		canvas.draw_rect(Rect2(-0.53, y + 0.012, 1.06, 0.003), ink)
	canvas.draw_set_transform(Vector2.ZERO)
	var lines := _broken(stage.song.title.to_upper())
	var room := 0.17 / lines.size()
	for n in lines.size():
		text.say(canvas, lines[n], mid + Vector2(0, (0.052 + room * (n - (lines.size() - 1) / 2.0)) * high), _fit(lines[n], 1.04 * high, room * 0.86 * high), ink)
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, 0.202 * high), _fit(stage.song.artist, 1.0 * high, 0.055 * high), ink)

func _runners(canvas: Control) -> void:
	if title_card() <= 0:
		return
	var beat: float = stage.beat if stage.rate > 0 else stage.clock * 1.5
	for n in stage.cast.size():
		var x: float = (n - (stage.cast.size() - 1) / 2.0) * 0.255 + 0.012 * sin(beat * 0.7 + n * 2)
		_stamp(canvas, stage.cast[n], int(fposmod(beat + n * 0.21, 1.0) * 24), _bill_at() + Vector2(x, -0.07) * stage.size.y, stage.size.y * 0.42, 0.2, 0.0, 1.0)
	canvas.draw_set_transform(Vector2.ZERO)

func _fit(words: String, wide: float, high: float) -> int:
	return int(minf(high, 100 * wide / maxf(1.0, text.width(words, 100))))

## A long title in two rows of about the same length.
func _broken(title: String) -> Array[String]:
	var best := -1
	for k in title.length():
		if title[k] == " " and (best < 0 or absi(2 * k - title.length()) < absi(2 * best - title.length())):
			best = k
	if title.length() < 15 or best < 0:
		return [title]
	return [title.left(best), title.substr(best + 1)]

# --- Words.

func _box(i: int) -> Rect2:
	var r: Rect2 = rects[i]
	return Rect2(r.position + r.size * Vector2(0.04, 0.045), r.size * Vector2(0.92, 0.545))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return _box(i).get_center()

## The same hue, as light as gold is, so that sung words stand out from paint of their own color.
func _pale(c: Color) -> Color:
	return Color.from_ok_hsl(c.ok_hsl_h, 1.0, maxf(c.ok_hsl_l, 0.78))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var r: Rect2 = rects[i]
	var ink := _tint(i, 4)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color(1, 0.985, 0.93), lit = _pale(lane.color if pair.is_empty() else pair[1]), rim = ink, edge = 0.26,
			shade = ink, drop = Vector2(0.035, 0.06), pop = 0.10, lift = 0.06}
	text.read(canvas, lane, stage, _box(i), int(minf(r.size.y * 0.135, r.size.x * 0.062)), look, alpha)
