extends Control
## One window: a page of the book with its holes and its food, who lives on it, and the page before
## it on its way round the spine. Places on a page are in window heights.

const Art := preload("res://themes/caterpillar/art.gd")
const Walker := preload("res://themes/caterpillar/walker.gd")
const Flyer := preload("res://themes/caterpillar/flyer.gd")
const WHO := ["red", "gold", "green", "blue"]
const OWN := [Color("c4182a"), Color("e29405"), Color("138a38"), Color("1b57c4")]
const INK := [Color(0.20, 0.02, 0.05), Color(0.24, 0.11, 0.0), Color(0.0, 0.16, 0.07), Color(0.02, 0.06, 0.24)]
const TURN := 0.95          ## Seconds that a page takes.
const FLOOR := 0.945        ## Where feet and plates stand.
const FOOD := 0.285         ## How tall a piece of food is.
const BITES := [Vector2(0.0, -0.135), Vector2(-0.088, -0.050), Vector2(0.085, -0.215)]
const WHOLE := 7            ## A bit for each bite that is still in it.
const MOST := 44            ## Holes in a page, before the oldest ones close.
const SPARE := 1.35         ## Seconds without a word that it takes to turn a page.
const TIRED := 7            ## Holes that make it worth turning.
const MEND := 0.22          ## Seconds that a hole takes to close.
const END := {id = -1, from = INF, entry = false, beats = []}    ## In place of a line, after the last one.
const ROWS := 5             ## Of words, at most, that the calm shader knows.

var stage: Node
var lane: RefCounted
var place: Callable                   ## Where a line of words lies in this window, in window heights.
var who := ""
var wide := 1.78
var tall := 270.0
var night := true
var holes: Array[Dictionary] = []
var gates: Array[Dictionary] = []     ## The holes that it crawls through.
var foods: Array[Dictionary] = []
var crumbs: Array[Dictionary] = []
var since := 99.0                     ## Seconds since this page was opened.
var soon := 0.0                       ## 0, and to 1 as the next words come near.
var walker: Walker
var flyer: Flyer
var rng := RandomNumberGenerator.new()

var _views: Array[Dictionary] = []
var _live := 0
var _mask := SubViewport.new()
var _cuts := Control.new()
var _under := Control.new()
var _flat := TextureRect.new()
var _shade := Control.new()
var _flap := MeshInstance2D.new()
var _torn := 0.0                      ## Seconds that the holes will still be changing.
var _healed := -1
var _menu := 0
var _sang := false
var _laid := -1                       ## The line that the table has been laid for.
var _spots: Array[Vector3] = []       ## Where a page can be bitten, and how large.
var _quiet: ShaderMaterial
var _rows: Array[Vector4] = []
var _on := PackedFloat32Array()

func _init(stage_: Node, lane_: RefCounted, place_: Callable) -> void:
	stage = stage_
	lane = lane_
	place = place_
	_quiet = _shader("calm")
	_quiet.set_shader_parameter("own", _paint(OWN[lane.index]))
	for k in ROWS:
		_rows.append(Vector4.ZERO)
		_on.append(0.0)
	who = WHO[lane.index]
	rng.seed = 11 + lane.index
	_menu = lane.index * 3
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	walker = Walker.new(self)
	flyer = Flyer.new(self)
	_mask.transparent_bg = true
	_mask.disable_3d = true
	_mask.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_mask.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_cuts.draw.connect(_draw_cuts)
	_mask.add_child(_cuts)
	add_child(_mask)
	_under.draw.connect(_draw_under)
	add_child(_under)
	for n in 2:
		_views.append(_view())
	var glass := CanvasItemMaterial.new()
	glass.blend_mode = CanvasItemMaterial.BLEND_MODE_PREMULT_ALPHA
	_flat.material = glass
	_flat.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	add_child(_flat)
	_shade.draw.connect(_draw_shade)
	add_child(_shade)
	_flap.mesh = _card()
	_flap.material = _shader("flap")
	_flap.material.set_shader_parameter("own", _paint(OWN[lane.index]))
	_flap.visible = false
	add_child(_flap)

static func _shader(name_: String) -> ShaderMaterial:
	var look := ShaderMaterial.new()
	look.shader = load("res://themes/caterpillar/%s.gdshader" % name_)
	return look

