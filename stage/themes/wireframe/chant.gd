extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "zoom"
const SIZE := 1.15
const TRACK := 0.05
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 k = tone(p);
	float scan = .72 + .28 * sin(p.y * 2.1);
	float beam = max(line(d - .008, .016), .75 * cover(d) * step(.5, fract(q.y * 22.)) * .55);
	// The same letters further back.
	float back = 0.;
	for (int n = 1; n < 5; n++) back = max(back, (.85 - .14 * float(n)) * line(at(p + vec2(.035, -.045) * float(n) * em), .008));
	vec4 c = vec4(mix(k, vec3(1.), .55 + .4 * hit) * scan, beam);
	c = over(c, vec4(k * .10, .92 * cover(d + .012)));
	c = over(c, vec4(k * .85 * scan, back));
	return over(c, vec4(k * .03, .85 * smoothstep(-.15, -.05, max(d, at(p + vec2(.12, -.15) * em)))));
}
"""
