extends "res://core/theme.gd"
## A paper theatre on a lake. Three allied cities and the lizards who came by ship each hold a window.
## Whoever sings next rises out of the water, and each beat of the count throws open one hoop of the crown.

const Fx := preload("res://core/fx.gd")
const Puppets := preload("res://themes/conquest/puppets.gd")
const INK := Color(0.09, 0.03, 0.07)
const PAPER := Color(1.0, 0.96, 0.86)
const GOLD := Color(1.0, 0.80, 0.30)
const LIZARDS := 1                 ## The gold mic. The others are the Mexica, the Tepaneca and the Acolhua.
const OWN := ["red", "pikeman", "green", "blue"]
const RIVAL := ["pikeman", "coyote", "musketeer", "pikeman"]
const GIANT := [1.10, 0.84, 1.14, 0.76]      ## How large each company's warriors are. No face reaches the words.
const PALE := [0.32, 0.0, 0.28, 0.45]        ## How much white is in a sung word, so that it stands out from its window.
const BLOOMS := ["bloom_a", "bloom_b", "bloom_c"]
const PLUMES := 24
const RIBS := 14
const GARLAND := 22

var text := Lyrics.new(face("Grenze"))
var back: ShaderMaterial
var layer: CanvasLayer
var sheets := []                   ## What goes over all the windows: the title, and what crosses a border.
var windows := {}                  ## Lane -> the Control that is cut off at the window's edge.
var fx := Fx.new()
var open_ := [0.0, 0.0, 0.0, 0.0]  ## How far each crown is open, and how fast it moves.
var speed := [0.0, 0.0, 0.0, 0.0]
var voice := [0.0, 0.0, 0.0, 0.0]
var leap := [0.0, 0.0, 0.0, 0.0]
var veil := [0.0, 0.0, 0.0, 0.0]   ## How dark it is behind the words.
var gaze := [Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO]
var gifts := [0, 0, 0, 0]          ## Flowers earned, and when each one that hangs there came out.
var born := [{}, {}, {}, {}]
var sailed := [0.0, 0.0, 0.0, 0.0] ## How far the other side's ship has come in, and from which side.
var side := [-1, 1, 1, -1]
var struck := [-9.0, -9.0, -9.0, -9.0]   ## When a good line last bowled over the other side's crew,
var floored := [-9.0, -9.0, -9.0, -9.0]  ## and when one from another window did it to this company.
var falling: Array[Dictionary] = []

func _ready() -> void:
	big_face = "Grenze"
	own = 0.92
	handoffs = false  # They are drawn here, on paper instead of in light.
	back = backdrop("""shader_type canvas_item;
uniform sampler2D scene : filter_linear_mipmap;
uniform float unit[4]; uniform float foot[4]; uniform float lift[4]; uniform float t; uniform float pulse;
void fragment() {
	vec2 at = UV / own_px;
	vec3 c = vec3(.1);
	for (int k = 0; k < own_count; k++) {
		vec4 r = own_rect[k];
		if (at.x < r.x || at.y < r.y || at.x >= r.x + r.z || at.y >= r.y + r.w) continue;
		vec2 q = (at - vec2(r.x + r.z * .5, foot[k])) / unit[k];
		float wet = step(-380., q.y);
		q.x += wet * 5. * sin(q.y * .11 + t * 1.3) * (380. + q.y) / 380.;
		float l = textureLod(scene, vec2(1. - abs(.5 - abs(q.x) / 2560.), 1. - abs(q.y) / 1080.), max(0., -log2(unit[k]))).r;
		float glow = exp(-length((q - vec2(0., -330.)) * vec2(.8, 1.)) / 340.);
		l += lift[k] + (.05 + (.16 + .05 * pulse) * own_heat[k]) * glow;
		vec2 f = (at - r.xy) / r.zw * 2. - 1.;
		l *= 1. - .34 * pow(abs(f.x), 4.) - .16 * pow(abs(f.y), 6.);
		c = vec3(l);
	}
	COLOR = vec4(c, 1.);
}""")
	back.set_shader_parameter("scene", Puppets.card("scene"))
	layer = CanvasLayer.new()
	layer.layer = 2
	add_child(layer)
	sheets = [sheet(6, _title), sheet(8, _crossing)]
	for it in sheets:
		it.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	text.gap = 0.20
	words_on_top()

