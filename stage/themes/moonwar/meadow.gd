extends Control
## One singer's piece of the country: the manor, its garden and the war behind the wall. It dozes until they are due.
## Places are counted in heights of the window, from the side where the house stands.

const Lane := preload("res://core/lane.gd")
const Unicorn := preload("res://themes/moonwar/unicorn.gd")
const Plants := preload("res://themes/moonwar/plants.gd")
const Figures := preload("res://themes/moonwar/figures.gd")
const House := preload("res://themes/moonwar/house.gd")
const War := preload("res://themes/moonwar/war.gd")
const Needle := preload("res://themes/moonwar/needle.gd")
const INK := Color(0.045, 0.02, 0.05)
const RIDGE := 0.60                 ## Where the far hills meet the sky. All the shooting is behind them, high above everybody in the garden.
const IRIS := Vector2(176, 198.6)   ## In the picture of the eye.
const SOW := Vector2(1700, 2208)    ## Between her feet, in the scan.
const RUN := 0.27                   ## Heights of the window that a child runs in a beat.
const FILE := 0.17                  ## And how far they run apart.
## The band: the middle of the feet in the scan and the size of one point.
const BAND := {bell = [Vector2(2095, 1886), 0.000285], wing = [Vector2(2245, 1858), 0.000262], rider = [Vector2(925, 1788), 0.000270], hat = [Vector2(1560, 1940), 0.000242]}
## Who waits where while nobody sings, from the house to the wall.
const HOMES := [["pig", 0.07, 0.905], ["bell", 0.655, 0.862], ["pig", 0.74, 0.905], ["wing", 0.985, 0.862], ["pig", 1.10, 0.905], ["rider", 1.08, 0.862], ["hat", 1.18, 0.862], ["pig", 1.40, 0.905]]
## Rows of turf: the top of the tips, the height of the picture, mist, light and how far they swing.
const TURF := [[0.792, 0.15, 0.28, 0.74, 0.5], [0.893, 0.25, 0.10, 0.70, 0.8], [0.955, 0.36, 0.0, 0.54, 1.0]]
const HOUSE := 1.20                 ## How wide the manor is.
const TREES := [Rect2(4, 158, 163, 278), Rect2(171, 158, 122, 217), Rect2(451, 158, 117, 197)]
const WALL := Rect2(4, 4, 1100, 150)
## In a quarter window two are enough: the one with the kite and a friend.
const FEW := [["pig", 0.07, 0.905], ["friend", 0.68, 0.872], ["hat", 1.08, 0.872], ["pig", 1.22, 0.905]]
const FRIENDS := ["bell", "wing", "rider", "bell"]
const KITE := Rect2(297, 158, 150, 200)

var stage: Node
var host: Node
var lane: Lane
var art: Dictionary
var flip := false                   ## The house stands on the right.
var high := 1.0
var wide := 1.0
var rng := RandomNumberGenerator.new()

var flash := 0.0
var boom := Vector2.ZERO            ## A light behind the ridge: where, and how strong.
var words := PackedVector4Array([Vector4.ZERO, Vector4.ZERO, Vector4.ZERO, Vector4.ZERO])  ## Up to four lines: how much of it shows, its middle, half its width and half its height.
var gust := 9.0
var push := 0.0
var heart := 0.0                    ## Where the wind comes from.
var lids := Vector2.ZERO
var gaze := Vector2.ZERO
var blink := 0.0
var sat := Vector2.ZERO             ## 0 when the sow stands, 1 when she sits.
var up := 0.0                       ## And how far her nose is out of the earth.
var kite := Vector2(1.0, 0.3)
var _drift := Vector2.ZERO
var quake := Vector2.ZERO           ## The ground jumps when a foot comes down.
var small := false                  ## A quarter of the screen: fewer and bigger children.
var _file := FILE
var _flyer := 0                     ## The child with the kite.
var _counted := 0
var _state := Lane.REST
var _started := 0.0
var _beat := 0.0
var _rested := 0.0
var _shots: Array[Dictionary] = []
var _open: Array[bool] = []
var _order: Array = []
var _next := 0
var _runners: Array[Dictionary] = []

var land := Node2D.new()            ## All of it, so that it can be turned round and shaken.
var prints: Array[ShaderMaterial] = []
var shaded: Array[Material] = []    ## Everything that grows dark behind the words.
var house: House
var war: War
var trees := Node2D.new()
var fire := Node2D.new()
var shade := Node2D.new()
var near := Node2D.new()
var eye := Node2D.new()
var string := Node2D.new()
var glow := Node2D.new()
var sow: Figures
var litter: Figures
var kids: Array[Figures] = []
var unicorn: Unicorn
var turf: ShaderMaterial
var flowers: MultiMeshInstance2D

