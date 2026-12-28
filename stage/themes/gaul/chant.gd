extends Object
## The crowd's words in this theme, see core/crowd.gd.

const ROOM := 0.75
const SIZE := 0.88
const TRACK := 0.02
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float up = high(q);
	float dots = smoothstep(.5, .42, length(fract(mat2(vec2(.7, .7), vec2(-.7, .7)) * q * 20.) - .5) + .62 * up);
	vec3 k = mix(vec3(1., .86, .12), vec3(.95, .28, .08), dots);
	vec4 c = vec4(mix(k, vec3(1.), .8 * hit), cover(d));
	c = over(c, vec4(vec3(.05), cover(d + .040)));
	c = over(c, vec4(vec3(1.), cover(d + .075)));
	c = over(c, vec4(vec3(.05), cover(d + .090)));
	// BONK.
	float a = atan(q.y * 1.7, q.x); float r = length(q * vec2(1., 1.7));
	float tooth = abs(fract(a / 6.2832 * 15. + h1(vec2(seed)) ) - .5) * 2.;
	float star = (reach.x + .75) * (.72 + .27 * tooth) * min(1., age * 14.);
	float px = 1.2 / em;
	c = over(c, vec4(vec3(1., .96, .82), .96 * smoothstep(px, -px, r - star + .035)));
	return over(c, vec4(vec3(.05), smoothstep(px, -px, r - star)));
}
"""
