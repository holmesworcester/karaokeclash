extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "swing"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float on = age > .15 && age < .34 ? step(.4, h1(vec2(floor(age * 40.), seed))) : 1.;
	float tube = line(d - .045, .011);
	float glow = exp(-abs(d - .045) * 34.);
	vec3 pink = vec3(1., .16, .42);
	vec4 c = vec4(mix(pink, vec3(1., .94, .92), .85), tube * (.35 + .65 * on));
	c = over(c, vec4(pink * (1. + .5 * hit), glow * on));
	vec2 cell;
	float l = lamp(q, .050, -.075, -.020, cell);
	float run = mod(cell.x + cell.y - floor(beat * 4.), 4.) < 2. ? 1. : .30;
	c = over(c, vec4(vec3(1., .82, .40) * (.35 + .75 * run), smoothstep(.10, .45, l)));
	c = over(c, vec4(vec3(.16, .03, .09), .94 * cover(d + .095)));
	return over(c, vec4(vec3(.98, .74, .30), cover(d + .110)));
}
"""
