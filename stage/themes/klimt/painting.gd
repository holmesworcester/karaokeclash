extends Control
## One window as a painting by Klimt: his landscape, his figure in a robe of loose pieces, a meadow and the Tree of Life.
## Everything inside is measured in window heights, from the outer edge of the screen inwards.

const Lane := preload("res://core/lane.gd")
const Tree_ := preload("res://themes/klimt/tree.gd")
const Garden := preload("res://themes/klimt/garden.gd")
const SCAN := 2000.0      ## The height of the frame that the outlines were traced in.
const WASH := """
vec3 duo(vec3 c, vec3 own) {
	float l = clamp(dot(c, vec3(.34, .46, .20)), 0., 1.);
	return l < .4 ? mix(own * .16, own * .66, l * 2.5) : mix(own * .66, mix(own, vec3(1.), .45), (l - .4) / .6);
}
"""
const GOLD := """
vec3 leaf(float n) { return mix(vec3(.52, .33, .07), vec3(1., .86, .45), clamp(n, 0., 1.)); }
"""
## What a robe looks like while it is worn, and how far each part of it has flown: `u` is 0 at home and 1
## at the end of the way.
const WORN := """
uniform vec3 tone; uniform float heat; uniform float gone_far; uniform float share; uniform vec2 leave;
float ease(float x) { x = clamp(x, 0., 1.); return x * x * (3. - 2. * x); }
float way(float order) { return gone_far - order / share * .72; }
float gone(vec2 place) {
	float order = min(1., length((place - leave) * vec2(.6, 1.)));
	return step(order, share) * smoothstep(0., .05, way(order));
}
""" + WASH + """
vec3 worn(vec3 c) { return mix(duo(c, tone), c, .82 + .18 * heat) * mix(.84, 1.06, heat); }
"""
## Who stands in whose window. `outer` is where the edge of the screen cuts the picture, `way` the
## direction from there to the words, `top` where the frame starts and `pad` what was added above it.
## `leave` is the shoulder the robe takes off from and `thread` the gold embroidery on the cloth. The landscape has a far and a near picture: `eye` is
## the part of it that a wide window shows (0 its top), and `colors` how much of his own palette it keeps.
## `cells` are the flowers of the meadow and `best` the large ones in the tree.
const SCENES := [
	{figure = "hygieia", far = "birch", near = "birch-near", eye = 0.45, colors = 0.5, water = 0.0,
		outer = 1110.0, way = -1.0, zoom = 1.0, top = 0.03, pad = 0.0, face = Vector2(690, 230), heart = Vector2(690, 640), leave = Vector2(330, 560),
		cells = [0, 0, 0, 1, 1, 2, 3, 3, 4, 4, 5, 6, 7], best = [5, 1, 2, 0, 6]},
	{figure = "kiss", thread = "kiss-gold", far = "dust", near = "garden-near", eye = 0.75, colors = 0.62, water = 0.0,
		outer = 1395.0, way = -1.0, zoom = 0.97, top = 0.04, pad = 0.0, face = Vector2(1080, 200), heart = Vector2(960, 700), leave = Vector2(560, 340),
		cells = [8, 8, 9, 10, 10, 11, 11, 12, 12, 13, 14, 15, 15], best = [10, 13, 12, 8, 14]},
	{figure = "sunflower", far = "poppies", near = "poppies-near", eye = 0.3, colors = 0.8, water = 0.0,
		outer = 570.0, way = 1.0, zoom = 1.0, top = 0.05, pad = 0.0, face = Vector2(945, 160), heart = Vector2(960, 420), leave = Vector2(1190, 340),
		cells = [20, 20, 21, 21, 23, 23, 16, 16, 18, 19, 19, 8, 13], best = [18, 8, 13, 19, 22]},
	{figure = "floege", far = "lake", near = "lake-near", eye = 0.15, colors = 0.6, water = 1.0,
		outer = 750.0, way = -1.0, zoom = 1.08, top = 0.10, pad = 150.0, face = Vector2(345, 120), heart = Vector2(340, 560), leave = Vector2(110, 330),
		cells = [24, 24, 25, 25, 26, 26, 27, 28, 29, 29, 30, 31], best = [27, 26, 31, 22, 28]},
]
const FLIGHT := 3.8       ## Seconds that the robe is away,
const TURN := 1.6         ## of which it takes this long to go, and as long to come home.

