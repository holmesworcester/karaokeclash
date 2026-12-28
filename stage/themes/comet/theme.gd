extends "res://core/theme.gd"
## One comet, and everybody who ever looked up at it. Each window is another year in which Halley's
## comet came back, in the art of that year. The comet is with whoever sings. It flies to the next
## singer, and a window that it leaves turns to another age. A hit starts a wave through all the crowds,
## and when it flies, the people of both ages make the same gesture at the same moment.

const Fx := preload("res://core/fx.gd")
const Ages := preload("res://themes/comet/ages.gd")
const Comet := preload("res://themes/comet/comet.gd")
const People := preload("res://themes/comet/people.gd")
const Dominoes := preload("res://themes/comet/dominoes.gd")
const FIRST := [Ages.LONDON, 0, 3, 2]                ## The age of each mic when a song starts.
const DIR := Vector2(0.974, 0.225)          ## Where a comet at home is heading.
const STAY := 3.5                           ## Bars before a window may change its age again.
const FIRE := "shader_type canvas_item; render_mode blend_add;"
const SKY := """shader_type canvas_item;
uniform sampler2D was : repeat_enable, filter_linear_mipmap; uniform sampler2D next : repeat_enable, filter_linear_mipmap;
uniform vec3 tone; uniform float wide; uniform float heat; uniform float edge; uniform vec2 head; uniform float near; uniform float flash;
void fragment() {
	vec2 f = UV * vec2(wide, 1.);
	float e = edge - f.x - .3 * (f.y - .5);
	float grain = mix(texture(was, f * 1.15).r, texture(next, f * 1.15).r, smoothstep(-.004, .004, e));
	vec3 c = tone * mix(.25, .62, smoothstep(.1, .95, f.y)) * (.74 + .34 * heat);
	c *= 1. + (grain - .5) * 1.1;
	c += tone * near * (.42 * exp(-distance(f, head) * 3.4) + .10 * exp(-distance(f, head) * 1.1));
	c += (tone * .6 + .2) * exp(-abs(e) * 16.) * step(-1.5, edge) * smoothstep(.45, .7, f.y);
	c += tone * flash * smoothstep(.2, .9, f.y);
	COLOR = vec4(c, 1.);
}"""
const CARD := """shader_type canvas_item;
uniform vec2 px; uniform vec4 rect; uniform vec3 tone; uniform float heat; uniform float edge; uniform vec2 keep; uniform float hush; uniform vec2 words;
uniform float rich;  // A tone that turns pale when white comes in gets less of it.
varying vec4 how;  // Old or new age, brightness, glow.
void vertex() { how = COLOR; }
void fragment() {
	vec4 t = texture(TEXTURE, UV);
	vec2 f = (SCREEN_UV * px - rect.xy) / rect.w;
	float e = edge - f.x - .3 * (f.y - .5);
	float mine = smoothstep(-.004, .004, e);
	float l = pow(dot(t.rgb, vec3(.3, .55, .15)), 1. + .45 * rich);
	vec3 deep = pow(tone, vec3(1. + .7 * rich));
	vec3 pale = mix(deep, vec3(1.), mix(.58, .26, rich));
	vec3 c = l < .5 ? mix(deep * .17, deep * .74, l * 2.) : mix(deep * .74, pale, l * 2. - 1.);
	c = mix(c, t.rgb * mix(vec3(1.), deep, .7 * rich), how.r > .5 ? keep.y : keep.x);
	c *= how.g * (.66 + .34 * heat);
	c += pale * l * how.b;
	float quiet = hush * smoothstep(words.x - .16, words.x, f.y) * (1. - smoothstep(words.y - .02, words.y + .16, f.y));
	c = mix(c, tone * .24, .66 * quiet);  // Quieter behind the words.
	c += (tone * .6 + .2) * exp(-abs(e) * 16.) * step(-1.5, edge) * (1. - quiet);
	COLOR = vec4(c, t.a * (how.r > .5 ? mine : 1. - mine));
}"""
const TAIL := """shader_type canvas_item;
uniform vec2 px; uniform vec4 rect; uniform vec3 tone; uniform float t; uniform float voice; uniform float hush;
varying vec4 how;
void vertex() { how = COLOR; }
void fragment() {
	vec4 art = texture(TEXTURE, UV);
	float y = (SCREEN_UV.y * px.y - rect.y) / rect.w;
	float hot = smoothstep(.62, .88, UV.x);
	float flow = .80 + .20 * sin(UV.x * 24. + UV.y * 5. - t * 5.) * (.5 + voice);
	vec3 c = mix(mix(tone, vec3(1.), .30), vec3(1.), hot);
	float calm = 1. - .70 * hush * (1. - smoothstep(.48, .64, y));
	COLOR = vec4(c * art.rgb, art.a * how.a * mix(flow, 1., hot) * calm);
}"""

