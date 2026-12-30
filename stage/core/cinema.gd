extends "res://core/theme.gd"
## A theme whose scenery is a real film. The words are printed into the picture, in the lettering that
## belongs there (print.gd), and they alone have the mic's color. A word is white once it is sung.
##
## `text`, `rows` and `print_` say how, in _init. _ready has to call `project`.

const Film := preload("res://core/film.gd")
const Print := preload("res://core/print.gd")
const Lines := preload("res://core/film_lines.gd")

var film := Film.new()
var text: Lines
var type: Print
var back: ShaderMaterial
var caps := false
var edge := 0.20         ## The dark rim around the letters, in em.
var size := 1.0          ## Of the type.
var lean := 0.0          ## How far it leans to the right.
var pop := 0.05          ## How far a word jumps as it is sung.
var place := Rect2(0.04, 0.42, 0.92, 0.54)  ## Of the words in their window.
var rows := 0            ## Lines on the plate that the words are set on. Finer with more than one window.
var print_ := {}         ## How the letters are shaded. See print.gd.
var dark := [0.0, 0.0, 0.0, 0.0]     ## How much the picture gives way to the words.
var _songs := 0

## `camera` is shader text with vec2 camera(vec2 at): which point of the film is at a point of the screen.
func project(camera: String, picture: String) -> void:
	handoffs = false
	own = 0.0
	back = backdrop("shader_type canvas_item;" + Film.PICTURE + camera + picture)
	type = Print.new(self, rows, print_, camera, _letters)
	page = sheet(WORDS, _pages)
	page.material = type.glass
	_ghost = sheet(LENS - 1, _torn)

func named() -> String:
	return get_script().resource_path.get_base_dir().get_file()

func new_song() -> void:
	_songs += 1
	film.play(named(), hash01("%s %d" % [stage.song.id, _songs]) if stage.governor.fixed else randf())

## Bring the film up to date. A character voice needs the GPU on time, so it gets half of a fast film's pictures.
func roll(delta: float) -> void:
	film.thrift = stage.governor.busy or stage.governor.level >= 2
	film.tick(stage.clock, delta, stage.governor.fixed)

func _exit_tree() -> void:
	film.close()

## Both the picture and the words in it have to know where the camera is.
func shoot(pairs: Array) -> void:
	back.set_shader_parameter("veil", title_card())
	type.ink.set_shader_parameter("em", most_of(rects.keys()[0]) * type.scale() if rects else 40.0)
	for look in [back, type.glass]:
		for pair in pairs + [["px", stage.size], ["words_at", Vector2(place.position.y, place.end.y)], ["shape", film.luma.get_size() if film.luma else Vector2(1920, 1080)]]:
			look.set_shader_parameter(pair[0], pair[1])
		film.dress(look)

func paint_page() -> void:
	super()
	type.rows = rows if rects.size() < 2 else roundi(rows * 1.6)   # Small windows have small letters.
	type.shape()

## Where the plate goes into the picture: only where there are letters.
func _pages(canvas: Control) -> void:
	if title_card() > 0:
		canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color.WHITE)
		return
	for i in rects:
		var box := _box(i).grow(stage.size.y * 0.05)
		canvas.draw_rect(box.intersection(Rect2(Vector2.ZERO, stage.size)), Color.WHITE)

func _letters(canvas: Control) -> void:
	for i in rects:
		paint_words(canvas, i, reading(i))
	var card := title_card()
	if card > 0:
		paint_title(canvas, card, type.scale())

func _torn(canvas: Control) -> void:
	var notebook = stage.witness
	stage.witness = null
	for i in rects:
		if stage.lens.bends(i) and reading(i) > 0:
			var spots: Dictionary = text.spots.duplicate()
			paint_words(canvas, i, 0.85 * reading(i))
			text.spots = spots
	stage.witness = notebook

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * place.position, rect.size * place.size)

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known / type.scale() if known != null else target(i)

func most_of(i: int) -> float:
	var rect: Rect2 = rects[i]
	return minf(rect.size.y * 0.17, rect.size.x * 0.070) * (0.90 if rects.size() == 1 else 1.0) * size

## The mic's color, and nearly white once it is sung, on a rim that is almost black. The words still to
## come are the ones that a singer has to find, so they are the ones that say whose they are. When
## several voices share a mic, the others are a lighter shade of the same color.
static func inks(lane, role: int) -> Array:
	var other: bool = role > 0 and lane.singers.size() > 1
	return [lane.color.lerp(Color.WHITE, 0.34 if other else 0.0), lane.color.lerp(Color.WHITE, 0.82)]

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var by: float = canvas.get_viewport_rect().size.y / stage.size.y
	var box := _box(i)
	text.read(canvas, lane, stage, Rect2(box.position * by, box.size * by), int(most_of(i) * by), worn.bind(lane), alpha, caps)

## How a line is painted, see Lyrics.paint.
func worn(line: Dictionary, lane) -> Dictionary:
	var ink := inks(lane, line.role)
	return {base = ink[0], lit = ink[1], rim = Color(0.02, 0.02, 0.05), edge = edge, pop = pop, lift = pop / 2, lean = lean}

## The song's name, over all four, in the same letters.
func paint_title(canvas: Control, card: float, by: float) -> void:
	var unit: float = stage.size.y / 1080 * by
	var room: Vector2 = stage.size * by
	var words: String = stage.song.title.to_upper() if caps else stage.song.title
	var px := int(150 * unit * size)
	while px > 12 and text.width(words, px) > room.x * 0.88:
		px = int(px * 0.92)
	var mid := room / 2
	var dark_ := Color(0.02, 0.02, 0.05, card)
	text.say(canvas, words, mid - Vector2(0, 30 * unit), px, Color(1, 1, 1, card), dark_, int(px * edge), Vector2.ONE, 0.0, lean)
	if stage.song.artist:
		var small := int(60 * unit * size)
		text.say(canvas, stage.song.artist.to_upper() if caps else stage.song.artist, mid + Vector2(0, px * 0.80), small, Color(1, 1, 1, card), dark_, int(small * edge), Vector2.ONE, 0.0, lean)
