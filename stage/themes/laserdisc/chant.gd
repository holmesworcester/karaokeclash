extends Object
## The crowd's words in this theme, see core/crowd.gd. A hollow garland of 5-petal cherry blossoms tracing
## each letter's edge with an open transparent center, so singers' lyrics stay clearly readable right through
## the shout while the laserdisc light sweeps across the blossoms.

const FACE := "Kosugi"
const MOVE := "zoom"
const ROOM := 0.35
const PAINT := """
// Signed distance to a 5-petal cherry blossom with classic sakura tip notches.
float sakura(vec2 u, float radius, float ang) {
	float c = cos(ang), s = sin(ang);
	u = mat2(vec2(c, -s), vec2(s, c)) * u;
	float r = length(u);
	float a = atan(u.y, u.x);
	float lobe = .66 + .34 * cos(5. * a) - .10 * pow(max(0., cos(5. * a)), 6.);
	return r - radius * lobe;
}
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float wiped = smoothstep(-.08, .08, age * 6. - .35 - (q.x + reach.x));
	// Place individual cherry blossoms strictly along the letter outline, leaving the interior 100% open.
	float step_sz = .066;
	vec2 g = q / step_sz;
	float row_id = floor(g.y);
	g.x += .5 * mod(row_id, 2.);
	vec2 cell = floor(g);
	vec2 center_q = (cell + .5 - vec2(.5 * mod(row_id, 2.), 0.)) * step_sz;
	vec2 bq = center_q + vec2(h1(cell + 2.1 + seed) - .5, h1(cell + 8.3 + seed) - .5) * .20 * step_sz;
	float bd = at(p_of(bq));
	vec4 out_c = vec4(0.);
	if (bd > -.022 && bd < .040) {
		vec2 loc = (q - bq) / step_sz;
		float spin = h1(cell + 4.7) * 6.2832 + age * (2.4 * (h1(cell + 6.2) - .5));
		float rad = mix(.34, .46, h1(cell + 1.9)) * (1. + .16 * hit);
		float sd = sakura(loc, rad, spin);
		float fl = smoothstep(.04, -.04, sd);
		float rim_fl = smoothstep(.08, -.005, sd) * .48;
		float r = length(loc) / max(rad, .01);
		vec3 sakura_c = mix(vec3(.94, .22, .48), vec3(1., .82, .91), smoothstep(.16, .88, r));
		vec3 gold_c = mix(vec3(.96, .42, .54), vec3(1., .93, .58), smoothstep(.16, .88, r));
		vec3 petal = mix(sakura_c, gold_c, wiped * .65);
		petal = mix(petal, vec3(1., .88, .30), smoothstep(.30, .05, r) * .92);
		petal += .18 * hit;
		out_c = over(vec4(petal, fl * .86), vec4(.24, .02, .10, rim_fl * .82));
	}
	// Fine crisp hollow rim connecting the blossom wreath so the shout reads instantly from across the room.
	vec3 wire_c = mix(vec3(1., .93, .96), vec3(1., .92, .52), wiped);
	out_c = over(out_c, vec4(wire_c, .78 * line(d, .009)));
	out_c = over(out_c, vec4(.20, .02, .08, .40 * line(d, .016)));
	return out_c;
}
"""