var text := Lyrics.new(face("AlegreyaSans"))
var fx := Fx.new()
var panes := {}                             ## Lane -> its layers and their materials.
var over: Control
var light: Control
var age := FIRST.duplicate()
var next := FIRST.duplicate()
var edge := [-9.0, -9.0, -9.0, -9.0]        ## Where the new age begins, in heights from the left.
var changed := [-99.0, -99.0, -99.0, -99.0] ## The bar of the last change.
var here := [false, false, false, false]    ## Whether the comet is in this window,
var gone := [0.0, 0.0, 0.0, 0.0]            ## how far past its home it is (-1 to 1),
var size_ := [0.0, 0.0, 0.0, 0.0]           ## and how long its tail is.
var flash := [0.0, 0.0, 0.0, 0.0]
var calm := [0.0, 0.0, 0.0, 0.0]            ## How quiet the picture is behind the words.
var quiet := [Vector2(0.1, 0.5), Vector2(0.1, 0.5), Vector2(0.1, 0.5), Vector2(0.1, 0.5)]  ## From where to where words stand, in heights.
var counted := [0, 0, 0, 0]                 ## The last number of the count-in.
var flare := [0.0, 0.0, 0.0, 0.0]
var roam := -1                              ## The window it passes through while nobody sings.
var roam_at := 0.0
var waves: Array[Dictionary] = []
var mood := {}                              ## Lane -> what its people do: point, wave, embrace.
var echo := {}                              ## The gesture that two windows share while the comet flies from one to the other.
var echoes := 0
var rows := {}                              ## Lane -> its line of dominoes, how much has fallen and how much stands again.
var gifts: Array[Dictionary] = []           ## Stars thrown up to the comet.
var bursts: Array[Dictionary] = []

func _ready() -> void:
	big_face = "AlegreyaSans"
	text.gap = 0.17
	var layer := CanvasLayer.new()
	layer.layer = -5
	add_child(layer)
	for i in 4:
		panes[i] = _pane(layer, i)
	over = sheet(6, _over)
	light = sheet(5, _light, true)
	words_on_top()
	text.warm(80, 16)

func _pane(layer: CanvasLayer, i: int) -> Dictionary:
	var it := {box = Control.new()}
	it.box.clip_contents = true
	layer.add_child(it.box)
	for part in [["sky", SKY, ColorRect.new()], ["fire", FIRE, Control.new()], ["comet", TAIL, Control.new()], ["cards", CARD, Control.new()]]:
		var look := ShaderMaterial.new()
		look.shader = Shader.new()
		look.shader.code = part[1]
		var node: Control = part[2]
		node.material = look
		node.mouse_filter = Control.MOUSE_FILTER_IGNORE
		node.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		node.set_anchors_preset(Control.PRESET_FULL_RECT)
		it.box.add_child(node)
		it[part[0]] = node
	it.fire.draw.connect(_draw_fire.bind(i))
	it.comet.draw.connect(_draw_comet.bind(i))
	it.cards.draw.connect(_draw_cards.bind(i))
	return it

func new_song() -> void:
	age.assign(FIRST)
	next.assign(FIRST)
	edge.fill(-9.0)
	changed.fill(-99.0)
	waves.clear()
	mood.clear()
	echo.clear()
	rows.clear()
	gifts.clear()
	bursts.clear()

func arranged() -> void:
	for i in 4:
		panes[i].box.visible = rects.has(i)
		if rects.has(i):
			panes[i].box.position = rects[i].position
			panes[i].box.size = rects[i].size

func _tall(i: int) -> float:
	return rects[i].size.y

func _wide(i: int) -> float:
	return rects[i].size.x / rects[i].size.y

## From where to where words stand in a window now, in heights.
func _words(i: int) -> Vector2:
	var out := Vector2(9, -9)
	for line in stage.lanes[i].shown:
		for word in line.words:
			var spot = text.spot(i, word.id)
			if spot != null:
				var y: float = (spot.y - rects[i].position.y) / _tall(i)
				out = Vector2(minf(out.x, y - 0.06), maxf(out.y, y + 0.06))
	return out if out.y > 0 else quiet[i]

## A place in a window: a share of its width, and of its height.
func _spot(i: int, x: float, y: float) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(x, y)

