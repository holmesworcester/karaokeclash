extends MultiMeshInstance2D
## Draws all pins of all windows in one go. Photos are dark where a line runs through them, and take on
## their own colors as the song goes by. A wave of it lifts the paper.

const Wall := preload("res://themes/pinterest/wall.gd")
const Sheet := preload("res://themes/pinterest/sheet.gd")
const Ground := preload("res://themes/pinterest/ground.gd")
const MOST := 170
const MARGIN := 26.0      ## Room for the shadow, in points of the page.
const LIFT := 0.12        ## How much larger the top of a wave makes the paper,
const RISE := 0.032       ## and how far up it carries it, in heights of the window.

const CODE := """shader_type canvas_item;
render_mode unshaded, skip_vertex_transform;
uniform sampler2D sheet : filter_linear_mipmap, repeat_disable;
uniform vec4 card[64];      // Where each one is on the sheet, in points of the sheet.
uniform float pic[64];      // How tall its photo is by itself.
uniform vec4 box[4]; uniform vec3 tone[4];
uniform vec4 line_at[16];   // Four lines for each window: left, right, middle, half height.
uniform vec4 line_now[16];  // How dark it is behind each, where its light is, and how strong that is.
uniform vec4 ladder[4];     // The first of them, from one to the next, the last one's number, the soft edge.
uniform vec4 lit[96];       // The voice on 24 places of each window, for each of its four lines.
uniform vec4 run[8];        // Two waves for each window: where, how high, on which height.
uniform vec4 ring[4];       // Middle, radius, height.
const float OWN = .80;      // How far a photo is in the mic's color before somebody sings.
varying vec2 q; varying flat vec4 at; varying flat vec2 tall; varying flat int lane; varying vec3 up; varying flat vec2 size;
//DUSK
float bright(vec3 c) { return clamp(dot(c, vec3(.32, .50, .18)) * 1.08, 0., 1.); }
float swell(vec2 p) {
	float z = 0.;
	for (int k = 0; k < 2; k++) {
		vec4 w = run[lane * 2 + k];
		float d = (p.x + (p.y - w.z) * .10 - w.x) / box[lane].w;
		float e = (p.y - w.z) / box[lane].w;
		z += w.y * exp(-d * d * (d > 0. ? 190. : 26.) - e * e * w.w);
	}
	float r = (distance(p, ring[lane].xy) - ring[lane].z) / box[lane].w;
	return z + ring[lane].w * exp(-r * r * 110.);
}
void vertex() {
	int n = int(INSTANCE_CUSTOM.x);
	lane = int(INSTANCE_CUSTOM.y);
	at = card[n];
	tall = vec2(COLOR.x, pic[n]);
	size = vec2(222., 15. + COLOR.x + COLOR.y);
	q = UV * (size + 2. * MARGIN) - MARGIN;
	vec2 c = (MODEL_MATRIX * vec4(0., 0., 0., 1.)).xy;
	vec2 p = (MODEL_MATRIX * vec4(q - size * .5, 0., 1.)).xy;
	float whole = swell(c);
	float here = mix(whole, swell(p), .6);
	float e = box[lane].w * .02;
	float slope = swell(p + vec2(e, 0.)) - swell(p - vec2(e, 0.));
	float z = here + INSTANCE_CUSTOM.z;
	p = c + (p - c) * (1. + LIFT * z);
	p.x -= (p.x - c.x) * min(.16, abs(slope) * .16);
	p.y -= z * box[lane].w * RISE;
	up = vec3(z, slope, INSTANCE_CUSTOM.w);
	VERTEX = p;
}
// The same picture in shades of one color.
vec3 mono(vec3 c, vec3 t) {
	float l = bright(c);
	return l < .45 ? mix(t * .20, t * .82, l / .45) : mix(t * .82, mix(t, vec3(1.), .80), (l - .45) / .55);
}
void fragment() {
	vec2 p = FRAGCOORD.xy;
	vec2 in_box = (p - box[lane].xy) / box[lane].zw;
	if (min(in_box.x, in_box.y) < 0. || max(in_box.x, in_box.y) > 1.) discard;
	vec3 t = tone[lane];
	vec2 soft = fwidth(q);
	vec2 far = min(q, size - q);
	float in_ = clamp(far.x / soft.x + .5, 0., 1.) * clamp(far.y / soft.y + .5, 0., 1.);
	// The lines: how dark it is here, how much was sung here, and the light as it passes.
	float x = clamp(in_box.x, 0., 1.) * 23.;
	int n = int(x);
	vec4 mine = clamp((.56 - abs(vec4(0., 1., 2., 3.) - clamp((p.y - ladder[lane].x) / ladder[lane].y, 0., ladder[lane].z))) * 9., 0., 1.);
	float g = dot(mix(lit[lane * 24 + n], lit[lane * 24 + min(n + 1, 23)], fract(x)), mine);
	float off = 9.;      // How far the letters of a line are.
	float flash = 0.;
	for (int k = 0; k < 4; k++) {
		vec4 now = line_now[lane * 4 + k];
		off = min(off, away(p, line_at[lane * 4 + k], ladder[lane].w) + 1.5 * (1. - now.x));
		float d = (p.x - now.y) / box[lane].w;
		flash += now.z * mine[k] * exp(-d * d * (d > 0. ? 2200. : 90.));
	}
	g = clamp(max(g, up.z), 0., 1.);
	// What lies under it is darker, further away and softer the higher it is.
	vec2 s = q - vec2(1. + 3. * up.x, 2. + 10. * up.x);
	float blur = 3. + 13. * clamp(up.x, 0., 1.2);
	vec2 b = min(s, size - s);
	float shadow = smoothstep(-blur, blur, b.x) * smoothstep(-blur, blur, b.y) * mix(.50, .40, clamp(up.x, 0., 1.));
	vec2 f = min(q - 15., vec2(207., 15. + tall.x) - q) / soft;
	float photo = clamp(f.x + .5, 0., 1.) * clamp(f.y + .5, 0., 1.);
	// A photo fills its frame, whatever the frame's shape, and leans closer as the song goes by.
	float zoom = max(1., tall.x / tall.y) * (1. + .07 * clamp(up.x, 0., 1.));
	vec2 half_ = vec2(96., tall.y * .5);
	vec2 from = photo > 0. ? 15. + half_ + clamp((q - 15. - vec2(96., tall.x * .5)) / zoom, .7 - half_, half_ - .7)
			: vec2(clamp(q.x, .7, 221.3), clamp(q.y < 15. ? 7. : q.y - tall.x + tall.y, .7, at.w / at.z * 222. - .7));
	float grain = at.z / 222.;
	float dark = 1. - smoothstep(0., photo > 0. ? mix(.62, .42, g) : .46, off);
	vec3 c = textureLod(sheet, (at.xy + from * grain) / vec2(textureSize(sheet, 0)), max(0., log2(soft.x * grain / zoom)) + 1.3 * dark * photo).rgb;
	vec3 shot = mix(mix(c, mono(c, t), OWN), min(c * 1.10, 1.), g);
	// Behind the letters a photo is in the mic's color at night. Around them it waits in the dusk until the song comes by.
	vec3 night = t * (.07 + mix(.35, .46, g) * bright(shot) + .12 * flash);
	shot = shot * (1. - mix(.42, .06, g) * (1. - smoothstep(0., 1.4, off))) + mix(t, vec3(1.), .4) * flash * .30;
	shot = mix(shot, night, dark);
	// Paper has a tint of the window's color, and its print joins in.
	c = photo > 0. ? vec3(1.) : c;
	float ink = 1. - dot(c, vec3(.33));
	vec3 paper = c * mix(vec3(1.), t, .13) + .02;
	paper = mix(paper, mix(paper, t * .62, .85), smoothstep(.12, .5, ink) * g);
	paper = mix(paper, t * (.10 + (.28 + .08 * g) * bright(c)), dark * .97);
	c = mix(paper, shot, photo);
	c *= 1. - clamp(up.y * .55, -.12, .30) * (1. - dark);
	COLOR = vec4(mix(vec3(t * .10), c, in_), max(in_, shadow));
}"""