func _init(host_: Node, lane_: Lane, rect: Rect2, flip_: bool) -> void:
	host = host_
	stage = host.stage
	art = host.art
	lane = lane_
	flip = flip_
	position = rect.position
	size = rect.size
	high = size.y
	wide = size.x / size.y
	heart = size.x / 2
	small = wide < 2.4 and high < host.stage.size.y * 0.6
	clip_contents = true
	texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	mouse_filter = MOUSE_FILTER_IGNORE
	rng.seed = 1908 + lane.index
	prints = [Needle.look(Needle.PRINT), Needle.look(Needle.WAR)]
	var add := CanvasItemMaterial.new()
	add.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	fire.material = add
	glow.material = add
	war = War.new(art, prints[1], wide, lane.index)
	war.scale = Vector2(high, high)
	house = House.new(art, prints[0], add)
	var big := HOUSE * high / 1584.0
	house.scale = Vector2(big, big)
	house.position = at(house_side(), 0.808) - Vector2(0, House.FOOT * big)
	house.dim = _bright
	trees.material = prints[0]
	string.material = prints[0]
	eye.material = Needle.look(Needle.PLAIN)
	near.material = eye.material
	turf = Needle.look(Needle.TURF)
	sow = Figures.new(art.figures.sow, art.sow, 1)
	litter = Figures.new(art.figures.piglet, art.sow, 2 if small else 4)
	unicorn = Unicorn.new(art.unicorn, art.leg)
	unicorn.scale = Vector2.ONE * 0.288 * high / 845.0
	unicorn.position = at(wide - 0.49, 0.985) - unicorn.scale * Vector2(0, Unicorn.FEET)
	for pair in [[trees, _trees], [fire, _fire], [shade, _shade], [near, _near], [eye, _eye], [string, _string], [glow, _glow]]:
		pair[0].draw.connect(pair[1])
	add_child(land)
	if flip:
		land.scale.x = -1
		land.position.x = size.x
	for it in [war, fire, trees, house, _turf(0), shade, string]:
		land.add_child(it)
	_people()
	shaded = [prints[0], prints[1], turf, eye.material, unicorn.look, sow.material, litter.material]
	for it in kids:
		shaded.append(it.material)
	for it in [litter, _turf(1), near, eye, sow, unicorn, _turf(2), _garden(), glow]:
		land.add_child(it)
	shaded.append(flowers.material)

## From heights of the window to points of the land.
func at(x: float, y: float) -> Vector2:
	return Vector2(x, y) * high

## The house keeps to its side, and in a wide row it comes in a little.
func house_side() -> float:
	return -0.02 if wide < 2.4 else 0.20

func _people() -> void:
	var pigs := 0
	var homes: Array = FEW if small else HOMES
	_file = 0.27 if small else FILE
	for it in homes:
		var name_: String = FRIENDS[lane.index] if it[0] == "friend" else it[0]
		var home: float = house_side() + 0.02 + (it[1] if wide < 2.4 else 1.72 * it[1] - 0.24)
		var one := {x = home, home = home, y = it[2], row = it[2], face = -1.0, going = 0.0, phase = 0.0, seed = rng.randf(), lag = 0.4 * (homes.size() - 1 - _runners.size())}
		if name_ == "pig":
			one.merge({it = litter, k = pigs, foot = SOW, big = [0.000105, 0.000118, 0.000098, 0.000112][pigs] * high, run = litter.loop("run"), wait = litter.loop("stand"), quick = 2.0})
			pigs += 1
		else:
			var child := Figures.new(art.figures[name_], art[name_], 1)
			land.add_child(child)
			kids.append(child)
			one.merge({it = child, k = 0, foot = BAND[name_][0], big = BAND[name_][1] * high * (1.5 if small else 1.0), run = child.loop("run"), wait = child.loop("stand"), quick = 1.0})
		if name_ == "hat":
			_flyer = _runners.size()
		_runners.append(one)

