extends Object
## The crowd's words in this theme, see core/crowd.gd: the head of the site, in dots of the same size.

const MOVE := "stamp"
const ROOM := 0.4
const LOWER := true
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float dot_ = whole.y / 270.;
	vec2 c = (floor(p / dot_) + .5) * dot_;
	float letter = step(0., at(c));
	float cast = step(0., at(c - vec2(.045 * em)));
	float plate = step(-.105, at(c));
	vec3 own = tone(c);
	vec3 bar = own * .62;
	vec4 o = vec4(mix(vec3(1.), own, .35 * (1. - hot)) , letter);
	o = over(o, vec4(0., 0., 0., cast));
	o = over(o, vec4(bar, plate));
	return over(o, vec4(0., 0., 0., step(-.105, at(c - vec2(.04 * em)))));
}
"""