func arranged() -> void:
	for it in windows.values():
		it.queue_free()
	windows.clear()
	var lifts := PackedFloat32Array()
	for i in rects:
		var pane := Control.new()
		pane.position = rects[i].position
		pane.size = rects[i].size
		pane.clip_contents = true
		pane.mouse_filter = Control.MOUSE_FILTER_IGNORE
		pane.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		pane.draw.connect(_window.bind(pane, i))
		layer.add_child(pane)
		windows[i] = pane
		lifts.append(0.15 if i == LIZARDS else 0.0)  # Dark gold would be brown.
	lifts.resize(4)
	back.set_shader_parameter("lift", lifts)

func new_song() -> void:
	gifts = [0, 0, 0, 0]

# A window is measured from the middle of its foot. A tall one is 1080 units high, a long one 720.
func _long(i: int) -> bool:
	return rects[i].size.x > rects[i].size.y * 2.4

## A quarter of the screen. It gets fewer things.
func _small(i: int) -> bool:
	return rects[i].size.y < stage.size.y * 0.75 and not _long(i)

func _unit(i: int) -> float:
	return rects[i].size.y / (720.0 if _long(i) else 1080.0)

func _base(i: int) -> Transform2D:
	return Transform2D(0, Vector2.ONE * _unit(i), 0, Vector2(rects[i].size.x / 2, rects[i].size.y))

func _heart(i: int) -> Vector2:
	return Vector2(0, -196 if _long(i) else -330)

func target(i: int) -> Vector2:
	return rects[i].position + _base(i) * _heart(i)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else rects[i].get_center()

func _slot_of(i: int, n: int) -> Vector2:
	var step := 78.0 if _long(i) else 80.0
	var k := n % GARLAND
	return Vector2((k / 2 + 0.5) * step * (1 if k % 2 else -1), 46 - (720 if _long(i) else 1080))

func tick(delta: float) -> void:
	fx.step(delta)
	var units := PackedFloat32Array()
	var feet := PackedFloat32Array()
	for i in rects:
		units.append(_base(i).x.x)
		feet.append(rects[i].position.y + _base(i).origin.y)
		var lane = stage.lanes[i]
		voice[i] = lerpf(voice[i], clampf(lane.voice.get("voice", 0.0) * 1.15, 0, 1), 1 - exp(-delta * 22))
		leap[i] *= exp(-delta * 4.5)
		var want: float = [0.0, 0.12, 0.25 * (5 - lane.count), 1.0][lane.state]
		# A spring: it goes a little too far and comes back.
		for k in 2:
			speed[i] += (150.0 * (want - open_[i]) - 13.5 * speed[i]) * delta / 2
			open_[i] += speed[i] * delta / 2
		sailed[i] = move_toward(sailed[i], 0.0 if lane.state == Lane.REST else 1.0, delta / 1.8)
		if sailed[i] == 0:
			side[i] = -1 if posmod(floori(stage.bar / 4), 2) == 0 else 1
		veil[i] = lerpf(veil[i], 0.0 if lane.shown.is_empty() else reading(i), 1 - exp(-delta * 5))
		gaze[i] = gaze[i].lerp(_look(i), 1 - exp(-delta * 12))
		windows[i].queue_redraw()
	for it in sheets:
		it.queue_redraw()
	for it in falling:
		it.age += delta
	falling = falling.filter(func(it): return it.age < it.life)
	units.resize(4)
	feet.resize(4)
	back.set_shader_parameter("unit", units)
	back.set_shader_parameter("foot", feet)
	back.set_shader_parameter("t", stage.clock)
	back.set_shader_parameter("pulse", stage.pulse)

