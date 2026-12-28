extends SubViewport
## The room where the pictures are taken: a wall in the mic's color, a counter, one contestant, and a
## cheap camera with its flash right beside the lens.

const Shape := preload("res://themes/hotornot/shape.gd")
const CAST := [preload("res://themes/hotornot/cast/mic.gd"), preload("res://themes/hotornot/cast/ball.gd"), preload("res://themes/hotornot/cast/machine.gd"),
	preload("res://themes/hotornot/cast/tambourine.gd"), preload("res://themes/hotornot/cast/fern.gd"), preload("res://themes/hotornot/cast/lamp.gd")]
const WALL := """shader_type spatial;
render_mode diffuse_lambert, specular_schlick_ggx;
uniform vec3 tone : source_color;
uniform int style;
uniform float t;
varying vec3 at;
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float grain(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h1(i), h1(i + vec2(1., 0.)), f.x), mix(h1(i + vec2(0., 1.)), h1(i + vec2(1.)), f.x), f.y);
}
void vertex() { at = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz; }
void fragment() {
	vec2 p = at.xy;
	vec3 c = tone; float rough = .75; float glow = 0.;
	if (style == 0) {          // Bathroom tiles.
		vec2 q = p / .62; vec2 f = abs(fract(q) - .5);
		float joint = smoothstep(.465, .485, max(f.x, f.y));
		c = mix(c * (.86 + .16 * h1(floor(q))), c * .45 + .12, joint);
		rough = mix(.22, .9, joint);
	} else if (style == 1) {   // A curtain of foil strips.
		float x = p.x * 5.5 + .25 * sin(p.y * 1.3 + p.x * 2.) + .12 * sin(t + p.x * 3. + p.y);
		float strip = fract(x); float id = floor(x);
		float face = sin(strip * 3.14159);
		float crease = grain(vec2(id * 7.3, p.y * 1.6 + h1(vec2(id, 3.)) * 40. + .15 * sin(t * .5 + id)));
		c *= .28 + .75 * face * (.35 + .9 * crease);
		c += .30 * pow(crease, 5.) * face; rough = .35;
	} else if (style == 2) {   // Striped wallpaper with a little diamond.
		float stripe = smoothstep(.02, .0, abs(fract(p.x / .9) - .5) - .25);
		c *= mix(.72, 1., stripe);
		vec2 q = vec2(p.x / .45, p.y / .6 + .5 * floor(p.x / .45)); vec2 f = abs(fract(q) - .5);
		c = mix(c, c * .6 + .25, smoothstep(.13, .11, f.x + f.y) * .7);
	} else if (style == 3) {   // Boards up to the rail and paint above.
		float low = step(p.y, 1.25);
		float board = smoothstep(.0, .03, fract(p.x / .55)) * (.82 + .22 * h1(vec2(floor(p.x / .55), 1.)));
		float wood = .82 + .3 * grain(vec2(p.x * 22., p.y * 1.4 + floor(p.x / .55) * 5.));
		c = mix(c * (.93 + .07 * grain(p * 9.)), c * .62 * board * wood, low);
		c = mix(c, tone * .35, smoothstep(.09, .07, abs(p.y - 1.25)) * step(1.25, p.y + .02));
	} else if (style == 4) {   // Woodchip under four coats of paint.
		c *= .88 + .20 * grain(p * 26.) * grain(p * 11. + 4.) + .08 * grain(p * 1.2);
	} else {                   // Brick.
		vec2 q = p / vec2(.72, .27); q.x += .5 * mod(floor(q.y), 2.);
		vec2 f = abs(fract(q) - .5);
		float joint = max(smoothstep(.465, .48, f.x), smoothstep(.42, .455, f.y));
		c = mix(c * (.62 + .45 * h1(floor(q)) * (.7 + .5 * grain(p * 13.))), c * .35, joint);
	}
	ALBEDO = c; ROUGHNESS = rough; SPECULAR = .4;
}
"""
## What the printer does to it: blocks of color, a little noise, dark corners, the soft shade behind the
## words, and a slow modem that brings a picture in coarse steps.
const PRINT := """shader_type canvas_item;
uniform sampler2D shot : filter_linear, repeat_disable;
uniform vec2 px;            // Its size in points of the page.
uniform float load = 1.;
uniform vec4 cloud;         // Where words are: middle and half size, 0 to 1.
uniform float shade;
uniform float flash;
uniform vec3 tone;
uniform vec2 crop = vec2(1.);
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
void fragment() {
	vec2 uv = UV;
	float step_ = load * 4.;
	float size = load >= 1. ? 1. : pow(3.2, 3. - floor(step_) + step(fract(step_) * 1.3, uv.y));
	if (size > 1.5) uv = (floor(uv * px / size) + .5) * size / px;
	uv = (uv - .5) * crop + .5;
	vec3 c = textureLod(shot, uv, 0.).rgb;
	vec2 at = floor(UV * px);
	vec2 b = (floor(at / 8.) + .5) * 8. / px;
	b = (b - .5) * crop + .5;
	vec3 k = textureLod(shot, b, 0.).rgb;
	const vec3 L = vec3(.30, .59, .11);
	float y = dot(c, L);
	c = y + mix(c - y, k - dot(k, L), .30) * 1.10;
	c += (h1(at) - .5) * .05 * (1. - .7 * y);
	vec2 v = UV - .5;
	c *= 1.06 - .75 * dot(v, v);
	c += flash * (.22 * c + .10 * exp(-6. * dot(v, v)) + .05 * tone);
	vec2 w = (UV - cloud.xy) / cloud.zw;
	float mist = shade * exp(-pow(dot(w * vec2(.55, 1.), w * vec2(.55, 1.)), 1.5) * .9);
	c = mix(c, c * (1. - .35 * smoothstep(.25, .9, max(c.r, max(c.g, c.b)))) * .42, mist);
	COLOR = vec4(c, 1.);
}
"""
const EYE := Vector3(0, 1.12, 7.2)
const TALL := 0.517      ## How much the lens sees from top to bottom, at a distance of 1.
static var _wall: Shader
static var _print: Shader

