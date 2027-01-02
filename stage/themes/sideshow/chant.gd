extends Object
## The crowd's words in this theme, see core/crowd.gd: a license plate the size of the street, pressed out of one
## sheet of tin with a blow for each word, and screwed on where everybody can read it.

const FACE := "BarlowCondensed"
const MOVE := "stamp"
const SIZE := 0.86
const ROOM := 0.75
const TRACK := 0.03
const PAINT := """
float slab(vec2 q, vec2 half_, float r) { vec2 d = abs(q) - half_ + r; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r; }
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 half_ = reach + vec2(.30, .26);
	float edge = slab(q, half_, .16);
	float on = smoothstep(1., -1., edge * em);
	// Tin with a white film: beads of glass throw the light back, and a sheen runs over it.
	vec3 c = mix(vec3(.96, .97, .99), vec3(.80, .84, .90), smoothstep(-half_.y, half_.y, q.y));
	c -= .05 * step(.5, fract((q.x + q.y) * 16.)) * step(.5, fract((q.x - q.y) * 16.));
	float sheen = fract(t * .45) * 3. - 1.;
	c += .22 * exp(-pow((q.x / half_.x + q.y * .35 - sheen * 1.4) * 5., 2.));
	// A band of sunset across the head, a rolled rim and four screws.
	vec3 dusk = mix(vec3(.93, .10, .42), vec3(1., .62, .10), smoothstep(-half_.x, half_.x, q.x));
	c = mix(c, dusk, smoothstep(-half_.y + .20, -half_.y + .16, q.y));
	float rim = smoothstep(.030, .012, abs(edge + .055));
	c = mix(c, vec3(.10, .14, .42), rim);
	vec2 s = abs(q) - half_ + vec2(.24, .13);
	float screw = length(s);
	c = mix(c, vec3(.42, .44, .50) + .35 * step(0., s.x + s.y), smoothstep(.055, .045, screw));
	// The letters stand out of the tin: light on their upper edge, shade below, blue enamel on top.
	vec2 n = slope(p);
	float bank = smoothstep(-.050, .0, d) * (1. - smoothstep(.0, .035, d));
	c += bank * .55 * dot(normalize(n + .0001), normalize(vec2(-.4, -1.)));
	vec3 enamel = mix(vec3(.05, .10, .44), vec3(.95, .08, .36), hot);
	enamel += .20 * smoothstep(.0, .06, d) * smoothstep(.14, .06, d) * step(0., dot(n, vec2(-.4, -1.)));
	c = mix(c, enamel, cover(d - .010));
	vec4 plate = vec4(c, on);
	float shade = smoothstep(.16, -.10, slab(q - vec2(.05, .09), half_, .16));
	return over(plate, vec4(.01, .0, .03, .55 * shade));
}
"""
