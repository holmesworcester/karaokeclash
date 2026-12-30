extends Control
## One plate of the book: a page of plain paper, the ground under it, the people who work there, a dial that
## counts in, and room for one machine. (0, 0) is the middle of the floor, up is below 0. Every machine stands on
## the shaft under the floor: a worm on it turns the machine's first wheel, whoever it is that sings.

const Pieces := preload("res://themes/mammoths/pieces.gd")
const Mammoth := preload("res://themes/mammoths/mammoth.gd")
const Lane := preload("res://core/lane.gd")
const HIGH := 278.0
const FLOOR := 250.0
const APART := 0.34            ## Seconds. Words closer than this share one blow.
const PULL := 900.0           ## What falls, falls this fast: units in a second, each second.
const SOIL := 14.0            ## Where the shaft under the floor runs.
const TOOTH := 8.72           ## From tooth to tooth, on every wheel and on the worm.
const LEAD := TOOTH * 4       ## How far the worm goes in one turn.
const RANGE := 556.0          ## The hills repeat after this.
const HAIR := 0.8             ## A mammoth's size on a plate: it fits under the words.
const UP := 1.25              ## How long a hat stays in the air, in seconds.

var which := 0                 ## Its number among the machines.
var stage: Node
var lane: Lane
var chorus: Array = []         ## The lanes of the other singers.
var hand: Font                 ## For the sign,
var type                       ## and for the numbers on the dial.
var rows := PackedVector4Array()       ## The middle of each row of words and half of its size, in the window's points, and
var there := PackedFloat32Array([0, 0, 0, 0])      ## how much of it is there.
var base := 1.0                ## A unit in points, seen from close by. The hills keep to it.
var unit := 1.0                ## The same from where we stand.
var near := 1.0                ## 1 is close by. The more there is to read, the farther we step back.
var bold := 0.0                ## How much of the machine stays in sight behind the words.
var sky := [0.12, 0.88]        ## Where the view to the hills is free: parts of the plate's width.
var steps := [0.7, 0.7, 0.7, 0.7]      ## How near this machine wants us, by the number of rows.
var half := 247.0              ## From the middle to either side, in units.
var spin := 0.0                ## Turns of the shaft that joins the plates, and
var rate := 0.0                ## turns in a second.
var window := Rect2()          ## Two plates may share one.
var power := 0.0               ## How hard the machine works, 0 to 1. It has weight.
var voice := 0.0               ## How loud its singer is, 0 to 1.
var glow := 0.0                ## Rises with a hit.
var bloom := 0.0               ## So does this, but it stays for a while: good singing deepens the colors.
var grown := 0                 ## Lines well sung.
var home := 0.0                ## Where the plate stands on the long floor that they all share, in points.
var flyers: Array = []         ## Who floats down behind the windows, see theme.gd.
var beast := Mammoth.new()
var dial := Vector2(0, 0)      ## The foot of the dial.
var crew: Array[Dictionary] = []
var still := false             ## They all hold their breath.
var hats := 99.0               ## Seconds since a blast took their hats.
var hits: Array[Dictionary] = []   ## The words that strike: {at, line, last}, in bars.
var since := 99.0              ## Seconds since the latest of them,
var ahead := 99.0              ## and to the next.
var hit := -1                  ## Which one that was.
var _learned := []
var _page := ColorRect.new()
var _notes := Control.new()
var _table := Control.new()
var _far := Control.new()      ## Behind the hills.
var _land := Control.new()
var _air := Control.new()      ## What flies in front of everything, and stays in sight behind the words.
var _looks: Array[ShaderMaterial] = []
var _sky: ShaderMaterial
var _bits: Array[Dictionary] = []
var _dial := 0.0
var _wet := 0.0
var _busy := 0.0               ## The crew's own clock: it stops while they are still.
var _pen := Pieces.new()
var _pencil := Pieces.new()
var _distance := Pieces.new()
var _above := Pieces.new()

