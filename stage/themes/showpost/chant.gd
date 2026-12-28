extends Object
## The crowd's words in this theme, see core/crowd.gd: letters that are made of nothing but comments, row upon row,
## some moved in, as when everybody answers at once.

const FACE := "LinkSansBold"
const MOVE := "rise"
const ROOM := 0.35
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float r = floor(q.y * 22.);
	float x = q.x * 9. + 40. * h1(vec2(r, seed));
	float word = floor(x);
	float end = .45 + .45 * h1(vec2(word, r));
	float row = line(fract(q.y * 22.) / 22. - .5 / 22., .0095) * smoothstep(0., .05, fract(x)) * smoothstep(end + .05, end, fract(x));
	vec3 ink = tone(p) * .10 * (1. + 3. * hit);
	vec3 text = mix(tone(p), vec3(1.), .25 + .5 * hit) * (.45 + .4 * h1(vec2(r, word + 3.)));
	vec3 paper = mix(vec3(1.), tone(p), .06);
	vec4 c = vec4(mix(ink, text, row * cover(d - .035)), cover(d));
	return over(c, vec4(paper, .95 * smoothstep(-.15, -.08, d)));
}
"""
