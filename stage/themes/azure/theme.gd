extends "res://core/theme.gd"
## A palace garden at night. Far off a great bird circles. It comes when a singer is due, and fills the sky.
## Most of it is measured in window heights from the middle of a window's top; see garden.gd.

const Cut := preload("res://themes/azure/cut.gd")
const Wall := preload("res://themes/azure/wall.gd")
const Garden := preload("res://themes/azure/garden.gd")
const Bird := preload("res://themes/azure/bird.gd")
const Beast := preload("res://themes/azure/beast.gd")
const Water := preload("res://themes/azure/water.gd")
const Calm := preload("res://themes/azure/calm.gd")
const NIGHT := Color(0.03, 0.02, 0.10)
const GOLD := Color(0.98, 0.79, 0.30)
const IVORY := Color(0.99, 0.94, 0.82)
const POOL := 1.78       ## How far away the middle of the pool is.
const FULL := 40.0       ## Words that light the whole arch once.
const LEAP := 2.6        ## Beats from the crouch to the landing.
const PALE := [0.44, 0.06, 0.40, 0.52]   ## How much lighter than its mic a sung word is. Gold stays rich: the words to come are cream.

var text := Lyrics.new(face("Lalezar"))
var wall := Wall.new()
var calm := Calm.new()
var far := SubViewport.new()
var show_: ShaderMaterial
var panes: CanvasLayer
var over: Control
var signs: Control
var parts := {}      ## Lane -> what stands and flies in its window.
var blossoms: Array[Dictionary] = []
var passing := []    ## The turn on its way to somebody else, as the core last drew it.
var life := {}       ## Lane -> how its bird and its animals are doing.

