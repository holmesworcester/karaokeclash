extends Object
## The crowd's words in this theme, see core/crowd.gd.

const ROOM := 0.9
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float up = high(q);
	vec3 steel = up > .5 ? mix(vec3(1., .66, .06), vec3(1., .98, .66), up * 2. - 1.) : mix(vec3(.70, .03, .02), vec3(1., .46, .03), up * 2.);
	vec4 c = vec4(steel + hit, cover(d));
	c = over(c, vec4(1., 1., .92, cover(d + .016)));
	c = over(c, vec4(.05, 0., .05, cover(d + .045)));
	vec2 s = solid(p, vec2(-.07, .12), .045);
	c = over(c, vec4(mix(vec3(.52, .02, .07), vec3(.12, 0., .06), s.y), s.x));
	// The blow.
	float r = length(q * vec2(.55, 1.));
	float ray = step(.60, grain(vec2(atan(q.y, q.x) * 9. + seed, floor(age * 24.))));
	return over(c, vec4(1., .95, .70, ray * smoothstep(.30, .55, r) * smoothstep(1.5, .8, r) * hit));
}
"""
