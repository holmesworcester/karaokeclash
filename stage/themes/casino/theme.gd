extends "res://core/theme.gd"

const Fx := preload("res://core/fx.gd")
const Toon := preload("res://core/toon.gd")
const Coins := preload("res://themes/casino/coins.gd")
const GOLD := Color(1.0, 0.82, 0.3)
const CREAM := Color(1, 0.95, 0.85)
const WINE := Color(0.12, 0.02, 0.07)
const PRAISE := {3: "JACKPOT!", 2: "BIG WIN!", 1: "WINNER!"}
const FACES := ["7", "★", "BAR", "777", "$", "♥", "♠", "♦"]

var text := Lyrics.new(face("LilitaOne"))
var sign_ := Lyrics.new(face("Bungee"))
var back: ShaderMaterial
var world: Node3D
var coins: Coins
var wheel: Node3D
var props: Array[Node3D] = []
var over: Control
var light: Control
var fx := Fx.new()
var machines := {}
var reels := {}                       ## Lane -> {id, at}: when these reels began to turn.
var purse := [0.0, 0.0, 0.0, 0.0]     ## What the counter shows, on its way to what was won.
var won := [0, 0, 0, 0]
var lever := [0.0, 0.0, 0.0, 0.0]
var win := [0.0, 0.0, 0.0, 0.0]
var counted := [0, 0, 0, 0]
var tile_box := StyleBoxFlat.new()

func _ready() -> void:
	big_face = "Bungee"
	text.gap = 0.32
	text.lead = 1.5
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float t; uniform float bar; uniform float pulse; uniform vec4 music; uniform float joy;
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
void fragment() {
	vec2 p = (UV * px - px * .5) / px.y;
	float floor_ = .16;
	vec3 c = mix(vec3(.10, .01, .09), vec3(.30, .03, .13), smoothstep(-.6, .3, p.y));
	// Deco fans on the wall.
	vec2 q = p * vec2(5., 5.); q.x += step(1., mod(q.y, 2.)) * .5;
	vec2 f = vec2(fract(q.x) - .5, fract(q.y));
	float d = length(f - vec2(0., 1.));
	c += vec3(.55, .28, .06) * smoothstep(.02, .0, abs(fract(d * 4.) - .5) - .035) * step(d, 1.) * .16;
	// Beams that sweep across the room on the bar.
	for (int k = 0; k < 5; k++) {
		float a = sin(bar * 1.5708 + float(k) * 1.7) * .55;
		vec2 o = vec2((float(k) - 2.) * .42, -.62);
		vec2 v = p - o;
		float w = abs(v.x * cos(a) - v.y * sin(a)) / (.02 + v.y * .13);
		vec3 tone = k % 2 == 0 ? vec3(1., .55, .2) : vec3(.85, .2, 1.);
		c += tone * exp(-w * w * 2.) * step(0., v.y) * (.1 + .14 * pulse + .2 * joy) * smoothstep(1.3, .1, v.y);
	}
	// Lamps out of focus.
	for (int k = 0; k < 2; k++) {
		vec2 g = p * (6. + 3. * float(k)) + vec2(t * .04, float(k) * 3.);
		vec2 id = floor(g);
		vec2 o = fract(g) - .5 - (vec2(h1(id), h1(id + 4.)) - .5) * .5;
		float on = .4 + .6 * sin(t * 2. + h1(id) * 6.28);
		c += mix(vec3(1., .6, .2), vec3(1., .25, .5), h1(id + 9.)) * smoothstep(.23, .19, length(o)) * .09 * on * step(p.y, floor_);
	}
	if (p.y > floor_) {
		float z = .16 / (p.y - floor_ + .02);
		vec2 w = vec2(p.x * z * 2.2, z * 1.6 + bar * .5);
		vec2 r = fract(w) - .5; vec2 id = floor(w);
		float dia = abs(r.x) + abs(r.y);
		vec3 rug = mix(vec3(.36, .03, .08), vec3(.10, .02, .16), mod(id.x + id.y, 2.));
		rug = mix(rug, vec3(.95, .62, .16), smoothstep(.04, .0, abs(dia - .42)) + .7 * smoothstep(.12, .09, dia));
		c = mix(rug * (.35 + .25 * pulse), vec3(.25, .03, .12), clamp(z * .11, 0., 1.));
	}
	c *= 1. - .5 * dot(p, p) * .7;
	COLOR = vec4(c, 1.);
}""")
	world = flat_world(0, 16)
	var air: Environment = world.get_meta("air")
	var room := ShaderMaterial.new()
	room.shader = Shader.new()
	# What the gold reflects: rows of warm lamps in a dark red room.
	room.shader.code = """shader_type sky;
