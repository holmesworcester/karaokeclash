extends "res://core/theme.gd"
## A tall house at bedtime, cut open. In every great room somebody should be asleep, and sings.

const Room := preload("res://themes/bedtime/room.gd")
const NIGHT := Color(0.075, 0.045, 0.10)
const CREAM := Color(1.0, 0.975, 0.90)
const SUNG := [Color(1.0, 0.52, 0.47), Color(1.0, 0.77, 0.10), Color(0.42, 0.94, 0.46), Color(0.50, 0.78, 1.0)]
const WINDOWS := [2, 0, 1, 3]       ## The way of the moon through the house, by mic.
const PANES := Rect2(1072, 416, 504, 283.5)    ## Where all four rooms are in the picture of the house.
const MOON := Vector2(300, 262)
const STARS := [Vector2(72, 92), Vector2(610, 70), Vector2(548, 214), Vector2(742, 146), Vector2(668, 330), Vector2(884, 78), Vector2(842, 266), Vector2(930, 402), Vector2(1008, 172), Vector2(64, 420),
	Vector2(1086, 70), Vector2(1186, 196), Vector2(1572, 60), Vector2(1690, 152), Vector2(1846, 82), Vector2(1772, 268), Vector2(1880, 380), Vector2(1716, 414), Vector2(980, 560), Vector2(60, 850), Vector2(1846, 540)]

var text: Lyrics
var floors := CanvasLayer.new()
var over: Control
var sky: Control
var house: Control
var outside: ImageTexture
var away := 0.0                     ## 1 while we stand outside, before the first song line.
var rooms := {}
var sheets: Array[ImageTexture] = []
var brushes := []
var cuts: Array

func _ready() -> void:
	big_face = "JostBold"
	text = Lyrics.new(face("JostBold"))
	text.gap = 0.07  # The word being sung grows into it.
	cuts = JSON.parse_string(FileAccess.get_file_as_string("res://themes/bedtime/cuts.json"))
	for n in 4:
		sheets.append(_picture("room-%d" % n))
	brushes = [_picture("ridges"), _picture("coat")]
	floors.layer = 1
	add_child(floors)
	outside = _picture("house")
	sky = sheet(0, _sky)
	house = sheet(3, _house)
	house.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	over = sheet(5, _over)
	words_on_top()

func _picture(name_: String) -> ImageTexture:
	var picture := Image.load_from_file(ProjectSettings.globalize_path("res://themes/bedtime/%s.webp" % name_))
	picture.generate_mipmaps()
	return ImageTexture.create_from_image(picture)

func arranged() -> void:
	for i in rooms:
		rooms[i].visible = rects.has(i)
	for i in rects:
		if not rooms.has(i):
			rooms[i] = Room.new(stage, stage.lanes[i], sheets[i], cuts[i], load("res://themes/bedtime/paint.gdshader"), brushes)
			floors.add_child(rooms[i])
		var rect: Rect2 = rects[i]
		rooms[i].dress(rect, rect.size.x < stage.size.x and rect.position.x > 1)

func new_song() -> void:
	for room in rooms.values():
		room.new_song()

func tick(delta: float) -> void:
	var hour := _hour()
	# Outside, until the song begins. The title stays longer, over the sleeping rooms.
	var out: bool = title_card() > 0 and not _begun() and (stage.rate <= 0 or stage.clock - stage.song_at < 1.0)
	away = 1.0 if out and stage.clock - stage.song_at < 0.2 else move_toward(away, 1.0 if out else 0.0, delta * 1.2)
	floors.transform = _to_window()
	_move_moon(hour)
	for i in rects:
		var room: Control = rooms[i]
		room.hour = hour
		var box := _written(i)
		if box.has_area():
			box = room.inside(Rect2(box.position - rects[i].position, box.size))
			var soon := 1 - exp(-delta * (6.0 if room.reading > 0.1 else 60.0))
			room.words = Rect2(room.words.position.lerp(box.position, soon), room.words.size.lerp(box.size, soon))
		room.tick(delta)
	for canvas in [sky, house, over]:
		canvas.queue_redraw()

func on_beat(beat: int) -> void:
	for i in rects:
		rooms[i].on_beat(beat)

func landed(lane: Lane, mark: Dictionary) -> void:
	if rects.has(lane.index):
		rooms[lane.index].landed(mark)

