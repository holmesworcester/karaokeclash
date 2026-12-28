extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 cell;
	float gem = lamp(q, .115, .035, 1., cell);
	float pick = h1(cell);
	vec3 jewel = pick < .3 ? vec3(.06, .38, .66) : pick < .55 ? vec3(.74, .06, .16) : pick < .8 ? vec3(.08, .48, .28) : vec3(.46, .16, .56);
	vec4 c = vec4(mix(jewel, vec3(1.), smoothstep(.72, .86, gem)), smoothstep(.25, .36, gem));
	c = over(c, vec4(vec3(.05, .04, .06), smoothstep(.12, .22, gem)));
	// Hair-fine lines run around inside.
	c = over(c, vec4(vec3(.05, .04, .06), .85 * line(d - .018, .0035)));
	c = over(c, vec4(mix(vec3(.96, .80, .44), vec3(1., .97, .86), high(q)) + .4 * hit, cover(d)));
	c = over(c, vec4(vec3(.03, .03, .05), cover(d + .050)));
	float speck = smoothstep(.10, .35, lamp(q, .022, -.150, -.050, cell)) * step(h1(cell), 1.3 + d * 9.);
	c = over(c, vec4(vec3(1., .93, .74), speck));
	return over(c, vec4(vec3(.03, .03, .05), .85 * cover(d + .13)));
}
"""
