extends Node3D
## One machine that dances. It has weight: it hops, leaps, somersaults and lands, and its lid swings
## on a spring until it clicks against its stop.

const Models := preload("res://themes/oldtech/models.gd")
const Paper := preload("res://themes/oldtech/paper.gd")
const Light := preload("res://themes/oldtech/light.gd")
const FALL := 22.0
const WAIST := 0.9           ## It turns over around this height.
const SCREENS := {   # Ink, paper, and whether light has to fall on it.
	lcd = [Color(0.03, 0.06, 0.09), Color(0.25, 0.33, 0.16), 1.0],
	amber = [Color(1.0, 0.42, 0.04), Color(0.03, 0.012, 0.002), 0.0],
	green = [Color(0.25, 1.0, 0.42), Color(0.004, 0.025, 0.012), 0.0],
	tube = [Color(0.12, 0.95, 0.80), Color(0.004, 0.012, 0.014), 0.0],
	led = [Color(1.0, 0.05, 0.02), Color(0.03, 0.0, 0.0), 0.0],
	own = [Color.WHITE, Color(0.01, 0.01, 0.01), 0.0],
}

var kind := -1
var finish := 0
var next := []               ## [kind, finish] on its way.
var whirl := 1.0             ## 0 to 1 while one machine turns into another.
var yaw := 0.0
var open := 0.0
var swing := 0.0             ## How fast the lid moves.
var high := 0.0
var lift := 0.0              ## How fast it rises.
var squash := 0.0
var flight := 0.0            ## How long this leap takes, and how much of it is over.
var flown := 0.0
var turns := Vector2.ZERO    ## Somersaults and spins in this leap.
var burst := 0.0
var roof := 1.0              ## How high it may leap and still be seen.
var design: Dictionary
var body := Node3D.new()
var base := Node3D.new()
var lid := Node3D.new()
var reels: Array[Node3D] = []
var stick: Node3D
var paper := Paper.new()     ## Seen when the machine prints.
var mirrors := {}            ## Material -> the same one for the mirror image.
var skin := _pair("body")
var keys := Light.paint("body")
var glasses := {}
var _cell: Vector2           ## Its picture among those of the live screens.

func _init(tone: Color, cell: Vector2, live: Texture2D) -> void:
	_cell = cell
	add_child(body)
	body.add_child(base)
	body.add_child(lid)
	body.add_child(paper)
	for name_ in SCREENS:
		var look := _pair("glass")
		var ink: Color = tone.srgb_to_linear().lerp(Color.WHITE, 0.12) if name_ == "own" else SCREENS[name_][0]
		for it in [look, mirrors[look]]:
			it.set_shader_parameter("live", live)
			it.set_shader_parameter("ink", Light.rgb(ink))
			it.set_shader_parameter("paper", Light.rgb(SCREENS[name_][1]))
			it.set_shader_parameter("back", SCREENS[name_][2])
		glasses[name_] = look

func _pair(what: String) -> ShaderMaterial:
	var look := Light.paint(what)
	mirrors[look] = Light.paint(what, true)
	look.next_pass = mirrors[look]
	return look

func looks() -> Array:
	return mirrors.keys() + mirrors.values() + [keys] + paper.looks

func _plastics() -> Array:
	return [skin, mirrors[skin], keys]

func wear(kind_: int, finish_: int) -> void:
	kind = kind_
	finish = finish_
	design = Models.design(kind, finish)
	reels.clear()
	for group in [base, lid]:
		for it in group.get_children():
			group.remove_child(it)
			it.queue_free()
	for pair in [[base, "base"], [lid, "lid"]]:
		Light.solid(pair[0], design[pair[1]], skin)
		Light.solid(pair[0], design[pair[1] + "_keys"], keys)
	for it in design.screens:
		var pane := PlaneMesh.new()
		pane.size = it.size
		var look: ShaderMaterial = glasses[it.kind]
		Light.solid(lid if it.on == "lid" else base, pane, look).transform = it.place
		for each in [look, mirrors[look]]:
			each.set_shader_parameter("crop", Vector4(it.crop.position.x + _cell.x, it.crop.position.y + _cell.y, it.crop.size.x, it.crop.size.y))
	for at in design.reels:
		var reel := Light.solid(base, Models.reel(), skin)
		reel.position = at
		reels.append(reel)
	stick = Light.solid(base, Models.stick(), skin) if design.stick else null
	if stick:
		stick.position = design.stick
	lid.position = design.hinge
	paper.visible = design.mouth != null
	paper.out = 0.0
	if design.mouth:
		paper.position = design.mouth

func turn_into(kind_: int, finish_: int) -> void:
	if kind == -1:
		wear(kind_, finish_)
	elif [kind_, finish_] != ([kind, finish] if next.is_empty() else next):
		next = [kind_, finish_]
		whirl = 0.0

