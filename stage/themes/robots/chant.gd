extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "type"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 cell;
	float l = lamp(q, .040, .004, 1., cell);
	float wave = .5 + .5 * sin(cell.x * .30 - beat * 6.2832);
	vec3 led = mix(vec3(1., .06, .04), vec3(1., .74, .22), wave * hot) + hit * .6;
	vec4 c = vec4(led, smoothstep(.05, .40, l));
	c = over(c, vec4(vec3(1., .10, .04), .30 * hot * cover(d)));
	c = over(c, vec4(vec3(.02, .02, .03), .93 * cover(d + .065)));
	// The edge of the visor.
	float chrome = .35 + .65 * smoothstep(-.4, .9, dot(slope(p), vec2(-.4, -.9)));
	return over(c, vec4(vec3(.80, .86, .95) * chrome, cover(d + .092)));
}
"""
