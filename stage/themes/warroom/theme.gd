extends "res://core/theme.gd"
## A situation room that takes a song very seriously. Every word is a triangle on its way in.

const Hall := preload("res://themes/warroom/hall.gd")
const FLIGHT := 1.0      ## Bars from the sea to the word.
## The status board, which has never had anything to report.
const BOARD := ["ALL QUIET", "COFFEE: ADEQUATE", "SEA STATE: CALM", "NOTHING TO REPORT", "LINE OPEN", "HUMMING: FRIENDLY", "PAPER TRAY 2 EMPTY", "CHAIRS: ROLLING"]
## The second color of each window's flowers.
const OTHER := [Color(1.0, 0.72, 0.30), Color(1.0, 0.42, 0.22), Color(0.72, 1.0, 0.35), Color(0.35, 0.95, 1.0)]

var text := Lyrics.new(face("SairaSemiCondensed"))
var seas: ImageTexture
var world := Node3D.new()
var halls := {}
var over: Control
var turn := 0            ## Which line the board shows,
var turned := 0.0        ## and since when.

func _ready() -> void:
	big_face = "SairaSemiCondensed"
	var picture := Image.load_from_file(ProjectSettings.globalize_path("res://themes/warroom/seas.png"))
	picture.generate_mipmaps()
	seas = ImageTexture.create_from_image(picture)
	add_child(world)
	var air := WorldEnvironment.new()
	air.environment = Environment.new()
	air.environment.background_mode = Environment.BG_COLOR
	air.environment.background_color = Color.BLACK
	air.environment.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	world.add_child(air)
	world.add_child(Camera3D.new())
	over = sheet(5, _over)
	words_on_top()

## A window that stays as it is keeps its hall.
func arranged() -> void:
	for i in halls.keys():
		if not rects.has(i) or halls[i].made_for != _wants(i):
			halls[i].queue_free()
			halls.erase(i)
	for i in rects:
		if halls.has(i):
			continue
		var hall := Hall.new()
		world.add_child(hall)
		hall.made_for = _wants(i)
		hall.build(i, rects[i], stage.size, stage.lanes[i].color, OTHER[i], seas, text.font, face("ShareTechMono"))
		halls[i] = hall

func _wants(i: int) -> Array:
	return [rects[i], stage.size, stage.lanes[i].color]

func new_song() -> void:
	for hall in halls.values():
		hall.forget()
		hall.drawn = 0.0

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960 * 1.25)

func _box(i: int) -> Rect2:
	return Rect2(rects[i].position + rects[i].size * Vector2(0.055, 0.125), rects[i].size * Vector2(0.89, 0.48))

func target(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, Hall.RAIL)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else rects[i].position + rects[i].size * Vector2(0.5, 0.35)

func ease_off(to: int) -> void:
	super(to)
	for hall in halls.values():
		hall.ease_off(to)

func tick(delta: float) -> void:
	if turn != floori(stage.bar / 4):
		turn = floori(stage.bar / 4)
		turned = stage.clock
	for i in halls:
		_run(i, halls[i], delta)
	over.queue_redraw()

func _run(i: int, hall: Hall, delta: float) -> void:
	var lane = stage.lanes[i]
	hall.listen(lane.voice.get("voice", 0.0) * lane.heat, delta)
	hall.clear(_box(i))
	_send(i, hall, lane)
	_patrol(hall, lane)
	if not lane.line.is_empty():
		hall.follow(hall.behind(word_spot(i, lane.line.id)).y, delta)
	var seconds := int(maxf(0, stage.clock - stage.song_at))
	hall.tell(BOARD[posmod(turn * 3 + i * 2, BOARD.size())], minf(stage.clock - turned, hall.joy_age - 3))
	hall.tell_time("T+%02d:%02d" % [seconds / 60, seconds % 60])
	hall.live(stage, lane, delta)

## Every word gets a triangle, one bar before it is sung.
func _send(i: int, hall: Hall, lane) -> void:
	if stage.rate <= 0 or title_card() > 0.5:
		return
	for line in lane.lines:
		if line.to < stage.bar or line.from > stage.bar + FLIGHT:
			continue
		for n in line.words.size():
			var word: Dictionary = line.words[n]
			if word.from - FLIGHT > stage.bar or word.from < stage.bar + 0.25 or hall.routes.has(word.id):
				continue
			var there := hall.behind(word_spot(i, word.id))
			hall.launch(word.id, Vector2(there.x, hall.sky * (0.48 + 0.145 * (n * 2 % 3))), word.from - FLIGHT, word.from, 1.0)

