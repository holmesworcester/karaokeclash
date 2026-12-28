extends Control
## One mic's computer: the desktop of about 2001 that all four share, a wallpaper, the karaoke window, and the player
## The player with a skin and a visualizer of its own. What never changes is drawn once.

const Lane := preload("res://core/lane.gd")
const Views := preload("res://themes/realwinamp/views.gd")
const Player := preload("res://themes/realwinamp/player.gd")
const Crash := preload("res://themes/realwinamp/crash.gd")
const BAR := 30.0        ## The bar at the bottom,
const HEAD := 46.0       ## a window's top with its name and its menus,
const EDGE := 5.0        ## and its border, in points of that screen.
const RIM := [["fffef6", "ece9dd", "ece9dd", "d2cebe", "8b8777"], ["fffef6", "ece9dd", "ece9dd", "cbc7b6", "8b8777"]]       ## Left, then right and below, inside out.
## The four homes. `wall` is a picture, `skin` one of the player's, `mood` how its owner likes the sliders.
const HOMES := [
	{wall = "realwinamp/nails", skin = "car", kind = "coil", mood = [6, 9, 8, 6, 4, 3, 4, 6, 8, 9, 9],
		icons = [["machine", "My Computer"], ["folder", "homework (songs)"], ["bug", "Winamp"], ["page", "lyrics_FINAL2"], ["basket", "Bad ideas"]], other = ["page16", "poem.txt"],
		songs = [["Nine Inch Nails - Head Like a Hole", "4:59"], ["Ministry - N.W.O.", "5:31"], ["Rammstein - Du Hast", "3:54"], ["KMFDM - Megalomaniac", "6:07"], ["Marilyn Manson - Rock Is Dead", "3:11"],
			["Nine Inch Nails - Terrible Lie", "4:38"], ["Rob Zombie - Dragula", "3:42"], ["Stabbing Westward - Shame", "4:54"], ["Orgy - Stitches", "3:13"], ["Filter - Hey Man Nice Shot", "5:14"], ["track 07 (my band)", "9:58"]]},
	{wall = "realwinamp/beach", skin = "deck", kind = "melt", mood = [5, 5, 6, 7, 6, 5, 5, 6, 7, 7, 6],
		icons = [["machine", "My Computer"], ["folder", "Newport pics"], ["disc", "mix 4 the car"], ["page", "away message"], ["basket", "Bad ideas"]], other = ["globe16", "The O.C. fan page"],
		songs = [["Phantom Planet - California", "3:13"], ["Death Cab for Cutie - A Lack of Color", "3:35"], ["Imogen Heap - Hide and Seek", "4:16"], ["The Killers - Smile Like You Mean It", "3:54"], ["Jem - Just a Ride", "3:20"],
			["Rooney - I'm Shakin'", "2:52"], ["Spoon - The Way We Get By", "2:40"], ["Alexi Murdoch - Orange Sky", "6:18"], ["Modest Mouse - The View", "4:14"], ["Doves - Caught by the River", "5:58"], ["Joseph Arthur - Honey and the Moon", "4:45"]]},
	{wall = "realwinamp/visitors", skin = "pod", kind = "plain", mood = [6, 8, 7, 6, 5, 6, 7, 5, 6, 8, 7],
		icons = [["machine", "My Computer"], ["page", "the truth"], ["folder", "NOT aliens"], ["disc", "hidden track"], ["basket", "Bad ideas"]], other = ["globe16", "they are here.html"],
		songs = [["Daft Punk - Around the World", "7:09"], ["Jamiroquai - Cosmic Girl", "4:03"], ["Deltron 3030 - 3030", "7:29"], ["Babylon Zoo - Spaceman", "5:41"], ["The Orb - Little Fluffy Clouds", "4:27"],
			["Man or Astro-man? - Destination Venus", "2:14"], ["Radiohead - Subterranean Homesick Alien", "4:27"], ["Aphex Twin - Windowlicker", "6:07"], ["dial-up tone (extended)", "3:33"], ["unknown signal", "0:72"], ["Track 02 (1)", "4:44"]]},
	{wall = "realwinamp/dolphin", skin = "steel", kind = "bloom", mood = [7, 7, 6, 6, 5, 4, 5, 6, 7, 8, 8],
		icons = [["machine", "My Computer"], ["folder", "ringtones"], ["bug", "Winamp"], ["disc", "burn me"], ["basket", "Bad ideas"]], other = ["page16", "homework.doc"],
		songs = [["Darude - Sandstorm", "3:45"], ["ATB - 9 PM (Till I Come)", "3:16"], ["Eiffel 65 - Move Your Body", "4:28"], ["Robert Miles - Children", "4:04"], ["Alice Deejay - Better Off Alone", "3:36"],
			["Vengaboys - Boom, Boom, Boom, Boom!!", "3:23"], ["Zombie Nation - Kernkraft 400", "3:26"], ["Aqua - Barbie Girl", "3:17"], ["DJ Six Legs - Intro", "0:05"], ["wedding set (do not play)", "58:20"], ["Haddaway - What Is Love", "4:29"]]}]

