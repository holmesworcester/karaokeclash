extends CanvasLayer
## Covers a change of theme, and opens on the bar line.

const CLOSE := 0.32
const OPEN := 0.42
var stage: Node
var moving := false
var _card := ColorRect.new()
var _look := ShaderMaterial.new()

func _ready() -> void:
	layer = 60
	_look.shader = Shader.new()
	_look.shader.code = """shader_type canvas_item;
uniform float shut = 0.;
uniform float way = 1.;
void fragment() {
	// Diagonal blades, each a moment after the last.
	float lean = UV.x * 1.0 + UV.y * .28;
	float blade = fract(lean * 7.);
	float order = floor(lean * 7.) / 9.;
	float edge = clamp((shut - order * .45) / .55, 0., 1.);
	float cover = way > 0. ? step(blade, edge) : step(1. - edge, blade);
	float rim = smoothstep(.06, 0., abs(blade - (way > 0. ? edge : 1. - edge))) * step(.01, edge) * step(edge, .99);
	COLOR = vec4(vec3(.02) + rim * vec3(1., .95, .8), max(cover, rim));
}"""
	_card.material = _look
	_card.set_anchors_preset(Control.PRESET_FULL_RECT)
	_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.visible = false
	add_child(_card)

func run(change: Callable) -> void:
	moving = true
	_card.visible = true
	_look.set_shader_parameter("way", 1.0)
	var tween := create_tween()
	tween.tween_method(_shut, 0.0, 1.0, CLOSE).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_IN)
	tween.tween_callback(change)
	tween.tween_interval(0.05)
	tween.tween_callback(func(): _look.set_shader_parameter("way", -1.0))
	tween.tween_method(_shut, 1.0, 0.0, OPEN).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
	tween.tween_callback(func(): moving = false; _card.visible = false)

func _shut(value: float) -> void:
	_look.set_shader_parameter("shut", value)
