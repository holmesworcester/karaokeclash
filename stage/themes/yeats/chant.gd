extends Object
## The crowd's words in this theme, see core/crowd.gd.

const MOVE := "bend"
const TRACK := 0.05
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec2 s = vec2(q.x * .88 + q.y * .47, q.y * .88 - q.x * .47);
	float hair = rough(vec2(s.x * 4., s.y * 46.));
	float stroke = rough(vec2(s.x * 3. + 20., s.y * 13.));
	vec3 k = mix(vec3(.96, .90, .74), vec3(1., .74, .18), smoothstep(.52, .60, stroke));
	k = mix(k, vec3(.88, .20, .12), smoothstep(.62, .68, rough(vec2(s.x * 4. + 9., s.y * 11.))));
	k *= .80 + .42 * hair;
	float rag = d + .030 * (hair - .5);
	vec4 c = vec4(k + .4 * hit, cover(rag));
	return over(c, vec4(vec3(.09, .06, .08) + .06 * hair, cover(rag + .046)));
}
"""