static var _fonts := {}
static var _sheet: ImageTexture = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/realwinamp/parts.png")))
static var _parts: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(ProjectSettings.globalize_path("res://themes/realwinamp/parts.json")))

var stage: Node
var lane: Lane
var tone: Color
var home: Dictionary
var dot := 3.0                  ## Points of this desk to one of the disc.
var field := Rect2()            ## Where the disc's picture goes. Its corner is on the disc's points too.
var spectrum := PackedFloat32Array()
var peaks := PackedFloat32Array()
var level := 0.0                ## The voice, eased as a meter eases it.

var _wall: ImageTexture
var _still := SubViewport.new()
var _over := Control.new()
var _crash: Crash
var _player: Player
var _view: Views
var _hits := []                 ## [where, age, grade] of the last few, for the visualizer.
var _kick := 0.0
var _tune := 0.5                ## How high the voice is, eased. It moves a hill along the equalizer.
var _card := 0.0
var _stars := {at = -9.0, many = 0}
var _hand := Vector2.ZERO
var _was := Lane.REST

## Type as it was: every point is on or off.
static func crisp(name_: String, soft := false) -> FontFile:
	if not _fonts.has(name_):
		var font := FontFile.new()
		font.load_dynamic_font(ProjectSettings.globalize_path("res://themes/realwinamp/Tahoma.ttf" if name_ == "Tahoma" else "res://fonts/%s.ttf" % name_))
		font.antialiasing = TextServer.FONT_ANTIALIASING_GRAY if soft else TextServer.FONT_ANTIALIASING_NONE
		font.hinting = TextServer.HINTING_NORMAL
		font.disable_embedded_bitmaps = false
		font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
		_fonts[name_] = font
	return _fonts[name_]

func _init(stage_: Node, i: int, place: Rect2, dot_: float) -> void:
	stage = stage_
	lane = stage.lanes[i]
	tone = lane.color
	home = HOMES[i]
	dot = dot_
	position = place.position
	size = place.size
	clip_contents = true
	spectrum.resize(19)
	peaks.resize(19)
	var broad := size.x > size.y * 2.4   # Room for players on both sides.
	var left := ceilf((Player.WIDE + 26 if broad else 15.0) / dot) * dot
	var up := ceilf((5 + HEAD) / dot) * dot
	var tile := Vector2(6, 12) * dot
	var most := Vector2(size.x - Player.WIDE - 14 - left, size.y - BAR - up - EDGE - 54 * size.y / 540)
	field = Rect2(Vector2(left, up), (most / tile).floor() * tile)
	_player = Player.new(self, home.skin, broad)
	_crash = Crash.new(size, tone)
	_hand = Vector2(field.end.x, size.y - 40)

func _ready() -> void:
	_wall = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/%s.webp" % home.wall)))
	_still.size = Vector2i(size)
	_still.disable_3d = true
	_still.render_target_update_mode = SubViewport.UPDATE_ONCE
	_still.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(_still)
	var sheet := Control.new()
	sheet.size = size
	sheet.draw.connect(_draw_still.bind(sheet))
	_still.add_child(sheet)
	_view = Views.new(home.kind, _player.glass, tone)
	add_child(_view)
	_over.size = size
	_over.draw.connect(_draw_over)
	add_child(_over)
	add_child(_crash)

func awake() -> bool:
	return lane.state != Lane.REST

func song() -> String:
	return "%s%s" % [stage.song.artist + " - " if stage.song.artist else "", stage.song.title if stage.song.title else "Track 01"]

func songs() -> Array:
	return [[song(), "3:41"]] + home.songs

