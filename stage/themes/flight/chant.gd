extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "zoom"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 sun = mix(vec3(1., .80, .52), vec3(1., .99, .94), high(q));
	sun -= .16 * max(0., dot(slope(p), vec2(.6, .8))) * smoothstep(.05, .0, d);
	vec4 c = vec4(sun, cover(d));
	// Solid, and lit from the horizon.
	vec2 s = solid(p, vec2(-.05 * q.x, .16 - .05 * q.y), .0);
	c = over(c, vec4(mix(vec3(.93, .42, .32), vec3(.25, .16, .42), s.y), s.x));
	return over(c, vec4(.12, .08, .28, .55 * smoothstep(-.17, .0, at(p - vec2(-.04 * q.x, .10) * em))));
}
"""
