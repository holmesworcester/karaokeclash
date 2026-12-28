extends "res://core/theme.gd"

const Fx := preload("res://core/fx.gd")
const Head := preload("res://themes/robots/head.gd")

var text := Lyrics.new(face("ChakraPetch"))
var back: ShaderMaterial
var world: Node3D
var heads := {}
var wall: SubViewport          ## Everything on the lamps, one point to a lamp.
var board: Control
var lamps: ShaderMaterial
var pitch := 5                 ## Screen points from one lamp to the next.
var over: Control
var fx := Fx.new()
var spin := [0.0, 0.0, 0.0, 0.0]
var wave := [-9.0, -9.0, -9.0, -9.0]
var talk := {}                 ## Lane -> {text, at}.

func _ready() -> void:
	big_face = "ChakraPetch"
	text.gap = 0.18
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float t; uniform float bar; uniform float beat; uniform float pulse; uniform float thump; uniform vec4 music; uniform float joy; uniform vec4 on; uniform int rows;
vec3 hue(float h) { return .5 + .5 * cos(6.28318 * (h + vec3(0., .33, .67))); }
float h2(vec2 p) { return fract(sin(dot(p, vec2(12.9, 78.2))) * 43758.5); }
// Whether a small triangle is solid, its row, and its place in the row. Pascal's triangle has odd
// numbers just where Sierpinski's has no holes. `n` is how many rows fit in the pyramid.
vec3 gasket(float x, float down, float n) {
	float y = down * n; float row = floor(y); float fy = fract(y);
	float at = x * n * .5 + (row + 1.) * .5;
	int r = int(row); int k = int(floor(at));
	float inside = fy - abs(fract(at) - .5) * 2.;
	float soft = 1.6 * n / px.y;
	float solid = smoothstep(-soft, soft, min(inside, (1. - fy) * 2.)) * float(k >= 0 && k <= r && (k & (r - k)) == 0);
	return vec3(solid, row, 2. * floor(at) - row);
}
void fragment() {
	vec2 p = (UV * px - px * .5) / px.y;
	vec3 c = mix(vec3(.004, .004, .012), vec3(.03, .012, .05), smoothstep(-.6, .6, p.y));
	// Beams from behind.
	for (int k = 0; k < 7; k++) {
		float f = float(k) - 3.;
		float a = f * .30 + .22 * sin(bar * 1.5708 + f);
		vec2 v = p - vec2(f * .05, .42);
		float w = abs(v.x * cos(a) + v.y * sin(a)) / (.006 - v.y * .055);
		c += hue(f * .07 + bar * .0625) * exp(-w * w) * step(v.y, 0.) * (.05 + .22 * music.x * pulse) * smoothstep(1.2, .1, -v.y);
	}
	// A Sierpinski pyramid. It grows from its tip without end, a step on every beat and twice the
	// size in four bars, and new holes open in it as it does.
	vec2 apex = vec2(0., -.43); float tall = .98;
	float down = (p.y - apex.y) / tall;
	if (down > 0. && down < 1. && abs(p.x) < down * .98) {
		float step_ = 1. - pow(1. - fract(beat), 4.);
		float grown = fract((floor(beat) + step_) / 16.);
		float n = 32. / exp2(grown);
		vec3 fine = gasket(p.x / .98, down, n);
		vec3 whole = gasket(p.x / .98, down, n * .5);
		float solid = mix(whole.x, fine.x, smoothstep(.0, .8, grown));
		float row = whole.y; float key = whole.z;
		float scene = mod(floor(bar / 4.), 4.);
		float v;
		if (scene < 1.) v = pow(max(0., sin(6.283 * (row / 8. - bar))), 2.);
		else if (scene < 2.) v = pow(max(0., cos(6.283 * (abs(key) / 12. + row / 12. - beat * .5))), 3.);
		else if (scene < 3.) v = step(.62, h2(vec2(key, row) + floor(beat * 2.)));
		else v = step(row, music.x * 13.) * .9;
		vec3 tone = hue(bar * .0625 + row * .03 + .55);
		c = mix(c, vec3(.012, .012, .025), .85);
		c += tone * solid * (.17 + .30 * thump + v * (.40 + .45 * pulse) + joy * .3);
	}
	// A floor that shines.
	if (p.y > .40) c = c * .4 + hue(bar * .0625 + .55) * .10 * smoothstep(.62, .40, p.y) * (.4 + pulse) * step(.06, abs(fract(p.x / (p.y - .2) * 2.) - .5));
	COLOR = vec4(c, 1.);
}""")
	world = flat_world(0, 20)
	var air: Environment = world.get_meta("air")
	var room := ShaderMaterial.new()
	room.shader = Shader.new()
	# What the chrome sees: a dark hall with long tubes of light.
	room.shader.code = """shader_type sky;