func _ready() -> void:
	big_face = "Lalezar"
	own = 0.0        # Every garden already wears its mic's color.
	Cut.calm = calm.get_texture()
	add_child(calm)
	add_child(wall)
	far.transparent_bg = true
	far.disable_3d = true
	far.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(far)
	show_ = backdrop("shader_type canvas_item;" + Cut.RAMP + """
uniform sampler2D calm; uniform sampler2D far; uniform sampler2D near : filter_nearest; uniform vec4 lit[4]; uniform vec4 pool[4]; uniform vec2 view[4]; uniform vec3 water[4]; uniform float charge[4];
// At the edge of a tile or a stone, how much of the pixel belongs to what is next to it.
float unlike(vec3 c, vec3 own_, vec3 next) { return clamp(distance(c, own_) / distance(next, own_), 0., 1.); }
void fragment() {
	vec4 n = texture(near, UV), g = texture(far, UV);
	vec3 c = g.rgb;
	vec2 at = UV / own_px;
	for (int k = 0; k < own_count; k++) {
		vec4 r = own_rect[k];
		vec2 p = (at - r.xy - vec2(r.z * .5, 0.)) / r.w;
		if (p.y < 0. || p.y >= 1. || abs(p.x) >= r.z / r.w * .5) continue;
		vec2 s = p; float z = .34 / max(s.y - .66, .01);
		vec2 floor_ = vec2(s.x * z + view[k].x, z - 1.78);
		float wet = (1. - g.a) * 2., low = smoothstep(.728, .735, s.y);
		// Light falls out of the door, down the steps and over the water.
		float beam = low * exp(-pow(floor_.x / (.13 + .09 * (5. - z)), 2.)) * (.55 + .45 * smoothstep(0., 5., z)) * view[k].y;
		if (wet > .02 && low > 0.) {
			// The palace stands on its head in the water, and rings run out from the fountain.
			float d = length(floor_), still = min(1., (s.y - .725) * 7.), ring = 0.;
			for (int m = 0; m < 2; m++) {
				float age = pool[k].x + float(m);
				ring += exp(-pow((d - .05 - .19 * age) * 34., 2.)) * (1. - age * .42) * pool[k].y;
			}
			ring *= smoothstep(.40, .36, d);
			float swell = .0022 * still * sin(z * 21. + TIME * 1.6 + sin(floor_.x * 5. + TIME * .6));
			vec2 from = vec2(s.x + swell + ring * .006 * sign(s.x), 1.452 - s.y + swell * 2. + ring * .012);
			vec3 there = texture(far, (r.xy + vec2(r.z * .5, 0.) + from * r.w) * own_px).rgb;
			c = mix(c, mix(there, ramp(water[k], .50), .52), wet);
			c = mix(c, ramp(water[k], .95), clamp(ring, 0., 1.) * wet);
			beam *= mix(1., .55 + .75 * smoothstep(-.2, .9, sin(z * 58. + TIME * 2.6 + sin(floor_.x * 30. + TIME))), wet);
		}
		c = mix(c, vec3(1., .80, .42), clamp(beam * mix(.30, .62, wet), 0., .8));
		// Night falls behind the lines.
		float cloud = texture(calm, UV).r;
		c = mix(c * (1. - .10 * pool[k].z - .48 * cloud), ramp(own_tone[k], .10), .16 * cloud);
		float a = n.a * 255.;
		if (a > 198. && a < 252.) {
			// A star tile. They light up from the feet of the arch to its crown, and a wave runs up on every bar.
			float turn = (a - 200.) / 50.;
			// Gold the first time round, then white, then gold again.
			float round_ = floor(lit[k].x), on = smoothstep(turn - .01, turn + .02, lit[k].x - round_);
			bool white = mod(round_, 2.) > .5;
			vec3 gold = vec3(.98, .76, .26), pale = vec3(1., .97, .88);
			vec3 was = round_ < .5 ? n.rgb : white ? gold : pale;
			float wave = exp(-pow((turn - lit[k].y) * 7., 2.)) * lit[k].z;
			vec3 now = mix(was, white ? pale : gold, on);
			now = mix(now, mix(own_tone[k], pale, .45 + .55 * on), clamp(.6 * wave + .6 * lit[k].w * on, 0., 1.));
			n = vec4(mix(now, n.rgb, unlike(n.rgb, ramp(own_tone[k], .10), ramp(own_tone[k], .62))), 1.);
		} else if (a > 138. && a < 192.) {
			// A stone of the arch. A count lights them from both columns up, until they meet at the crown.
			float turn = (a - 140.) / 50.;
			float on = smoothstep(turn, turn + .04, charge[k] * 1.04);
			n = vec4(mix(vec3(1., .93, .66), n.rgb, max(1. - on, unlike(n.rgb, ramp(own_tone[k], .66), ramp(own_tone[k], .17)))), 1.);
		} else n.a = a > 254. ? 1. : min(1., a / 135.);
		c = mix(c, n.rgb, n.a);
	}
	COLOR = vec4(c, 1.);
}""")
	show_.set_shader_parameter("far", far.get_texture())
	show_.set_shader_parameter("near", wall.get_texture())
	show_.set_shader_parameter("calm", Cut.calm)
	show_.set_shader_parameter("water", Cut.plain(Cut.JEWELS.map(func(it): return it.water)))
	panes = CanvasLayer.new()
	panes.layer = 1
	add_child(panes)
	over = sheet(5, _over)
	over.material = Cut.look(Cut.FLAT)
	over.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	signs = sheet(6, _signs)
	words_on_top()
	for px in [40, 60, 80]:
		text.warm(px, int(px * 0.24))

## Two singers stand side by side: a bird needs height.
func plan(cast: Array[int], size: Vector2) -> Dictionary:
	return columns(cast, size) if cast.size() == 2 else super(cast, size)

func new_song() -> void:
	for i in 4:
		life[i] = {past = PackedFloat32Array(), spot = Vector2(0, 0.36), leap = -99.0, side = 1.0, mouths = []}
		for key in ["near", "speed", "wake", "lift", "late", "tilt", "swing", "roll", "charge", "splash", "got", "shown", "flash", "run", "gust", "roar", "act", "eye"]:
			life[i][key] = 0.0
		life[i].turn = -1.0
		life[i].past.resize(64)