static var _kept := {}

var stage: Node
var lane: Lane
var scene: Dictionary
var wide := 1.78          ## Of the window, in its own heights.
var room := Node2D.new()
var tree: Tree_
var garden: Garden        ## Only the sunflower has company.
var cloud := TextureRect.new()   ## The shade behind the words, for all lines together.
var words := Rect2()      ## Where the words are now. Empty when there are none.
var busy := Vector2()     ## The middle and half the height of the line being sung, in the room.
var singer := Vector2()   ## Where the singing is, in the room.
var looks: Array[ShaderMaterial] = []
var meadow: MultiMeshInstance2D
var leaf: MultiMeshInstance2D
var hits: Array[Vector4] = [Vector4(0, 0, 9, 0), Vector4(0, 0, 9, 0), Vector4(0, 0, 9, 0), Vector4(0, 0, 9, 0)]   ## Where, how long ago and how strong.
var sound := 0.0
var rich := 0.0           ## A good run fills the meadow.
var glow := 0.0
var flown := 99.0         ## Seconds since the robe took off,
var share := 1.0          ## and how much of it did.
var flare := 0.0          ## The halo opens by itself for a note in tune.
var reading := 0.0        ## 1 while there are words here.
var _middle := 0.0        ## Of the ribbon's spiral, and how far it reaches.
var _reach := 0.0
var _shade := Vector4(0.6, 0.4, 0.4, 0.4)   ## Their cloud: middle and half size, in parts of the window.

func _init(stage_: Node, lane_: Lane, rect: Rect2) -> void:
	stage = stage_
	lane = lane_
	scene = SCENES[lane.index]
	position = rect.position
	size = rect.size
	wide = rect.size.x / rect.size.y
	clip_contents = true
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ground()
	var right := lane.index % 2 == 1
	room.position.x = size.x if right else 0.0
	room.scale = Vector2(-1 if right else 1, 1) * size.y
	add_child(room)
	if scene.figure == "sunflower":
		garden = Garden.new(wide, _look, scene)
		room.add_child(garden)
	tree = Tree_.new(wide, _look, scene.best, picture("flowers"))
	room.add_child(tree)
	_nimbus()
	_figure()
	if garden:
		room.add_child(garden.face(from_scan(scene.face), 0.215 * scene.zoom))
	_meadow()
	_leaf()
	cloud.texture = _soft()
	cloud.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	cloud.modulate = Color(lane.color.darkened(0.88), 0)
	add_child(cloud)

## The window point of a place in the room.
func spot(at: Vector2) -> Vector2:
	return position + room.transform * at

## A point of the figure's own frame, and the same in the room.
func in_figure(at: Vector2) -> Vector2:
	return Vector2((at.x - scene.outer) * scene.way, at.y) / SCAN

func from_scan(at: Vector2) -> Vector2:
	return in_figure(at) * scene.zoom + Vector2(0, scene.top)

## A cloud: dark in the middle and nowhere an edge.
static func _soft() -> Texture2D:
	if not _kept.has("cloud"):
		var image := Image.create(96, 64, false, Image.FORMAT_RGBA8)
		for y in 64:
			for x in 96:
				var at := Vector2(absf(x - 47.5) / 47.5, absf(y - 31.5) / 31.5)
				image.set_pixel(x, y, Color(1, 1, 1, smoothstep(1.0, 0.35, pow(pow(at.x, 3) + pow(at.y, 3), 1 / 3.0))))
		_kept["cloud"] = ImageTexture.create_from_image(image)
	return _kept["cloud"]

static func picture(name_: String) -> Texture2D:
	if not _kept.has(name_):
		var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/klimt/%s.webp" % name_))
		image.generate_mipmaps()
		_kept[name_] = ImageTexture.create_from_image(image)
	return _kept[name_]