func landed(mark: Dictionary) -> void:
	_kick = minf(1.0, _kick + 0.35 + 0.15 * mark.grade)
	_hits.push_front([Vector2(_spot(mark.id) * 2 - 1, _spot(mark.id + 7) * 0.6 - 0.3), 0.0, float(1 + mark.grade)])
	_hits.resize(mini(_hits.size(), 6))
	if mark.kind == 3:
		_stars = {at = stage.clock, many = 2 + mark.grade}

static func _spot(n: int) -> float:
	return fposmod(sin(n % 9973 * 12.9898) * 43758.5453, 1.0)

func halted() -> bool:
	return _crash.visible

func step(delta: float, card: float, rest: Array) -> void:
	_card = card
	_crash.step(rest, stage, stage.bar + lane.to_go)
	_kick *= exp(-delta * 4.0)
	for it in _hits:
		it[1] += delta
	var voice := clampf(lane.voice.get("voice", 0.0), 0, 1)
	level = maxf(voice, level - delta * 1.8)
	_tune = lerpf(_tune, 0.5 + 0.38 * sin(stage.bar * 5.1) * cos(stage.bar * 2.3), 1.0 - exp(-delta * 5.0))
	for k in spectrum.size():
		var u := k / float(spectrum.size() - 1)
		var band := u * 3.0
		var low := mini(int(band), 2)
		var loud: float = lerpf(stage.music[low], stage.music[low + 1], band - low)
		var flutter := 0.55 + 0.45 * sin(stage.clock * (7.0 + k * 1.37) + k * 2.1) * sin(stage.clock * 3.1 + k * k)
		var sung := voice * exp(-pow((u - 0.35 - 0.2 * sin(k + stage.clock * 5)) * 4, 2))
		var want := clampf(loud * flutter * (0.75 + 0.5 * stage.pulse * (1 - u)) + 0.8 * sung, 0, 1)
		spectrum[k] = want if want > spectrum[k] else maxf(want, spectrum[k] - delta * 2.6)
		peaks[k] = maxf(spectrum[k], peaks[k] - delta * 0.55)
	# The sliders keep to the owner's taste until somebody sings, and then a hill goes along them.
	var ease_ := 1.0 - exp(-delta * 9.0)
	for k in 11:
		var hill := 0.55 * level * exp(-pow((k - 1) / 9.0 - _tune, 2) * 22) - 0.16 * level if k else 0.12 * level
		_player.bands[k] = lerpf(_player.bands[k], clampf(home.mood[k] / 12.0 + hill, 0, 1), ease_)
	var hits := PackedVector4Array()
	for k in 6:
		hits.append(Vector4(_hits[k][0].x, _hits[k][0].y, _hits[k][1], _hits[k][2]) if k < _hits.size() else Vector4(0, 0, 99, 0))
	_view.step(delta, stage, level, _kick, hits)
	_player.step(delta)
	_point(delta)
	queue_redraw()
	_over.queue_redraw()

## The pointer rests below the karaoke window, and goes to the karaoke window's title bar when it is this mic's turn.
func _point(delta: float) -> void:
	var goal := Vector2(field.end.x - 14, field.end.y + 28) + Vector2(sin(stage.clock * 0.5) * 8, cos(stage.clock * 0.37) * 9)
	if awake() and lane.state != Lane.SING:
		goal = Vector2(field.end.x - 110, field.position.y - 29)
	var side := field.end.x + 36
	if absf(_hand.y - goal.y) > 40:   # Up and down it goes beside the window, never over the words.
		goal = Vector2(side, goal.y if absf(_hand.x - side) < 14 else _hand.y)
	_hand = _hand.lerp(goal, 1.0 - exp(-delta * 13.0))

# ---- Drawing with the desktop's parts.

func put(c: CanvasItem, name_: String, at: Vector2) -> void:
	var p: Array = _parts[name_]
	c.draw_texture_rect_region(_sheet, Rect2(at.round(), Vector2(p[2], p[3])), Rect2(p[0], p[1], p[2], p[3]))

static func pointer(c: CanvasItem, alpha: float) -> void:
	var p: Array = _parts.arrow
	c.draw_texture_rect_region(_sheet, Rect2(0, 0, p[2], p[3]), Rect2(p[0], p[1], p[2], p[3]), Color(1, 1, 1, alpha))

