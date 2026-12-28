extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "type"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 k = mix(tone(p), vec3(1.), .55);
	float rows_ = step(.30, fract(p.y / (.036 * em) + t * .8));
	float sweep = smoothstep(.12, .0, abs(fract(q.x * .35 - t * .7) - .5));
	vec4 c = vec4(k * (.62 + .38 * rows_ + .5 * sweep) + hit * .4, cover(d) * (.55 + .45 * rows_));
	c = over(c, vec4(k, line(d + .030, .006)));
	return over(c, vec4(tone(p) * .07, .88 * cover(d + .06)));
}
"""
