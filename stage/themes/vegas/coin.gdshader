shader_type spatial;
render_mode unshaded, shadows_disabled, depth_draw_always;
stencil_mode read, compare_equal, 1;
// Coins in flight. Each one only knows where and when it was thrown: x and z in metres, y in seconds.
#include "res://themes/vegas/pane.gdshaderinc"
uniform float glide;        // How far this window has gone in all.
varying vec3 way;

float h1(float n) { return fract(sin(n * 91.3) * 43758.5); }

void vertex() {
	vec3 from = MODEL_MATRIX[3].xyz;
	float age = t - from.y;
	float n = float(INSTANCE_ID) * 1.37 + 3.;
	float life = 1.5 + .6 * h1(n);
	bool gone = age > life || age < 0.;
	vec3 push = vec3(-sign(from.x) * (.5 + 1.5 * h1(n + 1.)), 2.4 + 2.6 * h1(n + 2.), (h1(n + 3.) - .5) * 2.4);
	float high = length(MODEL_MATRIX[1].xyz);
	if (high > 2.) push *= vec3(.15, -.2, .3);     // Rain from the ceiling.
	vec3 here = vec3(from.x, high, from.z) + push * age;
	// Down on the carpet it bounces, a little lower each time.
	float land = (push.y + sqrt(push.y * push.y + 2. * 9.8 * (high - .05))) / 9.8;
	float hop = age - land;
	here.y += -4.9 * age * age;
	if (hop > 0.) here.y = .05 + max(0., 2. * hop - 4.9 * hop * hop);
	float a = age * (9. + 8. * h1(n + 4.));
	float b = n;
	vec3 p = VERTEX * length(MODEL_MATRIX[0].xyz);
	p = vec3(p.x, p.y * cos(a) - p.z * sin(a), p.y * sin(a) + p.z * cos(a));
	way = vec3(NORMAL.x, NORMAL.y * cos(a) - NORMAL.z * sin(a), NORMAL.y * sin(a) + NORMAL.z * cos(a));
	p = vec3(p.x * cos(b) + p.z * sin(b), p.y, p.z * cos(b) - p.x * sin(b));
	way = vec3(way.x * cos(b) + way.z * sin(b), way.y, way.z * cos(b) - way.x * sin(b));
	here.z += glide;
	here += p * smoothstep(life, life - .3, age) * smoothstep(1.6, 4.5, -here.z);   // None fills the picture.
	POSITION = gone ? vec4(2., 2., 2., 1.) : cast(seen(here), PROJECTION_MATRIX);
}

void fragment() {
	vec2 f = (SCREEN_UV - pane.xy) / pane.zw;
	vec3 n = normalize(way);
	float shine = smoothstep(.2, .3, abs(n.y)) * .4 + pow(abs(n.z), 3.) * .7;
	vec3 c = mix(vec3(.95, .55, .12), vec3(1., .95, .7), shine);
	ALBEDO = pow(mix(c, tone, .18) * (1. - .62 * quiet(f)), vec3(2.2)) * 1.1;
	ALPHA = 1.;                // Only what is blended may ask the stencil.
}
