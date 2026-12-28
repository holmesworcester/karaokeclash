extends Object
## The crowd's words in this theme, see core/crowd.gd. The green banner of a thing that nobody should have done.

const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float paper = .95 + .05 * grain(q * 40.);
	vec4 c = vec4(vec3(1.) * paper, cover(d));
	c = over(c, vec4(vec3(.07, .09, .06), cover(at(p - vec2(.030, .045) * em) + .005)));
	float torn = d + .135 + .045 * (rough(q * 9. + seed) - .5);
	c = over(c, vec4(vec3(.36, .74, .20) * (.88 + .16 * high(q)) * paper, cover(torn)));
	return over(c, vec4(.05, .08, .16, cover(at(p - vec2(.035, .055) * em) + .13)));
}
"""
