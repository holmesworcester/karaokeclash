extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "rise"
const ROOM := 0.4
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float lick = rough(vec2(q.x * 9., q.y * 4.5 + t * 3.4 + seed));
	float above = clamp(.36 - q.y, 0., 1.);
	float heat = d + .17 * lick - .02;
	vec3 fire = mix(vec3(.62, .03, .01), vec3(1., .42, .03), smoothstep(.0, .06, heat));
	fire = mix(fire, vec3(1., .90, .38), smoothstep(.05, .13, heat));
	vec3 core = mix(vec3(1., .93, .60), vec3(.95, .20, .04), smoothstep(.15, .95, 1. - high(q) + .5 * lick - .35 * hot));
	vec4 c = vec4(core + .4 * hit, cover(d));
	c = over(c, vec4(.10, .01, .01, cover(d + .020)));
	return over(c, vec4(fire, smoothstep(.0, .03, heat) * step(.001, above + .4)));
}
"""
