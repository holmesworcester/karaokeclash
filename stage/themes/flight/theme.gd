extends "res://core/theme.gd"

const Fx := preload("res://core/fx.gd")
const Toon := preload("res://core/toon.gd")
const Land := preload("res://themes/flight/land.gd")
const EYE := 12.0
const SPEED := 26.0       ## Of land in a bar.
## Words and gliders keep their depth among themselves but are always nearer than any tree.
const NEAR := "POSITION = PROJECTION_MATRIX * MODELVIEW_MATRIX * vec4(%s, 1.); POSITION.z = mix(POSITION.z, POSITION.w, .9);"
const RING_GAP := 8.0     ## Between the four rings of a count-in.
# High sky, haze at the horizon, sunlight, shade, grass, rock, water, sun height.
const HOURS := [
	[Color("2f7fd6"), Color("ffe3b8"), Color("fff0cf"), Color("6f86b8"), Color("7fb04a"), Color("a88f7c"), Color("1f7f9e"), 0.42],
	[Color("1f8fe8"), Color("cdeeff"), Color("ffffff"), Color("7fa0c8"), Color("62b548"), Color("9aa0a4"), Color("1590b8"), 0.75],
	[Color("4a3f9c"), Color("ffab7a"), Color("ffc79a"), Color("6a5a9a"), Color("8a9a4a"), Color("a8746a"), Color("5a4a9a"), 0.16],
	[Color("0b1747"), Color("3f8f9c"), Color("a8d8e8"), Color("2c3f78"), Color("35785f"), Color("56678c"), Color("12326a"), 0.35],
]

var text := Lyrics.new(face("LilitaOne"))
var back: ShaderMaterial
var world: Node3D
var land: Land
var travel := 0.0
var words := {}        ## Lane -> {line id -> its nodes, its layout and where it is}.
var meshes := {}
var print_: Shader
var ink: Shader
var plain: Shader
var gliders := {}
var fx := Fx.new()
var over: Control
var light: Control
var flash := [0.0, 0.0, 0.0, 0.0]
var roll := [0.0, 0.0, 0.0, 0.0]

func _ready() -> void:
	big_face = "LilitaOne"
	handoffs = true
	text.gap = 0.12
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float t; uniform float bar; uniform float pulse; uniform vec3 high : source_color; uniform vec3 haze : source_color; uniform vec3 light : source_color;
uniform float sun_up; uniform float night; uniform float tilt; uniform int fine;
float h2(vec2 p) { p = fract(p * vec2(123.34, 345.45)); p += dot(p, p + 34.345); return fract(p.x * p.y); }
float vn(vec2 p) { vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h2(i), h2(i + vec2(1., 0.)), f.x), mix(h2(i + vec2(0., 1.)), h2(i + vec2(1., 1.)), f.x), f.y); }
float puff(vec2 p) { float a = .5; float s = 0.; for (int k = 0; k < fine; k++) { s += a * vn(p); p = p * 2.07 + 3.; a *= .5; } return s; }
void fragment() {
	vec2 p = (UV * px - px * .5) / px.y;
	p = mat2(vec2(cos(tilt), sin(tilt)), vec2(-sin(tilt), cos(tilt))) * p;
	float up = -p.y + .02;
	vec3 c = mix(haze, high, pow(clamp(up * 1.75, 0., 1.), .62));
	vec2 s = p - vec2(.34, -sun_up * .42);
	float d = length(s);
	c += light * (exp(-d * 5.5) * .42 + smoothstep(.052, .048, d) * .9) * (1. - night * .55);
	if (up > 0.) {
		if (night > .01) {
			vec2 g = p * 46.; vec2 id = floor(g); float star = h2(id);
			c += night * step(.93, star) * smoothstep(.10, .02, length(fract(g) - .5)) * (.5 + .5 * sin(t * 2. + star * 60.));
			for (int k = 0; k < 2; k++) {
				float x = p.x * 1.6 + float(k) * 2.; float y = .24 + .06 * float(k) + .07 * sin(x * 2.1 + t * .13) + .035 * sin(x * 5.3 - t * .21);
				float v = smoothstep(0., .02, up - y) * exp(-(up - y) * 7.) * (.6 + .4 * vn(vec2(x * 9., t * .3)));
				c += night * v * mix(vec3(.1, .95, .6), vec3(.55, .25, .95), clamp((up - y) * 4., 0., 1.)) * (.5 + .25 * pulse);
			}
		}
		// Two decks of cloud, lit from the side the sun is on.
		for (int k = 0; k < 2; k++) {
			float deck = .24 + .30 * float(k);
			vec2 q = vec2(p.x / (up + deck), 1. / (up + deck)) * (1.15 + .5 * float(k)) + vec2(float(k) * 7. + t * .006, -bar * .055);
			float m = puff(q * 1.5);
			float body = smoothstep(.50, .62, m);
			float lit = smoothstep(-.03, .10, m - puff(q * 1.5 + vec2(.13, -.10)));
			vec3 tone = mix(mix(haze, high, .42) * .92, mix(light, vec3(1.), .4), lit * .75 + .25);
			c = mix(c, tone, body * smoothstep(.0, .16, up) * (.9 - .35 * night));
		}
	}
	COLOR = vec4(c, 1.);
}""")
	world = flat_world(0, EYE)
	(world.get_meta("eye") as Camera3D).far = 330
	land = Land.new()
	land.position.y = -5.2
	world.add_child(land)
	_washed.append_array(land.looks)
	print_ = Shader.new()
	print_.code = """shader_type spatial;
