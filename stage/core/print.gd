extends RefCounted
## Words that belong to a film. They are set on a plate as coarse as the picture the film shows, shaded
## the way that machine shades its own letters, and then put into the picture instead of on top of it:
## they throw a shadow on it, its light creeps around their edges, and its grain runs through them.

const Film := preload("res://core/film.gd")

const BLUR := 180.0     ## Lines of the sheet that is out of focus.

var plate := SubViewport.new()
var board := Control.new()
var mist := SubViewport.new()
var fog := ColorRect.new()
var ink := ShaderMaterial.new()
var glass := ShaderMaterial.new()
var rows := 0      ## Lines of the plate. 0 is as many as the screen has.
var _theme: Node

## The color of a letter from its top to its foot. A word is drawn around its own middle, so how high
## a point is in the letter needs no telling. The rim, the dots and the tails are left alone.
const INK := """shader_type canvas_item;
uniform float em = 40.; uniform vec4 ramp = vec4(0.); uniform float steps = 0.;
varying float high;
void vertex() { high = VERTEX.y; }
void fragment() {
	vec3 c = COLOR.rgb;
	if (abs(high) < em * .75) {
		float v = clamp(high / em / .72 + .5, 0., 1.);
		float body = smoothstep(.12, .35, max(c.r, max(c.g, c.b)));
		vec3 to = mix(c, vec3(1.), ramp.x * smoothstep(.55, .0, v));
		to *= 1. - ramp.y * smoothstep(.45, 1., v);
		to = mix(to, vec3(1.), ramp.z * smoothstep(.47, .50, v) * smoothstep(.86, .50, v));
		to *= 1. - ramp.w * smoothstep(.30, .48, v) * step(v, .485);
		if (steps > 0.) to = floor(to * steps + .5) / steps;
		c = mix(c, to, body);
	}
	COLOR = vec4(c, COLOR.a);
}"""

## `camera` is the shader text of the theme's own camera, vec2 camera(vec2 at), so that the words know
## what is behind them.
const GLASS := """
uniform sampler2D mist : filter_linear, repeat_disable; uniform sampler2D plate : filter_linear, repeat_disable; uniform sampler2D raw : filter_nearest, repeat_disable;
uniform float chunky; uniform float smear; uniform float glow; uniform float shadow = .5; uniform float wrap = .22; uniform float solid = 1.;
vec4 letters(vec2 at, vec2 n) {
	if (chunky > .5) {
		// Three points instead of four, as in the machine these games are from.
		vec2 f = fract(at * n - .5); f -= step(1., f.x + f.y);
		vec4 a = texture(raw, at - f / n);
		vec4 b = texture(raw, at - vec2(f.x - sign(f.x), f.y) / n);
		vec4 c = texture(raw, at - vec2(f.x, f.y - sign(f.y)) / n);
		vec4 s = a + abs(f.x) * (b - a) + abs(f.y) * (c - a);
		float cut = smoothstep(.22, .62, s.a);
		return vec4(s.rgb / max(s.a, 1e-3) * cut, cut);
	}
	vec4 s = texture(plate, at);
	if (smear > 0.) {
		// Composite video: sharp in brightness, late and wide in color, and a ring around every edge.
		vec3 wide = vec3(0.);
		for (float k = -3.; k < 4.; k++) wide += texture(plate, at + vec2((k * 1.6 - 1.8) * smear / n.x, 0.)).rgb;
		wide /= 7.;
		const vec3 w = vec3(.299, .587, .114);
		float y = dot(s.rgb, w);
		y += .30 * (y - .5 * (dot(texture(plate, at - vec2(1.6 / n.x, 0.)).rgb, w) + dot(texture(plate, at + vec2(1.6 / n.x, 0.)).rgb, w)));
		s.rgb = clamp(vec3(y) + mix(wide - dot(wide, w), s.rgb - dot(s.rgb, w), .45), 0., 1.) * step(.004, s.a);
	}
	return s;
}
void fragment() {
	vec2 at = SCREEN_UV; vec2 n = vec2(textureSize(plate, 0)); vec2 tall = vec2(px.y / px.x, 1.);
	vec2 m = .5 / vec2(textureSize(mist, 0));
	vec4 far = .25 * (texture(mist, at + m) + texture(mist, at - m) + texture(mist, at + vec2(m.x, -m.y)) + texture(mist, at + vec2(-m.x, m.y)));
	if (far.a < .003) discard;
	float near = 0.;
	for (float k = 0.; k < 4.; k++) near += .25 * texture(plate, at + vec2(cos(k * 1.5708 + .6), sin(k * 1.5708 + .6)) * tall * .0042).a;
	vec4 c = letters(at, n);
	vec2 uv = camera(at);
	vec2 e = tall * .022;
	vec3 scene = film(uv, grey(uv));
	float here = dot(scene, vec3(.2126, .7152, .0722));
	scene = .4 * scene + .15 * (film(uv + e, grey(uv + e)) + film(uv - e, grey(uv - e)) + film(uv + vec2(e.x, -e.y), grey(uv + vec2(e.x, -e.y))) + film(uv + vec2(-e.x, e.y), grey(uv + vec2(-e.x, e.y))));
	float lit = dot(scene, vec3(.2126, .7152, .0722));
	vec3 letter = c.rgb / max(c.a, 1e-3);
	float bright = max(letter.r, max(letter.g, letter.b));
	letter *= mix(1., .80 + .45 * lit, .30);
	letter += scene * wrap * (1. - near) * (1. - .6 * bright);
	letter += (here - lit) * .07;
	float under = shadow * smoothstep(0., .62, texture(mist, at - vec2(.0015, .006)).a) * (1. - c.a);
	vec3 spill = glow * far.rgb * (1. - c.a);
	COLOR = vec4((clamp(letter, 0., 1.) * c.a + spill) * solid, (c.a + under) * solid);
}"""

