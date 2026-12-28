extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "rise"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float chalk = rough(q * 22.);
	vec4 c = vec4(vec3(.98, .99, 1.) * (.86 + .2 * chalk), cover(d + .016 * (chalk - .5)));
	// The hill's own lines run around the letters.
	float ring = abs(fract(d / .030) - .5) * 2.;
	vec3 k = mix(tone(p), vec3(1.), .62);
	c = over(c, vec4(k, smoothstep(.62, .82, ring) * smoothstep(-.175, -.03, d) * .95));
	return over(c, vec4(tone(p) * .12, .86 * cover(d + .165)));
}
"""
