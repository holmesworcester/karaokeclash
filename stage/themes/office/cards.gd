extends Node2D
## A finished line deals cards: they leap out of the window, bounce along the foot of its pane and leave a copy of
## themselves at every step, as they did at the end of a game that one had won at work. No card lies on anybody's lyrics.

const STEP := 1.0 / 28.0
const LIFE := 1.3
const FADE := 0.6        ## Seconds until a copy goes again.

var stage: Node
var frames := {}         ## Mic -> its window.
var _cards := []         ## {spots, at, face}
var _faces := {}
var _dealt := 0

func _init(stage_: Node) -> void:
	stage = stage_

func deal(box: Rect2, frame: Node2D, many: int) -> void:
	var face := _face(frame.pen, frame.small)
	var size := face.get_size()
	for n in many:
		_dealt += 1
		var side := 1.0 if _dealt % 2 else -1.0   # To the right, then to the left.
		var spot := Vector2(box.get_center().x - size.x / 2 + side * box.size.x * 0.08, box.position.y + 2)
		var fast := Vector2(side * box.size.x * 0.50, -20.0)
		var spots := PackedVector2Array()
		for k in int(LIFE / STEP):
			spot += fast * STEP
			fast.y += box.size.y * 8.0 * STEP
			if spot.y > box.end.y - size.y:
				spot.y = box.end.y - size.y
				fast.y *= -0.66
			if spot.x < box.position.x or spot.x > box.end.x - size.x:   # It stays with its singer.
				spot.x = clampf(spot.x, box.position.x, box.end.x - size.x)
				fast.x *= -1
			spots.append(spot.round())
		_cards.append({spots = spots, at = stage.clock + n * 0.12, face = face})

func step() -> void:
	_cards = _cards.filter(func(it): return stage.clock - it.at < LIFE + FADE)
	queue_redraw()

func _draw() -> void:
	var words: Array[Rect2] = []
	for i in frames:
		words.append_array(frames[i].taken())
	for it in _cards:
		var age: float = stage.clock - it.at
		for k in range(maxi(0, int((age - FADE) / STEP)), mini(it.spots.size(), int(age / STEP))):
			var here := Rect2(it.spots[k], it.face.get_size())
			if not words.any(func(box): return box.intersects(here)):
				draw_texture(it.face, it.spots[k])

## A card of the singer's own suit.
func _face(pen: RefCounted, small: bool) -> ImageTexture:
	if not _faces.has([pen, small]):
		var size := Vector2i(26, 34) if small else Vector2i(38, 50)
		var image := Image.create(size.x, size.y, false, Image.FORMAT_RGBA8)
		image.fill_rect(Rect2i(1, 0, size.x - 2, size.y), Color.BLACK)
		image.fill_rect(Rect2i(0, 1, size.x, size.y - 2), Color.BLACK)
		image.fill_rect(Rect2i(1, 1, size.x - 2, size.y - 2), pen.white)
		var pip: Image = pen.picture("mic")
		image.blend_rect(pip, Rect2i(0, 0, 16, 16), (size - Vector2i(16, 16)) / 2)
		for corner in [Vector2i(3, 3), size - Vector2i(8, 8)]:   # A diamond in two corners.
			for y in 5:
				var half := 2 - absi(y - 2)
				image.fill_rect(Rect2i(corner + Vector2i(2 - half, y), Vector2i(2 * half + 1, 1)), pen.tone.darkened(0.1))
		_faces[[pen, small]] = ImageTexture.create_from_image(image)
	return _faces[[pen, small]]
