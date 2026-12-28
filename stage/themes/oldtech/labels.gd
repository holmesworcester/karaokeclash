extends SubViewport
## Everything that is printed on a machine: letters for the keys, name plates, scales. Painted once.

const SIZE := Vector2(1024, 1152)
const CELL := 64
const LETTERS := " QWERTYUIOPASDFGHJKLZXCVBNM1234567890+-=.,/*%?:;<>^[]"
const NAMES := ["PEMBLE 40", "LODESTAR 11", "PORTMANTEAU", "BRISK 16", "TUPPENCE 8", "PIPKIN", "SPOOLIE", "", "WARBLER 300", "CHIRRUP", "TICKERTON"]
const NOTES := ["POCKET COMPUTER", "FIELD COMPUTER", "SUITCASE COMPUTER", "HOME COMPUTER", "ELECTRONIC SLIDE RULE", "TABLE ARCADE", "DATA RECORDER", "", "TELEPHONE COUPLER", "RADIO PAGER", "PRINTING ADDER"]

signal printed(sheet: ImageTexture)

var theme: Node

static func letter(what: String) -> Rect2:
	var n := maxi(0, LETTERS.find(what))
	return Rect2(Vector2(n % 16, n / 16) * CELL / SIZE, Vector2.ONE * CELL / SIZE)

static func plate(n: int) -> Rect2:
	n -= int(n > 7)  # The one that counts has no plate.
	return Rect2(Vector2(n % 2 * 512, 256 + n / 2 * 128) / SIZE, Vector2(512, 128) / SIZE)

static func tape() -> Rect2:
	return Rect2(Vector2(0, 896) / SIZE, Vector2(384, 256) / SIZE)

static func holes() -> Rect2:
	return Rect2(Vector2(384, 896) / SIZE, Vector2(256, 256) / SIZE)

func _init(theme_: Node) -> void:
	theme = theme_
	size = Vector2i(SIZE)
	transparent_bg = true
	disable_3d = true
	render_target_update_mode = SubViewport.UPDATE_ONCE
	var canvas := Node2D.new()
	canvas.draw.connect(_print_all.bind(canvas))
	add_child(canvas)

func _ready() -> void:
	await RenderingServer.frame_post_draw
	var picture := get_texture().get_image()
	picture.generate_mipmaps()
	printed.emit(ImageTexture.create_from_image(picture))
	queue_free()

func _print_all(canvas: Node2D) -> void:
	var small: Font = theme.face("SairaSemiCondensed")
	var wide: Font = theme.face("Michroma")
	for n in range(1, LETTERS.length()):
		var at := Vector2(n % 16, n / 16) * CELL
		var w := small.get_string_size(LETTERS[n], HORIZONTAL_ALIGNMENT_LEFT, -1, 40).x
		canvas.draw_string(small, at + Vector2((CELL - w) / 2, 46), LETTERS[n], HORIZONTAL_ALIGNMENT_LEFT, -1, 40, Color.WHITE)
	for n in NAMES.size():
		var at := plate(n).position * SIZE
		canvas.draw_string(wide, at + Vector2(24, 66), NAMES[n], HORIZONTAL_ALIGNMENT_LEFT, 464, 46, Color.WHITE)
		canvas.draw_string(small, at + Vector2(26, 104), NOTES[n], HORIZONTAL_ALIGNMENT_LEFT, 464, 26, Color.WHITE)
	var at := tape().position * SIZE
	for k in 4:
		canvas.draw_rect(Rect2(at + Vector2(24, 44 + 26 * k), Vector2(336, 3)), Color.WHITE)
	canvas.draw_string(small, at + Vector2(28, 40), "A    SIDE ONE", HORIZONTAL_ALIGNMENT_LEFT, 330, 30, Color.WHITE)
	at = holes().position * SIZE
	for k in 81:
		canvas.draw_circle(at + Vector2(k % 9 + 0.5, k / 9 + 0.5) * 256 / 9, 7, Color.WHITE, true, -1, true)