## One row of grass, as wide as the window.
func _turf(k: int) -> Node2D:
	var it := Node2D.new()
	var row: Array = TURF[k]
	it.material = turf
	it.texture_repeat = TEXTURE_REPEAT_ENABLED
	it.draw.connect(func():
		var from: Vector2 = art.turf.get_size()
		# The far row is drawn twice, so that its lower edge is hidden behind the next one.
		for down in ([0.0, 0.09] if k == 0 else [0.0]):
			it.draw_texture_rect_region(art.turf, Rect2(0, (row[0] - 0.15 * row[1] + down) * high, size.x, 0.88 * row[1] * high), Rect2(from.x * (0.31 * k + 0.17 * lane.index + 5 * down), 0.12 * from.y, wide / row[1] * from.y, 0.88 * from.y), Color(row[2], row[3], row[4])))
	return it

func _sow_at() -> float:
	return 0.36 if wide < 2.4 else 0.60

func _garden() -> MultiMeshInstance2D:
	var count := 4 if small else int(2 + 2.2 * wide)
	flowers = Plants.many(count, size)
	var spots: Array[Vector3] = []
	for k in count:
		spots.append(_apart(spots))
	spots.sort_custom(func(a, b): return a.y < b.y)
	for k in count:
		var root := at(spots[k].x, spots[k].y)
		var tall := high * lerpf(0.044, 0.064, pow(rng.randf(), 1.4))
		_open.append(false)
		_order.insert(rng.randi() % (k + 1), k)
		flowers.multimesh.set_instance_transform_2d(k, Transform2D(0, Vector2(tall, tall), 0, root))
		flowers.multimesh.set_instance_color(k, Color(root.x / size.x, (spots[k].y - spots[k].z) * high / tall / 10, 0))
		flowers.multimesh.set_instance_custom_data(k, Color(1e6, 1e6, rng.randf_range(0.01, 0.99), 1))
	return flowers

## A place for one more flower, as far from the others as chance allows: x, its foot and its head.
func _apart(spots: Array[Vector3]) -> Vector3:
	var best := Vector3.ZERO
	var most := -1.0
	for n in 90:
		var x := rng.randf_range(0.10, wide - 0.11)
		if absf(x - _sow_at()) < 0.27 or absf(x - _eye_at().x) < 0.09:
			continue
		# The heads stand lower in front of the unicorn and the eye, so that both stay in the clear.
		var low := absf(x - wide + 0.33) < 0.15 or absf(x - _eye_at().x) < 0.16
		var it := Vector3(x, rng.randf_range(0.99, 1.05), rng.randf_range(0.945, 0.975) if low else rng.randf_range(0.84, 0.95))
		var room := INF
		for other in spots:
			room = minf(room, Vector2(it.x - other.x, (it.z - other.z) * 1.2).length())
		if room > most:
			most = room
			best = it
	return best

func blow(strength: float, from := size.x / 2) -> void:
	gust = 0.0
	heart = from
	push = strength

## A bud opens. When all of them are open, one that is open already opens further.
func bloom(grade: int) -> void:
	var k: int = _order[_next % _order.size()]
	_next += 1
	var data := flowers.multimesh.get_instance_custom_data(k)
	flowers.multimesh.set_instance_custom_data(k, Color(stage.clock, 1e6, fposmod(data.b, 1.0) + (6.0 if _open[k] else 0.0), grade))
	_open[k] = true

func sleep() -> void:
	for k in _open.size():
		if _open[k]:
			var data := flowers.multimesh.get_instance_custom_data(k)
			flowers.multimesh.set_instance_custom_data(k, Color(data.r, stage.clock + rng.randf() * 1.6, data.b, data.a))
			_open[k] = false

func landed(mark: Dictionary) -> void:
	match mark.kind:
		0:
			bloom(mark.grade)
		1:
			bloom(2)
		2:
			bloom(3)
			house.puff(1.0)
			unicorn.toss = maxf(unicorn.toss, 0.35)
		3:
			for n in 1 + mark.grade:
				bloom(3)
				house.puff(1.0)
			house.alight = 0.5 + 0.18 * mark.grade
			unicorn.toss = 0.45 + 0.18 * mark.grade
			flash = maxf(flash, 0.3 + 0.1 * mark.grade)
			blow(0.7 + 0.2 * mark.grade)
			# One dome after the other, not all windows at once.
			if mark.grade > 1 and stage.beat - host.flown > 6 and war.fly():
				host.flown = stage.beat

