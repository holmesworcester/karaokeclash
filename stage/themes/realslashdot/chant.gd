extends Object
## The crowd's words in this theme, see core/crowd.gd: a headline on a bar of its own, in whole dots.

const FACE := "LiberationSansBold"
const MOVE := "type"
const SIZE := 0.94
const ROOM := 0.3
const LOWER := true
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float dot_ = whole.y / 270.;
	vec2 c = (floor(p / dot_) + .5) * dot_;
	vec4 o = vec4(1., 1., 1., step(0., at(c)));
	return over(o, vec4(tone(c) * .62, step(-.105, at(c))));
}
"""