static func _paint(c: Color) -> Vector3:
	return Vector3(c.r, c.g, c.b)

## A page is drawn on a sheet of its own, so that it can be turned with everything on it.
func _view() -> Dictionary:
	var it := {view = SubViewport.new(), below = Control.new(), paper = ColorRect.new(), glued = Control.new(), above = Control.new()}
	it.view.transparent_bg = true
	it.view.disable_3d = true
	it.view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	it.view.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	it.paper.material = _shader("paper")
	it.glued.material = _shader("glue")
	for part in [it.paper, it.glued]:
		part.material.set_shader_parameter("holes", _mask.get_texture())
	it.paper.material.set_shader_parameter("sheet", Art.picture(who + "-sheet"))
	it.paper.material.set_shader_parameter("strip", Art.picture(who + "-strip"))
	it.paper.material.set_shader_parameter("ink", _paint(INK[lane.index]))
	it.above.material = _quiet
	it.below.draw.connect(func() -> void: walker.paint(it.below, true))
	it.glued.draw.connect(_draw_glued.bind(it.glued))
	it.above.draw.connect(_draw_above.bind(it.above))
	for part in [it.below, it.paper, it.glued, it.above]:
		it.view.add_child(part)
	add_child(it.view)
	return it

## Narrow strips, so that the picture bends smoothly, and one more for the cut side of the card.
func _card() -> ArrayMesh:
	var points := PackedVector2Array()
	for k in 50:
		for y in 2:
			points.append(Vector2(k / 48.0, y))
	var all := []
	all.resize(Mesh.ARRAY_MAX)
	all[Mesh.ARRAY_VERTEX] = points
	all[Mesh.ARRAY_TEX_UV] = points
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLE_STRIP, all)
	return mesh

func fit(rect: Rect2, sharp: float) -> void:
	position = rect.position
	size = rect.size
	tall = size.y
	wide = size.x / size.y
	_mask.size = Vector2i(size * 0.75)
	for it in _views:
		it.view.size = Vector2i(size * sharp)
		it.view.size_2d_override = Vector2i(size)
		it.view.size_2d_override_stretch = true
		it.paper.size = size
		it.paper.material.set_shader_parameter("wide", wide)
		it.paper.material.set_shader_parameter("dot_", 1.0 / (tall * sharp))
	for part in [_under, _flat, _shade]:
		part.size = size
	_flap.material.set_shader_parameter("size", size)
	_quiet.set_shader_parameter("wide", wide)
	walker.fit()
	flyer.on = false
	night = not _wanted()
	_open(night)
	since = 99.0
	_flap.visible = false
	_views[1 - _live].view.render_target_update_mode = SubViewport.UPDATE_DISABLED

func new_song() -> void:
	walker.meal = 0.0

# --- Pages.

## The first line that is still to be sung, and when it will show.
func _next() -> Dictionary:
	for it in lane.lines:
		if it.until > stage.bar:
			return it
	return {}

func _wanted() -> bool:
	var it := _next()
	return not it.is_empty() and it.at - _early() <= stage.bar

## Bars before a line shows that its page is opened. It lies flat by then.
func _early() -> float:
	return maxf(0.6, (TURN + 0.1) * stage.tempo)

func _open(dark: bool) -> void:
	_live = 1 - _live
	night = dark
	since = 0.0
	_sang = false
	holes.clear()
	gates.clear()
	foods.clear()
	crumbs.clear()
	var it := _views[_live]
	it.view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	it.paper.material.set_shader_parameter("night", 1.0 if dark else 0.0)
	it.paper.material.set_shader_parameter("seed", rng.randf_range(0, 20))
	it.paper.material.set_shader_parameter("sheet", Art.picture(who + ("-night" if dark else "-sheet")))
	_flat.texture = it.view.get_texture()
	_torn = 0.3
	_spots.clear()
	if not dark:
		_serve()
		_lay_spots()
	walker.wake()
	_under.queue_redraw()

func turn(dark: bool) -> void:
	var old := _views[_live]
	_open(dark)
	old.view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_flap.texture = old.view.get_texture()
	_flap.visible = true