func on_beat(beat: int) -> void:
	if lane.state == Lane.SING and house.voice > 0.15:
		house.puff(house.voice * 0.7)
	var foot := war.tread(beat)
	if foot < INF and stage.rate > 0:
		quake.y = 0.34 if foot > house_side() + HOUSE else 0.16
		blow(0.8, foot * high)
	var loud: float = clampf(maxf(stage.music[0], stage.music[1]) * 1.3, 0, 1)
	if loud < 0.08:
		return
	if beat % 2 == 0:
		# Light from far behind, so that whatever stands there is a black shape for a moment.
		var there := war.shape()
		boom = Vector2(rng.randf_range(0.05, 0.95) * wide if there == INF else there + rng.randf_range(-0.25, 0.25), 0.45 + 0.55 * loud)
	if beat % 4 == 0 and war.fire():
		boom.y = 1.3
	# Two sides fire at each other in turn, far off and without a sound.
	var right := beat % 4 < 2
	var from := rng.randf_range(0.02, 0.36) * wide
	for n in 3 + int(4 * loud):
		_shots.append({at = stage.clock + n * 0.075, x = wide - from if right else from, go = (-1 if right else 1) * rng.randf_range(0.55, 0.66), up = 0.13 + 0.016 * n + 0.08 * loud, near = n == 0})

func on_bar() -> void:
	if lane.state == Lane.SING:
		blow(0.35)
		if int(stage.beat / 4 + 0.1) % 2:
			unicorn.flick()
		if stage.beat - _started > 3 and rng.randf() < 0.45:
			blink = 1.0

func tick(delta: float) -> void:
	var beats: float = clampf(stage.beat - _beat, 0, 0.5)
	_beat = stage.beat
	_page(delta)
	_ground(delta)
	_turn(delta)
	_wake(delta)
	_run(beats, delta)
	_pigs(delta)
	house.tick(lane, delta, stage.clock)
	war.tick(stage.beat, delta)
	unicorn.pose(stage, lane, delta)
	gust += delta
	flash *= exp(-delta * 2.4)
	boom.y *= exp(-delta * 5.0)
	_shots = _shots.filter(func(it): return stage.clock - it.at < 1.3)
	_paint()
	for it in [trees, fire, shade, near, eye, string, glow]:
		it.queue_redraw()

func _ground(delta: float) -> void:
	quake = Unicorn.spring(quake, 0, 27, 0.30, delta)
	land.position.y = quake.x * high

## Gray daylight on everything that lives here. Asleep it takes on more of the singer's color.
func _paper() -> Color:
	var it := Color(0.97, 0.965, 0.945).lerp(lane.color.lightened(0.25), lerpf(0.66, 0.10, lane.heat)) * lerpf(0.78, 1.0, lane.heat)
	it.a = 1.0
	return it

func _paint() -> void:
	var light: float = lerpf(0.76, 1.0, lane.heat)
	var own := lane.color.lerp(Color.WHITE, 0.18)
	var paper := _paper()
	var ink := vec(INK.lerp(lane.color, 0.06))
	var mist := vec(Color(0.90, 0.90, 0.90).lerp(lane.color, 0.42) * lerpf(0.70, 0.88, lane.heat))
	for it in prints:
		for pair in [["paper", vec(paper)], ["ink", ink], ["mist", mist]]:
			it.set_shader_parameter(pair[0], pair[1])
	prints[1].set_shader_parameter("flash", clampf(boom.y, 0, 1.2))
	# While the window sleeps, the war is deeper in its colored haze.
	prints[1].set_shader_parameter("ink", vec(INK.lerp(lane.color, lerpf(0.30, 0.06, lane.heat))))
	prints[1].set_shader_parameter("paper", vec(paper.lerp(lane.color, 0.5 * (1 - lane.heat))))
	for it in shaded:
		shade_behind_words(it)
	for it in kids + [sow, litter]:
		it.material.set_shader_parameter("paper", vec(paper.lerp(Color(1, 0.98, 0.94), 0.35 * lane.heat)))
		it.material.set_shader_parameter("ink", ink)
		it.material.set_shader_parameter("mist", mist)
	unicorn.look.set_shader_parameter("paper", vec(paper.lerp(Color(1, 0.98, 0.94), 0.45 * lane.heat)))
	unicorn.look.set_shader_parameter("ink", ink)
	unicorn.look.set_shader_parameter("horn", vec(own.lerp(Color.WHITE, 0.45)))
	unicorn.look.set_shader_parameter("glow", clampf(lane.heat * (0.25 + 0.6 * lane.voice.get("voice", 0.0)) + 0.5 * unicorn.toss, 0, 1))
	turf.set_shader_parameter("paper", vec(paper.lerp(lane.color, lerpf(0.66, 0.52, lane.heat))))
	turf.set_shader_parameter("ink", ink)
	turf.set_shader_parameter("mist", mist)
	flowers.material.set_shader_parameter("paper", vec(paper.lerp(Color(1, 0.97, 0.91), 0.5)))
	flowers.material.set_shader_parameter("own", vec(own))
	flowers.material.set_shader_parameter("ink", ink)
	flowers.material.set_shader_parameter("beat", stage.pulse)
	flowers.material.set_shader_parameter("wide_", size.x)
	for it in [turf, flowers.material]:
		for pair in [["t", stage.clock], ["gust", gust], ["push", push], ["middle", size.x / 2], ["from", heart], ["tall", high], ["heat", lane.heat]]:
			it.set_shader_parameter(pair[0], pair[1])

