// The page itself: plain off-white paper, the same in every window, with a line ruled round it by hand.
shader_type canvas_item;
render_mode unshaded;
#include "res://themes/mammoths/washes.gdshaderinc"
uniform float margin;

void fragment() {
	vec2 p = SCREEN_UV * whole - corner;
	float grain = texture(washes, p / (unit * 120.)).r;
	float slow = texture(washes, p / (unit * 210.) + seed.yx).g;
	vec2 side = min(p, size - p);
	float rule = abs(min(side.x, side.y) - margin * .62 - (slow - .5) * unit * .7);
	COLOR = vec4(mixed(vec3(0., 0., smoothstep(unit * .34, unit * .12, rule) * (.6 + .5 * grain))) * (.985 + .03 * grain), 1.);
}
