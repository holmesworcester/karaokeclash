extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "type"
const FACE := "Silkscreen"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 key = mix(vec3(.90, .33, .12), vec3(1., .56, .22), high(q));
	key += .22 * smoothstep(.024, .012, d) * dot(slope(p), vec2(-.4, -.9));
	vec4 c = vec4(key + .5 * hit, cover(d));
	c = over(c, vec4(vec3(.16, .13, .13), cover(d + .010)));
	vec2 s = solid(p, vec2(.0, .11), .028);
	c = over(c, vec4(vec3(.93, .87, .74), cover(d + .028)));
	c = over(c, vec4(vec3(.62, .55, .44) * (1. - .55 * s.y), s.x));
	return over(c, vec4(vec3(.04), .6 * smoothstep(-.15, .0, at(p - vec2(.0, .13) * em))));
}
"""
