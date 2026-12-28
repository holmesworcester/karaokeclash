// The cut-out pieces. A picture holds how much of three pigments lies on the paper, and they are mixed here as
// transparent washes: warm brown, the mic's own color, and ink.
shader_type canvas_item;
render_mode unshaded;
#include "res://themes/mammoths/washes.gdshaderinc"

void fragment() {
	vec2 p = SCREEN_UV * whole - corner;
	float far = veil(p) * (1. - bold);
	// A hand never draws the same line twice. Behind the words it is still.
	vec2 shiver = (textureLod(washes, p / (unit * 70.) + redraw, 0.).ba - .5) * 1.5 * unit * .36 * (1. - far);
	vec4 it = texture(TEXTURE, UV + dFdx(UV) * shiver.x + dFdy(UV) * shiver.y);
	vec3 much = it.rgb * vec3(2., 2., 1.25);
	float grain = texture(washes, p / (unit * 120.)).r;
	much.rg *= .72 + .56 * grain;
	much.g += COLOR.r * (.5 + grain) * (1. - .7 * much.b);       // A wash of the mic's color on top.
	much += COLOR.g * vec3(.12, 0., .22);                        // It stands farther back.
	much *= (1. - COLOR.b) * (1. - .93 * far);                   // It fades into the distance, and behind the words.
	COLOR = vec4(mixed(much), it.a * COLOR.a);
}
