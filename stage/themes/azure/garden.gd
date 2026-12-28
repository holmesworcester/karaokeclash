extends Control
## The garden behind one arch. Its things stand at true distances: what is nearer drifts faster when the
## eye moves. All of it is measured in window heights from the middle of the window's top, with the eye at
## SKY and the ground under it. A thing `x` to the side and `z` away stands at x / z, SKY + EYE / z.

const Cut := preload("res://themes/azure/cut.gd")
const SKY := 0.66
const EYE := 0.34
const PAGE := 1080.0     ## Points of a picture for one window height.
var mic: int
var eye := 0.0           ## How far the eye has moved to the right.
var stand := Node2D.new()
var _things := Node2D.new()
var _row := []           ## What stands here, far ones first: piece, x, z, how large.
var _sky: ShaderMaterial
var _ground: ShaderMaterial

func _init(which: int, tone: Color, shape: Rect2) -> void:
	mic = which
	position = shape.position
	size = shape.size
	clip_contents = true
	mouse_filter = MOUSE_FILTER_IGNORE
	add_child(stand)
	var gems: Dictionary = Cut.JEWELS[mic]
	_sky = Cut.look(HEAVEN, {tone = tone, lawn = gems.lawn, leaf = gems.leaf, petal = gems.petal, hill = gems.hill})
	_ground = Cut.look(LAWN, {page = Cut.picture("garden-%d.webp" % mic)})
	stand.add_child(Cut.sheet(Rect2(-3.4, 0, 6.8, 0.74), _sky))
	stand.add_child(Cut.sheet(Rect2(-3.4, 0.727, 6.8, 0.30), _ground))
	stand.add_child(_things)
	_things.texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_things.draw.connect(_plant)
	var half := size.x / size.y / 2
	_row = [["palace", 0.0, 5.0, 1.0]]
	for z in [3.8, 2.5, 1.65]:
		_row.append(["cypress", 0.62 if half < 0.6 else 0.80, z, 1.65 / z])
	for x in ([2.0, 3.4] if half > 1 else [2.0]):
		_row.append(["cypress", x, 1.65, 1.0])
	for x in ([1.32, 2.4] if half > 1 else [0.62, 1.5] if half > 0.6 else [0.80]):
		_row.append(["tree", x, 0.907, 1.0])

func view(drift: float, sway: float) -> void:
	eye = drift
	stand.transform = Transform2D(0, Vector2.ONE * size.y, 0, Vector2(size.x / 2, 0))
	_sky.set_shader_parameter("eye", eye)
	_sky.set_shader_parameter("dot_", 1.0 / size.y)
	_ground.set_shader_parameter("eye", eye)
	set_meta("sway", sway)
	_things.queue_redraw()

func _plant() -> void:
	var page := Cut.picture("garden-%d.webp" % mic)
	for it in _row:
		var part := Cut.box(it[0])
		var root: Array = Cut.place(it[0]).root
		for s in ([1.0] if it[0] == "palace" else [-1.0, 1.0]):
			var foot := Vector2((s * it[1] - eye) / it[2], SKY + EYE / it[2])
			var lean: float = 0.0 if it[0] == "palace" else 0.014 * sin(get_meta("sway", 0.0) + it[1] * 5 + it[2] + s)
			_things.draw_set_transform_matrix(Transform2D(0, Vector2(s, 1) * it[3] / PAGE, lean, foot))
			_things.draw_texture_rect_region(page, Rect2(-Vector2(root[0], root[1]), part.size), part)

const HEAVEN := "shader_type canvas_item;\n" + Cut.RAMP + """
uniform vec3 tone; uniform vec3 lawn; uniform vec3 leaf; uniform vec3 petal; uniform vec3 hill; uniform float eye; uniform float dot_;
varying vec2 at;
void vertex() { at = VERTEX; }
float under(float d) { return clamp(.5 + d / dot_, 0., 1.); }
void fragment() {
	float y = at.y;
	vec3 c = ramp(tone, mix(mix(.15, .30, smoothstep(0., .36, y)), .66, smoothstep(.30, .72, y)));
	c = mix(c, petal, .22 * smoothstep(.40, .70, y));
	// The moon, with its light in rings, and small gold stars.
	float d = length(at - vec2(-eye * .05, .385));
	c = mix(c, ramp(tone, .72), .10 * under(.335 - d) + .12 * under(.300 - d) + .22 * under(.262 - d));
	c = mix(c, gilt(.72), under(.0013 - abs(d - .262)) * .9);
	vec2 g = (at + vec2(eye * .05, 0.)) / .062, id = floor(g);
	vec2 odd = fract(sin(vec2(dot(id, vec2(127.1, 311.7)), dot(id, vec2(269.5, 183.3)))) * 43758.5);
	vec2 q = (fract(g) - .2 - .6 * odd) * .062;
	float turn = atan(q.y, q.x), r = .0016 + .0026 * odd.x;
	c = mix(c, gilt(.8), step(.55, odd.y) * under(r * (.62 + .38 * cos(turn * 8.)) - length(q)) * smoothstep(.56, .40, y) * step(.275, d) * (.65 + .35 * sin(TIME * 1.7 + odd.x * 40.)));
	// Two lines of hills in jewel colors, edged with gold, and a wall of trees.
	float a = at.x + eye * .10, far = .622 - .017 * cos(a * 5.06 + 2.3) - .017 - .017 * abs(sin(a * 7.1 + .4));
	c = mix(c, ramp(hill, .56 - .9 * (y - far)), under(y - far)); c = mix(c, gilt(.7), under(.0011 - abs(y - far)) * .8);
	a = at.x + eye * .16; float near = .655 - .013 * cos(a * 8.14 + 3.7) - .013 - .013 * abs(sin(a * 11.5 + .4));
	c = mix(c, ramp(lawn, .50 - 1.2 * (y - near)), under(y - near)); c = mix(c, gilt(.7), under(.0011 - abs(y - near)) * .8);
	for (int k = 0; k < 2; k++) {
		float s = fract((at.x + eye * .19) / .040 + .5 * float(k)) * 2. - 1.;
		float top = .690 + .012 * float(k) - .017 * sqrt(max(0., 1. - s * s));
		c = mix(c, ramp(leaf, .30 - .07 * float(k) - 3. * (y - top)), under(y - top));
	}
	COLOR = vec4(c, 1.);
}"""

# How solid it is says where the water is. It is painted once for both sides, and shears as the eye moves.
const LAWN := """shader_type canvas_item;
render_mode blend_disabled;
uniform sampler2D page : filter_linear_mipmap; uniform float eye;
varying vec2 at;
void vertex() { at = VERTEX; }
void fragment() {
	float x = abs(at.x + eye * max(.2, (at.y - .66) / .34));
	x = x > 1.77 ? 3.54 - x : x;
	COLOR = texture(page, vec2(x * 1080. + .5, clamp((at.y - .726) * 1080., .6, 295.)) / vec2(textureSize(page, 0)));
}"""