## Which way the light on the words is, seen from the face. It looks up at them and along the line.
func _look(i: int) -> Vector2:
	var lane = stage.lanes[i]
	var known: Array = text.spots.get(i, {}).get(lane.line.get("id", -1), [])
	if known.is_empty() or lane.to_go > 1:
		return Vector2(0, 0.3)
	var light := target(i)
	for r in known[0].tracks.size():
		if stage.bar >= known[0].tracks[r].time[0]:
			light = Vector2(known[1].x + Lyrics.edge(known[0].tracks[r], stage.bar), known[1].y)
	var way: Vector2 = (light - target(i)) / (rects[i].size * Vector2(0.3, 0.3))
	return way.clamp(-Vector2.ONE, Vector2.ONE)

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	match mark.kind:
		0:
			born[i][gifts[i] % GARLAND] = stage.clock
			gifts[i] += 1
		1:
			fx.add("ring", _heart(i), GOLD, 330, 0.45, {lane = i})
		2:
			leap[i] = maxf(leap[i], 0.5)
			fx.add("spark", _heart(i), GOLD, 420, 0.6, {lane = i, n = 14, drop = 0.6})
		3:
			leap[i] = 1.0
			speed[i] += 2.0 * mark.grade
			if mark.grade > 1:
				_bowl_over(i)
			var half: float = rects[i].size.x / _unit(i) / 2
			for k in 6 + 5 * mark.grade:
				falling.append({lane = i, x = fx.rng.randf_range(-half, half), sway = fx.rng.randf_range(-1, 1), late = fx.rng.randf_range(0, 0.35), name = BLOOMS[k % 3], age = 0.0, life = 1.9})

## The other side falls over like paper: the crew in this window, and whole companies that have nothing to sing.
func _bowl_over(i: int) -> void:
	struck[i] = stage.clock
	for j in rects:
		if (j == LIZARDS) != (i == LIZARDS) and stage.lanes[j].state in [Lane.REST, Lane.READY]:
			floored[j] = stage.clock

func _window(canvas: Control, i: int) -> void:
	var m := _base(i)
	var lane = stage.lanes[i]
	var heat: float = lane.heat
	var long := _long(i)
	var half: float = rects[i].size.x / m.x.x / 2
	# At rest everybody stands in the shade of the mic's color.
	var tone := Color.WHITE.lerp(lane.color.lerp(Color(0.42, 0.38, 0.42), 0.35), 0.62 * (1 - heat))
	_fan(canvas, m, i, lane.color, heat)
	_border(canvas, m, half, -112 if not long else -86, lane.color.lerp(PAPER, 0.42), 0.82)
	if i != LIZARDS:
		var size: float = (0.60 if long else 1.0) * (1 + 0.05 * leap[i])
		Puppets.mask(canvas, m * Transform2D(0, Vector2.ONE * size, 0, _heart(i) + _sunk(i)), ["red", "", "green", "blue"][i], stage.beat, heat, open_[i], voice[i], gaze[i], tone)
	else:
		_captain(canvas, m, i, heat, tone, long)
	_company(canvas, m, i, heat, tone, half)
	_shade(canvas, m, i)
	_boats(canvas, m, i, heat, tone, half)
	if i == LIZARDS:
		_toads(canvas, m, i, heat, tone)
	_water(canvas, m, half, -62, 0.74, stage.beat, lane.color.lerp(PAPER, 0.10))
	_song(canvas, m, i, long)
	_border(canvas, m, half, -720 if long else -1080, lane.color.lerp(PAPER, 0.12), 0.66)
	_garland(canvas, m, i)
	for it in fx.items:
		if it.lane == i:
			canvas.draw_set_transform_matrix(m)
			fx.call("_" + it.kind, canvas, it, it.age / it.life)

