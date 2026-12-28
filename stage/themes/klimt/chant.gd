extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "wave"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 g = q * 5.; vec2 i = floor(g); vec2 f = fract(g) - .5; float pick = h1(i + 2.);
	vec3 leaf = mix(vec3(.86, .56, .12), vec3(1., .88, .44), rough(q * 14.) * .8 + .25 * high(q));
	float r = length(f); float a = atan(f.y, f.x);
	float coil = smoothstep(.22, .10, abs(fract(r * 4. - a / 6.2832) - .5)) * step(r, .47);
	vec3 k = leaf; vec3 ink = vec3(.22, .08, .05);
	if (pick < .40) k = mix(leaf, ink, coil);
	else if (pick < .60) k = mix(leaf, r < .15 ? ink : r < .27 ? vec3(.98, .96, .88) : vec3(.10, .22, .58), step(r, .40));
	else if (pick < .80) k = mix(leaf, mod(floor((f.x + .5) * 4.) + floor((f.y + .5) * 4.), 2.) < 1. ? ink : vec3(.98, .96, .88), step(max(abs(f.x), abs(f.y)), .44));
	else if (pick < .92) k = mix(leaf, vec3(.78, .12, .15), step(abs(f.x) + abs(f.y), .44));
	vec4 c = vec4(k + .4 * hit, cover(d - .020));
	c = over(c, vec4(vec3(1., .90, .52), cover(d)));
	c = over(c, vec4(ink, cover(d + .045)));
	return over(c, vec4(mix(vec3(.86, .60, .18), vec3(1., .90, .52), rough(q * 20.)), cover(d + .066)));
}
"""
