extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float up = high(q);
	float stair = floor(fract(q.x * 3.2) * 5.) / 5.; stair = min(stair, .8 - stair + .2);
	float level = up + .20 * stair;
	vec3 k = level > .74 ? vec3(.80, .15, .11) : level > .66 ? vec3(.97, .92, .78) : level > .42 ? vec3(.08, .56, .54) : level > .34 ? vec3(.97, .92, .78) : vec3(.95, .66, .14);
	vec4 c = vec4(k + .5 * hit, cover(d));
	c = over(c, vec4(vec3(.09, .05, .04), cover(d + .022)));
	c = over(c, vec4(vec3(.97, .92, .78), cover(d + .050)));
	// A fringe of feathers.
	float quill = abs(fract(q.x * 9.) - .5);
	vec3 plume = mod(floor(q.x * 9.), 2.) < 1. ? vec3(.10, .60, .34) : vec3(.05, .42, .50);
	return over(c, vec4(mix(plume, vec3(.06, .05, .05), smoothstep(.40, .47, quill)), cover(d + .125 - .05 * quill)));
}
"""