func shade_behind_words(it: ShaderMaterial) -> void:
	it.set_shader_parameter("words", words)
	it.set_shader_parameter("frame", Vector4((position.x + size.x / 2) / high, position.y / high, stage.size.x / high, stage.size.y / high))
	it.set_shader_parameter("night", vec(lane.color.darkened(0.80)))

static func vec(c: Color) -> Vector3:
	return Vector3(c.r, c.g, c.b)

## Where the lines are now, so that the picture is calm close around them.
func _page(delta: float) -> void:
	var lines: Array[Rect2] = []
	for seen in host.text.spots.get(lane.index, {}).values():
		var box := Rect2((seen[1] - Vector2(seen[0].width / 2, 0) - position) / high, Vector2(seen[0].width, seen[0].height) / high)
		var same := -1
		for k in lines.size():
			if absf(lines[k].position.y - box.position.y) < 0.05:
				same = k
		if same < 0:
			lines.append(box)
		else:
			lines[same] = lines[same].merge(box)
	var soft := 1 - exp(-delta * 9)
	for k in words.size():
		var now := words[k]
		now.x = 0.0
		for box in lines:
			var mid := box.get_center().y
			# A line keeps its cloud. A new one takes a cloud that is free.
			if absf(mid - words[k].y) < 0.05 or words[k].x < 0.03:
				now = Vector4(1, mid, maxf(absf(box.position.x - wide / 2), absf(box.end.x - wide / 2)), box.size.y / 2)
				if words[k].x < 0.03:
					words[k] = Vector4(0, now.y, now.z, now.w)
				lines.erase(box)
				break
		words[k] = words[k].lerp(now, soft)

## 0 for a place behind the words, 1 for one well away from them. Both are places of a node on the land.
func _bright(from: Node2D, spot: Vector2) -> float:
	var seen: Vector2 = land.transform * (from.transform * spot if from != land else spot) / high
	var clear := 1.0
	for it in words:
		var off := Vector2(absf(seen.x - wide / 2) - it.z, absf(seen.y - it.y) - it.w).max(Vector2.ZERO)
		clear *= 1 - it.x * (1 - smoothstep(0.0, 0.10, off.length()))
	return clear

## What the moments of a turn set going.
func _turn(delta: float) -> void:
	if lane.count != _counted or lane.state != _state:
		if lane.count > 0:
			blow(0.45 + 0.1 * (4 - lane.count))
		elif lane.state == Lane.SING and _state != Lane.SING:
			flash = 1.0
			_started = stage.beat
			house.alight = maxf(house.alight, 0.45)
			for n in 3:
				house.puff(0.9)
			blow(1.25)
		_counted = lane.count
		_state = lane.state
	_rested = _rested + delta if lane.state == Lane.REST else 0.0
	if _rested > 1.2 and _rested - delta <= 1.2:
		sleep()

func _wake(delta: float) -> void:
	var open_: float = [0.0, 0.46, 0.0, 1.0][lane.state]
	if lane.state == Lane.COUNT:
		open_ = 0.46 + 0.13 * (5 - lane.count)
	lids = Unicorn.spring(lids, open_, 13.0, 0.6, delta)
	blink = maxf(0, blink - delta * 5.5)
	var mark: Vector2 = land.transform.affine_inverse() * (host.light(lane.index) - position) - _eye_at() * high
	var aim := clampf(mark.angle() + PI / 2, -1.25, 1.25) if lane.state == Lane.SING else 0.0
	gaze = Unicorn.spring(gaze, aim, 12.0, 0.8, delta)

