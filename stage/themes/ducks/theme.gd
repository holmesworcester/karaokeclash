extends "res://core/theme.gd"
## Ducks. Each window has its own ground, a flock of hundreds and one big duck that sings.

const Fx := preload("res://core/fx.gd")
const Duck := preload("res://themes/ducks/duck.gd")
const Rig := preload("res://themes/ducks/rig.gd")
const Scenery := preload("res://themes/ducks/scenery.gd")
const Bird := preload("res://themes/ducks/bird.gd")
const EYE := 12.0
const PACE := [6.8, 6.8, 4.6, 6.8]       ## By ground: how fast a flock in a hurry is, in a second.
const ACROSS := [0.44, 0.48, 0.48, 0.46] ## How much of its window's width a singer covers in a second.
const LAP := 1.75                        ## In window widths: when one big bird has left, the next one is already there.
const RUN_UP := 1.25                     ## Seconds before a flight leaves the ground, and in the air.
const AIR := 1.25
enum { NOTHING, OWN, RIDE }   ## What goes on in a window: nothing special, the stunt of its ground, or a ride on the big one.
const FAR_AWAY := AABB(Vector3(-900, -900, -900), Vector3(1800, 1800, 1800))
enum { DRAKE, HEN, PEKIN, MANDARIN, LADY, CHICK, YELLOW, GAWKY, CAYUGA }   ## As in duck.gd.
const LEADS := [PEKIN, HEN, DRAKE, MANDARIN]
const MATES := [CAYUGA, DRAKE, HEN, LADY]
# By ground: where the singer stands and how large. Their heads stay below the words.
const SPOTS := [Vector3(3.0, 0, -0.3), Vector3(2.7, 0, -0.3), Vector3(1.9, 0, 0), Vector3(3.0, 0, -0.3)]
const SIZES := [1.8, 2.3, 1.35, 2.25]
const DUST := [Color(0.94, 0.74, 0.58), Color(1, 0.94, 0.78), Color(0.90, 1, 0.92), Color(0.95, 0.98, 1)]
# By ground, the four at their feet, from small to large.
const YOUNG := [[[YELLOW, 0.80], [YELLOW, 0.86], [YELLOW, 0.95], [YELLOW, 1.05]], [[CHICK, 0.85], [CHICK, 0.92], [GAWKY, 1.20], [GAWKY, 1.45]],
	[[CHICK, 0.82], [CHICK, 0.90], [CHICK, 0.98], [GAWKY, 1.35]], [[LADY, 1.02], [MANDARIN, 1.24], [LADY, 1.30], [MANDARIN, 1.05]]]
const WAYS := [-0.55, 0.30, -1.10, -0.20]   ## Which way each of the four looks.
# One kind rules each ground, with a few guests. How many in a hundred are drakes, hens, Pekins, mandarins, their hens, nearly grown and Cayugas.
const FLOCKS := [[2, 2, 89, 0, 0, 0, 7], [38, 56, 1, 0, 1, 4, 0], [50, 45, 2, 1, 1, 1, 0], [3, 3, 0, 52, 42, 0, 0]]
const GROWN_UPS := [DRAKE, HEN, PEKIN, MANDARIN, LADY, GAWKY, CAYUGA]
const HASTY := [0.14, 0.42, 0.42, 0.45]   ## By ground, how many overtake the others, run over the water or slide on their bellies.
const CREAM := Color(1, 0.97, 0.88)

var text := Lyrics.new(face("PaytoneOne"))
var back: ShaderMaterial
var world: Node3D
var panes := {}          ## Lane -> a sheet over its window that is cut off at the edges.
var drops := {}          ## Lane -> what splashes there.
var plate := _soft_plate()
var over: Control
var shaders := {}
var bodies := []         ## From far to near: a mesh and the picture with its shapes.
var fringes := []
var blade: ArrayMesh
var views := {}          ## Lane -> its window: ground, flock, birds and the materials they wear.
var sky := {}            ## The ones that are between two windows.
var flights: Array[Dictionary] = []
var herd := []           ## One long row of runners for each row of windows.
var herd_at := -99.0
var last_stunt := -99.0  ## In bars.
var tricks := {}         ## Lane -> how many stunts it has had, and the bar of the last one.

func _ready() -> void:
	handoffs = false
	big_face = "PaytoneOne"
	own = 0.15
	text.gap = 0.10
	back = backdrop(Scenery.BACK % Rig.LIGHT)
	back.set_shader_parameter("grain", Scenery.grain())
	var plates := Scenery.plates()
	for key in plates:
		back.set_shader_parameter(key, plates[key])
	world = flat_world(0, EYE)
	for fine in 4:
		bodies.append(Duck.body(fine))
		fringes.append(Duck.body(fine, true))
	blade = Scenery.blade()
	for pair in [["duck", Rig.duck()], ["fringe", Rig.fringe()], ["ghost", Rig.ghost()], ["trace", Rig.trace()], ["blade", Scenery.BLADES % Rig.VIEW]]:
		shaders[pair[0]] = Shader.new()
		shaders[pair[0]].code = pair[1]
	over = sheet(6, _over)
	words_on_top()

func new_song() -> void:
	tricks.clear()
	last_stunt = -99.0
	for i in views:
		_settle(i)

func arranged() -> void:
	for view in views.values():
		view.node.queue_free()
	views.clear()
	for it in panes.values():
		it.get_parent().get_parent().queue_free()
	panes.clear()
	for i in rects:
		drops[i] = Fx.new()
		panes[i] = _pane(i)
		_settle(i)
	_hatch_travellers()
	_hatch_herd()

## A sheet that shows only inside one window, though it is painted in the screen's own points.
func _pane(i: int) -> Control:
	var layer := CanvasLayer.new()
	layer.layer = 5
	add_child(layer)
	var frame := Control.new()
	frame.clip_contents = true
	frame.mouse_filter = Control.MOUSE_FILTER_IGNORE
	frame.position = rects[i].position
	frame.size = rects[i].size
	layer.add_child(frame)
	var it := Control.new()
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	it.position = -rects[i].position
	it.draw.connect(_paint_pane.bind(it, i))
	frame.add_child(it)
	return it

func _look(what: String, more := {}) -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = shaders[what]
	it.render_priority = {ghost = -2, trace = -1, fringe = 1}.get(what, 0)   # Soft feathers hide what is behind them only when they come last.
	if more.has("shape"):
		more = more.merged(Rig.measures())
		more.coat = Duck.coat()
	for key in more:
		it.set_shader_parameter(key, more[key])
	return it

func _many(parent: Node3D, mesh: Mesh, look: Material, count: int, colors := false) -> MultiMesh:
	var many := MultiMesh.new()
	many.transform_format = MultiMesh.TRANSFORM_3D
	many.use_custom_data = true
	many.use_colors = colors
	many.mesh = mesh
	many.instance_count = count
	_show(parent, many, look)
	return many

func _show(parent: Node3D, many: MultiMesh, look: Material) -> MultiMeshInstance3D:
	var it := MultiMeshInstance3D.new()
	it.multimesh = many
	it.material_override = look
	it.custom_aabb = FAR_AWAY
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(it)
	return it

