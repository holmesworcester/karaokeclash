extends RefCounted
## Four grounds for ducks, behind them: a red clay road at sunset, a golden reed bed, a green pond cut open and blue ice.
## The land and the sky are photographs, seen from where the eye of each window is (see NOTES.md).

enum { ROAD, REEDS, POND, ICE }
const ZOOM := 2.2
# Height of the eye, where it sees the horizon (a window's half is 1) and how far back it is.
const EYES := [Vector3(4.5, 0.36, 7.4), Vector3(3.9, 0.32, 7.4), Vector3(0.66, -0.13, 5.5), Vector3(4.4, 0.34, 7.4)]

static func eye(place: int) -> Vector4:
	return Vector4(EYES[place].x, atan(EYES[place].y / ZOOM), ZOOM, EYES[place].z)

## The road comes down from the hills and crosses in front of the singer. How far right it is, at a distance.
static func road_at(far: float) -> float:
	return 34.0 * exp(-(far + 0.3) / 3.6) - 11.0 * exp(-pow((far - 14.0) / 6.5, 2)) + 15.0 * exp(-pow((far - 31.0) / 9.0, 2)) - 20.0 * exp(-pow((far - 56.0) / 13.0, 2))

## A wide window gets wider bends.
static func bend(wide: float) -> float:
	return maxf(1.0, wide / 1.78)

## Points at even steps along the road, from the hills to the front.
static func road(wide: float) -> PackedVector2Array:
	var fine := PackedVector2Array()
	var far := 74.0
	while far > 1.6:
		fine.append(Vector2(road_at(far) * bend(wide), -far))
		far -= 0.1
	var length := [0.0]
	for n in range(1, fine.size()):
		length.append(length[-1] + fine[n].distance_to(fine[n - 1]))
	var even := PackedVector2Array()
	var n := 0
	for k in 64:
		var want: float = length[-1] * k / 63.0
		while n < length.size() - 2 and length[n + 1] < want:
			n += 1
		even.append(fine[n].lerp(fine[n + 1], clampf((want - length[n]) / maxf(0.0001, length[n + 1] - length[n]), 0, 1)))
	return even

## The photographs, by the names the painter below has for them.
static func plates() -> Dictionary:
	var all := {}
	for name in ["road", "reeds", "pond", "ice", "clay", "frozen", "waves"]:
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/ducks/places/%s.%s" % [name, "png" if name == "waves" else "webp"]))
		it.generate_mipmaps()
		all[name + "_"] = ImageTexture.create_from_image(it)
	return all

## Random grey dots. The painter below makes ripples and edges of them.
static func grain() -> ImageTexture:
	var dice := RandomNumberGenerator.new()
	dice.seed = 3
	var dots := PackedByteArray()
	for n in 64 * 64:
		dots.append(dice.randi() % 256)
	return ImageTexture.create_from_image(Image.create_from_data(64, 64, false, Image.FORMAT_L8, dots))

