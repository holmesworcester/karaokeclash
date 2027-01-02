extends Object
## The crowd's words in this theme, see core/crowd.gd: a candy marquee, cream letters standing off a
## raspberry side, with bulbs that chase round to the beat.

const FACE := "AlfaSlabOne"
const MOVE := "dance"
const TRACK := 0.04
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 side = solid(p, vec2(.07, .09), .035);
	vec4 c = vec4(mix(vec3(1., .96, .86), vec3(1., .82, .24), hot * (1. - high(q))), cover(d));
	vec2 cell;
	float bulb = lamp(q, .085, .045, .2, cell);
	float on = step(.5, fract((cell.x + cell.y) / 3. - beat * .66));
	c.rgb = mix(c.rgb, mix(vec3(.85, .45, .12), vec3(1.), on), smoothstep(.15, .4, bulb) * cover(d));
	c = over(c, vec4(.95, .32, .60, cover(d + .045)));
	c = over(c, vec4(.55, .10, .38, side.x));
	return over(c, vec4(.14, .03, .05, cover(d + .075)));
}
"""
