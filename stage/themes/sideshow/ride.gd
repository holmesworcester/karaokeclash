extends Node3D
## The car and the seven in it: a convertible at home, and in another city the car that city is known for (garage.gd).
## It goes round and round with its tail out: the nose looks into the
## circle, the front wheels point the way it slides, the body leans out of the turn, and every sixteen bars
## it swings its nose across and goes the other way.

const Car := preload("res://themes/sideshow/car.gd")
const Kitten := preload("res://themes/sideshow/kitten.gd")
const Smoke := preload("res://themes/sideshow/smoke.gd")
const Garage := preload("res://themes/sideshow/garage.gd")
const Theme_ := preload("res://core/theme.gd")
const TURN := 16.0          ## Bars one way before it goes the other.
const HANG := 0.66          ## How far the nose looks in from the way it goes, in radians.
const OWN := {plate = "9MEW510"}    ## The convertible.

var smoke: Smoke
var body := Node3D.new()    ## What leans.
var paint: ShaderMaterial
var fur: ShaderMaterial
var wheels: Array[Node3D] = []   ## Front left, front right, rear left, rear right.
var car := {}               ## Its numbers, as in Garage.KINDS, or {} for the convertible.
var within := false         ## Whether its city is seen from inside the car.
var long := 2.36            ## Half its length, and
var tall := 0.0             ## how much higher than the convertible its sill is.
var lamps := [Vector3(-0.66, 0.64, -2.22), Vector3(0.66, 0.64, -2.22)]
var pipes := [-0.6, 0.6]
var _suits := {}            ## Each car that was driven so far, with all its parts.
var _discs: Array[MeshInstance3D] = []
var _helm: MeshInstance3D
var _litter: MultiMeshInstance3D
var _charm: MeshInstance3D  ## What hangs from the mirror.
var _fine := true
var _real := 0
var _puddle := 0
var _font: Font
var _tracks := [0.83, 0.83]
var angle := 0.6            ## Where it is on its circle.
var pace := 0.0             ## How fast, in radians a second.
var side := 1.0             ## Which way round: 1 or -1, and what is between.
var facing := Vector3.FORWARD
var going := Vector3.ZERO   ## Metres in a second.
var gas := 0.0              ## 0 to 1.
var kick := 0.0             ## A word has just landed.
var pop := 0.0              ## Fire at the pipes.
var _roll := 0.0
var _roll_speed := 0.0
var _pitch := 0.0
var _spin := [0.0, 0.0]
var _last: Array = [null, null]
var _owed := 0.0
var _spun := 0.0
var _dice := RandomNumberGenerator.new()

func _init(with: Smoke, font: Font, real: int, puddle: int) -> void:
	smoke = with
	_font = font
	_real = real
	_puddle = puddle
	fur = Kitten.look()
	add_child(body)
	dress({})

## Everybody gets into this car: {kind, plate, paint, second} of a city, or {} for the convertible.
func dress(order: Dictionary) -> void:
	var key := _ready_(order)
	for it in _suits.values():
		for part in [it.shell] + it.wheels:
			part.visible = it == _suits[key]
	var now: Dictionary = _suits[key]
	paint = now.paint
	wheels = now.wheels
	_discs = now.discs
	_helm = now.helm
	_litter = now.litter
	_charm = now.charm
	car = now.car
	within = order.get("inside", false)
	long = car.half.y if car else 2.36
	tall = Garage.belt(car) - 0.93 if car else 0.0
	lamps = now.lamps
	pipes = car.pipes if car else [-0.6, 0.6]
	_tracks = [-wheels[2].position.x, wheels[3].position.x]
	_last = [null, null]
	fuss(_fine)

## Builds a car before it is needed, in two steps: its shape on another core, and then the rest. True if that took time.
func coming(order: Dictionary) -> bool:
	var had := _suits.size()
	if Garage.KINDS.has(order.get("kind", "")) and not Garage.ahead(order.kind):
		return false
	_ready_(order)
	return _suits.size() > had

## Where the cabin is now, leaning as the car leans.
func seat() -> Transform3D:
	return transform * body.transform

## The cameras that ride along in this car, if its city is seen from within.
func inside(t := 0.0) -> Dictionary:
	return Garage.inside(car, t) if within and car.has("roof") else {}

