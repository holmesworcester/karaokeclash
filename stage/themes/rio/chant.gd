extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "rise"
const TRACK := 0.02
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 cell;
	float l = lamp(q, .030, .004, 1., cell);
	float live = .5 + .5 * sin(t * 7. + h1(cell) * 40.);
	vec3 dusk = mix(vec3(1., .80, .38), vec3(.96, .33, .30), high(q));
	vec4 c = vec4(vec3(1., .97, .86), smoothstep(.05, .40, l) * live * .85);
	c = over(c, vec4(dusk + .4 * hit, cover(d)));
	c = over(c, vec4(vec3(1., .93, .78), cover(d + .014)));
	c = over(c, vec4(vec3(.05, .04, .14), cover(d + .055)));
	return over(c, vec4(vec3(1., .62, .30), .60 * hot * smoothstep(-.18, -.05, d)));
}
"""
