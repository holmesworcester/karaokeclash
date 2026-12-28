extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "spin"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 k = tone(p);
	vec4 c = vec4(mix(vec3(1.), mix(k, vec3(1.), .72), 1. - high(q)), cover(d));
	c = over(vec4(k * .16, line(d, .007)), c);
	// Two sides that no block could have at the same time.
	bool turned = mod(floor(q.x * 1.1 + 20.), 2.) < 1.;
	vec2 s = solid(p, turned ? vec2(.13, .10) : vec2(-.13, .10), .0);
	float hatch = step(.42, fract((q.x * (turned ? 1. : -1.) + q.y) * 22.));
	c = over(c, vec4(mix(k * .20, k * .72, hatch * (1. - .5 * s.y)), s.x));
	return over(c, vec4(k * .10, .8 * cover(max(d, at(p - (turned ? vec2(.13, .10) : vec2(-.13, .10)) * em)) + .03)));
}
"""