func _ready_(order: Dictionary) -> String:
	var kind: String = order.get("kind", "") if Garage.KINDS.has(order.get("kind", "")) else ""
	var key := "%s %s" % [kind, order]
	if not _suits.has(key):
		_suits[key] = _local(kind, order) if kind else _convertible()
		_suits[key].shell.visible = false
		for hub in _suits[key].wheels:
			hub.visible = false
	return key

func _convertible() -> Dictionary:
	var it := {shell = Node3D.new(), wheels = [] as Array[Node3D], discs = [] as Array[MeshInstance3D], charm = null, car = {}, paint = Car.look("convertible"), lamps = [Vector3(-0.66, 0.64, -2.22), Vector3(0.66, 0.64, -2.22)]}
	body.add_child(it.shell)
	it.shell.add_child(_solid(Car.convertible(), it.paint))
	_glazed(it.shell, Car.windscreen(), _glass(), Transform3D.IDENTITY)
	it.helm = _solid(Car.helm(), it.paint)
	it.helm.position = Vector3(-0.36, 0.925, -0.20)
	it.shell.add_child(it.helm)
	_wheels(it, Car.wheel(Color(0.96, 0.92, 0.84)).mesh(), Color(1.0, 0.72, 0.05), Vector2(-1.42, 1.36), [0.835, 0.835], Car.ROLLS)
	_number(it.shell, OWN.plate, Vector3(0, 0.615, 2.262), Color(0.93, 0.94, 0.96), Color(0.03, 0.08, 0.36))
	# Who is in it: [where, coat, what it has, what its paws do, size, which way it looks]
	var crew := []
	for one in [
		[Vector3(-0.365, 0.605, 0.21), 1, Kitten.HAS_SHADES, Kitten.DRIVE, 0.98, 0.0],                    # Ginger drives.
		[Vector3(0.375, 0.605, 0.20), 2, Kitten.HAS_CHAIN, Kitten.CHEER, 0.94, -0.25],
		[Vector3(-0.375, 0.66, 0.96), 3, 0, Kitten.CHEER, 0.92, 0.3],
		[Vector3(0.375, 0.66, 0.96), 0, Kitten.HAS_HAT, Kitten.CHEER, 0.92, -0.35],
		[Vector3(-0.50, 1.045, 1.55), 4, 0, Kitten.CHEER, 0.92, 0.55],
		[Vector3(0.0, 1.055, 1.62), 7, Kitten.HAS_SHADES + Kitten.HAS_CHAIN, Kitten.CHEER, 1.02, 0.0],
		[Vector3(0.50, 1.045, 1.55), 6, Kitten.HAS_PHONE, Kitten.FILM, 0.92, -0.6]]:
		crew.append([Transform3D(Basis(Vector3.UP, one[5]).scaled(Vector3.ONE * one[4]), one[0]), one[1], 0.07 + 0.131 * crew.size(), one[2], one[3]])
	_seat(it, crew)
	return it

func _local(kind: String, order: Dictionary) -> Dictionary:
	var what: Dictionary = Garage.KINDS[kind]
	var it := {shell = Node3D.new(), wheels = [] as Array[Node3D], discs = [] as Array[MeshInstance3D], charm = null, car = what, paint = Garage.look(kind, order)}
	body.add_child(it.shell)
	var made := Garage.make(kind)
	it.shell.add_child(_solid(made[0], it.paint))
	if made[1]:
		_glazed(it.shell, made[1], Garage.look(kind, order, true), Transform3D.IDENTITY)
	elif what.get("open", false):
		_glazed(it.shell, Car.windscreen(), _glass(), Garage.screen(what))
	it.helm = _solid(Car.helm(), it.paint)
	it.helm.position = Garage.places(what).helm
	it.shell.add_child(it.helm)
	_wheels(it, Garage.wheel(kind), Color(0.45, 0.45, 0.48), what.axles, [Garage.track(what, false), Garage.track(what, true)], what.roll)
	var hanging := Garage.charm(what)
	if hanging:
		it.charm = _solid(hanging, it.paint)
		it.charm.position = Garage.hook(what)
		it.shell.add_child(it.charm)
	if order.has("plate"):
		var high: float = clampf(what.bumper[0] + 0.155, 0.0, 9.0)
		_number(it.shell, order.plate, Garage.face(what, 0, high, 1) + Vector3(0, 0, 0.016), Color.html(order.get("plate_color", "#eef0f2")), Color.html(order.get("plate_ink", "#0a0a0c")), order.get("plate_wide", 0.46))
	if "tofu" in what.get("extras", []):       # A shop's name on its door, as delivery cars have.
		for side in [-1.0, 1.0]:
			_letters(it.shell, "子猫とうふ店", 0.125, Vector3(side * (Car.flank(what, 0.66, 0.0) + 0.004), 0.655, 0.02), Vector3(0, side * PI / 2, 0), Color(0.01, 0.01, 0.012))
	if "taxi" in what.get("extras", []):
		var top: Vector3 = what.roof[1] + Vector3(0, what.roof[0].y + 0.115, (what.roof[2] - what.roof[3]) / 2)
		for side in [-1.0, 1.0]:
			_letters(it.shell, "TAXI", 0.098, top + Vector3(0, 0, side * 0.064), Vector3(0, 0.0 if side > 0 else PI, 0), Color(0.02, 0.015, 0.01))
	_seat(it, Garage.crew(what))
	var first: Array = what.get("lamps", [[0.60, 0.89]])[0]
	it.lamps = []
	for side in [-1.0, 1.0]:
		it.lamps.append(Vector3(side * first[0], first[1], Garage.face(what, first[0], minf(first[1], 0.9), -1).z - 0.04))
	return it