## A robe as it was cut: corners, places in the picture, and for every corner its piece's middle, chance
## and rim, then its turn to leave, how far it is from the heart, and its size.
static func robe(name_: String) -> ArrayMesh:
	var key := name_ + ".robe"
	if not _kept.has(key):
		var file := FileAccess.open("res://themes/klimt/" + key, FileAccess.READ)
		var corners := file.get_32()
		var ends := file.get_32()
		var parts := []
		parts.resize(Mesh.ARRAY_MAX)
		parts[Mesh.ARRAY_VERTEX] = file.get_buffer(corners * 8).to_vector2_array()
		parts[Mesh.ARRAY_TEX_UV] = file.get_buffer(corners * 8).to_vector2_array()
		parts[Mesh.ARRAY_CUSTOM0] = file.get_buffer(corners * 16).to_float32_array()
		parts[Mesh.ARRAY_CUSTOM1] = file.get_buffer(corners * 16).to_float32_array()
		parts[Mesh.ARRAY_INDEX] = file.get_buffer(ends * 4).to_int32_array()
		var mesh := ArrayMesh.new()
		mesh.set_meta("pieces", corners - ends / 3)
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts, [], {},
			Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT | Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM1_SHIFT)
		_kept[key] = mesh
	return _kept[key]

static func shader(code: String) -> Shader:
	if not _kept.has(code):
		var it := Shader.new()
		it.code = code
		_kept[code] = it
	return _kept[code]

func _look(code: String) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = shader(code)
	it.set_shader_parameter("tone", Vector3(lane.color.r, lane.color.g, lane.color.b))
	it.set_shader_parameter("wide", wide)
	looks.append(it)
	return it

func put(key: String, value) -> void:
	for it in looks:
		it.set_shader_parameter(key, value)

## His landscape in two layers that drift against each other. It is soft only right behind the words.
func _ground() -> void:
	var it := TextureRect.new()
	it.texture = picture(scene.far)
	it.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	it.size = size
	it.material = _look("""shader_type canvas_item;
uniform vec3 tone; uniform float wide; uniform float heat; uniform float t; uniform float water; uniform float fine; uniform float colors;
uniform float eye; uniform float reading; uniform vec4 lines; uniform float pan;
uniform sampler2D close : filter_linear_mipmap, repeat_disable;""" + WASH + """
void fragment() {
	float part = 1.7778 / wide;
	vec2 at = vec2(UV.x, eye * (1. - part) + UV.y * part);
	vec2 off = abs(UV - lines.xy) / max(lines.zw, vec2(.001));
	float soft = reading * (1. - smoothstep(.4, 1., pow(pow(off.x, 3.) + pow(off.y, 3.), .3333)));
	float lod = fine + 2.4 * soft;
	vec2 back = .5 + (at - .5) / 1.03 + vec2(pan * .008, 0.);
	back.y += water * .0016 * sin(at.y * 90. + t * 1.3 + 3. * sin(at.x * 7. + t * .3)) * smoothstep(.2, .4, at.y);
	vec3 c = textureLod(TEXTURE, back, lod).rgb;
	vec2 front = .5 + (at - .5) / 1.10 + vec2(pan * .036, 0.);
	vec4 n = textureLod(close, front, lod);
	if (water > .5) {
		// Two sets of strokes, one fading in while the other fades out, so the lake is never still.
		float run = (at.y - .25) * t;
		vec4 a = textureLod(close, vec2(fract(at.x + run * .030), at.y), lod);
		vec4 b = textureLod(close, vec2(fract(1.37 - at.x + run * .018), at.y), lod);
		float turn = .5 + .5 * sin(t * .9 + at.x * 11. + at.y * 23.);
		n = mix(a, b, smoothstep(.2, .8, turn));
	}
	c = mix(c, n.rgb, n.a);
	c = mix(duo(c * 1.1, tone), c * mix(vec3(1.), .55 + tone * .75, .5), colors * (1. - .45 * soft));
	vec2 far = (UV - vec2(.5, .45)) * vec2(1., .9);
	COLOR = vec4(c * (1. - .55 * dot(far, far)) * mix(.80, .96, heat) * (1. - .22 * soft), 1.);
}""")
	it.material.set_shader_parameter("close", picture(scene.near))
	for key in ["water", "eye", "colors"]:
		it.material.set_shader_parameter(key, scene[key])
	it.material.set_shader_parameter("fine", maxf(0.0, log(it.texture.get_width() / size.x) / log(2)))
	add_child(it)