func target(i: int) -> Vector2:
	var pitch: float = stage.lanes[i].voice.get("pitch", 0.0)
	return _spot(i, 0.82, 0.64 - 0.03 * clampf((pitch - 57) / 9.0, -1, 1) * float(pitch > 0))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _spot(i, 0.5, 0.35)

func tick(delta: float) -> void:
	fx.step(delta)
	var beats: float = delta * stage.rate * 4
	for list in [waves, gifts, bursts]:
		for it in list:
			it.age += delta
	waves = waves.filter(func(it): return it.age < 2.6)
	gifts = gifts.filter(func(it): return it.age < 0.5)
	bursts = bursts.filter(func(it): return it.age < 1.3)
	_roam()
	_meet()
	for i in rects:
		var lane = stage.lanes[i]
		_follow(i, beats)
		flash[i] *= exp(-delta * 6)
		flare[i] *= exp(-delta * 2.5)
		if lane.count > 0 and lane.count != counted[i]:
			flash[i] = 0.4
			_wave(_spot(i, 0.2 + 0.12 * (4 - lane.count), 0.8), 0.05)
		counted[i] = lane.count
		calm[i] = move_toward(calm[i], float(not stage.lanes[i].shown.is_empty()), delta * 3)
		quiet[i] = quiet[i].lerp(_words(i), 1.0 - exp(-delta * 6))
		var long: float = 1.25 + 0.3 * lane.heat + 0.35 * clampf(lane.voice.get("power", 0.0), 0, 1) + 0.25 * lane.voice.get("voice", 0.0) + 0.3 * flare[i]
		size_[i] = lerpf(size_[i], long, 1.0 - exp(-delta * 7))
		_feel(i, delta)
		_fell(i, beats)
		_dress(i)
	over.queue_redraw()
	light.queue_redraw()

## The comet is at home in a window as long as that mic sings. Then it flies on, over the edge or to the next singer.
func _follow(i: int, beats: float) -> void:
	var lane = stage.lanes[i]
	var sings: bool = lane.state == Lane.SING and lane.line and not _lent(i)
	var arrives: float = lane.to_go if lane.line and lane.line.entry else INF
	if sings:
		if not here[i] or gone[i] > 0:
			flash[i] = 0.7
			_wave(_spot(i, 0.8, 0.8), 0.16)
			for k in 3:
				_burst(i, 0.3 + 0.2 * k, 0.60, 0.06 * k, 0.8)
		here[i] = true
		gone[i] = 0.0
	elif arrives > 0 and arrives < 0.25 and stage.rate > 0 and stage.handoff.giver(i, lane.line.from) < 0:
		here[i] = true
		gone[i] = -pow(arrives * 4, 2)
	elif here[i]:
		if _lent(i):
			here[i] = false
		else:
			gone[i] += beats * (0.35 + maxf(gone[i], 0) * 1.6)
			here[i] = gone[i] < 1.0
		_turn(i)
	if edge[i] > -9 and roam != i:
		edge[i] += beats * (_wide(i) + 0.6) * 0.5
	if edge[i] > _wide(i) + 0.3:
		age[i] = next[i]
		edge[i] = -9.0

## Whether this mic's comet is on its way to another one, which takes over from here.
func _lent(i: int) -> bool:
	var mine: Dictionary = stage.lanes[i].line
	for j in rects:
		var lane = stage.lanes[j]
		if j != i and lane.line and lane.line.entry and lane.to_go > 0 and lane.to_go <= 0.25 and stage.handoff.giver(j, lane.line.from) == i:
			var then: Dictionary = stage.lanes[i].after
			return mine.is_empty() or mine.from > stage.bar or (mine.to < lane.line.from + 0.15 and (then.is_empty() or then.entry))
	return false

## When the comet is about to fly from one singer to the next, people here and there begin the same gesture.
func _meet() -> void:
	for j in rects:
		var lane = stage.lanes[j]
		if stage.rate > 0 and lane.line and lane.line.entry and lane.to_go > 0 and lane.to_go < 0.3 and echo.get("bar") != lane.line.from:
			var i: int = stage.handoff.giver(j, lane.line.from)
			if rects.has(i):
				echoes += 1
				echo = {who = [i, j], bar = lane.line.from, kind = ["point", "wave", "hug"][echoes % 3], side = 1.0 if target(j).x >= target(i).x - 1 else -1.0}

## How strong the shared gesture is in a window, and how far it has come, 0 to 1.
func _shared(i: int) -> Vector2:
	if not i in echo.get("who", []):
		return Vector2.ZERO
	var u: float = (stage.bar - echo.bar + 0.3) / 0.75
	return Vector2(smoothstep(0.0, 0.2, u) * (1.0 - smoothstep(0.8, 1.0, u)), clampf(u, 0, 1))