func _seat(it: Dictionary, crew: Array) -> void:
	it.litter = Kitten.litter(Kitten.mesh(9, 9), fur, crew, _real)
	it.shell.add_child(it.litter)
	it.shell.add_child(Kitten.litter(Kitten.mesh(3, 5), fur, crew, _puddle))

func _wheels(it: Dictionary, disc: ArrayMesh, shoe: Color, axles: Vector2, track: Array, roll: float) -> void:
	var clamp_: ArrayMesh = Car.brake_shoe(shoe).mesh()
	for k in 4:
		var left := k % 2 == 0
		var hub := Node3D.new()
		hub.position = Vector3(track[k / 2] * (-1.0 if left else 1.0), roll, axles[k / 2])
		add_child(hub)
		var turned := Node3D.new()
		turned.rotation.y = PI if left else 0.0
		turned.scale = Vector3.ONE * roll / Car.ROLLS
		hub.add_child(turned)
		var wheel := _solid(disc, it.paint)
		turned.add_child(wheel)
		turned.add_child(_solid(clamp_, it.paint))
		it.wheels.append(hub)
		it.discs.append(wheel)

static func _glazed(where: Node3D, shape: Mesh, look: Material, at: Transform3D) -> void:
	var glass := MeshInstance3D.new()
	glass.mesh = shape
	glass.material_override = look
	glass.transform = at
	glass.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	where.add_child(glass)

## The plate at the back.
func _number(where: Node3D, text: String, at: Vector3, color: Color, ink: Color, wide := 0.33) -> void:
	var plate := _solid(BoxMesh.new(), _flat(color))
	plate.scale = Vector3(wide, 0.165 if wide < 0.4 else 0.115, 0.012)
	plate.position = at
	plate.rotation.x = 0.10
	where.add_child(plate)
	_letters(where, text, 0.091 if wide < 0.4 else 0.080, at + Vector3(0, -0.012 if wide < 0.4 else 0.0, 0.009), Vector3(0.10, 0, 0), ink, wide * 0.92)

## The first font that can write all of this as solid letters. The engine cannot fill every letter of every font.
static func writes(text: String, font: Font) -> Font:
	for it in [[font, "2"], [Theme_.face("DejaVuSans-Bold"), ""], [Theme_.face("DelaGothicOne"), "1"]]:
		var all := true
		for c in text:
			all = all and owns(it[0], c) and not it[1].contains(c)
		if all:
			return it[0]
	return font

## Whether a letter is the font's own, and not borrowed from another that this machine happens to have.
static func owns(font: Font, c: String) -> bool:
	return TextServerManager.get_primary_interface().font_has_char(font.get_rids()[0], c.unicode_at(0))

