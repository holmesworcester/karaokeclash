extends Node2D
## Whoever rides over the moon. They stand on a great wheel that turns with the song, so all it takes is its angle.

const Pictures := preload("res://themes/oldmagic/pictures.gd")
const RIDERS := Vector2(450, 396)
const HOUNDS := Vector2(432, 224)
## For each color: picture, height, and how many hits in a row bring them.
const PACKS := [
	[["hunter", 0.46, 0], ["hound", 0.17, 0], ["hound", 0.15, 2], ["hunter", 0.38, 5], ["hound", 0.16, 9], ["hound", 0.15, 12]],
	[["king", 0.46, 0], ["knight", 0.38, 0], ["knight", 0.36, 4], ["knight", 0.40, 8], ["knight", 0.36, 12]],
	[["stag", 0.44, 0], ["stag", 0.34, 0], ["stag", 0.38, 4], ["stag", 0.33, 8], ["stag", 0.38, 12]],
	[["ship", 0.50, 0], ["ship", 0.36, 6], ["ship", 0.42, 12]]]
const FAR := 2.77        ## How large the wheel is, in heights of a window.
const APART := 0.155     ## From one to the next, in turns of it.
## A picture holds 24 moments of a stride, eight in a row. Red tells where in the stride, green who it is.
const GALLOP := """shader_type canvas_item;
uniform float beat; uniform vec4 tone : source_color;
void vertex() {
	if (COLOR.g < .9) {
		float n = mod(floor((beat + COLOR.r) * 24.) + 8., 24.);
		UV += vec2(mod(n, 8.), floor(n / 8.)) * (COLOR.g > .3 ? vec2(440., 232.) : vec2(458., 404.)) * TEXTURE_PIXEL_SIZE;
	} else VERTEX.y += 12. * sin(beat * .7854 + COLOR.r * 6.);
}
void fragment() { COLOR = texture(TEXTURE, UV) * tone; }"""

var _pack: Array
var _tall := 1.0
var _edge := 0.0         ## The angle at which nobody can be seen.
var _here: Array[bool] = []
var _turn := 0.0

func _init(lane, size: Vector2) -> void:
	_pack = PACKS[lane.index % 4]
	_tall = size.y
	_edge = atan((size.x / size.y / 2 + 0.36) / FAR)
	_here.resize(_pack.size())
	position = Vector2(size.x / 2, (0.53 + FAR) * _tall)
	texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	material = Pictures.shaded(GALLOP, {tone = lane.color.lerp(Color.WHITE, 0.45)})
	visible = false

## Sends them off again, from the left, once the last of them is out of sight.
func call_up() -> void:
	if not visible:
		_turn = -_edge
		_here.fill(false)
		visible = true

## `far` is how far the land went by, in heights of a window. The sky goes a little faster.
func tick(far: float, beat: float, streak: int, singing: bool) -> void:
	if singing:
		call_up()
	if not visible:
		return
	_turn += far * 1.35 / FAR
	rotation = _turn
	material.set_shader_parameter("beat", beat)
	visible = false
	for k in _pack.size():    # Nobody comes or goes where it can be seen.
		var angle := _turn - k * APART
		var want: bool = _here[k] if angle > -_edge else streak >= _pack[k][2]
		visible = visible or (want and angle < _edge)
		if want != _here[k]:
			_here[k] = want
			queue_redraw()

func _draw() -> void:
	for k in range(_pack.size() - 1, -1, -1):
		if not _here[k]:
			continue
		var who: String = _pack[k][0]
		var cell := HOUNDS if who == "hound" else Vector2(460, 460) if who == "ship" else RIDERS
		var high: float = _pack[k][1] * _tall
		var wide := high * cell.x / cell.y
		var angle := -k * APART
		draw_set_transform(Vector2(sin(angle), -cos(angle)) * FAR * _tall, angle)
		draw_texture_rect_region(Pictures.named(who), Rect2(-wide / 2, -high, wide, high), Rect2(Vector2.ZERO, cell), Color(fposmod(k * 0.31, 1.0), 0.5 if who == "hound" else 1.0 if who == "ship" else 0.0, 0))