## A part whose middle is as long as it has to be.
func slice(c: CanvasItem, name_: String, at: Vector2, long: float, left: float, right: float) -> void:
	var p: Array = _parts[name_]
	for it in [[0.0, 0.0, left, left], [left, left, p[2] - left - right, long - left - right], [p[2] - right, long - right, right, right]]:
		if it[3] > 0:
			c.draw_texture_rect_region(_sheet, Rect2(at.x + it[1], at.y, it[3], p[3]), Rect2(p[0] + it[0], p[1], it[2], p[3]))

## In its small bitmaps Tahoma's letters are not as wide as its outlines say.
const NARROW := {" ": 3, ",": 4, ".": 4, "V": 6, "f": 4, "i": 2, "l": 2, "m": 8, "v": 6, "x": 6, "y": 6}

static func _step(letter: String, font: Font, px: int) -> float:
	return NARROW.get(letter, roundf(font.get_char_size(letter.unicode_at(0), px).x))

func write(c: CanvasItem, text: String, at: Vector2, tint: Color, px := 11, font: Font = crisp("Tahoma")) -> void:
	if font != crisp("Tahoma"):
		return font.draw_string(c.get_canvas_item(), at, text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, tint)
	for letter in text:
		font.draw_char(c.get_canvas_item(), at, letter.unicode_at(0), px, tint)
		at.x += _step(letter, font, px)

func wide(text: String, px := 11, font: Font = crisp("Tahoma")) -> float:
	if font != crisp("Tahoma"):
		return font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x
	var sum := 0.0
	for letter in text:
		sum += _step(letter, font, px)
	return sum

func short(text: String, room: float, px := 11, font: Font = crisp("Tahoma")) -> String:
	while text.length() > 4 and wide(text, px, font) > room:
		text = text.trim_suffix("...").left(-1).strip_edges(false) + "..."
	return text

# ---- What stands still.

func _draw_still(c: Control) -> void:
	var by := maxf(size.x / _wall.get_width(), size.y / _wall.get_height())
	var part := size / by
	c.draw_texture_rect_region(_wall, Rect2(Vector2.ZERO, size), Rect2(Vector2(_wall.get_size()) - part, part))
	for k in home.icons.size():
		_icon(c, Vector2(field.position.x + 34 + k * 104, field.end.y + EDGE + 4), home.icons[k][0], home.icons[k][1])
	_player.still(c)
	var y := size.y - BAR
	slice(c, "bar", Vector2(0, y), size.x, 1, 1)
	put(c, "menu", Vector2(0, y))
	_task(c, 1, "idle")
	_task(c, 2, "idle")
	slice(c, "tray", Vector2(size.x - 108, y), 108, 6, 1)
	put(c, "bug16", Vector2(size.x - 97, y + 7))
	put(c, "speaker16", Vector2(size.x - 77, y + 7))
	write(c, "11:59 PM", Vector2(size.x - 55, y + 20), Color.WHITE)

func _icon(c: CanvasItem, at: Vector2, kind: String, label: String) -> void:
	put(c, kind, at + Vector2(-16, 0))
	var foot := (at + Vector2(-wide(label) / 2, 45)).round()
	for off in [[1, 1, 0.55], [2, 1, 0.3], [1, 2, 0.35], [2, 2, 0.25], [0, 1, 0.25], [-1, 1, 0.12], [1, 0, 0.25], [0, 2, 0.18]]:
		write(c, label, foot + Vector2(off[0], off[1]), Color(0, 0, 0, off[2]))
	write(c, label, foot, Color.WHITE)

## A program's button in the bar.
func _task(c: CanvasItem, k: int, kind: String) -> void:
	var at := Vector2(98 + k * 158, size.y - BAR)
	slice(c, "task_" + kind, at, 156, 8, 8)
	var it: Array = [["singer16", _name()], ["bug16", "%s - Winamp" % song()], home.other][k]
	var push := Vector2(1, 1) if kind == "down" else Vector2.ZERO
	put(c, it[0], at + Vector2(8, 7) + push)
	write(c, short(it[1], 122), at + Vector2(28, 19) + push, Color("1c2230"))

func _name() -> String:
	return "%s.cdg - Karaoke" % song()

# ---- What moves.