## `high` is how high the letters stand. They are squeezed to fit `room`.
func _letters(where: Node3D, text: String, high: float, at: Vector3, turn: Vector3, ink: Color, room := 9.0) -> void:
	var letters := TextMesh.new()
	letters.text = text
	letters.font = writes(text, _font)
	letters.font_size = 48
	letters.pixel_size = high / 48.0
	letters.depth = 0.004
	var it := _solid(letters, _flat(ink))
	var wide := letters.get_aabb().size.x
	it.position = at
	it.rotation = turn
	it.scale.x = minf(1.0, room / maxf(wide, 0.01))
	where.add_child(it)

static func _solid(shape: Mesh, look: Material) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = shape
	it.material_override = look
	return it

static func _flat(color: Color) -> StandardMaterial3D:
	var it := StandardMaterial3D.new()
	it.albedo_color = color
	it.roughness = 0.5
	it.emission_enabled = true
	it.emission = color * 0.25
	return it

static func _glass() -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = """shader_type spatial;
render_mode cull_disabled, depth_draw_never, blend_mix;
void fragment() {
	float edge = pow(1. - abs(dot(normalize(NORMAL), VIEW)), 3.);
	float band = smoothstep(.80, 1., UV2.y);
	ALBEDO = vec3(.01, .015, .02);
	ROUGHNESS = .02; METALLIC = .0; SPECULAR = 1.;
	ALPHA = clamp(.07 + .55 * edge + .55 * band, 0., .9);
}"""
	it.render_priority = 1
	return it

func fuss(fine: bool) -> void:
	_fine = fine
	_litter.multimesh.mesh = Kitten.mesh(9, 9) if fine else Kitten.mesh(5, 7)

## Another word is in: more gas, a cough of fire and a shove.
func shove(much: float, clock: float) -> void:
	kick = minf(1.0, kick + much)
	if much > 0.3:
		pop = 1.0
		for x in pipes:
			var at := body.global_transform * Vector3(x, 0.33, long - 0.06)
			var way := body.global_transform.basis * Vector3(0, 0.1, 1)
			for k in 3:   # A tongue of fire,
				smoke.spark(at, way * _dice.randf_range(2.0, 4.5), clock + 0.02 * k, 0.15, 2.0, 0.12, 3.0, 0.0, 0.05)
			for k in int(16 * much):   # and sparks out of it.
				smoke.spark(at + Vector3(_dice.randfn(), _dice.randfn(), _dice.randfn()) * 0.05, (way + Vector3(_dice.randfn(), _dice.randfn() + 0.5, _dice.randfn()) * 0.28) * _dice.randf_range(2.0, 7.5), clock + _dice.randf() * 0.08, _dice.randf_range(0.2, 0.7), 2.0, _dice.randf_range(0.008, 0.022), 2.0, 6.0, 0.035)

