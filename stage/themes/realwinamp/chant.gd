extends Object
## The crowd's words in this theme, see core/crowd.gd: letters as tall as the room on the player's own spectrum. Rows of
## small lamps, green at the foot and red at the top, on black glass in a steel edge. Every beat drives them up.

const FACE := "Anton"
const MOVE := "stamp"
const TRACK := 0.05
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float cell = max(4., em * .052);
	float row = fract(p.y / cell);
	// How high in its row, from 0 to 1. Above the first row and below the last it does not begin again.
	float y = q.y / pitch + rows * .5;
	float u = clamp((.36 - (y - clamp(floor(y), 0., rows - 1.) - .5) * pitch) / .72, 0., 1.);
	vec3 lamp = u < .55 ? mix(vec3(.10, .80, .20), vec3(.96, .90, .22), u / .55) : mix(vec3(.96, .90, .22), vec3(1., .26, .14), (u - .55) / .45);
	float up = .62 + .5 * hit + .06 * sin(t * 7. + q.x * 5.);
	float on = mix(.55, 1., smoothstep(up + .12, up - .12, u));
	vec3 ink = mix(vec3(.03, .05, .05), lamp * on + .22 * hit * lamp, smoothstep(.0, .10, row) * smoothstep(.82, .72, row));
	vec4 c = vec4(ink, cover(d - .012));
	c = over(c, vec4(.02, .03, .04, cover(d + .045)));
	c = over(c, vec4(mix(vec3(.30, .34, .42), vec3(.78, .83, .92), u), cover(d + .072)));
	return over(c, vec4(0., 0., .02, .7 * smoothstep(-.18, -.02, at(p - vec2(.03, .05) * em))));
}
"""
