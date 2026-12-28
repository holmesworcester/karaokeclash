extends Object
## The crowd's words in this theme, see core/crowd.gd: the same type, zoomed in until the pixels show, with
## the red and blue edges of a flat screen that smooths its letters by thirds of a pixel.

const FACE := "LinkSansBold"
const MOVE := "stamp"
const LOWER := true
const ROOM := 0.35
const PAINT := """
float one(vec2 cell, float x) { return smoothstep(-.03, .03, at(p_of((cell + vec2(x, .5)) / 15.))); }
float ink(vec2 cell, float x) { return .3 * one(cell, x - .33) + .4 * one(cell, x) + .3 * one(cell, x + .33); }
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 cell = floor(q * 15.);
	vec3 k = vec3(ink(cell, .17), ink(cell, .5), ink(cell, .83));
	vec3 paper = mix(vec3(1.), tone(p), .10);
	float all = max(k.r, max(k.g, k.b));
	vec4 c = vec4(paper * (1. - k) + tone(p) * .25 * hit * k, step(.02, all));
	return over(c, vec4(paper, .94 * smoothstep(-.16, -.09, d)));
}
"""
