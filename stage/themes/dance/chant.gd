extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "dance"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float band = fract((q.x + q.y) * 1.3 - beat * .5);
	vec3 a = vec3(.05, .92, 1.); vec3 b = vec3(1., .16, .72);
	vec3 k = mix(a, b, smoothstep(.46, .54, band) * smoothstep(1., .92, band));
	vec4 c = vec4(mix(k, vec3(1.), max(line(d - .032, .009), hit * .7)), cover(d));
	c = over(c, vec4(vec3(1.), cover(d + .030)));
	c = over(c, vec4(.07, .02, .22, cover(d + .065)));
	return over(c, vec4(mix(b, a, .5 + .5 * sin(beat * 3.1416)), .75 * smoothstep(-.18, -.05, d)));
}
"""
