extends Object
## The crowd's words in this theme: letters cut from glossy photo paper, pinned over everything.

const MOVE := "stamp"
const ROOM := 0.5
const TRACK := 0.03
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 own = tone(p);
	float fold = sin(q.x * 2.1 + q.y * 3.4 - age * 5.) + .5 * sin(q.x * 4.7 - q.y * 2.2 - age * 3.);
	float shine = pow(.5 + .5 * sin(fold * 2.4 + .6), 4.);
	vec3 satin = mix(own * (.62 + .30 * smoothstep(-1.2, 1.2, fold)), mix(own, vec3(1.), .72), shine * .75);
	vec4 c = vec4(mix(satin, vec3(1.), .35 * hit), cover(d));
	c = over(c, vec4(mix(vec3(1.), own, .05), cover(d + .062)));       // The white edge of a print.
	c = over(c, vec4(own * .22, .8 * cover(d + .072)));
	float far = at(p - vec2(.03, .075 + .10 * hit) * em);
	return over(c, vec4(vec3(.03, .02, .03), .62 * smoothstep(-.17, .0, far)));
}
"""