## People point where the comet comes in, wave when words are hit, and embrace over a finished line.
func _feel(i: int, delta: float) -> void:
	var lane = stage.lanes[i]
	var sings: bool = here[i] and lane.state == Lane.SING
	if not mood.has(i):
		mood[i] = {point = 0.0, wave = 0.0, hug = 0.0, fresh = 0.0, joy = -9.0}
	var it: Dictionary = mood[i]
	var joy: bool = stage.bar - it.joy < 0.75 and stage.bar >= it.joy
	it.beat = stage.beat
	it.aim = _head(i)
	for pair in [["point", sings or roam == i, 5.0], ["wave", lane.cheer > 0.55 and not joy, 4.0], ["hug", joy, 4.0], ["fresh", sings and stage.bar - lane.entry_bar < 1.5 or roam == i, 1.5]]:
		it[pair[0]] = move_toward(it[pair[0]], float(pair[1]), delta * pair[2])

## The mood of one person: what their window does, what two windows do together, and a wave that runs by.
func _mood(i: int, at_: Vector2, up: float) -> Dictionary:
	var its: Dictionary = mood[i].duplicate()
	var both := _shared(i)
	its.up = smoothstep(0.02, 0.09, up)
	its.same = both.x
	its.aim = its.aim - at_
	if both.x > 0:
		for kind in ["point", "wave", "hug"]:
			its[kind] = lerpf(its[kind], float(echo.kind == kind), both.x)
		its.up *= 1.0 - both.x
		its.fresh = maxf(its.fresh, both.x)
		its.aim = its.aim.normalized().slerp(Vector2.from_angle(lerpf(-1.9, -0.25, smoothstep(0.2, 0.75, both.y))) * Vector2(echo.side, 1), both.x)
	return its

## The dominoes of a window: a stretch falls for every word that has begun. For a new line they get up again.
func _fell(i: int, beats: float) -> void:
	var line: Dictionary = stage.lanes[i].line
	if not rows.has(i) or absf(rows[i].pieces.wide - _wide(i)) > 0.01:
		rows[i] = {pieces = Dominoes.new(_wide(i)), id = -1, front = 0.0, up = 1.0}
	var it: Dictionary = rows[i]
	if line and line.id != it.id and stage.bar > line.from - 0.35:
		it.id = line.id
		it.up = 0.0
	it.up = minf(1.0, it.up + beats * 0.8)
	it.front = 1.0 if it.id >= 0 else 0.0
	if line and line.id == it.id:
		var many: int = line.words.size()
		it.front = 0.0
		for word in line.words:
			it.front += smoothstep(0.0, 1.0, (stage.bar - word.from) / clampf(word.to - word.from, 0.1, 0.35)) / many
	if Ages.LONDON in [age[i], next[i]]:
		it.pieces.fall(it.front, it.up)

## Begin the change to an age that no other window shows.
func _turn(i: int) -> void:
	if edge[i] > -9 or stage.bar - changed[i] < STAY:
		return
	var taken := []
	for j in rects:
		taken.append_array([age[j], next[j]])
	for k in range(1, Ages.ALL.size()):
		var other: int = (age[i] + k) % Ages.ALL.size()
		if not other in taken:
			next[i] = other
			edge[i] = -0.3
			changed[i] = stage.bar
			return

## While nobody sings it goes from window to window, two bars in each, and years pass under it.
func _roam() -> void:
	var was := roam
	roam = -1
	if stage.rate <= 0 or stage.cast.is_empty() or stage.cast.any(func(i): return here[i] or stage.lanes[i].state == Lane.SING or stage.lanes[i].to_go < 1.0):
		if was >= 0 and edge[was] > -9:
			edge[was] = maxf(edge[was], -0.3)
		return
	roam = stage.cast[posmod(floori(stage.bar / 2), stage.cast.size())]
	roam_at = fposmod(stage.bar / 2, 1.0) * (_wide(roam) + 1.5) - 0.2
	if was != roam:
		_turn(roam)
	if edge[roam] > -9:
		edge[roam] = maxf(edge[roam], roam_at - 0.45)

func _wave(from: Vector2, power: float) -> void:
	waves.append({from = from, power = power, age = 0.0})
	if waves.size() > 9:
		waves.pop_front()