const BACK := """shader_type canvas_item;
%s
uniform vec2 px; uniform float t; uniform int fine; uniform sampler2D grain : repeat_enable, filter_linear;
uniform sampler2D road_ : repeat_disable, filter_linear_mipmap; uniform sampler2D reeds_ : repeat_disable, filter_linear_mipmap;
uniform sampler2D pond_ : repeat_disable, filter_linear_mipmap; uniform sampler2D ice_ : repeat_disable, filter_linear_mipmap;
uniform sampler2D waves_ : repeat_enable, filter_linear; uniform sampler2D clay_ : repeat_enable, filter_linear_mipmap_anisotropic; uniform sampler2D frozen_ : repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec4 box[4]; uniform vec4 cut[4]; uniform vec4 cam[4]; uniform int ground[4]; uniform int windows;
float vn(vec2 p) { vec2 i = floor(p); vec2 f = p - i; return textureLod(grain, (i + f * f * (3. - 2. * f) + .5) / 64., 0.).r; }
float road(float far) { return 34. * exp(-(far + .3) / 3.6) - 11. * exp(-pow((far - 14.) / 6.5, 2.)) + 15. * exp(-pow((far - 31.) / 9., 2.)) - 20. * exp(-pow((far - 56.) / 13., 2.)); }
// Where a point of the window meets the ground, and how far away that is.
vec3 meet(vec2 n, vec4 eye) {
	float s = sin(eye.y); float co = cos(eye.y);
	vec3 ray = vec3(n.x / eye.z, n.y / eye.z * co - s, -n.y / eye.z * s - co);
	float far = eye.x / max(.0001, -ray.y);
	return vec3(vec2(ray.x, ray.z) * far + vec2(0., eye.w), far);
}
// A photo whose lowest row stands at `low`, as sharp as the window can show it or softer by `soft`. A very wide window sees it a little stretched.
vec3 on(sampler2D photo, vec2 n, float low, float wide, float dot_, float soft) {
	float half_ = max(2.4, wide);
	float lod = log2(float(textureSize(photo, 0).x) * .5 * dot_ / half_);
	return textureLod(photo, vec2(.5 + .5 * n.x / half_, (1. - n.y) / (1. - low)), max(0., max(lod, soft))).rgb;
}
// How the water leans at a point, across and along. Far away the small waves are lost in each other.
vec2 lean(vec2 g, float far) {
	vec2 a = g * vec2(.55, 1.3) + vec2(t * .22, t * .31); vec2 b = g * vec2(1.9, 3.7) + vec2(-t * .35, t * .52); vec2 c = g * vec2(5.3, 9.1) + vec2(t * .5, -t * .9);
	vec3 k = vec3(.55, .30 * exp(-far * .035), .15 * exp(-far * .10));
	return (textureLod(waves_, a / 16., 0.).rg * k.x + textureLod(waves_, b / 16., 0.).rg * k.y + textureLod(waves_, c / 16., 0.).rg * k.z) * 2. - (k.x + k.y + k.z);
}
// A ground that repeats after `size`, in two takes so that nobody sees it. Only where they meet are both looked up.
vec3 twice(sampler2D ground_, vec2 g, vec2 gx, vec2 gy, float size, float k) {
	vec3 a = vec3(0.); vec3 b = vec3(0.); float other = size * 1.4;
	if (k < 1.) a = textureGrad(ground_, g / size, gx / size, gy / size).rgb;
	if (k > 0.) b = textureGrad(ground_, g.yx / other + .37, gx.yx / other, gy.yx / other).rgb;
	return mix(a, b, k);
}
vec3 clay_road(vec2 n, vec3 m, vec2 gx, vec2 gy, float wide, float dot_) {
	vec3 c = on(road_, n, -1., wide, dot_, 0.);
	if (n.y > .355) return c;
	vec2 g = m.xy; float z = -g.y; float turn = max(1., wide / 1.78);
	float slope = (road(z + .25) - road(z - .25)) * 2. * turn;
	float off = abs(g.x - road(z) * turn) / sqrt(1. + slope * slope);
	float rough = vn(g * 1.3) * .7 + vn(g * 4.1) * .35 + vn(g * 11.) * .22 - .62;
	float edge = 3.0 + .9 * rough;
	float in_ = smoothstep(edge + .35, edge - .35, off) * smoothstep(75., 50., m.z);
	if (in_ > 0.) {
		float soft = 1. + .10 * max(0., m.z - 9.);
		vec3 clay = twice(clay_, g, gx * soft, gy * soft, 6.1, smoothstep(.35, .65, vn(g * .45)));
		clay *= vec3(1.10, .74, .66) * (1.02 + .35 * (vn(g * vec2(.7, .5) + 3.) - .5));
		clay *= 1. - .30 * smoothstep(.55, .10, abs(off - 1.25 + .3 * rough)) * (.4 + .6 * vn(g * .8 + 5.));   // Two ruts.
		c = mix(c * (1. - .35 * in_), clay, in_);
	}
	return mix(c, HAZE[0] * .80, (1. - exp(-max(0., m.z - 14.) * .010)) * in_);
}
// What a sheet of water shows: the photo upside down, bent by the waves, and its own depth where one looks down into it.
vec3 water(sampler2D photo, vec2 n, vec3 m, float bank, float low, float wide, float dot_, vec3 deep, float calm) {
	vec2 s = lean(m.xy, m.z) * calm;
	float down = bank - n.y;
	vec2 up = vec2(n.x + s.x * 1.1, bank + down * .92 + .02 + s.y * (.35 + 1.5 * down));
	vec3 sky = on(photo, vec2(up.x, clamp(up.y, bank, .99)), low, wide, dot_, 1.5 + 2. * down);
	float shine = clamp(.16 + .84 * pow(1. - clamp(down * .52 - s.y * .35, 0., 1.), 5.), 0., 1.);
	return mix(deep * (.8 + .9 * s.y + .5 * vn(m.xy * .22 + t * .02)), sky, shine);
}
vec3 reed_bed(vec2 n, vec3 m, float wide, float dot_) {
	float bank = .285;
	vec3 c = on(reeds_, n, .22, wide, dot_, 0.);
	if (n.y < bank + .01) c = mix(c, water(reeds_, n, m, bank, .22, wide, dot_, vec3(.36, .235, .065), 1.), smoothstep(bank + .008, bank - .008, n.y));
	// Mist lies on the water, thicker far away, and drifts.
	float bed = exp(-pow((n.y - bank - .015) / .075, 2.)) + .35 * smoothstep(-.5, bank, n.y) * step(n.y, bank);
	return mix(c, HAZE[1], clamp(bed * (.35 + .75 * vn(vec2(n.x * 1.6 + t * .03, n.y * 5. - t * .01))), 0., .85));
}
vec3 summer_pond(vec2 n, vec3 m, float wide, vec4 eye, float dot_) {
	float glass = tan(eye.y - atan(eye.x / (eye.w - .45))) * eye.z + .008 * sin(n.x * 5. + t * 1.3) + .005 * sin(n.x * 11. - t * 1.9);
	float bank = -.150;
	vec3 c;
	if (n.y > glass) {
		c = n.y < bank ? water(pond_, n, m, bank, -.20, wide, dot_, vec3(.10, .25, .10), .8) : on(pond_, n, -.20, wide, dot_, 0.);
		return mix(c, vec3(.88, .98, .84), .55 * smoothstep(.012, .0, n.y - glass));
	}
	// Below: green murk that swallows the light, soft beams, motes, and weeds that are not in focus.
	float deep = (glass - n.y) / (1. + glass);
	c = mix(vec3(.24, .58, .25), vec3(.025, .150, .065), smoothstep(-.05, 1., deep)) * (1. - .22 * abs(n.x) / wide);
	float tilt = n.x + deep * .50;
	float shaft = vn(vec2(tilt * 2.6 + t * .05, t * .07)) * .55 + vn(vec2(tilt * 6. - t * .06, 4.)) * .30 + vn(vec2(tilt * 15. + t * .08, 9.)) * .15;
	c += vec3(.36, .44, .20) * smoothstep(.42, .85, shaft) * exp(-deep * 2.) * .80;
	for (int j = 0; j < fine; j++) {
		float size = 7. + 5. * float(j); float q = (n.x + (.05 * sin(t * .7 + deep * 4. + float(j) * 2.) + .06 * sin(deep * 3. + float(j))) * (1. - deep)) * size + float(j) * 3.7 + 40.;
		float high = .20 + .62 * vn(vec2(floor(q) * 3.7, float(j) * 5.)); float in_ = smoothstep(1. - high, 1.15, deep);
		c = mix(c, mix(vec3(.10, .26, .10), vec3(.05, .15, .06), deep), .60 * smoothstep(.02 + .22 * in_, -.05, abs(fract(q) - .5 + .2 * sin(floor(q) * 9.)) - .20 * in_) * smoothstep(1. - high, 1. - high + .15, deep));
	}
	float mote = vn(vec2(n.x * 46. + t * .3, n.y * 46. - t * .5)) * vn(vec2(n.x * 31. - t * .2, n.y * 31. + 7.));
	c += vec3(.50, .60, .35) * smoothstep(.70, .85, mote) * .25 * exp(-deep * 1.5);
	c = mix(c, vec3(.075, .115, .045) * (.95 + .25 * vn(n * 9.)), smoothstep(.05, -.05, 1. - deep - .07 - .06 * vn(vec2(n.x * 3. + 40., 2.))));
	return mix(c, vec3(.88, .98, .84), smoothstep(.012, .0, glass - n.y) * .60);
}
vec3 blue_ice(vec2 n, vec3 m, vec2 gx, vec2 gy, float wide, float dot_) {
	vec3 c = on(ice_, n, -1., wide, dot_, 0.);
	if (n.y > .27) return c;
	// The ice lies between banks of snow, which have a blue shadow at their foot.
	vec2 g = m.xy; float rough = vn(g * .55) * .6 + mix(.5, vn(g * 1.7), exp(-.05 * max(0., m.z - 9.))) * .28 + mix(.5, vn(g * 6.), exp(-.25 * max(0., m.z - 7.))) * .12;
	float bare = rough * 1.5 + .28 * smoothstep(9., 3., abs(g.x) / max(1., wide / 1.78) * .8 + .12 * abs(g.y + 5.)) - .55 * smoothstep(20., 42., m.z);
	float in_ = smoothstep(.70, .76, bare);
	float soft = 1. + .06 * max(0., m.z - 9.);
	if (in_ <= 0.) return c * (1. - .30 * smoothstep(.58, .70, bare));
	vec3 ice = twice(frozen_, g, gx * soft, gy * soft, 9., smoothstep(.4, .6, vn(g * .23 + 9.)));
	float l = dot(ice, vec3(.33));
	ice = mix(vec3(.035, .13, .32), vec3(.80, .91, 1.), smoothstep(.10, 1., l)) * .35 + ice * vec3(.50, .74, 1.12) * .75;
	float down = .30 - n.y; float bump = (l - .4) * .10;
	vec3 sky = on(ice_, vec2(n.x + bump * .4, min(.99, .36 + down * .75 + bump)), -1., wide, dot_, 3.5);
	ice = mix(ice, sky, clamp(.20 + .75 * pow(1. - clamp(down * .55, 0., 1.), 5.), 0., .85));
	c *= 1. - .30 * smoothstep(.58, .70, bare) * (1. - in_);
	return mix(c, ice, in_);
}
void fragment() {
	vec3 c = vec3(0.);
	vec2 at = UV * px;
	for (int k = 0; k < windows; k++) {
		if (any(lessThan(at, cut[k].xy)) || any(greaterThan(at, cut[k].zw))) continue;
		vec2 f = (at - box[k].xy) / box[k].zw;
		float wide = box[k].z / box[k].w;
		vec2 n = vec2((f.x * 2. - 1.) * wide, 1. - f.y * 2.);
		vec4 eye = cam[k];
		vec3 m = meet(n, eye); float dot_ = 2. / box[k].w;   // One point of the screen further there are other pebbles.
		vec2 gx = meet(n + vec2(dot_, 0.), eye).xy - m.xy; vec2 gy = meet(n - vec2(0., dot_), eye).xy - m.xy;
		if (ground[k] == 0) c = clay_road(n, m, gx, gy, wide, dot_);
		else if (ground[k] == 1) c = reed_bed(n, m, wide, dot_);
		else if (ground[k] == 2) c = summer_pond(n, m, wide, eye, dot_);
		else c = blue_ice(n, m, gx, gy, wide, dot_);
		break;
	}
	COLOR = vec4(c, 1.);
}
"""

