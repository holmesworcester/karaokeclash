extends Object
## The pieces of painted paper, and how one of them is glued down.

static var _sheets: Array[ImageTexture] = []
static var _book := {}
static var _pictures := {}

static func picture(name_: String) -> ImageTexture:
	if not _pictures.has(name_):
		var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/caterpillar/%s.webp" % name_))
		image.generate_mipmaps()
		_pictures[name_] = ImageTexture.create_from_image(image)
	return _pictures[name_]

static func open() -> void:
	if _book:
		return
	_sheets = [picture("cast"), picture("large")]
	var book: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://themes/caterpillar/pieces.json"))
	for name_ in book:
		var it: Array = book[name_]
		var scale: float = it[7]
		_book[name_] = [_sheets[int(it[0])], Rect2(it[1], it[2], it[3], it[4]), Rect2(-it[5] / scale, -it[6] / scale, it[3] / scale, it[4] / scale)]

## `at` takes the points of the piece, counted from its pin, to the canvas.
static func put(canvas: CanvasItem, name_: String, at: Transform2D, tint := Color.WHITE) -> void:
	var it: Array = _book[name_]
	canvas.draw_set_transform_matrix(at)
	canvas.draw_texture_rect_region(it[0], it[2], it[1], tint)

static func spot(at: Vector2, turn: float, scale: Vector2) -> Transform2D:
	return Transform2D(turn, scale, 0, at)

## Quick at first and a little too far, then back.
static func spring(t: float) -> float:
	return 1.0 - exp(-t * 7.0) * cos(t * 13.0) if t > 0 else 0.0

static func ease(t: float) -> float:
	t = clampf(t, 0, 1)
	return t * t * (3 - 2 * t)
