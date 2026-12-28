extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "zoom"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 f = abs(fract(q * 4.) - .5);
	float knot = min(abs(max(f.x, f.y) - .30), abs((f.x + f.y) * .7071 - .30));
	vec3 lapis = mix(vec3(.02, .07, .40), vec3(.04, .30, .66), high(q));
	vec3 gold = mix(vec3(.94, .64, .18), vec3(1., .94, .62), high(q));
	vec4 c = vec4(mix(lapis, gold, .75 * smoothstep(.030, .012, knot)) + .5 * hit, cover(d - .030));
	c = over(c, vec4(gold, cover(d)));
	c = over(c, vec4(vec3(.36, .03, .18), cover(d + .018)));
	vec2 cell;
	float pearl = lamp(q, .042, -.078, -.024, cell);
	c = over(c, vec4(mix(vec3(.86, .90, 1.), vec3(1.), smoothstep(.5, .8, pearl)), smoothstep(.05, .25, pearl)));
	c = over(c, vec4(vec3(.36, .03, .18), cover(d + .090)));
	return over(c, vec4(gold, cover(d + .106)));
}
"""
