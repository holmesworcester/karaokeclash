extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "drop"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 n = slope(p);
	float edge = smoothstep(.055, .035, d) * step(.0, d);
	float light = .74 + .40 * edge * dot(n, vec2(-.55, -.83)) + .22 * (rough(q * 7.) - .5) + .16 * (rough(q * 34.) - .5);
	float crack = smoothstep(.030, .010, cells(q * 2.6 + seed).x) * step(.45, grain(q * 5.));
	vec3 stone = mix(vec3(.62, .57, .49), vec3(.93, .88, .76), light) * light * 1.15;
	stone = mix(stone, vec3(.13, .11, .09), .8 * crack) + .3 * hit;
	stone = mix(stone, vec3(.30, .38, .20), .5 * smoothstep(.58, .75, rough(q * 6. + 20.)) * (1. - high(q)));
	vec4 c = vec4(stone, cover(d));
	vec2 s = solid(p, vec2(.05, .13), .008);
	c = over(c, vec4(vec3(.36, .31, .26) * (1. - .75 * s.y) * (.8 + .4 * grain(q * 30.)), s.x));
	return over(c, vec4(vec3(.02), .7 * smoothstep(-.17, .0, at(p - vec2(.05, .11) * em))));
}
"""