## Build one window: its ground, who lives there and who sings. The red mic has the road, the gold one the reeds,
## the green one the pond and the blue one the ice.
func _settle(i: int) -> void:
	if views.has(i):
		views[i].node.queue_free()
	var node := Node3D.new()
	world.add_child(node)
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var place := i % 4
	var wide := rect.size.x / rect.size.y
	var wet: bool = place == Scenery.REEDS or place == Scenery.POND
	var pair: bool = lane.singers.size() > 1
	var cut: bool = place == Scenery.POND
	var spot: Vector3 = SPOTS[place]
	var feet: Vector4 = Scenery.eye(place)
	var road := Scenery.road(wide)
	var view := {node = node, place = place, looks = [], troops = [], birds = [], young = [], casts = [], mirrors = [], going = 0.0, napping = 1.0, joy = 99.0, eye = feet, wide = wide, bread = [],
		pace = 0.0, rush = 0.0, wet = wet, line = -1, done = 0, width = 2.0 * (feet.w - spot.z) * wide / Scenery.ZOOM, pair = pair, road_long = _measure(road), cloud = Rect2(), mist = 0.0, trick = NOTHING, due = false, trick_at = -99.0}
	var rock := Vector4(spot.x, 0.62, spot.z, 2.2)
	if place == Scenery.ROAD:
		rock = Vector4(Scenery.road_at(8.6) * Scenery.bend(wide), 0.8, -8.6, 1.9)
	var shared := {pane = _spread(rect), cut = _cut(rect), cam = feet, lens = _lens(), wide = wide, place = place, light = place,
		lead = Vector4(spot.x, 0, spot.z, 0), rock = rock, road = road, road_long = view.road_long}
	var dress := func(what: String, more := {}) -> ShaderMaterial:
		var it := _look(what, shared.merged(more))
		view.looks.append(it)
		return it
	var fine := 0 if rects.size() > 1 else 1
	var crowd := {singer = false, mirror = 0.0}
	var far: ShaderMaterial = dress.call("duck", crowd.merged({shape = bodies[fine][1]}))
	var near: ShaderMaterial = dress.call("duck", crowd.merged({shape = bodies[fine + 1][1]}))
	var loose: ShaderMaterial = dress.call("fringe", crowd.merged({shape = fringes[fine + 1][1]}))
	# The flock, in troops: one that is near gets a finer duck than one that is far.
	var troops := {}
	for slot in _slots(i, place, wide):
		var key := 99 if slot[1] == 50 else int(slot[0].b * 12) if place == Scenery.ROAD else int(slot[0].a > 0.16 and slot[1] >= 0)
		troops.get_or_add(key, []).append(slot)
	var card := PlaneMesh.new()
	card.size = Vector2.ONE
	var ground: ShaderMaterial = dress.call("trace", {singer = false})
	for key in troops:
		view.troops.append({key = key, near = [_troop(node, bodies[fine + 1][0], near, troops[key]), _troop(node, fringes[fine + 1][0], loose, troops[key])], far = _troop(node, bodies[fine][0], far, troops[key])})
		_troop(node, card, ground, troops[key])
	# The singers and the four at their feet.
	for n in 4 if pair else 2:   # Each of them twice, half a lap apart.
		var k := n % 2 if pair else 0
		var kind: int = LEADS[i] if k == 0 else MATES[i]
		view.birds.append(Bird.new(kind, spot if k == 0 else Vector3(-spot.x, 0, spot.z), -0.35 if k == 0 else 0.35 - PI, SIZES[place] * (0.86 if pair else 1.0)))
	for k in 4:
		var x: float = [-5.0, -3.8, -2.3, -0.5][k] if not pair else [-1.7, -0.8, 0.25, 1.5][k]
		var small := (0.94 if not pair else 0.72) * (0.62 if cut else 1.0)
		view.young.append(Bird.new(YOUNG[place][k][0], Vector3(x * (0.66 if cut else 1.0), 0, spot.z + [0.40, 0.0, 0.50, 0.15][k]), WAYS[k], YOUNG[place][k][1] * small))
	# They go in a line: the big ones, the four from the largest to the smallest, and after half a lap the next big ones.
	var half: int = view.birds.size() / 2
	var row: Array = view.birds.slice(0, half) + [view.young[3], view.young[2], view.young[1], view.young[0]]
	for n in range(1, row.size()):
		row[n].behind = row[n - 1].behind + 0.80 * (row[n - 1].size + row[n].size)
	for n in half:
		view.birds[half + n].behind = view.width * LAP / 2 + row[n].behind
		view.birds[half + n].ground.x = view.birds[0].home.x - view.birds[half + n].behind - 1.5 * view.birds[half + n].size
	view.row = row + view.birds.slice(half)
	# One more for the stunts, and on the road one big duck that sleeps in the middle of it, whatever happens.
	view.star = Bird.new([PEKIN, DRAKE, HEN, MANDARIN][place], Vector3.ZERO, 0, 0)
	view.guests = []
	for n in 20:   # Room for those who fly in or out.
		view.guests.append(Bird.new(DRAKE, Vector3.ZERO, 0, 0))
	view.others = [view.star] + view.guests
	if place == Scenery.ROAD:
		view.others.append(Bird.new(PEKIN, Vector3(rock.x, 0, rock.z), -0.35, 1.9))
	for bird in view.birds + view.young + view.others:
		bird.swim = 1.0 if wet else 0.0
		bird.nap = 1.0
	view.star.nap = 0.0
	var everyone: Array = view.birds + view.young + view.others
	for pair_ in [[3, view.birds], [2, view.young + view.others]]:
		for what in [["duck", bodies], ["fringe", fringes]]:
			var it: Array = what[1][pair_[0]]
			_cast(view, it[0], dress.call(what[0], {singer = true, mirror = 0.0, shape = it[1]}), pair_[1])
	_cast(view, card, dress.call("trace", {singer = true}), everyone)
	if place == Scenery.REEDS or place == Scenery.ICE:
		var glass := "duck" if wet else "ghost"
		view.mirrors.append(_cast(view, bodies[1][0], dress.call(glass, {singer = true, mirror = 1.0, shape = bodies[1][1]}), everyone))
		for troop in view.troops:
			if troop.key in [0, 99]:
				view.mirrors.append(_show(node, troop.far.multimesh, dress.call(glass, crowd.merged({mirror = 1.0, shape = bodies[fine][1]}, true))))
	_plant(i, node, place, wide, dress)
	views[i] = view
	_live(i, 0.0)

## Named ducks that all wear the same.
func _cast(view: Dictionary, mesh: Mesh, look: Material, birds: Array) -> MultiMeshInstance3D:
	view.casts.append([_many(view.node, mesh, look, birds.size(), true), birds])
	return view.node.get_child(-1)

func _cut(rect: Rect2) -> Vector4:
	return Vector4(rect.position.x / stage.size.x, rect.position.y / stage.size.y, rect.end.x / stage.size.x, rect.end.y / stage.size.y)

func _lens() -> Vector2:
	return Vector2(stage.size.x / stage.size.y, 1) * 5.4 / EYE

func _troop(parent: Node3D, mesh: Mesh, look: Material, slots: Array) -> MultiMeshInstance3D:
	var many := _many(parent, mesh, look, slots.size())
	for n in slots.size():
		many.set_instance_transform(n, Transform3D(Basis(), Vector3(slots[n][1], 0, 0)))
		many.set_instance_custom_data(n, slots[n][0])
	return parent.get_child(-1)

## Show each troop as finely as it is near. On the road that changes as they walk.
func _muster(view: Dictionary) -> void:
	for troop in view.troops:
		var near: bool = troop.key in [0, 99]
		if view.place == Scenery.ROAD and troop.key != 99:
			near = fposmod((troop.key + 0.5) / 12.0 + view.pace / view.road_long, 1.0) > 0.70
		for it in troop.near:
			it.visible = near and level < 2
		troop.far.visible = not near or level > 1

static func _measure(road: PackedVector2Array) -> float:
	var long := 0.0
	for n in range(1, road.size()):
		long += road[n].distance_to(road[n - 1])
	return long

