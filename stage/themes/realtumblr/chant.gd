extends Object
## The crowd's words in this theme, see core/crowd.gd: a caption that got out of hand. White letters with a dark
## edge, as in a GIF of a few colors, whose lower half is dotted with the color of whoever sings there.

const FACE := "LiberationSansBoldItalic"
const MOVE := "stamp"
const SIZE := 0.94
const TRACK := 0.05
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 c4 = floor(p / max(2., em * .012));
	int y = int(c4.y) & 3; int x = (int(c4.x) & 3) ^ y;
	float dots = (float(((x & 1) << 3) | ((y & 1) << 2) | (x & 2) | ((y & 2) >> 1)) + .5) / 16.;
	float frame = floor(t * 12.);
	float deep_ = 1. - high(q) + .16 * sin(q.x * 7. + frame * .9);
	vec3 k = tone(p);
	vec3 ink = mix(vec3(1.), mix(k, vec3(1.), .30), step(dots, deep_ * 1.15 - .35));
	ink = mix(ink, k * .82, step(dots, deep_ * 1.3 - .95));
	vec4 c = vec4(ink + .3 * hit, cover(d));
	c = over(c, vec4(k * .07, cover(d + .055)));
	return over(c, vec4(.02, .01, .03, .55 * smoothstep(-.17, -.03, at(p - vec2(.02, .05) * em))));
}
"""