void sky() {
	vec3 d = EYEDIR;
	vec3 c = mix(vec3(.01, .01, .03), vec3(.10, .12, .2), smoothstep(-.5, 1., d.y));
	c += vec3(1.0, 1.05, 1.2) * smoothstep(.06, .03, abs(d.y - .55 - .1 * d.x)) * 1.9;
	c += vec3(1.0, .25, .55) * smoothstep(.10, .04, abs(d.x + .75)) * smoothstep(-.6, .4, d.y) * 1.5;
	c += vec3(.15, .55, 1.) * smoothstep(.10, .04, abs(d.x - .75)) * smoothstep(-.6, .4, d.y) * 1.5;
	c += vec3(.9, .5, .2) * smoothstep(.05, .0, abs(d.y + .25)) * .7;
	COLOR = c;
}"""
	air.sky = Sky.new()
	air.sky.sky_material = room
	air.sky.radiance_size = Sky.RADIANCE_SIZE_128
	air.sky.process_mode = Sky.PROCESS_MODE_QUALITY
	air.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	air.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	wall = SubViewport.new()
	wall.transparent_bg = true
	wall.disable_3d = true
	wall.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(wall)
	board = Control.new()
	board.mouse_filter = Control.MOUSE_FILTER_IGNORE
	board.draw.connect(_board)
	wall.add_child(board)
	var layer := CanvasLayer.new()
	layer.layer = WORDS
	add_child(layer)
	var glass := ColorRect.new()
	glass.set_anchors_preset(Control.PRESET_FULL_RECT)
	glass.mouse_filter = Control.MOUSE_FILTER_IGNORE
	lamps = ShaderMaterial.new()
	lamps.shader = Shader.new()
	lamps.shader.code = """shader_type canvas_item;