func tick(delta: float) -> void:
	since += delta
	var next := _next()
	soon = clampf(1.0 - (next.at - _early() - stage.bar) / 2.0, 0, 1) if next else 0.0
	_sang = _sang or lane.state == 3
	if since > TURN:
		_flap.visible = false
		_choose(next)
	_lay_table()
	_flap.material.set_shader_parameter("turn", clampf(since / TURN, 0, 1))
	flyer.tick(delta)
	walker.tick(delta)
	_keep_food()
	_keep_holes(delta)
	_keep_calm(delta)
	crumbs = crumbs.filter(func(it): return stage.clock - it.born < it.life)
	var it := _views[_live]
	for part in [it.below, it.glued, it.above, _shade]:
		part.queue_redraw()

## The line that this window sings next, and nothing while it sings.
func coming() -> Dictionary:
	for it in lane.lines:
		if it.to + 0.03 > stage.bar:
			return it if it.from > stage.bar else {}
	return END

## Bars until this window has something to sing, and 0 while it does.
func room() -> float:
	var it := coming()
	return it.from - stage.bar if it else 0.0

## The same, but until the count that leads into it.
func slack() -> float:
	var it := coming()
	return (it.beats[0] - 0.25 if it.entry and it.beats else it.from) - stage.bar if it else 0.0

## A page is best turned while no words are up. False while this gap still has such a moment to come.
func _clear_view(spare: float) -> bool:
	var long: float = TURN * stage.tempo
	var starts := [stage.bar]
	for it in lane.lines:
		if it.until > stage.bar and it.until - stage.bar < spare - SPARE * stage.tempo:
			starts.append(it.until)
	for start in starts:
		if not lane.lines.any(func(it): return it.until > start and it.at < start + long):
			return start == stage.bar
	return true

## A page is only turned while nobody sings from it.
func _choose(next: Dictionary) -> void:
	var spare := room()
	if night:
		if _wanted():
			turn(false)
	elif flyer.on or spare <= 0:
		return
	elif _sang and walker.ready(0.6) and spare > 3.3:
		_sang = false
		flyer.begin()
	elif spare > 2.5 and (not next or next.at - stage.bar > 2.5):
		if walker.leave() and _clear_view(spare):
			turn(true)
	elif _sang and spare > SPARE * stage.tempo and (holes.size() >= TIRED or walker.high()):
		if _clear_view(spare):
			turn(false)
	elif slack() > 1.1 * stage.tempo:
		walker.leave()

## Figures are quiet behind the rows of words that are up.
func _keep_calm(delta: float) -> void:
	var want := PackedFloat32Array()
	want.resize(ROWS)
	for line in lane.shown:
		var k := clampi(line.row, 0, ROWS - 1)
		var spot: Rect2 = place.call(line)
		var to := Vector4(spot.get_center().x, spot.get_center().y, spot.size.x / 2, spot.size.y / 2)
		_rows[k] = to if _on[k] < 0.05 else _rows[k].lerp(to, 1.0 - exp(-delta * 10.0))
		want[k] = 1.0
	for k in ROWS:
		_on[k] = lerpf(_on[k], want[k], 1.0 - exp(-delta * (14.0 if want[k] else 5.0)))
	_quiet.set_shader_parameter("rows", _rows)
	_quiet.set_shader_parameter("on", _on)

# --- Food.

func _serve() -> void:
	foods.clear()
	var many := clampi(int((wide - 0.50) / 0.315), 2, 9)
	var pitch := (wide - 0.50 - 0.02 * wide) / many
	for n in many:
		foods.append(_dish(0.33 + pitch * (n + 0.5) - 0.02, 0.05 * n))

## Food comes in whole: the page under it has closed before it lands.
func _dish(x: float, late: float) -> Dictionary:
	_menu += 1
	return {id = _menu * 5 % 12, at = Vector2(x, FLOOR + 0.006), left = WHOLE, born = stage.clock + maxf(late, _mend(x)), gone = INF, wait = 0.8, jolt = -9.0}

## Closes every hole under the plate at `x`, and says how long that still takes.
func _mend(x: float) -> float:
	var left := 0.0
	for it in holes:
		if _over(it.at, it.want, x):
			it.dies = minf(it.dies, stage.clock)
			left = maxf(left, it.dies + MEND + 0.03 - stage.clock)
	return left

