extends RefCounted
## The breath of the whale: a handful of bubbles that wobble upwards, spread and are gone.

const PICTURE := """<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">
<defs><radialGradient id="a"><stop offset="0.55" stop-color="#fff" stop-opacity="0.10"/><stop offset="0.86" stop-color="#fff" stop-opacity="0.45"/><stop offset="0.95" stop-color="#fff" stop-opacity="0.95"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
<circle cx="48" cy="48" r="46" fill="url(#a)"/><ellipse cx="33" cy="30" rx="10" ry="6" transform="rotate(-40 33 30)" fill="#fff"/></svg>"""
const MANY := 8        ## In one breath,
const APART := 0.13    ## so many seconds from one to the next.
const LAST := 2.6      ## Seconds that each one is there.

static var _picture: ImageTexture

var _all: Array[Vector4] = []     ## Where each one is, how large, and how old.
var _left := 0
var _wait := 0.0
var _rng := RandomNumberGenerator.new()

func _init() -> void:
	_rng.seed = 5
	if not _picture:
		var it := Image.new()
		it.load_svg_from_string(PICTURE)
		it.generate_mipmaps()
		_picture = ImageTexture.create_from_image(it)

func blow() -> void:
	_left = MANY

## They leave from `mouth`, wherever that is by then. `unit` is the height of the screen.
func step(delta: float, mouth: Vector2, unit: float) -> void:
	_wait -= delta
	if _left > 0 and _wait <= 0:
		_left -= 1
		_wait = APART
		_all.append(Vector4(mouth.x + unit * _rng.randf_range(-0.015, 0.015), mouth.y, unit * _rng.randf_range(0.005, 0.016), 0))
	for n in _all.size():
		var it := _all[n]
		it.x += unit * 0.03 * cos(it.w * 6 + 540 * it.z / unit) * delta
		it.y -= (0.07 * unit + 6 * it.z) * delta   # Large ones are faster.
		it.w += delta
		_all[n] = it
	_all = _all.filter(func(it: Vector4) -> bool: return it.w < LAST)

func paint(canvas: CanvasItem) -> void:
	for it in _all:
		var solid := clampf(minf(it.w * 8, (LAST - it.w) * 2), 0, 1)
		canvas.draw_texture_rect(_picture, Rect2(it.x - it.z, it.y - it.z, 2 * it.z, 2 * it.z), false, Color(1, 1, 1, solid))
