extends RefCounted
## The pieces of the drawing, which tools/draw.py has made, and the shaders that turn them into pencil and paint.
## A piece keeps in four layers how hard the pen presses, where paint is, and when the pen and the brush come by.
## Its color says how far both have come, which color the paint has and how much of it all there is to see.

enum { MIC = 0, PALE = 4, WHITE = 8, SLIP, TAPE, COFFEE, SHADOW, ROLES = 16 }
const DRY := 0.86           ## So much of the drawn stroke is used. After that its brush is empty.
const LETTER := 64          ## Added to a paint's number for type from a font.
const LEAD := Color(0.170, 0.165, 0.185)
const PAPER := Color(0.953, 0.945, 0.925)

const HEAD := """shader_type canvas_item;
render_mode unshaded%s;
uniform sampler2D tooth : repeat_enable, filter_linear;
uniform sampler2D streaks : repeat_enable, filter_linear;
uniform vec4 tones[48];
varying vec2 at;
varying flat vec4 how;
void vertex() { at = (MODEL_MATRIX * vec4(VERTEX, 0., 1.)).xy; how = COLOR; }
void fragment() {
	vec4 m = texture(TEXTURE, UV);
	int n = int(how.b * 64. + .5);
	if (n >= 64) { m = vec4(0., m.a, 0., 0.); n -= 64; }
	float bite = texture(tooth, at / 512.).r;
	float lead = m.r * smoothstep(0., .012, how.r * 1.015 - m.b);
	lead = clamp((lead * 1.45 - bite * .55) * 1.8, 0., 1.) * .94;
	float wet = how.g * 1.015 - m.a;
	float paint = m.g * smoothstep(0., .012, wet);
	vec3 c = tones[n].rgb;
	float body = tones[n].a;            // Paint has a body. Paper and tape do not.
	c *= 1. + body * .16 * (texture(streaks, at / vec2(700., 420.)).r - .5);
	c *= mix(1., mix(.87, 1., smoothstep(.55, .98, textureLod(TEXTURE, UV, 2.4).g)), body);
	c *= 1. - .16 * body * smoothstep(.30, 0., wet) * step(how.g, .995);
	c *= 1. + .05 * (bite - .5);
"""
const OVER := """	float all = lead + paint * (1. - lead);
	COLOR = vec4((vec3(.170, .165, .185) * lead + c * paint * (1. - lead)) / max(all, .001), all * how.a);
}"""
const GLAZE := """	COLOR = vec4(mix(vec3(1.), mix(vec3(1.), c, paint) * mix(vec3(1.), vec3(.22), lead), how.a), 1.);
}"""

var data: Dictionary
var pages: Array[Texture2D] = []    ## The four sheets.
var things: Texture2D
var prop := {}
var over := ShaderMaterial.new()    ## Lies on what is there, and
var glaze := ShaderMaterial.new()   ## lets the lines under it through.
var tooth: Texture2D
var streaks: Texture2D
var fine: float

static func picture(name_: String) -> Texture2D:
	var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/hunch/%s.webp" % name_))
	image.generate_mipmaps()
	return ImageTexture.create_from_image(image)

func _init() -> void:
	data = JSON.parse_string(FileAccess.get_file_as_string("res://themes/hunch/sheets.json"))
	fine = data.fine
	for n in 4:
		pages.append(picture("sheet%d" % (n + 1)))
	things = picture("props")
	for it in data.props:
		prop[it.name] = it
	tooth = picture("tooth")
	streaks = picture("streaks")
	for pair in [[over, "", OVER], [glaze, ", blend_mul", GLAZE]]:
		pair[0].shader = Shader.new()
		pair[0].shader.code = HEAD % pair[1] + pair[2]
		pair[0].set_shader_parameter("tooth", tooth)
		pair[0].set_shader_parameter("streaks", streaks)

## What `COLOR` means to the shaders above.
static func how(pen: float, brush: float, tone: int, alpha := 1.0) -> Color:
	return Color(pen, brush, tone / 64.0, alpha)

func set_tones(tones: PackedColorArray) -> void:
	for look: ShaderMaterial in [over, glaze]:
		look.set_shader_parameter("tones", tones)

