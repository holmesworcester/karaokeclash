extends Node
## The display list. Every line of a frame goes into two small textures, and one shader draws them all as light:
## sharp on the screen, and once more on a small dark sheet that fades fast, for a tight halo and a short afterglow.

const ACROSS := 128       ## Lines in one row of the textures.
const DOWN := 64
const MOST := ACROSS * DOWN
const SMALL := 3.0        ## Points of the screen to a point of the small sheet.
## What the glass and the beam both have to know: how the tube curves, its shadow mask and its slow roll.
const TUBE := """
vec2 bow(vec2 r) { return 1. - vec2(.016, .030) * min(r.yx * r.yx, vec2(2.)); }
float off(vec2 p, vec4 sheet, float turn) {
	vec2 q = p - sheet.xy;
	vec2 g = abs(q) / bow(q / sheet.zw) - sheet.zw + turn;
	return length(max(g, vec2(0.))) + min(max(g.x, g.y), 0.) - turn;
}
// It sits on the points of the screen, not on the curve, so it can never shimmer or make moire.
float mask(vec2 dot_, float deep) {
	vec2 c = floor(dot_);
	float slot = step(mod(c.x, 3.), .5);
	float bridge = step(mod(c.y + 2. * mod(floor(c.x / 3.), 2.), 4.), .5);
	return (1. - deep * (slot * 1.5 - .5)) * (1. - deep * (bridge - .25));
}
// Scan lines, about 200 on a tube, and always a whole number of points high.
float scan(float y, float high, float deep) {
	float tall = max(2., round(high / 95.));
	return 1. - deep * (.5 + .5 * cos(6.2832 * floor(y) / tall));
}
// One gun lights one phosphor. Up to .7 it only gets brighter, and from there on paler, until it is white-hot.
vec3 glow(vec3 phosphor, float drive, float pale) { return mix(phosphor * min(drive / .7, 1.), vec3(1.), min(max(drive - .7, 0.) * pale, .86)); }
float roll(vec2 r, float clock) { return 1. + .045 * sin(2.6 * r.y + clock * .8); }
uniform vec4 calm[12]; uniform float hush[12];  // Each line of words, three to a window: its middle, half its size, how much it shows.
// One soft cloud around them all, without an edge.
float quiet(vec2 p, int k) {
	float clear = 1.;
	for (int n = k * 3; n < k * 3 + 3; n++) {
		vec4 c = calm[n];
		float away = length(max(abs(p - c.xy) - c.zw - c.w * .5, vec2(0.))) / max(c.w * 1.5, 1.);
		clear *= 1. - hush[n] * smoothstep(1., 0., away);
	}
	return 1. - clear;
}
// Near the words nothing gets through at more than a quarter of the light of the dimmest of them, however bright it is.
float under(float light, float hushed) {
	float most = .21 * pow(48., 1. - hushed);
	return most * (1. - exp(-light / most));
}
// The glass is never quite black: the phosphor shows through it, most in the middle.
float haze(vec2 r, float lit_, float hushed, float clock) { return (.085 + .10 * lit_ - .036 * dot(r, r)) * roll(r, clock) * (1. - .55 * hushed); }
"""
const SHADER := """shader_type canvas_item;
render_mode blend_premul_alpha;
uniform sampler2D ends : filter_nearest; uniform sampler2D how : filter_nearest;
uniform int count; uniform float by; uniform bool soft; uniform float t; uniform float round_;
uniform vec4 eye[4];   // Where straight ahead is, the focal length, and how thick the beam is.
uniform vec4 pane[4];  // The glass: its middle and half its size.
uniform vec2 wave[4];  // A wave in the ground: how far ahead it is and how high.
uniform vec2 open[4];  // How far the picture has unfolded, across and down.
uniform float lit[4]; uniform vec3 tone[4];
varying vec2 at; varying float long_; varying float power; varying vec2 spot; varying flat int who; varying float full; varying float slip; varying flat float body;
""" + TUBE + """
vec3 point(int n) {
	ivec2 p = ivec2((n % 256) * 3, n / 256);
	return vec3(texelFetch(ends, p, 0).r, texelFetch(ends, p + ivec2(1, 0), 0).r, texelFetch(ends, p + ivec2(2, 0), 0).r);
}
vec3 rnd(float n) { return fract(sin(vec3(n, n + 17.3, n + 41.9) * 91.345) * 47453.545); }
vec2 onto(vec3 p, int k) {
	vec2 q = eye[k].xy - vec2(p.x, -p.y) / p.z * eye[k].z - pane[k].xy;
	return (pane[k].xy + q * bow(q / pane[k].zw) * open[k]) * by;
}
vec3 lifted(vec3 p, vec2 w) {
	float from = (p.z + w.x) / (2. + .16 * w.x);
	return p + vec3(0., p.z < -1.5 ? w.y * exp(-from * from) * (.6 + .05 * w.x) : 0., 0.);
}
void vertex() {
	int n = VERTEX_ID / 4; int corner = VERTEX_ID % 4;
	VERTEX = vec2(-99.);
	vec4 style = texelFetch(how, ivec2(n % 128, n / 128), 0);
	who = int(style.x); body = 0.;
	vec3 a = lifted(point(n * 2), wave[who]); vec3 b = lifted(point(n * 2 + 1), wave[who]);
	if (n < count && style.z < 0.) {
		// A dark card, as wide at its foot and its top as the solid that it fills.
		body = style.w > 0. ? (1. - smoothstep(.3, .9, -a.z / style.w)) * smoothstep(1., 5., -a.z) : 1. + style.w;
		if (max(a.z, b.z) < -.5 && body > 0.) {
			vec2 p = onto(a, who); vec2 q = onto(b, who); bool top = corner == 1 || corner == 2;
			vec2 d = normalize(q - p + vec2(0., .001));
			VERTEX = (top ? q : p) + vec2(-d.y, d.x) * (corner < 2 ? -1. : 1.) * (top ? -style.z / -b.z : style.y / -a.z) * eye[who].z * by;
			spot = VERTEX / by;
		}
	} else if (n < count) {
		if (style.z > 0.) {
			// Shattered: each line flies off on its own, spinning.
			vec3 r = rnd(float(n % 97)) - .5;
			vec3 axis = normalize(r.yzx + vec3(.01));
			vec3 half_ = (b - a) * .5; float turn = style.z * (5. + 16. * abs(r.x));
			half_ = half_ * cos(turn) + cross(axis, half_) * sin(turn) + axis * dot(axis, half_) * (1. - cos(turn));
			vec3 middle = (a + b) * .5 + (r * vec3(26., 18., 20.) + vec3(0., 4., 0.)) * (1. - exp(-style.z * 2.2)) - vec3(0., 4., 0.) * style.z * style.z;
			a = middle - half_; b = middle + half_;
		}
		float za = a.z + .4; float zb = b.z + .4;
		if (za < 0. || zb < 0.) {
			if (za > 0.) a = mix(a, b, za / (za - zb));
			if (zb > 0.) b = mix(b, a, zb / (zb - za));
			vec2 p = onto(a, who);
			vec2 q = onto(b, who);
			float depth = -.5 * (a.z + b.z);
			power = style.y * lit[who];
			if (style.w > 0.) power *= (1. - smoothstep(.12, 1., depth / style.w)) * smoothstep(1., 5., depth);
			// Away from the middle the beam is softer.
			vec2 r = clamp(((p + q) * .5 / by - pane[who].xy) / pane[who].zw, vec2(-1.), vec2(1.));
			float w = max(eye[who].w * by, .85) * (1. + .22 * dot(r, r));
			vec2 d = q - p; float l = length(d);
			d = l > .01 ? d / l : vec2(1., 0.);
			slip = .22 * dot(r, r) * dot(r, vec2(-d.y, d.x));  // Toward the rim the three colors part a little.
			float reach = w * (soft ? 5. : 2.6);
			vec2 way = vec2(corner < 2 ? -reach : l + reach, corner == 0 || corner == 3 ? -reach : reach);
			VERTEX = p + d * way.x + vec2(-d.y, d.x) * way.y;
			at = way / w; long_ = l / w; spot = VERTEX / by;
			full = clamp(long_ / 14., .06, 1.);  // A short stroke takes the beam no time, so it leaves little light.
		}
	}
}
void fragment() {
	if (off(spot, pane[who], round_) > 0.) discard;
	vec2 r = (spot - pane[who].xy) / pane[who].zw;
	float hushed = quiet(spot, who);
	float light = under(power * roll(r, t) * (1. - .20 * dot(r, r)), hushed);
	if (body > 0.) {
		COLOR = soft ? vec4(0., 0., 0., body) : vec4(tone[who] * haze(r, lit[who], hushed, t) * mask(FRAGCOORD.xy, .16) * scan(FRAGCOORD.y, pane[who].w, .34), 1.) * body;
	} else if (soft) {
		float past = length(vec2(max(max(-at.x, at.x - long_), 0.), at.y));
		COLOR = vec4(light * exp(-past * past * .8) * .30, light * full * exp(-past * 1.1) * (1. - smoothstep(3., 5., past)), 0., 0.);
	} else {
		// A hard line. Two that meet share their corner, and it burns only a little brighter.
		float past = max(-at.x, at.x - long_);
		light *= smoothstep(.9, -.7, past) * (1. + .25 * full * exp(-past * past));
		vec3 y = at.y + vec3(-slip, 0., slip); y *= y;
		vec3 burn = exp(-y * y);
		// A line takes the place of the light under it. If they added up, blue would turn cyan where they meet.
		COLOR = vec4(glow(tone[who], light * burn.g * .72, 2.4) * mix(vec3(1.), burn / max(burn.g, .05), step(.05, burn.g)) * mask(FRAGCOORD.xy, .16) * scan(FRAGCOORD.y, pane[who].w, .26), min(light * burn.g / mix(1., .15, hushed), 1.) * .9);
	}
}"""

