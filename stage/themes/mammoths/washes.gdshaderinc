// What the page and the pieces on it share: thin washes on plain paper.
uniform sampler2D washes : repeat_enable, filter_linear_mipmap;
uniform vec3 soak;         // How much of each light the mic's pigment swallows.
uniform vec2 whole;        // The screen, in points,
uniform vec2 corner;       // where this window begins, and
uniform vec2 size;         // how large it is.
uniform float unit;        // A hundredth of a mammoth, in points.
uniform vec4 lines[4];     // The middle of each row of words and half of its size, and
uniform float there[4];    // how much of it is there.
uniform float bloom;       // Good singing deepens the pastels a little, and the pen presses harder.
uniform float bold;        // How much of a thing stays in sight behind the words.
uniform vec2 redraw;
uniform vec2 seed;
const vec3 PAPER = vec3(.984, .972, .940);
const vec3 WARM = vec3(.478, 1.064, 2.002);
const vec3 INK = vec3(2.079, 2.465, 2.590);

// Every wash is thin. Only a line is dark.
vec3 mixed(vec3 much) {
	much.r *= .29;
	much.g *= mix(.125, .34, smoothstep(.66, .95, much.g)) * (1. + .5 * bloom);     // What a mammoth wears has the most of it.
	much.b *= mix(.30, 1.12 + .25 * bloom, smoothstep(.28, .80, much.b));
	return PAPER * exp(-(much.r * WARM + much.g * soak + much.b * INK));
}

// How far a point lies behind the words, where the drawing runs out into bare paper.
float veil(vec2 p) {
	float clear = 1.;
	float run = 0.;
	for (int k = 0; k < 4; k++) {
		if (there[k] <= 0.) continue;
		if (run == 0.) run = texture(washes, p / (unit * 260.) + seed).g;
		vec2 off = max(abs(p - lines[k].xy) - lines[k].zw, 0.) / unit;
		float far = length(off * vec2(.8, p.y > lines[k].y ? 1.15 : .8)) + 22. * (run - .5);
		clear *= 1. - there[k] * smoothstep(34., -4., far);
	}
	return 1. - clear;
}
