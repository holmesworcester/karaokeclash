extends Object
## The crowd's words in this theme, see core/crowd.gd. The gold title of a disc: chrome, a soft pink light, and
## a gleam that runs across.

const FACE := "PaytoneOne"
const MOVE := "zoom"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float v = 1. - high(q);
	vec3 sky = mix(vec3(1., .97, .86), vec3(.98, .72, .30), smoothstep(.0, .46, v));
	vec3 land = mix(vec3(.46, .20, .10), vec3(1., .86, .56), smoothstep(.50, 1., v));
	vec3 gold = mix(sky, land, smoothstep(.47, .50, v));
	float gleam = smoothstep(.16, .0, abs(q.x + q.y * .5 + reach.x + .6 - age * 5.));
	vec4 c = vec4(gold + gleam * .8, cover(d - .006));
	c = over(c, vec4(1., .95, .88, cover(d + .022)));
	c = over(c, vec4(.36, .05, .20, cover(d + .066)));
	return over(c, vec4(1., .62, .78, .85 * exp(min(0., d + .066) * 15.)));
}
"""
