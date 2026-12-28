extends Object
## The crowd's words in this theme, see core/crowd.gd: cut from the striped curtains.

const MOVE := "swing"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float wave = q.x * 1.0 + .10 * sin(q.y * 5. + q.x * 2.) + .16 * q.y;
	float hair = rough(vec2(q.x * 60., q.y * 5.));
	float s = abs(fract(wave * 3.4 + .06 * hair) - .5);
	vec3 k = mix(vec3(1., .80, .16), vec3(1., .96, .84), smoothstep(.24, .27, s));
	k *= .90 + .20 * hair;
	float rag = d + .012 * (hair - .5);
	vec4 c = vec4(k + .3 * hit, cover(rag));
	c = over(c, vec4(vec3(.10, .06, .20), cover(rag + .052)));
	c = over(c, vec4(vec3(1., .96, .84), cover(rag + .072)));
	return over(c, vec4(vec3(.10, .06, .20), cover(rag + .088)));
}
"""