## This window's own warriors, one on either side. A long window has room for a second rank.
func _company(canvas: Control, m: Transform2D, i: int, heat: float, tone: Color, half: float) -> void:
	for rank in ([1, 0] if _long(i) else [0]):
		for s in [-1, 1]:
			var size: float = GIANT[i] * ((0.54 if rank else 0.86) if _long(i) else 1.0)
			var spot := Vector2(s * (half - (480 if rank else 200)), -40) if _long(i) else Vector2(s * 676 * _unit(i) / m.x.x, -30)
			var flat := Puppets.fall(stage.clock - floored[i] - 0.10 * rank - 0.05 * (s + 1))
			var stand := Transform2D(0, Vector2(size * (1 + 0.10 * flat), size * (1 - 0.90 * flat)), -0.25 * s * flat, spot)
			Puppets.figure(canvas, m * stand, OWN[i], -s, stage.beat, 0.15 + 0.85 * heat, leap[i], tone)

## The crown: long plumes, or the ribs of a frill, that rise from both sides and close at the top.
func _fan(canvas: Control, m: Transform2D, i: int, color: Color, heat: float) -> void:
	var lizard := i == LIZARDS
	var n := RIBS if lizard else PLUMES
	var name := "rib" if lizard else "plume"
	var pin := Vector2(Puppets.card(name).get_width() / 2.0, 740)
	var far := 1.72
	var root := _heart(i) + Vector2(0, 40)
	var size := 1.70 if lizard else 1.24
	var flare: float = 0.018 * stage.pulse * heat + 0.012 * voice[i]
	for k in n / 2:
		# From the outside in, so that the last ones to stand are on top.
		var part := 1.0 - (k + 0.5) / (n / 2)
		var show := clampf(open_[i] * 1.12 - 0.12 * (1 - part), -0.05, 1.15)
		var ripple: float = 0.016 * sin(stage.clock * 2.1 + k * 0.7) * (0.3 + voice[i])
		var deep: float = (0.16 if k % 2 else 0.22) if lizard else (0.36 if k % 2 else 0.48)
		for s in [-1, 1]:
			var turn: float = s * (lerpf(1.98 + 0.012 * k, far * part * (1 + flare), show) + ripple)
			var long: float = size * lerpf(0.72, 1.0, clampf(show, 0, 1)) * (0.94 if k % 2 else 1.0)
			if _long(i):  # An oval, so that its tips stay outside a long window.
				long *= 0.80 + 0.75 * absf(sin(turn))
			Puppets.lay(canvas, m, name, root, pin, color.darkened(deep), turn, Vector2(size * (1.6 if _long(i) else 1.0), long))

## A row of codex water, running in from both wings. It moves one crest on each beat.
func _water(canvas: Control, m: Transform2D, half: float, top: float, size: float, beat: float, tone: Color) -> void:
	var tile := Puppets.card("water")
	var step := 512.0 * size
	var run := fposmod((floorf(beat) + smoothstep(0.0, 0.7, fposmod(beat, 1.0))) * 64 * size, step)
	for s in [-1, 1]:
		canvas.draw_set_transform_matrix(m * Transform2D(0, Vector2(-s, 1) * size, 0, Vector2(0, top)))
		for k in range(-1, ceili(half / step)):
			var x := -(k + 1) * 512 + run / size - 512
			var wide := minf(512, -x)  # The two halves meet in the middle.
			if wide > 0:
				canvas.draw_texture_rect_region(tile, Rect2(x, 0, wide, 170), Rect2(0, 0, wide, 170), tone)

## A soft dark place behind the words, so that the giants may stand behind them.
func _shade(canvas: Control, m: Transform2D, i: int) -> void:
	var box := Rect2(_box(i).position - rects[i].position, _box(i).size)
	var size := box.size / _unit(i) * Vector2(1.16, 1.35)
	var mid := Vector2(0, (box.get_center().y - rects[i].size.y) / _unit(i))
	canvas.draw_set_transform_matrix(m)
	canvas.draw_texture_rect(Puppets.card("shade"), Rect2(mid - size / 2, size), false, Color(stage.lanes[i].color.darkened(0.80), 0.55 * veil[i]))

