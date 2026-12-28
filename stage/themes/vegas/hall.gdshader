shader_type spatial;
render_mode unshaded, shadows_disabled, depth_draw_always;
stencil_mode read, compare_equal, 1;
// Everything solid. UV2.x says what it is made of: see the list in halls.gd.
#include "res://themes/vegas/pane.gdshaderinc"
uniform sampler2D scrolls : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rounds : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D glass : filter_linear_mipmap, repeat_enable;
uniform sampler2D street : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D clouds : filter_linear_mipmap, repeat_enable;
uniform sampler2D symbols : filter_linear_mipmap, repeat_enable;
uniform sampler2D light : filter_linear;   // The halls' floors from above: lamplight, neon, and what nothing shades.
uniform float own;          // How far everything takes on the color.
uniform vec3 shadow;        // What its shadows lean to: dark gold is brown, not olive.
varying vec3 at;            // In the hall, z from 0 to -32.
varying vec3 ray;
varying vec3 way;
varying flat vec2 kind;
varying vec2 face;          // UV, for functions.
varying flat float lot;     // A number of its own for each machine and card.
varying flat int hall;      // 0 slots, 1 canal, 2 cards, 3 court, 4 pyramid.
varying flat float mirrored;
uniform float swirl;        // How far the cards have whirled.
uniform float prize;        // What all reels and cards show when a line was that good.

float h1(float n) { return fract(sin(n * 91.3) * 43758.5); }

void vertex() {
	at = VERTEX;
	kind = UV2;
	way = NORMAL;
	face = UV;
	vec3 spot = VERTEX;
	int is = int(kind.x + .5);
	if (is == 12) spot.xz += .05 * UV.x * vec2(sin(t * .9 + at.z), cos(t * .7 + at.x));
	if (kind.y == 3. && is != 3 && is != 2) spot = float_up(at, MODEL_MATRIX[3].z) + vec3(0., .05 * sin(t * .9 + floor(at.z / 8.) * 2.) + .012 * at.x * sin(t * 1.3), 0.);
	lot = h1(floor(-at.z / .82) + 57. * step(0., at.x) + 131. * step(5.6, abs(at.x)));
	if (is == 17) {           // A card on its way round the aisle.
		float a = kind.y * 6.2832 + swirl * (.7 + .5 * h1(kind.y));
		float b = swirl * 1.3 + kind.y * 40.;
		vec2 c = vec2(UV.x - .5, .5 - UV.y) * vec2(1.05 * NORMAL.z, 1.5);
		vec3 side = vec3(cos(a + b * .3), sin(a + b * .3), 0.);
		side = normalize(mix(side, vec3(1., 0., 0.), wonder));
		vec3 up = normalize(cross(side, vec3(.3 * sin(b), .3 * cos(b), 1.) * vec3(vec2(1. - wonder), 1.)) + vec3(0., 0., .8 * sin(b * .7) * (1. - wonder)));
		spot = vec3(cos(a) * 3.7, 3.0 + sin(a) * (1.9 + .3 * sin(b)), at.z + sin(b * .5)) + (side * c.x + up * c.y) * smoothstep(-1.2, -4., at.z + MODEL_MATRIX[3].z);
		way = cross(side, up) * NORMAL.z;
		lot = kind.y;
	}
	if (is == 18 || (is == 1 && kind.y == 9.)) spot = lowered(at);
	spot += MODEL_MATRIX[3].xyz;
	ray = spot - eye;
	hall = int(COLOR.a * 8. + .5);
	mirrored = step(4.5, float(hall));
	if (mirrored > .5) {      // Overhead: the same light, upside down.
		hall = 0;
		at.y = 9.8 - at.y;
		way.y = -way.y;
		ray.y = -ray.y;
	}
	vec3 v = seen(spot);
	POSITION = cast(v, PROJECTION_MATRIX);
}

