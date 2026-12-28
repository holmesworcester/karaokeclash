extends Object
## The crowd's words in this theme, see core/crowd.gd. White down the barrel, and then the blood runs.

const FACE := "SairaSemiCondensed"
const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float groove = atan(q.y, q.x) * 8. + length(q) * 3.4;
	vec3 steel = vec3(.93, .92, .88) * (.86 + .14 * smoothstep(-.4, .4, sin(groove)));
	float run = -.9 + age * 3.2 + .34 * rough(vec2(q.x * 3.4, seed)) + .20 * grain(vec2(q.x * 11., seed + 3.));
	float wet = smoothstep(.02, -.02, q.y + reach.y * .9 - run);
	vec3 face = mix(steel, vec3(.72, .03, .03) * (.85 + .3 * high(q)), wet);
	vec4 c = vec4(face, cover(d));
	return over(c, vec4(.02, .02, .02, cover(d + .075)));
}
"""
