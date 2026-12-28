extends Object
## The crowd's words in this theme, see core/crowd.gd. A goal: plates of blue and orange with fire behind them.

const FACE := "SairaSemiCondensed"
const MOVE := "bend"
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float side = smoothstep(-.03, .03, q.x + q.y * .28);
	vec3 team = mix(vec3(.10, .48, 1.), vec3(1., .46, .06), side);
	float seam = smoothstep(.014, .006, abs(q.x + q.y * .28));
	vec3 face = mix(vec3(1.), team, .18 + .30 * step(.0, q.y - .02 - .28 * 0.)) ;
	face = mix(face, team * .5, seam);
	vec4 c = vec4(face, cover(d));
	c = over(c, vec4(team * .22, cover(d + .045)));
	float fire = exp(d * 13.) * (.55 + .75 * rough(vec2(q.x * 5., q.y * 3. + t * 5.)));
	return over(c, vec4(mix(team, vec3(1.), smoothstep(.55, 1.1, fire)), clamp(fire * 1.5, 0., 1.)));
}
"""
