extends Node
## A map of one typeface that knows, near every letter, how far away its edge is: 1 deep inside, a half on
## the edge and 0 at the end of REACH. So huge letters stay sharp and can wear rims, bevels and flames.
## Each letter is measured once, on the GPU, a few in a frame, long before anybody shouts it.

const EM := 80.0
const REACH := 15.0                ## Points around a letter, of these EM.
const CELL := Vector2(152, 136)
const FOOT := Vector2(30, 96)      ## Where a letter stands in its cell.
const ACROSS := 8
const MEASURE := """shader_type canvas_item;
render_mode unshaded, blend_disabled;
void fragment() {
	vec2 one = 1. / vec2(textureSize(TEXTURE, 0));
	float here = textureLod(TEXTURE, UV, 0.).a;
	bool in_ = here >= .5;
	float far = 15.;
	for (int y = -15; y <= 15; y++) for (int x = -15; x <= 15; x++) {
		float there = textureLod(TEXTURE, UV + vec2(float(x), float(y)) * one, 0.).a;
		if ((there >= .5) != in_) far = min(far, length(vec2(float(x), float(y))) - abs(there - .5));
	}
	// Right on the edge the letter's own soft rim knows better.
	float d = far < 1.2 ? mix(here - .5, in_ ? far : -far, smoothstep(.45, .5, abs(here - .5))) : in_ ? far : -far;
	COLOR = vec4(.5 + d / 30., 0., 0., 1.);   // A picture has no numbers below 0.
}
"""

var font: Font
var _cells := {}      ## Letter -> its number.
var _known := {}      ## Letters that have been measured.
var _todo: Array[int] = []
var _wait := 12
var _ink := SubViewport.new()
var _map := SubViewport.new()
var _print := Control.new()
var _measure := Control.new()

func _init(face: Font) -> void:
	font = face

func _ready() -> void:
	for view: SubViewport in [_ink, _map]:
		view.size = Vector2i(CELL * ACROSS)
		view.disable_3d = true
		view.transparent_bg = true
		view.render_target_update_mode = SubViewport.UPDATE_DISABLED
		add_child(view)
	_map.use_hdr_2d = true
	_map.render_target_clear_mode = SubViewport.CLEAR_MODE_ONCE
	_print.draw.connect(_print_all)
	_ink.add_child(_print)
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = MEASURE
	_measure.material = look   # Only now: one without a shader would never change.
	_measure.draw.connect(_measure_some)
	_map.add_child(_measure)

func learn(text: String) -> void:
	for c in text:
		if not _cells.has(c) and _cells.size() < ACROSS * ACROSS:
			_todo.append(_cells.size())
			_cells[c] = _cells.size()
			_wait = maxi(_wait, 3)
	if _wait:
		_print.queue_redraw()
		_ink.render_target_update_mode = SubViewport.UPDATE_ONCE

func _process(_delta: float) -> void:
	if _wait > 0:
		_wait -= 1   # First they have to be in print, and the shader has to be ready.
	if _wait > 0 or _todo:
		_measure.queue_redraw()
		_map.render_target_update_mode = SubViewport.UPDATE_ONCE

func _place(n: int) -> Rect2:
	return Rect2(Vector2(n % ACROSS, n / ACROSS) * CELL, CELL)

func _print_all() -> void:
	for c in _cells:
		font.draw_char(_print.get_canvas_item(), _place(_cells[c]).position + FOOT, c.unicode_at(0), int(EM))

func _measure_some() -> void:
	if _wait > 0:
		_measure.draw_texture_rect_region(_ink.get_texture(), Rect2(0, 0, 1, 1), Rect2(0, 0, 1, 1))
		return
	for n in mini(2, _todo.size()):
		var at: int = _todo.pop_front()
		_measure.draw_texture_rect_region(_ink.get_texture(), _place(at), _place(at))
		_known[at] = true

## Draw a letter one em high, standing on `where`.
func paint(canvas: CanvasItem, letter: String, where: Transform2D, color: Color) -> void:
	var n: int = _cells.get(letter, -1)
	if _known.has(n):
		canvas.draw_set_transform_matrix(where * Transform2D(0, Vector2.ONE / EM, 0, Vector2.ZERO))
		canvas.draw_texture_rect_region(_map.get_texture(), Rect2(-FOOT, CELL), _place(n), color)
