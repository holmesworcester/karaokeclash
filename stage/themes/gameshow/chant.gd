extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "zoom"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 n = slope(p);
	float dots = smoothstep(.30, .22, length(fract(mat2(vec2(.7, .7), vec2(-.7, .7)) * q * 11.) - .5));
	vec3 pink = mix(vec3(1., .40, .66), vec3(1., .80, .24), high(q));
	pink = mix(pink, vec3(1.), .28 * dots * (1. - high(q)));
	float shine = smoothstep(.35, .8, dot(n, vec2(-.5, -.86))) * line(d - .040, .016);
	vec4 c = vec4(mix(pink, vec3(1.), max(shine, .6 * hit)), cover(d));
	c = over(c, vec4(vec3(1.), cover(d + .035)));
	c = over(c, vec4(.36, .12, .52, cover(d + .055)));
	vec2 s = solid(p, vec2(.03, .11), .055);
	return over(c, vec4(hsv(.52 + .4 * s.y, .55, 1.), s.x));
}
"""
