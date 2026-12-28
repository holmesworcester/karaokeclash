extends RefCounted
## The few flat colors of one mic's page, type without soft edges, and the clip art.

const PAINT := """shader_type canvas_item;
varying vec4 own;
void vertex() { own = COLOR; }
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	if (own.a < 1.5) {
		COLOR = own * c;
	} else {   // Clip art. Its magenta stands for the mic's color.
		if (c.r == c.b && c.r > c.g + .05) c.rgb = mix(own.rgb * c.r, vec3(1.), c.g);
		COLOR = c;
	}
}
"""
const PLAIN := "LiberationSans"
const BOLD := "LiberationSansBold"
const ITALIC := "LiberationSansItalic"
const LOGO := "PollerOne"

static var _faces := {}
static var _art := {}
static var _paint: ShaderMaterial

var own: Color     ## As the desk gave it.
var bar: Color     ## Wherever the site was teal: dark enough for white type.
var dim: Color     ## The bar of a line that has to wait.
var deep: Color    ## Type on a selection.
var pale: Color    ## The selection.
var page: Color
var box: Color
var link: Color
var light: Color   ## The browser's own greys, which take on a little of the color.
var face_: Color
var mid: Color
var dark: Color

func _init(color: Color) -> void:
	own = color
	bar = Color.from_hsv(color.h, maxf(color.s, 0.93), 1.0)
	var most := lerpf(0.135, 0.235, color.get_luminance())
	while bar.srgb_to_linear().get_luminance() > most:
		bar.v -= 0.01
	dim = bar.lerp(Color.BLACK, lerpf(0.36, 0.22, color.get_luminance()))
	deep = bar.lerp(Color.BLACK, 0.72)
	pale = color.lerp(Color.WHITE, 0.66)
	page = color.lerp(Color.WHITE, 0.80)
	box = color.lerp(Color(0.80, 0.80, 0.80), 0.66)
	link = bar.lerp(Color.BLACK, 0.30)
	light = color.lerp(Color.WHITE, 0.72)
	face_ = color.lerp(Color(0.76, 0.76, 0.76), 0.76)
	mid = color.lerp(Color(0.50, 0.50, 0.50), 0.72)
	dark = color.lerp(Color(0.18, 0.18, 0.18), 0.80)

static func face(name_: String) -> FontFile:
	if not _faces.has(name_):
		var font := FontFile.new()
		font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/%s.ttf" % name_))
		font.antialiasing = TextServer.FONT_ANTIALIASING_NONE
		font.hinting = TextServer.HINTING_NORMAL
		font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
		_faces[name_] = font
	return _faces[name_]

static func art(name_: String) -> ImageTexture:
	if not _art.has(name_):
		_art[name_] = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/slashdot/%s.png" % name_)))
	return _art[name_]

## A layer of a page, drawn by one function.
static func layer(home: Node, painter: Callable, clip := false) -> Control:
	if not _paint:
		_paint = ShaderMaterial.new()
		_paint.shader = Shader.new()
		_paint.shader.code = PAINT
	var it := Control.new()
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	it.clip_contents = clip
	it.material = _paint
	it.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
	it.draw.connect(painter.bind(it))
	home.add_child(it)
	return it

static func wide(text: String, name_: String, px: int) -> int:
	return ceili(face(name_).get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x)

## Type that stands on `y`.
static func type(canvas: CanvasItem, text: String, x: float, y: float, name_: String, px: int, color: Color) -> void:
	canvas.draw_string(face(name_), Vector2(roundf(x), roundf(y)), text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, color)

static func fill(canvas: CanvasItem, x: float, y: float, w: float, h: float, color: Color) -> void:
	if w > 0 and h > 0:
		canvas.draw_rect(Rect2(roundf(x), roundf(y), roundf(w), roundf(h)), color)

## One picture out of a sheet of them, with its upper left corner at `at`.
func clip(canvas: CanvasItem, name_: String, cell: Vector2, n: int, at: Vector2) -> void:
	var sheet := art(name_)
	var across := int(sheet.get_width() / cell.x)
	canvas.draw_texture_rect_region(sheet, Rect2(at.round(), cell), Rect2(Vector2(n % across, n / across) * cell, cell), Color(own, 2.0))

## A raised or a sunken box, lit from the upper left.
func bevel(canvas: CanvasItem, x: float, y: float, w: float, h: float, color: Color, up := true) -> void:
	fill(canvas, x, y, w, h, color)
	var a := light if up else dark
	var b := dark if up else light
	fill(canvas, x, y, w, 1, a)
	fill(canvas, x, y, 1, h, a)
	fill(canvas, x, y + h - 1, w, 1, b)
	fill(canvas, x + w - 1, y, 1, h, b)

## Every other dot, as a scroll bar's trough was drawn.
static func checks(canvas: CanvasItem, x: float, y: float, w: float, h: float, a: Color, b: Color) -> void:
	if not _art.has("checks"):
		var image := Image.create(2, 2, false, Image.FORMAT_RGBA8)
		image.set_pixel(0, 0, Color.WHITE)
		image.set_pixel(1, 1, Color.WHITE)
		_art.checks = ImageTexture.create_from_image(image)
	fill(canvas, x, y, w, h, a)
	if w > 0 and h > 0:
		canvas.draw_texture_rect(_art.checks, Rect2(roundf(x), roundf(y), roundf(w), roundf(h)), true, b)

## Every title bar of the site has its upper left corner rounded off.
static func title_bar(canvas: CanvasItem, x: float, y: float, w: float, h: float, round_: int, color: Color) -> void:
	for k in mini(round_, int(h)):
		var up := round_ - k - 0.5
		var inset := round_ - sqrt(maxf(0.0, round_ * round_ - up * up))
		fill(canvas, x + roundf(inset), y + k, w - roundf(inset), 1, color)
	fill(canvas, x, y + round_, w, h - round_, color)

static func ease_(t: float) -> float:
	t = clampf(t, 0, 1)
	return t * t * (3 - 2 * t)

## From 0 to 1, a little too far, and back.
static func back(t: float) -> float:
	t = clampf(t, 0, 1) - 1
	return 1 + 2.7 * t * t * t + 1.7 * t * t
