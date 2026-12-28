extends RefCounted
## The colors of each window and the shaders that lay them on: flat ink for the print, a ramp of
## oils for the paint.

const PIGMENTS := [["ffc928", "1f49c9"], ["ee4a1e", "2350c4"], ["ffd23a", "56309c"], ["ffc834", "b3224c"]]   ## Warm, cool.
const COATS := [["1b1524", "7d7484", "f6efe0"], ["120c10", "55331f", "e8b878"], ["1a0d0c", "93401c", "f7c58c"], ["161a2c", "8d97a8", "fbf7ea"]]

## What both pictures of a thing have in common. `tint` holds sky, dark, light, sand and ink of each mic.
const MIX := """
uniform vec3 tint[20]; uniform vec3 pigment[8]; uniform sampler2D ramps : filter_linear, repeat_disable;
vec3 oil(vec3 c, float t) { return t < .5 ? c * (.22 + 1.56 * t) : mix(c, vec3(1., .98, .93), (t - .5) * 1.8); }
vec3 laid(vec4 s, int mic, int row) {
	vec3 c = textureLod(ramps, vec2(s.r * .98 + .01, (float(row) + .5) / 8.), 0.).rgb;
	float a = s.b * 2. - 1.;
	return a > 0. ? mix(c, oil(pigment[mic * 2], s.r), smoothstep(.12, .62, a)) : mix(c, oil(pigment[mic * 2 + 1], s.r), smoothstep(.12, .62, -a));
}
vec3 cut(vec3 plates, int mic, int base) {
	vec3 c = mix(mix(tint[mic * 5 + base], tint[mic * 5 + (base == 1 ? 0 : 1)], plates.g), tint[mic * 5 + 2], plates.b);
	return mix(c, tint[mic * 5 + 4], plates.r);
}
"""

const STRAND := """shader_type canvas_item;
uniform sampler2D sky_wood : filter_linear_mipmap, repeat_enable; uniform sampler2D sky_paint : filter_linear_mipmap, repeat_enable;
uniform sampler2D strand_wood : filter_linear_mipmap, repeat_enable; uniform sampler2D strand_paint : filter_linear_mipmap, repeat_enable;
uniform sampler2D folk_wood : filter_linear_mipmap, repeat_enable; uniform sampler2D folk_paint : filter_linear_mipmap, repeat_enable;
uniform int mics[4]; uniform vec4 ride[4]; uniform float beat;
""" + MIX + """
void fragment() {
	vec2 at = UV / own_px;
	vec3 pic = vec3(0.);
	for (int k = 0; k < own_count; k++) {
		vec4 r = own_rect[k];
		vec2 q = (at - r.xy) / r.w;
		if (q.x < 0. || q.y < 0. || q.y >= 1. || q.x * r.w >= r.z) continue;
		float wide = r.z / r.w;
		vec2 edge = min(q, vec2(wide, 1.) - q);
		q.x -= wide * .5;
		int mic = mics[k];
		float paint = ride[k].x, gone = ride[k].y, heat = own_heat[k];
		float lod = max(0., log2(864. / r.w) - .4);
		vec4 oils; vec3 wood;
		float smooth_;        // The paint without its ridges.
		if (q.y < .588) {
			vec2 uv = vec2(q.x / 3.5556 + .5, q.y / .6019);
			wood = cut(textureLod(sky_wood, uv, lod).rgb, mic, 0);
			oils = textureLod(sky_paint, uv, lod);
			smooth_ = textureLod(sky_paint, uv, lod + 3.).r;
		} else {
			vec2 uv;
			bool sea = q.y < .705;
			if (sea) {
				float swell = .5 + .5 * sin(beat * .7854 + q.x * 2.);
				uv = vec2(q.x / 3.5556 + gone * .012 + beat * .0012, (3. + (q.y - .585 + .006 * swell) / .1296 * 106.) / 396.);
			} else {
				float near = (q.y - .45) / .48;
				uv = vec2((q.x / near + gone) / 3.5556, (121. + (q.y - .69) / .31 * 266.) / 396.);
			}
			wood = cut(textureLod(strand_wood, uv, sea ? lod : lod + 1. - 2. * (q.y - .69)).rgb, mic, sea ? 1 : 3);
			oils = textureLod(strand_paint, uv, lod);
			smooth_ = textureLod(strand_paint, uv, lod + 3.).r;
		}
		float done = smoothstep(oils.a - .006, oils.a + .006, paint);
		// Once a bar a light runs out from the horizon over the ridges of the wet paint.
		float glint = length((q - vec2(.78, .565)) * vec2(1., 1.3)) - fract(beat * .25) * 2.3 + .15;
		glint = exp(-glint * glint * 14.) * paint * mix(.6, 1.6, smoothstep(.4, .62, q.y));
		vec3 c = laid(oils, mic, mic) + .16 * smoothstep(.05, 0., paint - oils.a) + max(0., oils.r - smooth_ + .02) * glint * vec3(1., .96, .86);
		c = mix(wood, c, done);
		if (q.y > .545 && q.y < .73) {
			// The people hop to the music, more when it is their singer's turn. Their feet stay put.
			float v = (q.y - .545) / .185;
			float hop = abs(sin(1.5708 * beat + (q.x + gone * .16) * 7.)) * (.02 + .07 * heat);
			v = 1. - (1. - v) / (1. + hop);
			vec2 uv = vec2((q.x + gone * .16) / 3.5556, v);
			vec4 a = textureLod(folk_wood, uv, lod), b = textureLod(folk_paint, uv, lod);
			c = mix(c, cut(a.rgb, mic, 0), a.a * (1. - smoothstep(.34, .44, paint)));
			c = mix(c, laid(b, mic, mic), b.a * smoothstep(b.r * .5 + .10, b.r * .5 + .16, paint));
		}
		// The printer's black rule, until paint runs over it.
		float rule = min(edge.x, edge.y) + .005 * (oils.r - .5);
		c = mix(c, tint[mic * 5 + 4], smoothstep(.0135, .011, rule) * (1. - done));
		pic = c * (.88 + .12 * heat);
		break;
	}
	COLOR = vec4(pic, 1.);
}"""