## Who is in the flock: [kind, a number of its own, how far along, how far across] and the place in a family's line.
func _slots(i: int, place: int, wide: float) -> Array:
	var dice := RandomNumberGenerator.new()
	dice.seed = 11 + i * 7 + place
	var share: float = [1.0, 1.0, 0.72, 0.62, 0.5][rects.size()]
	var most: float = {Scenery.ROAD: 230, Scenery.REEDS: 96, Scenery.POND: 54, Scenery.ICE: 72}[place] * share * (Scenery.bend(wide) * 0.75 + 0.25 if place == Scenery.ROAD else maxf(1.0, wide / 1.78 * 0.8))
	var rows := 6
	var columns := int(most / rows)
	var slots := []
	for c in columns:
		for r in rows:
			var u := (c + 0.5 * (r % 2) + dice.randf_range(-0.22, 0.22)) / columns
			var v := (r + 0.5 + dice.randf_range(-0.4, 0.4)) / rows
			var pick := dice.randi() % 100
			var kind := 0
			for k in FLOCKS[i].size():
				pick -= FLOCKS[i][k]
				if pick < 0:
					kind = GROWN_UPS[k]
					break
			var own_ := dice.randf()
			var fast: bool = dice.randf() < HASTY[place] and kind in [DRAKE, PEKIN, MANDARIN, LADY, CAYUGA]
			slots.append([Color(kind, own_, u, v), 50 if fast else 0])
			if fast:
				continue
			if dice.randf() < (0.10 if place == Scenery.ROAD else 0.16) and place != Scenery.ICE and kind in [HEN, PEKIN]:
				var small: int = YELLOW if kind == PEKIN else [CHICK, CHICK, GAWKY][dice.randi() % 3]
				for n in range(1, dice.randi_range(4, 7)):
					slots.append([Color(small, own_, u, v), n])
	for n in 3:   # They pass right in front of the eye.
		slots.append([Color(LEADS[i] if n else MATES[i], dice.randf(), (n + 0.6 * dice.randf()) / 3.0, -1), 50])
	if place == Scenery.POND:
		for n in 6:
			slots.append([Color([DRAKE, HEN, CHICK, DRAKE, HEN, GAWKY][n], dice.randf(), (n + 0.5 * dice.randf()) / 6.0, dice.randf()), -1])
	if place == Scenery.ICE:
		for n in 10:   # They stand like ten pins.
			slots.append([Color(LADY if n % 2 else MANDARIN, dice.randf(), 0, 0), 100 + n])
	return slots

func _plant(i: int, node: Node3D, place: int, wide: float, dress: Callable) -> void:
	var count: int = {Scenery.ROAD: 540, Scenery.REEDS: 360, Scenery.POND: 90, Scenery.ICE: 72}[place]
	var many := _many(node, blade, dress.call("blade"), count)
	var dice := RandomNumberGenerator.new()
	dice.seed = 5 + i
	var tuft := Vector2.ZERO
	var side := 1
	for n in count:
		if n % 9 == 0:   # They grow in tufts, thick at the sides and open in the middle.
			side = -side
			tuft = Vector2(1.06 - 0.26 * pow(dice.randf(), 1.6), 1.2 - 24.0 * pow(dice.randf(), 1.4))
			if place == Scenery.POND:
				tuft.y = -3.0 - 20.0 * dice.randf()
		var z := tuft.y + dice.randf_range(-0.25, 0.25)
		var x: float = side * tuft.x * (Scenery.eye(place).w - z) * wide / Scenery.ZOOM + dice.randf_range(-0.3, 0.3)
		var tall := dice.randf_range(1.4, 4.4) * (0.5 if place != Scenery.REEDS else 1.0)
		if place == Scenery.ROAD:
			var slope := (Scenery.road_at(-z + 0.2) - Scenery.road_at(-z - 0.2)) / 0.4
			x = Scenery.road_at(-z) * Scenery.bend(wide) + side * (3.2 + 12.0 * (1.06 - tuft.x)) * sqrt(1.0 + slope * slope) + dice.randf_range(-0.25, 0.25)
			tall = dice.randf_range(0.25, 0.85)
		many.set_instance_transform(n, Transform3D.IDENTITY)
		many.set_instance_custom_data(n, Color(x, z, tall, dice.randf()))

func _hatch_travellers() -> void:
	if sky:
		sky.node.queue_free()
	flights.clear()
	var look := _look("duck", {singer = true, mirror = 0.0, shape = bodies[2][1], pane = Vector4(0, 0, 1, 1), cut = Vector4(0, 0, 1, 1), cam = Vector4(0, 0, 2.2, 10),
		lens = _lens(), wide = stage.size.x / stage.size.y, place = 4, light = 4})
	sky = {many = _many(world, bodies[2][0], look, 20, true), node = world.get_child(-1), look = look, birds = []}
	for n in 20:
		sky.birds.append(Bird.new(DRAKE, Vector3.ZERO, 0, 0))

## Runners for the whole width of the screen, one herd for each row of windows. They run to the right above and back below.
func _hatch_herd() -> void:
	for it in herd:
		it.node.queue_free()
	herd.clear()
	var rows := {}
	for i in rects:
		var y := int(rects[i].position.y)
		rows[y] = rows[y].merge(rects[i]) if rows.has(y) else rects[i]
	for i in rects:   # Every window with firm ground draws the part it sees, in its own light.
		if i % 4 in [Scenery.REEDS, Scenery.POND]:
			continue
		var row: Rect2 = rows[int(rects[i].position.y)]
		var way := -1 if row.position.y > 1 else 1
		var wide := row.size.x / row.size.y
		var look := _look("duck", {singer = false, mirror = 0.0, shape = bodies[1][1], cut = _cut(rects[i]), cam = Vector4(0, 0, 2.2, 10), lens = _lens(), wide = wide, place = 4, light = i % 4, lead = Vector4(way, -4.1, 1.35, 1.0)})
		var slots := []
		var dice := RandomNumberGenerator.new()
		dice.seed = 23 + int(row.position.y)
		var many := 44
		for n in many:
			slots.append([Color(PEKIN if dice.randf() < 0.88 else CAYUGA, dice.randf(), (n + dice.randf()) / many, (n * 0.38197) - floorf(n * 0.38197)), 0])
		herd.append({node = _troop(world, bodies[1][0], look, slots), look = look, row = row})

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.05, 0.035), rect.size * Vector2(0.90, 0.515))

func _spread(box: Rect2) -> Vector4:
	var mid: Vector2 = box.get_center() / stage.size * 2 - Vector2.ONE
	return Vector4(mid.x, -mid.y, box.size.x / stage.size.x, box.size.y / stage.size.y)

## Where something in a window's world is on the screen.
func _seen(i: int, p: Vector3) -> Vector2:
	var view: Dictionary = views[i]
	var q := p - Vector3(0, view.eye.x, view.eye.w)
	var s := sin(view.eye.y)
	var c := cos(view.eye.y)
	var w := maxf(0.05, -q.y * s - q.z * c)
	var n: Vector2 = Vector2(q.x / view.wide, q.y * c - q.z * s) * view.eye.z / w
	var box: Rect2 = rects[i]
	return box.get_center() + n * box.size * Vector2(0.5, -0.5)

func target(i: int) -> Vector2:
	var bird := _in_front(i)
	return _seen(i, bird.at + Vector3(0, 0.5 * bird.size, 0))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

## Which of two singers has this line.
func _who(i: int) -> int:
	var lane = stage.lanes[i]
	return mini(lane.line.role, 1) if views[i].pair and lane.line else 0

## Stunts begin on the first beat of a bar.
func on_beat(beat: int) -> void:
	if beat % 4 != 0:
		return
	var due := views.keys().filter(func(i): return views[i].due and stage.rate > 0 and stage.lanes[i].state != Lane.REST)
	due.sort_custom(func(a, b): return _tricks(a)[1] < _tricks(b)[1])
	for i in due:
		_dare(i)
	for view in views.values():
		view.due = false

