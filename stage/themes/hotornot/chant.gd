extends Object
## The crowd's words in this theme, see core/crowd.gd. They wear the bar that runs from NOT to HOT, on a
## plate in the color of the rating box.

const FACE := "DejaVuSans-Bold"
const MOVE := "stamp"
const ROOM := 0.7
const TRACK := 0.03
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float x = clamp(p.x / whole.x * 1.3 - .15 + .12 * hit, 0., 1.);
	vec3 bar = mix(vec3(.13, .25, .50), vec3(.50, .12, .31), smoothstep(0., .45, x));
	bar = mix(bar, vec3(.95, .0, .0), smoothstep(.40, .85, x));
	bar = mix(bar, vec3(1.), .55 * hit);
	vec4 c = vec4(mix(bar * .8 + .1, bar, hot), cover(d));
	c = over(c, vec4(1., 1., 1., cover(d + .030)));
	c = over(c, vec4(1., .80, .20, cover(d + .115)));
	return over(c, vec4(0., 0., 0., cover(d + .140)));
}
"""