## The hour of the song: 0 in the evening, 1 when everything sleeps. The light, the clocks and the moon all keep it.
## It gets dark early.
func _hour() -> float:
	var last: float = stage.lanes.reduce(func(most, lane): return maxf(most, lane.lines[-1].to) if lane.lines else most, 0.0)
	if last <= 0:
		return 0.5 - 0.5 * cos(stage.bar * PI / 48)
	return 1 - pow(1 - clampf(stage.bar / (last + 2), 0, 1), 1.7)

## One moon for the whole house: it comes up in one window, and when it leaves it is in the next. When the song ends
## it stands in the last one.
func _move_moon(hour: float) -> void:
	var stops := []
	for i in WINDOWS:
		if rects.has(i):
			stops.append([i, 0])
	for i in WINDOWS:
		if rects.has(i) and rooms[i].two:
			stops.insert(stops.find([i, 0]) + 1, [i, 1])
	for i in rects:
		rooms[i].moons = [Vector4(0, 0, 80, 0), Vector4(0, 0, 80, 0)]
	var many := stops.size()
	for n in many:
		var t := hour * (many - 0.3) - n
		if t > -0.12 and t < 1.12:
			var up := (t + 0.12) / 1.24 if many > 1 else lerpf(0.22, 0.86, hour)
			rooms[stops[n][0]].moons[stops[n][1]] = Vector4(lerpf(178, 268, up), lerpf(700, 60, up), 74, 1)

# --- Words.

func _box(i: int) -> Rect2:
	var r: Rect2 = rects[i]
	var side := 0.345 * r.size.y
	var far := 0.04 * r.size.y
	var from: float = far if rooms.has(i) and rooms[i].flip < 0 else side
	return Rect2(r.position + Vector2(from, 0.035 * r.size.y), Vector2(r.size.x - side - (side if r.size.x > 2.8 * r.size.y else far), 0.465 * r.size.y))

func _size(i: int) -> int:
	return int(rects[i].size.y * 0.138)

## Where there are words now.
func _written(i: int) -> Rect2:
	var all := Rect2()
	for line in stage.lanes[i].shown:
		var lay := text.lay_out(line, stage.lanes[i], _box(i), _size(i))
		var top := text.top_of(line, stage.lanes[i], _box(i), lay, _size(i))
		var here := Rect2(top.x - lay.width / 2, top.y, lay.width, lay.height)
		all = all.merge(here) if all.has_area() else here
	return all

func target(i: int) -> Vector2:
	return rects[i].position + rooms[i].screen(rooms[i].feet() + Vector2(0, -200))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = CREAM if pair.is_empty() else pair[0].lightened(0.3), lit = SUNG[i] if pair.is_empty() else pair[1],
			rim = NIGHT, edge = 0.25, halo = Color(NIGHT, 0.32), halo_edge = 0.42, pop = 0.045, lift = 0.05}
	text.read(canvas, lane, stage, _box(i), _size(i), look, alpha)

# --- The title: the house from outside. Then we go in through the window.

func _begun() -> bool:
	return stage.lanes.any(func(lane): return lane.lines and lane.lines[0].from < stage.bar)

## 0 outside, 1 when we are in.
func _in() -> float:
	return smoothstep(0, 1, 1 - away)

## From the picture of the house to the screen.
func _camera() -> Transform2D:
	var near := _in()
	var full: Vector2 = stage.size
	var small := full.y / 1080
	var large := full.x / PANES.size.x
	var scale := small * pow(large / small, near)
	var from := full / 2 + (PANES.get_center() - Vector2(960, 540)) * small
	return Transform2D(0, Vector2.ONE * scale, 0, from.lerp(full / 2, near) - PANES.get_center() * scale)

## The rooms, as small as the window they are seen in.
func _to_window() -> Transform2D:
	if away <= 0:
		return Transform2D.IDENTITY
	var there := _camera() * PANES
	return Transform2D(0, there.size / stage.size, 0, there.position)

func _sky(canvas: Control) -> void:
	if away <= 0:
		return
	var u: float = stage.size.y / 1080
	canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0.105, 0.135, 0.36))
	for k in STARS.size():
		_cut(canvas, "star", STARS[k] * u, u * (0.36 + 0.34 * fposmod(k * 0.71, 1.0)) * (1 + 0.12 * sin(stage.clock * 2 + k)), k * 1.3)
	for ring in [[250, Color(0.145, 0.18, 0.43)], [190, Color(0.19, 0.235, 0.51)]]:
		canvas.draw_circle(MOON * u, ring[0] * u, ring[1])
	_cut(canvas, "moon", MOON * u, 1.2 * u, 0.0)

