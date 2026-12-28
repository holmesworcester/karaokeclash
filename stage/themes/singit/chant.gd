extends Object
## The crowd stamps the words in the same orange, white and black as Howl.

const FACE := "Poppins"
const MOVE := "stamp"
const LOWER := true
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec3 orange = vec3(1., .25, .02);
	vec3 paper = mix(vec3(1.), tone(p), .14);
	vec4 c = vec4(mix(paper, orange, hot), cover(d));
	c = over(c, vec4(.045, .045, .055, cover(d + .045)));
	c = over(c, vec4(1., 1., 1., cover(d + .080)));
	return over(c, vec4(tone(p) * .35, cover(d + .108)));
}
"""
