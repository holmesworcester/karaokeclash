extends Object
## The crowd's words in this theme, see core/crowd.gd: decorative type from the gallery, on the coarse grid of the time.

const MOVE := "wave"
const FACE := "LiberationSansBold"
const ROOM := 0.3
const TRACK := 0.03
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float dot_ = max(1., floor(whole.y / 540. + .5));
	p = (floor(p / dot_) + .5) * dot_;
	q = (p - mid) / em;
	d = at(p);
	float down = floor((1. - high(q)) * 12.) / 12.;
	vec3 fill = down < .5 ? mix(vec3(1., 1., .35), vec3(1., .55, .05), down * 2.) : mix(vec3(1., .55, .05), vec3(.93, .08, .35), down * 2. - 1.);
	vec4 c = vec4(mix(fill, vec3(1.), .6 * hit), step(0., d));
	c = over(c, vec4(vec3(.10, .0, .25), step(-.018, d)));
	vec2 s = solid(p, vec2(.10, .13), .018);
	c = over(c, vec4(mix(vec3(.45, .28, .86), vec3(.16, .06, .42), s.y), s.x));
	return over(c, vec4(vec3(.03, .0, .08), step(-.045, d)));
}
"""