## A piece at its place on a sheet that begins at `seat` and is `u` times as large. `move` shifts, turns and scales it
## around its own middle.
func put(canvas: CanvasItem, page: Texture2D, it: Dictionary, seat: Vector2, u: float, color: Color, move := Transform2D.IDENTITY) -> void:
	var cell := Rect2(it.cell[0], it.cell[1], it.cell[2], it.cell[3])
	var size := cell.size / fine * u
	var mid := seat + Vector2(it.at[0], it.at[1]) * u + size / 2
	canvas.draw_set_transform_matrix(Transform2D(0, mid) * move)
	canvas.draw_texture_rect_region(page, Rect2(-size / 2, size), cell, color)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## Something from the table, with its middle at `spot`.
func lay(canvas: CanvasItem, name_: String, spot: Vector2, u: float, color: Color, turn := 0.0, scale := Vector2.ONE) -> void:
	var it: Dictionary = prop[name_]
	var size := Vector2(it.cell[2], it.cell[3]) / fine * u
	put(canvas, things, it, spot - size / 2 - Vector2(it.at[0], it.at[1]) * u, u, color, Transform2D(turn, scale, 0, Vector2.ZERO))

## Where the pencil or the brush is when a piece has come as far as `t`: x and y on the sheet, and 1 if it touches.
static func tip(it: Dictionary, t: float) -> Vector3:
	var tips: Array = it.tips
	var n := 1
	while n < tips.size() - 1 and tips[n][0] < t:
		n += 1
	if tips.size() < 2:
		return Vector3(it.at[0], it.at[1], 1)
	var a: Array = tips[n - 1]
	var b: Array = tips[n]
	var f := clampf((t - a[0]) / maxf(0.0001, b[0] - a[0]), 0, 1)
	return Vector3(lerpf(a[1], b[1], f), lerpf(a[2], b[2], f), a[3])

## A band between two edges that have the same number of points.
static func band(canvas: CanvasItem, one: PackedVector2Array, other: PackedVector2Array, color: Color) -> void:
	var points := PackedVector2Array()
	var corners := PackedInt32Array()
	var colors := PackedColorArray()
	for k in one.size():
		points.append_array([one[k], other[k]])
		colors.append_array([color, color])
		if k > 0:
			corners.append_array([2 * k - 2, 2 * k - 1, 2 * k, 2 * k, 2 * k - 1, 2 * k + 1])
	RenderingServer.canvas_item_add_triangle_array(canvas.get_canvas_item(), corners, points, colors)

## One stroke of a broad brush along the lower edge of `ground`, as thick at each of the `dots` as `thick` says. Its end is
## where the brush is now.
func stroke(canvas: CanvasItem, dots: PackedVector2Array, thick: PackedFloat32Array, ground: Rect2, tone: int) -> void:
	var it: Dictionary = prop.stroke
	var points := PackedVector2Array()
	var uvs := PackedVector2Array()
	var corners := PackedInt32Array()
	var colors := PackedColorArray()
	var far: float = (dots[-1].x - ground.position.x) / ground.size.x
	var color := how(0, 0.01 + 0.95 * DRY * far, tone)
	for k in dots.size() + 1:   # And a little on, for its hairs.
		var last := mini(k, dots.size() - 1)
		var x: float = dots[last].x + (0.03 * ground.size.x if k > last else 0.0)
		var f := clampf(DRY * (x - ground.position.x) / ground.size.x, 0, 1)
		for side in [-0.5, 0.5]:
			points.append(Vector2(x, ground.end.y + side * thick[last]))
			uvs.append(Vector2(it.cell[0] + f * it.cell[2], it.cell[1] + (0.5 + side) * it.cell[3]) / things.get_size())
			colors.append(color)
		if k > 0:
			corners.append_array([2 * k - 2, 2 * k - 1, 2 * k, 2 * k, 2 * k - 1, 2 * k + 1])
	RenderingServer.canvas_item_add_triangle_array(canvas.get_canvas_item(), corners, points, colors, uvs, PackedInt32Array(), PackedFloat32Array(), things.get_rid())
