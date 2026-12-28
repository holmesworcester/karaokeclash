extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	// An engraving: every shade is a line.
	float shade = .30 + .45 * high(q) + .5 * max(0., dot(slope(p), vec2(-.6, -.8))) * smoothstep(.07, .0, d);
	float cut = abs(fract((q.y * .93 + q.x * .36) * 26. + .35 * grain(q * 5.)) - .5) * 2.;
	float cross_ = abs(fract((q.y * .5 - q.x * .87) * 26.) - .5) * 2.;
	float ink = smoothstep(shade + .10, shade - .10, 1. - cut) * step(cross_, 1.5 - (1. - shade) * .9);
	vec4 c = vec4(mix(vec3(.10, .08, .08), vec3(.97, .93, .84), clamp(ink + hit, 0., 1.)), cover(d));
	c = over(c, vec4(vec3(.07, .05, .06), cover(d + .024)));
	c = over(c, vec4(vec3(.97, .93, .84), cover(d + .062)));
	return over(c, vec4(vec3(.07, .05, .06), cover(d + .074)));
}
"""