func _border(canvas: Control, m: Transform2D, half: float, top: float, tone: Color, size: float) -> void:
	for s in [-1, 1]:
		canvas.draw_set_transform_matrix(m * Transform2D(0, Vector2(s, 1) * size, 0, Vector2(0, top)))
		for k in ceili(half / (512 * size)):
			canvas.draw_texture(Puppets.card("border"), Vector2(k * 512, 0), tone)

## Who sleeps lies low in the water and comes up as the turn does.
func _sunk(i: int) -> Vector2:
	return Vector2(0, (100 if _long(i) else 180) * (1 - smoothstep(0.0, 0.6, open_[i])))

## The frilled captain on the after castle of his ship.
func _captain(canvas: Control, m: Transform2D, i: int, heat: float, tone: Color, long: bool) -> void:
	# Every fourth bar he looks the other way, turned over like a card within half a beat.
	var four := fposmod(stage.bar / 4, 2.0)
	var faces := (1.0 if four < 1 else -1.0) * (2 * smoothstep(0.0, 1 / 32.0, fposmod(four, 1.0)) - 1)
	faces = maxf(absf(faces), 0.2) * (1.0 if faces > 0 else -1.0)
	var here := m * Transform2D(0, Vector2.ONE * (0.64 if long else 1.10), 0, _heart(i) + _sunk(i) * 0.6 - Vector2(0, 40 * leap[i]))
	Puppets.captain_body(canvas, here, faces, stage.beat, heat, tone)
	Puppets.lay(canvas, m, "stern", Vector2(0, -24 if long else -30), Vector2(199, 330), tone, 0.012 * Puppets.swing(stage.beat) * heat, Vector2.ONE * (0.46 if long else 0.78))
	Puppets.captain_head(canvas, here, faces, stage.beat, heat, clampf(open_[i], 0, 1.1), voice[i], tone)

## The other side comes in by water from the edge, and the lake lifts it: a lizard in a carrack, or a coyote in a
## dugout. It answers on the beats in between, and a good line throws it over.
func _boats(canvas: Control, m: Transform2D, i: int, heat: float, tone: Color, half: float) -> void:
	var ship := i != LIZARDS
	var size := 0.44 if _long(i) else (0.50 if ship else 0.56)
	# A ship lies deep and close to the face, clear of the giants' round shields.
	var berth := Vector2(half - 760, -36) if _long(i) else (Vector2(345, 6) if ship else Vector2(412, -36))
	var in_ := smoothstep(0.0, 1.0, sailed[i])
	for s in ([side[i]] if _small(i) else [-1, 1]):
		var x := lerpf(half + 260, berth.x, in_)
		var over := Puppets.fall(stage.clock - struck[i] - 0.04 * (s + 1))
		var wave: float = stage.bar * PI + s
		var boat := m * Transform2D(0.07 * cos(wave) + 0.10 * s * over, Vector2(s, 1) * size, 0, Vector2(s * x, berth.y + 18 * sin(wave)))
		var deck := boat * Transform2D(1.35 * over, Vector2(s, 1) * (0.94 if ship else 1.10), 0, Vector2(-34 if ship else 0, -58))
		Puppets.figure(canvas, deck, RIVAL[i], -s, stage.beat + 1, 0.25 + 0.65 * heat, 0.0, tone)
		if ship:
			Puppets.lay(canvas, boat, "ship", Vector2.ZERO, Vector2(428, 690), tone)
		else:
			Puppets.lay(canvas, boat, "canoe", Vector2.ZERO, Vector2(328, 140), tone)

