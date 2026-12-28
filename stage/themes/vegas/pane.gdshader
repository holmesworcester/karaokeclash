shader_type spatial;
render_mode unshaded, shadows_disabled;
stencil_mode write, compare_always, 1;
// The window itself, before anything in it. It marks its pixels, so that the card skips all others in no time.
#include "res://themes/vegas/pane.gdshaderinc"

void vertex() {
	vec2 f = pane.xy + (UV - .5) * 2. * pane.zw;
	POSITION = vec4(f.x * 2. - 1., (f.y * 2. - 1.) * -sign(PROJECTION_MATRIX[1][1]), layer * .25 + 1e-6, 1.);
}

void fragment() {
	ALBEDO = pow(haze(), vec3(2.2));
}