render_mode unshaded;
uniform vec4 base : source_color; uniform vec4 lit : source_color; uniform float cut; uniform float wide; uniform float hot; uniform float dim;
varying float x; varying vec3 n;
void vertex() { x = VERTEX.x; n = NORMAL; """ + NEAR % "VERTEX" + """ }
void fragment() {
	float done = smoothstep(.03, -.03, x / wide - cut);
	vec3 c = mix(base.rgb, lit.rgb, done);
	c = mix(c, vec3(1.), hot * .8);
	float face_ = clamp(n.z, 0., 1.);
	ALBEDO = c * mix(.42 + .16 * n.y, 1., step(.5, face_)) * dim;
}"""
	ink = Shader.new()
	ink.code = "shader_type spatial; render_mode unshaded, cull_front; uniform float width; void vertex() { " + NEAR % "VERTEX + NORMAL * width" + " } void fragment() { ALBEDO = vec3(.002, .004, .022); }"
	plain = Shader.new()
	plain.code = "shader_type spatial; render_mode unshaded, cull_disabled; uniform vec4 color : source_color; uniform float hot; varying vec3 n; void vertex() { n = NORMAL; " + NEAR % "VERTEX" + " } void fragment() { ALBEDO = mix(color.rgb * COLOR.rgb * (.86 + .22 * n.z), vec3(1.), hot); }"
	over = sheet(5, _over)
	light = sheet(6, _light, true)

func new_song() -> void:
	for i in words:
		for it in words[i].values():
			_drop(it)
	words.clear()

func arranged() -> void:
	new_song()
	for it in gliders.values():
		it.body.queue_free()
		it.trail.queue_free()
		for ring in it.rings:
			ring.queue_free()
	gliders.clear()
	for i in rects:
		gliders[i] = _glider(stage.lanes[i].color)

func _drop(set_: Dictionary) -> void:
	for node in set_.nodes:
		node.queue_free()

## A folded dart, with the singer's color under its wings.
func _glider(color: Color) -> Dictionary:
	var body := Node3D.new()
	world.add_child(body)
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	var nose := Vector3(0, 0, -0.62)
	for s in [-1, 1]:
		var tip := Vector3(s * 0.56, 0.11, 0.42)
		var fold := Vector3(s * 0.09, 0.06, 0.40)
		var keel := Vector3(0, -0.17, 0.42)
		for part in [[nose, fold, tip, 1.0], [nose, keel, fold, 0.62], [fold, Vector3(s * 0.3, 0.09, 0.62), tip, 0.85]]:
			for v in ([part[0], part[1], part[2]] if s > 0 else [part[0], part[2], part[1]]):
				tool.set_color(Color(1, 1, 1) * part[3])
				tool.add_vertex(v)
	var look := _coat(color.lerp(Color.WHITE, 0.45))
	var mesh := MeshInstance3D.new()
	mesh.mesh = tool.commit()
	mesh.material_override = look
	body.add_child(mesh)
	var trail := MeshInstance3D.new()
	trail.mesh = ImmediateMesh.new()
	var air := StandardMaterial3D.new()
	air.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	air.vertex_color_use_as_albedo = true
	air.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	air.cull_mode = BaseMaterial3D.CULL_DISABLED
	air.no_depth_test = true
	trail.material_override = air
	world.add_child(trail)
	var rings := []
	for k in 4:
		var ring := Toon.solid(world, Toon.donut(0.88, 1.02), Vector3.ZERO, _coat(color.lerp(Color.WHITE, 0.2)))
		ring.rotation.x = PI / 2
		ring.visible = false
		var label := Label3D.new()
		label.text = str(4 - k)
		label.font = face("LilitaOne")
		label.font_size = 128
		label.outline_size = 34
		label.outline_modulate = Color(0.05, 0.05, 0.16)
		label.pixel_size = 0.0105
		label.rotation.x = -PI / 2
		label.no_depth_test = true
		ring.add_child(label)
		rings.append(ring)
	return {body = body, trail = trail, rings = rings, past = [], high = 0.0, lean = 0.0}

func _coat(color: Color) -> ShaderMaterial:
	var look := ShaderMaterial.new()
	look.shader = plain
	look.set_shader_parameter("color", color)
	return look

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.06, 0.08), rect.size * Vector2(0.88, 0.58))

func _most(i: int) -> int:
	return int(92 * _unit(i))

func _anchor(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, 0.36)

func target(i: int) -> Vector2:
	return _anchor(i)

func word_spot(i: int, id: int) -> Vector2:
	for set_ in words.get(i, {}).values():
		for n in set_.line.words.size():
			if set_.line.words[n].id == id:
				var place: Dictionary = set_.lay.places[n]
				return set_.top + Vector2(place.x + place.w / 2, (place.row + 0.5) * set_.lay.px * text.lead)
	return _anchor(i)

func _solid(letters: String) -> TextMesh:
	if not meshes.has(letters):
		if meshes.size() > 500:
			meshes.clear()
		var it := TextMesh.new()
		it.font = text.font
		it.font_size = 64
		it.pixel_size = 0.01
		it.depth = 0.11
		it.curve_step = 1.0
		it.text = letters
		meshes[letters] = it
	return meshes[letters]

func _set_words(i: int, line: Dictionary) -> Dictionary:
	var lane = stage.lanes[i]
	var lay := text.lay_out(line, lane, _box(i), _most(i))
	var unit: float = 10.8 / stage.size.y
	var pair: Array = stage.lanes[i].role_colors(line.role)
	var tone: Color = stage.lanes[i].color if pair.is_empty() else pair[1]
	var nodes := []
	for n in line.words.size():
		var place: Dictionary = lay.places[n]
		var look := ShaderMaterial.new()
		look.shader = print_
		look.set_shader_parameter("base", Color.WHITE)
		look.set_shader_parameter("lit", tone.lerp(Color.WHITE, 0.08))
		look.set_shader_parameter("wide", maxf(0.01, place.w / lay.px * 0.64))
		look.set_shader_parameter("cut", -0.6)
		look.set_shader_parameter("dim", 1.0)
		var edge := ShaderMaterial.new()
		edge.shader = ink
		edge.set_shader_parameter("width", 0.026)
		look.next_pass = edge
		var node := MeshInstance3D.new()
		node.mesh = _solid(place.text)
		node.material_override = look
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		node.set_meta("at", Vector3(place.x + place.w / 2, lay.height / 2 - (place.row + 0.5) * lay.px * text.lead, 0) * unit)
		node.set_meta("size", lay.px * unit / 0.64)
		world.add_child(node)
		nodes.append(node)
	return {nodes = nodes, lay = lay, line = line, rows = lane.rows, tone = tone, z = -60.0,
		top = text.top_of(line, lane, _box(i), lay, _most(i))}

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	var unit := _unit(i)
	match mark.kind:
		0:
			flash[i] = 1.0
			# The glider feels it: a burst of wind behind the wings, well below the words.
			fx.add("ring", _glider_spot(i), lane.color.lerp(Color.WHITE, 0.4), (58 + 11 * mark.grade) * unit, 0.42)
			fx.add("spark", _glider_spot(i), Color.WHITE, (62 + 8 * mark.grade) * unit, 0.45, {n = 12})
		1:
			fx.add("star", _glider_spot(i), Color(0.75, 0.95, 1), 70 * unit, 0.4, {points = 4})
		2:
			roll[i] = 1.0
		3:
			roll[i] = 1.0
			fx.add("ring", _glider_spot(i), lane.color, 80 * unit, 0.5)
			fx.add("text", _glider_spot(i) + Vector2(minf(rects[i].size.x * 0.27, 330 * unit), 0), Color(1, 0.93, 0.5), 46 * unit, 1.0, {lane = i, text = {1: "LOVELY!", 2: "SOARING!", 3: "SKY HIGH!"}[mark.grade], look = _shout})

func _shout(canvas: CanvasItem, word: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	text.say(canvas, word, spot, px, Color(color, alpha), Color(0.05, 0.08, 0.25, alpha), int(px * 0.24), Vector2.ONE * scale)

func _glider_spot(i: int) -> Vector2:
	var it: Dictionary = gliders[i]
	return rects[i].position + rects[i].size * Vector2(0.5, 0.85 - 0.08 * it.high)

func tick(delta: float) -> void:
	fx.step(delta)
	travel += delta * (stage.rate * SPEED + 1.5)
	var hour := fposmod(hash01(stage.song.id) * 4 + maxf(0, stage.bar) / 48.0, 4.0)
	var a: Array = HOURS[int(hour) % 4]
	var b: Array = HOURS[(int(hour) + 1) % 4]
	var t := smoothstep(0.6, 1.0, fposmod(hour, 1.0))
	var tones := []
	for k in 7:
		tones.append((a[k] as Color).lerp(b[k], t))
	var up: float = lerpf(a[7], b[7], t)
	var night := (1.0 - t if int(hour) == 3 else 0.0) + (t if int(hour) == 2 else 0.0)
	var tilt := 0.028 * sin(stage.bar * PI / 4) + 0.012 * sin(stage.clock * 0.31)
	land.rotation.z = -tilt * 1.0
	land.position.y = -5.2 + 0.12 * sin(stage.bar * PI / 2)
	var sun := Vector3(0.62, 0.25 + up, -0.55).normalized()
	for pair in [["travel", fposmod(travel, 60000.0)], ["sun", sun], ["high", tones[0]], ["haze", tones[1]], ["light", tones[2]], ["shade", tones[3]], ["grass", tones[4]], ["rock", tones[5]], ["deep", tones[6]], ["t", stage.clock], ["pulse", stage.pulse]]:
		land.put(pair[0], pair[1])
	for pair in [["px", stage.size], ["t", stage.clock], ["bar", stage.bar], ["pulse", stage.pulse], ["high", tones[0]], ["haze", tones[1]], ["light", tones[2]], ["sun_up", up], ["night", night], ["tilt", tilt], ["fine", 4 if level < 2 else 2]]:
		back.set_shader_parameter(pair[0], pair[1])
	for i in rects:
		flash[i] *= exp(-delta * 6)
		_fly_words(i, delta)
		_fly_glider(i, delta)
	over.queue_redraw()
	light.queue_redraw()

func ease_off(to: int) -> void:
	super(to)
	land.trees.visible = to < 3

## A line comes up the valley, waits in its row and is sung there. Only then do its words leave.
func _fly_words(i: int, _delta: float) -> void:
	var lane = stage.lanes[i]
	var up: Dictionary = words.get_or_add(i, {})
	var want := {}
	if title_card() < 0.5:
		for line in lane.shown:
			want[line.id] = line
	for id in up.keys():
		if not want.has(id) or up[id].rows != lane.rows or up[id].line.words.size() != want[id].words.size():
			_drop(up[id])
			up.erase(id)
	for id in want:
		if not up.has(id):
			up[id] = _set_words(i, want[id])
		var set_: Dictionary = up[id]
		var line: Dictionary = want[id]
		var lay: Dictionary = set_.lay
		set_.line = line
		var age: float = (stage.bar - line.at) / stage.tempo if stage.rate > 0 else 9.0
		var come := 1.0 - pow(1.0 - clampf(age / 0.55, 0, 1), 3)
		var near: float = 1.0 if lane.line and id == lane.line.id and not line.entry else clampf(1.0 - (line.from - stage.bar - 0.1) * 1.4, 0, 1)
		var z := lerpf(-70.0, lerpf(-2.0, 0.0, smoothstep(0, 1, near)), come)
		set_.z = z
		var middle: Vector2 = set_.top + Vector2(0, lay.height / 2)
		var home := at(middle) * ((EYE - z) / EYE)
		home.z = z
		for n in set_.nodes.size():
			var node: MeshInstance3D = set_.nodes[n]
			var word: Dictionary = line.words[n]
			var since: float = (stage.bar - word.from) / stage.tempo
			var gone: float = (stage.bar - word.to) / stage.tempo
			var place: Vector3 = home + node.get_meta("at")
			place.y += 0.03 * sin(stage.clock * 1.7 + n * 0.9 + place.x)
			var scale: float = node.get_meta("size")
			var turn := Vector3(0.04 * sin(stage.clock * 1.1 + n), 0.07 * sin(stage.clock * 0.9 + n * 0.7), 0)
			var mark: Dictionary = lane.marks.get(word.id, {})
			var look: ShaderMaterial = node.material_override
			if since > 0:
				var jump = exp(-since * 8.0) * (1.0 + 0.25 * mark.get("grade", 0))
				place.z += 1.1 * jump
				place.y += 0.08 * jump
				turn.z = 0.06 * jump * (1 if n % 2 else -1)
			if gone > 0.25:
				# Sung, and away over the singer's shoulder.
				var off := gone - 0.25
				var rise := off * off
				place.y += rise * 15
				place.z += rise * 9
				place.x += rise * place.x * 0.5
				turn.x -= off * 2.2
				scale *= clampf(1.0 - off * 1.7, 0, 1)
			node.visible = scale > 0.02
			node.transform = Transform3D(Basis.from_euler(turn).scaled(Vector3.ONE * maxf(0.001, scale)), place)
			var spot: Dictionary = lay.places[n]
			var done := clampf((Lyrics.edge(lay.tracks[spot.row], stage.bar) - spot.x) / maxf(1.0, spot.w), 0, 1)
			look.set_shader_parameter("cut", done * 1.1 - 0.55 if since > 0 else -0.6)
			look.set_shader_parameter("hot", exp(-maxf(0, since) * 7) if since > 0 else 0.0)
			look.set_shader_parameter("dim", lerpf(0.86, 1.0, near))
			look.set_shader_parameter("lit", (set_.tone as Color).lerp(Color.WHITE, 0.25 if mark else 0.0))
		text.tell(self, lane, stage, line, lay, set_.top, clampf(come * 1.2 - 0.2, 0, 1))

## The dots, the tails and the light lie flat over the solid words.
func _guides(canvas: Control, i: int) -> void:
	for set_ in words.get(i, {}).values():
		if set_.z < -4:
			continue
		var small: float = EYE / (EYE - set_.z)
		var middle: Vector2 = set_.top + Vector2(0, set_.lay.height / 2)
		var world_ := Transform2D(0, Vector2.ONE * small, 0, middle - middle * small)
		text._guide(canvas, set_.lay, set_.line, stage, set_.top, {base = Color.WHITE, lit = set_.tone, rim = Color(0.02, 0.03, 0.12), alpha = clampf((set_.z + 4) / 2, 0, 1), world = world_})

func _fly_glider(i: int, delta: float) -> void:
	var lane = stage.lanes[i]
	var it: Dictionary = gliders[i]
	var voice: Dictionary = lane.voice
	var high: float = 0.35 * sin(stage.clock * 0.8 + i * 2)
	if voice.singing and voice.pitch > 0 and voice.clarity > 0.3:
		high = clampf((voice.pitch - 57) / 9.0, -1, 1.4)
	var was: float = it.high
	it.high = lerpf(it.high, high, 1 - exp(-delta * 6))
	it.lean = lerpf(it.lean, clampf((it.high - was) / maxf(delta, 0.001) * 0.12, -0.6, 0.6), 1 - exp(-delta * 8))
	roll[i] = maxf(0, roll[i] - delta * 1.7)
	var z := -1.5
	var spot := _glider_spot(i) + Vector2(sin(stage.clock * 0.7 + i) * 26 * _unit(i), 0)
	var home := at(spot) * ((EYE - z) / EYE)
	home.z = z
	var size: float = clampf(_unit(i), 0.55, 1.3) * 1.15
	it.body.position = home
	it.body.scale = Vector3.ONE * size * 1.25 * (1 + 0.16 * flash[i])
	it.body.rotation = Vector3(0.52 + atan(home.y / EYE) + it.lean * 0.7, 0.12 * cos(stage.clock * 0.7 + i), 0.22 * cos(stage.clock * 0.7 + i) + TAU * smoothstep(0, 1, roll[i]))
	# Its trail drifts back past the eye.
	it.past.push_front(home + Vector3(0, 0, 0.35 * size))
	if it.past.size() > 34:
		it.past.pop_back()
	for k in it.past.size():
		it.past[k].z += delta * 10.0
	var mesh: ImmediateMesh = it.trail.mesh
	mesh.clear_surfaces()
	if it.past.size() > 2:
		mesh.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
		for k in it.past.size():
			var u = float(k) / it.past.size()
			var half: float = (0.07 + 0.16 * lane.cheer + 0.1 * voice.voice) * size * (1 - u)
			mesh.surface_set_color(Color(lane.color.lerp(Color.WHITE, 0.35 + 0.5 * flash[i]), (0.25 + 0.65 * lane.heat) * (1 - u)))
			mesh.surface_add_vertex(it.past[k] + Vector3(-half, 0, 0))
			mesh.surface_set_color(Color(lane.color.lerp(Color.WHITE, 0.35 + 0.5 * flash[i]), (0.25 + 0.65 * lane.heat) * (1 - u)))
			mesh.surface_add_vertex(it.past[k] + Vector3(half, 0, 0))
		mesh.surface_end()
	# Four rings for the count, one through on each beat.
	for k in 4:
		var ring: MeshInstance3D = it.rings[k]
		var wait := 99.0
		if lane.line and lane.line.entry and stage.rate > 0 and k >= 4 - lane.line.beats.size():
			wait = (lane.line.beats[k - 4 + lane.line.beats.size()] - stage.bar) * 4
		ring.visible = wait < 6 and wait > -0.8
		if not ring.visible:
			continue
		var through := clampf(-wait / 0.8, 0, 1)
		var place := home * 1.0
		place.z = z - maxf(0, wait) * RING_GAP
		place.x *= (EYE - place.z) / (EYE - z)
		place.y *= (EYE - place.z) / (EYE - z) * lerpf(1.0, 0.94, clampf(wait / 6, 0, 1))
		ring.position = place
		ring.scale = Vector3.ONE * size * (0.72 + 0.10 * (1 - pow(1 - through, 3)))
		var label: Label3D = ring.get_child(0)
		label.modulate.a = 1.0 - through
		label.outline_modulate.a = 1.0 - through
		(ring.material_override as ShaderMaterial).set_shader_parameter("hot", 0.8 * (1 - through) if wait < 0 else 0.0)

func _light(canvas: Control) -> void:
	fx.paint(canvas, ["ring", "spark", "star"])

func _over(canvas: Control) -> void:
	for i in rects:
		var lane = stage.lanes[i]
		var unit := _unit(i)
		_guides(canvas, i)
		if stage.callouts and stage.rate > 0 and lane.line and lane.line.entry and lane.state == Lane.READY and not praising(i):
			_shout(canvas, "YOUR TURN IS COMING", rects[i].position + rects[i].size * Vector2(0.5, 0.72), int(34 * unit), 1.0 + 0.05 * stage.pulse, 1.0, lane.color.lerp(Color.WHITE, 0.55))
		var since: float = lane.since_entry(stage.bar, stage.rate)
		if since >= 0 and since < 0.7 and stage.callouts:
			_shout(canvas, "SING!", rects[i].position + rects[i].size * Vector2(0.22, 0.83), int(72 * unit), 1.0 + 1.4 * exp(-since * 16), clampf((0.7 - since) * 5, 0, 1), Color(1, 0.93, 0.5))
	fx.paint(canvas, ["text"])
	var card := title_card()
	if card > 0:
		var u: float = stage.size.y / 1080
		var mid: Vector2 = stage.size * Vector2(0.5, 0.4)
		var px := int(150 * u)
		while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.84:
			px = int(px * 0.92)
		_shout(canvas, stage.song.title, mid, px, 1.0, card, Color.WHITE)
		_shout(canvas, stage.song.artist, mid + Vector2(0, px * 0.95), int(56 * u), 1.0, card, Color(1, 0.93, 0.6))