## A mosaic halo, as behind Fritza Riedler. It opens with the voice.
func _nimbus() -> void:
	var many := MultiMesh.new()
	many.use_custom_data = true
	many.mesh = _tile()
	many.instance_count = 200
	var n := 0
	for ring in 5:
		for k in 24 + ring * 8:
			many.set_instance_transform_2d(n, Transform2D.IDENTITY)
			many.set_instance_custom_data(n, Color(TAU * (k + 0.5 * (ring % 2)) / (24 + ring * 8), ring, fposmod(n * 0.618, 1.0), 0))
			n += 1
	var it := MultiMeshInstance2D.new()
	it.multimesh = many
	it.position = from_scan(scene.face)
	it.material = _look("""shader_type canvas_item;
uniform vec3 tone; uniform float voice; uniform float heat; uniform float beat; varying vec4 paint;""" + GOLD + """
void vertex() {
	float ring = INSTANCE_CUSTOM.y;
	float open = smoothstep(ring * .19, ring * .19 + .16, voice);
	float r = .104 + ring * .021 + .008 * open;
	float a = INSTANCE_CUSTOM.x + beat * .02 * (mod(ring, 2.) * 2. - 1.);
	vec2 out_ = vec2(sin(a), -cos(a));
	vec2 p = VERTEX * vec2(.018, .016) * open;
	VERTEX = out_ * (r + p.y) + vec2(-out_.y, out_.x) * p.x;
	float kind = INSTANCE_CUSTOM.z;
	paint = vec4(kind < .5 ? leaf(.4 + kind) : kind < .8 ? mix(tone, vec3(1.), .25) : kind < .92 ? vec3(.97, .95, .88) : vec3(.08, .06, .05), open);
}
void fragment() { COLOR = paint; }""")
	room.add_child(it)