## Dry grass at the road, reeds in the water and dry stalks in the ice: one blade, many times. What is not where the eye
## looks is out of focus: wider, with a soft edge.
const BLADES := """shader_type spatial;
render_mode unshaded, cull_disabled, shadows_disabled, blend_mix, depth_draw_never;
%s
const vec3 ROOT[5] = { vec3(.24, .09, .06), vec3(.20, .17, .05), vec3(.08, .17, .06), vec3(.22, .26, .36), vec3(0.) };
const vec3 TIP[5] = { vec3(.86, .52, .34), vec3(.92, .72, .36), vec3(.40, .56, .22), vec3(.74, .72, .72), vec3(0.) };
const vec3 HEADS[5] = { vec3(.78, .48, .32), vec3(.34, .19, .09), vec3(.30, .20, .10), vec3(.40, .33, .32), vec3(0.) };
varying float high; varying flat float head; varying float far; varying vec3 edge; varying flat float own;
void vertex() {
	vec4 it = INSTANCE_CUSTOM;   // Where, how tall, which.
	head = UV.x; high = UV.y; own = fract(it.w * 13.7);
	float lean = (h1(it.w) - .5) * 1.5 + .10 * sin(t * .8 + it.x * .5 + it.w * 3.) + .03 * sin(t * 2.1 + it.w * 20.);
	float shown = head < .5 ? 1. : step(place == 0 ? .75 : .62, fract(it.w * 7.3));
	far = cam.w - it.y;
	float half_ = abs(VERTEX.x) * (head < .5 ? (place == 0 ? .34 : .8 + .6 * own) : place == 0 ? .5 : 1.3);
	float blur_ = (.0012 + .012 * abs(1. - 8. / far)) * far;
	edge = vec3(sign(VERTEX.x) * (half_ + blur_), half_, blur_);
	float bow = lean * high * high * it.z * .5 * (head < .5 ? 1. + step(.7, own) * .8 * high : 1.);
	vec3 at = vec3(it.x + edge.x * shown + bow, VERTEX.y * it.z * (1. - .10 * lean * lean * high) - .1, it.y);
	POSITION = shown > .5 ? PROJECTION_MATRIX * seen(at) : vec4(9., 9., 9., 1.);
}
void fragment() {
	if (outside(SCREEN_UV)) discard;
	float x = abs(edge.x);
	vec3 c = head > .5 ? HEADS[place] : mix(ROOT[place], TIP[place], smoothstep(.0, 1.1, high) * (.35 + .65 * own));
	c *= 1. + .28 * clamp(edge.x / (edge.y + edge.z), -1., 1.) * sign(SUN[place].x) + .10 * sin(high * 60. + own * 40.) * head;
	ALPHA = smoothstep(edge.y + edge.z, edge.y - edge.z, x) * min(1., .15 + 1.2 * edge.y / edge.z) * smoothstep(-.02, .06, high);
	ALBEDO = pow(mix(c, HAZE[place], 1. - exp(-max(0., far - 11.) * .018)), vec3(2.2));
}
"""

static func blade() -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for part in [[0.0, 1.0, 0.042, 5, 0.0], [0.74, 0.92, 0.050, 6, 1.0]]:
		for n in part[3]:
			var a: float = lerpf(part[0], part[1], float(n) / part[3])
			var b: float = lerpf(part[0], part[1], float(n + 1) / part[3])
			var wide := func(h: float) -> float: return part[2] * (pow(1.0 - h, 0.7) if part[4] < 0.5 else sqrt(maxf(0.0, 1.0 - pow((h - 0.83) / 0.092, 4))))
			for v in [[-1, a], [1, a], [1, b], [-1, a], [1, b], [-1, b]]:
				tool.set_uv(Vector2(part[4], v[1]))
				tool.add_vertex(Vector3(v[0] * wide.call(v[1]), v[1], 0.01 * part[4]))
	return tool.commit()
