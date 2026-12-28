extends MultiMeshInstance2D
## The floor of one window: rings of plain stones round the place where the mask sings, inside a Greek key.

const Stones := preload("res://themes/mosaic/stones.gd")
const EDGE := 1.0 / 66     ## A border stone, of the window's height.
const RIM := 7             ## Rows of border: one dark, five of the key, one pale.
const HEART := 0.79        ## How far down the rings have their middle.
## One stone to a letter. Six columns, and it begins again.
const KEY := ["#####.", "#...#.", "#.###.", "#.....", "######"]

static var _plans := {}
static var _print: Shader
var look := ShaderMaterial.new()

const CODE := """shader_type canvas_item;
uniform sampler2D plan : filter_nearest, repeat_disable;
uniform vec3 rest_; uniform vec3 deep; uniform vec3 near_; uniform vec3 line_; uniform vec3 hot; uniform vec3 pale; uniform vec3 dark;
uniform float t; uniform float heat; uniform float warm; uniform float reach; uniform float lamp; uniform float ring; uniform float beat_; uniform float voice; uniform float free; uniform float fill; uniform float lit; uniform float run; uniform float shade;
uniform int step_; uniform float step_go; uniform int key[5];
uniform vec4 gold[3];
FACE
float h1(float n) { return fract(sin(n * 127.1) * 43758.5); }
bool bar(int col, int row) { return ((key[row] >> (((col % 6) + 6) % 6)) & 1) == 1; }
void vertex() {
	vec4 a = texelFetch(plan, ivec2(INSTANCE_ID % 1024, INSTANCE_ID / 1024 * 2), 0);
	vec4 b = texelFetch(plan, ivec2(INSTANCE_ID % 1024, INSTANCE_ID / 1024 * 2 + 1), 0);
	float seed = b.y;
	vec2 size = vec2(a.w, b.x);
	vec3 c; float spin = 1.; float grow = 1.;
	if (b.z >= 0.) {
		// The field. A turn that comes wakes it from the middle, and each stone turns its brighter side up.
		float far = b.z, calm = max(b.w, free * .8), live = mix(.34, 1., calm);
		float p_ = clamp(warm * reach - far * 6. - seed, 0., 1.);
		vec3 lively = mix(deep, near_, exp(-far * far * 5.) * (.35 + .65 * heat)) * (.86 + .14 * heat);
		c = p_ < .5 ? mix(rest_, near_, exp(-far * far * 4.) * .30) : lively;
		spin = mix(1., abs(cos(p_ * 3.14159)), live);
		float bump = exp(-pow((far - ring) / .10, 2.)) * beat_ * live;
		float hum = sin(far * 40. - t * 11.) * voice * live * exp(-far * 1.6);
		for (int k = 0; k < 3; k++) {
			float g = clamp(1.35 - abs(far - gold[k].x) / gold[k].y, 0., 1.) * gold[k].z;
			g = clamp(g * 1.5 - .5 * seed, 0., 1.);
			spin *= mix(1., abs(cos(g * 3.14159)), .5);
			if (g > .5) c = mix(mix(c, hot, .45), mix(hot, vec3(1., .84, .40), .72), calm);
		}
		float tilt = cos(seed * 50. + t * .5 + a.x * 1.7);
		// A lamp goes slowly over the floor, and stones that lean toward it take the light first.
		float near = exp(-pow((a.x * .8 + a.y * .6 - lamp + (seed - .5) * .16) / .14, 2.)) * mix(.10, .42, calm);
		c *= (.93 + .14 * fract(seed * 17.)) + tilt * mix(.025, .06, calm) + .62 * bump + .30 * hum + near;
		c += pale * smoothstep(.988, 1., tilt) * .16 * calm;
		c *= 1. - shade * (1. - free) * (1. - b.w);
		grow = 1. + .15 * bump + .07 * hum;
	} else {
		// The border. The key walks round the window a stone at a time, and the count fills it from the foot up.
		int row = int(-b.z) - 1; int col = int(floor(b.w)); float up = fract(b.w) / .99;
		if (row == 0) c = dark;
		else if (row == 6) c = pale * .92;
		else {
			bool now = bar(col - step_, row - 1), was = bar(col - step_ + 1, row - 1);
			float p_ = clamp(step_go * 1.4 - .4 * seed, 0., 1.);
			bool on = p_ < .5 ? was : now;
			if (now != was) spin = abs(cos(p_ * 3.14159)) * .7 + .3;
			float full = clamp((fill - up) * 9. - seed * .5 + .5, 0., 1.);
			spin *= abs(cos(full * 3.14159)) * .6 + .4;
			vec3 bright = mix(line_, full > .5 ? mix(hot, vec3(1., .93, .66), .6) : hot, max(step(.5, full), lit));
			c = on ? bright : (full > .5 ? line_ * .55 : dark);
			float glint = exp(-pow((fract(up * .5 - run + seed * .02) - .5) * 9., 2.));
			c += pale * glint * .30 * float(on) * lit;
		}
		float tilt = cos(seed * 50. + t * .7 + a.x * 2.);
		c *= .92 + .16 * fract(seed * 17.) + .05 * tilt;
		c += pale * smoothstep(.985, 1., tilt) * .2;
	}
	half_ = size * .455 * grow;
	cut = vec4((seed - .5) * .14, (fract(seed * 33.) - .5) * .14, 3.2 / half_.x, 2.1 / half_.y);
	p = VERTEX * size * 1.1 * grow;
	float co = cos(a.z), si = sin(a.z);
	sun = vec2(-co * .5 - si * .8, si * .5 - co * .8);
	vec2 corner = p * vec2(1., max(.10, spin));
	tone = c * (.6 + .4 * spin);
	VERTEX = a.xy + vec2(corner.x * co - corner.y * si, corner.x * si + corner.y * co);
}
void fragment() { COLOR = stone(0.); }"""

