extends ColorRect
## The linen under the pins of one window, in the mic's color. It is dark where a line crosses a gap.

const CODE := """shader_type canvas_item;
render_mode unshaded;
uniform vec3 tone;
uniform float heat;
uniform vec4 line_at[4];
uniform vec4 line_now[4];
uniform float soft;         // The height of the type.
//DUSK
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
void fragment() {
	vec2 p = FRAGCOORD.xy;
	// Threads of uneven strength, over and under.
	float l = .55 + .10 * h1(vec2(floor(p.x / 2.), floor(p.y / 38.))) + .10 * h1(vec2(floor(p.x / 38.) + 7., floor(p.y / 2.)));
	vec3 c = mix(tone * .70, mix(tone, vec3(1.), .45), l) * (.86 + .14 * heat);
	float dark = 0.;
	for (int k = 0; k < 4; k++) dark = max(dark, line_now[k].x * (1. - smoothstep(0., .46, away(p, line_at[k], soft))));
	COLOR = vec4(mix(c, tone * .16, dark * .92), 1.);
}"""
## How far a place is from the letters of a line, in heights of the type.
const DUSK := """
float away(vec2 where, vec4 line, float em) {
	return length(vec2(max(max(line.x - where.x, where.x - line.y), 0.) * .7, max(abs(where.y - line.z) - line.w, 0.))) / em;
}"""

static var _shader: Shader
var look := ShaderMaterial.new()

func _init(box: Rect2, tone: Color, soft: float) -> void:
	if not _shader:
		_shader = Shader.new()
		_shader.code = CODE.replace("//DUSK", DUSK)
	look.shader = _shader
	look.set_shader_parameter("tone", Vector3(tone.r, tone.g, tone.b))
	look.set_shader_parameter("soft", soft)
	material = look
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	position = box.position
	size = box.size

func show_(at: Array, now: Array, heat: float) -> void:
	for pair in [["line_at", at], ["line_now", now], ["heat", heat]]:
		look.set_shader_parameter(pair[0], pair[1])
