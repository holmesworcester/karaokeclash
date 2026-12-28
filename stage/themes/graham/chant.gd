extends Object
## The crowd's words in this theme, see core/crowd.gd: the lettering of the buttons with its shadow on the upper left, and
## a button cut out around it, with the same gray light on one side and the same dark on the other.

const FACE := "ShopLabel"
const MOVE := "type"
const LOWER := true
const ROOM := 0.4
const TRACK := 0.045
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 face = vec3(.4, .4, .6);
	float shade = max(cover(d), cover(at(p + .055 * em)));
	vec3 c = mix(mix(face, vec3(.2), shade), vec3(1.), cover(d));
	float side = dot(slope(p), vec2(.55, .83));              // Which way the edge of the button faces.
	vec3 rim = mix(vec3(.8), vec3(.2), smoothstep(-.12, .12, side));
	c = mix(rim, c, max(cover(d + .115), shade));
	return vec4(c, cover(d + .17));
}
"""