## `over` counts somersaults and `around` counts spins. Both are finished when it lands.
func leap(speed: float, over := 0.0, around := 0.0) -> void:
	if flown < flight and turns != Vector2.ZERO or high > 0.2 and speed < 5.0:
		return  # Nobody pushes an acrobat, and a hop needs the floor.
	lift = minf(maxf(lift, speed), sqrt(2 * FALL * maxf(0.0, roof - high)))
	if over or around:
		turns = Vector2(over, around)
		flight = (lift + sqrt(lift * lift + 2 * FALL * high)) / FALL
		flown = 0.0

## `want` is how far open the lid should be, `face` where it should look, `spot` where on the floor it should be.
func step(delta: float, want: float, face: float, spot: Vector2, arc: float, beat: float) -> void:
	delta = minf(delta, 0.05)
	if whirl < 1.0:
		whirl = minf(1.0, whirl + delta * 1.9)
		want = 0.0 if whirl < 0.6 else want
		if whirl >= 0.5 and next:
			wear(next[0], next[1])
			next = []
			open = 0.0
			swing = 0.0
	for k in 2:  # A stiff spring needs short steps.
		var t := delta / 2
		swing += ((want - open) * 150.0 - swing * 13.0) * t
		open += swing * t
		if open > 1.0 or open < 0.0:
			open = clampf(open, 0, 1)
			swing *= -0.28
	lift -= FALL * delta
	high += lift * delta
	flown += delta
	if high <= 0.0:
		if lift < -1.0:
			squash = minf(1.0, squash - lift * 0.10)
		high = 0.0
		lift = 0.0
	if flown >= flight:
		turns = Vector2.ZERO
	squash = lerpf(squash, 0.0, 1 - exp(-delta * 10))
	burst = minf(1.0, burst + delta * 2.2)
	yaw = lerp_angle(yaw, face, 1 - exp(-delta * 13))
	var part := clampf(flown / maxf(0.01, flight), 0, 1)
	part = part * part * (3 - 2 * part)
	var small: float = 1.0 if whirl >= 1.0 else maxf(0.03, pow(absf(1 - 2 * whirl), 0.55))
	small *= 1.0 - 0.22 * sin(PI * part) * absf(turns.x)  # It tucks itself in.
	var turn := yaw + TAU * (2 * whirl * whirl * (3 - 2 * whirl) + turns.y * part)
	var up := high + arc + 0.5 * sin(PI * whirl)
	position = Vector3(spot.x, up + WAIST, spot.y)
	basis = Basis(Vector3.UP, turn) * Basis(Vector3.RIGHT, TAU * turns.x * part) * Basis.from_scale(Vector3(1 + 0.07 * squash, 1 - 0.15 * squash, 1 + 0.07 * squash) * small * design.size)
	body.position.y = -WAIST / design.size / (1 - 0.15 * squash)
	lid.rotation.x = lerpf(design.shut, design.open, open)
	for reel in reels:
		reel.rotation.y = -beat * PI / 2
	if stick:
		stick.rotation = Vector3(0.3 * cos(PI * beat), 0, 0.38 * sin(PI * beat / 2)) * open

## Its shadow: half its width and depth, its turn and its height.
func shadow() -> Vector4:
	var small := basis.x.length()
	return Vector4(design.foot.x * small, design.foot.y * small, atan2(-basis.x.z, basis.x.x), position.y - WAIST) if visible else Vector4.ZERO

func shine(room: Transform3D, beat: float, now: Dictionary) -> void:
	var mouth: Vector3 = room * (body.global_transform * (design.hinge + Vector3(0, 0.8 * open, 0)))
	var glow: Array = SCREENS[design.screens[0].kind] if design.screens else SCREENS.led
	for it in _plastics():
		it.set_shader_parameter("mouth", mouth)
		it.set_shader_parameter("spill", Light.rgb(glow[0]) * (0.0 if glow[2] > 0.5 else 0.8) * now.power * open)
		it.set_shader_parameter("beat", beat)
		it.set_shader_parameter("power", now.power)
		it.set_shader_parameter("level", now.level)
	keys.set_shader_parameter("ripple", now.ripple)
	keys.set_shader_parameter("typing", now.typing)
	keys.set_shader_parameter("burst", burst if burst < 1.0 else 0.0)
	for it in design.screens:
		for each in [glasses[it.kind], mirrors[glasses[it.kind]]]:
			each.set_shader_parameter("power", now.power)
			each.set_shader_parameter("lamp", now.lamp)

## How much room it needs to either side.
func girth() -> float:
	return design.foot.x * design.size * 1.12 + 0.15

## The light its screen throws on the floor.
func glow() -> Vector3:
	return Light.rgb(SCREENS[design.screens[0].kind][0]) if design.screens else Vector3.ZERO

## A good line: the strip comes off.
func tear() -> void:
	paper.tear(transform * body.transform * paper.transform, signf(position.x))
