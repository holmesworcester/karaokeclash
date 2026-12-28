extends Object
## The crowd's words in this theme, see core/crowd.gd. White letters with a night sky inside, as on every
## poster of those years, printed twice with the colors out of step.

const FACE := "Anton"
const MOVE := "stamp"
const TRACK := 0.04
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 u = q * 1.6 + vec2(seed * 3.7, t * .05);
	float gas = rough(u * 1.5 + rough(u * 2.3) * 1.4);
	float stars = step(.988, h1(floor(q * 64.) + seed)) * (.5 + .5 * sin(t * 9. + q.x * 31.));
	vec3 k = tone(p);
	vec3 sky = mix(vec3(.05, .03, .13), k * .85, smoothstep(.36, .66, gas));
	sky = mix(sky, vec3(1., .86, .95), smoothstep(.60, .86, gas)) + stars;
	vec4 c = vec4(sky + .35 * hit, cover(d - .042));
	c = over(c, vec4(vec3(1.), cover(d + .002)));
	float off = .030 + .05 * hit;
	c = over(c, vec4(.10, .95, .95, .9 * cover(at(p + vec2(off, 0.) * em) + .002)));
	c = over(c, vec4(1., .16, .50, .9 * cover(at(p - vec2(off, 0.) * em) + .002)));
	return over(c, vec4(.02, .01, .05, .75 * smoothstep(-.16, .0, at(p - vec2(.0, .03) * em))));
}
"""