func arranged() -> void:
	if life.is_empty():
		new_song()
	blossoms.clear()   # What flew in the old windows has no place in the new ones.
	wall.build(stage, rects)
	far.size = Vector2i(stage.size)
	calm.clear(stage.size)
	for it in parts.values():
		it.pane.queue_free()
		it.garden.queue_free()
	parts.clear()
	for i in rects:
		var tone: Color = stage.lanes[i].color
		var it := {garden = Garden.new(i, tone, rects[i]), pane = Control.new(), stand = Node2D.new(), front = Node2D.new(),
			water = Water.new(i), bird = Bird.new(i, tone), left = Beast.new(i, tone), right = Beast.new(i, tone), roar = Node2D.new(), flowers = Node2D.new(), bank = Node2D.new()}
		far.add_child(it.garden)
		it.pane.position = rects[i].position
		it.pane.size = rects[i].size
		it.pane.clip_contents = true
		it.pane.mouse_filter = Control.MOUSE_FILTER_IGNORE
		panes.add_child(it.pane)
		it.pane.add_child(it.stand)
		for part in ["water", "left", "right", "roar", "bird", "flowers", "bank"]:
			it.stand.add_child(it[part])
		it.pane.add_child(it.front)
		it.roar.draw.connect(_roar.bind(i))
		it.bank.draw.connect(_bank.bind(i))
		it.flowers.draw.connect(_grow.bind(i))
		it.flowers.material = Cut.look(Cut.FLAT)
		it.roar.material = Cut.look(Cut.PLAIN)
		it.front.draw.connect(_leaves.bind(i))
		for part in ["flowers", "front"]:
			it[part].texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		parts[i] = it

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960 * 1.25)

func _half(i: int) -> float:
	return rects[i].size.x / rects[i].size.y / 2

## A place in a window: across from its middle and down from its top, both in window heights.
func _place(i: int, x: float, y: float) -> Vector2:
	return rects[i].position + Vector2(rects[i].size.x / 2 + x * rects[i].size.y, y * rects[i].size.y)

func target(i: int) -> Vector2:
	return _place(i, -life[i].eye / POOL, 0.853)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _place(i, 0, 0.4)

func tick(delta: float) -> void:
	_drift(delta)
	calm.follow(text, stage.lanes, rects, delta)
	var lit := []
	var pool := []
	var view := []
	var charge := []
	for i in rects:
		var it: Dictionary = life[i]
		var lane = stage.lanes[i]
		_fly(i, delta)
		_stand(i, delta)
		it.past.insert(0, lane.voice.get("voice", 0.0) * lane.heat)
		it.past.resize(64)
		it.shown = lerpf(it.shown, it.got, 1.0 - exp(-delta * 6))
		it.flash *= exp(-delta * 2.5)
		it.splash *= exp(-delta * 1.8)
		# The eye wanders slowly, and a little after the bird.
		it.eye = lerpf(it.eye, 0.07 * sin(stage.beat * TAU / 32) + 0.05 * it.spot.x, 1.0 - exp(-delta * 1.5))
		var h: float = rects[i].size.y
		var part: Dictionary = parts[i]
		part.garden.view(it.eye, stage.beat * PI / 4)
		part.stand.transform = Transform2D(0, Vector2.ONE * h, 0, Vector2(rects[i].size.x / 2, 0))
		part.front.transform = Transform2D(0, Vector2.ONE * h, 0, Vector2(rects[i].size.x / 2, 0))
		part.front.queue_redraw()
		# The voice runs from the fountain outward.
		var tall := PackedFloat32Array()
		for k in 8:
			tall.append(clampf(it.past[k * 5] * 1.1 + it.splash * 0.8 + 0.10 * lane.heat * stage.pulse, 0, 1.15))
		part.water.position.x = -it.eye / POOL
		part.water.put("voice", tall)
		part.water.put("beat", stage.beat)
		part.water.put("dot_", 1.0 / h)
		# Each beat of the count lights a quarter of the stones. Then the light runs off the way it came.
		it.charge = (4 - lane.count + smoothstep(0.0, 0.35, lane.into)) / 4.0 if lane.count > 0 else maxf(0.0, it.charge - delta * 1.6)
		lit.append(Vector4(it.shown / FULL, fposmod(stage.bar, 1.0) * 1.5 - 0.2, 0.15 + 0.75 * lane.heat, it.flash))
		pool.append(Vector4(fposmod(stage.beat, 1.0), 0.25 + 0.65 * lane.heat, it.wake, 0))
		view.append(Vector2(it.eye, 0.75 + 0.25 * stage.pulse))
		charge.append(it.charge)
	while lit.size() < 4:
		for list in [lit, pool, view]:
			list.append(Vector4.ONE)
		charge.append(0.0)
	for pair in [["lit", lit], ["pool", pool], ["view", view], ["charge", charge]]:
		show_.set_shader_parameter(pair[0], pair[1])