render_mode blend_premul_alpha;
uniform sampler2D wall : filter_linear, repeat_disable; uniform vec2 px; uniform float pitch;
void fragment() {
	vec2 g = UV * px / pitch; vec2 id = floor(g); vec2 f = fract(g) - .5;
	vec2 one = 1. / vec2(textureSize(wall, 0));
	vec4 lamp = texture(wall, (id + .5) * one);
	vec4 near = vec4(0.);
	for (int k = 0; k < 8; k++) { float a = float(k) * .7854; near += texture(wall, (g + vec2(cos(a), sin(a)) * 2.4) * one); }
	near /= 8.;
	float d = smoothstep(.56, .36, length(f));
	vec3 c = lamp.rgb * mix(.42, 1.12, d) + near.rgb * .30;
	COLOR = vec4(c, clamp(max(lamp.a * .92, near.a * .55), 0., 1.));
}"""
	lamps.set_shader_parameter("wall", wall.get_texture())
	glass.material = lamps
	layer.add_child(glass)
	page = glass  # The wall of lamps that has the words.
	over = sheet(3, _over, true)

func arranged() -> void:
	pitch = maxi(2, roundi(stage.size.y / 300.0))
	wall.size = Vector2i((stage.size / pitch).ceil())
	board.size = wall.size
	lamps.set_shader_parameter("px", stage.size)
	lamps.set_shader_parameter("pitch", float(pitch))
	for it in heads.values():
		it.queue_free()
	heads.clear()
	for i in rects:
		var it := Head.new(i, stage.lanes[i].color, rects.size() == 1)
		world.add_child(it)
		it.scale = Vector3.ONE * _wide(i) * 10.8 / stage.size.y
		it.position = at(_stand(i), 1.0) * Vector3(0.95, 0.95, 1)
		heads[i] = it

func _right(i: int) -> bool:
	return rects[i].get_center().x > stage.size.x / 2 + 1 or (rects.size() == 2 and rects[i].position.y > 1)

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func _wide(i: int) -> float:
	var rect: Rect2 = rects[i]
	return minf(rect.size.y * (0.40 if rects.size() < 2 else 0.50 if rects.size() == 2 else 0.34), rect.size.x * 0.26)

func _stand(i: int) -> Vector2:
	var rect: Rect2 = rects[i]
	var wide := _wide(i)
	if rects.size() == 1:
		return Vector2(rect.get_center().x, rect.end.y - wide * 0.66)
	return Vector2(rect.end.x - wide * 0.72 if _right(i) else rect.position.x + wide * 0.72, rect.end.y - wide * 0.60)

## The words' part of the wall.
func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if rects.size() == 1:
		return Rect2(rect.position + rect.size * Vector2(0.06, 0.07), rect.size * Vector2(0.88, 0.40))
	if rects.size() > 2:
		return Rect2(rect.position + rect.size * Vector2(0.04, 0.05), rect.size * Vector2(0.92, 0.5))
	var side := _wide(i) * 1.42
	return Rect2(rect.position + Vector2(0.0 if _right(i) else side, rect.size.y * 0.13), Vector2(rect.size.x - side - rect.size.x * 0.02, rect.size.y * 0.5))

func target(i: int) -> Vector2:
	return _stand(i) - Vector2(0, _wide(i) * 0.1)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known * pitch if known != null else _box(i).get_center()

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	var unit := _unit(i)
	var spot := word_spot(i, mark.id)
	match mark.kind:
		0:
			wave[i] = stage.clock
			fx.add("ring", spot, lane.color.lerp(Color.WHITE, 0.3), (60 + 30 * mark.grade) * unit, 0.3)
			fx.add("spark", spot, Color(0.8, 0.95, 1), (70 + 30 * mark.grade) * unit, 0.35, {n = 3 * mark.grade, drop = 0.2})
		1:
			fx.add("star", spot, Color(0.7, 0.9, 1), 70 * unit, 0.35, {points = 4})
		2:
			talk[i] = {text = "SUSTAIN", at = stage.clock}
		3:
			spin[i] = 1.0
			talk[i] = {text = {1: "CLEAR", 2: "LOUD", 3: "FULL POWER"}[mark.grade], at = stage.clock}

func tick(delta: float) -> void:
	fx.step(delta)
	var joy := 0.0
	var on := Vector4.ZERO
	for i in heads:
		var lane = stage.lanes[i]
		spin[i] = maxf(0, spin[i] - delta * 1.5)
		joy = maxf(joy, spin[i])
		on[i] = lane.heat
		var turn := 0.0
		if rects.size() > 1:
			turn = -0.42 if _right(i) else 0.42
			if lane.heat < 0.5:
				turn *= 1.9  # Whoever rests watches the others.
		heads[i].pose(stage, lane, turn, 1.0 - spin[i] if spin[i] > 0 else 0.0)
	for pair in [["px", stage.size], ["t", stage.clock], ["bar", stage.bar], ["beat", stage.beat], ["pulse", stage.pulse], ["thump", stage.thump], ["music", Vector4(stage.music[0], stage.music[1], stage.music[2], stage.music[3])], ["joy", joy]]:
		back.set_shader_parameter(pair[0], pair[1])
	board.queue_redraw()
	over.queue_redraw()

func _over(canvas: Control) -> void:
	fx.paint(canvas, ["ring", "spark", "star"])

func _board() -> void:
	var card := title_card()
	for i in rects:
		if stage.takeover.opened(i) < 1:
			_screen(i, reading(i))
	if card > 0:
		var size := Vector2(wall.size)
		var px := int(size.y * 0.17)
		var title: String = stage.song.title.to_upper()
		while px > 12 and text.width(title, px) > size.x * 0.9:
			px -= 1
		board.draw_rect(Rect2(Vector2.ZERO, size), Color(0, 0, 0, 0.55 * card))
		var hue_ := Color.from_hsv(fposmod(stage.clock * 0.1, 1.0), 0.45, 1.0, card)
		text.say(board, title, size * Vector2(0.5, 0.36), px, hue_)
		text.say(board, stage.song.artist.to_upper(), size * Vector2(0.5, 0.36) + Vector2(0, px * 0.95), int(size.y * 0.07), Color(1, 1, 1, card))

func _screen(i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var unit := _unit(i) / pitch
	var rect := Rect2(rects[i].position / pitch, rects[i].size / pitch)
	var box := Rect2(_box(i).position / pitch, _box(i).size / pitch)
	var tone: Color = lane.color
	var mid := box.get_center()
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var lit: Color = tone if pair.is_empty() else pair[1]
		return {base = Color(0.92, 0.95, 1), lit = lit.lerp(Color.WHITE, 0.05), rim = Color(0, 0, 0.02, 0.85), edge = 0.30, pop = 0.22, lift = 0.10}
	var low := Vector2(mid.x, rect.position.y + rect.size.y * (0.80 if rects.size() > 1 else 0.54))
	if rects.size() == 1:
		low.x = rect.position.x + rect.size.x * 0.17
		low.y = rect.position.y + rect.size.y * 0.76
	var age: float = stage.clock - talk.get(i, {at = -9.0}).at
	var since: float = lane.since_entry(stage.bar, stage.rate)
	if lane.line and lane.line.entry and stage.rate > 0 and lane.count > 0:
		var into: float = lane.into
		text.say(board, str(lane.count), low, int(170 * unit), tone.lerp(Color.WHITE, exp(-into * 5)), Color(0, 0, 0.02, 0.85), int(20 * unit), Vector2.ONE * (1.0 + 0.9 * exp(-into * 12)))
	elif since >= 0 and since < 0.6 and stage.callouts:
		text.say(board, "SING", low, int(140 * unit), Color.WHITE, Color(0, 0, 0.02, 0.85), int(20 * unit), Vector2.ONE * (1.0 + 1.2 * exp(-since * 16)))
	elif lane.line and lane.line.entry and stage.rate > 0 and lane.state == Lane.READY:
		var wait := clampf((lane.to_go - 1.0) / (Lane.NOTICE - 1.0), 0, 1)
		if stage.callouts:
			text.say(board, "STAND BY", low - Vector2(0, 14 * unit), int(46 * unit), tone.lerp(Color.WHITE, 0.3 + 0.7 * stage.pulse))
		for k in 16:
			board.draw_rect(Rect2(low.x + (k - 8) * 17 * unit, low.y + 26 * unit, 11 * unit, 18 * unit), Color(tone if k < 16 * (1 - wait) else Color(0.2, 0.2, 0.25), 1))
	elif age < 0.9 and stage.callouts:
		var flash := 1.0 if fposmod(age * 9, 1.0) < 0.75 or age > 0.4 else 0.2
		text.say(board, talk[i].text, low, int(84 * unit), Color.from_hsv(fposmod(stage.clock * 1.3, 1.0), 0.5, 1.0, flash * clampf((0.9 - age) * 5, 0, 1)), Color(0, 0, 0.02, 0.85), int(16 * unit))
	# Last, so that no cue covers them.
	text.read(board, lane, stage, box, int(92 * unit), look, alpha, true)
