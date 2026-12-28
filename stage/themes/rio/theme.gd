extends "res://core/theme.gd"
## A helicopter circles the statue on Corcovado while the evening falls. Each window is a camera of
## its own, a quarter of the circle on, and the city's lights answer whoever sings there.

const Land := preload("res://themes/rio/land.gd")
const ROUND := 100.0       ## Seconds for one circle.
const FIRST := 218.0       ## A camera that is alone starts south-west and looks over the bay.
const SIDES := [180.0, 90.0, 0.0, 270.0]   ## With company, red begins with the sunset and the others with what suits them.
const SUN := 247.0         ## Where the sun sets over Rio in December, in degrees from north.

var text := Lyrics.new(face("LeagueSpartan"))
var land: Land
var glass: ShaderMaterial
var over: Control
var space := World3D.new()
var views := {}            ## Lane -> its camera and what it does.
var turn := 0.0
var bursts := [[], [], [], []]
var waves := [[], [], [], []]   ## Lane -> [born, how strong] of the last three words that landed.
var speak := Vector4()     ## Lane -> how loud the voice is, eased.
var lit := Vector4()       ## Lane -> how much of the city this singer has lit.
var lamps := [Vector4(), Vector4(), Vector4(), Vector4()]
var dice := RandomNumberGenerator.new()

func _ready() -> void:
	big_face = "LeagueSpartan"
	own = 0.0      # The sky, the lamps and the frame carry the color, and the land keeps its own.
	var home := SubViewport.new()     # Holds the land and is never drawn itself.
	home.world_3d = space
	home.render_target_update_mode = SubViewport.UPDATE_DISABLED
	add_child(home)
	land = Land.new()
	home.add_child(land)
	var air := WorldEnvironment.new()
	air.environment = Environment.new()
	air.environment.background_mode = Environment.BG_COLOR
	air.environment.background_color = Color.BLACK
	air.environment.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	home.add_child(air)
	glass = backdrop("""shader_type canvas_item;
uniform sampler2D view0; uniform sampler2D view1; uniform sampler2D view2; uniform sampler2D view3;
uniform vec4 asked;
void fragment() {
	vec3 c = vec3(0.);
	for (int k = 0; k < own_count; k++) {
		vec2 f = (UV / own_px - own_rect[k].xy) / own_rect[k].zw;
		if (f.x < 0. || f.y < 0. || f.x > 1. || f.y > 1.) continue;
		c = k == 0 ? texture(view0, f).rgb : k == 1 ? texture(view1, f).rgb : k == 2 ? texture(view2, f).rgb : texture(view3, f).rgb;
		c *= 1. - .30 * smoothstep(.35, 1.1, length((f - .5) * vec2(1.25, 1.1)));
		// Behind the words the picture is softer and darker, most of all when the band has lifted the statue behind them.
		float shade = asked[k] * smoothstep(.70, .34, f.y);
		c = mix(c, c * (1. - .42 * smoothstep(.12, .75, max(c.r, max(c.g, c.b)))) * .86, shade);
		break;
	}
	COLOR = vec4(c, 1.);
}""")
	over = sheet(5, _over)
	words_on_top()
	text.gap = 0.09     # The word that is sung grows, and must not touch the next one.

func new_song() -> void:
	turn = 0.0
	lit = Vector4()
	for i in views:
		views[i].flight = _far_out(i, 260.0 if rects.size() < 3 else 130.0)
		views[i].born = stage.clock

func arranged() -> void:
	var before := views
	views = {}
	for it in before.values():
		it.view.queue_free()
	var n := 0
	for i in rects:
		var view := SubViewport.new()
		view.world_3d = space
		view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		add_child(view)
		var eye := Camera3D.new()
		eye.cull_mask = 1 | (2 << i)
		eye.near = 4.0
		eye.fov = 46.0
		eye.far = 120000.0
		view.add_child(eye)
		RenderingServer.viewport_set_measure_render_time(view.get_viewport_rid(), true)
		views[i] = {view = view, eye = eye, place = n, side = 0.0 if rects.size() == 1 else SIDES[i]}
		# A window that was there before flies on. A new one comes in from over the forest.
		views[i].merge(before.get(i, {away = -99.0, born = -99.0, flight = _far_out(i, 130.0)}))
		glass.set_shader_parameter("view%d" % n, view.get_texture())
		n += 1
	land.show_fine(rects.size() < 3)
	_sharpness()

