extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "rise"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 g = cells(q * 7.);
	float pick = g.y * 5.;
	vec3 glass = pick < 1. ? vec3(.86, .05, .09) : pick < 2. ? vec3(.09, .22, .86) : pick < 3. ? vec3(.98, .68, .14) : pick < 4. ? vec3(.07, .58, .32) : vec3(.55, .13, .62);
	float day = .75 + .55 * rough(q * 9. + g.y * 30.) + .5 * high(q) * hot + .6 * hit;
	vec4 c = vec4(glass * day + .10, cover(d));
	c = over(vec4(vec3(.03, .03, .04), smoothstep(.10, .05, g.x) * cover(d)), c);
	c = over(c, vec4(vec3(.05, .05, .06), cover(d + .030)));
	c = over(c, vec4(vec3(.86, .66, .28) * (.7 + .5 * high(q)), cover(d + .048)));
	return over(c, vec4(1., .80, .45, .50 * hot * smoothstep(-.18, -.04, d)));
}
"""
