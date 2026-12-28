extends "res://core/theme.gd"

const Fx := preload("res://core/fx.gd")
const Toon := preload("res://core/toon.gd")
const Puff := preload("res://themes/gameshow/puff.gd")
const Snack := preload("res://themes/gameshow/snack.gd")
const INK := Color(0.16, 0.03, 0.2)
const HOT := Color(1.0, 0.16, 0.42)
const SUN := Color(1.0, 0.88, 0.12)
const PRAISE := {1: ["いいね!", "ピンポン♪", "OK!!"], 2: ["すごい!", "かわいい!", "うまい!"], 3: ["天才!!", "最高!!", "神!!"]}

var telop := Lyrics.new(face("DelaGothicOne"))
var round_ := Lyrics.new(face("LilitaOne"))
var back: ShaderMaterial
var world: Node3D
var over: Control
var front: Control
var fx := Fx.new()
var snacks := {}
var parade: Array[Node3D] = []
var glove: Node3D
var glove_at := Vector2(-900, -900)
var joy := [0.0, 0.0, 0.0, 0.0]
var flower := {}       ## Lane -> when its flower circle was drawn.
var loves := [0, 0, 0, 0]

func _ready() -> void:
	big_face = "DelaGothicOne"
	telop.gap = 0.2
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float t; uniform float bar; uniform float pulse; uniform float joy;
void fragment() {
	vec2 p = (UV * px - px * .5) / px.y;
	float look = mod(floor(bar / 8.), 3.);
	vec3 a = look < 1. ? vec3(1., .47, .68) : (look < 2. ? vec3(.22, .72, .95) : vec3(1., .72, .16));
	vec3 b = look < 1. ? vec3(1., .66, .80) : (look < 2. ? vec3(.45, .85, .99) : vec3(1., .84, .35));
	vec2 o = p - vec2(0., .1);
	float ray = fract(atan(o.y, o.x) / 6.28318 * 16. + bar * .25);
	vec3 c = mix(a, b, smoothstep(0., .02, ray) * smoothstep(.52, .5, ray));
	// Dots that grow with the beat.
	vec2 q = mat2(vec2(.7071, .7071), vec2(-.7071, .7071)) * p * 7. + vec2(bar * .5, 0.);
	float d = length(fract(q) - .5);
	c = mix(c, vec3(1.), .30 * smoothstep(.03, 0., d - .17 - .06 * pulse));
	// Hills of candy at the foot of the screen.
	for (int k = 0; k < 3; k++) {
		float f = float(k);
		float x = p.x * (2.2 - .4 * f) + f * 1.7 + bar * .125 * (1. + f);
		float hill = .30 + .055 * f - .07 * abs(sin(x * 1.6)) - .02 * pulse * (1. - f * .3);
		vec3 tone = k == 0 ? vec3(.72, .52, .98) : (k == 1 ? vec3(.40, .88, .78) : vec3(1., .95, .62));
		if (p.y > hill) {
			c = tone * (.93 + .07 * step(.5, fract(x * 2.5 + p.y * 5.)));
			if (p.y < hill + .012) c = vec3(1.);
		}
	}
	c += .12 * joy;
	COLOR = vec4(c, 1.);
}""")
	world = flat_world(-10, 22)
	for n in 6:
		var it := Node3D.new()
		world.add_child(it)
		match n % 3:
			0:  # Shrimp tempura, with wings, for no reason.
				for k in 6:
					var a := k * 0.32
					Toon.solid(it, Toon.ball(0.42 - 0.035 * k), Vector3(sin(a) * 1.5 - 0.7, cos(a) * 1.5 - 1.0, 0), Toon.paint(Color(1, 0.72, 0.28) if k < 5 else Color(1, 0.35, 0.25), 0.05))
				for s in [-1, 1]:
					var wing := Toon.solid(it, Toon.ball(0.5), Vector3(-0.35, 0.75, s * 0.35), Toon.paint(Color.WHITE, 0.04), Vector3(0.5, 1.1, 0.18))
					wing.rotation = Vector3(s * 0.5, 0, 0.5)
					wing.name = "wing%d" % (s + 1)
			1:  # A cloud that is pleased to see you.
				for k in 4:
					Toon.solid(it, Toon.ball([0.62, 0.8, 0.7, 0.5][k]), Vector3([-0.95, -0.2, 0.6, 1.2][k], [0, 0.22, 0.1, -0.05][k], 0), Toon.paint(Color.WHITE, 0.05, 0))
				for s in [-1, 1]:
					Toon.solid(it, Toon.ball(0.09), Vector3(s * 0.3, 0.1, 0.8), Toon.paint(INK, 0, 0), Vector3(1, 1.4, 0.5))
			2:  # A star.
				Toon.solid(it, Puff.mesh(Puff.round_(50, func(a: float) -> float: return 0.72 + 0.26 * sin(a * 5 + PI / 2 - PI) * -1), 0.3, 0.4), Vector3.ZERO, Toon.paint([SUN, Color(1, 0.5, 0.75)][n / 3], 0.05, 0.6))
		parade.append(it)
	_make_glove()
	over = sheet(5, _over)
	front = sheet(7, _front)
	words_on_top()

func _make_glove() -> void:
	glove = Node3D.new()
	world.add_child(glove)
	var white := Toon.paint(Color.WHITE, 0.05, 0.2)
	Toon.solid(glove, Toon.ball(0.62), Vector3(0, 0, 0), white, Vector3(1, 0.95, 0.75))
	Toon.solid(glove, Toon.pill(0.21, 1.35), Vector3(-0.28, -0.85, 0.1), white)
	for k in 3:
		Toon.solid(glove, Toon.ball(0.24), Vector3(0.02 + k * 0.26, -0.42 + k * 0.05, 0.3), white, Vector3(0.85, 1.1, 1))
	Toon.solid(glove, Toon.pill(0.18, 0.85), Vector3(-0.62, -0.02, 0.22), white).rotation.z = 0.7
	Toon.solid(glove, Toon.can(0.46, 0.52, 0.42), Vector3(0.1, 0.72, 0), Toon.paint(HOT, 0.05))
	for s in [-1, 1]:
		var wing := Toon.solid(glove, Toon.ball(0.5), Vector3(0.1 + s * 0.85, 0.85, -0.2), white, Vector3(1.25, 0.5, 0.25))
		wing.name = "wing%d" % (s + 1)

func arranged() -> void:
	for it in snacks.values():
		it.queue_free()
	snacks.clear()
	for i in rects:
		var it := Snack.new(i, stage.lanes[i].color)
		world.add_child(it)
		it.scale = Vector3.ONE * _tall(i) * 10.8 / stage.size.y
		it.position = at(_stand(i), 1.0)
		# The eye stands back at 22, and these stand one step nearer to it.
		it.position.x *= 21.0 / 22.0
		it.position.y *= 21.0 / 22.0
		snacks[i] = it

func new_song() -> void:
	loves = [0, 0, 0, 0]
	flower.clear()

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func _tall(i: int) -> float:
	return minf(rects[i].size.y * (0.46 if rects.size() < 3 else 0.34), rects[i].size.x * 0.3)

func _right(i: int) -> bool:
	return rects[i].get_center().x > stage.size.x / 2 + 1 or (rects.size() == 2 and rects[i].position.y > 1)

## Beside the snack, under the words: for counts and praise.
func _beside(i: int) -> Vector2:
	var stand := _stand(i)
	var side := -1.0 if _right(i) else 1.0
	if rects.size() == 1:
		return Vector2(stand.x + (1.0 if loves[i] % 8 < 4 else -1.0) * _tall(i) * 1.3, stand.y)
	return Vector2(stand.x + side * minf(_tall(i) * 1.7, rects[i].size.x * 0.36), rects[i].end.y - rects[i].size.y * 0.155)

func _stand(i: int) -> Vector2:
	var rect: Rect2 = rects[i]
	var tall := _tall(i)
	if rects.size() == 1:
		return Vector2(rect.get_center().x, rect.end.y - tall * 0.68)
	return Vector2(rect.end.x - tall * 0.72 if _right(i) else rect.position.x + tall * 0.72, rect.end.y - tall * 0.66)

func tick(delta: float) -> void:
	fx.step(delta)
	var most := 0.0
	var next := -1
	for i in snacks:
		var lane = stage.lanes[i]
		joy[i] *= exp(-delta * 1.7)
		most = maxf(most, joy[i])
		snacks[i].pose(stage.beat + i * 0.0, stage.clock, lane.heat, clampf(lane.voice.get("voice", 0.0) * 1.2, 0, 1), clampf(joy[i] * 1.4 - 0.4, 0, 1), -0.25 if _right(i) else 0.25)
		if lane.line and lane.line.entry and lane.to_go > 0 and lane.to_go < 2.0 and stage.rate > 0 and (next < 0 or lane.to_go < stage.lanes[next].to_go):
			next = i
	# A flying glove points at the next singer and knocks on every count.
	var spot := Vector2(stage.size.x * 0.5, -stage.size.y * 0.55)
	var knock := 0.0
	var side := 1.0
	if next >= 0:
		side = 1.0 if rects.size() == 1 or not _right(next) else -1.0
		spot = _stand(next) + Vector2(side * _tall(next) * 1.0, -_tall(next) * 0.05)
		knock = exp(-fposmod(stage.beat, 1.0) * 6) if stage.lanes[next].count > 0 else 0.35 * stage.pulse
	if glove_at.x < -800:
		glove_at = spot
	glove_at = glove_at.lerp(spot, 1 - exp(-delta * (11 if next >= 0 else 7)))
	glove.scale = Vector3.ONE * (0.34 if rects.size() > 2 else 0.55)
	glove.position = at(glove_at - Vector2(side * 26 * knock, 0), 2.0) * Vector3(20 / 22.0, 20 / 22.0, 1)
	for s in [0, 2]:
		glove.get_node("wing%d" % s).rotation.z = (s - 1) * (0.35 + 0.5 * sin(stage.clock * 22))
	glove.rotation = Vector3(0, 0.2 * sin(stage.clock * 2), -side * (PI / 2 - 0.12 + 0.2 * knock))
	for n in parade.size():
		var it := parade[n]
		var go := fposmod(stage.clock * 0.035 + n / 6.0, 1.0)
		var way := 1 if n % 2 else -1
		it.position = Vector3(way * lerpf(-15, 15, go), -1.2 + 1.3 * sin(n * 2.6) + 0.35 * sin(stage.clock * 1.4 + n) + 0.2 * stage.pulse, -5)
		it.rotation = Vector3(0, 0.4 * sin(stage.clock + n), 0.2 * sin(stage.clock * 1.7 + n) if n % 3 else 0.35 * sin(PI * stage.beat * 0.5))
		if n % 3 == 0:
			for s in [0, 2]:
				it.get_node("wing%d" % s).rotation.x = (s - 1) * (0.5 + 0.7 * sin(PI * stage.beat * 2))
	for pair in [["px", stage.size], ["t", stage.clock], ["bar", stage.bar], ["pulse", stage.pulse], ["joy", most]]:
		back.set_shader_parameter(pair[0], pair[1])
	over.queue_redraw()
	front.queue_redraw()

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if rects.size() == 1:
		return Rect2(rect.position + rect.size * Vector2(0.06, 0.12), rect.size * Vector2(0.88, 0.42))
	var side := _tall(i) * 1.25 if rects.size() == 2 else 0.0
	var tall := 0.56 if rects.size() == 2 else 0.4
	return Rect2(rect.position + Vector2((0.0 if _right(i) else side) + rect.size.x * 0.03, rect.size.y * 0.16), Vector2(rect.size.x * 0.94 - side, rect.size.y * tall))

func target(i: int) -> Vector2:
	return _stand(i)

func word_spot(i: int, id: int) -> Vector2:
	var known = telop.spot(i, id)
	return known if known != null else _box(i).get_center()

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	var unit := _unit(i)
	var spot := word_spot(i, mark.id)
	match mark.kind:
		0:
			loves[i] += 1
			joy[i] = maxf(joy[i], 0.2 + 0.1 * mark.grade)
			for k in 1 + mark.grade:
				fx.add("love", spot + Vector2(fx.rng.randf_range(-50, 50), -44) * unit, [HOT, SUN, Color(0.4, 0.9, 1)][k % 3], fx.rng.randf_range(13, 24) * unit, 0.9, {way = fx.rng.randf_range(-1, 1), shape = k % 2})
			if mark.grade == 3 and loves[i] % 4 == 0:
				_stamp(i, PRAISE[3 if lane.streak > 12 else 2][loves[i] / 4 % 3], 0.85)
		1:
			fx.add("star", spot, SUN, 80 * unit, 0.4, {points = 5})
		2:
			_stamp(i, "ピンポン♪", 0.85)
		3:
			joy[i] = 0.6 + 0.2 * mark.grade
			flower[i] = stage.clock
			_stamp(i, PRAISE[mark.grade][absi(mark.id) % 3], 1.25)
			for k in 6:
				fx.add("paper", rects[i].position + rects[i].size * Vector2(k / 5.0, 0.2), [HOT, SUN, Color(0.3, 0.85, 1), Color(0.5, 0.95, 0.5)][k % 4], rects[i].size.y * 0.5, 1.2, {n = 6})

func _stamp(i: int, words: String, big: float) -> void:
	fx.items = fx.items.filter(func(it): return it.kind != "text" or it.lane != i)
	fx.add("text", _beside(i), SUN, 48 * _unit(i) * big, 0.95, {text = words, lane = i, look = _balloon.bind(-0.1 if _right(i) else 0.1)})

## Words in a comic burst.
func _balloon(canvas: CanvasItem, words: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color, turn := 0.0) -> void:
	var wide := telop.width(words, px) * 0.5 + px * 0.75
	for layer in 2:
		var shape := PackedVector2Array()
		for k in 40:
			var r := (1.0 if k % 2 else 0.8) + (0.09 if layer == 0 else 0.0)
			shape.append(Vector2(cos(TAU * k / 40) * wide * 1.12, sin(TAU * k / 40) * px * 1.25) * r)
		canvas.draw_set_transform(spot, turn + 0.03 * sin(stage.clock * 16), Vector2.ONE * scale)
		canvas.draw_colored_polygon(shape, Color(HOT if layer == 0 else Color.WHITE, alpha))
	canvas.draw_set_transform(Vector2.ZERO)
	telop.say(canvas, words, spot, px, Color(HOT, alpha), Color(1, 1, 1, alpha), int(px * 0.1), Vector2.ONE * scale, turn)

func _caption(canvas: CanvasItem, words: String, spot: Vector2, px: int, color: Color, alpha := 1.0, scale := 1.0, turn := 0.0) -> void:
	telop.say(canvas, words, spot + Vector2(0, px * 0.06), px, Color(INK, alpha), Color(INK, alpha), int(px * 0.46), Vector2.ONE * scale, turn)
	telop.say(canvas, words, spot, px, Color(1, 1, 1, alpha), Color(1, 1, 1, alpha), int(px * 0.3), Vector2.ONE * scale, turn)
	telop.say(canvas, words, spot, px, Color(color, alpha), Color(color.darkened(0.45), alpha), int(px * 0.08), Vector2.ONE * scale, turn)

func _over(canvas: Control) -> void:
	for i in rects:
		_panel(canvas, i)

func _panel(canvas: Control, i: int) -> void:
	var unit := _unit(i)
	_hanamaru(canvas, i, unit)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var unit := _unit(i)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		return {base = Color.WHITE, lit = tone, rim = tone.darkened(0.78), edge = 0.24,
			halo = Color.WHITE, halo_edge = 0.36, pop = 0.34, lift = 0.22, tilt = 0.11}
	telop.read(canvas, lane, stage, _box(i), int(80 * unit), look, alpha)

## The flower circle that a teacher draws on good work.
func _hanamaru(canvas: Control, i: int, unit: float) -> void:
	var age: float = stage.clock - flower.get(i, -9.0)
	if age > 1.8:
		return
	var draw_to := clampf(age / 0.55, 0, 1)
	var fade_ := clampf((1.8 - age) * 4, 0, 1)
	var spot := _beside(i) + Vector2((1 if _right(i) else -1) * -150 * unit, 0)
	var r := 72 * unit
	var line := PackedVector2Array()
	for k in int(150 * draw_to) + 2:
		var u := k / 150.0
		var a := u * TAU * 3.4 - PI / 2
		var radius := r * lerpf(0.06, 0.62, minf(1, u / 0.68))
		if u > 0.68:
			radius = r * (0.78 + 0.17 * absf(sin((u - 0.68) / 0.32 * PI * 8)))
		line.append(spot + Vector2.from_angle(a) * radius)
	canvas.draw_polyline(line, Color(1, 1, 1, 0.9 * fade_), 15 * unit, true)
	canvas.draw_polyline(line, Color(0.95, 0.1, 0.15, fade_), 7 * unit, true)

func _front(canvas: Control) -> void:
	for it in fx.items:
		if it.kind == "love":
			_love(canvas, it, it.age / it.life)
	fx.paint(canvas, ["paper", "star", "text"])
	for i in rects:
		var lane = stage.lanes[i]
		var unit := _unit(i)
		if not lane.line:
			continue
		var spot := _beside(i)
		if lane.line.entry and lane.to_go > 0 and stage.rate > 0:
			if lane.count > 0:
				var into: float = lane.into
				_caption(canvas, str(lane.count), spot, int(120 * unit), lane.color, 1.0, 1.0 + 1.2 * exp(-into * 12), 0.12 * (1 if lane.count % 2 else -1))
			elif lane.state == Lane.READY and stage.callouts and not praising(i) and stage.clock - flower.get(i, -9.0) > 1.6:
				_caption(canvas, "NEXT: YOU!", spot, int(44 * unit), HOT, 1.0, 1.0 + 0.09 * stage.pulse, -0.05)
		var since: float = lane.since_entry(stage.bar, stage.rate)
		if since >= 0 and since < 0.75 and stage.callouts:
			_caption(canvas, "どうぞ!!", spot, int(78 * unit), SUN, clampf((0.75 - since) * 5, 0, 1), 1.0 + 1.2 * exp(-since * 16), -0.08)
	var card := title_card()
	if card > 0:
		var u: float = stage.size.y / 1080
		var mid: Vector2 = stage.size * Vector2(0.5, 0.42)
		var px := int(140 * u)
		while px > 30 and telop.width(stage.song.title.to_upper(), px) > stage.size.x * 0.84:
			px = int(px * 0.92)
		_caption(canvas, stage.song.title.to_upper(), mid, px, HOT, card, 1.0 + 0.03 * stage.pulse, -0.04)
		if stage.song.artist:
			_caption(canvas, stage.song.artist, mid + Vector2(0, px * 1.05), int(50 * u), Color(0.2, 0.5, 0.95), card, 1.0, -0.04)

func _love(canvas: Control, it: Dictionary, t: float) -> void:
	var spot: Vector2 = it.at + Vector2(it.way * it.size * 3.4 * t + sin(t * 9 + it.turn) * it.size * 0.4, -it.size * 6 * t)
	var s: float = it.size * sin(minf(1, t * 5) * PI / 2) * (1 - t * t)
	var shape := PackedVector2Array()
	if it.shape == 0:
		for k in 24:
			var a := TAU * k / 24
			shape.append(Vector2(16 * pow(sin(a), 3), -(13 * cos(a) - 5 * cos(2 * a) - 2 * cos(3 * a) - cos(4 * a))) / 17)
	else:
		shape = Fx.star(5, 1.1, 0.5, -PI / 2)
	for layer in 2:
		canvas.draw_set_transform(spot, 0.4 * sin(t * 6 + it.turn), Vector2.ONE * s * (1.3 if layer == 0 else 1.0))
		canvas.draw_colored_polygon(shape, Color(Color.WHITE if layer == 0 else it.color, 1 - t * t * t))
	canvas.draw_set_transform(Vector2.ZERO)