## Horses, from two sheets that match frame for frame. The vertex color carries: which mic, how much paint,
## what it is (0 a horse, .2 one on the handbill, .5 a reflection, 1 a rider of the host), and how solid.
const HORSE := """shader_type canvas_item;
uniform sampler2D in_paint : filter_linear_mipmap, repeat_disable; uniform vec4 box[4];
varying vec4 what; varying vec2 at;
""" + MIX + """
void vertex() { what = COLOR; at = (MODEL_MATRIX * vec4(VERTEX, 0., 1.)).xy; }
void fragment() {
	int mic = int(what.r * 4. + .5);
	vec2 f = (at - box[mic].xy) / box[mic].zw;
	vec4 a = texture(TEXTURE, UV), b = texture(in_paint, UV);
	vec3 silk = mix(tint[mic * 5], tint[mic * 5 + 2], .12);
	vec3 wood = mix(mix(tint[mic * 5 + 2], textureLod(ramps, vec2(.62, (float(mic) + 4.5) / 8.), 0.).rgb, a.g), silk, a.b);
	wood = mix(wood, tint[mic * 5 + 4], a.r);
	float mine = smoothstep(.62, .8, b.b);
	float lit = clamp(b.r * 1.45 - .12, 0., 1.);
	vec3 paint = mix(laid(vec4(lit, lit, min(b.b, .5), 1.), mic, mic + 4), textureLod(ramps, vec2(b.r * .72 + .30, (float(mic) + .5) / 8.), 0.).rgb, mine);
	float done = smoothstep(b.r * .55 + .10, b.r * .55 + .18, what.g);
	vec4 c = mix(vec4(wood, a.a), vec4(paint, b.a), done);
	if (what.b > .75) {
		// The host is only what light would touch.
		c = vec4(mix(tint[mic * 5 + 3], vec3(1., .99, .93), smoothstep(.12, .5, b.r)), b.a * smoothstep(.02, .30, b.r));
	} else if (what.b > .25) {
		c.a *= .55 * smoothstep(.1, .9, fract(at.y / box[mic].w * 58.)) ;
		c.rgb = mix(c.rgb, tint[mic * 5 + 1], .5);
	}
	bool inside = f == clamp(f, 0., 1.) || (what.b > .1 && what.b < .25);
	COLOR = vec4(c.rgb, inside ? c.a * what.a : 0.);
}"""