## The robe lies on the figure as he painted it. Under it is dark cloth, which shows only where pieces have left.
func _figure() -> void:
	var body := Node2D.new()
	body.scale = Vector2.ONE * scene.zoom
	body.position.y = scene.top
	room.add_child(body)
	_card(body, """vec3 cloth = tone * .05 + duo(paint.rgb, tone) * mix(.20, .26, heat);
	cloth = mix(cloth, vec3(1., .80, .38) * mix(.7, 1., heat), texture(thread, UV).r * .9);
	COLOR = vec4(mix(paint.rgb * dim, mix(worn(paint.rgb), cloth, gone(spot_)), loose), paint.a);""")
	var it := MeshInstance2D.new()
	it.mesh = robe(scene.figure + ("" if size.y > stage.size.y * 0.7 else "-large"))
	it.texture = picture(scene.figure)
	it.material = _look("""shader_type canvas_item;
uniform float beat; uniform float voice; uniform vec4 hits[4]; uniform vec2 heart; uniform vec2 middle; uniform vec2 reach; uniform vec2 busy; uniform float roll; uniform float tile; uniform float reading;
varying float fly; varying vec3 stone; varying float rim; varying float face; varying float lift; varying float glint;""" + WORN + GOLD + """
void vertex() {
	vec2 mid = CUSTOM0.xy; float chance = CUSTOM0.z; float far = CUSTOM1.z; float size = CUSTOM1.w;
	rim = CUSTOM0.w;
	vec2 own = VERTEX - mid;
	float mine = fract(chance * 7.13);
	// On each beat one wave leaves the heart. The pieces rise as it passes, and a few turn over: gold is on their backs.
	float b = beat - far * .8;
	float n = floor(b); float f = b - n;
	float swell = smoothstep(0., .10, f) * exp(-max(f - .10, 0.) * 7.) * heat;
	float on = step(fract(mine + n * .618), heat * (mod(n, 4.) < .5 ? .30 : .10));
	face = cos(ease(f / .55) * 6.28318 * on);
	// A landed word sends its own ring of light.
	float hot = 0.;
	for (int k = 0; k < 4; k++) {
		float off = (far - hits[k].z * 1.1) / .07;
		hot += hits[k].w * exp(-off * off) * exp(-hits[k].z * 2.4);
	}
	hot = min(hot, 1.);
	vec2 axis = vec2(cos(mine * 6.283), sin(mine * 6.283));
	vec2 across = vec2(-axis.y, axis.x);
	own = axis * dot(own, axis) * (abs(face) * .97 + .03) + across * dot(own, across);
	own *= 1. + .13 * swell + .12 * (.5 - .5 * face) + .10 * hot;
	// After a finished line the robe takes off as one ribbon, shoulder first, and winds into a spiral.
	float u = way(CUSTOM1.x);
	fly = step(CUSTOM1.x, share) * smoothstep(0., .14, u);
	float v = clamp((u - .10) / .9, 0., 1.);
	float round_ = 3.14159 + 8.4 * v + roll;
	float row = floor(fract(chance * 9.1) * 3.) - 1.;
	vec2 at = middle + reach * vec2(cos(round_), sin(round_)) * (mix(1., .20, v) + .066 * row);
	// It parts around the line that is being sung.
	float off = at.y - busy.x;
	at.y = busy.x + (off < 0. ? -1. : 1.) * sqrt(off * off + busy.y * busy.y);
	float thin = mix(1., smoothstep(0., .07, abs(off)), step(.001, busy.y));
	vec2 along = normalize(vec2(-sin(round_) * reach.x, cos(round_) * reach.y));
	float spin = (mod(atan(along.y, along.x) + 1.5708, 3.14159) - 3.14159 * step(1.5708, mod(atan(along.y, along.x) + 1.5708, 3.14159))) * fly;
	own *= mix(1., tile / size * thin, fly);
	own = vec2(own.x * cos(spin) - own.y * sin(spin), own.x * sin(spin) + own.y * cos(spin));
	VERTEX = mix(mid, at, fly) + own;
	stone = chance < .18 ? mix(tone, vec3(1.), .15) : chance < .24 ? vec3(.93, .88, .78) : leaf(.30 + .60 * mine);
	lift = max(fly, max(swell * .7, max(.5 - .5 * face, hot * .6)));
	glint = max(swell * .40, hot * .7);
}
void fragment() {
	vec4 paint = texture(TEXTURE, UV);
	float shine = dot(textureLod(TEXTURE, UV, 5. * fly).rgb, vec3(.34, .46, .20));   // In flight only the gold is left, no pattern.
	vec3 c = worn(paint.rgb);
	if (face < 0.) c = leaf(.35 + .8 * shine);
	c += (c * (.55 - .45 * shine) + vec3(.09, .06, .02)) * glint + c * .15 * voice * shine;
	c = mix(c, stone * (.74 + .42 * shine) * (1. + .38 * reading), fly * .92);   // The cloud lies over it.
	float edge = clamp((1. - rim) / max(fwidth(rim), .001), 0., 1.);
	c *= mix(1., .60 + .40 * smoothstep(0., .16, 1. - rim), lift);
	COLOR = vec4(c, paint.a * mix(1., edge, lift));
}""")
	_reach = minf((wide - 0.50) / 2, 0.80)
	_middle = 0.46 + _reach
	it.material.set_shader_parameter("heart", in_figure(scene.heart))
	it.material.set_shader_parameter("tile", clampf(0.57 / sqrt(it.mesh.get_meta("pieces")), 0.030, 0.050))
	body.add_child(it)
	# The face, the hands and whatever else keeps still.
	_card(body, "COLOR = vec4(paint.rgb * dim, paint.a * (1. - loose));")

func _card(body: Node2D, last: String) -> void:
	var it := Sprite2D.new()
	it.texture = picture(scene.figure)
	it.centered = false
	var tall: float = (SCAN + scene.pad) / SCAN
	it.scale = Vector2(scene.way, 1) * tall / it.texture.get_height()
	it.position = Vector2(-scene.way * scene.outer, -scene.pad) / SCAN
	it.material = _look("shader_type canvas_item; uniform sampler2D still : filter_linear_mipmap; uniform sampler2D thread : filter_linear_mipmap, hint_default_black; varying vec2 spot_; uniform vec4 frame;" + WORN + """
void vertex() { spot_ = VERTEX * frame.xy + frame.zw; }
void fragment() {
	vec4 paint = texture(TEXTURE, UV);
	float loose = 1. - texture(still, UV).r;
	float dim = mix(.86, 1.06, heat);
	""" + last + "\n}")
	it.material.set_shader_parameter("still", picture(scene.figure + "-still"))
	if scene.has("thread"):
		it.material.set_shader_parameter("thread", picture(scene.thread))
	it.material.set_shader_parameter("frame", Vector4(it.scale.x, it.scale.y, it.position.x, it.position.y))
	body.add_child(it)

