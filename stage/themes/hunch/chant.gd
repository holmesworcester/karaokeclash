extends Object
## The crowd's words in this theme, see core/crowd.gd: our own capitals, ruled in pencil on a patch of correction
## paint and filled in with the color of whoever sings there.

const FACE := "Hunch"
const MOVE := "stamp"
const ROOM := 0.5
const TRACK := 0.03
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	d += .010 * (grain(q * 9.) - .5) + .006 * (grain(q * 34. + 5.) - .5);
	float hair = grain(vec2(q.x * 3., q.y * 70.));
	vec3 paint = tone(p) * (.90 + .12 * hair);
	paint *= 1. - .14 * line(d - .03, .018);
	vec4 lead = vec4(.17, .165, .185, max(line(d, .013), .55 * line(d + .016 * (grain(q * 2. + 9.) - .3), .006)) * (.80 + .2 * grain(p * .7)));
	vec4 c = over(lead, vec4(mix(vec3(.98, .97, .95), paint, step(.42 - .5 * hot, hair) * hot), cover(d)));
	float patch = smoothstep(-.150, -.128, d + .05 * (grain(vec2(q.x * 1.6, q.y * 26.)) - .5));
	return over(c, vec4(vec3(.980, .973, .953) - .035 * grain(vec2(q.x * 4., q.y * 60.)), .96 * patch));
}
"""