func _tricks(i: int) -> Array:
	return tricks.get(i, [0, -99.0])

## Once in a while, after a very good line. The ground's own stunt first, but never two of those at a time,
## and the next time two ducklings get a ride.
func _dare(i: int) -> void:
	var view: Dictionary = views[i]
	var what: int = OWN if _tricks(i)[0] % 2 == 0 else RIDE
	if what == OWN:
		if absf(stage.bar - last_stunt) < 4.5:
			return
		last_stunt = stage.bar
	view.trick = what
	tricks[i] = [_tricks(i)[0] + 1, stage.bar]
	view.trick_at = stage.clock
	if view.trick == OWN and view.place == Scenery.ROAD:
		herd_at = stage.clock

func landed(lane: Lane, mark: Dictionary) -> void:
	if stage.rate <= 0:
		return
	var i := lane.index
	var view: Dictionary = views[i]
	var bird: Bird = _in_front(i)
	match mark.kind:
		0:
			bird.jump((0.9 if view.wet else 1.4) + 0.5 * mark.grade)
			view.young[mark.streak % 4].jump(3.2)
			_splash(i, bird.at + Vector3(0.1, 0.05, 0.42 * bird.size), 0.8 + 0.25 * mark.grade)
			if mark.grade > 1:
				_feed(i, Vector3(bird.at.x - bird.size * randf_range(1.0, 2.0), 0.1, bird.at.z + (-0.4 if view.place == Scenery.POND else 0.5)))
		1:
			bird.shake = 0.7
		2:
			bird.shake = 1.0
		3:
			# A whole line: the flock goes up, and it rains bread.
			view.due = mark.grade == 3 and absf(stage.bar - _tricks(i)[1]) > 6.5
			bird.glee = 1.2
			if view.trick != OWN or stage.clock - view.trick_at > 5:
				view.joy = 0.0
			for it in view.young:
				it.glee = 0.9
				it.jump(4.0)
			for k in 2 + mark.grade:
				_feed(i, Vector3(randf_range(-0.8, 0.8) * view.wide * 5.0, 0.1, bird.at.z - randf_range(-0.5, 9.0)), 0.09 * k)

func _feed(i: int, to: Vector3, wait := 0.0) -> void:
	if views[i].bread.size() < 9:
		views[i].bread.append({age = -wait, to = to, turn = randf() * TAU, who = randi() % 4})

## Drops on water, dust on a road, chips of ice.
func _splash(i: int, p: Vector3, much: float) -> void:
	var tone: Color = DUST[views[i].place]
	drops[i].add("spark", Vector2.ZERO, tone, 125 * much * _unit(i), 0.5, {n = 34 if views[i].wet else 7, wide = 1.1, spot = p})
	if views[i].wet:
		drops[i].add("ripple", Vector2.ZERO, tone, 150 * much * _unit(i), 0.8, {spot = p})

func tick(delta: float) -> void:
	var boxes := []
	var cuts := []
	var eyes := []
	var grounds := PackedInt32Array()
	for i in rects:
		_live(i, delta)
		boxes.append(Vector4(rects[i].position.x, rects[i].position.y, rects[i].size.x, rects[i].size.y))
		cuts.append(Vector4(rects[i].position.x, rects[i].position.y, rects[i].end.x, rects[i].end.y))
		eyes.append(views[i].eye)
		grounds.append(views[i].place)
		drops[i].step(delta)
		panes[i].queue_redraw()
	while boxes.size() < 4:
		for list in [boxes, cuts, eyes]:
			list.append(Vector4(0, 0, 1, 1))
		grounds.append(0)
	for pair in [["px", stage.size], ["t", stage.clock], ["fine", 2 if level < 2 else 1], ["box", boxes], ["cut", cuts], ["cam", eyes], ["ground", grounds], ["windows", rects.size()]]:
		back.set_shader_parameter(pair[0], pair[1])
	_fly(delta)
	_run()
	over.queue_redraw()

func ease_off(to: int) -> void:
	super(to)
	for view in views.values():
		for it in view.mirrors:
			it.visible = to < 2

## One window, one frame on: the flock's mood, the singers and the young.
func _live(i: int, delta: float) -> void:
	var view: Dictionary = views[i]
	var lane = stage.lanes[i]
	var awake: bool = lane.state != Lane.REST
	view.napping = lerpf(view.napping, 0.0 if awake else 1.0, 1.0 - exp(-delta * (3.0 if awake else 1.0)))
	view.joy += delta
	var since: float = clampf(stage.clock - view.trick_at, 0, 99)
	if since > 11:
		view.trick = NOTHING
	var wild: float = since if view.trick == OWN else 99.0
	var stop := 0.1 if view.place == Scenery.POND and wild < 2.4 else 1.0   # Nobody swims standing on its head.
	view.going = lerpf(view.going, _hurry(lane) * stop, 1.0 - exp(-delta * 3.5))
	var bolt: float = float(view.place == Scenery.ROAD) * clampf(minf(wild * 4, 3.4 - wild), 0, 1)
	var speed: float = PACE[view.place] * view.going * (1.0 + 0.5 * bolt)
	view.pace += delta * speed * _push(view.place)
	view.rush += delta * view.going
	_muster(view)
	_star(i, view.star, wild, delta)
	_march(i, delta)
	for n in view.birds.size():
		_sing(i, view.birds[n], n % (2 if view.pair else 1) == _who(i), delta)
	for n in 4:
		_toddle(i, view.young[n], n, delta)
	for pair in view.casts:
		for n in pair[1].size():
			pair[1][n].write(pair[0], n, stage.clock, _float(view, pair[1][n]))
	for crumb in view.bread:
		crumb.age += delta
		if crumb.age > 1.1 and not crumb.has("eaten"):
			crumb.eaten = true
			view.young[crumb.who].nod = -0.9
	view.bread = view.bread.filter(func(it): return it.age < 1.4)
	_gather(i, delta)
	if stage.witness and stage.witness.frame:   # A test wants to know how far they come.
		stage.witness.frame.get_or_add("birds", {})[i] = {state = lane.state, flock = speed / view.width,
			at = (view.birds + view.young).map(func(it): return snappedf(it.at.x / view.width, 0.0001))}
	for pair in [["pane", _spread(rects[i])], ["t", stage.clock], ["beat", stage.beat], ["travel", view.pace], ["speed", speed], ["rush", view.rush], ["steps", _steps()], ["cps", _strides()], ["going", view.going], ["napping", view.napping], ["joy", view.joy], ["frolic", wild]]:
		for look in view.looks:
			look.set_shader_parameter(pair[0], pair[1])

## How much of a hurry a flock is in. Awake it runs, and with the voice and a row of good words it runs faster.
func _hurry(lane: Lane) -> float:
	if stage.rate <= 0:
		return 0.0
	var well := 0.15 * minf(1.0, lane.voice.get("voice", 0.0) * 2.4) + 0.15 * minf(1.0, lane.streak / 8.0)
	return [0.0, 0.8, 0.9, 0.9 + well][lane.state]

## Quick little steps in time with the song: two strides to the beat, or as many as make a good run.
func _fold() -> float:
	var fold := 1.0
	while stage.rate > 0 and stage.rate * 4 * fold < 2.4:
		fold *= 2
	return fold

func _strides() -> float:
	return maxf(1.0, stage.rate * 4 * _fold())

func _steps() -> float:
	return stage.beat * _fold()

## The same waves as in the shader.
func _float(view: Dictionary, bird: Bird) -> float:
	var p := bird.at
	var t: float = stage.clock
	return 0.030 * sin(p.x * 1.1 + t * 1.3) + 0.022 * sin(p.x * 1.9 - p.z * 1.3 - t * 1.7) + 0.012 * sin(p.z * 3.1 + t * 2.3) if view.wet else 0.0