void sky() {
	vec3 d = EYEDIR;
	vec3 c = mix(vec3(.10, .01, .03), vec3(.95, .45, .16), smoothstep(-.3, .9, d.y) * .5);
	c += vec3(1.7, 1.2, .7) * smoothstep(.35, .5, sin(d.x * 9.) * sin(d.y * 12. + 1.)) * step(0., d.y + .2);
	c += vec3(.8, .15, .7) * smoothstep(.75, 1., sin(d.x * 4. + 2.)) * .6;
	COLOR = c;
}"""
	air.sky = Sky.new()
	air.sky.sky_material = room
	air.sky.radiance_size = Sky.RADIANCE_SIZE_128
	air.sky.process_mode = Sky.PROCESS_MODE_QUALITY
	air.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	air.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	air.ambient_light_energy = 0.7
	air.glow_enabled = true
	air.glow_intensity = 0.7
	air.glow_bloom = 0.0
	air.glow_hdr_threshold = 1.05
	air.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
	_wheel()
	_toys()
	coins = Coins.new()
	world.add_child(coins)
	over = sheet(5, _over)
	light = sheet(6, _light, true)
	words_on_top()
	tile_box.set_corner_radius_all(16)
	tile_box.anti_aliasing = true

static func metal(color: Color, rough := 0.25, shine := 0.95) -> StandardMaterial3D:
	var it := StandardMaterial3D.new()
	it.albedo_color = color
	it.metallic = shine
	it.roughness = rough
	return it

static func lamp(color: Color, power := 1.6) -> StandardMaterial3D:
	var it := StandardMaterial3D.new()
	it.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	it.albedo_color = color * power
	return it

func _wheel() -> void:
	wheel = Node3D.new()
	wheel.position = Vector3(0, 0.6, -9)
	wheel.rotation.x = 0.35
	world.add_child(wheel)
	var gold := metal(Color(1, 0.72, 0.28))
	var spin := Node3D.new()
	spin.name = "spin"
	wheel.add_child(spin)
	Toon.solid(wheel, Toon.donut(6.1, 6.9), Vector3.ZERO, metal(Color(0.35, 0.13, 0.05), 0.3, 0.4)).rotation.x = PI / 2
	Toon.solid(wheel, Toon.donut(5.95, 6.15), Vector3(0, 0, 0.25), gold).rotation.x = PI / 2
	for k in 37:
		var part := BoxMesh.new()
		part.size = Vector3(0.84, 1.5, 0.2)
		var pocket := Toon.solid(spin, part, Vector3.ZERO, metal(Color(0.45, 0.45, 0.5) if k == 0 else (Color(0.86, 0.82, 0.74) if k % 2 else Color(0.03, 0.03, 0.04)), 0.35, 0.3))
		var a := TAU * k / 37
		pocket.position = Vector3(sin(a), cos(a), 0) * 5.2
		pocket.rotation.z = -a
		var fin := BoxMesh.new()
		fin.size = Vector3(0.06, 1.5, 0.34)
		var rail := Toon.solid(spin, fin, Vector3(sin(a + PI / 37), cos(a + PI / 37), 0) * 5.2, gold)
		rail.rotation.z = -a - PI / 37
	Toon.solid(spin, Toon.can(4.4, 4.4, 0.3, 48), Vector3.ZERO, metal(Color(0.3, 0.1, 0.05), 0.3, 0.4)).rotation.x = PI / 2
	Toon.solid(spin, Toon.can(0.5, 1.1, 1.2), Vector3(0, 0, 0.6), gold).rotation.x = PI / 2
	for k in 4:
		var arm := Toon.solid(spin, Toon.pill(0.16, 5.2), Vector3(0, 0, 0.7), gold)
		arm.rotation.z = k * PI / 4

func _toys() -> void:
	var die := BoxMesh.new()
	die.size = Vector3.ONE * 1.2
	var spots := {Vector3(0, 0, 1): 1, Vector3(1, 0, 0): 2, Vector3(0, 1, 0): 3, Vector3(0, -1, 0): 4, Vector3(-1, 0, 0): 5, Vector3(0, 0, -1): 6}
	for n in 5:
		var toy := Node3D.new()
		world.add_child(toy)
		if n % 2 == 0:
			Toon.solid(toy, die, Vector3.ZERO, metal(Color(0.93, 0.9, 0.84), 0.15, 0.1))
			for side: Vector3 in spots:
				var a := side.cross(Vector3(0.31, 0.52, 0.8)).abs().round() if false else (Vector3.RIGHT if absf(side.x) < 0.5 else Vector3.UP)
				var b := side.cross(a)
				for dot: Vector2 in {1: [Vector2.ZERO], 2: [Vector2(-1, -1), Vector2(1, 1)], 3: [Vector2(-1, -1), Vector2.ZERO, Vector2(1, 1)],
						4: [Vector2(-1, -1), Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1)], 5: [Vector2(-1, -1), Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1), Vector2.ZERO],
						6: [Vector2(-1, -1), Vector2(1, 1), Vector2(1, -1), Vector2(-1, 1), Vector2(-1, 0), Vector2(1, 0)]}[spots[side]]:
					Toon.solid(toy, Toon.ball(0.11), side * 0.58 + (a * dot.x + b * dot.y) * 0.32, metal(Color(0.03, 0.03, 0.05), 0.4, 0))
		else:
			for k in 3:
				var tone: Color = [Color(0.25, 0.25, 0.3), Color(0.05, 0.05, 0.06), Color(0.5, 0.48, 0.5)][(n + k) % 3]
				Toon.solid(toy, Toon.can(0.6, 0.6, 0.15), Vector3(0.05 * k, 0.17 * k, 0), metal(tone, 0.4, 0.1))
				Toon.solid(toy, Toon.can(0.42, 0.42, 0.16), Vector3(0.05 * k, 0.17 * k, 0), metal(Color(0.95, 0.9, 0.8), 0.4, 0))
				Toon.solid(toy, Toon.can(0.33, 0.33, 0.17), Vector3(0.05 * k, 0.17 * k, 0), metal(tone, 0.4, 0.1))
		props.append(toy)

## A cabinet: a gold frame, a neon tube, a ring of bulbs and an arm to pull.
func _machine(i: int) -> Dictionary:
	var rect: Rect2 = rects[i].grow(-stage.size.y * 0.018)
	var box := Node3D.new()
	world.add_child(box)
	box.position = at(rect.get_center())
	var w = rect.size.x / stage.size.y * 10.8
	var h = rect.size.y / stage.size.y * 10.8
	var tone: Color = stage.lanes[i].color
	var gold := metal(tone, 0.28, 0.75)  # Enamel, in the singer's color.
	var neon := lamp(tone)
	var glass := QuadMesh.new()
	glass.size = Vector2(w - 0.3, h - 0.3)
	var dark := StandardMaterial3D.new()
	dark.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	dark.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	dark.albedo_color = Color(tone.darkened(0.62), 0.72)  # Tinted glass.
	Toon.solid(box, glass, Vector3(0, 0, -0.35), dark)
	for s in [-1, 1]:
		Toon.solid(box, Toon.pill(0.17, h + 0.1), Vector3(s * (w / 2 - 0.1), 0, -0.1), gold)
		Toon.solid(box, Toon.pill(0.045, h - 0.62), Vector3(s * (w / 2 - 0.36), 0, -0.1), neon)
		Toon.solid(box, Toon.pill(0.17, w + 0.1), Vector3(0, s * (h / 2 - 0.1), -0.1), gold).rotation.z = PI / 2
		Toon.solid(box, Toon.pill(0.045, w - 0.62), Vector3(0, s * (h / 2 - 0.36), -0.1), neon).rotation.z = PI / 2
	var bulbs := MultiMeshInstance3D.new()
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.use_colors = true
	many.mesh = Toon.ball(0.075)
	var glow := StandardMaterial3D.new()
	glow.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	glow.vertex_color_use_as_albedo = true
	bulbs.material_override = glow
	var across := roundi(w / 0.46)
	var down := roundi(h / 0.46)
	many.instance_count = 2 * (across + down)
	var n := 0
	for pair in [[Vector2(-1, 1), Vector2(1, 1), across], [Vector2(1, 1), Vector2(1, -1), down], [Vector2(1, -1), Vector2(-1, -1), across], [Vector2(-1, -1), Vector2(-1, 1), down]]:
		for k in pair[2]:
			var p: Vector2 = pair[0].lerp(pair[1], float(k) / pair[2]) * Vector2(w / 2 - 0.1, h / 2 - 0.1)
			many.set_instance_transform(n, Transform3D(Basis.IDENTITY, Vector3(p.x, p.y, 0.08)))
			n += 1
	bulbs.multimesh = many
	box.add_child(bulbs)
	var out := 1.0 if rects[i].get_center().x > stage.size.x / 2 + 1 or rects.size() == 1 else -1.0
	var arm := Node3D.new()
	arm.position = Vector3(out * (w / 2 - 0.42), -h * 0.12, 0.35)
	box.add_child(arm)
	Toon.solid(arm, Toon.pill(0.075, h * 0.34), Vector3(0, h * 0.17, 0), metal(Color(0.85, 0.87, 0.9), 0.15))
	Toon.solid(arm, Toon.ball(0.2), Vector3(0, h * 0.35, 0), metal(tone, 0.15, 0.2))
	Toon.solid(arm, Toon.can(0.2, 0.2, 0.24), Vector3.ZERO, gold).rotation.z = PI / 2
	return {box = box, neon = neon, bulbs = many, arm = arm, tone = tone, w = w, h = h}

func arranged() -> void:
	for m in machines.values():
		m.box.queue_free()
	machines.clear()
	for i in rects:
		machines[i] = _machine(i)

func new_song() -> void:
	won = [0, 0, 0, 0]
	purse = [0.0, 0.0, 0.0, 0.0]

func tick(delta: float) -> void:
	fx.step(delta)
	coins.step(delta)
	var joy := 0.0
	for i in machines:
		var lane = stage.lanes[i]
		var m: Dictionary = machines[i]
		win[i] *= exp(-delta * 1.6)
		lever[i] *= exp(-delta * 5.0)
		purse[i] = lerpf(purse[i], won[i], 1 - exp(-delta * 9))
		joy = maxf(joy, win[i])
		if lane.count != counted[i]:
			if lane.count == 0 and lane.state == Lane.SING and counted[i] == 1:
				lever[i] = 1.0
			counted[i] = lane.count
		var knock := 0.09 * sin(stage.clock * 60) * maxf(0, win[i] - 0.5)
		m.arm.rotation.x = 1.5 * sin(PI * clampf(lever[i], 0, 1)) + (0.18 * stage.pulse if lane.count > 0 else 0.0)
		m.box.scale = Vector3.ONE * (1.0 + 0.012 * stage.pulse * lane.heat)
		m.box.rotation.z = knock * 0.12
		var tone: Color = m.tone
		m.neon.albedo_color = tone * (0.25 + 1.0 * lane.heat + 0.7 * stage.pulse * lane.heat + win[i])
		var many: MultiMesh = m.bulbs
		var step := floori(stage.beat * (4 if win[i] > 0.4 else (2 if lane.count > 0 else 1)))
		for k in many.instance_count:
			var on := 0.0
			if win[i] > 0.35:
				on = 1.0 if (k + step) % 2 == 0 else 0.35
			elif lane.state == Lane.REST:
				on = 0.16 + 0.1 * sin(stage.clock * 1.5 + k * 1.9)
			elif lane.state == Lane.READY or lane.state == Lane.COUNT:
				# The lamps fill the frame as the turn comes closer.
				var full := clampf(1.0 - lane.to_go / Lane.NOTICE, 0, 1) * many.instance_count
				on = 1.0 if k < full else 0.12
			else:
				on = 1.0 if posmod(k - step, 4) == 0 else 0.4
			many.set_instance_color(k, m.tone.lerp(Color(1, 0.95, 0.85), 0.55) * (0.25 + 1.5 * on))
	wheel.get_node("spin").rotation.z = -stage.bar * TAU / 16 - stage.clock * 0.05
	var where := [Vector3(-8.2, 3.6, -4), Vector3(8.4, 3.2, -5), Vector3(-8.6, -2.8, -3), Vector3(8.4, -3.4, -4), Vector3(0.2, -4.6, -4)]
	for n in props.size():
		var toy := props[n]
		toy.position = where[n] + Vector3(0, 0.3 * sin(stage.clock * 0.9 + n) + 0.18 * stage.pulse, 0)
		toy.rotation = Vector3(stage.clock * 0.33 + n, stage.clock * 0.41 + n * 2, stage.bar * 0.4 + n)
	for pair in [["px", stage.size], ["t", stage.clock], ["bar", stage.bar], ["pulse", stage.pulse], ["joy", joy]]:
		back.set_shader_parameter(pair[0], pair[1])
	over.queue_redraw()
	light.queue_redraw()

func ease_off(to: int) -> void:
	super(to)
	var air: Environment = world.get_meta("air")
	air.glow_enabled = to < 2

## The middle of a word's tile on the screen.
func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else rects[i].get_center()

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.08, 0.13), rect.size * Vector2(0.84, 0.54))

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960 * 1.25)

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not machines.has(i):
		return
	var unit := _unit(i)
	# Coins and sparks fly from above the word, never over it.
	var spot := word_spot(i, mark.id) - Vector2(0, 52 * unit)
	match mark.kind:
		0:
			won[i] += 50 * mark.grade
			coins.throw(at(spot, 0.6), 1 + mark.grade, 0.75 * unit)
		1:
			won[i] += 100
			fx.add("spark", spot, Color(1, 0.95, 0.7), 110 * unit, 0.45, {n = 9})
		2:
			won[i] += 200
			coins.throw(at(spot, 0.6), 7, unit)
		3:
			won[i] += 500 * mark.grade
			win[i] = 0.5 + 0.25 * mark.grade
			for k in 3:
				coins.throw(at(rects[i].position + rects[i].size * Vector2(0.25 + 0.25 * k, 0.9), 0.8), 3 + 3 * mark.grade, 1.15 * unit)
			fx.add("text", rects[i].position + rects[i].size * Vector2(0.5, 0.83), GOLD, 62 * unit, 1.2, {lane = i, text = PRAISE[mark.grade], look = _shout})

func _shout(canvas: CanvasItem, word: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	sign_.say(canvas, word, spot + Vector2(0, px * 0.09), px, Color(0.6, 0.12, 0.05, alpha), Color(WINE, alpha), int(px * 0.28), Vector2.ONE * scale)
	sign_.say(canvas, word, spot, px, Color(color.lerp(Color.WHITE, 0.4 * stage.pulse), alpha), Color(0.6, 0.12, 0.05, alpha), int(px * 0.1), Vector2.ONE * scale)

func _light(canvas: Control) -> void:
	fx.paint(canvas, ["ring", "spark"])

func _over(canvas: Control) -> void:
	var card := title_card()
	for i in rects:
		_panel(canvas, i)
	fx.paint(canvas, ["text"])
	if card > 0:
		var u: float = stage.size.y / 1080
		var mid: Vector2 = stage.size / 2
		canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0.02, 0, 0.02, 0.34 * card))
		var px := int(130 * u)
		while px > 30 and sign_.width(stage.song.title.to_upper(), px) > stage.size.x * 0.84:
			px = int(px * 0.92)
		_shout(canvas, stage.song.title.to_upper(), mid - Vector2(0, 24 * u), px, 1.0, card, GOLD)
		text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.9), int(54 * u), Color(1, 1, 1, card))

func _chip(canvas: Control, spot: Vector2, r: float, tone: Color, turn: float) -> void:
	canvas.draw_circle(spot + Vector2(0, r * 0.09), r * 1.04, Color(0, 0, 0, 0.5), true, -1, true)
	canvas.draw_circle(spot, r, tone.darkened(0.25), true, -1, true)
	for k in 8:
		canvas.draw_arc(spot, r * 0.87, turn + k * PI / 4, turn + k * PI / 4 + 0.34, 6, Color(1, 0.98, 0.92), r * 0.24)
	canvas.draw_circle(spot, r * 0.72, Color(1, 0.98, 0.92), true, -1, true)
	canvas.draw_circle(spot, r * 0.66, tone.darkened(0.45), true, -1, true)

func _panel(canvas: Control, i: int) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var unit := _unit(i)
	var mid := rect.get_center().x
	if won[i] > 0:
		var sum := "%06d" % roundi(purse[i])
		var px := int(28 * unit)
		var near: float = clampf((won[i] - purse[i]) / 200.0, 0, 1)
		var w := sign_.width(sum, px)
		var spot := Vector2(rect.end.x - 62 * unit - w / 2, rect.position.y + 50 * unit)
		tile_box.set_corner_radius_all(int(9 * unit))
		tile_box.bg_color = Color(0.02, 0, 0.01, 0.85)
		tile_box.set_border_width_all(int(2 * unit))
		tile_box.border_color = GOLD.darkened(0.3)
		canvas.draw_style_box(tile_box, Rect2(spot - Vector2(w / 2 + 12 * unit, 20 * unit), Vector2(w + 24 * unit, 40 * unit)))
		sign_.say(canvas, sum, spot, px, GOLD.lerp(Color.WHITE, near), WINE, 0, Vector2.ONE * (1 + 0.08 * near))
	var low := rect.position.y + rect.size.y * 0.81
	if lane.line and lane.line.entry and lane.to_go > 0 and stage.rate > 0 and lane.count > 0:
		var into: float = lane.into
		var r := 50 * unit
		var fall := pow(1.0 - minf(1.0, into * 5), 2)
		for k in 4:
			var used: bool = k > 4 - lane.count
			var mine: bool = k == 4 - lane.count
			var spot := Vector2(mid + (k - 1.5) * r * 2.25, low)
			if used:
				continue
			var grow := 1.0 + (0.9 * fall if mine else -0.18)
			_chip(canvas, spot, r * grow, lane.color if mine else lane.color.darkened(0.5), stage.clock * 1.5 if mine else 0.3 * k)
			sign_.say(canvas, str(4 - k), spot, int(56 * unit * grow), Color.WHITE if mine else Color(1, 1, 1, 0.5))
	elif lane.line and lane.line.entry and lane.state == Lane.READY and stage.rate > 0 and stage.callouts and not praising(i):
		_shout(canvas, "YOU'RE NEXT", Vector2(mid, low), int(62 * unit), 1.0 + 0.07 * stage.pulse, 1.0, lane.color.lerp(Color.WHITE, 0.3))
	var since: float = lane.since_entry(stage.bar, stage.rate)
	if since >= 0 and since < 0.7 and stage.callouts:
		_shout(canvas, "SING!", Vector2(mid, low), int(92 * unit), 1.0 + 1.4 * exp(-since * 18), clampf((0.7 - since) * 5, 0, 1), GOLD)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var tone := [lane.color]
	var tile := func(on: Control, word: Dictionary, place: Dictionary, px: int, fade_: float) -> void:
		var part: float = stage.bar - word.from
		var hit: Dictionary = lane.marks.get(word.id, {})
		var since: float = (stage.bar - word.from) / stage.tempo
		var body := Color(1, 0.97, 0.9)
		if part > 0:
			body = tone[0].lerp(Color.WHITE, 0.12 if hit else 0.35)
			body = body.lerp(Color.WHITE, 0.7 * exp(-maxf(0, since) * 7))
		tile_box.set_corner_radius_all(int(px * 0.2))
		tile_box.set_border_width_all(0)
		var half := Vector2(place.w / 2 + px * 0.2, px * 0.64)
		tile_box.bg_color = Color(0, 0, 0, 0.55 * fade_)
		on.draw_style_box(tile_box, Rect2(-half + Vector2(0, px * 0.09), half * 2))
		tile_box.bg_color = Color(body.darkened(0.32), fade_)
		on.draw_style_box(tile_box, Rect2(-half + Vector2(0, px * 0.045), half * 2))
		tile_box.bg_color = Color(body, fade_)
		on.draw_style_box(tile_box, Rect2(-half, half * 2))
		tile_box.bg_color = Color(1, 1, 1, 0.45 * fade_)
		on.draw_style_box(tile_box, Rect2(-half + Vector2(px * 0.06, px * 0.05), Vector2(half.x * 2 - px * 0.12, half.y * 0.55)))
	# The reels stop on the words long before anybody sings them.
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		tone[0] = lane.color if pair.is_empty() else pair[1]
		var age: float = (stage.bar - line.at) / stage.tempo
		var roll := func(n: int) -> Array:
			var t := (age - n * 0.035) / 0.3
			if t >= 1.0 or stage.rate <= 0:
				return ["", 1.0]
			if t < 0:
				return [FACES[n % FACES.size()], 0.9]
			var turn := t * 3.0
			return ["" if turn > 2.5 else FACES[(n * 3 + int(turn + 0.5)) % FACES.size()], minf(0.99, absf(cos(PI * turn)))]
		return {base = Color(0.16, 0.03, 0.09), lit = Color(0.16, 0.02, 0.06), rim = Color.WHITE, edge = 0.0, pop = 0.12, lift = 0.2, tilt = 0.03,
			tile = tile, roll = roll, dot = CREAM, dot_lit = tone[0], dot_rim = WINE}
	text.read(canvas, lane, stage, _box(i), int(74 * _unit(i)), look, alpha)