## The bird: far away in a rest, a wingbeat nearer on every count, and round and round the words for the song.
func _fly(i: int, delta: float) -> void:
	var lane = stage.lanes[i]
	var it: Dictionary = life[i]
	var going: float = clampf(stage.rate * 100, 0, 1)
	it.wake = lerpf(it.wake, 0.0 if lane.state == Lane.REST else 1.0, 1.0 - exp(-delta * 4))
	var want: float = 1.0 if lane.state == Lane.SING else 0.16 + 0.17 * (4 - lane.count) if lane.count > 0 else 0.0
	it.speed += ((want - it.near) * 60 - it.speed * 10.5) * delta
	it.near += it.speed * delta
	var near := clampf(it.near, 0, 1.15)
	# One flap in two beats, lowest just after the beat, and one on every beat of the count. The tips come late.
	var phase: float = fposmod(stage.beat * (1.0 if lane.count > 0 else 0.5), 1.0) * TAU
	var flap := cos(phase - 0.5 + 0.6 * sin(phase)) * going
	var lift: float = 0.16 - (0.46 + 0.12 * it.gust) * flap
	var was: float = it.lift
	it.lift = lerpf(it.lift, lift, 1.0 - exp(-delta * 16))
	it.late = lerpf(it.late, clampf((was - it.lift) / maxf(delta, 0.001) * 0.11, -0.5, 0.5), 1.0 - exp(-delta * 12))
	it.gust *= exp(-delta * 1.2)
	# Rounds in the top of the arch, or one great round about the lines: low and near over the pool, then high
	# and far. It takes its time where the words leave room.
	var way := _way(i)
	var turn: float = stage.beat * TAU / 16
	var bow: float = turn - 0.75 * sin(turn)
	var room := Vector2(way * clampf(_half(i) - 0.36, 0.10, 0.85), 0.315)
	var there := Vector2(room.x * sin(bow), 0.77 - room.y * (1 - cos(bow)) - 0.03 * it.lift)
	var away := Vector2(0.24 * sin(turn), 0.125 + 0.01 * cos(turn * 2))
	var before: Vector2 = it.spot
	it.spot = before.lerp(away.lerp(there, near), 1.0 - exp(-delta * 7))
	it.roll = maxf(0.0, it.roll - delta * 0.85)
	var spin: float = smoothstep(0.0, 1.0, it.roll) * TAU
	# It looks where it flies, a little upward.
	var ahead := Vector2(room.x * cos(bow), -room.y * sin(bow)).normalized() + Vector2(0, -0.35)
	var was_tilt: float = it.tilt
	it.tilt = lerp_angle(it.tilt, lerpf(1.1 * cos(turn), atan2(ahead.x, -ahead.y), clampf(near, 0, 1)), 1.0 - exp(-delta * 6))
	var across: float = (it.spot - before).dot(Vector2.from_angle(it.tilt)) / maxf(delta, 0.001)
	it.swing = lerpf(it.swing, clampf(-across * 0.5 - angle_difference(was_tilt, it.tilt) / maxf(delta, 0.001) * 0.3, -0.7, 0.7), 1.0 - exp(-delta * 5))
	it.run += delta * 1.5
	var bird: Bird = parts[i].bird
	var face := lerpf(clampf(cos(turn) * 16, -1, 1), -way, clampf(near * 2, 0, 1))
	if absf(face) < 0.3:
		face = 0.3 * (1.0 if face >= 0 else -1.0)
	# It rolls toward the middle, drawn in a little, so that its tail stays in the picture.
	bird.position = it.spot.lerp(Vector2(0, 0.47), 0.18 * sin(spin / 2)) - Vector2(it.eye * 0.4, 0)
	bird.rotation = it.tilt - spin * way
	bird.scale = Vector2(face, 1) * lerpf(0.13, lerpf(0.36, 0.52, 0.5 + 0.5 * cos(bow)), pow(near, 1.4)) * (1.0 + 0.025 * stage.pulse * near) * (1.0 - 0.32 * sin(spin / 2))
	var side := signf(face)
	for pair in [["lift", it.lift], ["late", it.late], ["swing", it.swing * side], ["wave", 0.10 + 0.06 * lane.heat], ["nod", (0.10 - 0.30 * lane.voice.get("voice", 0.0)) * near],
			["spread", 0.10 + 0.14 * it.lift], ["glow", Vector2(it.run, it.flash)], ["haze", 0.18 * (1.0 - minf(1, near * 1.6))]]:
		bird.put(pair[0], pair[1])