var look := ShaderMaterial.new()
var _data := PackedFloat32Array()

func _init() -> void:
	var shader := Shader.new()
	shader.code = CODE.replace("//DUSK", Ground.DUSK).replace("MARGIN", "%.1f" % MARGIN).replace("LIFT", str(LIFT)).replace("RISE", str(RISE))
	look.shader = shader
	material = look
	multimesh = MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_2D
	multimesh.use_colors = true
	multimesh.use_custom_data = true
	multimesh.mesh = _leaf()
	multimesh.instance_count = MOST
	multimesh.visible_instance_count = 0
	_data.resize(MOST * 16)

## A sheet that can bend.
static func _leaf() -> ArrayMesh:
	const ACROSS := 6
	const DOWN := 8
	var spots := PackedVector2Array()
	var marks := PackedVector2Array()
	var order := PackedInt32Array()
	for y in DOWN + 1:
		for x in ACROSS + 1:
			marks.append(Vector2(float(x) / ACROSS, float(y) / DOWN))
			spots.append(marks[-1])
			if x < ACROSS and y < DOWN:
				var n := y * (ACROSS + 1) + x
				order.append_array([n, n + 1, n + ACROSS + 1, n + 1, n + ACROSS + 2, n + ACROSS + 1])
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = spots
	parts[Mesh.ARRAY_TEX_UV] = marks
	parts[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return mesh

func learn(cards: Array[Dictionary], picture: Texture2D) -> void:
	var spots := []
	var pics := PackedFloat32Array()
	for card in cards:
		spots.append(Vector4(card.at.position.x, card.at.position.y, card.at.size.x, card.at.size.y))
		pics.append(card.pic)
	look.set_shader_parameter("card", spots)
	look.set_shader_parameter("pic", pics)
	look.set_shader_parameter("sheet", picture)

## Lay out every pin that can be seen, the ones in the air last.
func show_(walls: Dictionary) -> void:
	var n := 0
	for flying: bool in [false, true]:
		for i in walls:
			var wall: Wall = walls[i]
			for pin in wall.gone + wall.pins:
				var high := wall.air(pin)
				var hit := exp(-pin.stuck * 5.0) if pin.stuck >= 0 else 0.0
				if (high > 0 or hit > 0.02) != flying or n >= MOST:
					continue
				var half: float = (wall.high(pin) / 2 + MARGIN) * pin.big
				if pin.at.y + half < wall.box.position.y or pin.at.y - half > wall.box.end.y + 30:
					continue
				var wag := 0.09 * hit * cos(pin.stuck * 22.0) * (1 if pin.card % 2 else -1) if hit > 0.02 else 0.0
				var rock := wall.rock(pin)     # It swings on its hole.
				var hole := wall.hole(pin)
				var move := Transform2D(pin.spin * high * 0.7 + wag + rock, Vector2.ONE * pin.big, 0, hole + (pin.at - hole).rotated(rock))
				var o := n * 16
				_data[o] = move.x.x
				_data[o + 1] = move.y.x
				_data[o + 3] = move.origin.x
				_data[o + 4] = move.x.y
				_data[o + 5] = move.y.y
				_data[o + 7] = move.origin.y
				_data[o + 8] = pin.pic
				_data[o + 9] = pin.tail
				_data[o + 12] = pin.card
				_data[o + 13] = i
				_data[o + 14] = high * 0.9 + hit * 0.8
				_data[o + 15] = clampf(1.6 - pin.stuck * 0.3, 0, 0.85 if wall.lines else 0.40) if pin.stuck >= 0 else 0.0   # A resting wall keeps to the mic's color.
				n += 1
	multimesh.buffer = _data
	multimesh.visible_instance_count = n