## The duck of the big stunts: on the ice it slips and slides into the others, on the lake it comes in on its heels.
func _star(i: int, bird: Bird, since: float, delta: float) -> void:
	var view: Dictionary = views[i]
	bird.size = 0.0
	if since > 10 or not view.place in [Scenery.REEDS, Scenery.ICE]:
		return
	bird.live(delta)
	bird.bill = 1.0 if fposmod(since, 0.5) < 0.3 and since < 3 else 0.0
	var clear: bool = bird.at.x < _in_front(i).at.x - 2.6   # No spray in front of the singer.
	if view.place == Scenery.ICE:
		bird.size = 1.8
		bird.at = Vector3(-4.6 * view.wide + 10.0 * (since - 0.55), 0, view.birds[0].home.z - 3.4)
		bird.turn = 0.5 * sin(since * 5.0)
		bird.belly = 1.0
		bird.flap = 0.85
		if int(since * 12) != int((since - delta) * 12) and clear:
			_splash(i, bird.at, 1.1)
		return
	var air := 1.0 - smoothstep(0.0, 1.0, since)
	var ski := maxf(0.0, since - 0.9)
	bird.size = 1.7
	bird.at = Vector3(-3.0 * view.wide - 5.5 * maxf(0.0, 0.9 - since) + 7.5 * (1.0 - exp(-ski * 1.2)) + 1.3 * maxf(0.0, ski - 2.0), 1.8 * air * air, view.birds[0].home.z - 1.8)
	bird.belly = -(1.0 - smoothstep(1.5, 2.2, ski))
	bird.flap = 1.0 - smoothstep(1.7, 2.4, ski)
	bird.go = 1.0
	if ski > 0 and ski < 1.9 and clear and int(since * 14) != int((since - delta) * 14):
		_splash(i, bird.at + Vector3(0.3, 0.05, 0.2), 1.5 - 0.6 * ski)

## The herd crosses the whole screen, window by window.
func _run() -> void:
	var since: float = stage.clock - herd_at
	for it in herd:
		it.node.visible = since > 0 and since < 7
		if it.node.visible:
			for pair in [["pane", _spread(it.row)], ["t", stage.clock], ["frolic", since], ["steps", _steps()], ["cps", _strides()]]:
				it.look.set_shader_parameter(pair[0], pair[1])

## One soft cloud for all the lines in a window. It follows them slowly.
func _gather(i: int, delta: float) -> void:
	var view: Dictionary = views[i]
	var all := Rect2()
	for known in text.spots.get(i, {}).values():
		if known[2] in stage.lanes[i].shown:
			var line := Rect2(known[1].x - known[0].width / 2, known[1].y, known[0].width, known[0].height)
			all = all.merge(line) if all.has_area() else line
	var k := 1.0 - exp(-delta * 7.0)
	if all.has_area():
		view.cloud = all if view.mist < 0.03 else Rect2(view.cloud.position.lerp(all.position, k), view.cloud.size.lerp(all.size, k))
	view.mist = lerpf(view.mist, reading(i) if all.has_area() else 0.0, k)

## How far a singer may raise its head: never into a line of words. Where there is little room it is smaller too.
func _room(i: int, bird: Bird, delta: float) -> float:
	var foot := _seen(i, bird.at)
	var unit := foot.y - _seen(i, bird.at + Vector3.UP).y
	var low := -INF
	for known in text.spots.get(i, {}).values():
		if known[2] in stage.lanes[i].shown and absf(foot.x - known[1].x) < known[0].width / 2 + 0.9 * unit * bird.size:
			low = maxf(low, known[1].y + known[0].height)
	var tall: float = Rig.crown(bird.kind, views[i].wet)
	bird.pull("size", clampf((foot.y - low) / unit / (tall - 0.12), 0.62 * bird.most, bird.most), delta, 5.0, 1.0)
	return clampf(((foot.y - low) / unit / bird.size - tall) / 0.34, -1.0, 1.0)

func _sing(i: int, bird: Bird, mine: bool, delta: float) -> void:
	var view: Dictionary = views[i]
	var lane = stage.lanes[i]
	var voice: float = lane.voice.get("voice", 0.0) if mine else 0.0
	var singing: bool = lane.state == Lane.SING and mine
	var high: float = clampf((lane.voice.get("pitch", -1.0) - 48.0) / 28.0, 0, 1) if lane.voice.get("pitch", -1.0) > 0 else 0.3
	var swing := sin(PI * stage.beat)
	bird.step = _steps()
	bird.live(delta)
	bird.pull("nap", float(lane.state == Lane.REST and absf(bird.pace) < 1.0), delta, 7.0, 0.9)
	var neck: float = (0.20 + 0.75 * high * minf(1.0, voice * 3.0) if singing else 0.5 if lane.state == Lane.COUNT else 0.0) + 0.16 * stage.pulse * lane.heat
	bird.pull("neck", minf(neck, _room(i, bird, delta)), delta, 16.0, 0.7)
	bird.pull("dunk", 1.0 if _tipped(i) and not singing and lane.state != Lane.COUNT else 0.0, delta, 9.0, 0.8)
	bird.pull("bill", clampf(voice * 2.4, 0, 1) if singing else minf(1.0, bird.quack * 6), delta, 34.0, 0.8)
	bird.pull("look", (-0.45 + 0.25 * swing if singing else 0.15) * bird.face, delta, 8.0, 0.7)
	bird.pull("nod", 0.10 * voice + 0.05 * swing * lane.heat, delta, 18.0, 0.6)
	bird.pull("flap", 1.0 if bird.glee > 0 and lane.state != Lane.REST else 0.0, delta, 13.0, 0.75)
	bird.pull("wag", 0.16 * cos(PI * stage.beat) * lane.heat, delta, 20.0, 0.6)
	bird.slip = lane.heat * (0.30 + 0.45 * exp(-fposmod(stage.beat, 2.0) * 1.6)) if view.place == Scenery.ICE else 0.0

## A push on each beat and a glide until the next one. On the road they hardly glide.
func _push(place: int) -> float:
	var into := fposmod(stage.beat, 1.0)
	return 1.0 + 0.12 * cos(TAU * into) if place == Scenery.ROAD else 0.5 + 2.04 * exp(-4.0 * into)

## Of the two that wear the same, the one that stands nearer to the middle.
func _in_front(i: int) -> Bird:
	var view: Dictionary = views[i]
	var one: Bird = view.birds[_who(i)]
	var other: Bird = view.birds[_who(i) + view.birds.size() / 2]
	return one if absf(one.at.x) < absf(other.at.x) else other