func _cut(canvas: Control, name_: String, at: Vector2, large: float, turn: float) -> void:
	var cut: Array = cuts[0][name_]
	canvas.draw_set_transform(at, turn, Vector2.ONE * large)
	canvas.draw_texture_rect_region(sheets[0], Rect2(-cut[4], -cut[5], cut[2], cut[3]), Rect2(cut[0], cut[1], cut[2], cut[3]))
	canvas.draw_set_transform(Vector2.ZERO)

func _house(canvas: Control) -> void:
	if away <= 0:
		return
	var show := smoothstep(0.0, 0.25, away)
	canvas.draw_set_transform_matrix(_camera())
	canvas.draw_texture_rect(outside, Rect2(0, 0, 1920, 1080), false, Color(1, 1, 1, show))
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## Broken into the rows that let the letters be largest.
func _title(canvas: Control, show: float) -> void:
	var u: float = stage.size.y / 1080
	var room := Vector2(900, 470) * u
	var best := []
	var size := 0.0
	var parts: PackedStringArray = stage.song.title.split(" ", false)
	for cuts_ in 1 << mini(7, maxi(0, parts.size() - 1)):
		var rows := [""]
		for n in parts.size():
			rows[-1] += (" " if rows[-1] else "") + parts[n]
			if cuts_ >> n & 1 and n < parts.size() - 1:
				rows.append("")
		var wide: float = rows.reduce(func(most, row): return maxf(most, text.width(row, 100) / 100), 0.01)
		var px := minf(minf(room.x / wide, room.y / rows.size() / 1.05), 210 * u)
		if px > size * 1.05:
			size = px
			best = rows
	var mid := Vector2(520, 660).lerp(Vector2(960, 520), _in()) * u
	for n in best.size():
		var at := mid + Vector2(0, (n - (best.size() - 1) / 2.0) * size * 1.02)
		text.say(canvas, best[n], at, int(size), Color(1, 0.84, 0.16, show), Color(NIGHT, show), int(size * 0.20), Vector2.ONE, -0.03)
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, best.size() * size * 0.51 + 56 * u), int(58 * u), Color(CREAM, show), Color(NIGHT, show), int(13 * u), Vector2.ONE, -0.03)

# --- Above the rooms.

## A star goes to whoever is next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, _from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var side := (b - a).orthogonal() * 0.14
	var go := t * t * (3 - 2 * t)
	if after > 0:
		for k in 5:
			_cut(canvas, "star", b + Vector2.from_angle(k * TAU / 5 + 0.3) * u * 90 * sqrt(after), u * 0.7 * (1 - after), k + 3 * after)
		return
	for k in range(6, -1, -1):
		var v := maxf(0, go - k * 0.035)
		canvas.draw_circle(a.lerp(b, v) + side * sin(PI * v), u * (15 - 2 * k), Color(to, 0.5 - 0.07 * k))
	_cut(canvas, "star", a.lerp(b, go) + side * sin(PI * go), u * 1.15, 7 * t)

func _over(canvas: Control) -> void:
	for i in rects:
		_beams(canvas, rects[i], stage.lanes[i])
		var lane = stage.lanes[i]
		var room: Control = rooms[i]
		if lane.count > 0:
			var hit := exp(-lane.into * 8)
			var at: Vector2 = rects[i].position + room.screen(room.clock_at())
			text.say(canvas, str(lane.count), at, int(92 * room.unit), Color(0.10, 0.07, 0.12), Color.TRANSPARENT, 0, Vector2.ONE * (1 + 0.25 * hit))
	if title_card() > 0:
		_title(canvas, title_card())

## Where the house is cut open one sees its beams, in the color of the room.
func _beams(canvas: Control, r: Rect2, lane: Lane) -> void:
	var w: float = 6 * stage.size.y / 1080
	var show := 1 - smoothstep(0.0, 0.2, away)
	canvas.draw_rect(r.grow(-w / 2), Color(NIGHT.lerp(lane.color, 0.10), show), false, w)
	canvas.draw_rect(r.grow(-w * 1.2), Color(lane.color.darkened(0.45 - 0.35 * lane.heat), show), false, w * 0.4)