func _init() -> void:
	clip_contents = true
	mouse_filter = MOUSE_FILTER_IGNORE
	Pieces.open()
	for pair in [[_page, "paper", 0.0], [_table, "pieces", 0.0], [_far, "pieces", 0.25], [_air, "pieces", 0.96]]:
		var look := ShaderMaterial.new()
		look.shader = load("res://themes/mammoths/%s.gdshader" % pair[1])
		look.set_shader_parameter("washes", Pieces.washes)
		look.set_shader_parameter("bold", pair[2])
		pair[0].material = look
		_looks.append(look)
	_sky = _far.material
	_land.material = _table.material
	for it in [_page, _far, _land, _table, _air, _notes]:
		it.mouse_filter = MOUSE_FILTER_IGNORE
		add_child(it)
	for it in [[_far, _draw_far], [_land, _draw_land], [_table, _draw_table], [_air, _draw_air]]:
		it[0].clip_contents = true
		it[0].texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		it[0].draw.connect(it[1])
	_notes.draw.connect(_draw_notes)
	_pen.on = _table
	_above.on = _air
	_pencil.on = _notes
	beast.size = HAIR
	set_up()
	_table.material.set_shader_parameter("bold", bold)

func dress(rect: Rect2, whole: Rect2, home_: float) -> void:
	window = whole
	home = home_
	position = rect.position
	size = rect.size
	base = size.y / HIGH
	var gap: float = 7.0 * stage.size.y / 1080
	_page.size = size
	_notes.size = size
	var inner := Rect2(rect.position, rect.size).intersection(whole.grow(-gap))
	for it in [_far, _land, _table, _air]:
		it.position = inner.position - rect.position
		it.size = inner.size
	for look in _looks:
		for pair in [["soak", soak(lane.color)], ["whole", stage.size], ["corner", whole.position], ["size", whole.size], ["unit", base], ["margin", gap], ["seed", Vector2(lane.index * 0.37, lane.index * 0.61)]]:
			look.set_shader_parameter(pair[0], pair[1])
	stand()

## Where we stand. The ground under the floor always reaches the lower edge.
func stand() -> void:
	unit = base * near
	half = size.x / 2 / unit
	_pencil.world = _view(near, 0)
	_pen.world = _pencil.world.translated(-_table.position)
	_above.world = _pen.world
	_distance.world = _view(1, 0).translated(-_table.position)

## The sheet at another size, with the height `y` where the machine has it.
func _view(large: float, y: float) -> Transform2D:
	return Transform2D(0, Vector2.ONE * base * large, 0, Vector2(size.x / 2, size.y - base * ((HIGH - FLOOR - y) * near + y * large)))

## How much of each light a pigment of this color takes away.
static func soak(c: Color) -> Vector3:
	return Vector3(-log(clampf(c.r * 0.96, 0.10, 0.97)), -log(clampf(c.g * 0.90, 0.10, 0.97)), -log(clampf(c.b * 0.92, 0.05, 0.97)))

func set_up() -> void: pass
func machine(_delta: float) -> void: pass
func far_side(_pen_: Pieces) -> void: pass
func near_side(_pen_: Pieces) -> void: pass
func pencil(_pen_: Pieces) -> void: pass
func in_air(_pen_: Pieces) -> void: pass
func struck(_mark: Dictionary) -> void: pass
func line_done(_grade: int) -> void: pass

func forget() -> void:
	grown = 0
	_bits.clear()

func landed(mark: Dictionary) -> void:
	if mark.kind == 3:
		grown += 1
		line_done(mark.grade)
	glow = minf(1.0, glow + 0.35 + 0.15 * mark.get("grade", 0))
	bloom = minf(1.0, bloom + 0.22 + 0.10 * mark.get("grade", 0))
	struck(mark)

## A wooden frame gives a little while somebody sings.
func groan() -> Vector2:
	return Vector2(0.9 * sin(stage.clock * 41), 0.5 * sin(stage.clock * 53)) * voice

