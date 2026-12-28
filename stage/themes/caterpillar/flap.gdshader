shader_type canvas_item;
render_mode blend_premul_alpha;
// A page of thick card on its way round its spine, seen from in front. The free edge goes first.
// Beyond the end of the page (UV.x above 1) comes the cut side of the card.
uniform float turn;
uniform vec2 size;
uniform vec3 own;
varying float light;
varying float back;
void vertex() {
	float bend = .85 * sin(3.14159 * turn) + .001;
	float at = max(0., 1.95 * smoothstep(0., 1., turn) - .22 * sin(3.14159 * turn));
	float a = at + bend * min(UV.x, 1.);
	vec2 p = vec2((sin(a) - sin(at)) / bend, UV.y);
	p.x += .013 * sin(a) * step(1.001, UV.x);
	float near = 1. / (1. - .42 * (cos(at) - cos(a)) / bend);
	VERTEX = (.5 + (p - .5) * near) * size;
	light = .50 + .50 * cos(a * .9) + .10 * sin(a * 2.);
	back = step(cos(a), 0.);
}
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	c.rgb *= light;
	c = mix(c, vec4(own * .72 * c.a, c.a), back);      // Its other side is dark: bitten, but not painted.
	COLOR = UV.x > 1.001 ? vec4(vec3(.93, .90, .84) * (.80 + .20 * sin(UV.x * 900.)), 1.) : c;
}
