extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "wave"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float down = rough(q * vec2(34., 24.)); float fluff = .030 * (grain(q * 40.) + grain(q * 75.) - 1.);
	float soft = d + fluff;
	float light = .80 + .22 * dot(slope(p), vec2(-.5, -.8)) * smoothstep(.09, .0, d) + .16 * (down - .5);
	vec3 k = mix(vec3(1., .82, .30), vec3(1., .985, .94), smoothstep(.05, .55, high(q) + .25 * (down - .5))) * light * 1.18;
	vec4 c = vec4(k + .25 * hit, smoothstep(-.010, .012, soft));
	c = over(c, vec4(vec3(.93, .46, .08), cover(d + .040)));
	return over(c, vec4(vec3(.05, .07, .09), .80 * cover(d + .062)));
}
"""