## How far the crowd at a place is lifted, and how far it leans away from what comes. Every wave runs
## out both ways, over the edges of the windows, and they tip one after the other like dominoes.
func lift(at_: Vector2) -> Vector2:
	var sum := Vector2.ZERO
	var speed: float = stage.size.x * 1.45 * stage.tempo
	for it in waves:
		var far: float = absf(at_.x - it.from.x) + 0.45 * absf(at_.y - it.from.y) - speed * it.age
		var across: float = far / (stage.size.x * 0.055)
		if absf(across) < 2.6:
			var up: float = it.power * exp(-across * across) * exp(-it.age * 0.7)
			sum += Vector2(up, 5.0 * up * across * signf(at_.x - it.from.x))
	return Vector2(minf(sum.x, 0.12), clampf(sum.y, -0.15, 0.15))

func _burst(i: int, x: float, y: float, wait: float, size: float) -> void:
	bursts.append({at = rects[i].size * Vector2(x, y), lane = i, age = -wait, size = size * _tall(i) * 0.42, turn = fposmod(x * 7.7, 1.0)})

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	var spot := word_spot(i, mark.id)
	match mark.kind:
		0:
			_wave(Vector2(spot.x, _spot(i, 0, 0.85).y), 0.045 + 0.02 * mark.grade)
			gifts.append({from = Vector2(spot.x, _spot(i, 0, 0.80).y), lane = i, age = 0.0})
		1:
			fx.add("ring", target(i), lane.color.lerp(Color.WHITE, 0.5), 0.12 * _tall(i), 0.4)
		2:
			flare[i] = 1.0
			_burst(i, 0.62, 0.58, 0.0, 0.8)
		3:
			flash[i] = 0.35
			_wave(Vector2(spot.x, _spot(i, 0, 0.85).y), 0.2)
			if mood.has(i):
				mood[i].joy = stage.bar
			for k in 2 + mark.grade:
				_burst(i, [0.16, 0.90, 0.40, 0.66, 0.28][k], 0.62 - 0.08 * (k % 2), 0.13 * k, 1.0)
			_turn(i)

func _dress(i: int) -> void:
	var it: Dictionary = panes[i]
	var lane = stage.lanes[i]
	var r: Rect2 = rects[i]
	var tone := Vector3(lane.color.r, lane.color.g, lane.color.b)
	var head: Vector2 = (_head(i) - r.position) / r.size.y
	for pair in [["was", Ages.picture(Ages.ALL[age[i]].year + "-sky")], ["next", Ages.picture(Ages.ALL[next[i]].year + "-sky")], ["tone", tone], ["wide", _wide(i)],
			["heat", lane.heat], ["edge", edge[i]], ["head", head], ["near", 1.0 if here[i] or roam == i else 0.0], ["flash", flash[i]]]:
		it.sky.material.set_shader_parameter(pair[0], pair[1])
	var box := Vector4(r.position.x, r.position.y, r.size.x, r.size.y)
	for pair in [["px", stage.size], ["rect", box], ["tone", tone], ["heat", lane.heat], ["edge", edge[i]], ["hush", calm[i]], ["words", quiet[i]], ["rich", clampf(remap(lane.color.get_luminance(), 0.40, 0.48, 1, 0), 0, 1)], ["keep", Vector2(Ages.ALL[age[i]].keep, Ages.ALL[next[i]].keep)]]:
		it.cards.material.set_shader_parameter(pair[0], pair[1])
	for pair in [["px", stage.size], ["rect", box], ["tone", tone], ["t", stage.clock], ["voice", lane.voice.get("voice", 0.0)], ["hush", calm[i]]]:
		it.comet.material.set_shader_parameter(pair[0], pair[1])
	it.fire.queue_redraw()
	it.comet.queue_redraw()
	it.cards.queue_redraw()

func _head(i: int) -> Vector2:
	if roam == i:
		return _spot(i, 0, 0.56 if stage.lanes[i].shown.is_empty() else 0.665) + Vector2(roam_at * _tall(i), 0)
	return target(i) + DIR * gone[i] * _wide(i) * _tall(i) * (1.0 if gone[i] < 0 else 0.6)

func _draw_comet(i: int) -> void:
	if not here[i] and roam != i:
		return
	var h := _tall(i)
	var head: Vector2 = _head(i) - rects[i].position
	var dir := Vector2(0.995, 0.10) if roam == i else DIR
	var spot := func(d: float) -> Vector2:
		var u := maxf(0, d) / h
		return head - dir * d + dir.orthogonal() * h * 0.022 * u * sin(u * 4.0 - stage.clock * 2.6)
	var long: float = size_[i] * h * 0.9
	var u := smoothstep(-0.3, 0.3, edge[i] - head.x / h)
	panes[i].comet.z_index = int(Ages.ALL[next[i] if u > 0.5 else age[i]].has("near"))
	for pair in [[age[i], 1.0 - u], [next[i], u]]:
		if pair[1] > 0:
			Comet.paint(panes[i].comet, Ages.picture(Ages.ALL[pair[0]].year + "-comet"), spot, long, 0.46 * h * (1.0 + 0.25 * stage.lanes[i].cheer), Color(1, 1, 1, pair[1]))

