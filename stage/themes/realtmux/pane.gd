extends ColorRect
## A rectangle of terminal cells. The graphics chip looks up each cell's letter and its two colors.

const LOOK := """shader_type canvas_item;
render_mode unshaded;
uniform sampler2D cells : filter_nearest, repeat_disable;
uniform sampler2D tints : filter_nearest, repeat_disable;
uniform sampler2D letters : filter_linear, repeat_disable;
uniform vec2 grid;
uniform vec2 baked;
uniform int lane;
void fragment() {
	vec2 p = min(UV * grid, grid - .001);
	ivec4 cell = ivec4(texelFetch(cells, ivec2(p), 0) * 255. + .5);
	int letter = cell.r + 256 * cell.g;
	vec2 at = vec2(float(letter % 32), float(letter / 32)) * (baked + 4.) + 2. + fract(p) * baked;
	float ink = texture(letters, at / vec2(textureSize(letters, 0))).a;
	COLOR = vec4(mix(texelFetch(tints, ivec2(cell.a, lane), 0).rgb, texelFetch(tints, ivec2(cell.b, lane), 0).rgb, ink), 1.);
}
"""
static var _shader: Shader

var ink
var spot := Rect2i()       ## In cells.
var _map: ImageTexture

func _init(ink_) -> void:
	ink = ink_
	if not _shader:
		_shader = Shader.new()
		_shader.code = LOOK
	material = ShaderMaterial.new()
	material.shader = _shader
	mouse_filter = Control.MOUSE_FILTER_IGNORE

func place(to: Rect2i, cell: Vector2, lane: int) -> void:
	spot = to
	position = Vector2(to.position) * cell
	size = Vector2(to.size) * cell
	for pair in [["grid", Vector2(to.size)], ["baked", Vector2(ink.baked)], ["lane", lane], ["tints", ink.tints], ["letters", ink.get_texture()]]:
		material.set_shader_parameter(pair[0], pair[1])

## All of its rows, each as `ink.row` made it.
func fill(rows: Array) -> void:
	var all := PackedInt32Array()
	for row in rows:
		all.append_array(row)
	all.resize(spot.size.x * spot.size.y)
	var picture := Image.create_from_data(spot.size.x, spot.size.y, false, Image.FORMAT_RGBA8, all.to_byte_array())
	if _map and Vector2i(_map.get_size()) == spot.size:
		_map.update(picture)
	else:
		_map = ImageTexture.create_from_image(picture)
		material.set_shader_parameter("cells", _map)
