extends Object
## The crowd's words in this theme, see core/crowd.gd: one huge rubber stamp.

const FACE := "ArchivoHeavy"
const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	// Ink that did not take everywhere.
	float worn = .5 * rough(p * 5.) + .5 * rough(p * 17. + 4.);
	vec3 red = mix(vec3(.80, .03, .10), vec3(.96, .12, .18), hot);
	red = mix(red, vec3(1., .80, .78), smoothstep(.66, .80, worn) * .8);
	vec4 c = vec4(red + .35 * hit, cover(d));
	return over(c, vec4(vec3(1., .97, .94), cover(d + .085)));
}
"""
