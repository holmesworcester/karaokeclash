extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "stamp"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float shake = .024 * (rough(q * 7. + floor(t * 6.)) - .5);
	float wash = at(p - vec2(.020, .026) * em) + .03 * (rough(q * 5. + 3.) - .5);
	vec3 gouache = mix(vec3(.84, .24, .13), vec3(.93, .60, .20), smoothstep(.3, .7, rough(q * vec2(3., 6.) + seed)));
	gouache = mix(gouache, vec3(.98, .92, .80), .5 * smoothstep(.55, .75, rough(q * 16.)) + .5 * hit);
	float press = .006 + .014 * grain(q * 4. + 11.);
	vec4 c = vec4(vec3(.08, .06, .06), line(d + shake, press) * (.82 + .3 * grain(q * 60.)));
	c = over(c, vec4(vec3(.08, .06, .06), .6 * line(d - .028 + shake * 1.6, .004) * step(.45, grain(q * 3.))));
	c = over(c, vec4(gouache, .96 * cover(wash)));
	// The white that he left around his people.
	return over(c, vec4(vec3(.97, .93, .84), cover(d + .075 + .05 * (rough(q * 9.) - .5))));
}
"""