func _draw_cards(i: int) -> void:
	_draw_age(i, age[i], 0.0)
	if edge[i] > -9:
		_draw_age(i, next[i], 1.0)

func _draw_age(i: int, which: int, role: float) -> void:
	var canvas: Control = panes[i].cards
	var h: float = rects[i].size.y
	var lane = stage.lanes[i]
	var awake: float = 0.25 + 0.75 * lane.heat
	var both := _shared(i)
	var bow: float = both.x * 0.09 * sin(both.y * TAU) * echo.get("side", 1.0)
	for row in Ages.ALL[which].rows:
		if level > 0 and row.has("spare"):
			continue
		if row.has("dominoes"):
			rows[i].pieces.paint(canvas, h, h, role)
			continue
		var crowd := []
		for it in Ages.standing(row, rects[i].size.x / h, stage.beat):
			if row.has("water"):
				_draw_water(canvas, i, row, it, role)
				continue
			var card: Array = it[0]
			var size: Vector2 = it[2] * h
			var n: int = it[3]
			var push: Vector2 = lift(rects[i].position + Vector2(it[1] * h, 0.85 * h)) * row.ride
			var up := push.x
			# Every other one is in the air while the rest land, and each landing gives a little.
			var step := fposmod(stage.beat * 0.5 + 0.5 * (n % 2), 1.0)
			var jump: float = 4.0 * step * (1.0 - step) * row.get("hop", 0.0) * awake
			var squash: float = 0.05 * exp(-step * 9.0) * awake * float(row.get("hop", 0.0) > 0.015)
			var turn: float = row.get("rock", 0.0) * sin(stage.beat * PI / 4 + n) * (0.5 + 0.5 * lane.heat) + push.y + bow * float(row.has("hop"))
			var foot := Vector2(it[1] * h, (row.foot - up - jump) * h)
			var color := Color(role, row.get("shade", 1.0), clampf(up * 3.0, 0, 0.3))
			var its := _mood(i, rects[i].position + foot - Vector2(0, size.y * 0.6), up)
			# Two and two lean together in an embrace.
			turn += its.hug * (0.07 if n % 2 == 0 else -0.07) * float(row.get("hop", 0.0) > 0.015) * row.get("lean", 1.0)
			crowd.append({card = card[0], foot = foot, turn = turn, size = size, flip = card[2], squash = squash, mood = its, n = n, behind = row.has("behind"), color = color})
		# In a thick crowd arms come up from behind, so that they never cross a face.
		if row.has("behind"):
			for who in crowd:
				People.paint_arms(canvas, who)
		for who in crowd:
			canvas.draw_set_transform(who.foot, who.turn, Vector2(who.flip * (1.0 + who.squash), 1.0 - who.squash))
			canvas.draw_texture_rect(Ages.picture(who.card), Rect2(-who.size.x / 2, -who.size.y, who.size.x, who.size.y), false, who.color)
		canvas.draw_set_transform(Vector2.ZERO)
		for who in crowd:
			if not row.has("behind"):
				People.paint_arms(canvas, who)
			People.paint_things(canvas, who)

## Water is one long card that bends where a wave runs through it, and it swells with the bar. Its foot stays down.
func _draw_water(canvas: Control, i: int, row: Dictionary, it: Array, role: float) -> void:
	var h: float = rects[i].size.y
	var points := PackedVector2Array()
	var uvs := PackedVector2Array()
	var colors := PackedColorArray()
	var corners := PackedInt32Array()
	var parts := maxi(4, int(it[2].x / 0.045))
	for k in parts + 1:
		var x: float = it[1] + it[2].x * (float(k) / parts - 0.5)
		var up: float = lift(rects[i].position + Vector2(x * h, 0.85 * h)).x * row.ride + row.swell * sin(x * row.get("long", 5.0) - stage.beat * PI / 4 + row.foot * 40.0)
		for s in 2:
			points.append(Vector2(x * h, (row.foot - (up + it[2].y) * (1 - s)) * h))
			uvs.append(Vector2(float(k) / parts if it[0][2] > 0 else 1.0 - float(k) / parts, s))
			colors.append(Color(role, row.get("shade", 1.0), clampf(up * 3.0, 0, 0.3)))
		if k > 0:
			corners.append_array([k * 2 - 2, k * 2 - 1, k * 2, k * 2 - 1, k * 2 + 1, k * 2])
	RenderingServer.canvas_item_add_triangle_array(canvas.get_canvas_item(), corners, points, colors, uvs, PackedInt32Array(), PackedFloat32Array(), Ages.picture(it[0][0]).get_rid())