func _draw() -> void:
	if halted():
		return
	draw_texture_rect(_still.get_texture(), Rect2(Vector2.ZERO, size), false)
	_window()
	_player.live(self)
	# Its button in the bar asks for attention, until somebody sings.
	var asks: bool = lane.state in [Lane.READY, Lane.COUNT] and fposmod(stage.beat, 1.0) < 0.5 and stage.rate > 0
	_task(self, 0, "flash" if asks else "down" if awake() else "idle")

func _window() -> void:
	var box := field.grow_individual(EDGE, HEAD, EDGE, EDGE)
	var on := awake()
	for k in int(EDGE):
		draw_rect(Rect2(box.position.x + k, field.position.y, 1, field.size.y + EDGE - k), Color(RIM[0][k]))
		draw_rect(Rect2(field.end.x + k, field.position.y, 1, field.size.y + k + 1), Color(RIM[1][k]))
		draw_rect(Rect2(box.position.x + EDGE - 1 - k, field.end.y + k, field.size.x + 2 + k * 2, 1), Color(RIM[1][k]))
	slice(self, "head_on" if on else "head_off", box.position, box.size.x, 14, 72)
	put(self, "singer16", box.position + Vector2(9, 7))
	var bold := crisp("TitleBarBold", true)
	var name_ := short(_name(), box.size.x - 120, 14, bold)
	write(self, name_, box.position + Vector2(31, 21), Color(0, 0.05, 0.25, 0.7 if on else 0.3), 14, bold)
	write(self, name_, box.position + Vector2(30, 20), Color.WHITE if on else Color("e4e8f0"), 14, bold)
	var x := box.position.x + 12
	for word in ["Disc", "Key", "Tempo", "View", "Help"]:
		write(self, word, Vector2(x, box.position.y + 40), Color("2a2c34"))
		x += wide(word) + 15
	# The disc's picture: one flat color, and its plain border in another. For a title it is loud.
	var loud := _card > 0.5
	draw_rect(field, _sixteen(Color.from_hsv(tone.h, 0.96, 0.44)))
	draw_rect(field.grow(-6 * dot), _sixteen(tone.lerp(Color.WHITE, 0.10) if loud else Color.from_hsv(tone.h, 0.96, 0.29)))

## A disc knows sixteen steps of each color.
static func _sixteen(c: Color) -> Color:
	return Color(roundf(c.r * 15) / 15, roundf(c.g * 15) / 15, roundf(c.b * 15) / 15)

func _draw_over() -> void:
	_player.front(_over)
	_balloon()
	put(_over, "arrow", _hand)

## A good line: a note from the karaoke window, with stars on it and no words. Below it there is neither a picture nor an icon.
func _balloon() -> void:
	var age: float = stage.clock - _stars.at
	if age > 1.8:
		return
	var long: float = 30 + 21 * _stars.many
	var tip := Vector2(field.end.x - 60, field.end.y + EDGE - 2)
	var box := Rect2(tip.x + 22 - long, tip.y + 13, long, 36)
	for grow in [1, 0]:
		var ink := Color("4a4c56") if grow else Color("f4f6fb")
		for cut in [[0, 5], [1, 3], [2, 2], [3, 1], [5, 0]]:   # Round corners, point by point.
			_over.draw_rect(box.grow_individual(grow - cut[0], grow - cut[1], grow - cut[0], grow - cut[1]), ink)
		for k in 13:
			_over.draw_rect(Rect2(tip.x - grow, box.position.y - k, 13 - k + grow * 2, 1), ink)
	for k in 3:
		_over.draw_rect(Rect2(box.end.x - 14 + k * 2, box.position.y + 7 + k * 2, 2, 2), Color("7a7a66"))
		_over.draw_rect(Rect2(box.end.x - 10 - k * 2, box.position.y + 7 + k * 2, 2, 2), Color("7a7a66"))
	for k in int(_stars.many):
		var late := age - 0.05 - k * 0.09
		if late < 0:
			break
		var at := box.position + Vector2(18 + k * 21, 20)
		var star := PackedVector2Array()
		for n in 10:
			star.append(at + Vector2.from_angle(-PI / 2 + n * PI / 5) * ((10.0 if n % 2 == 0 else 4.2) + 4 * exp(-late * 9)))
		_over.draw_colored_polygon(star, tone)
		star.append(star[0])
		_over.draw_polyline(star, Color(0.2, 0.2, 0.2), 1)