## The animals keep the beat, and each has an act of its own: the lion roars, the leopard drums, the doe
## looks at whoever sings, and the ibex leap over the pool.
func _stand(i: int, delta: float) -> void:
	var lane = stage.lanes[i]
	var it: Dictionary = life[i]
	var going: float = clampf(stage.rate * 100, 0, 1)
	var keen: float = going * (0.4 + 0.6 * lane.heat)
	var hit: float = exp(-fposmod(stage.beat, 1.0) * 4.5) * keen
	var sway := sin(stage.beat * PI / 2) * keen
	var voice: float = lane.voice.get("voice", 0.0)
	it.act *= exp(-delta * 0.9)
	it.roar = move_toward(it.roar, 0.0, delta * 0.75)
	var leap: float = (stage.beat - it.leap) / LEAP
	if leap >= 1.0 and it.leap > -99.0:
		it.leap = -99.0   # They have changed places.
		it.side = -it.side
	it.turn = lerpf(it.turn, _look(i), 1.0 - exp(-delta * 9))
	it.mouths.clear()
	var half := _half(i)
	for s in [-1.0, 1.0]:
		var beast: Beast = parts[i].left if s < 0 else parts[i].right
		var kind: Dictionary = beast.kind
		# In a narrow window it is as wide as its half of the garden.
		var k := minf(kind.tall / kind.high, (half - 0.05) / kind.wide)
		var x: float = s * minf(half - 0.012 - kind.wide * k / 2, 0.60)
		var y := 0.972
		var lean := 0.0
		var face := -signf(s)
		var squash := 1.0 - 0.014 * hit
		match i:
			0:  # It rears up a little, throws its head back and opens its jaws.
				var roar: float = smoothstep(0.0, 0.25, it.roar) * (0.9 + 0.1 * sin(stage.beat * TAU * 4))
				lean = -0.13 * roar
				beast.pose(Vector4(-0.10 * hit + 0.04 * sway - 0.10 * voice - 0.30 * roar, 0.16 * sway - 0.25 * roar, 0, 0), Vector2(1, 0.5) * (0.10 * voice + 0.68 * roar))
				if roar > 0.02:
					it.mouths.append([beast, s, roar])
			1:  # One paw on each beat, and a roll of eight for a good line.
				var speed: float = 2.0 if it.act > 0.35 else 0.5
				var arms := []
				for p in 2:
					var u := fposmod(stage.beat * speed + p * 0.5, 1.0)
					arms.append((0.05 + (0.50 if speed < 1 else 0.28) * keen * sin(PI * pow(u, 0.75))) + 0.20 * p)
				beast.pose(Vector4(0.10 * hit - 0.05 * sway, 0.10 * sway, 0, 0), Vector2(arms[0], arms[1]), -1.0 if fposmod(stage.bar, 8.0) < 7.0 else 1.0)
			2:  # It springs on the spot for a good line.
				var hop: float = absf(sin(stage.beat * PI / 2)) * (0.016 * keen + 0.10 * it.act)
				y -= 0.012 + hop
				lean = 0.05 * sway - 0.12 * it.act * cos(stage.beat * PI)
				beast.pose(Vector4(-0.05 * hit - 0.10 * voice, 0.25 * sway, 0, 0), Vector2.ZERO, _paper(it.turn * -face))
			3:
				var bend := Vector4(-0.08 * hit + 0.05 * sway - 0.08 * voice, 0.2 * sway, 0, 0)
				y -= 0.008 + 0.018 * absf(sway)
				lean = 0.045 * sway
				x *= it.side
				face *= it.side
				if leap < 1.0:
					# A crouch, a long arc over the fountain, one higher than the other, and a turn to face the pool again.
					var late := 0.0 if s * it.side < 0 else 0.10
					var t := clampf((leap - 0.10 - late) / 0.68, 0, 1)
					var high := 0.25 if late == 0 else 0.12
					var crouch := smoothstep(0.0, 0.10 + late, leap) * (1.0 - smoothstep(0.0, 0.12, t))
					var land := smoothstep(0.90, 1.0, t) * (1.0 - smoothstep(0.86, 1.0, leap))
					x = lerpf(x, -x, t)
					y = 0.964 - high * 4 * t * (1 - t)
					lean = -0.62 * (1 - 2 * t) * smoothstep(0.0, 0.10, t) * smoothstep(1.0, 0.92, t) + 0.10 * crouch
					squash = 1.0 - 0.16 * crouch - 0.12 * land
					bend = Vector4(0.25 * (1 - 2 * t) * smoothstep(0, 0.1, t), -0.4, 0.35 * crouch - 0.30 * sin(PI * t), -0.40 * crouch + 0.22 * sin(PI * t))
					face *= _paper(cos(PI * smoothstep(0.88, 1.0, leap)))
				beast.pose(bend)
		x -= it.eye * 0.92
		var flip: float = face * kind.way
		beast.transform = Transform2D(lean * signf(face), Vector2(flip, squash) * k, 0, Vector2(x, y)) * Transform2D(0, Vector2(-kind.wide / 2.0, -kind.high))
	parts[i].roar.queue_redraw()

