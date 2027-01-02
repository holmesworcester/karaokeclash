extends Node
## Renders a real preview of the slideshow theme using Lane.load_page() (same path as the live desk)
## with dark start -> Ken Burns fade-in -> crossfades and karaoke lyrics painted ahead of the photos.

const Slideshow := preload("res://themes/slideshow/theme.gd")
const Lane := preload("res://core/lane.gd")

class StubTakeover extends Node:
	func opened(_i: int) -> float: return 0.0

class StubLens extends Node:
	func bends(_i: int) -> bool: return false

class StubPointer extends Node:
	var on := false
	func follows(_lane, _line) -> bool: return false
	func show_at(_i: int, _p: Vector2) -> void: pass

class StubStage extends Node:
	var lanes: Array = []
	var cast: Array[int] = [0]
	var song := {id = "umbrella-preview", title = "Umbrella (Acapella)", artist = "Rihanna"}
	var bar := 0.0
	var rate := 0.367647 ## 88.235 BPM / 4 beats per bar
	var tempo := 0.367647
	var beat := 0.0
	var pulse := 0.0
	var thump := 0.0
	var music := PackedFloat32Array([0, 0, 0, 0])
	var clock := 0.0
	var song_at := 0.0
	var size := Vector2(1280, 720)
	var extra := true
	var callouts := false
	var witness = null
	var takeover := StubTakeover.new()
	var lens := StubLens.new()
	var pointer := StubPointer.new()

	func _init() -> void:
		var lane := Lane.new()
		lane.index = 0
		lane.name = "Blue"
		lane.color = Color.html("ff3a6c")
		lanes.append(lane)

var stage: StubStage
var theme: Node
var _frame := 0
const FPS := 24
const DURATION_SEC := 18.0

func _row(id_base: int, row_idx: int, from_bar: float, to_bar: float, show_at: float, show_until: float, words_text: Array) -> Array:
	var words := []
	var span := (to_bar - from_bar) / maxf(1.0, float(words_text.size()))
	for idx in words_text.size():
		words.append([
			str(words_text[idx]),
			from_bar + idx * span,
			from_bar + (idx + 0.90) * span,
			id_base + idx,
			[],
		])
	return [0, words, row_idx, show_at, show_until]

func _ready() -> void:
	stage = StubStage.new()
	stage.set_meta("slideshow_start_bar", 1.5)
	stage.set_meta("slideshow_test_photos", true)
	add_child(stage)

	stage.lanes[0].load_page({
		singers = ["Blue"],
		rows = 2,
		lines = [
			_row(100, 0, 0.8, 2.5, 0.0, 2.8, ["You", "had", "my", "heart"]),
			_row(200, 1, 2.5, 4.3, 0.8, 4.6, ["And", "we'll", "never", "be", "worlds", "apart"]),
			_row(300, 0, 4.3, 6.0, 2.8, 6.3, ["Maybe", "in", "magazines"]),
			_row(400, 1, 6.0, 7.8, 4.6, 8.2, ["But", "you'll", "still", "be", "my", "star"]),
		],
	})

	theme = Slideshow.new()
	theme.stage = stage
	add_child(theme)
	theme.arrange()
	theme.new_song()

func _process(_delta: float) -> void:
	var dt := 1.0 / float(FPS)
	stage.clock += dt
	stage.bar = stage.clock * stage.rate
	stage.beat = stage.bar * 4.0
	stage.lanes[0].follow(stage.bar, dt)
	theme.color_in()
	theme.tick(dt)
	theme.paint_page()

	var frame_dir := OS.get_environment("SLIDESHOW_FRAME_DIR")
	if not frame_dir.is_empty():
		var img := get_viewport().get_texture().get_image()
		if img != null:
			img.save_png(frame_dir.path_join("frame_%04d.png" % _frame))

	_frame += 1
	if _frame >= int(DURATION_SEC * FPS):
		get_tree().quit()
