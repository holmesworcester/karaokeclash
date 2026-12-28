extends RefCounted
## The pictures and the jewels. A cut-out keeps no color of its own: red says how light a point is, green
## which of three jewels it is made of, and blue how golden it is.

const HOME := "res://themes/azure/"
const RUBY := Color("e01442")
## What each mic's garden is made of, beside its own color, which keeps the sky and the arch.
const JEWELS := [
	{bird = [Color("12b5c4"), Color("2f62f0"), Color("f4e6cf")], dome = Color("12b5c4"), lawn = Color("7d2f9e"), leaf = Color("0fa074"), water = Color("17bccb"), hill = Color("c45ad8"), petal = Color("ffd5dc")},
	{bird = [Color("e0264f"), Color("2456e6"), Color("8a3fe0")], dome = Color("2456e6"), lawn = Color("0f8f78"), leaf = Color("0b7a72"), water = Color("1fb2dd"), hill = Color("9a63e6"), petal = Color("f2456f")},
	{bird = [Color("f0306a"), Color("7a3cf0"), Color("ffd9b0")], dome = Color("ff9d1a"), lawn = Color("17a548"), leaf = Color("12903c"), water = Color("2fb0ee"), hill = Color("46cf7c"), petal = Color("ff86b4")},
	{bird = [Color("2f86ff"), Color("14c8c0"), Color("f0406a")], dome = Color("14c8c0"), lawn = Color("1a4cc2"), leaf = Color("2452cc"), water = Color("2c98ff"), hill = Color("6a7cf6"), petal = Color("ff7d98")}]
const RAMP := """
// From the darkest shade of a color to its palest. The dark ones grow richer, like glass, and gold
// stays lighter than the rest, because dark gold is brown.
vec3 ramp(vec3 of, float g) {
	vec3 rich = pow(of, vec3(1.6));
	g += .13 * of.r * of.g * (1. - of.b) * smoothstep(.0, .12, g) * smoothstep(.40, .22, g);
	if (g < .25) return mix(rich * .17 + vec3(.010, .004, .030), rich * .52, g * 4.);
	if (g < .5) return mix(rich * .52, of * .94, g * 4. - 1.);
	return mix(of * .94, mix(of, vec3(1., .98, .93), .78), g * 2. - 1.);
}
vec3 gilt(float g) {
	return g < .5 ? mix(vec3(.12, .05, .03), vec3(.93, .62, .17), g * 2.) : mix(vec3(.93, .62, .17), vec3(1., .95, .76), g * 2. - 1.);
}
// A point of a cut-out, made of three jewels and gold.
vec3 set_(vec3 jewel[3], vec3 c) {
	vec3 of = c.g < .5 ? mix(jewel[1], jewel[0], c.g * 2.) : mix(jewel[0], jewel[2], c.g * 2. - 1.);
	return mix(ramp(of, c.r), gilt(c.r), c.b);
}
"""
const DIM := """
uniform sampler2D calm;
// What is left of a color behind the lines of words.
vec3 dim(vec3 c, vec2 screen) { return c * (1. - .64 * texture(calm, screen).r); }
"""
static var calm: Texture2D   ## Where the lines are, see calm.gd.
static var _known := {}
static var _where := {}

static func picture(name_: String) -> Texture2D:
	if not _known.has(name_):
		var it := Image.load_from_file(ProjectSettings.globalize_path(HOME + name_))
		it.generate_mipmaps()
		_known[name_] = ImageTexture.create_from_image(it)
	return _known[name_]

static func place(piece: String) -> Dictionary:
	if _where.is_empty():
		_where = JSON.parse_string(FileAccess.get_file_as_string(HOME + "cut.json"))
	return _where[piece]

static func box(piece: String) -> Rect2:
	var b: Array = place(piece).box
	return Rect2(b[0], b[1], b[2], b[3])

static func look(code: String, wear := {}) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = _known.get_or_add(code, Shader.new())
	if it.shader.code.is_empty():
		it.shader.code = code
	it.set_shader_parameter("calm", calm)
	for key in wear:
		it.set_shader_parameter(key, plain(wear[key]))
	return it

## Colors as a shader takes them.
static func plain(value):
	if value is Color:
		return Vector3(value.r, value.g, value.b)
	return PackedVector3Array(value.map(plain)) if value is Array and value[0] is Color else value

## A sheet that is only its shader.
static func sheet(box_: Rect2, wear: ShaderMaterial) -> Node2D:
	var it := Node2D.new()
	it.material = wear
	it.draw.connect(func() -> void: it.draw_rect(box_, Color.WHITE))
	return it

const PLAIN := "shader_type canvas_item;" + DIM + "void fragment() { COLOR.rgb = dim(COLOR.rgb, SCREEN_UV); }"
const FLAT := "shader_type canvas_item;\nvarying vec4 tone;" + RAMP + DIM + """
void vertex() { tone = COLOR; COLOR = vec4(1.); }
void fragment() { vec4 c = texture(TEXTURE, UV); COLOR = vec4(dim(mix(ramp(tone.rgb, c.r), gilt(c.r), c.b), SCREEN_UV), c.a * tone.a); }"""

## Lay a piece from beasts.webp with its middle on the origin of `move`.
static func lay(canvas: CanvasItem, piece: String, move: Transform2D, tone: Color, pin := Vector2(0.5, 0.5)) -> void:
	var part := box(piece)
	canvas.draw_set_transform_matrix(move)
	canvas.draw_texture_rect_region(picture("beasts.webp"), Rect2(-part.size * pin, part.size), part, tone)

## A piece as a net, so that it can bend. `knot` says where a point of the piece is in the drawing.
static func net(tool: SurfaceTool, piece: String, whole: Vector2, across: int, down: int, tag: float, knot: Callable) -> void:
	var part := box(piece)
	for y in down:
		for x in across:
			for corner in [Vector2(0, 0), Vector2(1, 0), Vector2(0, 1), Vector2(1, 0), Vector2(1, 1), Vector2(0, 1)]:
				var spot: Vector2 = (Vector2(x, y) + corner) / Vector2(across, down) * part.size
				tool.set_color(Color(tag, 0, 0))
				tool.set_uv((part.position + spot) / whole)
				var at: Vector2 = knot.call(spot)
				tool.add_vertex(Vector3(at.x, at.y, 0))