// The sky that nobody painted. It is as far away as it looks.
vec3 heaven(vec3 d) {
	vec2 q = d.xy * 1.6 + vec2(t * .004, 0.);
	float milk = hump((q.y - .55 - q.x * .55) * 2.6);
	float dust = texture(clouds, q * .8).r * .6 + texture(clouds, q * 2.1).g * .4;
	vec3 c = mix(tone * .16, vec3(.02, .02, .07), .6) + mix(tone, vec3(1., .85, .95), .55) * milk * pow(dust, 2.2) * 1.1;
	vec2 g = q * 24.;
	float h = h1(dot(floor(g), vec2(1.7, 9.1)));
	vec2 star = fract(g) - .3 - .4 * vec2(h1(h * 7.), h1(h * 13.));
	return c + vec3(1., .97, .9) * smoothstep(.16 * h, 0., length(star)) * step(.55, h) * (.8 + .4 * sin(t * 2. + h * 90.));
}

vec3 sky(float across, float z, vec3 d) {
	float open = wonder * .34;             // Both halves of the painting slide into the walls.
	float off = abs(across - .5) - open;
	if (off < 0.) return heaven(d);
	across = .5 + sign(across - .5) * off;
	vec2 q = vec2(across * .8, z / 26.);
	float heap = texture(clouds, q).r;
	float wisp = texture(clouds, q * 3.1).g;
	float low = pow(abs(across - .5) * 2., 2.2);
	vec3 noon = mix(tone * .66, mix(tone, vec3(1.), .42), low);
	vec3 late = mix(mix(tone * .20, vec3(.09, .04, .20), .4), mix(tone, vec3(1., .52, .36), .45), low);
	float cloud = smoothstep(.50, .88, heap + (wisp - .5) * .3);
	noon = mix(noon, mix(tone, vec3(1.), .66), cloud * .75);
	late = mix(late, mix(tone * .46, mix(tone, vec3(1., .66, .46), .65), pow(low, .6)), cloud * .75);
	vec3 c = mix(noon, late, dusk);
	// The lamps behind the cornice give it away.
	c += mix(tone, WARM, .5) * exp(-(1. - abs(across - .5) * 2.) * 13.) * (.5 + .3 * cos(z * 3.1416)) * (.25 + .5 * dusk * power);
	float rim = step(.004, open) * smoothstep(.022, .012, off);
	return mix(c * mix(1., smoothstep(0., .12, off) * .6 + .4, step(.004, open)), WARM, rim);
}

vec3 front(vec2 uv, float bias) {
	vec3 m = textureLod(street, uv, bias).rgb;
	vec3 paint = mix(vec3(.93, .84, .70), mix(tone, vec3(1.), .45), smoothstep(.1, .4, m.b));
	paint = mix(paint, mix(other, vec3(.9, .75, .6), .6), smoothstep(.5, .7, m.b));
	paint = mix(paint, mix(tone, vec3(1., .9, .8), .7), smoothstep(.8, .97, m.b));
	float y = (1. - uv.y) * 6.5;
	vec3 day = mix(vec3(.80), tone, .35);
	vec3 night = mix(tone * .42, WARM * .95, .72 * hump((y - 2.4) / 1.7));
	float home = step(.38, h1(floor(uv.x * 32. / 1.6) + floor(y / 2.) * 17.));
	vec3 lamp = mix(vec3(1., .50, .22), vec3(1., .80, .48), smoothstep(.1, .9, fract(y / 2.05)));
	return paint * m.r * mix(day, night, dusk) + lamp * m.g * mix(.16, mix(.45, 1.15, home), dusk) * (y < 2.6 ? 1. : .85);
}

vec3 rug(sampler2D cloth, vec2 p, float bias) {
	vec3 m = texture(cloth, p, bias).rgb;
	vec3 c = mix(tone * .17, tone * .80, m.r);
	c = mix(c, other * .78, m.g);
	return mix(c, mix(tone, vec3(1., .88, .62), .72), m.b);
}

// What reaches a point of the hall: lamplight, neon, and whether furniture stands in the way.
vec3 lamps(vec3 p) {
	vec2 u = vec2((clamp(p.x / 20., -.49, .49) + .5 + float(hall)) / 5., clamp(-p.z / 32., .003, .997));
	vec3 l = texture(light, u).rgb;
	return l * l;
}

