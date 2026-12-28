// The drawn letters: how much of three pigments lies on the paper, as in pieces.gdshader. The modulating color is the mic's.
shader_type canvas_item;
render_mode unshaded;
const vec3 PAPER = vec3(.984, .972, .940);
const vec3 WARM = vec3(.62, .345, .135);
const vec3 INK = vec3(.125, .085, .075);
varying vec4 tone;

void vertex() {
	tone = COLOR;
}

void fragment() {
	vec4 much = texture(TEXTURE, UV);
	COLOR = vec4(PAPER * pow(WARM, vec3(2. * much.r)) * pow(max(tone.rgb, vec3(.08)), vec3(2. * much.g)) * pow(INK, vec3(1.25 * much.b)), much.a * tone.a);
}