## `loud` is the room, `voice` the one who sings, both from 0 to 1. `rate` is bars in a second.
func step(delta: float, clock: float, bar: float, rate: float, loud: float, voice: float, beat_in: float) -> void:
	var playing := rate > 0
	var want := clampf(0.30 + 0.55 * loud + 0.35 * voice, 0.0, 1.0) if playing else 0.0
	gas = lerpf(gas, want, 1 - exp(-delta * 3.0))
	kick *= exp(-delta * 4.0)
	pop *= exp(-delta * 9.0)
	# One lap takes about a bar and a half, whatever the song, and longer while nobody sings.
	var speed: float = TAU * clampf(rate, 0.35, 0.62) / lerpf(2.5, 1.45, gas) if playing else 0.16
	pace = lerpf(pace, speed * (1.0 + 0.35 * kick), 1 - exp(-delta * 2.2))
	var turn := bar / TURN
	var way := 1.0 if posmod(floori(turn), 2) == 0 else -1.0
	var into := (turn - floorf(turn)) * TURN
	if into < 1.0 and playing and bar > 1.0:   # The nose comes across.
		way *= -cos(PI * into)
	side = lerpf(side, way, 1 - exp(-delta * 9.0))
	angle += pace * side * delta
	var wide := 3.35 + 0.75 * sin(bar * TAU / 13.0) + 0.5 * voice
	var mid := Vector3(cos(bar * TAU / 22.0), 0, sin(bar * TAU / 17.0)) * 1.25
	var out := Vector3(cos(angle), 0, sin(angle))
	var here := mid + out * wide
	going = going.lerp((here - position) / maxf(delta, 0.001), 1 - exp(-delta * 14.0)) if position != Vector3.ZERO else Vector3.ZERO
	position = here
	var hang := HANG + 0.12 * sin(bar * TAU / 5.0) + 0.22 * kick
	facing = (-out).rotated(Vector3.UP, side * (PI / 2 - hang))
	basis = Basis.looking_at(facing, Vector3.UP)
	# The body leans out, sits on its heels and shakes.
	var pull := clampf(pace * pace * wide * 0.0034, 0.0, 0.11) * side
	var shake := 0.012 * gas * sin(clock * 41.0) + 0.05 * kick * sin(clock * 24.0)
	_roll_speed += ((pull - _roll) * 85.0 - _roll_speed * 9.0) * delta
	_roll += _roll_speed * delta
	_pitch = lerpf(_pitch, 0.020 + 0.022 * gas + 0.03 * kick + 0.012 * beat_in, 1 - exp(-delta * 10.0))
	body.rotation = Vector3(_pitch, 0, _roll + shake * 0.4)
	if car.get("hops", false) and playing:       # A lowrider throws its nose up on the beat.
		body.rotation.x += 0.085 * beat_in * loud
	body.position.y = 0.035 * beat_in * gas + 0.010 * sin(clock * 47.0) * gas - 0.015
	# The front wheels point along the slide. The rear ones just spin.
	var spin := pace * side
	for k in 2:
		var hub := wheels[k]
		var slide := basis.inverse() * (going + Vector3.UP.cross(basis * hub.position) * -spin)
		var steer := clampf(atan2(-slide.x, -slide.z), -0.62, 0.62) if slide.length() > 0.4 else 0.0
		hub.rotation.y = lerp_angle(hub.rotation.y, steer, 1 - exp(-delta * 12.0))
		_spin[0] += clampf(-slide.z, -20, 20) / hub.position.y * delta / 2
	_spin[1] += (7.0 + 46.0 * gas + 20.0 * kick) * delta * (1.0 if playing else 0.05)
	for k in 4:
		_discs[k].rotation.x = _spin[k / 2] * (1.0 if k % 2 == 0 else -1.0)
	if _charm:
		_charm.rotation = Vector3(-_pitch * 2.0 + 0.10 * sin(clock * 5.3), 0.5 * sin(clock * 1.7), clampf(-pull * 7.0 + _roll_speed * 0.10, -1.1, 1.1) + 0.06 * sin(clock * 6.1))
	_helm.basis = Basis(Vector3.RIGHT, -0.42) * Basis(Vector3.BACK, wheels[0].rotation.y * 2.6)
	var toss := clampf(-pull * 8.0 + _roll_speed * 0.15, -0.9, 0.9)
	fur.set_shader_parameter("swing", Vector2(toss, wheels[0].rotation.y * 1.6))
	fur.set_shader_parameter("wind", clampf(pace * 0.6, 0, 1.2))
	paint.set_shader_parameter("brake", clampf(1.0 - gas + 0.8 * absf(side - way), 0, 1))
	_burn(delta, clock, playing)

## Smoke and rubber, from both rear wheels.
func _burn(delta: float, clock: float, playing: bool) -> void:
	for k in 2:
		var at := global_transform * Vector3(-_tracks[0] if k == 0 else _tracks[1], 0.0, wheels[2].position.z)
		if _last[k] != null and playing:
			var gone: float = at.distance_to(_last[k])
			if gone > 0.02 and gone < 2.0:
				smoke.skid(_last[k], at, 0.27, clampf(0.10 + 0.30 * gas + 0.3 * kick, 0, 0.6))
			if gone > 0.02:
				_last[k] = at
		else:
			_last[k] = at
	if not playing:
		return
	_owed += delta * (8.0 + 36.0 * gas * gas + 40.0 * kick)
	while _owed >= 1.0:
		_owed -= 1.0
		_spun += 1
		var left := int(_spun) % 2 == 0
		var at := global_transform * Vector3((-_tracks[0] if left else _tracks[1]) + _dice.randf_range(-0.12, 0.12), 0.10, wheels[2].position.z + 0.22)
		var way := basis * Vector3(_dice.randf_range(-0.5, 0.5), _dice.randf_range(0.2, 0.9), _dice.randf_range(1.6, 3.6)) + going * 0.30
		smoke.puff(at, way, clock - _dice.randf() * delta, _dice.randf_range(0.55, 0.95), _dice.randf_range(0.36, 0.62) * (0.5 + 0.5 * gas))