vec3 shine(vec3 l, vec3 p, float neon) {
	// Each machine throws its own color. The fountain throws moving water.
	vec3 dye = hall == 3 ? mix(tone, vec3(1.), .40) * (.35 + 1.5 * texture(clouds, (p.xz + p.y * .6) * .17 - vec2(0., t * .05)).b) * (.35 + .55 * sing + .35 * beat)
		: mix(tone, .55 + .45 * cos(p.z * .851 + sign(p.x) + vec3(0., 2.1, 4.2)), .5) * neon;
	vec3 c = WARM * l.r * (.65 + .55 * power) + dye * l.g;
	if (hall == 2 || hall == 4) {          // The chandelier.
		vec3 gap = p - vec3(0., 5., floor(p.z / 16.) * 16. + 8.);
		c += vec3(1., .86, .62) * wonder * 26. / (22. + dot(gap, gap));
	}
	return c;
}

// The bulbs along the aisle light what is beside them, and so does the count as it runs past.
float foot(float far) {
	float chase = .5 + .5 * sin(at.z * .5 - t * 3.);
	return hump((abs(at.x) - 2.2) * 1.7) * (.10 + .30 * power * chase + 1.3 * running * hump((far - run) / (1. + .22 * run)));
}

vec3 lit(vec3 paint, vec3 n, float neon) {
	vec3 l = lamps(at + n * .7);           // From a step in front of it, so that every side has its own light.
	float up = n.y * .5 + .5;
	float open = hall == 1 ? 1. : hall == 3 ? smoothstep(7., 5.5, abs(at.x)) : 0.;
	float key = max(0., dot(n, vec3(-sign(at.x) * .55, .45, .70)));
	vec3 c = mix(tone, vec3(1.), .25) * (.10 + .10 * power) * (.5 + .5 * up);
	c += open * mix(mix(vec3(1., .97, .92), tone, .25) * (.58 * up + .42 * key), tone * .20 * up, dusk);
	c += shine(l, at, neon) * mix(1., .25, clamp(at.y * .16, 0., 1.));
	return paint * c * mix(.35 + .65 * l.b, 1., smoothstep(0., .9, at.y));
}

vec3 metal(vec3 paint, vec3 n, vec3 eye_ray, float neon) {
	vec3 r = reflect(eye_ray, n);
	vec3 l = lamps(at + r * 1.8);
	float band = smoothstep(-.7, .7, sin(r.y * 5. + r.x * 3. + 1.)) * .6 + .4 * smoothstep(.2, .9, r.y);
	return paint * (mix(vec3(.16, .09, .06), vec3(1., .90, .70), band) * (.42 + .34 * power) + (WARM * l.r + mix(tone, WARM, .6) * l.g * neon) * (.35 + band))
		+ vec3(1., .92, .75) * (.7 * pow(max(0., r.y), 14.) + .8 * l.r * pow(band, 6.));
}

vec3 card(float line) {
	if (fract(lot * 7.) < .42) return mix(rug(rounds, face * vec2(.62, .9), 0.), vec3(1., .93, .8), line);
	vec2 u = (face - .5) * vec2(1.25, 1.79) + .5;
	float inside = step(max(abs(u.x - .5), abs(u.y - .5)), .48);
	float pick = wonder > .3 ? prize : floor(fract(lot * 13.) * 8.);
	vec3 art = textureLod(symbols, vec2((pick + clamp(u.x, .02, .98)) / 8., clamp(u.y, .02, .98)), 0.).rgb;
	vec2 v = face.y < .5 ? face : 1. - face;          // The small ones in two corners.
	v = (v - vec2(.09, .06)) * vec2(1.05, 1.5) / .2;
	if (max(abs(v.x - .5), abs(v.y - .5)) < .48) art = textureLod(symbols, vec2((pick + clamp(v.x, .02, .98)) / 8., v.y), 1.).rgb;
	else if (inside < .5) art = vec3(1., .96, .86);
	return mix(art, tone * .8, line) * mix(vec3(1.), tone, .22);
}