## She roots while nobody sings, looks up when somebody is due, and sits down hard on the first word.
func _pigs(delta: float) -> void:
	var bars: float = stage.beat - _started
	var sits := lane.state == Lane.SING and fposmod(bars, 32) < 28.5
	sat = Unicorn.spring(sat, 1.0 if sits else 0.0, 17.0 if sits else 7.0, 0.55, delta)
	up = lerpf(up, 0.0 if lane.state == Lane.REST or (lane.state == Lane.SING and not sits) else 1.0, 1 - exp(-delta * 7))
	var root := sow.loop("root")
	var stand := sow.loop("stand")
	var big := 0.000300 * high * (1.0 + 0.02 * lane.cheer)
	var phases := Vector2(stage.beat / 2, stage.beat)
	if sat.x > 0.02 or sits:
		sow.pose(0, SOW, at(_sow_at(), 0.990), -big, stand if up > 0.5 else root, sow.loop("sit"), Vector2(stage.beat if up > 0.5 else stage.beat / 2, stage.beat), sat.x)
	else:
		sow.pose(0, SOW, at(_sow_at(), 0.990), -big, root, stand, phases, up)

## While somebody sings all of them race across the garden. At the edge they turn, and whoever was chased does the
## chasing. For the next singer they come home.
func _run(beats: float, delta: float) -> void:
	var since: float = stage.beat - _started
	var pass_ := ceilf((wide + _file * _runners.size()) / RUN / 4) * 4
	for i in _runners.size():
		var it := _runners[i]
		var goal: float = it.home
		if lane.state == Lane.SING:
			goal = wide + 0.12 + _file * i if int(since / pass_ + 0.5) % 2 == 0 else -0.12 - _file * (_runners.size() - 1 - i)
			if since < it.lag:
				goal = it.x
		var way: float = goal - it.x
		it.x += signf(way) * minf(absf(way), RUN * beats * (1.0 + 0.10 * sin(it.seed * 40 + stage.beat * 0.4)))
		var runs := absf(way) > 0.004
		it.going = lerpf(it.going, 1.0 if runs else 0.0, 1 - exp(-delta * 14))
		if runs:
			it.face = signf(way)
		it.y = lerpf(it.y, it.row if it.face > 0 else 1.767 - it.row, 1 - exp(-delta * 3))
		var wait: int = it.wait
		var phase: float = stage.clock * 0.35 + it.seed
		if it.it == litter:
			phase = stage.beat
		elif lane.state in [Lane.READY, Lane.COUNT]:
			wait = it.it.loop("hop")
			phase = stage.beat
		it.phase = stage.beat * it.quick + (it.seed if it.it == litter else 0.1)
		it.it.pose(it.k, it.foot, at(it.x, it.y), it.big * it.face * (1.0 + 1.6 * (it.y - 0.862)), wait, it.run, Vector2(phase, it.phase), it.going)
	_fly(delta)

## The tall boy holds the string.
func _hand() -> Vector2:
	var it := _runners[_flyer]
	var clip: int = it.run if it.going > 0.5 else 0
	var p: Vector2 = it.it.spot(clip, "arm1", it.phase if it.going > 0.5 else stage.clock * 0.35 + it.seed, Vector2(1892, 1320)) - it.foot
	return at(it.x, it.y) + Vector2(-p.x * it.face, p.y) * it.big

func _fly(delta: float) -> void:
	var it := _runners[_flyer]
	var goal := _hand() / high + Vector2(-it.face * (0.20 + 0.10 * it.going), -0.30 - 0.03 * sin(stage.beat * PI / 2) - 0.05 * lane.heat)
	_drift += ((goal - kite) * 16.0 - _drift * 5.0) * minf(delta, 0.05)
	kite += _drift * minf(delta, 0.05)

# ---- What is drawn by hand.

func _trees() -> void:
	# A little mist between the wall and the war.
	trees.draw_texture_rect(art.shine, Rect2(at(-1.0, 0.64), at(wide + 2.0, 0.16)), false, Color(1, 0, 0, 0.9))
	# The wall goes on behind the house, and the trees stand outside it.
	var s := 0.128 * high / WALL.size.y
	for spot in [[0.10, 2, 0.15], [0.60, 0, 0.21], [1.10, 2, 0.19], [1.58, 0, 0.25], [1.76, 2, 0.17]]:
		var from: Rect2 = TREES[spot[1]]
		var tall: float = spot[2] * high
		var foot := at(house_side() + HOUSE + spot[0] - 0.05, 0.735)
		trees.draw_texture_rect_region(art.yard, Rect2(foot - Vector2(from.size.x / from.size.y * tall / 2, tall), Vector2(from.size.x / from.size.y * tall, tall)), from, Color(0.34, 0.1, 0))
	var x := -0.1 * high
	while x < size.x:
		trees.draw_texture_rect_region(art.yard, Rect2(x, 0.712 * high, WALL.size.x * s, WALL.size.y * s), WALL, Color(0.12, 0.1 + 0.2 * house.alight, 0))
		x += WALL.size.x * s - 1