var tone := Color.RED
var who := -1
var guest: Node3D
var look: ShaderMaterial      ## For whatever shows the picture on the page.
var _root := Node3D.new()
var _eye := Camera3D.new()
var _paper: ShaderMaterial
var _air := Environment.new()
var _flash := SpotLight3D.new()
var _pop := 0.0
var _popped := -9.0
var _voice := 0.0

func _init(tone_: Color) -> void:
	tone = tone_
	own_world_3d = true
	render_target_update_mode = SubViewport.UPDATE_ALWAYS
	msaa_3d = Viewport.MSAA_4X
	positional_shadow_atlas_size = 1024
	positional_shadow_atlas_quad_0 = Viewport.SHADOW_ATLAS_QUADRANT_SUBDIV_1
	RenderingServer.viewport_set_measure_render_time(get_viewport_rid(), true)
	if not _wall:
		_wall = Shader.new()
		_wall.code = WALL
		_print = Shader.new()
		_print.code = PRINT
	look = ShaderMaterial.new()
	look.shader = _print
	look.set_shader_parameter("shot", get_texture())
	look.set_shader_parameter("tone", Vector3(tone.r, tone.g, tone.b))
	var holder := WorldEnvironment.new()
	holder.environment = _air
	_air.background_mode = Environment.BG_COLOR
	_air.background_color = tone.darkened(0.6)
	_air.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	_air.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	add_child(holder)
	_eye.position = EYE
	add_child(_eye)
	_flash.position = Vector3(0.75, 2.6, 7.0)
	_flash.spot_range = 22
	_flash.spot_angle = 27
	_flash.spot_attenuation = 0.35
	_flash.spot_angle_attenuation = 1.1
	_flash.shadow_enabled = true
	_flash.shadow_blur = 0.5
	_flash.shadow_bias = 0.04
	_flash.light_color = Color(1.0, 0.985, 0.95)
	add_child(_flash)
	_flash.look_at_from_position(_flash.position, Vector3(0, 1.4, 0))
	_paper = ShaderMaterial.new()
	_paper.shader = _wall
	_paper.set_shader_parameter("tone", _warm(tone))
	add_child(_root)
	var plane := QuadMesh.new()
	plane.size = Vector2(44, 13)
	Shape.solid(_root, plane, _paper, Vector3(0, 2.5, -1.35))
	var top := BoxMesh.new()
	top.size = Vector3(44, 0.3, 7.4)
	var wood := ShaderMaterial.new()
	wood.shader = _wall
	wood.set_shader_parameter("tone", _warm(tone).darkened(0.45))
	wood.set_shader_parameter("style", 4)
	Shape.solid(_root, top, wood, Vector3(0, -0.15, 2.35))

## Gold in bright light would turn into lemon, so its paint is nearer to orange.
static func _warm(c: Color) -> Color:
	return Color.from_hsv(c.h - 0.025, c.s, c.v * 0.92) if c.h > 0.09 and c.h < 0.17 else c

func invite(n: int) -> void:
	who = n
	if guest:
		guest.queue_free()
	guest = CAST[n].new(tone)
	_root.add_child(guest)
	_paper.set_shader_parameter("style", n)

## Moves the face up, and away if need be, until all of it is above the words. `line` is where they begin,
## from 0 at the top of the picture to 1, and `much` says whether there are any.
func frame(line: float, much: float) -> void:
	var brow := _high(guest.brow)
	var chin := _high(guest.chin)
	var zoom := lerpf(1.0, minf(1.0, (line - 0.05) / (chin - brow)), much)
	var up := maxf(0.0, 0.5 + (chin - 0.5) * zoom - line) * much
	_eye.set_frustum(TALL * 0.5 / zoom, Vector2(0, -up * TALL * 0.5 / zoom), 0.5, 30)

## How far from the top of the picture a point is, before it is moved.
func _high(p: Vector3) -> float:
	return 0.5 - (p.y - EYE.y) / (EYE.z - p.z) / TALL

## A wide picture needs a wider beam.
func widen(ratio: float) -> void:
	_flash.spot_angle = clampf(13.0 * ratio, 27, 44)

## Never more than three a second.
func pop(much: float, clock: float) -> void:
	if clock - _popped > 0.4:
		_popped = clock
		_pop = much

func act(delta: float, stage: Node, lane) -> void:
	var heat: float = lane.heat if stage.rate > 0 else 0.0
	_pop *= exp(-delta * 7.0)
	var sung: float = clampf(lane.voice.get("voice", 0.0) * 1.3, 0, 1) * smoothstep(0.5, 0.9, heat)
	_voice = lerpf(_voice, sung, 1.0 - exp(-delta * 18.0))
	var awake := smoothstep(0.1, 0.8, heat)
	_flash.light_energy = lerpf(1.4, 3.4, awake) + 1.8 * _pop
	_air.ambient_light_color = Color.WHITE
	_air.ambient_light_energy = lerpf(0.36, 0.38, awake)
	_paper.set_shader_parameter("t", stage.beat * 0.5)
	look.set_shader_parameter("flash", _pop)
	guest.act(delta, stage.beat, heat, _voice, lane.cheer * heat, _pop, 0.5 + 0.6 * awake)