## Whether a hole touches the plate at `x`.
func _over(at: Vector2, big: float, x: float) -> bool:
	return absf(at.x - x) < 0.14 + big and at.y > FLOOR + 0.006 - FOOD - big

func _take(it: Dictionary, wait: float) -> void:
	it.gone = minf(it.gone, stage.clock)
	it.wait = wait
	_mend(it.at.x)

## Room for an egg.
func clear_plate(x: float) -> void:
	for it in foods:
		if absf(it.at.x - x) < 0.24:
			_take(it, 0.8)

## Every bite of a count-in is the first one of its plate, so whatever has been bitten goes before it.
func _lay_table() -> void:
	var line := coming()
	if not line or not line.entry or line.id == _laid or slack() > stage.tempo or night or flyer.on or walker.leaving():
		return
	_laid = line.id
	for n in foods.size():
		var it := foods[n]
		if it.left != WHOLE or holes.any(func(hole): return _over(hole.at, hole.want, it.at.x)):
			_take(it, MEND + 0.03 * n)

## When a plate is empty there is another one.
func _keep_food() -> void:
	for n in foods.size():
		var it := foods[n]
		if stage.clock - it.gone > it.wait and not flyer.on and not walker.leaving():
			foods[n] = _dish(it.at.x, 0.0)

func _draw_glued(canvas: Control) -> void:
	if canvas != _views[_live].glued:
		return
	var beat: float = stage.beat
	if night:
		_draw_night(canvas)
		return
	Art.put(canvas, who + "-sun", Art.spot(Vector2(wide - 0.40, 0.325) * tall, beat * PI / 72, Vector2.ONE * tall * 0.00063 * (1.0 + 0.012 * stage.pulse + 0.07 * walker.voice)))
	Art.put(canvas, who + "-ground", Art.spot(Vector2(wide / 2, FLOOR + 0.004) * tall, 0, Vector2(wide / 1480.0, 0.00066) * tall))
	for n in foods.size():
		var it := foods[n]
		var age: float = stage.clock - it.born
		if age <= 0:
			continue
		var grow: float = Art.spring(age * 1.25)
		var jolt: float = exp(-(stage.clock - it.jolt) * 9.0)
		var hop := Vector2(1, 1)
		if it.left == WHOLE:       # Untouched, it dances a little.
			var up: float = 0.035 * sin((beat + n * 0.25) * TAU)
			hop = Vector2(1 - up, 1 + up)
		if it.gone < INF:       # The last bite takes all of it.
			grow *= 1.0 - Art.ease((stage.clock - it.gone) / 0.16)
		Art.put(canvas, "food%d" % it.id, Art.spot(it.at * tall, 0.07 * jolt * sin(jolt * 9.0), hop * Vector2(1 + 0.10 * jolt, 1 - 0.12 * jolt) * grow * tall * FOOD / 365.0))

func _draw_night(canvas: Control) -> void:
	var sway := sin(stage.beat * PI / 4) if stage.rate > 0 else sin(stage.clock * 1.5)
	var mid := wide / 2
	for k in 9:
		var x := fposmod(0.137 + k * 0.618, 1.0) * (wide - 0.2) + 0.1
		var y := 0.10 + 0.50 * fposmod(0.31 + k * 0.445, 1.0)
		if Vector2(x - mid - 0.10, y - 0.36).length() > 0.36:
			Art.put(canvas, "crumb%d" % (7 if k % 3 else 0), Art.spot(Vector2(x, y) * tall, k + 0.15 * sway, Vector2.ONE * tall * 0.00040 * (1.0 + 0.5 * stage.pulse * float(k % 4 == floori(stage.beat) % 4))))
	Art.put(canvas, "moon", Art.spot(Vector2(mid + 0.10, 0.37 + 0.008 * sway) * tall, -0.06 + 0.02 * sway, Vector2.ONE * tall * 0.00102))
	Art.put(canvas, "twig", Art.spot(Vector2(mid - 0.62 - 0.56, 0.93) * tall, -0.12, Vector2(0.00092, 0.00092) * tall))
	Art.put(canvas, who + "-leaf", leaf(sway))

## The leaf that it sleeps on.
func leaf(sway: float) -> Transform2D:
	return Art.spot(Vector2(wide / 2 - 0.58, 0.86) * tall, -0.05 + 0.018 * sway, Vector2(1, 0.92) * tall * 0.00130)

