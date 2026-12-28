extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "zoom"
const ROOM := 0.7
const TRACK := 0.02
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec4 c = vec4(mix(vec3(1., .86, .50), vec3(1., .99, .92), high(q)) + .3 * hit, cover(d));
	c = over(c, vec4(vec3(.10, .06, .10), cover(d + .040)));
	// Each letter burns up behind itself.
	float tail = 0.;
	for (int n = 1; n < 12; n++) {
		float f = float(n) / 11.;
		tail = max(tail, cover(at(p - vec2(.62, -.34) * f * em) - .02 * f) * (1. - f) * (.65 + .7 * grain(vec2((q.x * .48 + q.y * .88) * 26., f * 3. - t * 9.))));
	}
	vec3 burn = mix(vec3(.96, .30, .12), vec3(1., .92, .62), smoothstep(.2, .9, tail));
	return over(c, vec4(burn, min(1., tail * 1.15)));
}
"""
