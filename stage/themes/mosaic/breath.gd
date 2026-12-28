extends MultiMeshInstance2D
## The voice as one can see it: stones that fly out of the mouth for as long as somebody sings.

const Stones := preload("res://themes/mosaic/stones.gd")
const MANY := 150
const PAST := 32           ## How many moments of the voice it remembers.
const LIFE := 1.5          ## Seconds that a stone flies.

static var _print: Shader
var look := ShaderMaterial.new()
var past := PackedFloat32Array()
var since := 0.0

const CODE := """shader_type canvas_item;
uniform float t; uniform float past[32]; uniform vec3 tones[4]; uniform float words; uniform float mouth_y; uniform vec3 dim;
FACE
float h1(float n) { return fract(sin(n * 127.1) * 43758.5); }
void vertex() {
	float k = float(INSTANCE_ID);
	float clock = t / 1.5 + h1(k);
	float age = fract(clock), turn_ = floor(clock);
	float seed = h1(k * 3.1 + turn_ * 7.7);
	float loud = past[int(age * 31.)];
	// To the left and the right, past the eyes and not across them.
	float way = -1.5708 + (.85 + .85 * h1(seed * 91.)) * (h1(seed * 5.) < .5 ? -1. : 1.);
	float far = .10 + (1. - pow(1. - age, 1.7)) * (.45 + .85 * h1(seed * 13.));
	vec2 at = vec2(cos(way), sin(way)) * far + vec2(0., .30 * age * age);
	float size = (.015 + .022 * seed) * smoothstep(.12, .5, loud) * smoothstep(0., .08, age) * (1. - smoothstep(.7, 1., age));
	half_ = vec2(size * .5);
	p = VERTEX * size * 1.1;
	cut = vec4((seed - .5) * .2, .1, 40., 30.);
	float spin = cos(age * 14. * (.5 + seed) + seed * 9.);
	float turn = seed * 20. + age * 6. * (seed - .5);
	float co = cos(turn), si = sin(turn);
	sun = vec2(-co * .5 - si * .8, si * .5 - co * .8);
	tone = tones[INSTANCE_ID % 4] * (.62 + .38 * abs(spin));
	float y = mouth_y + at.y;
	tone = mix(tone, dim * (.6 + .9 * dot(tone, vec3(.33))), words * .72 * smoothstep(.665, .585, y));
	vec2 corner = p * vec2(1., max(.15, abs(spin)));
	VERTEX = at + vec2(corner.x * co - corner.y * si, corner.x * si + corner.y * co);
}
void fragment() { COLOR = stone(0.); }"""

func _init(tones: Array) -> void:
	if not _print:
		_print = Shader.new()
		_print.code = CODE.replace("FACE", Stones.FACE)
	multimesh = Stones.pile(MANY)
	look.shader = _print
	material = look
	look.set_shader_parameter("tones", tones)
	past.resize(PAST)
	RenderingServer.canvas_item_set_custom_rect(get_canvas_item(), true, Rect2(-3, -3, 6, 6))

func step(delta: float, t: float, voice: float) -> void:
	since += delta
	while since > LIFE / PAST:
		since -= LIFE / PAST
		past.insert(0, voice)
		past.resize(PAST)
	look.set_shader_parameter("past", past)
	look.set_shader_parameter("t", t)

## A word that lands throws a handful.
func burst() -> void:
	for k in 3:
		past[k] = 1.0

func put(name_: String, value: Variant) -> void:
	look.set_shader_parameter(name_, value)
