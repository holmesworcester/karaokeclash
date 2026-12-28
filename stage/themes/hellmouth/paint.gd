extends RefCounted
## The pictures, the dye that gives them a mic's color, and stamps to print them with.

const INK := Color(0.10, 0.05, 0.06)
const CREAM := Color(0.96, 0.90, 0.76)
const GOLD := Color(0.98, 0.76, 0.26)

## Grey skin takes the color, yellow membranes take a pale shade of it, and red, green and gold stay.
const DYE := """uniform vec3 tone;
vec3 dye(vec3 c) {
	float hi = max(c.r, max(c.g, c.b)) + .001;
	float l = dot(c, vec3(.34, .46, .20));
	float grey = 1. - smoothstep(.10, .26, (hi - min(c.r, min(c.g, c.b))) / hi);
	float film = smoothstep(.10, .32, (c.g - c.b) / hi) * (1. - smoothstep(.20, .42, (c.r - c.g) / hi)) * smoothstep(.0, .1, c.r - c.g + .06);
	vec3 skin = l < .45 ? mix(tone * .07, tone * .84, l / .45) : mix(tone * .84, mix(tone, vec3(1.), .74), (l - .45) / .55);
	c = mix(c, l * mix(vec3(1.18, 1.12, .98), tone * 1.7, .55), film * .85);
	return mix(c, skin, grey);
}
"""
static var _pics := {}
static var _parts := {}
static var _dye: Shader

static func pic(name: String) -> ImageTexture:
	if not _pics.has(name):
		var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/hellmouth/%s.webp" % name))
		image.generate_mipmaps()
		_pics[name] = ImageTexture.create_from_image(image)
	return _pics[name]

static func dye(tone: Color) -> ShaderMaterial:
	if not _dye:
		_dye = Shader.new()
		_dye.code = "shader_type canvas_item;\n" + DYE + """varying flat float own;
void vertex() { own = step(1.9, COLOR.r); COLOR.rgb -= 2. * own; }
void fragment() { COLOR.rgb = mix(dye(COLOR.rgb), COLOR.rgb, own); }"""
	return tinted(_dye, tone)

## A tint for what keeps its own colors on a sheet that is dyed.
static func true_(tint := Color.WHITE) -> Color:
	return Color(tint.r + 2, tint.g + 2, tint.b + 2, tint.a)

static func tinted(shader: Shader, tone: Color) -> ShaderMaterial:
	var look := ShaderMaterial.new()
	look.shader = shader
	look.set_shader_parameter("tone", Vector3(tone.r, tone.g, tone.b))
	return look

## One picture, or a part of it, with its point `pin` at `spot`.
static func stamp(canvas: CanvasItem, name: String, spot: Vector2, scale: Vector2, turn := 0.0, pin := Vector2.ZERO, part := Rect2(), tint := Color.WHITE) -> void:
	var sheet := pic(name)
	var from := part if part.size.x > 0 else Rect2(Vector2.ZERO, sheet.get_size())
	canvas.draw_set_transform(spot, turn, scale)
	canvas.draw_texture_rect_region(sheet, Rect2(-pin, from.size), from, tint)
	canvas.draw_set_transform(Vector2.ZERO)

## A part of the company's sheet, with its joint at the zero of `at`.
static func put(canvas: CanvasItem, name: String, at: Transform2D, tint := Color.WHITE) -> void:
	if _parts.is_empty():
		_parts = JSON.parse_string(FileAccess.get_file_as_string("res://themes/hellmouth/company.json"))
	var p: Array = _parts[name]
	canvas.draw_set_transform_matrix(at)
	canvas.draw_texture_rect_region(pic("company"), Rect2(-p[4], -p[5], p[2], p[3]), Rect2(p[0], p[1], p[2], p[3]), tint)
	canvas.draw_set_transform(Vector2.ZERO)

## A tuft of flame that stands on `root` and sways.
static func flame(canvas: CanvasItem, home: Transform2D, root: Vector2, wide: float, tall: float, kind: int, sway: float, tint := Color.WHITE) -> void:
	put(canvas, "flame%d" % posmod(kind, 3), home * Transform2D(0, Vector2(wide / 160, tall / 300), 0.22 * sin(sway), root), tint)