func tick(delta: float) -> void:
	stand()
	voice = lerpf(voice, clampf(lane.voice.get("voice", 0.0), 0, 1), 1 - exp(-delta * 14))
	power = lerpf(power, lane.heat * lerpf(0.35, 1.0, smoothstep(0.05, 0.4, voice)), 1 - exp(-delta * 2.6))
	glow *= exp(-delta * 4.0)
	bloom *= exp(-delta * 0.9)
	_wet = lerpf(_wet, bloom, 1 - exp(-delta * 12))
	_listen()
	machine(delta)
	beast.step(delta, stage.clock)
	_walk_crew(delta)
	var up: bool = lane.count > 0 or (lane.state == Lane.READY and lane.to_go < 1.6)
	_dial = move_toward(_dial, 1.0 if up else 0.0, delta * (4.5 if up else 2.6))
	_bits = _bits.filter(func(it): return stage.clock - it.at < it.life)
	for look in _looks:
		look.set_shader_parameter("lines", rows)
		look.set_shader_parameter("there", there)
		look.set_shader_parameter("bloom", _wet)
		look.set_shader_parameter("redraw", Vector2(0.37, 0.71) * float(floori(stage.clock * 3.0) % 3))
	if flyers:
		_sky.set_shader_parameter("soak", soak(flyers[-1].color))
	for it in [_far, _land, _table, _air, _notes]:
		it.queue_redraw()

# --- The words as blows.

func _listen() -> void:
	var key := [lane.pages, lane.lines.size()]
	if key != _learned:
		_learned = key
		hits.clear()
		for n in lane.lines.size():
			var first := hits.size()
			for word in lane.lines[n].words:
				if hits.is_empty() or (word.from - hits[-1].at) / stage.tempo >= APART:
					hits.append({at = word.from, line = n, last = false, step = hits.size() - first, steps = 1, note = word.notes[0][2] if word.notes else 0.0})
			for k in range(first, hits.size()):
				hits[k].steps = hits.size() - first
				hits[k].last = k == hits.size() - 1
	hit = -1
	for n in hits.size():
		if hits[n].at > stage.bar:
			break
		hit = n
	since = (stage.bar - hits[hit].at) / stage.tempo if hit >= 0 else 99.0
	ahead = (hits[hit + 1].at - stage.bar) / stage.tempo if hit + 1 < hits.size() else 99.0

## How far a spot lies behind the words, for what is written on the picture. The shader has a finer one.
func veil_at(spot: Vector2) -> float:
	return behind(on_screen(spot))

## The same for a spot on the screen.
func behind(spot: Vector2) -> float:
	var at := spot - window.position
	var most := 0.0
	for k in 4:
		if there[k] > 0:
			var off := ((at - Vector2(rows[k].x, rows[k].y)).abs() - Vector2(rows[k].z, rows[k].w)).max(Vector2.ZERO) / base
			most = maxf(most, there[k] * smoothstep(34, 0, off.length()))
	return most

# --- Dust.

func puff(spot: Vector2, large: float, way := Vector2.ZERO, life := 0.7, high := false) -> void:
	_bits.append({high = high, at = stage.clock, spot = spot, size = large, way = way, life = life, which = randi() % 3, turn = randf_range(-0.6, 0.6)})
	if _bits.size() > 40:
		_bits.pop_front()

## Two clouds that roll away along the ground, from the feet of what came down.
func dust(spot: Vector2, large: float, wide := 24.0) -> void:
	for side in [-1, 1]:
		puff(spot + Vector2(side * wide, -9 * large), large, Vector2(side * 34, -8) * large, 0.75)

func _draw_bits(pen: Pieces, high: bool) -> void:
	for it in _bits:
		if it.high != high:
			continue
		var age: float = stage.clock - it.at
		var t: float = clampf(age / it.life, 0, 1)
		var spot: Vector2 = it.spot + it.way * (1 - pow(1 - t, 2.2))
		var large: float = it.size * (0.55 + 0.45 * (1 - pow(1 - t, 3)))
		var room := half - 24 * large     # A cloud stops at the edge of the plate: it is never cut.
		spot.x = clampf(spot.x, -room, room)
		pen.put("puff%d" % it.which, Pieces.place(spot, it.turn * t, Vector2.ONE * large), Color(0, 0.2, 0.5 * t, smoothstep(1.0, 0.5, t)))