## A flight that begins `far` metres away, higher the farther it is.
func _far_out(i: int, far: float) -> Dictionary:
	return {far = [far, 0.0], high = [735.0 + 0.2 * far, 0.0], pan = [0.0, 0.0], roll = [0.0, 0.0], line = [0.555 if _asked(i) else 0.40, 0.0]}

func ease_off(to: int) -> void:
	super(to)
	_sharpness()
	land.clouds.visible = to < 2
	land.people.visible = to < 3

func _sharpness() -> void:
	for i in views:
		var view: SubViewport = views[i].view
		view.size = Vector2i((rects[i].size * [1.0, 0.85, 0.7, 0.55, 0.45][level]).max(Vector2(16, 16)))
		view.msaa_3d = Viewport.MSAA_2X if level < 2 else Viewport.MSAA_DISABLED
		view.mesh_lod_threshold = 1.0 if rects.size() < 3 else 2.0

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

## How far a sung word goes toward white: enough for its own sky, not so far that it looks unsung.
const PALE := [0.30, 0.0, 0.34, 0.36]

## Words hang in the sky. Below them the statue holds out its arms.
func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.05, 0.035), rect.size * Vector2(0.90, 0.505))

func _most(i: int) -> int:
	return int(86 * _unit(i))

func target(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, 0.60)

## A turn is passed on by a rocket: it flies from window to window and opens over the statue.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var side := (b - a).orthogonal() * 0.16
	if after <= 0:
		var path := PackedVector2Array()
		var glow := PackedColorArray()
		var core := PackedColorArray()
		for k in 24:
			var now := maxf(0, t * t * (3 - 2 * t) - k * 0.011)
			path.append(a.lerp(b, now) + side * sin(PI * now) + Vector2(0, 0.02 * k))
			glow.append(Color(from.lerp(to, now), 0.40 * pow(1.0 - k / 23.0, 1.5)))
			core.append(Color(from.lerp(to, now).lerp(Color.WHITE, 0.6), pow(1.0 - k / 23.0, 2.0)))
		canvas.draw_polyline_colors(path, glow, 15.0 * u, true)
		canvas.draw_polyline_colors(path, core, 5.0 * u, true)
		return
	for k in 26:
		var way := Vector2.from_angle(TAU * k / 26) * (110.0 + 45.0 * sin(k * 7.0)) * u
		var far := 1.0 - pow(1.0 - after, 3.0)
		canvas.draw_line(b + way * far * 0.72, b + way * far, Color(to.lerp(Color.WHITE, 0.5 * (1.0 - after)), 1.0 - after), 3.0 * u, true)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = (lane.color if pair.is_empty() else pair[1]).lerp(Color.WHITE, PALE[i])
		var dark: Color = lane.color.darkened(0.94)
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.3), lit = tone, rim = dark, edge = 0.24, pop = 0.03, lift = 0.03}
	text.read(canvas, lane, stage, _box(i), _most(i), look, alpha)

## Whether there is anything to read in a window, so that its camera leaves room for it.
func _asked(i: int) -> bool:
	return not stage.lanes[i].shown.is_empty() or title_card() > 0.1

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	match mark.kind:
		0:
			_send(i, 0.65 + 0.2 * mark.grade)
			lit[i] += (1.0 - lit[i]) * (0.10 + 0.03 * mark.grade)
		2:
			_send(i, 0.8)
			_launch(i, 0.6, 1.0)
		3:
			_send(i, 1.2 + 0.3 * mark.grade)
			lit[i] += (1.0 - lit[i]) * 0.2
			if mark.grade > 1 and views.has(i) and stage.clock - views[i].away > 13.0:
				views[i].away = stage.clock
			for k in 1 + 2 * int(mark.grade):
				_launch(i, 0.7 + 0.24 * k, 1.7 + 0.4 * mark.grade)

func _send(i: int, strong: float) -> void:
	waves[i].append([stage.clock, strong])
	if waves[i].size() > 3:
		waves[i].pop_front()