## They cross the window in a line, one behind the other, and come in again on the left: a big one, its young, and half a lap
## later the next big one. Who sleeps, sleeps at home. The four are at home for the count too, and each sets off on its own beat.
func _march(i: int, delta: float) -> void:
	var view: Dictionary = views[i]
	var lane = stage.lanes[i]
	var lap: float = view.width * LAP
	var playing := delta * float(stage.rate > 0)
	if lane.line and lane.line.id != view.line:   # One line is done.
		view.done += int(view.line >= 0)
		if view.done > 1:
			view.done = 0
			_send(i)
	view.line = lane.line.id if lane.line else -1
	# On the ice they walk for a bar, and for the next one they slide on their bellies, sometimes round and round.
	var bar := fposmod(stage.bar, 2.0) - 1.0
	var slides: bool = view.place == Scenery.ICE and bar > 0 and lane.state == Lane.SING
	var top: float = view.width * ACROSS[view.place] * (1.9 if slides else 1.0)
	var flow: float = top * view.going * _push(view.place) if lane.state != Lane.REST else 0.0
	for n in view.row.size():
		var bird: Bird = view.row[n]
		var little: bool = bird in view.young
		var second: bool = n >= view.birds.size() / 2 + 4
		var waits: bool = lane.state == Lane.REST and not second
		if little and lane.state in [Lane.READY, Lane.COUNT]:
			waits = lane.count > 4 - view.young.find(bird) or lane.count == 0 and lane.to_go < 1.0 + 1.6 * stage.rate
		var to: float = bird.home.x if waits else view.birds[0].ground.x - bird.behind
		if second and lane.state == Lane.REST:
			to -= 1.5 * bird.size   # Nobody sees this one until they set off.
		bird.run(to - bird.ground.x if n > 0 or waits else 0.0, 0.0 if waits else flow, top * 1.9, lap, _strides() * (2.0 if little else 1.0), playing)
		if view.place == Scenery.ICE:
			var since: float = bar - 0.03 * n   # One after the other.
			var slide := float(slides and since > 0 and bird.pace > 1.0)
			bird.pull("belly", slide, delta, 11.0, 0.9)
			bird.spin = slide * TAU * smoothstep(0.15, 0.85, since) * [1.0, 0.0, -1.0][(n + int(stage.bar / 2)) % 3]
		if not little:
			bird.ground.z = bird.home.z - (0.6 if view.place == Scenery.POND else 1.2) * smoothstep(0.0, 2.5, absf(bird.ground.x - bird.home.x))   # Round the little ones, not through them.
			bird.at = bird.ground
			if absf(bird.pace) > 1.0 and int(stage.beat) != int(stage.beat - delta * stage.rate * 4):
				_splash(i, bird.at + Vector3(-0.5 * bird.face * bird.size, 0.05, 0.3), 0.6)
	for look in view.looks:
		for k in 2:
			if view.place != Scenery.ROAD:
				look.set_shader_parameter(["rock", "rock_2"][k], Vector4(view.birds[-k].at.x, 0.62, view.birds[-k].at.z, 1.9))

## The whole pond stands on its head.
func _tipped(i: int) -> bool:
	return views[i].place == Scenery.POND and views[i].trick == OWN and stage.clock - views[i].trick_at < 2.0

## The two smallest climb onto the big one's back, sit there for two bars and hop off. How far up one is, up to 1.
func _ride(i: int, bird: Bird, n: int) -> float:
	var view: Dictionary = views[i]
	var since: float = (stage.clock - view.trick_at) - 0.25 * n if view.trick == RIDE and n < 2 else 99.0
	var on := smoothstep(0.0, 0.6, since) * smoothstep(5.2, 4.6, since)
	var big: Bird = view.birds[0]
	var high := (0.40 if view.wet else 0.88 if big.kind == PEKIN else 0.70) - 0.08 * n
	var seat := Vector3(-0.10 - 0.50 * n, high, 0.12).rotated(Vector3.UP, big.turn + big.spin) * big.size + big.at + Vector3(0, big.hop, 0)
	bird.at = bird.ground.lerp(seat, on) + Vector3(0, 1.1 * sin(PI * on), 0)
	bird.turn = lerpf(bird.turn, big.turn, on)
	bird.spin = lerpf(bird.spin, big.spin, on)
	return on

## The four at their feet sleep or feed with their tails up. On each beat of the count one of them pops up, and then the singer sings.
func _toddle(i: int, bird: Bird, n: int, delta: float) -> void:
	var view: Dictionary = views[i]
	var lane = stage.lanes[i]
	var due: bool = lane.state == Lane.COUNT and lane.count <= 4 - n
	var up: bool = lane.state == Lane.SING or due
	if due and bird.get_meta("turn_", -INF) != lane.line.from:
		bird.set_meta("turn_", lane.line.from)
		bird.jump(6.0 if not view.wet else 5.0)
		bird.quack = 0.25
		bird.glee = 0.45
		_splash(i, bird.at, 0.9)
	bird.step = _steps() * 2.0   # Short legs, two steps for one.
	bird.live(delta)
	var on := _ride(i, bird, n)
	var under: bool = view.wet and lane.state != Lane.REST and bird.at.y < 0.1 and absf(bird.pace) < 1.0 and (not up or _tipped(i))
	bird.pull("dunk", 1.0 if under else 0.0, delta, 9.0 if under else 18.0, 0.8)
	bird.pull("nap", 0.0 if up or absf(bird.pace) > 1.0 or view.wet and lane.state != Lane.REST else 1.0, delta, 26.0 if up else 9.0, 0.9)
	bird.pull("neck", 0.55 * stage.pulse * lane.heat + (0.5 if due else 0.0) + 0.45 * sin(floorf(stage.clock * 0.45 + n * 0.29) * 3.7 + n * 2.6) * float(up), delta, 18.0, 0.5)
	bird.pull("bill", minf(1.0, bird.quack * 8 + lane.cheer * 0.7 * stage.pulse), delta, 30.0, 0.8)
	bird.pull("look", 0.5 * sin(floorf(stage.clock * 0.7 + n * 0.37) * 5.1 + n * 2.0) * float(up), delta, 10.0, 0.7)
	bird.pull("nod", 0.0, delta, 11.0, 0.6)
	bird.pull("flap", 1.0 if bird.glee > 0 and lane.state != Lane.REST else 0.0, delta, 16.0, 0.8)
	bird.pull("wag", 0.30 * cos(PI * stage.beat + n) * lane.heat, delta, 20.0, 0.6)
	bird.slip = 0.5 * lane.heat if view.place == Scenery.ICE else 0.0
	# They lie down flat when somebody comes sliding along behind them.
	var flat: bool = view.place == Scenery.ICE and view.trick == OWN and stage.clock - view.trick_at < 4.0 and not due
	if view.place != Scenery.ICE or flat or on > 0:
		bird.pull("belly", 1.0 if flat else 0.8 * floorf(on), delta, 12.0, 0.8)

## When the song goes from one mic to another a few ducks fly over with it and come down as the next one starts.
func _fly(delta: float) -> void:
	for i in rects:
		var lane = stage.lanes[i]
		if stage.rate <= 0 or not lane.line or not lane.line.entry or lane.to_go / stage.rate > RUN_UP + AIR + 0.3 or lane.to_go / stage.rate < 0.3:
			continue
		var from: int = stage.handoff.giver(i, lane.line.from)
		if from >= 0 and rects.has(from) and not flights.any(func(it): return it.line == lane.line.id and it.to == i):
			_launch(from, i, lane.line.id)
	for bird in sky.birds:
		bird.size = 0.0
	for it in flights:
		_guide(it, delta)
	flights = flights.filter(func(it): return stage.clock - it.at < 6 and stage.clock >= it.at)
	for n in 20:
		sky.birds[n].write(sky.many, n, stage.clock)
	sky.look.set_shader_parameter("t", stage.clock)

## After every second line some of them visit another window that is awake. One window alone sends them round.
func _send(i: int) -> void:
	var others := rects.keys().filter(func(k): return k != i and stage.lanes[k].state != Lane.REST)
	if flights.size() < 2:   # Two seats stay free for the next handoffs.
		_launch(i, others.pick_random() if others else i, -1)

func _launch(from: int, to: int, line: int) -> void:
	var seats := [0, 5, 10, 15].filter(func(n): return not flights.any(func(it): return it.seat == n))
	if not seats:
		return
	var way: float = signf(rects[to].get_center().x - rects[from].get_center().x)
	var kinds: Array = [MANDARIN, LADY] if from % 4 == Scenery.ICE else [DRAKE, HEN]
	var out := way if way else [-1.0, 1.0].pick_random() as float
	flights.append({from = from, to = to, line = line, at = stage.clock, out = out, back = out if way or from == to else -out, seat = seats[0],
		kinds = range(5).map(func(n): return kinds[n % 2])})

