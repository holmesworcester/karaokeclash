extends MeshInstance2D
## One humpback for the whole screen. It swims over the board and all its windows, from one edge to the other
## and a while later back, once through the upper half and once through the lower one.

const LONG := 0.68       ## Of the width of the screen.
const CROSS := 12.0      ## Seconds from one edge to the other,
const REST := 3.0        ## and until it comes back.
const EARLY := 1.2       ## Seconds of the first crossing that are over when the theme opens.
const ROWS := [0.285, 0.735]    ## The heights it swims at.
const LEVEL := -0.07     ## In its picture it dives a little.
const TAIL := -0.42      ## Where the flukes are, from its middle, in lengths of it.
const BLOW := Vector2(0.27, -0.02)     ## Where the bubbles come from.

const CODE := """shader_type canvas_item;
render_mode unshaded, skip_vertex_transform;
uniform sampler2D skin : filter_linear_mipmap, repeat_disable;
uniform vec4 swim;       // Its middle, how long it is, and 1 to the right or -1 to the left.
uniform vec2 bend;       // How it leans, and the turn of its tail.
uniform vec4 box[4];
uniform vec4 line_at[16]; uniform vec4 line_now[16]; uniform vec4 ladder[4];   // The lines, as the pins have them.
const vec2 BODY = vec2(2048. / 2240., 828. / 2048.);     // How much of the picture's width it fills, and how tall that picture is.
//DUSK
void vertex() {
	float back = .5 - (UV.x - .5) / BODY.x;                // 0 at its nose, 1 at its tail.
	float far = max(back, 0.);
	float turn = bend.y - 1.7 * back;                      // The stroke runs down its back and grows on the way.
	float much = .012 + .060 * far * far;
	float y = much * sin(turn);
	float slope = .120 * far * sin(turn) - 1.7 * much * cos(turn);
	vec2 out_ = normalize(vec2(slope, 1.)) * (UV.y - .425) * BODY.y;
	float arm = smoothstep(.70, .84, UV.y) * smoothstep(.28, .36, UV.x) * smoothstep(.62, .50, UV.x);
	vec2 p = vec2(.5 - back, y) + out_ + arm * vec2(.012 * cos(bend.y), .022 * sin(bend.y - .6));
	p = mat2(vec2(cos(bend.x), sin(bend.x)), vec2(-sin(bend.x), cos(bend.x))) * p;
	VERTEX = swim.xy + p * vec2(swim.w, 1.) * swim.z;
}
void fragment() {
	vec4 c = texture(skin, UV);
	// Behind the letters of a line it is a little darker.
	vec2 p = FRAGCOORD.xy;
	float off = 9.;
	for (int n = 0; n < 4; n++) {
		vec2 in_box = (p - box[n].xy) / box[n].zw;
		if (in_box != clamp(in_box, 0., 1.)) continue;
		for (int k = n * 4; k < n * 4 + 4; k++) off = min(off, away(p, line_at[k], ladder[n].w) + 1.5 * (1. - line_now[k].x));
	}
	c.rgb *= mix(.62, 1., smoothstep(0., .9, off));
	float shade = .56 * textureLod(skin, UV - vec2(.006 * swim.w, .085), 5.2).a;     // It swims above the board.
	COLOR = vec4(c.rgb * c.a / max(c.a + shade * (1. - c.a), .001), c.a + shade * (1. - c.a));
}"""

static var _picture: ImageTexture

var look := ShaderMaterial.new()
var size := Vector2.ONE      ## The screen.
var at := Vector2(-9, 0)     ## Its middle, in screens.
var to := 1.0                ## 1 to the right, -1 to the left.
var tail := Vector2()        ## Where its flukes are, on the screen.
var _time := EARLY
var _trip := 0
var _stroke := 0.0

func _init() -> void:
	look.shader = Shader.new()
	look.shader.code = CODE.replace("//DUSK", preload("res://themes/pinterest/ground.gd").DUSK)
	look.set_shader_parameter("skin", picture())
	material = look
	mesh = _strip()

static func picture() -> ImageTexture:
	if not _picture:
		var it := Image.load_from_file(ProjectSettings.globalize_path("res://themes/pinterest/whale.webp"))
		it.generate_mipmaps()
		_picture = ImageTexture.create_from_image(it)
	return _picture

## Its picture on a strip that can bend, with room below for the shadow.
static func _strip() -> ArrayMesh:
	const ACROSS := 32
	const DOWN := 8
	var spots := PackedVector2Array()
	var marks := PackedVector2Array()
	var order := PackedInt32Array()
	for y in DOWN + 1:
		for x in ACROSS + 1:
			marks.append(Vector2(float(x) / ACROSS, 1.10 * y / DOWN))
			spots.append(marks[-1])
			if x < ACROSS and y < DOWN:
				var n := y * (ACROSS + 1) + x
				order.append_array([n, n + 1, n + ACROSS + 1, n + 1, n + ACROSS + 2, n + ACROSS + 1])
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = spots
	parts[Mesh.ARRAY_TEX_UV] = marks
	parts[Mesh.ARRAY_INDEX] = order
	var it := ArrayMesh.new()
	it.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return it

## A place on it, on the screen.
func spot(place: Vector2) -> Vector2:
	return at * size + place * Vector2(to, 1) * LONG * size.x

func step(delta: float, stage) -> void:
	size = stage.size
	_time += delta
	if _time > CROSS + REST:
		_time = 0.0
		_trip += 1
	visible = _time < CROSS
	# One stroke in two bars. In a pause it goes on by itself, and then finds the beat again.
	_stroke += delta * stage.tempo
	if stage.rate > 0:
		_stroke += wrapf(stage.bar - _stroke, -1, 1) * (1.0 - exp(-delta * 2))
	to = 1.0 if _trip % 2 == 0 else -1.0
	var go := _time / CROSS
	var far := 0.5 + 0.5 * LONG + 0.03     # From the middle of the screen to where nothing of it can be seen.
	at = Vector2(0.5 + to * far * (2 * go - 1), ROWS[_trip % 2] + 0.022 * sin(go * TAU))
	var lean := LEVEL + atan(0.022 * TAU * cos(go * TAU) * size.y / (2 * far * size.x))
	tail = spot(Vector2(TAIL, -0.05 + 0.06 * sin(PI * _stroke - 1.6)))
	look.set_shader_parameter("swim", Vector4(at.x * size.x, at.y * size.y, LONG * size.x, to))
	look.set_shader_parameter("bend", Vector2(lean, PI * _stroke))