var ends := PackedVector3Array()
var how := PackedColorArray()    ## For each line: whose it is, its light, seconds since it was shattered, how far it is seen.
                                 ## For a dark card: whose, half its width at the foot, less than zero for that at the top, how far.
var sheet: SubViewport
var _maps: Array[ImageTexture] = []
var _looks: Array[ShaderMaterial] = []
var _fade := ColorRect.new()

func _ready() -> void:
	_maps = [_map(ACROSS * 6, Image.FORMAT_RF), _map(ACROSS, Image.FORMAT_RGBAF)]
	var mesh := _quads()
	var shader := Shader.new()
	shader.code = SHADER
	sheet = SubViewport.new()
	sheet.disable_3d = true
	sheet.use_hdr_2d = true
	sheet.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(sheet)
	var fade := ShaderMaterial.new()
	fade.shader = Shader.new()
	fade.shader.code = "shader_type canvas_item; render_mode blend_mul; uniform float keep; void fragment() { COLOR = vec4(keep, 0., 0., 1.); }"
	_fade.material = fade
	sheet.add_child(_fade)
	var front := CanvasLayer.new()
	front.layer = -5
	add_child(front)
	for home in [sheet, front]:
		var look := ShaderMaterial.new()
		look.shader = shader
		look.set_shader_parameter("ends", _maps[0])
		look.set_shader_parameter("how", _maps[1])
		look.set_shader_parameter("soft", home == sheet)
		look.set_shader_parameter("by", 1.0 / SMALL if home == sheet else 1.0)
		var node := MeshInstance2D.new()
		node.mesh = mesh
		node.material = look
		home.add_child(node)
		_looks.append(look)