## A page that turns never quite shows its edge.
static func _paper(turn: float) -> float:
	return turn if absf(turn) > 0.18 else 0.18 * (1.0 if turn >= 0 else -1.0)

## Which way the doe looks, 1 is right: to the window of whoever sings, or to her own bird.
func _look(i: int) -> float:
	var own_sings: bool = stage.lanes[i].state == Lane.SING
	for k in rects:
		if k != i and not own_sings and stage.lanes[k].state == Lane.SING:
			var away: float = rects[k].get_center().x - rects[i].get_center().x
			if absf(away) > 1:
				return signf(away)
	return 1.0 if life[i].spot.x > life[i].eye else -1.0

## The roar, in crescents of gold that grow as they go.
func _roar(i: int) -> void:
	for it in life[i].mouths:
		var from: Vector2 = it[0].transform * (it[0].kind.lips + Vector2(6, -26))
		var aim := 0.0 if it[1] < 0 else PI
		var reach := minf(0.27, absf(from.x) * 0.8)
		for k in 4:
			var u := fposmod(stage.beat + k * 0.25, 1.0)
			var shape := PackedVector2Array()
			for n in 42:
				var side: float = (n if n < 21 else 41 - n) / 10.0 - 1.0
				var thick: float = (0.009 + 0.011 * u) * cos(side * PI / 2) * (1 if n < 21 else -1)
				shape.append(from + Vector2.from_angle(aim + side * 0.75) * (0.05 + reach * u + thick))
			parts[i].roar.draw_colored_polygon(shape, Color(IVORY.lerp(GOLD, u * 1.5), it[2] * minf(1.0, minf(u * 8, (1.0 - u) * 2.2))))

## The dark near bank that the animals stand on.
func _bank(i: int) -> void:
	var canvas: Node2D = parts[i].bank
	var wide := _half(i) * 2 + 0.2
	var edge := PackedVector2Array()
	for k in 129:
		var x := (k / 64.0 - 1.0) * wide
		edge.append(Vector2(x, 1.03 - 0.085 * smoothstep(0.20, 0.52, absf(x)) - 0.008 * sin(absf(x) * 9)))
	var tone: Color = stage.lanes[i].color
	var ink := Color(tone.r * tone.r * 0.22 + 0.01, tone.g * tone.g * 0.22 + 0.005, tone.b * tone.b * 0.22 + 0.02)
	canvas.draw_colored_polygon(edge + PackedVector2Array([Vector2(wide, 2.4), Vector2(-wide, 2.4)]), ink)
	canvas.draw_polyline(edge, Color(GOLD, 0.8), 0.0018, true)