## Pixels for one length at a point in a window.
func _large(i: int, p: Vector3) -> float:
	return (_seen(i, p + Vector3(0.5, 0, 0)) - _seen(i, p - Vector3(0.5, 0, 0))).x

## A run-up through one window, a turn in the air, and down on the heels in the other one, where they run or swim on.
func _guide(it: Dictionary, delta: float) -> void:
	var a: Dictionary = views[it.from]
	var b: Dictionary = views[it.to]
	var half_a: float = (a.eye.w - a.birds[0].home.z + 2.0) * a.wide / Scenery.ZOOM
	var half_b: float = (b.eye.w - b.birds[0].home.z + 2.0) * b.wide / Scenery.ZOOM
	for n in 5:
		var since: float = stage.clock - it.at - 0.13 * n - 0.05 * (n % 2)
		var deep := -2.3 - 0.45 * ((n * 2) % 5)
		var start := func(t: float) -> Vector3:
			var up := maxf(0.0, t - 0.75)
			return Vector3(it.out * (half_a * -1.15 + (0.35 * half_a + 4.0) * t + 2.2 * t * t), 3.6 * up * up, a.birds[0].home.z + deep)
		var finish := func(t: float) -> Vector3:
			var ski := maxf(0.0, t)
			return Vector3(it.back * (-0.55 * half_b + (9.0 * t if t < 0 else 2.0 * (1.0 - exp(-ski * 1.7)) + 0.8 * half_b * ski)), maxf(0.0, -2.4 * t), b.birds[0].home.z + deep)
		var guest_a: Bird = a.guests[it.seat + n]
		var guest_b: Bird = b.guests[it.seat + n]
		var big_a: float = a.birds[0].most * (0.80 - 0.05 * (n % 3))
		var big_b: float = b.birds[0].most * (0.80 - 0.05 * (n % 3))
		if since < RUN_UP and since > 0:
			_guest(guest_a, it, n, start.call(since), it.out, a, big_a)
			guest_a.flap = smoothstep(0.1, 0.5, since)
			guest_a.go = guest_a.gait((start.call(since).x - start.call(since - 0.02).x) / 0.02, _strides())
			guest_a.belly = smoothstep(0.85, 1.1, since)
			guest_a.tilt = 0.45 * smoothstep(0.7, 1.1, since)
			if since < 0.9 and int(since / 0.2) != int((since - delta) / 0.2):
				_splash(it.from, guest_a.at, 0.45)
			continue
		if since > 0 and it.from != it.to:
			guest_a.size = 0.0
		if since < 0:
			continue
		since -= RUN_UP
		if since < AIR:
			_soar(it, n, since / AIR, start, finish, big_a, big_b)
			continue
		since -= AIR
		_guest(guest_b, it, n, finish.call(since), it.back, b, big_b)
		if absf(guest_b.at.x) > half_b * 1.35:
			guest_b.size = 0.0
			continue
		guest_b.flap = 1.0 - smoothstep(0.35, 0.8, since)
		guest_b.belly = -(1.0 - smoothstep(0.35, 0.75, since)) if b.wet or since < 0.5 else 0.0
		guest_b.go = guest_b.gait((finish.call(since).x - finish.call(since - 0.02).x) / 0.02, _strides())
		if since < 0.6 and int(since / 0.15) != int((since - delta) / 0.15):
			_splash(it.to, guest_b.at + Vector3(0.4 * it.back, 0, 0.2), 1.0 - since)

func _guest(bird: Bird, it: Dictionary, n: int, at: Vector3, way: float, view: Dictionary, size: float) -> void:
	bird.kind = it.kinds[n]
	bird.at = at
	bird.size = size
	bird.turn = -0.15 if way > 0 else -PI + 0.15
	bird.swim = float(view.wet)
	bird.nap = 0.0
	bird.tilt = 0.0
	bird.beat = stage.clock * 7.5 + n * 0.21
	bird.step = _steps()

## In the air, on the screen: from where they left the one window to where they come down in the other, as smooth as a thrown rope.
func _soar(it: Dictionary, n: int, u: float, start: Callable, finish: Callable, big_a: float, big_b: float) -> void:
	var from: Vector2 = _seen(it.from, start.call(RUN_UP))
	var to: Vector2 = _seen(it.to, finish.call(0.0))
	var off: Vector2 = (from - _seen(it.from, start.call(RUN_UP - 0.02))) / 0.02 * AIR
	var on: Vector2 = (to - _seen(it.to, finish.call(-0.02))) / 0.02 * AIR
	var path := func(t: float) -> Vector2:
		if it.from == it.to:   # Out at one side and in again at the other.
			return from + off * t * 1.6 - Vector2(0, 0.25 * stage.size.y * t * t) if t < 0.5 else to - on * (1 - t) * 1.6
		return from.bezier_interpolate(from + off / 3, to - on / 3, to, t) - Vector2(0, 0.10 * stage.size.y * sin(PI * t) * sin(PI * t))
	var p: Vector2 = path.call(u)
	var way: Vector2 = path.call(u + 0.02) - path.call(u - 0.02)
	var big := lerpf(_large(it.from, start.call(RUN_UP)) * big_a, _large(it.to, finish.call(0.0)) * big_b, smoothstep(0, 1, u)) * (1.0 + 0.35 * sin(PI * u))   # It comes nearer on the way.
	var unit: float = 2.2 / 5.0 * stage.size.y / 2   # Near the eye, in front of everything.
	var bird: Bird = sky.birds[it.seat + n]
	bird.kind = it.kinds[n]
	bird.at = Vector3((p.x - stage.size.x / 2) / unit, (stage.size.y / 2 - p.y) / unit, 5)
	bird.size = big / unit
	bird.turn = -PI * (0.5 - 0.5 * clampf(way.x / (way.length() * 0.6 + 0.01), -1, 1))
	bird.tilt = clampf(atan2(-way.y, absf(way.x) + 0.01) + 0.12, -0.5, 0.75)
	bird.belly = 1.0 - 2.0 * smoothstep(0.80, 1.0, u)   # Legs tucked in, and out before they touch.
	bird.flap = 1.0
	bird.go = 0.0
	bird.beat = stage.clock * 7.5 + n * 0.21
	if n == 0:
		sky.look.set_shader_parameter("light", (it.from if u < 0.5 else it.to) % 4)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var pale := clampf(0.66 - 0.66 * lane.color.get_luminance(), 0.05, 0.36)   # Paler than the window, but gold stays gold beside white.
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color.lerp(Color.WHITE, pale) if pair.is_empty() else pair[1].lerp(Color.WHITE, 0.2)
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.3), lit = tone, rim = _ink(i), edge = 0.30, pop = 0.045, lift = 0.05}
	text.read(canvas, lane, stage, _box(i), int(94 * _unit(i)), look, alpha)

## Nearly black, with a little of the mic in it.
func _ink(i: int) -> Color:
	return stage.lanes[i].color.darkened(0.88).lerp(Color(0.04, 0.02, 0.04), 0.3)

## A dark cloud to lie behind a line of words. Several run into one.
func _soft_plate() -> StyleBoxTexture:
	var it := Image.create_empty(64, 64, false, Image.FORMAT_RGBA8)
	for y in 64:
		for x in 64:
			var off := Vector2(maxf(0, absf(x - 31.5) - 1), maxf(0, absf(y - 31.5) - 1)).length() / 30.0
			it.set_pixel(x, y, Color(1, 1, 1, exp(-4.0 * off * off) * smoothstep(1.0, 0.7, off)))
	var box := StyleBoxTexture.new()
	box.texture = ImageTexture.create_from_image(it)
	box.set_texture_margin_all(30)
	return box