void fragment() {
	vec2 f = (SCREEN_UV - pane.xy) / pane.zw;
	float far = length(ray);
	vec3 r = ray / far;
	vec3 n = normalize(way);
	float extra = joy(far);
	float neon = power * (.86 + .14 * beat) + extra;
	int is = int(kind.x + .5);
	vec3 c = COLOR.rgb;
	float keep = .12;
	if (is == 0) {          // Paint and plaster. 1 is striped cloth, 2 is felt.
		if (kind.y == 1.) c = mix(vec3(.96, .92, .84), tone * .9, step(.5, fract(UV.x * 5.)));
		if (kind.y == 2.) c = mix(tone, vec3(.05, .3, .2), .3);
		c = lit(c, n, neon);
		if (kind.y == 4.) {     // The end wall, in the light of its own bulbs, which run around it.
			vec2 q = vec2(at.x / 3.9, max(0., at.y - 2.4) / 2.1);
			float ring = max(0., length(q) - 1.);
			float a = atan(q.y, q.x);
			float beam = smoothstep(-.3, .3, cos(a * 26.)) * step(.02, q.y) * smoothstep(.25, .3, ring);
			c *= .45 + .25 * beam;
			c += COLOR.rgb * WARM * (.55 + .45 * sin(a * 5. - t * 5.)) * (.35 + .8 * min(neon, 1.2)) * mix(.1, 1., smoothstep(2., 11., far)) * exp(-ring * 3.4);
		}
		if (kind.y == 5.) {     // A mural of hills that nobody can walk to.
			c = mix(mix(tone * .55, mix(tone, vec3(1.), .5), smoothstep(5.2, 1.5, at.y)), mix(tone * .25, WARM, smoothstep(4.5, 1., at.y) * .6), dusk);
			for (int k = 0; k < 3; k++) {
				float top = 2.7 - .65 * float(k) + 1.1 * (texture(clouds, vec2(at.z / (34. - 8. * float(k)), .2 + .3 * float(k))).r - .5);
				c = mix(c, mix(tone * .62, vec3(.16, .30, .20), .25 + .25 * float(k)) * (1. - .22 * float(k)) * mix(1., .55, dusk), smoothstep(top + .02, top - .02, at.y));
			}
			c *= .30 + 1.1 * lamps(at + n * .7).r;
		}
		if (kind.y == 6.) {     // The mirror's own way out: arch in arch in arch.
			vec2 q = vec2(at.x / 3.9, (9.8 - at.y) / 4.5);
			float deep = log(max(length(q), .02)) * 2.2 + t * .25;
			c = haze() * (.10 + .32 * smoothstep(.10, .03, abs(fract(deep) - .5)));
		}
	} else if (is == 1) {   // Gold.
		c = metal(c, n, r, neon);
		keep = .75;
	} else if (is == 2) {   // Neon.
		c = mix(tone, vec3(1.), .25 + .35 * clamp(neon - .5, 0., 1.)) * (.40 + .62 * min(neon, 1.3));
	} else if (is == 3) {   // Reels.
		vec2 u = vec2(UV.x * 3., UV.y * 1.7);
		float col = floor(u.x);
		float slot = t * .16 + lot * 9. + col * .13;
		float spin = floor(slot) + smoothstep(.72, 1., fract(slot));
		float win = smoothstep(.25, .6, extra);
		u.y -= mix(spin * 3., t * (5. + col), win) + lot * 8.;
		float pick = floor(h1(floor(u.y) + col * 7. + floor(lot * 40.)) * 8.);
		if (wonder > .3) {   // All of them agree.
			u.y = UV.y * 1.7 - .35;
			pick = prize;
		}
		vec2 g = vec2(3. / 8., 1.7);
		c = textureGrad(symbols, vec2((pick + clamp(fract(u.x), .02, .98)) / 8., fract(u.y)), dFdx(UV) * g, dFdy(UV) * g).rgb;
		c *= mix(vec3(1.), mix(tone, vec3(1.), .55), .6) * (1. - .75 * pow(abs(UV.y - .5) * 2., 3.));
		c *= smoothstep(0., .06, min(fract(u.x), 1. - fract(u.x))) * (.42 + .44 * power + .5 * extra + .3 * wonder * beat);
		keep = .8;
	} else if (is == 4 || is == 5) {   // Carpet.
		c = is == 4 ? rug(scrolls, at.xz / 3.6, 0.) : rug(rounds, at.xz / 4.4, 0.);
		vec3 l = lamps(at);
		c *= (mix(tone, vec3(1.), .5) * (.17 + .13 * power + .4 * extra) + shine(l, at, neon) * 1.5 + WARM * foot(far)) * (.3 + .7 * l.b);
		keep = .72;
	} else if (is == 6) {   // Water: the street upside down, or the pool of the great fountain.
		vec2 q = at.xz * .16;
		vec2 swell = vec2(texture(clouds, q + vec2(t * .013, t * .02)).b, texture(clouds, q.yx * 1.3 - vec2(t * .017, 0.)).b) - .5;
		vec3 up = reflect(r, normalize(vec3(swell.x * .13, 1., swell.y * .05)));
		up.y = abs(up.y) + .001;
		if (kind.y == 1.) {
			float d = length(at.xz + vec2(0., 16.));
			float spokes = .6 + .4 * cos(atan(at.x, at.z + 16.) * 28.);
			float rings = 1.3 * hump(d - .6) + hump((d - 2.2) * 2.2) + hump((d - 5.) * 1.8) * spokes;
			float ripple = .5 + .5 * sin(d * 8. - t * 6. + swell.x * 5.);
			c = tone * .10 + mix(tone, vec3(1.), .45) * (rings * (.35 + .5 * sing + .3 * beat) * (.6 + .6 * ripple) + .18 * smoothstep(.15, .5, swell.x + swell.y));
			c += sky(clamp((at.x + up.x * 11. / up.y) / 14.4 + .5, .02, .98), at.z + up.z * 11. / up.y, up) * .30 * pow(1. - max(0., -r.y), 2.);
		} else {
			float go = (sign(up.x) * 5.6 - at.x) / (abs(up.x) < .001 ? .001 : up.x);
			vec2 hit = vec2(at.z + up.z * go, up.y * go);
			float roof = 9. / up.y;
			vec3 above = sky(clamp((at.x + up.x * roof) / 12.3 + .5, .02, .98), at.z + up.z * roof, up);
			c = mix(above, front(vec2(hit.x / 32. * sign(up.x), 1. - hit.y / 6.5), 2.2 + go * .08), smoothstep(6.5, 6.3, hit.y));
			c = mix(tone * .12, c, .30 + .70 * pow(1. - max(0., -r.y), 2.5)) + mix(tone, vec3(1.), .4) * .22 * smoothstep(.2, .6, swell.x + swell.y);
			c += WARM * (lamps(vec3(at.x * 1.5 + swell.x * 2., 0., at.z - 1.5)).r * smoothstep(-.1, .3, swell.y) * (.35 + .5 * power) + foot(far));
		}
		c += mix(tone, WARM, .5) * extra * .25;
		keep = .5;
	} else if (is == 7) {   // House fronts.
		vec2 u = vec2(at.z / 32. * kind.y, 1. - at.y / 6.5);
		c = mix(front(u, 0.), front(u, 3.), smoothstep(14., 40., far));
		vec3 l = lamps(at + n * 1.6);
		c *= mix(1., .45 + 1.2 * l.r * hump((at.y - 2.6) * .5), dusk) * (1. + .5 * extra);
		keep = .5;
	} else if (is == 8) {
		c = sky(UV.x, at.z, r);
		keep = mix(.45, .8, max(dusk, wonder));
	} else if (is == 9) {   // Coffers with a lit rim and a dim mirror in each.
		vec2 p = fract(at.xz / vec2(3.8, 3.2) + vec2(.5, 0.)) - .5;
		float edge = .5 - max(abs(p.x), abs(p.y));
		float in_ = smoothstep(.075, .095, edge);
		c = mix(tone * .07, tone * (.08 + .66 * neon * exp(-(edge - .09) * 14.)), in_);
		vec2 q = at.xz + r.xz * (at.y / max(.05, r.y));
		c += rug(scrolls, q / 3.6, 2.5) * .20 * smoothstep(.2, .22, edge);
	} else if (is == 10) {  // Glass flowers.
		vec3 m = texture(glass, at.xz / 5.2).rgb;
		vec3 dye = mix(mix(tone * .8, mix(tone, vec3(1.), .4), smoothstep(.2, .5, m.g)), mix(other, tone, .3), smoothstep(.78, .84, m.g));
		c = dye * m.r * (.34 + .45 * neon + .16 * sin(t * .8 + m.g * 20.)) + mix(dye, vec3(1.), .4) * m.b * .28 + tone * .03;
		keep = .6;
	} else if (is == 11) {  // Polished marble. Lamps leave long wet streaks on it.
		vec2 tile = floor(at.xz / 1.1);
		float dark = mod(tile.x + tile.y, 2.);
		float vein = texture(clouds, at.xz * .21 + tile * .37).g;
		vec3 stone = mix(vec3(.80, .73, .64), mix(tone * .5, vec3(.3), .3), dark) * (.7 + .5 * vein);
		vec3 up = vec3(r.x, -r.y, r.z);
		float wide = hall == 3 ? 14.4 : 12.3;
		float roof = 9. / max(.05, up.y);
		vec3 wet = shine(lamps(at + up * min(3. / max(.05, up.y), 14.) + vec3(vein - .5, 0., 0.)), at, neon);
		c = lit(stone, vec3(0., 1., 0.), neon) * .8 + sky(clamp((at.x + up.x * roof) / wide + .5, .02, .98), at.z + up.z * roof, up) * .28 * (1. - max(0., up.y)) * smoothstep(wide * .5, wide * .4, abs(at.x));
		c += wet * wet * .55 + stone * WARM * foot(far);
		keep = .3;
	} else if (is == 12) {  // Leaves.
		vec2 q = vec2(UV.x * 4. + at.z * .9, at.y * 1.4);
		float leaf = .5 * texture(clouds, q).b + .5 * texture(clouds, q * 1.7 + .3).b;
		c = lit(mix(c, tone * .6, .4) * (.62 + .76 * leaf), normalize(n + (leaf - .5) * .6), neon) * 1.2;
		keep = .4;
	} else if (is == 13) {  // Lamps with a shade.
		float blink = kind.y == 2. ? .55 + .45 * smoothstep(-.2, .2, sin(t * (1. + 7. * clamp(extra, 0., 1.)) + lot * 40.)) : 1.;
		if (kind.y == 1.) c = mix(c, vec3(1., .95, .8), smoothstep(-.2, .2, sin(atan(UV.y - 1.1, UV.x - .5) * 14. + t * .6)) * .7);
		c = mix(c, mix(tone, vec3(1.), .3), .45) * (.36 + .48 * power * blink + .30 * min(extra, .8)) * (.55 + .60 * abs(dot(n, r)));
		keep = .7;
	} else if (is == 14) {  // The pyramid's slopes: floor over floor of rooms, and a line of light along each.
		float deck = at.y / 1.18;
		float line = fract(deck);
		float soft = fwidth(deck) * 1.2;
		float tube = smoothstep(.09 + soft, .03, abs(line - .5) * .9) * smoothstep(.7, .1, soft);
		vec2 room = vec2(floor(at.z / 1.6), floor(deck));
		float lamp = step(.62, h1(room.x * 3.1 + room.y * 17. + sign(at.x) * 5.)) * step(.62, line) * step(line, .95) * step(.25, fract(at.z / 1.6));
		float climb = .5 + .5 * sin(room.y * .9 - t * 1.6);
		c = tone * (.06 + .16 * at.y / 13.) + mix(tone, vec3(1.), .3) * tube * (.20 + .5 * neon * climb) + WARM * lamp * .40 * (.4 + .6 * dusk) * smoothstep(.5, .1, soft);
		c += tone * .5 * shine(lamps(at + n), at, neon) * exp(-at.y * .3);
	} else if (is == 15) {  // Drapes.
		float fold = sin(at.z * 6.5 + .8 * sin(at.z * 1.7)) * .5 + .5;
		c = mix(c, tone * .6, .6) * (.12 + .5 * fold) * (.25 + .6 * neon * exp(-(5. - at.y) * .7) + 1.6 * shine(lamps(at + n * 1.8), at, neon) * exp(-at.y * .4));
	} else if (is == 17) {  // A card: a picture on one side, the carpet on the other.
		vec2 p = abs(UV - .5) * vec2(1.05, 1.5);
		float edge = length(max(p - vec2(.435, .66), 0.)) - .09;
		c = card(smoothstep(.012, .0, abs(edge + .06) - .008));
		c *= (.26 + .20 * power + .44 * abs(n.z) + .22 * min(extra, 1.) + .2 * wonder) * (1. - .64 * hushed(f));
		keep = .7;
	} else if (is == 18) {  // Crystal: strings of beads, and now and then one of them flashes.
		float d = length(vec2(at.x, mod(at.z, 16.) - 8.));
		vec2 u = vec2(UV.x * (d < 1. ? 28. : 84.), (at.y - sign(n.y) * d) * 5.);     // Along the string, whichever way it hangs.
		vec2 bead = floor(u);
		float round_ = smoothstep(.55, .1, length(fract(u) - .5));
		float h = h1(bead.x * 1.7 + bead.y * 31.);
		float spark = pow(.5 + .5 * sin(h * 60. + t * (1.5 + h) + dot(r, n) * 14.), 12.);
		c = mix(tone, vec3(1., .94, .82), .55) * (.16 + .42 * round_ + .30 * abs(dot(n, r)) + 2.6 * spark * round_);
		keep = .7;
	} else {                // Rock and lava.
		float gully = texture(clouds, vec2(UV.x * 3., at.y * .10)).g * .7 + texture(clouds, vec2(UV.x * 5., at.y * .5)).g * .3;
		float u = UV.x * 7. + .5 * (texture(clouds, vec2(.3, at.y * .16)).g - .5);
		float stream = smoothstep(.20, .04, abs(fract(u) - .5)) * smoothstep(0., .8, at.y - 1.8 * h1(floor(u)));
		float hot = stream * (.35 + .65 * texture(clouds, vec2(UV.x * 7., at.y * .3 + t * .05)).r) + smoothstep(2.7, 3., at.y) * .8;
		c = lit(c * (.55 + .7 * gully), n, neon) * 1.4 + vec3(1., .36 + .3 * hot, .07 + .12 * hot) * hot * (.55 + .45 * power + .8 * extra);
		keep = .8;
	}
	c *= 1. - .30 * mirrored;
	c *= 1. + .3 * extra;
	c = mix(c * min(1., 1.15 / max(c.r, max(c.g, c.b))), haze(), mist(far));   // Gold never burns out to yellow.
	c = mix(c, tone * .15 + c * .26, quiet(f) * .82);
	// Dark places take the mic's color, and what lamps light stays warm.
	float bright = clamp(dot(c, vec3(.34, .46, .20)), 0., 1.2);
	vec3 duo = bright < .4 ? mix(tone * .07, tone * .74, bright * 2.5) : mix(tone * .74, mix(tone, vec3(1., .93, .80), .6), (bright - .4) / .6);
	c = mix(c, duo, own * (1. - keep));
	c *= mix(shadow, vec3(1.), smoothstep(.1, .75, bright));
	ALBEDO = pow(max(c, vec3(0.)), vec3(2.2));
	ALPHA = 1.;                // Only what is blended may ask the stencil.
}