## One square, its middle at zero.
static func _tile() -> ArrayMesh:
	if not _kept.has("tile"):
		var parts := []
		parts.resize(Mesh.ARRAY_MAX)
		parts[Mesh.ARRAY_VERTEX] = PackedVector2Array([Vector2(-0.5, -0.5), Vector2(0.5, -0.5), Vector2(0.5, 0.5), Vector2(-0.5, 0.5)])
		parts[Mesh.ARRAY_TEX_UV] = PackedVector2Array([Vector2(0, 0), Vector2(1, 0), Vector2(1, 1), Vector2(0, 1)])
		parts[Mesh.ARRAY_INDEX] = PackedInt32Array([0, 1, 2, 0, 2, 3])
		var mesh := ArrayMesh.new()
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
		_kept["tile"] = mesh
	return _kept["tile"]

## His own flowers in drifts of a kind, back row first. Each hit opens them in a ring.
func _meadow() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 5 + lane.index
	var beds := []
	for k in int(46 * wide):
		var x := (k + rng.randf()) / 46.0
		var row := k * 7 % 5 / 4.0
		beds.append(Vector2(x, lerpf(0.90 if x > 0.45 else 0.95, 1.01, row)))
	beds.sort_custom(func(a, b): return a.y < b.y)
	var many := MultiMesh.new()
	many.use_custom_data = true
	many.mesh = _tile()
	many.instance_count = beds.size()
	for k in beds.size():
		var drift := int(beds[k].x * 4.5 + beds[k].y * 9.0 + rng.randf() * 0.9)
		var cell: int = scene.cells[drift * 5 % scene.cells.size()]
		many.set_instance_transform_2d(k, Transform2D.IDENTITY)
		many.set_instance_custom_data(k, Color(beds[k].x, beds[k].y, cell + rng.randf() * 0.95, remap(beds[k].y, 0.90, 1.01, 0.075, 0.15) * rng.randf_range(0.8, 1.15)))
	meadow = MultiMeshInstance2D.new()
	meadow.multimesh = many
	meadow.texture = picture("flowers")
	meadow.material = _look("""shader_type canvas_item;
uniform vec3 tone; uniform float beat; uniform float heat; uniform float rich; uniform float t; uniform vec4 hits[4]; varying float back;""" + WASH + """
void vertex() {
	vec2 at = INSTANCE_CUSTOM.xy; float cell = floor(INSTANCE_CUSTOM.z); float chance = fract(INSTANCE_CUSTOM.z) / .95;
	float open = mix(.5, .92, smoothstep(chance - .25, chance + .05, heat * .8 + rich * .4));
	float b = fract(beat - at.x * .32);
	float hop = exp(-b * 4.5) * smoothstep(0., .07, b) * heat;
	float hot = 0.;
	for (int k = 0; k < 4; k++) {
		float off = (length((hits[k].xy - at) * vec2(1., 1.6)) - hits[k].z * 1.5) / .13;
		hot += hits[k].w * exp(-off * off) * exp(-hits[k].z * 1.3);
	}
	hot = min(hot, 1.);
	float a = (chance - .5) * 1.6 + .10 * sin(t * .8 + at.x * 5. + chance * 6.) + hot * .9 * (chance - .5);
	vec2 p = VERTEX * INSTANCE_CUSTOM.w * (open + .08 * hop + .45 * hot);
	back = smoothstep(.88, 1., at.y);
	VERTEX = at + vec2(p.x * cos(a) - p.y * sin(a), p.x * sin(a) + p.y * cos(a)) - vec2(0., .012 * hop + .05 * hot);
	UV = (UV + vec2(mod(cell, 8.), floor(cell / 8.))) / vec2(8., 4.);
}
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	COLOR = vec4(mix(duo(c.rgb, tone), c.rgb, .5 + .4 * heat) * mix(.72, 1., back) * mix(.72, 1.02, heat), c.a);
}""")
	room.add_child(meadow)

