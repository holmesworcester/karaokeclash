extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "drop"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float size = .046;
	vec2 g = q / size; g.x += .5 * mod(floor(g.y), 2.);
	vec2 i = floor(g); vec2 f = abs(fract(g) - .5);
	vec2 c0 = (i + .5 - vec2(.5 * mod(i.y, 2.), 0.)) * size;
	float there = at(p_of(c0)); float n = h1(i);
	vec3 k = there > .035 ? mix(vec3(.93, .62, .13), vec3(1., .86, .42), n) : there > -.004 ? mix(vec3(.70, .13, .09), vec3(.88, .26, .15), n)
		: there > -.060 ? mix(vec3(.90, .87, .78), vec3(1., .98, .92), n) : mix(vec3(.07, .13, .26), vec3(.12, .22, .38), n);
	k *= .86 + .22 * step(.5, h1(i + 5.)) + .5 * hit * step(.6, h1(i + floor(beat * 4.)));
	float stone = smoothstep(.47, .41, max(f.x, f.y) + .05 * (n - .5)) * step(-.115, there);
	return over(vec4(k, stone), vec4(.16, .13, .11, step(-.115, there)));
}
"""