## A floor is planned once, before a song needs it.
static func plan_for(wide: float, fine: bool) -> Array:
	var id := [snappedf(wide, 0.01), fine]
	if not _plans.has(id):
		_plans[id] = _lay(wide, 1.0 / (54 if fine else 40))
	return _plans[id]

func _init(wide: float, fine: bool) -> void:
	if not _print:
		_print = Shader.new()
		_print.code = CODE.replace("FACE", Stones.FACE)
	var plan := plan_for(wide, fine)
	multimesh = Stones.pile(plan[1])
	look.shader = _print
	material = look
	look.set_shader_parameter("plan", plan[0])
	look.set_shader_parameter("reach", Vector2(wide / 2, HEART).length() * 6 + 2)
	var bits := PackedInt32Array()
	for row in KEY:
		var sum := 0
		for k in 6:
			sum |= int(row[k] == "#") << k
		bits.append(sum)
	look.set_shader_parameter("key", bits)
	RenderingServer.canvas_item_set_custom_rect(get_canvas_item(), true, Rect2(-4, -4, 12, 8))

## Where every stone of a floor lies. A window is 1 high and `wide` across.
static func _lay(wide: float, size: float) -> Array:
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	var top := PackedFloat32Array()
	var low := PackedFloat32Array()
	var add := func(x: float, y: float, turn: float, w: float, h: float, a: float, b: float) -> void:
		top.append_array([x, y, turn, w])
		low.append_array([h, rng.randf(), a, b])
	var inside := Rect2(0, 0, wide, 1).grow(-EDGE * (RIM - 0.6))
	var heart := Vector2(wide / 2, HEART)
	for ring in ceili(maxf(wide, 1.6) / size):
		var r := (ring + 0.5) * size
		var many := maxi(3, roundi(TAU * r / (size * rng.randf_range(0.98, 1.22))))
		var start := rng.randf() * TAU
		for k in many:
			var angle := start + TAU * (k + rng.randf_range(-0.10, 0.10)) / many
			var at := heart + Vector2.from_angle(angle) * (r + rng.randf_range(-0.04, 0.04) * size)
			if inside.has_point(at):
				add.call(at.x, at.y, angle + PI / 2 + rng.randf_range(-0.05, 0.05), TAU * r / many, size, r, smoothstep(0.58, 0.86, at.y))
	# The border, one side after another, clockwise from the upper left corner.
	var across := roundi(wide / EDGE)
	var down := roundi(1 / EDGE)
	var w := wide / across
	var h := 1.0 / down
	for y in down:
		for x in across:
			var row := mini(mini(x, y), mini(across - 1 - x, down - 1 - y))
			if row >= RIM:
				continue
			var col := x
			if y != row:
				col = across + y if across - 1 - x == row else (across + down + across - x if down - 1 - y == row else 2 * (across + down) - y)
			# From the middle of the foot up both sides to the middle of the top.
			var round_ := (across / 2.0 + down) * 1.0
			var up := (absf(x + 0.5 - across / 2.0) if down - 1 - y == row and row != x and row != across - 1 - x else (round_ - absf(x + 0.5 - across / 2.0) if y == row else across / 2.0 + (down - y))) / (round_ + across / 2.0)
			add.call((x + 0.5) * w, (y + 0.5) * h, rng.randf_range(-0.05, 0.05), w * rng.randf_range(0.94, 1.02), h * rng.randf_range(0.94, 1.02), -1.0 - row, col + clampf(up, 0, 1) * 0.99)
	var many := top.size() / 4
	var rows := ceili(many / 1024.0)
	var all := PackedFloat32Array()
	for k in rows:
		for part in [top, low]:
			var some: PackedFloat32Array = part.slice(k * 4096, (k + 1) * 4096)
			some.resize(4096)
			all.append_array(some)
	return [ImageTexture.create_from_image(Image.create_from_data(1024, rows * 2, false, Image.FORMAT_RGBAF, all.to_byte_array())), many]

func put(name_: String, value: Variant) -> void:
	look.set_shader_parameter(name_, value)
