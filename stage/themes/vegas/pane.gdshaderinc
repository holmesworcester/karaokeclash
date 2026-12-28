// What solids and lights share: one window's eye on the endless floor, and how lamps answer a singer.
uniform vec4 pane;          // The window: its centre and half its size, from 0 to 1 of the screen.
uniform float layer;        // Each window has a quarter of the depth to itself, so that most of what spills over is refused early.
uniform vec2 zoom;          // Clip units for a metre at a metre's distance.
uniform vec2 aim;           // Where the horizon's centre is, in clip units, with up as up.
uniform vec3 eye;           // Metres. z is how far this window has glided.
uniform vec2 turn;          // Yaw and roll.
uniform float t;
uniform vec2 curl;          // How far the endless floor twists, and how high it rises, on its way to the horizon.
uniform vec3 tone;          // The mic's color. All colors here are screen colors until the last line.
uniform vec3 other;         // Its loudest neighbour on the carpet.
uniform float dusk;         // Noon is 0, evening is 1.
uniform float power;        // Of all neon.
uniform float beat;         // 1 on a beat, falling.
uniform float pay;          // The nearest machines pay out.
uniform float wave;         // How far down the aisle a great line has got, in metres.
uniform float after;        // What is left of its light.
uniform float wonder;       // The best lines: a chandelier comes down, the reels agree, the painted sky opens.
uniform float sing;         // How loud and high somebody sings.
uniform float run;          // Where the count is on its way from the horizon.
uniform float running;
uniform vec4 calm;          // Where the words are: centre and half size, from -1 to 1 of the window.
uniform float hush;         // How much the house lights go down behind them.
const vec3 WARM = vec3(1., .74, .40);

vec3 seen(vec3 at) {
	vec3 v = at - eye;
	v = vec3(v.x * cos(turn.x) + v.z * sin(turn.x), v.y, v.z * cos(turn.x) - v.x * sin(turn.x));
	// Here the floor is straight. Far away it is not.
	float far = max(0., -v.z);
	float a = turn.y + curl.x * smoothstep(3., 95., far);
	vec2 hub = vec2(-eye.x, .6);
	vec2 q = v.xy - hub;
	q = vec2(q.x * cos(a) - q.y * sin(a), q.y * cos(a) + q.x * sin(a));
	return vec3(q + hub + vec2(0., curl.y * far * far * .001), v.z);
}
vec4 cast(vec3 v, mat4 lens) {
	vec4 c = lens * vec4(v, 1.);
	return vec4(v.x * zoom.x + aim.x * c.w, sign(lens[1][1]) * (v.y * zoom.y + aim.y * c.w), (c.z + layer * c.w) * .25, c.w);
}
// In the evening the boats leave the water. They settle again before they pass.
vec3 float_up(vec3 at, float hall) {
	float boat = floor(at.z / 8.) * 8. + 4.;
	float high = dusk * smoothstep(-8., -20., boat + hall) * (1.5 + 1.1 * sin(boat * .3 + 1. + t * .25));
	return at + vec3(sign(at.x) * min(.4, high), high, 0.);
}
// The great chandelier turns slowly, and hangs above the ceiling until it is earned.
vec3 lowered(vec3 at) {
	float mid = floor(at.z / 16.) * 16. + 8.;
	vec2 q = vec2(at.x, at.z - mid) * step(.01, wonder);
	float a = t * .15;
	return vec3(q.x * cos(a) - q.y * sin(a), at.y + (1. - wonder) * 9., mid + q.x * sin(a) + q.y * cos(a));
}
float hump(float x) { return exp(-x * x); }
// Extra light at a distance: the pay-out nearby and the wave on its way to the horizon.
float joy(float far) {
	float crest = hump((far - wave) / 5.) * step(.01, wave);
	return pay * hump((far - 5.) / 6.) + crest * 1.4 + after * step(far, wave);
}
float mist(float far) { return 1. - exp(-pow(far / 72., 1.4)); }
vec3 haze() { return mix(tone * .55, mix(tone, WARM, .4), .25 + .3 * dusk) * (.60 + .38 * power); }
// The house lights go down behind the words, without an edge.
float quiet(vec2 f) {
	vec2 g = (f - calm.xy) / calm.zw;
	return hush * smoothstep(1.35, .55, length(g * g));
}
// The same for what shines by itself, jets and white cards: it reaches past the ends of the lines.
float hushed(vec2 f) {
	vec2 g = (f - calm.xy) / calm.zw;
	g *= g;
	return hush * smoothstep(2.2, .7, length(g * g));
}