## The same letters, small and out of focus: their shadow, and their glow.
const MIST := """shader_type canvas_item; render_mode blend_disabled, unshaded;
uniform sampler2D plate : filter_linear, repeat_disable; uniform vec2 tall;
void fragment() {
	vec4 sum = vec4(0.); float much = 0.;
	for (float k = 0.; k < 28.; k++) {
		float r = sqrt((k + .5) / 28.);
		float w = exp(-2.2 * r * r);
		sum += w * texture(plate, UV + vec2(cos(k * 2.39996), sin(k * 2.39996)) * r * tall * .034);
		much += w;
	}
	COLOR = sum / much;
}"""

## `look`: ramp (white at the top, dark at the foot, a bright horizon, and the dark just above it),
## steps (of color), chunky, smear, glow, shadow, wrap.
func _init(theme: Node, lines: int, look: Dictionary, camera: String, painter: Callable) -> void:
	_theme = theme
	rows = lines
	plate.transparent_bg = true
	plate.disable_3d = true
	plate.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	theme.add_child(plate)
	board.mouse_filter = Control.MOUSE_FILTER_IGNORE
	board.set_anchors_preset(Control.PRESET_FULL_RECT)
	ink.shader = Shader.new()
	ink.shader.code = INK
	board.material = ink
	board.draw.connect(painter.bind(board))
	plate.add_child(board)
	mist.transparent_bg = true
	mist.disable_3d = true
	mist.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	theme.add_child(mist)
	fog.set_anchors_preset(Control.PRESET_FULL_RECT)
	var blur := ShaderMaterial.new()
	blur.shader = Shader.new()
	blur.shader.code = MIST
	blur.set_shader_parameter("plate", plate.get_texture())
	fog.material = blur   # Only now: one without a shader would never change.
	mist.add_child(fog)
	glass.shader = Shader.new()
	glass.shader.code = "shader_type canvas_item; render_mode blend_premul_alpha;" + Film.PICTURE + camera + GLASS
	for key in look:
		(ink if key in ["ramp", "steps"] else glass).set_shader_parameter(key, look[key])
	glass.set_shader_parameter("plate", plate.get_texture())
	glass.set_shader_parameter("raw", plate.get_texture())
	glass.set_shader_parameter("mist", mist.get_texture())

## How many points of the plate one point of the screen is.
func scale() -> float:
	return 1.0 if rows == 0 else minf(1.0, rows / _theme.stage.size.y)

func shape() -> void:
	var size := Vector2i((_theme.stage.size * scale()).round())
	if plate.size != size:
		plate.size = size
		mist.size = Vector2i((_theme.stage.size * minf(1.0, BLUR / _theme.stage.size.y)).round())
		fog.material.set_shader_parameter("tall", Vector2(float(size.y) / size.x, 1))
	board.queue_redraw()