func _fire() -> void:
	var warm := Color(1.0, 0.80, 0.50).lerp(lane.color.lightened(0.3), 0.25)
	if war.muzzle != Vector2.INF and war.recoil.x > 0.05:
		var mouth := Vector2(war.muzzle.x, maxf(war.muzzle.y, 0.0)) * high
		_shine(fire, mouth, 0.30 * high * war.recoil.x * lerpf(0.4, 1.0, _bright(land, mouth)), Color(1.0, 0.82, 0.5, 0.9 * war.recoil.x))
	for it in _shots:
		var age: float = stage.clock - it.at
		if age < 0:
			continue
		var fade := clampf(1.0 - age / 1.25, 0, 1) * lerpf(0.35, 1.0, _bright(land, _arc(it, age)))
		var head := _arc(it, age)
		var tail := _arc(it, maxf(0, age - 0.045))
		if it.near and age < 0.25:
			_shine(fire, _arc(it, 0), 0.05 * high * (1 - age * 2), Color(warm, 0.8 * (1 - age * 4)))
		fire.draw_line(tail, head, Color(warm, 0.35 * fade), 0.009 * high, true)
		fire.draw_line(tail, head, Color(warm.lightened(0.5), fade), 0.0030 * high, true)

func _arc(it: Dictionary, age: float) -> Vector2:
	var u := age / 1.25
	return at(it.x + it.go * age, RIDGE - it.up * 4 * u * (1 - 0.72 * u) * 0.62)

func _shine(on: CanvasItem, spot: Vector2, r: float, color: Color) -> void:
	on.draw_texture_rect(art.shine, Rect2(spot - Vector2(r, r), Vector2(r, r) * 2), false, color)

## Everybody stands on the ground.
func _shade() -> void:
	var dark := Color(INK.lerp(lane.color, 0.06), 0.62)
	for it in _runners:
		var r: float = it.big * (420 if it.it != litter else 620)
		shade.draw_texture_rect(art.shine, Rect2(it.x * high - r, it.y * high - r * 0.20, r * 2, r * 0.42), false, dark)

func _near() -> void:
	var dark := Color(INK.lerp(lane.color, 0.06), 0.70)
	near.draw_texture_rect(art.shine, Rect2(at(_sow_at() - 0.27, 0.940), at(0.54, 0.10)), false, dark)
	near.draw_texture_rect(art.shine, Rect2(at(wide - 0.54, 0.935), at(0.54, 0.10)), false, dark)
	# A breath of mist, so that the flower stands out from the house.
	var r := 0.30 * high
	near.draw_texture_rect(art.shine, Rect2(_eye_at() * high - Vector2(r, r), Vector2(r, r) * 2), false, Color(Color(0.82, 0.82, 0.82).lerp(lane.color, 0.5) * lerpf(0.6, 0.8, lane.heat), 0.75))

func _string() -> void:
	var hand := _hand()
	var top := kite * high
	var seen := lerpf(0.35, 1.0, _bright(land, top))
	var line := PackedVector2Array()
	for k in 13:
		var u := k / 12.0
		line.append(hand.lerp(top, u) + Vector2(0, 0.05 * high * sin(PI * u)))
	string.draw_polyline(line, Color(0.0, 0, 0, 0.75 * seen), maxf(1.0, 0.0016 * high), true)
	var s := 0.125 * high / KITE.size.y
	var lean: float = -0.35 * _runners[_flyer].face + 0.14 * sin(stage.beat * PI / 2) + 0.25 * clampf(_drift.x, -1, 1)
	# A tail of paper bows.
	var was := top + Vector2(0, 0.055 * high).rotated(lean)
	for k in range(1, 7):
		var next := was + Vector2(-_runners[_flyer].face * 0.012 + 0.010 * sin(stage.clock * 5.0 - k * 0.9), 0.020) * high
		string.draw_line(was, next, Color(0, 0, 0, seen), maxf(1.0, 0.0016 * high), true)
		if k % 2 == 0:
			for side in [-1, 1]:
				string.draw_colored_polygon(PackedVector2Array([next, next + Vector2(side * 0.012, -0.006) * high, next + Vector2(side * 0.012, 0.006) * high]), Color(0.05, 0.4, 0, seen))
		was = next
	string.draw_set_transform(top, lean, Vector2(s, s))
	string.draw_texture_rect_region(art.yard, Rect2(-75, -75, 150, 200), KITE, Color(0.05, 0.3, 0, seen))
	string.draw_set_transform(Vector2.ZERO)

