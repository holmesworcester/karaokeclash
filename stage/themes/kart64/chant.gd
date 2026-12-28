extends Object
## The crowd's words in this theme, see core/crowd.gd. Painted on the road of the last race of all.

const MOVE := "slam"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float along = q.x * .16 + q.y * .30 - beat * .25;
	vec3 road = hsv(fract(floor(along * 7.) / 7.), .80, 1.);
	road *= .86 + .14 * smoothstep(.02, .06, abs(fract(along * 7.) - .5) * .5);
	vec3 face = mix(road, vec3(1.), .25 * high(q) + .5 * hit);
	vec4 c = vec4(face, cover(d - .012));
	c = over(c, vec4(1., 1., 1., cover(d + .030)));
	vec2 check = floor(q * 11.);
	vec3 flag = mod(check.x + check.y, 2.) < 1. ? vec3(.04) : vec3(.95);
	return over(over(c, vec4(flag, cover(d + .125))), vec4(.03, .02, .10, cover(d + .150)));
}
"""