# --- Holes.

## A page can be bitten all along its edges, and wherever there are no words.
func _lay_spots() -> void:
	for k in 10:
		for x in [0.0, wide]:
			_spots.append(Vector3(x, 0.07 + 0.092 * k + rng.randf_range(-0.01, 0.01), rng.randf_range(0.050, 0.066)))
	for k in int(wide / 0.098):
		_spots.append(Vector3(0.05 + 0.098 * k + rng.randf_range(-0.01, 0.01), 0.0, rng.randf_range(0.048, 0.064)))
	for row in 7:
		for k in int((wide - 0.18) / 0.125):
			_spots.append(Vector3(0.12 + 0.0625 * (row % 2) + 0.125 * k + rng.randf_range(-0.012, 0.012), 0.125 + 0.112 * row + rng.randf_range(-0.01, 0.01), rng.randf_range(0.038, 0.050)))

## The next bite, from a mouth that is here: a piece of food or of the page, the nearest one it is.
func bite(from: Vector2, big: float) -> Vector2:
	var best := 0.40
	var at := from
	var hole := 0.0
	var dish := {}
	var which := 0
	for it in foods:
		if it.gone < INF or it.born + 0.3 > stage.clock:      # Everybody sees it whole first.
			continue
		for n in BITES.size():
			var far := from.distance_to(it.at + BITES[n]) - 0.06 + 0.03 * n
			if it.left >> n & 1 and far < best:
				best = far
				at = it.at + BITES[n]
				hole = 0.047
				dish = it
				which = n
	for it in _spots:
		var there := Vector2(it.x, it.y)
		var far := from.distance_to(there) + 0.05 * rng.randf()
		if far < best and _whole(there, it.z) and _clear(there, it.z):
			best = far
			at = there
			hole = it.z + 0.003 * big
			dish = {}
	if hole == 0:
		return _widen(from)
	punch(at, hole)
	if dish:
		dish.left &= ~(1 << which)
		dish.jolt = stage.clock
		if dish.left == 0:
			dish.gone = stage.clock + 0.10
	return at

## Nothing new within reach, so it nibbles at the rim of a hole.
func _widen(from: Vector2) -> Vector2:
	var best := 0.35
	var hole := {}
	for it in holes:
		if it.dies == INF and it.want < 0.080 and from.distance_to(it.at) < best and _clear(it.at, it.want + 0.012) and not foods.any(func(food): return food.left == WHOLE and _over(it.at, it.want + 0.010, food.at.x)):
			best = from.distance_to(it.at)
			hole = it
	if not hole:
		spill(from, 3, 0.8)
		return from
	hole.want += 0.010
	spill(hole.at, 4, 0.9)
	return hole.at

func _whole(at: Vector2, big: float) -> bool:
	for it in foods:
		if it.gone == INF and _over(at, big + 0.010, it.at.x):
			return false
	var rim := at.x < 0.01 or at.y < 0.01 or at.x > wide - 0.01      # Along the edge they run into each other.
	for it in holes + gates:
		if it.at.distance_to(at) < (it.want + big) * (0.80 if rim else 1.12):
			return false
	return true

## No hole where words are, or will be soon.
func _clear(at: Vector2, big: float) -> bool:
	for it in lane.lines:
		if it.until > stage.bar and it.at < stage.bar + 5 and place.call(it).grow(big + 0.012).has_point(at):
			return false
	return true

func punch(at: Vector2, big: float) -> void:
	holes.append({at = at, size = big, want = big, born = stage.clock + 0.05, dies = INF, shape = rng.randi() % 4, turn = rng.randf() * TAU})
	_torn = 0.4
	spill(at, 5, 1.0)