# --- Wheels. The one on the worm turns with the clock, and each wheel turns the next one the other way.

func on_worm(x: float, r: float) -> float:
	return PI / 2 + (x - TOOTH / 2 + spin * LEAD) / r

static func mesh(turn: float, from: Vector2, r: float, to: Vector2, r2: float, teeth: int) -> float:
	var way := (to - from).angle()
	return way + PI - PI / teeth + (way - turn) * r / r2

# --- The people.

## `home` is where one rests, `post` where one works, and `y` the floor there.
func hire(home: float, post: float, rest: String, job: String, y := 0.0) -> void:
	crew.append({x = home, home = home, post = post, rest = rest, job = job, y = y, way = 1.0, run = 0.0, moving = false, busy = false, late = 0.05 * crew.size(), seed = crew.size() * 1.7})

func _walk_crew(delta: float) -> void:
	if still:
		return
	_busy += delta
	for it in crew:
		var busy: bool = lane.heat > 0.3 + it.late or lane.count > 0
		var goal: float = it.post if busy else it.home
		if not busy and it.rest == "sweep":
			goal += 16 * sin(_busy * 0.5 + it.seed)
		var off: float = goal - it.x
		var fast := 120.0 if busy else 46.0
		it.moving = absf(off) > 1.5 and (busy or absf(off) > 6 or it.rest != "sweep")
		it.busy = busy
		var go := clampf(off, -fast * delta, fast * delta)
		it.x += go if it.moving or it.rest == "sweep" else 0.0
		it.run += absf(go) if it.moving else 0.0
		if it.moving:
			it.way = signf(off)
		elif it.has("face"):
			it.way = it.face

func _draw_crew(pen: Pieces) -> void:
	for it in crew:
		var frame := 0
		var t: float = _busy + it.seed
		var what: String = it.job if it.busy else it.rest
		if hats < UP:
			frame = 24 + int(t * 4) % 2
		elif it.moving:
			frame = int(it.run / 3.4) % 8
		else:
			match what:
				"note": frame = 8 + [0, 0, 1, 0, 2, 1][int(t * 3) % 6]
				"sweep": frame = 11 + int(t * 7) % 6
				"oil": frame = 17 + int(t * 4) % 4
				"ink": frame = 27 + int(t * 5) % 2 if it.busy and open() else 26
				"pull": frame = 21 + (int(smoothstep(0.3, 0.0, since) * 2.9) if lane.heat > 0.9 else 0)
		pen.crew(frame, Pieces.place(Vector2(it.x, it.y), 0, Vector2(it.way, 1)))
		if hats < UP:                                # Every hat finds its own head again.
			var u := hats / UP
			var high: float = (74 + 26 * sin(it.seed * 3)) * 4 * u * (1 - u)
			pen.put("hat", Pieces.place(Vector2(it.x + (18 * sin(PI * u) - 1.5) * it.way, it.y - 26 - high), TAU * u * it.way, Vector2.ONE * (1 + 1.1 * sin(PI * u))))

## Whether the crew can get at the type.
func open() -> bool:
	return false

# --- Drawing.

func _draw_table() -> void:
	var pen := _pen
	var along := (home + size.x / 2) / unit          # The ground and the shaft go on from window to window.
	far_side(pen)
	_draw_bits(pen, false)
	near_side(pen)
	pen.tile("soil", -half, half, 0, 278, -along)
	pen.tile("shaft", -half, half, SOIL, 40, -spin * 20 - along, Pieces.lit(0.6 * glow))
	pen.put("flange", Pieces.place(Vector2(-half, SOIL)))
	pen.put("flange", Pieces.place(Vector2(half, SOIL)))
	over_soil(pen)
	_draw_crew(pen)
	_draw_dial(pen)

func over_soil(_pen_: Pieces) -> void: pass

func _draw_air() -> void:
	in_air(_above)
	_draw_bits(_above, true)

# --- Far away. The hills stay with the window. Whoever has been thrown out of it comes down behind them.

