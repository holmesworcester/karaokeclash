extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "bend"
const TRACK := 0.035
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float k = floor(-d / .034);
	vec3 s = k < 1. ? vec3(1., .96, .86) : k < 2. ? vec3(.98, .71, .20) : k < 3. ? vec3(.94, .43, .16) : k < 4. ? vec3(.80, .20, .17) : vec3(.35, .12, .12);
	vec4 c = vec4(vec3(.10, .07, .07), cover(d));
	return over(c, vec4(s, cover(d + .168)));
}
"""