# ---- The flower that looks.

func _eye_at() -> Vector2:
	return Vector2(wide / 2 - 0.03 if wide < 2.4 else wide / 2 - 0.28, 0.812)

func _eye() -> void:
	var s := 0.31 * high / 462.0 * (1.0 + 0.02 * lane.cheer)
	var sway: float = 0.035 * sin(stage.clock * 0.8) + 0.05 * gaze.x
	var hop: float = 1.0 + 0.03 * stage.pulse * lane.heat
	var foot := _eye_at() * high + Vector2(0, (462 - IRIS.y) * s)
	var frame := Transform2D(sway, Vector2(s * (2 - hop), s * hop), 0, foot) * Transform2D(0, Vector2(-IRIS.x, -462))
	var paper := _paper()
	eye.draw_set_transform_matrix(frame)
	eye.draw_texture(art.eye, Vector2.ZERO, paper)
	# Asleep it looks at the ground, and it rolls up to the words as it wakes.
	var roll := PI * (1 - smoothstep(0.45, 0.95, lids.x))
	eye.draw_set_transform_matrix(frame * Transform2D(gaze.x * 0.8 + roll, IRIS))
	eye.draw_texture(art.ball, Vector2(-46, -46), paper.lerp(Color.WHITE, 0.4 * lane.heat))
	eye.draw_set_transform_matrix(frame * Transform2D(0, IRIS))
	var o: float = clampf(lids.x, 0, 1.1) * (1 - sin(PI * blink))
	_lid(lerpf(0.60, -1.05, o), -1, paper)
	_lid(lerpf(0.60, 1.05, o), 1, paper)
	eye.draw_set_transform_matrix(Transform2D.IDENTITY)

## A lid is the part of the ball above or below one curve.
func _lid(edge: float, side: int, paper: Color) -> void:
	var r := 46.0
	if edge * side > 0.94:
		return
	var shape := PackedVector2Array()
	var rim := PackedVector2Array()
	for k in 13:
		var a := PI * k / 12.0
		shape.append(Vector2(-cos(a), side * sin(a)) * r)
	for k in 13:
		var a := PI * k / 12.0
		rim.append(Vector2(cos(a), edge * sin(a)) * r)
	shape.append_array(rim.slice(1, 12))
	eye.draw_colored_polygon(shape, paper.darkened(0.42 if side < 0 else 0.55))
	eye.draw_polyline(rim, INK, 3.5)
	if side < 0:
		for k in range(1, 12):
			var p := rim[k]
			eye.draw_line(p, p + Vector2(p.x * 0.22, 9 + 3 * sin(k * 2.0)), INK, 1.8)

func _glow() -> void:
	var own := lane.color.lerp(Color.WHITE, 0.35)
	var tip := unicorn.tip()
	var much: float = clampf(lane.heat * (0.16 + 0.5 * house.voice) + 0.5 * unicorn.toss, 0, 1) * lerpf(0.12, 1.0, _bright(land, tip))
	_shine(glow, tip, (0.08 + 0.08 * much) * high, Color(own, much))
	_shine(glow, tip, 0.030 * high, Color(1, 1, 1, much))
	_shine(glow, _eye_at() * high, 0.15 * high, Color(own, 0.08 * lane.heat + 0.22 * flash))
	# Glow-worms, for the time when nobody sings.
	for k in 10:
		var a: float = stage.clock * (0.11 + 0.013 * k) + k * 2.4
		var lit: float = pow(maxf(0, sin(stage.clock * 0.9 + k * 1.9)), 3) * (1 - lane.heat)
		_shine(glow, Vector2(fposmod(k * 0.377 + 0.04 * sin(a * 2.0), 1.0) * wide, 0.86 + 0.09 * sin(a * 1.7 + k) * sin(a)) * high, 0.015 * high, Color(own.lightened(0.4), 0.85 * lit))