## Two toads keep the beat with their throats, and for each beat of the count one of them leaps.
func _toads(canvas: Control, m: Transform2D, i: int, heat: float, tone: Color) -> void:
	var lane = stage.lanes[i]
	for n in 2:
		var s := 2 * n - 1
		var puff: float = Puppets.breath(stage.beat + n) * (0.25 + 0.85 * heat)
		var high: float = 0.35 * leap[i]
		if lane.count > 0 and lane.count % 2 == n:
			high = sin(PI * clampf(lane.into * 1.5, 0, 1))
			puff = 1.0 - high
		var size := 0.36 if _long(i) else 0.50
		Puppets.toad(canvas, m * Transform2D(0, Vector2.ONE * size, 0, Vector2(s * 440 * size, -64)), s, puff, high, tone * Color(1.25, 1.2, 1.1))

## The painters' sign for song. It curls out of the mouth on both sides while there is a voice.
func _song(canvas: Control, m: Transform2D, i: int, long: bool) -> void:
	var size: float = voice[i] * (0.72 if long else 1.0)
	if size < 0.05:
		return
	for s in [-1, 1]:
		var from := _heart(i) + _sunk(i) + Vector2(s * (54 if long else 88), 84 if long else 138)
		Puppets.lay(canvas, m, "scroll", from, Vector2(40, 250), Color(1, 1, 1, clampf(size * 3, 0, 1)), s * (0.10 + 0.08 * sin(stage.clock * 5)), Vector2(s, 1) * (0.35 + 0.75 * size))

## Flowers earned hang along the top, each word's new one large at first. A whole line brings a shower
## of them, below the words.
func _garland(canvas: Control, m: Transform2D, i: int) -> void:
	var pin := Puppets.middle("bloom_a")
	for n in mini(gifts[i], GARLAND):
		var k: int = n if gifts[i] <= GARLAND else maxi(n, n + (gifts[i] - 1 - n) / GARLAND * GARLAND)
		var new := exp(-5 * (stage.clock - born[i][n]))
		var spot := _slot_of(i, n) + Vector2(0, 5 * Puppets.hop(stage.beat + (n / 2) % 2))
		Puppets.lay(canvas, m, BLOOMS[k / 2 % 3], spot, pin, Color.WHITE, 0.2 * Puppets.swing(stage.beat + n / 2) + 3 * new, Vector2.ONE * (0.50 + 0.10 * minf(3, k / GARLAND)) * (1 + 0.9 * new))
	for it in falling:
		if it.lane == i and it.age > it.late:
			var t: float = (it.age - it.late) / (it.life - it.late)
			var top: float = (_box(i).end.y - rects[i].end.y) / _unit(i)
			Puppets.lay(canvas, m, it.name, Vector2(it.x + 50 * sin(t * 6 + it.sway * 3), lerpf(top, 40, t * (0.6 + 0.4 * t))), pin, Color(1, 1, 1, minf(1, 5 * minf(2 * t, 1 - t))), it.sway * 6 * t, Vector2(0.42 * cos(t * 9 + it.sway), 0.42))

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if _long(i):
		return Rect2(rect.position + rect.size * Vector2(0.15, 0.125), rect.size * Vector2(0.70, 0.445))
	return Rect2(rect.position + rect.size * Vector2(0.04, 0.085), rect.size * Vector2(0.92, 0.415))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var box := _box(i)
	var most := int(minf(rects[i].size.y * 0.175, rects[i].size.x * 0.085))
	var dark: Color = lane.color.darkened(0.93)
	for line in lane.shown:
		var lay := text.lay_out(line, lane, box, most)
		var size := Vector2(lay.width + 2.4 * lay.px, lay.height + 0.9 * lay.px)
		var mid := text.top_of(line, lane, box, lay, most) + Vector2(0, lay.height / 2)
		canvas.draw_texture_rect(Puppets.card("shade"), Rect2(mid - size / 2, size), false, Color(dark, 0.62 * alpha * Lyrics.presence(line, lane, stage)))
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		return {base = Color.WHITE, lit = tone.lerp(Color.WHITE, PALE[i]), rim = dark, edge = 0.24, halo = Color(dark, 0.5), halo_edge = 0.44, pop = 0.04, lift = 0.10}
	text.read(canvas, lane, stage, box, most, look, alpha)