func _grow(i: int) -> void:
	for s in [-1, 1]:
		for spot in [[0.43, 1.0, 1.0], [0.57, 0.985, 0.8], [1.22, 0.985, 0.9]]:
			Cut.lay(parts[i].flowers, "lily", Transform2D(0, Vector2(s, 1) * 0.135 / 258 * spot[2], 0, Vector2(s * spot[0], spot[1])), stage.lanes[i].color, Vector2(0.42, 0.98))

## Leaves in both corners, so near that they are soft and pass quickly.
func _leaves(i: int) -> void:
	var canvas: Node2D = parts[i].front
	var part := Cut.box("near")
	var root: Array = Cut.place("near").root
	var edge := _half(i)
	var large := minf(0.88, 0.40 + _half(i) * 0.54) / 1080
	for s in [-1.0, 1.0]:
		var lean: float = 0.05 * sin(stage.beat * PI / 4 + s)
		canvas.draw_set_transform_matrix(Transform2D(lean, Vector2(-s, 1) * large, 0, Vector2(s * (edge + 0.03) - life[i].eye * 1.5, 1.03)))
		canvas.draw_texture_rect_region(Cut.picture("garden-%d.webp" % i), Rect2(-Vector2(root[0], root[1]), part.size), part)

func _way(i: int) -> float:
	return 1.0 if rects[i].get_center().x <= stage.size.x / 2 + 1 else -1.0

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	var it: Dictionary = life[i]
	match mark.kind:
		0:  # The next tile, and a blossom from the word on its way there.
			var goal := Wall.tile(fposmod((it.got + 0.5) / FULL, 1.0), _half(i))
			for s in [-1, 1]:
				_blow(word_spot(i, mark.get("id", -1)), _place(i, goal.x * s, goal.y), 0.020 + 0.004 * mark.grade, lane)
			it.got += 1
			it.run = 0.0
			it.flash = maxf(it.flash, 0.25 * mark.grade)
		1:  # In tune: a glow runs through every feather.
			it.run = 0.0
			it.flash = 1.0
		2:  # A long note, held: the fountain leaps, and the lion joins in.
			it.flash = 0.8
			it.splash = 1.0
			it.roar = 2.2
		3:  # The whole tree in the air, and for a good line the bird rolls right over.
			it.flash = 1.0
			it.gust = 1.0
			it.run = 0.0
			if mark.grade >= 2:
				it.roll = 1.0
				it.act = 1.0
				it.roar = maxf(it.roar, 1.5)
				if it.leap < 0:
					it.leap = stage.beat
			for k in 6 + 6 * mark.grade:
				var from := _place(i, randf_range(-1, 1) * _half(i), randf_range(0.35, 0.8))
				_blow(from, from + Vector2(randf_range(-0.5, 0.5), randf_range(-0.5, 0.35)) * rects[i].size.y, randf_range(0.012, 0.024), lane, randf_range(1.2, 2.4))

func _blow(from: Vector2, to: Vector2, size: float, lane: Lane, takes := 0.8) -> void:
	if blossoms.size() < 90:
		blossoms.append({lane = lane.index, from = from, to = to, size = size * rects[lane.index].size.y, tone = [Cut.JEWELS[lane.index].petal.lerp(Cut.RUBY, 0.3), Cut.JEWELS[lane.index].dome, GOLD][randi() % 3], age = 0.0, takes = takes, turn = randf() * TAU})

func _drift(delta: float) -> void:
	for it in blossoms:
		it.age += delta / it.takes
	blossoms = blossoms.filter(func(it): return it.age < 1.0 and rects.has(it.lane))
	over.queue_redraw()
	signs.queue_redraw()

