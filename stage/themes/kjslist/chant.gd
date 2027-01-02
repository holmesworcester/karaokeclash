extends Object
## The crowd's words in this theme, see core/crowd.gd: one enormous link on the yellow that marked what was new. It is blue
## while it is shouted, and then it has been visited.

const FACE := "LiberationSerifBold"
const MOVE := "stamp"
const LOWER := true
const ROOM := 0.45
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 ink = mix(vec3(.333, .102, .545), vec3(0., 0., .933), hot);
	float foot = (fract(q.y / pitch + rows * .5) - .5) * pitch - .445;     // From the middle of the line under the link.
	float under = smoothstep(.8, -.8, (abs(foot) - .026) * em) * step(-.14, d) * step(-.5 * rows * pitch, q.y);
	float all = max(cover(d), under);
	return over(vec4(ink, all), vec4(1., 1., .8, .95 * smoothstep(-.17, -.145, d)));
}
"""