func _paint_pane(canvas: Control, i: int) -> void:
	_shades(canvas, i)
	_crumbs(canvas, i)
	_splashes(canvas, i)
	_numbers(canvas, i)

## The flock passes behind the words, and there it is darker.
func _shades(canvas: Control, i: int) -> void:
	var view: Dictionary = views[i]
	if view.mist < 0.01:
		return
	var px := 94 * _unit(i)
	var box: Rect2 = view.cloud.grow_individual(px * 1.9, px * 1.5, px * 1.9, px * 1.5)
	var k := minf(px * 2.5 / 30.0, box.size.y / 62.0)
	plate.modulate_color = Color(stage.lanes[i].color.darkened(0.84), 0.66 * view.mist)
	canvas.draw_set_transform(box.position, 0, Vector2(k, k))
	canvas.draw_style_box(plate, Rect2(Vector2.ZERO, box.size / k))
	canvas.draw_set_transform(Vector2.ZERO)

func _over(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var unit: float = stage.size.y / 1080
	var mid: Vector2 = stage.size * Vector2(0.5, 0.34)
	canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0.03, 0.02, 0.03, 0.35 * card))
	var px := int(150 * unit)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.88:
		px = int(px * 0.92)
	text.say(canvas, stage.song.title, mid, px, Color(CREAM, card), Color(0.08, 0.04, 0.03, card), int(px * 0.2))
	text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.85), int(56 * unit), Color(CREAM, 0.9 * card), Color(0.08, 0.04, 0.03, card), int(12 * unit))

## The beats left, on the chest of the duckling that has just popped up.
func _numbers(canvas: Control, i: int) -> void:
	var lane = stage.lanes[i]
	if lane.count < 1 or stage.rate <= 0:
		return
	var bird: Bird = views[i].young[4 - lane.count]
	var spot := _seen(i, bird.at + Vector3(0.1, bird.hop + 0.62 * bird.size, 0))
	var low: float = _box(i).end.y
	var room: float = rects[i].end.y - low
	var px := int(clampf(room * 0.9, 56 * _unit(i), 104 * _unit(i)))
	spot.y = maxf(spot.y, low + px * 0.52)   # Never on the words, and never half in the next window.
	spot.x = clampf(spot.x, rects[i].position.x + px, rects[i].end.x - px)
	var solid := 1.0 - pow(lane.into, 6)
	text.say(canvas, str(lane.count), spot, px, Color(CREAM, solid), Color(_ink(i), solid), int(px * 0.30), Vector2.ONE * (1.0 + 0.8 * exp(-lane.into * 13)))

## Drops that fly up and fall back, dust, and rings that lie flat on the water.
func _splashes(canvas: Control, i: int) -> void:
	var view: Dictionary = views[i]
	var words: float = view.cloud.end.y if view.mist > 0.1 else -INF   # No drop among the words.
	for it in drops[i].items:
		var t: float = it.age / it.life
		var from := _seen(i, it.spot)
		if it.kind == "ripple":
			_ring(canvas, from, it.size * (0.25 + 0.95 * (1.0 - pow(1.0 - t, 2))), Vector2(view.eye.x, view.eye.w - it.spot.z).normalized().x, 1.0 - t)
			continue
		if view.wet:
			var mist: Vector2 = Vector2(1.0, 0.55) * it.size * (0.4 + 0.7 * t)   # The finest drops hang in the air.
			var hangs := Rect2(from - Vector2(mist.x, mist.y * 1.5), mist * 2)
			if hangs.position.y > words:
				canvas.draw_texture_rect(plate.texture, hangs, false, Color(it.color, 0.20 * (1.0 - t)))
			var ends := [PackedVector2Array(), PackedVector2Array()]
			for k in it.ways.size():
				var way: Vector2 = it.ways[k] * it.size
				var path := func(u: float) -> Vector2: return from + Vector2(way.x * (0.4 + 0.9 * u), way.y * 3.4 * u * (1.0 - 0.9 * u) * (0.5 + 0.17 * (k % 6)))
				var spot: Vector2 = path.call(t)
				if spot.y > words:
					ends[k % 2].append_array([path.call(maxf(0.0, t - 0.03 - 0.012 * (k % 3))), spot])
			for n in 2:
				if ends[n]:
					canvas.draw_multiline(ends[n], Color(it.color, (0.50 - 0.15 * n) * (1.0 - t)), _unit(i) * (0.9 + 0.7 * n), true)
			continue
		for k in it.ways.size():
			var way: Vector2 = it.ways[k] * it.size
			var puff: Vector2 = Vector2.ONE * it.size * (0.05 * (1 + k % 4) + 0.26 * t)
			canvas.draw_texture_rect(plate.texture, Rect2(from + Vector2(way.x * (0.3 + 0.9 * t), way.y * 0.35 * sqrt(t)) - puff, puff * 2), false, Color(it.color, 0.22 * (1.0 - t)))

## Three low waves, one inside the other. Each has a bright side and a dark one.
func _ring(canvas: Control, at: Vector2, wide: float, flat: float, left: float) -> void:
	canvas.draw_set_transform(at, 0, Vector2(1, flat))
	for n in 6:   # The far side is behind the duck.
		var fat := maxf(1.0, wide * 0.05)
		var r := wide * (1.0 - 0.21 * (n / 2)) - fat * (n % 2)
		var line := PackedVector2Array()
		var paint := PackedColorArray()
		for k in 41:
			line.append(Vector2.from_angle(lerpf(-0.5, PI + 0.5, k / 40.0)) * r)
			var tone := Color(0.05, 0.06, 0.03, 0.17) if n % 2 else Color(1, 1, 0.92, 0.19)
			paint.append(Color(tone, tone.a * left * sin(PI * k / 40.0)))
		canvas.draw_polyline_colors(line, paint, fat, true)
	canvas.draw_set_transform(Vector2.ZERO)

## A handful of corn. It flies in below the words, falls in front of the ducks and lies there until one has it.
func _crumbs(canvas: Control, i: int) -> void:
	if stage.rate <= 0:
		return
	var rect: Rect2 = rects[i]
	var below := _box(i).end.y + 40 * _unit(i)
	for it in views[i].bread:
		if it.age < 0:
			continue
		for k in 4:
			var own_ := Vector3(sin(it.turn * 7.0 + k * 2.4), sin(it.turn * 3.0 + k * 4.1), sin(it.turn * 5.0 + k * 1.7))
			var t := clampf(it.age / (0.55 + 0.05 * own_.z), 0, 1)
			var end := _seen(i, it.to + Vector3(own_.x * 0.7, -0.08, own_.y * 0.35))
			var spot := Vector2(end.x + (it.turn / PI - 1.0) * rect.size.x * 0.3, rect.end.y + 20).lerp(end, t)
			spot.y = maxf(minf(end.y, below), spot.y - sin(PI * t) * rect.size.y * 0.07)
			var big := _unit(i) * (3.6 + 1.2 * own_.z) * lerpf(1.6, 1.0, t) * clampf((1.4 - it.age) * 8, 0, 1)
			if big < 0.5:
				continue
			var shape := PackedVector2Array()
			var paint := PackedColorArray()
			for n in 7:
				var way := Vector2.from_angle(TAU * n / 7.0 + it.turn + t * 9.0 + k)
				shape.append(spot + way * big * (0.90 + 0.12 * sin(n * 2.7 + k)) * Vector2(1.0, 0.74))
				paint.append(Color(0.62, 0.36, 0.10).lerp(Color(1.0, 0.86, 0.48), 0.5 - 0.5 * way.y))
			canvas.draw_polygon(shape, paint)
