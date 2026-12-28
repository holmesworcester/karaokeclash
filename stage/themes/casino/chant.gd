extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "spin"
const TRACK := 0.02
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float up = high(q);
	vec3 gold = up > .5 ? mix(vec3(1., .74, .16), vec3(1., .97, .70), up * 2. - 1.) : mix(vec3(.98, .84, .36), vec3(.66, .30, .03), 1. - up * 2.);
	float turn = dot(slope(p), vec2(-.5, -.86));
	gold += (.35 * max(turn, 0.) - .3 * max(-turn, 0.)) * smoothstep(.035, .02, d);
	vec4 c = vec4(gold + .5 * hit, cover(d));
	// Lamps chase each other around the rim.
	vec2 cell;
	float l = lamp(q, .058, -.105, -.030, cell);
	float on = mod(cell.x + cell.y * 2. - floor(beat * 4.), 3.) < 1. ? 1. : .35;
	c = over(c, vec4(vec3(1., .93, .62) * on, smoothstep(.10, .45, l)));
	c = over(c, vec4(vec3(.62, .02, .10), cover(d + .125)));
	return over(c, vec4(1., .78, .25, cover(d + .142)));
}
"""