## A load of paint on its way from one end of the stroke to the other. The vertex color carries: mic and
## pigment (own, warm, cool, white), how much paint, how far along, and how solid.
const SLAP := """shader_type canvas_item;
uniform vec4 box[4];
varying vec4 what; varying vec2 at;
""" + MIX + """
void vertex() { what = COLOR; at = (MODEL_MATRIX * vec4(VERTEX, 0., 1.)).xy; }
void fragment() {
	int code = int(what.r * 16. + .5);
	int mic = code / 4, which = code % 4;
	vec2 f = (at - box[mic].xy) / box[mic].zw;
	vec4 s = texture(TEXTURE, UV);
	vec3 own = textureLod(ramps, vec2(s.r * .7 + .3, (float(mic) + .5) / 8.), 0.).rgb;
	vec3 c = which == 0 ? own : which == 3 ? mix(tint[mic * 5], vec3(1., .985, .93), smoothstep(.15, .5, s.r)) : oil(pigment[mic * 2 + which - 1], s.r);
	vec3 flat_ = which == 3 ? tint[mic * 5 + 2] : which == 0 ? tint[mic * 5] : pigment[mic * 2 + which - 1];
	c = mix(mix(flat_, tint[mic * 5 + 4], step(s.r, .40)), c, smoothstep(.2, .4, what.g));
	float drawn = smoothstep(0., .05, what.b * 1.1 - s.b) * smoothstep(0., .25, what.a * 1.25 + s.r - 1.);   // It goes as streaks.
	COLOR = vec4(c, f == clamp(f, 0., 1.) ? s.a * drawn : 0.);
}"""

static func tints(color: Color) -> PackedVector3Array:
	var h := color.ok_hsl_h
	var deep := h + (-0.02 if h < 0.33 else 0.02)
	var result := PackedVector3Array()
	for it in [Color.from_ok_hsl(h, 0.88, 0.52 if h > 0.33 or h < 0.12 else 0.66), Color.from_ok_hsl(deep, 0.85, 0.30 if h > 0.33 or h < 0.12 else 0.42),
			Color.from_ok_hsl(h, 0.9, 0.93), Color.from_ok_hsl(h, 0.85, 0.77), Color.from_ok_hsl(deep, 0.6, 0.055)]:
		result.append(Vector3(it.r, it.g, it.b))
	return result

static func pigments() -> PackedVector3Array:
	var result := PackedVector3Array()
	for pair in PIGMENTS:
		for code in pair:
			var c := Color.html(code)
			result.append(Vector3(c.r, c.g, c.b))
	return result

## Four rows of oils, from a mic's darkest shade to its lightest, and four of horses' coats.
static func ramps(colors: Array) -> ImageTexture:
	var picture := Image.create(64, 8, false, Image.FORMAT_RGBA8)
	for mic in 4:
		var h: float = colors[mic].ok_hsl_h
		var turn := -1.0 if h < 0.33 else 1.0
		var coat: Array = COATS[mic].map(func(code): return Color.html(code))
		for x in 64:
			var t := x / 63.0
			picture.set_pixel(x, mic, Color.from_ok_hsl(fposmod(h + turn * 0.07 * (0.5 - t), 1.0), lerpf(0.95, 0.86, t), 0.07 + 0.90 * pow(t, 0.92)))
			picture.set_pixel(x, mic + 4, coat[0].lerp(coat[1], t * 2) if t < 0.5 else coat[1].lerp(coat[2], t * 2 - 1))
	return ImageTexture.create_from_image(picture)