## With nobody singing, two slow triangles meet in the sky every eight bars.
func _patrol(hall: Hall, lane) -> void:
	var id := -1 - floori(stage.bar / 8)
	if stage.rate <= 0 or not lane.shown.is_empty() or lane.state != Lane.REST or hall.routes.has(id):
		return
	hall.launch(id, Vector2(0, 0.13), stage.bar, stage.bar + 7, 1.3)
	hall.bloom(Vector2(0, 0.13), 2, 0.12, stage.clock + 7 / stage.tempo, 2.2)

func landed(lane: Lane, mark: Dictionary) -> void:
	var hall: Hall = halls[lane.index]
	var there = hall.catch_(mark.id, stage.bar)
	var p: Vector2 = there if there != null else Vector2(hall.behind(word_spot(lane.index, mark.id)).x, hall.sky * 0.56)
	match mark.kind:
		0:
			hall.bloom(p, 4 + mark.grade, 0.10 + 0.025 * mark.grade, stage.clock)
		1:
			hall.bloom(p, 8, 0.09, stage.clock + 0.12, 1.0)
		2:
			hall.bloom(p, 9, 0.26, stage.clock, 1.8)
		3:
			_salvo(hall, mark.grade)

## The whole map blooms, one flower as large as the sea and one in every corner. The desks light up in a wave.
func _salvo(hall: Hall, grade: int) -> void:
	hall.rejoice(grade)
	var beat: float = 0.25 / stage.tempo
	hall.bloom(Vector2(0, 0.33), 12, 0.50 + 0.12 * grade, stage.clock, 1.6 + 0.5 * grade)
	for k in mini(grade, 1 if hall.small else 2):
		for side in [-1, 1]:
			hall.bloom(Vector2(side * hall.wide * 0.45, [0.11, 0.56][k]), 10, 0.17, stage.clock + (k + 1) * beat / 2, 1.7)

func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var lift := Vector2(0, -minf(a.y, b.y) * 0.55 - 40 * u) + (b - a).orthogonal() * 0.10
	var path := func(k: float) -> Vector2: return a.bezier_interpolate(a + lift, b + lift, b, k)
	var go := t * t * (3 - 2 * t)
	var dashes := 34
	for k in dashes:
		var from_ := float(k) / dashes
		if from_ < go:
			canvas.draw_line(path.call(from_), path.call(minf(go, from_ + 0.6 / dashes)), Color(from.lerp(to, from_), (0.35 + 0.65 * from_ / go) * (1.0 - after)), 5 * u, true)
	if after <= 0:
		var tip: Vector2 = path.call(go)
		var way: Vector2 = (path.call(minf(1, go + 0.02)) - path.call(go - 0.02)).normalized()
		var side := way.orthogonal()
		canvas.draw_colored_polygon(PackedVector2Array([tip + way * 34 * u, tip - way * 20 * u + side * 22 * u, tip - way * 20 * u - side * 22 * u]), to.lerp(Color.WHITE, 0.6))
	else:
		canvas.draw_arc(b, stage.size.y * (0.03 + 0.10 * after), 0, TAU, 48, Color(to, 1.0 - after), 8 * u * (1 - after), true)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color.lerp(Color.WHITE, 0.14 + 0.38 * maxf(lane.color.b, lane.color.g - lane.color.r)) if pair.is_empty() else pair[1]  # Blue on blue and green on green have to be pale.
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.25), lit = tone, rim = Color(lane.color.darkened(0.94), 1.0), edge = 0.24, pop = 0.035, lift = 0.05}
	text.read(canvas, lane, stage, _box(i), int(80 * _unit(i)), look, alpha)

func _over(canvas: Control) -> void:
	var card := title_card()
	if card > 0:
		_title(canvas, card)

func _title(canvas: Control, card: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size * Vector2(0.5, 0.34)
	var px := int(150 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.84:
		px = int(px * 0.92)
	text.say(canvas, stage.song.title, mid, px, Color(1, 1, 1, card), Color(0, 0, 0, card), int(px * 0.2))
	text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.85), int(54 * u), Color(1, 1, 1, 0.85 * card), Color(0, 0, 0, card), int(12 * u))