## Gold leaf that has come loose. It falls slowly, and there is little of it behind the words.
func _leaf() -> void:
	var many := MultiMesh.new()
	many.use_custom_data = true
	many.mesh = _tile()
	many.instance_count = int(34 * wide)
	var rng := RandomNumberGenerator.new()
	rng.seed = 11 + lane.index
	for k in many.instance_count:
		many.set_instance_transform_2d(k, Transform2D.IDENTITY)
		many.set_instance_custom_data(k, Color(rng.randf(), rng.randf(), rng.randf(), rng.randf()))
	leaf = MultiMeshInstance2D.new()
	leaf.multimesh = many
	leaf.material = _look("""shader_type canvas_item;
uniform float wide; uniform float t; uniform float heat; uniform float glow; uniform float bare; varying vec4 paint;""" + GOLD + """
void vertex() {
	vec4 it = INSTANCE_CUSTOM;
	float y = fract(it.y + t * (.018 + .022 * it.z));
	vec2 at = vec2(it.x * wide + .035 * sin(t * (.5 + it.w * .5) + it.z * 20.), y * 1.1 - .05);
	float spin = t * (.7 + it.w) + it.x * 40.;
	vec2 p = VERTEX * (.006 + .011 * it.w) * vec2(1., cos(spin) * .9 + .1);
	float a = spin * .4;
	VERTEX = at + mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * p;
	float words = smoothstep(.42, .52, at.x) * smoothstep(.74, .66, at.y);
	float here = smoothstep(it.z - .1, it.z + .1, .15 + heat * .85 + glow);
	paint = vec4(leaf(.45 + .55 * abs(cos(spin))), here * (1. - (1. - bare) * words) * smoothstep(0., .1, y) * smoothstep(1., .9, y));
}
void fragment() { COLOR = paint; }""")
	room.add_child(leaf)

## A word has landed: `at` is in the window's own room.
func bloom(at: Vector2, strength: float) -> void:
	hits.push_front(Vector4(at.x, at.y, 0, strength))
	hits.resize(4)

func tick(delta: float) -> void:
	for k in 4:
		hits[k].z += delta
	var loud: float = lane.voice.get("voice", 0.0) if lane.voice.get("singing", false) else 0.0
	sound = lerpf(sound, loud, 1.0 - exp(-delta * (16.0 if loud > sound else 5.0)))
	rich = lerpf(rich, clampf(lane.streak / 12.0, 0, 1) * lane.heat, 1.0 - exp(-delta * 1.5))
	glow *= exp(-delta * 1.2)
	flare *= exp(-delta * 1.6)
	flown += delta
	_read(delta)
	var out := smoothstep(0.0, TURN, flown) * smoothstep(FLIGHT, FLIGHT - TURN, flown)
	var room_busy: Vector2 = Vector2(busy.x - scene.top, busy.y) / scene.zoom
	for pair in [["beat", fposmod(stage.beat, 4096.0)], ["heat", lane.heat], ["voice", maxf(sound, flare)], ["rich", rich], ["glow", glow], ["bare", 1.0 - reading], ["t", stage.clock],
			["hits", hits], ["gone_far", out], ["share", share], ["aloft", smoothstep(0.0, 0.5, out) * share], ["roll", 0.6 * sin(PI * clampf(flown / FLIGHT, 0, 1))],
			["busy", room_busy], ["leave", in_figure(scene.leave)], ["pan", sin(stage.clock * 0.19 + lane.index * 1.7)],
			["reading", reading], ["lines", _shade], ["singer", singer],
			["middle", Vector2(_middle, 0.43 - scene.top) / scene.zoom], ["reach", Vector2(_reach, 0.36) / scene.zoom]]:
		put(pair[0], pair[1])
	tree.tick(stage, lane, delta)
	if garden:
		garden.tick(reading, delta)

## The cloud follows the words without a jump.
func _read(delta: float) -> void:
	var here := words.has_area()
	reading = lerpf(reading, float(here), 1.0 - exp(-delta * (7.0 if here else 1.5)))
	if here:
		var wanted := Vector4(words.get_center().x / size.x, words.get_center().y / size.y, words.size.x * 0.72 / size.x, words.size.y * 0.78 / size.y + 0.05)
		_shade = wanted if reading < 0.05 else _shade.lerp(wanted, 1.0 - exp(-delta * 6.0))
	cloud.size = Vector2(_shade.z, _shade.w) * 2 * size
	cloud.position = Vector2(_shade.x, _shade.y) * size - cloud.size / 2
	cloud.modulate.a = reading * 0.60

func take_off(part: float) -> void:
	if flown > FLIGHT + 7:
		flown = 0
		share = part

func ease_off(level: int) -> void:
	leaf.visible = level < 3
	meadow.multimesh.visible_instance_count = -1 if level < 2 else meadow.multimesh.instance_count / 2