## The comet itself changes hands. It bends out of one sky into the next and turns from one age's art into the other's.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var h: float = rects.values()[0].size.y
	var long := 1.6 * h
	var line := Comet.way(a, b, DIR, (1.1 if b.x >= a.x - h * 0.2 else 1.7) * h, long * 1.2)
	var far := Comet.length(line)
	var go := t * t * (3 - 2 * t)
	var s := lerpf(long * 1.2, far - long, go)
	var spot := func(d: float) -> Vector2: return Comet.along(line, s - d)
	for pair in [[_nearest(a), 1.0 - go], [_nearest(b), go]]:
		if pair[1] > 0.02 and pair[0] >= 0:
			Comet.paint(canvas, Ages.picture(Ages.ALL[next[pair[0]]].year + "-comet"), spot, long, 0.40 * h, Color(from.lerp(to, go).lerp(Color.WHITE, 0.35), pair[1] * (1.0 - after)), _clear)
	if after > 0:
		canvas.draw_arc(b, h * (0.05 + 0.30 * after), 0, TAU, 56, Color(to.lerp(Color.WHITE, 0.4), 1.0 - after), 0.03 * h * (1.0 - after), true)

## How clear the flying comet is at a place: only a breath of light where words stand.
func _clear(spot: Vector2) -> float:
	var i := _nearest(spot)
	if i < 0:
		return 1.0
	return 1.0 - 0.75 * calm[i] * (1.0 - smoothstep(0.50, 0.62, (spot.y - rects[i].position.y) / _tall(i)))

func _nearest(spot: Vector2) -> int:
	for i in rects:
		if rects[i].has_point(spot):
			return i
	return -1

func _light(canvas: Control) -> void:
	fx.paint(canvas, ["ring"])
	var star := Ages.picture("star")
	for it in gifts:
		if not rects.has(it.lane):
			continue
		var u: float = it.age / 0.5
		var to := target(it.lane)
		var spot: Vector2 = it.from.bezier_interpolate(it.from - Vector2(0, 0.10 * _tall(it.lane)), to - Vector2(0.1, 0.02) * _tall(it.lane), to, u * u * (3 - 2 * u))
		var r: float = _tall(it.lane) * 0.045 * (1.0 - 0.5 * u)
		canvas.draw_set_transform(spot, u * 5.0)
		canvas.draw_texture_rect(star, Rect2(-r, -r, 2 * r, 2 * r), false, Color(stage.lanes[it.lane].color.lerp(Color.WHITE, 0.65), 1.0 - u * u * u))
	canvas.draw_set_transform(Vector2.ZERO)

## Fireworks go up behind the people.
func _draw_fire(i: int) -> void:
	for it in bursts:
		if it.lane == i and it.age > 0:
			_draw_burst(panes[i].fire, it, it.age / 1.3)

## A firework: rays that open fast, hang and fall. Each is a thin drop of light, sharp at the tail.
func _draw_burst(canvas: Control, it: Dictionary, u: float) -> void:
	var tone: Color = stage.lanes[it.lane].color
	var open := 1.0 - pow(1.0 - minf(1.0, u * 1.25), 4)
	var close := lerpf(open * 0.12, open * 0.92, smoothstep(0.25, 1.0, u))
	var words := 0.60 * _tall(it.lane)
	var points := PackedVector2Array()
	var colors := PackedColorArray()
	var corners := PackedInt32Array()
	for k in 44:
		var way: Vector2 = Vector2.from_angle(TAU * (k + it.turn) / 44) * it.size * [1.0, 0.58][k % 2]
		var fall := Vector2(0, it.size * 0.5 * u * u)
		var tip: Vector2 = it.at + way * open + fall
		var tail: Vector2 = it.at + way * close + fall * 0.6
		var along: Vector2 = (tip - tail).normalized() * it.size * 0.05 * (1.0 - 0.6 * u)
		var side: Vector2 = along.orthogonal() * 0.16
		var seen: float = (1.0 - u * u) * (0.3 if tip.y < words and calm[it.lane] > 0 else 1.0)
		var n := points.size()
		points.append_array([tail, tip + side, tip + along * 0.4, tip - side])
		var bright := tone.lerp(Color.WHITE, 0.55 if k % 2 == 0 else 0.9)
		colors.append_array([Color(tone, 0.0), Color(bright, seen), Color(bright, seen), Color(bright, seen)])
		corners.append_array([n, n + 1, n + 3, n + 1, n + 2, n + 3])
	if points:
		RenderingServer.canvas_item_add_triangle_array(canvas.get_canvas_item(), corners, points, colors)