func _over(canvas: Control) -> void:
	for it in blossoms:
		var t: float = it.age * it.age * (3 - 2 * it.age)
		var bow: Vector2 = (it.to - it.from).orthogonal() * 0.18 * sin(PI * t)
		var size: float = it.size / 70 * minf(1.0, minf(it.age * 6, (1.0 - it.age) * 5))
		# It tumbles: now and then it shows its edge.
		var face := Vector2(size * (0.35 + 0.65 * absf(cos(it.turn + it.age * 5))), size)
		Cut.lay(canvas, "flower", Transform2D(it.turn + it.age * 4, face, 0, it.from.lerp(it.to, t) + bow), it.tone)
	for it in passing:
		var side: Vector2 = (it.b - it.a).orthogonal() * 0.16
		for k in 24:
			var u := clampf(it.t * 1.5 - k * 0.021, 0, 1)
			u = u * u * (3 - 2 * u)
			var size: float = stage.size.y * (0.026 - k * 0.0007) / 70 * minf(1.0, minf(u, 1.0 - u) * 7)
			var off: Vector2 = side * sin(PI * u) + Vector2.from_angle(k * 2.4) * stage.size.y * (0.012 + 0.0016 * k)
			# It turns pale halfway, and then takes the other color.
			var tone: Color = it.from.lerp(IVORY, u * 2) if u < 0.5 else IVORY.lerp(it.to, u * 2 - 1)
			Cut.lay(canvas, "flower", Transform2D(k + u * 6, Vector2.ONE * size, 0, it.a.lerp(it.b, u) + off), tone)
	passing.clear()
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## The turn goes to somebody else: a gust of blossoms.
func draw_handoff(_canvas: CanvasItem, a: Vector2, b: Vector2, t: float, _after: float, from: Color, to: Color) -> void:
	passing.append({a = a, b = b, t = t, from = from, to = to})

## The count, in a star on the water.
func _signs(canvas: Control) -> void:
	for i in rects:
		var lane = stage.lanes[i]
		if lane.count > 0 and stage.rate > 0:
			var slam := 1.0 + 0.7 * exp(-lane.into * 11)
			var h: float = rects[i].size.y
			var spot := target(i)
			for ring in [[0.092, IVORY], [0.086, GOLD], [0.080, NIGHT]]:
				canvas.draw_colored_polygon(_star(spot, h * ring[0] * slam, 0.0), ring[1])
			text.say(canvas, str(lane.count), spot, int(h * 0.12), GOLD, NIGHT, int(h * 0.01), Vector2.ONE * slam)
	var card := title_card()
	if card > 0:
		_title(canvas, card)

static func _star(at_: Vector2, r: float, turn: float) -> PackedVector2Array:
	var shape := PackedVector2Array()
	for k in 16:
		shape.append(at_ + Vector2.from_angle(turn + k * PI / 8) * r * (1.0 if k % 2 == 0 else 0.7654))
	return shape

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var r: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.WHITE, lit = lane.color.lerp(Color.WHITE, PALE[i]) if pair.is_empty() else pair[1], rim = NIGHT, edge = 0.24, pop = 0.03, lift = 0.12}
	var top := 0.225 if _half(i) < 0.6 else 0.165
	var box := Rect2(r.position + r.size * Vector2(0.09, top), r.size * Vector2(0.82, 0.64 - top))
	text.read(canvas, lane, stage, box, int(84 * _unit(i)), look, alpha)

func _title(canvas: Control, alpha: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	canvas.draw_rect(Rect2(0, mid.y - 190 * u, stage.size.x, 380 * u), Color(0, 0, 0, 0.78 * alpha))
	for s in [-1, 1]:
		canvas.draw_rect(Rect2(0, mid.y + s * 190 * u - 3 * u, stage.size.x, 6 * u), Color(GOLD, alpha))
		for k in 25:
			var spot := Vector2(stage.size.x * (k + 0.5) / 25, mid.y + s * 156 * u)
			canvas.draw_colored_polygon(_star(spot, 17 * u, 0.0), Color(GOLD if k % 2 else IVORY, alpha))
			canvas.draw_colored_polygon(_star(spot, 9 * u, PI / 8), Color(NIGHT, alpha))
	var px := int(170 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.86:
		px = int(px * 0.92)
	text.say(canvas, stage.song.title, mid - Vector2(0, 26 * u), px, Color(GOLD, alpha))
	text.say(canvas, stage.song.artist, mid + Vector2(0, 112 * u), int(60 * u), Color(IVORY, alpha))