func _shout(canvas: CanvasItem, word: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	text.say(canvas, word, spot, px, Color(color, alpha), Color(0.03, 0.02, 0.08, alpha), int(px * 0.24), Vector2.ONE * scale)

## A shell over the water or the roofs that this camera looks at. The large ones open behind the words.
func _launch(i: int, wait: float, size: float) -> void:
	if not views.has(i):
		return
	var eye: Camera3D = views[i].eye
	var wide: float = minf(2.2, rects[i].size.aspect() / 1.78)
	var side := 1.0 if (bursts[i].size() + int(stage.beat)) % 2 else -1.0
	var ahead := -eye.global_basis.z
	var way := Vector3(ahead.x, 0, ahead.z).normalized().rotated(Vector3.UP, side * wide * deg_to_rad(dice.randf_range(9, 27)))
	way.y = tan(deg_to_rad(dice.randf_range(-5.0, -2.0) if size < 1.2 else dice.randf_range(-1.0, 11.0)))
	var tone: Color = [stage.lanes[i].color, Color(1, 0.82, 0.42), stage.lanes[i].color.lerp(Color.WHITE, 0.5)][dice.randi() % 3]
	bursts[i].append({at = eye.global_position + way * dice.randf_range(2300, 3300), born = stage.clock + wait, tone = tone, size = 190.0 * size})
	if bursts[i].size() > Land.BURSTS:
		bursts[i].pop_front()

## 0 is the golden hour, 1 is night. The evening falls in the first minute and comes round again.
func evening() -> float:
	var at := fposmod(maxf(stage.bar, 0.0), 72.0)
	return smoothstep(4.5, 18.0, at) * (1.0 - smoothstep(60.0, 72.0, at))

func tick(delta: float) -> void:
	turn += delta / ROUND * TAU
	var late := evening()
	var night := smoothstep(0.14, 0.70, late)
	var up := deg_to_rad(lerpf(5.0, -7.0, late))
	var west := deg_to_rad(SUN)
	for pair in [["sun", Vector3(sin(west) * cos(up), sin(up), -cos(west) * cos(up))], ["night", night],
			["shade_line", lerpf(-160.0, 1500.0, smoothstep(0.05, 0.6, late))], ["t", stage.clock], ["pulse", stage.pulse],
			["bands", Vector4(stage.music[0], stage.music[1], stage.music[2], stage.music[3])]]:
		land.put(pair[0], pair[1])
	_tones(late, night)
	var fronts := []
	var forces := []
	var glows := []
	var tints := []
	for i in 4:
		_listen(i, delta)
		_spread(i, fronts, forces)
		_floods(i, night, delta)
		glows.append(Vector4(0, 700, 0, 0))
		tints.append(Vector3.ZERO)
	for i in views:
		_fly(i, delta)
		_burn(i, glows, tints)
	var cameras := {}
	for i in views:
		var eye: Camera3D = views[i].eye
		cameras[i] = [-eye.rotation.y, atan(tan(deg_to_rad(eye.fov / 2)) * rects[i].size.aspect())]
	land.show_slices(cameras)
	var asked := Vector4()
	for it in views.values():
		asked[it.place] = clampf((it.flight.line[0] - 0.40) / 0.155, 0.0, 1.0)
	glass.set_shader_parameter("asked", asked)
	for pair in [["front", fronts], ["force", forces], ["voice", speak], ["lit", lit], ["flood", lamps], ["burst", glows], ["burst_tone", tints]]:
		land.put(pair[0], pair[1])
	# The governor only clocks the main picture, so it is told what these cameras cost.
	for it in views.values():
		stage.governor.gpu += 0.08 * RenderingServer.viewport_get_measured_render_time_gpu(it.view.get_viewport_rid())
	over.queue_redraw()

static func _light(c: Color) -> Vector3:
	var it := c.srgb_to_linear()
	return Vector3(it.r, it.g, it.b)

## The colors of the hour. The sky is steeped in the mic's color, and what lies under it is not.
func _tones(late: float, night: float) -> void:
	var day := 1.0 - smoothstep(0.0, 0.5, late)
	var dusk := 1.0 - day - night * (1.0 - day)
	var dark := 1.0 - day - dusk
	var sunny := Vector3(1.0, 0.45, 0.15) * 3.5 * day + Vector3(1.0, 0.30, 0.08) * 1.3 * dusk
	var tones := {high = [], low = [], warm = [], glare = [], soft = [], own = []}
	for i in 4:
		var c := _light(stage.lanes[i].color)
		var lean := Vector3.ONE.lerp(c / maxf(c.x, maxf(c.y, c.z)), 0.52)
		tones.own.append(c)
		tones.high.append(c * (0.24 * day + 0.115 * dusk + 0.055 * dark) + Vector3(0.006, 0.010, 0.016) * day + Vector3(0.002, 0.003, 0.008) * dusk + Vector3(0.001, 0.001, 0.003) * dark)
		tones.low.append(c * (0.36 * day + 0.26 * dusk + 0.12 * dark) + lean * (Vector3(0.17, 0.12, 0.11) * day + Vector3(0.055, 0.030, 0.032) * dusk + Vector3(0.022, 0.015, 0.010) * dark))
		tones.warm.append(c * (0.12 * day + 0.12 * dusk + 0.09 * dark) + lean * (Vector3(1.25, 0.50, 0.12) * day + Vector3(0.80, 0.20, 0.04) * dusk + Vector3(0.045, 0.024, 0.010) * dark))
		tones.glare.append(sunny * lean)
		tones.soft.append(c * 0.05 + Vector3(0.15, 0.19, 0.28) * day + Vector3(0.070, 0.080, 0.13) * dusk + Vector3(0.026, 0.032, 0.052) * dark)
	for key in tones:
		land.put(key, tones[key])
	land.put("sunny", sunny)
	land.put("clear", 60000.0 * day + 45000.0 * dusk + 32000.0 * dark)

func _listen(i: int, delta: float) -> void:
	var lane = stage.lanes[i]
	var loud: float = clampf(lane.voice.voice * 1.5, 0.0, 1.0) * lane.heat * (0.8 + 0.2 * stage.pulse)
	speak[i] = lerpf(speak[i], loud, 1.0 - exp(-delta * (20.0 if loud > speak[i] else 4.0)))
	lit[i] *= exp(-delta / 40.0)

## Three waves for the last words and one that keeps the beat for as long as there is a voice.
func _spread(i: int, fronts: Array, forces: Array) -> void:
	var step: float = fposmod(stage.beat / 2.0, 1.0)
	var front := Vector4(0, 0, 0, 800.0 * exp(step * 3.0))
	var force := Vector4(0, 0, 0, 0.7 * speak[i] * (1.0 - step) * smoothstep(0.0, 0.1, step) if stage.rate > 0 else 0.0)
	for k in waves[i].size():
		var age: float = stage.clock - waves[i][k][0]
		front[k] = 800.0 * exp(minf(age, 3.0) * 2.3)
		force[k] = waves[i][k][1] * exp(-age * 0.9) * smoothstep(3.0, 1.6, age)
	fronts.append(front)
	forces.append(force)

## Four lamps at the statue's feet: one more on every beat of the count, all of them for a turn.
func _floods(i: int, night: float, delta: float) -> void:
	var lane = stage.lanes[i]
	var rest := 0.45
	for k in 4:
		var want := rest
		var hot := 0.0
		match lane.state:
			Lane.SING:
				want = 0.95 + 0.25 * stage.pulse * lane.heat + 0.25 * lane.cheer
				hot = 0.30 + 0.12 * stage.thump
				var since: float = lane.since_entry(stage.bar, stage.rate)
				if since >= 0:
					hot += 0.8 * exp(-since * 1.4)
			Lane.COUNT:
				if k < 5 - lane.count:
					want = 1.0 + (0.9 * exp(-lane.into * 5.0) if k == 4 - lane.count else 0.0)
					hot = 0.9
			Lane.READY:
				want = rest + 0.12 * stage.pulse
		var now: float = lamps[i][k]
		lamps[i][k] = lerpf(now, want * (0.14 + 0.86 * night), 1.0 - exp(-delta * (26.0 if want > now else 2.6)))
		if views.has(i):
			var beam: MeshInstance3D = land.beams[i][k]
			var was: float = beam.get_meta("hot", 0.0)
			was = lerpf(was, (hot * (0.45 + 0.55 * night) + 0.7 * speak[i]), 1.0 - exp(-delta * (22.0 if hot > was else 2.2)))
			beam.set_meta("hot", was)
			# They meet over the head for the count and swing open for the song.
			var open: float = lerpf(beam.get_meta("open", 0.0), 1.0 if lane.state == Lane.SING else 0.0, 1.0 - exp(-delta * 2.5))
			beam.set_meta("open", open)
			land.aim(i, k, was, lerpf(-16.0, 230.0 + 110.0 * sin(stage.bar * PI / 2 + k * PI), open), 190.0 * open * sin(stage.bar * PI / 4 + k * PI / 2))

## The helicopter. It cruises on a circle, passes close by the head and a hand when a turn begins, and swings
## far out over the city on a good line. For words it stays above the head, so that the sky is theirs. Without words it sinks,
## and the statue stands against the sky.
func _fly(i: int, delta: float) -> void:
	var it: Dictionary = views[i]
	var lane = stage.lanes[i]
	var t: float = stage.clock + i * 23.0
	var small := 0.70 if rects.size() > 2 else 1.0
	var asked := _asked(i)
	var goal := {far = (84.0 + 14.0 * sin(t * 0.13)) * small, high = (743.0 if asked else 732.0) + 4.5 * sin(t * 0.093 + 1.0), pan = 0.05 * sin(t * 0.17), roll = 0.0}
	var hurry := 4.0 if stage.clock - it.born < 9.0 else 2.4     # A song opens with one long glide out of the distance.
	var hand := 1.0 if i % 2 else -1.0
	var since: float = lane.since_entry(stage.bar, stage.rate)
	if lane.state == Lane.COUNT or (since >= 0 and since < 1.6):
		goal = {far = 34.0, high = 738.6, pan = 0.20 * hand, roll = 0.0}
		hurry = 1.4
	elif stage.clock - it.away < 4.0 and stage.clock > it.away:
		goal = {far = 175.0 * small, high = 760.0, pan = 0.16 * hand, roll = 0.05 * hand}
	# The horizon lies just under the words, and higher when there are none.
	goal.line = 0.555 if asked else 0.40
	for key in goal:
		_glide(it.flight[key], goal[key], hurry, delta)
	var now := {}
	for key in it.flight:
		now[key] = it.flight[key][0]
	var way: float = deg_to_rad(FIRST + it.side) + turn
	var eye: Camera3D = it.eye
	eye.position = Vector3(sin(way) * now.far, now.high + 0.5 * sin(t * 0.83), -cos(way) * now.far)
	var tip := atan((2.0 * now.line - 1.0) * tan(deg_to_rad(eye.fov / 2)))
	eye.rotation = Vector3(tip + 0.004 * sin(t * 0.47), PI - way + now.pan + 0.012 * sin(t * 0.19), now.roll + 0.014 * sin(t * 0.27) + 0.003 * sin(t * 0.9))

## Moves [where, how fast] to a goal in about `time` seconds, with no jerk at either end.
static func _glide(it: Array, goal: float, time: float, delta: float) -> void:
	var pull := 2.0 / time
	var fade := exp(-pull * delta)
	var gap: float = it[0] - goal
	var push: float = (it[1] + pull * gap) * delta
	it[1] = (it[1] - pull * push) * fade
	it[0] = goal + (gap + push) * fade

func _burn(i: int, glows: Array, tints: Array) -> void:
	var many: MultiMesh = land.fires[i].multimesh
	var best := 0.0
	for k in Land.BURSTS:
		var it: Dictionary = bursts[i][k] if k < bursts[i].size() else {}
		var age: float = stage.clock - it.born if it else -1.0
		many.set_instance_custom_data(k, Color(age if it and age < 2.4 else -9.0, it.size if it else 1.0, 0, 0))
		if not it or age > 2.4:
			continue
		many.set_instance_transform(k, Transform3D(Basis(), it.at))
		many.set_instance_color(k, it.tone)
		var glow := exp(-age * 2.6) if age > 0 else 0.0
		if glow > best:
			best = glow
			glows[i] = Vector4(it.at.x, it.at.y, it.at.z, glow)
			tints[i] = _light(it.tone)

func _over(canvas: Control) -> void:
	var u: float = stage.size.y / 1080
	if rects.size() > 1:
		for i in rects:
			var rect: Rect2 = rects[i].grow(-1.5 * u)
			canvas.draw_rect(rect, Color(0.01, 0.01, 0.02), false, 5 * u)
			var lane = stage.lanes[i]
			canvas.draw_rect(rect.grow(-3.5 * u), Color(lane.color, 0.25 + 0.6 * lane.heat), false, 2.5 * u)
	var card := title_card()
	if card > 0:
		var mid: Vector2 = stage.size * Vector2(0.5, 0.27)
		var px := int(150 * u)
		while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.84:
			px = int(px * 0.92)
		_shout(canvas, stage.song.title, mid, px, 1.0, card, Color.WHITE)
		if stage.song.artist:
			_shout(canvas, stage.song.artist, mid + Vector2(0, px * 0.85), int(54 * u), 1.0, card, Color(1, 0.93, 0.78))