func _over(canvas: Control) -> void:
	var card := title_card()
	for i in rects:
		var lane = stage.lanes[i]
		if lane.shown.is_empty() and card <= 0:
			_year(canvas, i)
		if stage.rate > 0 and lane.line and lane.line.entry and lane.to_go > 0 and lane.to_go < Lane.NOTICE:
			_count(canvas, i)
	if card > 0:
		_title(canvas, card)

## What year it is, where words would be.
func _year(canvas: Control, i: int) -> void:
	var h := _tall(i)
	var u := clampf((edge[i] - _wide(i) * 0.5) * 3.0 + 0.5, 0, 1) if edge[i] > -9 else 0.0
	var tone: Color = stage.lanes[i].color.lerp(Color.WHITE, 0.45)
	for pair in [[age[i], 1.0 - u], [next[i], u]]:
		if pair[1] > 0:
			text.say(canvas, Ages.ALL[pair[0]].year, _spot(i, Ages.ALL[pair[0]].free, 0.10), int(0.10 * h), Color(tone, 0.8 * pair[1]))

## Four stars in the comet's way. One lights up on each beat of the count, and then it comes through them.
func _count(canvas: Control, i: int) -> void:
	var lane = stage.lanes[i]
	var h := _tall(i)
	var star := Ages.picture("star")
	var tone: Color = lane.color
	for k in 4:
		var n := 4 - k
		var spot := _spot(i, 0.38, 0.70) + Vector2(k - 1.5, 0.05 * (k - 1.5)) * 0.23 * h
		var lit: bool = lane.count > 0 and lane.count <= n
		var now: bool = lane.count == n
		var r: float = h * (0.14 if lit else 0.045 + 0.012 * stage.pulse) * (1.0 + (0.7 * exp(-lane.into * 9) if now else -0.12 if lit else 0.0))
		canvas.draw_set_transform(spot, 0.25 * sin(stage.beat * PI / 2 + k) + (1.5 * exp(-lane.into * 7) if now else 0.0))
		for rim in ([[1.18, Color(0.04, 0.02, 0.06)], [1.0, Color.WHITE.lerp(tone, 0.12 if now else 0.35)]] if lit else [[1.0, Color(tone.lerp(Color.WHITE, 0.5), 0.8)]]):
			canvas.draw_texture_rect(star, Rect2(-r * rim[0], -r * rim[0], 2 * r * rim[0], 2 * r * rim[0]), false, rim[1])
		canvas.draw_set_transform(Vector2.ZERO)
		if lit:
			text.say(canvas, str(n), spot, int(r * 1.15), Color(0.05, 0.02, 0.08))

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.04, 0.055), rect.size * Vector2(0.92, 0.52))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var night: Color = lane.color.lerp(Color.BLACK, 0.90)
	# Sung words keep their full color. Only blue is dark enough to need some white.
	var sung: Color = lane.color.lerp(Color.WHITE, lerpf(0.10, 0.34, smoothstep(0.3, 1.0, lane.color.b)))
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.WHITE, lit = sung if pair.is_empty() else pair[1], rim = night, edge = 0.20,
			shade = Color(night, 0.8), drop = Vector2(0.03, 0.06), pop = 0.035, lift = 0.10}
	text.read(canvas, lane, stage, _box(i), int(minf(rect.size.y * 0.165, rect.size.x * 0.092)), look, alpha)

func _title(canvas: Control, alpha: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size * Vector2(0.5, 0.40)
	canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0.03, 0.01, 0.05, 0.55 * alpha))
	var px := int(190 * u)
	while px > 40 and text.width(stage.song.title, px) > stage.size.x * 0.86:
		px = int(px * 0.92)
	for row in [[stage.song.title, mid, px, Color.WHITE], [stage.song.artist, mid + Vector2(0, px * 0.8), int(72 * u), Color(1, 0.9, 0.62)]]:
		text.say(canvas, row[0], row[1], row[2], Color(row[3], alpha), Color(0.04, 0.02, 0.06, alpha), int(row[2] * 0.24))