func _hills() -> Array:
	var wide := size.x / 2 / base
	return [int(window.position.y > 0), -wide, wide, (window.position.x - position.x) / base - wide - 30]

func _draw_land() -> void:
	_distance.on = _land
	var it := _hills()
	_distance.tile("hills%d" % it[0], it[1], it[2], 0, RANGE, it[3], Color(0, 0, 0.30, 1))

## How high the far ridge is at `x`: the same waves that drew it.
func skyline(x: float) -> float:
	var it := _hills()
	var t: float = (x - it[3]) / RANGE * TAU
	return -52 - 17 * (0.6 * sin(t + 1) + 0.4 * sin(3 * t + 2.1)) if it[0] == 0 else -44 - 21 * (0.6 * sin(t + 0.4) + 0.4 * sin(3 * t + 3.1))

func _draw_far() -> void:
	_distance.on = _far
	for it in flyers:
		var top := _afar(Vector2(it.x, -24.0 * stage.size.y / 1080))
		var low := _afar(Vector2(it.x, it.land))
		if absf(top.x) < size.x / 2 / base + 40 and low.y > -150:         # Under another window it goes on, behind that one.
			it.body.draw_far(_distance, top.x, top.y, low.y, stage.clock - it.at)

## A spot on the screen as one in the hills, and
func _afar(spot: Vector2) -> Vector2:
	return _distance.world.affine_inverse() * (spot - position - _far.position)

## how far down the screen the ridge is at `x`, both in points.
func ridge(x: float) -> float:
	var it := _afar(Vector2(x, 0))
	return (_distance.world * Vector2(it.x, skyline(it.x))).y + position.y + _far.position.y

## A spot of the machine on the screen.
func on_screen(spot: Vector2) -> Vector2:
	return position + _pencil.world * spot

func worm(pen: Pieces, from: float, to: float) -> void:
	pen.tile("worm", from, to, SOIL, TOOTH * 12, -spin * LEAD, Pieces.lit(0.8 * glow))
	for x in [from, to]:
		pen.put("flange", Pieces.place(Vector2(x, SOIL)))

func _draw_dial(pen: Pieces) -> void:
	if _dial <= 0:
		return
	var up := 1.0 - pow(1.0 - _dial, 3) + 0.16 * sin(PI * _dial) * _dial
	var foot := Pieces.place(dial + Vector2(0, 70 * (1 - up)), 0, Vector2(0.86, 0.86)) * Pieces.place(Vector2(0, -52))
	pen.put("gauge", foot, Color(0.35 * exp(-lane.into * 5) if lane.count else 0.0, 0, 0, minf(1, _dial * 3)))
	var field: int = 4 - lane.count if lane.count > 0 else -1
	var late := exp(-lane.into * 9.0) * cos(lane.into * 22.0) if lane.count > 0 else 0.0
	var aim := 210.0 + 40 * field - 40 * late if field >= 0 else 186.0 + 2.5 * sin(stage.clock * 31)
	if lane.count == 0 and lane.state == Lane.SING:
		aim = 370.0
	pen.put("pointer", foot * Pieces.place(Vector2.ZERO, deg_to_rad(aim + 90)), Color(0, 0, 0, minf(1, _dial * 3)))

func _draw_notes() -> void:
	var pen := _pencil
	pencil(pen)
	if _dial > 0.5:
		var foot: Vector2 = pen.world * (dial + Vector2(0, -52 * 0.86))
		var r := 0.86 * unit
		for n in 4:
			var spot := foot + Vector2.from_angle(deg_to_rad(210 + 40 * n)) * 18.5 * r
			var now: bool = lane.count == 4 - n
			type.say(_notes, str(4 - n), spot, maxi(8, int((13.5 if now else 10.5) * r)), Pieces.INK if now or lane.count == 0 else Color(Pieces.INK, 0.42))
		if lane.count > 0:
			var hop := 1 + 0.5 * exp(-lane.into * 8)
			type.say(_notes, str(lane.count), foot + Vector2(0, 14.5 * r), int(19 * r), lane.color.lerp(Color.BLACK, 0.35), Color.TRANSPARENT, 0, Vector2.ONE * hop)