func _map(wide: int, format: Image.Format) -> ImageTexture:
	return ImageTexture.create_from_image(Image.create_empty(wide, DOWN, false, format))

## Four corners a line. The shader puts them in their places.
func _quads() -> ArrayMesh:
	var corners := PackedVector2Array()
	corners.resize(MOST * 4)
	var order := PackedInt32Array()
	for n in MOST:
		for k in [0, 1, 2, 0, 2, 3]:
			order.append(n * 4 + k)
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = corners
	parts[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	mesh.custom_aabb = AABB(Vector3.ZERO, Vector3(9000, 9000, 1))
	return mesh

func fit(size: Vector2) -> void:
	sheet.size = Vector2i((size / SMALL).ceil())
	sheet.render_target_clear_mode = SubViewport.CLEAR_MODE_ONCE
	_fade.size = sheet.size

func tell(name_: String, value: Variant) -> void:
	for look in _looks:
		look.set_shader_parameter(name_, value)

## Pairs of points, put in their place in front of the eye.
func shape(who: int, points: PackedVector3Array, place: Transform3D, light := 1.0, far := 0.0, broken := 0.0) -> void:
	if light < 0.01 or points.is_empty() or far > 0 and how.size() > MOST * 0.6:
		return
	var style := PackedColorArray()
	style.resize(points.size() / 2)
	style.fill(Color(who, light, broken, far))
	ends.append_array(place * points)
	how.append_array(style)

## The dark inside of a solid thing, so that it hides what was drawn before it. `far` is how far it is seen,
## or, less than zero, how thin it still is.
func cover(who: int, thing, place: Transform3D, far := 0.0) -> void:
	var much := place.basis.x.length()
	for k in range(0, thing.body.size(), 2):
		ends.append_array([place * thing.body[k], place * thing.body[k + 1]])
		how.append(Color(who, thing.wide[k] * much, -maxf(thing.wide[k + 1], 0.01) * much, far))

## Hand the frame to the beam.
func draw(delta: float) -> void:
	tell("count", mini(MOST, how.size()))
	(_fade.material as ShaderMaterial).set_shader_parameter("keep", exp(-delta * 20.0))
	ends.resize(MOST * 2)
	how.resize(MOST)
	_maps[0].update(Image.create_from_data(ACROSS * 6, DOWN, false, Image.FORMAT_RF, ends.to_byte_array()))
	_maps[1].update(Image.create_from_data(ACROSS, DOWN, false, Image.FORMAT_RGBAF, how.to_byte_array()))
	ends.clear()
	how.clear()
