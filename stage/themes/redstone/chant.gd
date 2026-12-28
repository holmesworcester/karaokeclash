extends Object
## The crowd's words in this theme, see core/crowd.gd:
## Chunky 3D-extruded Minecraft Redstone Lamp & Glowstone blocks dropping in from above, rimmed
## in blazing Redstone Dust crimson and dark Polished Deepslate.

const FACE := "Silkscreen"
const MOVE := "drop"
const SIZE := 1.04
const ROOM := 0.55
const TRACK := 0.04
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	// Quantize into crisp Minecraft Redstone Lamp blocks!
	float blk = .072;
	vec2 g = q / blk;
	vec2 id = floor(g);
	vec2 f = fract(g);
	vec2 center = (id + .5) * blk;
	float inside = at(p_of(center));
	// 3D voxel extrusion down-right (deepslate block sides).
	vec2 side = solid(p_of(center), vec2(.065, .075), .015);
	// Redstone Lamp lattice mortar inside each block!
	float border = max(step(f.x, .10) + step(.90, f.x), step(f.y, .10) + step(.90, f.y));
	float cross_bar = step(abs(f.x - .5) + abs(f.y - .5), .56) * step(.44, abs(f.x - .5) + abs(f.y - .5));
	float wood = clamp(border + cross_bar * .65, 0., 1.);
	float grain = .88 + .12 * h1(floor(g * 4.));

	// Face: blazing Redstone Lamp amber-gold + Glowstone white-gold core on hit, crimson redstone border!
	vec3 lamp_core = mix(vec3(.96, .70, .20), vec3(1.0, .95, .64), clamp(hot * .75 + hit * .6 + (1. - length(f - .5) * 1.4) * .45, 0., 1.));
	vec3 lamp_wood = vec3(.42, .22, .08);
	vec3 face_col = mix(lamp_core, lamp_wood, wood * .68) * grain;

	// Outer rim: glowing Redstone Dust crimson blocks!
	float rim_on = step(-.052, inside) * (1. - step(0., inside));
	float dust_pulse = .72 + .28 * sin(beat * 6.283 + (id.x + id.y) * .7);
	vec3 red_col = mix(vec3(.65, .06, .04), vec3(1.0, .22, .08), dust_pulse * (.6 + .4 * hot)) * (1. - .35 * border);

	// 3D extruded deepslate block side!
	vec3 slate = mix(vec3(.13, .14, .18), vec3(.06, .07, .10), side.y) * (1. - .28 * border);

	vec4 c_face = vec4(face_col, step(0., inside));
	vec4 c_rim  = vec4(red_col, rim_on);
	vec4 c_side = vec4(slate, side.x * .95);
	return over(c_face, over(c_rim, c_side));
}
"""
