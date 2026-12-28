extends Object
## The crowd's words in this theme, see core/crowd.gd: letters cut from every sheet in the drawer, and nibbled.

const FACE := "PaytoneOne"
const MOVE := "stamp"
const LOWER := true
const TRACK := 0.03
const PAINT := """
vec3 drawer(float n) {
	n = mod(n, 6.);
	return n < 1. ? vec3(.96, .22, .20) : n < 2. ? vec3(1., .76, .10) : n < 3. ? vec3(.10, .68, .64) : n < 4. ? vec3(1., .45, .62) : n < 5. ? vec3(.30, .66, .24) : vec3(1., .52, .12);
}
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	// Scraps of painted paper, each streaked its own way.
	vec2 s = cells(q * 1.55 + seed);
	float id = floor(s.y * 97.) + seed;
	float a = s.y * 9.;
	vec2 g = vec2(q.x * cos(a) + q.y * sin(a), q.y * cos(a) - q.x * sin(a));
	float hair = grain(vec2(g.x * 2.5, g.y * 62.)) * .6 + grain(vec2(g.x * 5. + 3., g.y * 24.)) * .4;
	vec3 k = drawer(id) * (.74 + .42 * hair);
	k = mix(k, vec3(1., .97, .90), step(.80, grain(vec2(g.x * 3. + 7., g.y * 40.))) * .75);
	k = mix(vec3(1., .98, .94), k, smoothstep(.012, .024, s.x));
	// A few round bites.
	vec2 cell = floor(q / .46), f = q / .46 - cell - .5;
	float r = .10 + .07 * h1(cell + seed);
	float bite = (length(f - (vec2(h1(cell + 3.), h1(cell + 8.)) - .5) * .5) - r) * .46;
	if (h1(cell * 1.7 + seed) > .42) bite = 1.;
	float solid = min(d, bite);
	vec4 c = vec4(k + .22 * hit, cover(solid));
	c = over(c, vec4(1., .985, .95, cover(min(d + .036, bite + .016))));
	vec2 fall = vec2(.035, .05) * em;
	float below = at(p - fall);
	return over(c, vec4(.10, .04, .10, .72 * smoothstep(-.10, .05, below)));
}
"""
