extends RefCounted
## The player in one of its four skins. skins.py paints a skin and writes down what moves where, always as
## a window of the player and a place in it.

const WIDE := 276.0

static var _book: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://themes/realwinamp/skins.json")))

var desk
var skin: Dictionary
var sheet: ImageTexture
var at := {}             ## Each window's corner.
var glass := Rect2()     ## The visualizer's pane, behind its frame.
var bands := PackedFloat32Array()   ## Eleven sliders from 0 to 1. The first is the preamp.
var _frame := "view"
var _bar: ImageTexture
var _swing := [0.0, 0.0] ## The needles, which are never as quick as the sound.
var _gaze := Vector2.ZERO

func _init(desk_, name_: String, broad: bool) -> void:
	desk = desk_
	skin = _book[name_]
	sheet = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/realwinamp/skin-%s.png" % name_)))
	bands.resize(11)
	var x: float = desk.size.x - WIDE - 8
	var y := 6.0
	for key in ["main", "eq", "list" if broad else "view"]:
		if skin.parts.has(key):
			at[key] = Vector2(8.0 if broad else x, y)
			y += skin.parts[key][3]
	if broad:
		_frame = "wide"
		at.wide = Vector2(x, 6)
	glass = Rect2(at[_frame] + Vector2(skin.hole[0], skin.hole[1]), Vector2(skin.hole[2], skin.parts[_frame][3] + skin.hole[3]))
	if skin.has("bars"):   # One column of the spectrum at its full height.
		var tall: int = skin.bars[6]
		var image := Image.create(1, tall, false, Image.FORMAT_RGBA8)
		for k in tall:
			if skin.bars[7] == 0 or k % 3 < skin.bars[7]:
				image.set_pixel(0, tall - 1 - k, _heat(skin.bars.slice(8), k / float(tall)))
		_bar = ImageTexture.create_from_image(image)

func step(delta: float) -> void:
	var music: Array = desk.stage.music
	var loud := [0.62 * music[0] + 0.4 * music[1], desk.level]
	for k in 2:
		_swing[k] = lerpf(_swing[k], clampf(loud[k], 0, 1), 1.0 - exp(-delta * 11.0))
	var clock: float = desk.stage.clock
	var goal := Vector2(-11, 1) if desk.awake() else Vector2(9 * sin(clock * 0.6), 5 * sin(clock * 0.43))   # It watches the words.
	_gaze = _gaze.lerp(goal, 1.0 - exp(-delta * 9.0))

func put(c: CanvasItem, key: String, where: Vector2, x := 0.0, w := 0.0) -> void:
	var p: Array = skin.parts[key]
	w = w if w else p[2]
	c.draw_texture_rect_region(sheet, Rect2(where.round(), Vector2(w, p[3])), Rect2(p[0] + x, p[1], w, p[3]))

func _spot(it: Array) -> Vector2:
	return at[it[0]] + Vector2(it[1], it[2])

func still(c: CanvasItem) -> void:
	for key in ["main", "eq", "list"]:
		if at.has(key):
			put(c, key, at[key])
	c.draw_rect(glass, Color.BLACK)
	if at.has("list"):
		_rows(c)

func _rows(c: CanvasItem) -> void:
	var box := Rect2(at.list + Vector2(skin.rows[0], skin.rows[1]), Vector2(skin.rows[2], skin.rows[3]))
	var font: Font = desk.crisp("ListSans")
	var songs: Array = desk.songs()
	for k in mini(songs.size(), int(box.size.y / 14)):
		var foot := box.position + Vector2(3, 11 + k * 14)
		if k == 0:
			c.draw_rect(Rect2(box.position, Vector2(box.size.x, 14)), Color(skin.list[2]))
		var ink := Color(skin.list[0 if k else 1])
		var time: String = songs[k][1]
		var room: float = desk.wide(time, 10, font)
		desk.write(c, desk.short("%d. %s" % [k + 1, songs[k][0]], box.size.x - 14 - room, 10, font), foot, ink, 10, font)
		desk.write(c, time, Vector2(box.end.x - 3 - room, foot.y), ink, 10, font)

func live(c: CanvasItem) -> void:
	var stage: Node = desk.stage
	var ink := Color(skin.ink)
	_clock(c, stage, ink)
	_crawl(c, stage, ink)
	if skin.has("bars"):
		_spectrum(c)
	if skin.has("needles"):
		for k in 2:
			_needle(c, _spot(skin.needles[k]), skin.needles[k][3], _swing[k])
	if skin.has("sliders") and at.has(skin.sliders[0]):
		_sliders(c)
	var part := fposmod(stage.bar / 128.0, 1.0)   # The place in the song, over 128 bars and around again.
	if skin.has("seek"):
		put(c, "slide", _spot(skin.seek) + Vector2(part * (skin.seek[3] - 20), 0))
	if skin.has("dial"):
		var to := Vector2.from_angle(PI * (0.75 + 1.5 * part))
		c.draw_line(_spot(skin.dial) + to * 9, _spot(skin.dial) + to * skin.dial[3], Color(0.22, 0.14, 0.04), 2.5, true)
	if skin.has("eye"):
		_eye(c, stage)
	c.draw_circle(_spot(skin.lamp), skin.lamp[3], ink * (0.35 + 0.65 * exp(-fposmod(stage.beat, 1.0) * 3)), true, -1, true)

