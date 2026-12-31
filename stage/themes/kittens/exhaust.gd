extends RefCounted
## Rocket exhaust: a white-hot core with shock diamonds in a flame tinted by its singer, and the smoke
## left along the way. It lies behind the solids and in front of the sky.

const MANY := 5
const JET := """shader_type canvas_item;
render_mode unshaded, blend_premul_alpha;
uniform vec4 nozzle[5];  // Where, and which way the flame goes.
uniform vec2 burn[5];    // Width in pixels, and throttle.
uniform vec3 tint[5];
uniform float t;
varying vec2 at_;
void vertex() { at_ = VERTEX; }
float h(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y);
}
void fragment() {
	vec3 c = vec3(0.); float a = 0.;
	for (int k = 0; k < 5; k++) {
		float w = burn[k].x, on = burn[k].y;
		if (on <= 0.) continue;
		vec2 d = at_ - nozzle[k].xy;
		vec2 way = nozzle[k].zw;
		float along = dot(d, way) / w;
		float across = dot(d, vec2(-way.y, way.x)) / w;
		// The pad of light around the engine.
		float glow = exp(-dot(d, d) / (w * w * .9)) * .55 * on;
		c += mix(tint[k], vec3(1.), .25) * glow; a += glow * .5;
		float len = (4.2 + .4 * sin(t * 43. + float(k))) * on;
		if (along < 0. || along > len) continue;
		float x = along / len;
		float flow = noise(vec2(across * 6., along * 3. - t * 22.)) - .5;
		float wobble = noise(vec2(along * 2. - t * 14., float(k))) - .5;
		float r = mix(.34, .75, sqrt(x)) * (1. + .5 * flow * x);
		float off = abs(across + wobble * x * .35) / r;
		float body = exp(-off * off * 2.) * pow(1. - x, 1.2);
		float core = exp(-off * off * 14.) * pow(max(0., 1. - x * 1.7), 1.3);
		float diamonds = exp(-off * off * 20.) * pow(.5 + .5 * cos(along * 9.), 6.) * max(0., 1. - x * 1.5);
		vec3 flame = mix(mix(vec3(1., .93, .75), tint[k], smoothstep(0., .45, x)), tint[k] * .6 + vec3(.25, .08, 0.), smoothstep(.55, 1., x));
		flame *= 1.15 + .5 * flow;
		float cover = clamp(body * 2.6, 0., 1.);
		c = c * (1. - cover) + flame * cover + vec3(.9, .95, 1.) * (core + diamonds);
		a = a * (1. - cover) + cover;
	}
	COLOR = vec4(c, clamp(a, 0., 1.));
}
"""

var puffs: ImageTexture
var trail: Control         ## The smoke,
var flames: ColorRect      ## and the fire over it.
var look := ShaderMaterial.new()
var smoke: Array = []      ## This frame's puffs: place, radius, color.

func _init(theme: Node) -> void:
	var noise := FastNoiseLite.new()
	noise.seed = 9
	noise.frequency = .045
	noise.fractal_octaves = 4
	var image := Image.create_empty(128, 128, false, Image.FORMAT_RGBA8)
	for y in 128:
		for x in 128:
			var from := Vector2(x - 63.5, y - 63.5) / 64.0
			var n := noise.get_noise_2d(x, y)
			var a := smoothstep(1.0, .35, from.length() + n * .55)
			var lit := clampf(.82 + .5 * n - .18 * (from.x + from.y), 0, 1)
			image.set_pixel(x, y, Color(lit, lit, lit, a))
	image.generate_mipmaps()
	puffs = ImageTexture.create_from_image(image)
	var back := CanvasLayer.new()
	back.layer = -3
	theme.add_child(back)
	trail = Control.new()
	trail.set_anchors_preset(Control.PRESET_FULL_RECT)
	trail.mouse_filter = Control.MOUSE_FILTER_IGNORE
	trail.draw.connect(_draw_smoke)
	back.add_child(trail)
	var front := CanvasLayer.new()
	front.layer = -2
	theme.add_child(front)
	flames = ColorRect.new()
	flames.set_anchors_preset(Control.PRESET_FULL_RECT)
	flames.mouse_filter = Control.MOUSE_FILTER_IGNORE
	look.shader = Shader.new()
	look.shader.code = JET
	flames.material = look
	flames.visible = false
	front.add_child(flames)

## `jets` are [nozzle in pixels, direction, width in pixels, throttle, color] and `puffed` this frame's smoke.
func show_(jets: Array, puffed: Array, clock: float) -> void:
	smoke = puffed
	trail.queue_redraw()
	flames.visible = not jets.is_empty()
	if not flames.visible:
		return
	var nozzles := []
	var burns := []
	var tints := []
	for k in MANY:
		var jet: Array = jets[k] if k < jets.size() else [Vector2.ZERO, Vector2.DOWN, 1.0, 0.0, Color.WHITE]
		nozzles.append(Vector4(jet[0].x, jet[0].y, jet[1].x, jet[1].y))
		burns.append(Vector2(jet[2], jet[3]))
		tints.append(Vector3(jet[4].r, jet[4].g, jet[4].b))
	look.set_shader_parameter("nozzle", nozzles)
	look.set_shader_parameter("burn", burns)
	look.set_shader_parameter("tint", tints)
	look.set_shader_parameter("t", clock)

func _draw_smoke() -> void:
	for puff in smoke:
		var r: float = puff[1]
		trail.draw_set_transform(puff[0], puff[3])
		trail.draw_texture_rect(puffs, Rect2(-r, -r, r * 2, r * 2), false, puff[2])
	trail.draw_set_transform(Vector2.ZERO)
