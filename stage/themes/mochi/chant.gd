extends Object

const MOVE := "wave"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 fill = mix(vec3(1., .30, .62), vec3(1., .95, .35), high(q));
	fill = mix(fill, vec3(1.), hot * .5);
	vec4 c = over(vec4(fill, cover(d)), vec4(1., 1., 1., cover(d + .045)));
	return over(c, vec4(.22, .02, .28, cover(d + .11)));
}
"""