func _title(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size * Vector2(0.5, 0.40)
	var m := Transform2D(0, Vector2.ONE * u, 0, mid)
	canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(INK, 0.15 * card))
	canvas.draw_rect(Rect2(0, mid.y - 160 * u, stage.size.x, 300 * u), Color(0.15, 0.06, 0.13, 0.94 * card))
	for top in [-165, 125]:
		_border(canvas, m, stage.size.x / u / 2, top, Color(GOLD, card), 0.70)
	for s in [-1, 1]:
		for k in 2:
			var shield: String = [["red_shield", "green_shield"], ["coyote_shield", "blue_shield"]][k][(s + 1) / 2]
			var slide := 220 * (1 - card)
			Puppets.lay(canvas, m, shield, Vector2(s * (560.0 + 240 * k + slide), -300 + 24 * k), Puppets.middle(shield), Color(1, 1, 1, card), 0.12 * Puppets.swing(stage.beat + k), Vector2.ONE * (0.92 + 0.06 * stage.pulse) * (0.62 if shield == "blue_shield" else 1.0))
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
	var px := int(150 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.88:
		px = int(px * 0.92)
	text.say(canvas, stage.song.title, mid - Vector2(0, 30 * u), px, Color(PAPER, card), Color(INK, card), int(px * 0.16))
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, 84 * u), int(60 * u), Color(GOLD, card), Color(INK, card), int(10 * u))

## Who hands over to this mic: rather the other side than a friend, if they sang within the last two bars.
func _giver(i: int, bar: float) -> int:
	var last: int = stage.handoff.giver(i, bar)
	var others := rects.keys().filter(func(j): return (j == LIZARDS) != (i == LIZARDS))
	if last in others:
		return last
	for j in others:
		if stage.lanes[j].lines.any(func(it): return it.from < bar and it.to > bar - 2):
			return j
	return last

## Around the words: out to the seam between the windows, along it, and in again.
func _path(from: Vector2, to: Vector2, t: float) -> Vector2:
	var seam: float = stage.size.x * (0.5 if rects.size() > 2 else 0.93)
	var way := Curve2D.new()
	for spot in [from, Vector2(seam, from.y), Vector2(seam, to.y), to]:
		way.add_point(spot)
	return way.sample_baked(t * way.get_baked_length())

## When the turn passes, something goes over the border in the two beats before it. The lizards send a toad,
## the Alliance rolls them a shield, and within the Alliance it is the sign for song.
func _crossing(canvas: Control) -> void:
	for i in rects:
		var lane = stage.lanes[i]
		if not lane.line or not lane.line.entry or lane.to_go > 0.5 or lane.to_go < -0.08:
			continue
		var from := _giver(i, lane.line.from)
		if not rects.has(from):
			continue
		var t := clampf(1 - lane.to_go / 0.5, 0, 1)
		var unit: float = minf(_base(i).x.x, _base(from).x.x) * (1 - clampf(-lane.to_go / 0.08, 0, 1))
		var spot := _path(target(from), target(i), t * t * (3 - 2 * t))
		var way := 1.0 if target(i).x >= target(from).x else -1.0
		var m := Transform2D(0, Vector2.ONE * unit, 0, spot)
		if from == LIZARDS:
			var high := absf(sin(TAU * t))
			Puppets.toad(canvas, m * Transform2D(0.25 * way * cos(TAU * t), Vector2.ONE * 0.75, 0, Vector2(0, 60)), way, 1 - high, 0.7 * high, Color.WHITE)
		else:
			var name: String = OWN[from] + "_shield" if i == LIZARDS else "scroll"
			var size := 0.9 if name in ["scroll", "blue_shield"] else 1.5
			Puppets.lay(canvas, m, name, Vector2(0, -120 * sin(PI * t)), Puppets.middle(name), Color.WHITE, 9 * t * way, Vector2.ONE * size)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