func _keep_holes(delta: float) -> void:
	var clock: float = stage.clock
	for line in lane.lines:                       # It closes where words are about to come.
		if line.at > stage.bar and line.at < stage.bar + 0.3:
			for it in holes:
				if it.dies == INF and place.call(line).grow(it.want).has_point(it.at):
					it.dies = clock
	var count := 0
	for k in range(holes.size() - 1, -1, -1):
		var it := holes[k]
		if it.dies == INF:
			count += 1
			if count > MOST:
				it.dies = clock
		if it.dies <= clock:
			_torn = maxf(_torn, 0.1)
	holes = holes.filter(func(it): return clock - it.dies < MEND)
	for it in gates + holes:
		_torn = maxf(_torn, 0.05 if absf(it.size - it.want) > 0.001 else 0.0)
		it.size = lerpf(it.size, it.want, 1.0 - exp(-delta * 14.0))
	_torn -= delta
	if _torn > 0:
		_mask.render_target_update_mode = SubViewport.UPDATE_ONCE
		_cuts.queue_redraw()

func _draw_cuts() -> void:
	var clock: float = stage.clock
	var unit := tall * 0.75
	for it in holes:
		var age: float = clock - it.born
		var close := 1.0 - Art.ease((clock - it.dies) / MEND)
		if age > 0.10:
			Art.put(_cuts, "hole%d" % it.shape, Art.spot(it.at * unit, it.turn, Vector2.ONE * it.size * close * unit / 100.0))
		elif age > 0:           # Three quick bites make a round one.
			for n in 1 + int(age / 0.034):
				Art.put(_cuts, "hole%d" % n, Art.spot((it.at + Vector2.from_angle(it.turn + n * 2.1) * it.size * 0.36) * unit, n, Vector2.ONE * it.size * 0.66 * unit / 100.0))
	for it in gates:
		Art.put(_cuts, "hole%d" % it.shape, Art.spot(it.at * unit, it.turn, Vector2.ONE * it.size * unit / 100.0))

# --- Scraps that fall.

func spill(at: Vector2, many: int, wild: float, piece := "") -> void:
	for n in many:
		crumbs.append({at = at, way = Vector2(rng.randf_range(-0.34, 0.34), rng.randf_range(-0.62, -0.10)) * wild, born = stage.clock + 0.05, life = 1.3, piece = piece if piece else "crumb%d" % rng.randi_range(0, 9),
			size = rng.randf_range(0.00020, 0.00046) * (1.8 if piece else 1.0), turn = rng.randf() * TAU, spin = rng.randf_range(-9, 9), drag = 0.0})
	if crumbs.size() > 90:
		crumbs = crumbs.slice(crumbs.size() - 90)

func _draw_above(canvas: Control) -> void:
	if canvas != _views[_live].above:
		return
	walker.paint(canvas, false)
	flyer.paint(canvas)
	for it in crumbs:
		var age: float = stage.clock - it.born
		if age > 0:
			var at: Vector2 = it.at + it.way * age * (1.0 - 0.25 * age) + Vector2(0, 1.15 * age * age)
			var flat := cos(it.turn + it.spin * age * 1.3)
			Art.put(canvas, it.piece, Art.spot(at * tall, it.turn + it.spin * age, Vector2(1, 0.25 + 0.75 * absf(flat)) * it.size * tall * (1.0 - Art.ease((age - it.life + 0.25) / 0.25))))

# --- What lies under the page.

func _draw_under() -> void:
	var sheet := Art.picture("patchwork")
	var from := Vector2(rng.randf_range(0, 1280), rng.randf_range(0, 200))
	_under.texture_repeat = CanvasItem.TEXTURE_REPEAT_MIRROR
	_under.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_under.draw_texture_rect_region(sheet, Rect2(Vector2.ZERO, size), Rect2(from, Vector2(wide, 1) * 860))

func _draw_shade() -> void:
	if since >= TURN:
		return
	var t := since / TURN
	var bend := 0.85 * sin(PI * t) + 0.001
	var at := maxf(0.0, 1.95 * Art.ease(t) - 0.22 * sin(PI * t))
	var edge := (sin(at + bend) - sin(at)) / bend
	var high := (cos(at) - cos(at + bend)) / bend
	edge = 0.5 + (edge - 0.5) / (1.0 - 0.42 * high)
	var a := Color(INK[lane.index], 0.55 * (1.0 - t))
	var x0 := edge * size.x - 2
	var x1 := x0 + size.x * (0.05 + 0.34 * high)
	_shade.draw_polygon(PackedVector2Array([Vector2(x0, 0), Vector2(x1, 0), Vector2(x1, size.y), Vector2(x0, size.y)]), PackedColorArray([a, Color(a, 0), Color(a, 0), a]))