## The visualizer's frame goes over its picture, for not every frame has straight edges.
func front(c: CanvasItem) -> void:
	put(c, _frame, at[_frame])

## The color of a column at this height, from two or more that follow each other upwards.
static func _heat(stops: Array, u: float) -> Color:
	var at_ := u * (stops.size() - 1)
	var k := mini(int(at_), stops.size() - 2)
	return Color(stops[k]).lerp(Color(stops[k + 1]), at_ - k)

## The time that has gone, and before an entry the time that is left, with a minus sign.
func _clock(c: CanvasItem, stage: Node, ink: Color) -> void:
	var left: bool = stage.rate > 0 and desk.lane.state in [1, 2]
	var seconds := int(ceilf(desk.lane.to_go / stage.tempo) if left else maxf(0, stage.bar / stage.tempo))
	var wide: float = skin.parts.digits[2] / 11.0
	var shown := [10, seconds / 600 % 10, seconds / 60 % 10, seconds / 10 % 6, seconds % 10]
	for k in 5:
		if k or left:
			put(c, "digits", _spot(skin.clock[k]), shown[k] * wide, wide)
	if skin.has("colon"):
		for y in [skin.colon[2], skin.colon[3]]:
			c.draw_rect(Rect2(at.main + Vector2(skin.colon[1] - 1, y), Vector2(2, 2)), ink)

## The title goes round letter by letter.
func _crawl(c: CanvasItem, stage: Node, ink: Color) -> void:
	var name_: String = ("%s   ***   " % desk.song()).to_upper()
	var first := int(stage.clock / 0.22)
	var font: Font = desk.crisp(skin.crawl[4])
	for k in int(skin.crawl[3] / 8):
		font.draw_char(c.get_canvas_item(), _spot(skin.crawl) + Vector2(k * 8, 0), name_.unicode_at((first + k) % name_.length()), skin.crawl[5], ink)

func _spectrum(c: CanvasItem) -> void:
	var it: Array = skin.bars
	var tall: float = it[6]
	for k in int(it[3]):
		var n := roundi(k * 18.0 / (it[3] - 1))
		var foot := (_spot(it) + Vector2(k * (it[4] + it[5]), 0)).round()
		var up := ceilf(desk.spectrum[n] * tall)
		c.draw_texture_rect_region(_bar, Rect2(foot - Vector2(0, up), Vector2(it[4], up)), Rect2(0, tall - up, 1, up))
		c.draw_rect(Rect2(foot - Vector2(0, clampf(ceilf(desk.peaks[n] * tall) + 1, 1, tall)), Vector2(it[4], 1)), Color(skin.peak))

func _sliders(c: CanvasItem) -> void:
	var it: Array = skin.sliders
	for k in int(it[5]):
		var much := bands[k if it[5] > 10 else 1 + roundi(k * 9.0 / (it[5] - 1))]
		var spot := _spot(it) + Vector2(k * it[3] + (6 if k and it[5] > 10 else 0), roundf((1 - much) * it[4]))
		if skin.has("fill"):
			c.draw_rect(Rect2(spot + Vector2(8, 10), Vector2(skin.fill[1], maxf(0, at.eq.y + skin.fill[2] - spot.y - 10))), Color(skin.fill[0]))
		put(c, "cap", spot)

func _needle(c: CanvasItem, foot: Vector2, long: float, much: float) -> void:
	var to := Vector2.from_angle(deg_to_rad(-138 + 96 * much))
	var near := foot + to * (9.0 / absf(to.y))   # Its foot is below the pane.
	c.draw_line(near + Vector2(2, 1), foot + to * long + Vector2(2, 1), Color(0.3, 0.15, 0, 0.35), 1.6, true)
	c.draw_line(near, foot + to * long, Color(0.12, 0.05, 0.02), 1.4, true)

func _eye(c: CanvasItem, stage: Node) -> void:
	var mid := _spot(skin.eye)
	if fposmod(stage.clock + 1.7, 5.3) < 0.15:
		put(c, "lid", mid - Vector2(34, 34))
		return
	put(c, "iris", mid + _gaze - Vector2(18, 18))
	var slit := PackedVector2Array()
	for k in 24:   # The louder the singer, the wider.
		slit.append(mid + _gaze.round() + Vector2.from_angle(k * TAU / 24) * Vector2(2.4 + 9 * desk.level, 13.5))
	c.draw_colored_polygon(slit, Color.BLACK)
	c.draw_circle(mid + _gaze * 0.6 + Vector2(-7, -9), 3.4, Color(1, 1, 1, 0.9), true, -1, true)
