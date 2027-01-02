extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec4 c = vec4(vec3(1.), cover(d));
	return over(c, vec4(.02, .03, .12, cover(d + .055)));
}
"""
