extends RefCounted
## Solemn things that rise behind the kittens, turning slowly: a ring of standing stones under the northern
## lights, the monolith from 2001 at the drop, a row of stone kitties from Easter Island on the rainbow road. Units are those of the
## theme's flat world: the screen is 10.8 high and the kittens' floor is near -5.

const FLOOR := -2.0            ## They stand on the horizon, behind the kittens' heads.
const SIZE := [1.2, 1.0, .95]
var rng := RandomNumberGenerator.new()
var things: Array[Node3D] = []
var heads: Array[Node3D] = []  ## The stone kitties, one by one, and how each one stands.
var stands: Array = []
var platform: Node3D
var karts: Array[Node3D] = []  ## Each one's four wheels.

const ORDER := [0, 4, 1, 3, 2]  ## Who takes off first, ends before middle.
const LIFT := 1.1
const EVERY := 1.25            ## Bars between take-offs.

func _init(world: Node3D) -> void:
	rng.seed = 2001
	var sun := OmniLight3D.new()
	sun.position = Vector3(-7, 3, 6)
	sun.omni_range = 30
	sun.light_energy = 2.2
	sun.light_color = Color(1, .85, .65)
	world.add_child(sun)
	var rim := OmniLight3D.new()
	rim.position = Vector3(8, 1, -3)
	rim.omni_range = 30
	rim.light_energy = 4.0
	rim.light_color = Color(.35, .7, 1)
	world.add_child(rim)
	var front := OmniLight3D.new()
	front.position = Vector3(0, -1, 7)
	front.omni_range = 22
	front.light_energy = 1.6
	front.light_color = Color(1, .9, .95)
	world.add_child(front)
	for thing in [_stones(), _obelisk(), _cat()]:
		thing.visible = false
		world.add_child(thing)
		things.append(thing)

## How far up each one is, from 0 to 1, in the order above.
func pose(up: Array, bar: float, clock: float, thump: float) -> void:
	for k in things.size():
		var u: float = up[k]
		var it := things[k]
		it.visible = u > .001
		if not it.visible:
			continue
		var rise := u if k < 2 else 1 - pow(1 - u, 3)
		it.position.y = FLOOR - [0.0, 0.0, 1.3][k] - 10.0 * (1 - rise)      # The statues' faces stay under the words.
		# It grinds its way up out of the ground.
		it.position.x = sin(clock * 47) * .06 * (1 - u) * float(u < .98 and k != 1)      # The slab is silent and smooth.
		it.position.z = -1.5
		# The statues sway only a little: their faces are the point.
		it.rotation.y = [bar * .55, .3 * sin(bar * .5), .22 * sin(bar * .9)][k]
		it.scale = Vector3.ONE * SIZE[k] * (1 if k == 1 else 1 + .025 * thump)

func _picture(name_: String) -> ImageTexture:
	var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/kittens/stone/%s.webp" % name_))
	image.generate_mipmaps()
	return ImageTexture.create_from_image(image)

func _rock(kind: String, tint: Color, tile := .35) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_texture = _picture(kind)
	m.albedo_color = tint
	m.normal_enabled = true
	m.normal_texture = _picture(kind + "_normal")
	m.normal_scale = 1.6
	m.roughness = .92
	m.uv1_triplanar = true
	m.uv1_scale = Vector3.ONE * tile
	return m

## A block or a boulder with a weathered surface: every point pushed about by noise.
func _rough(shape: PrimitiveMesh, amount: float, material: Material) -> MeshInstance3D:
	var noise := FastNoiseLite.new()
	noise.seed = rng.randi()
	noise.frequency = .9
	noise.fractal_octaves = 4
	var arrays := shape.get_mesh_arrays()
	var points: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	for i in points.size():
		var p := points[i]
		points[i] = p + p.normalized() * noise.get_noise_3dv(p * 1.3) * amount
	arrays[Mesh.ARRAY_VERTEX] = points
	var rough := ArrayMesh.new()
	rough.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var st := SurfaceTool.new()
	st.create_from(rough, 0)
	st.generate_normals()
	st.generate_tangents()
	var it := MeshInstance3D.new()
	it.mesh = st.commit()
	it.material_override = material
	return it

func _block(size: Vector3, amount: float, material: Material) -> MeshInstance3D:
	var box := BoxMesh.new()
	box.size = size
	box.subdivide_width = 10
	box.subdivide_height = 16
	box.subdivide_depth = 8
	return _rough(box, amount, material)

func _put(parent: Node3D, it: Node3D, at: Vector3, turn := Vector3.ZERO) -> Node3D:
	it.position = at
	it.rotation = turn
	parent.add_child(it)
	return it

func _stones() -> Node3D:
	var root := Node3D.new()
	var ring := Node3D.new()
	root.add_child(ring)
	var grey := _rock("rock", Color(.95, .93, .88))
	var mossy := _rock("moss", Color(.9, .95, .85))
	# The ring of trilithons: two uprights and a lintel, six times round.
	for k in 6:
		var a := TAU * k / 6
		var out := Vector3(sin(a), 0, cos(a)) * 4.6
		var side := Vector3(cos(a), 0, -sin(a)) * .8
		var high := rng.randf_range(3.1, 3.9)
		for s in [-1.0, 1.0]:
			_put(ring, _block(Vector3(.85, high, .65), .16, grey), out + side * s + Vector3(0, high / 2, 0), Vector3(0, a, rng.randf_range(-.03, .03)))
		_put(ring, _block(Vector3(2.7, .6, .8), .14, grey), out + Vector3(0, high + .28, 0), Vector3(0, a, 0))
	# And the dolmen in the middle, which floats a little, as they do.
	for s in [Vector3(-1.1, 0, .5), Vector3(1.1, 0, .4), Vector3(0, 0, -.9)]:
		_put(root, _block(Vector3(.8, 3.6, .7), .2, mossy), s + Vector3(0, 1.8, 0), Vector3(0, s.x, -s.x * .08))
	_put(root, _block(Vector3(4.2, .9, 2.8), .35, mossy), Vector3(0, 4.4, 0), Vector3(.12, .3, -.07))
	return root

## The monolith from 2001: a flat black slab in the proportions 1 : 4 : 9, with nothing on it at all.
func _obelisk() -> Node3D:
	var root := Node3D.new()
	var slab := BoxMesh.new()
	slab.size = Vector3(3.2, 7.2, .8)
	var black := StandardMaterial3D.new()
	black.albedo_color = Color(.004, .004, .006)
	black.roughness = .22
	black.metallic_specular = .25
	var it := MeshInstance3D.new()
	it.mesh = slab
	it.material_override = black
	_put(root, it, Vector3(0, 3.6, 0))
	return root

## A solid built from rings, bottom to top. Each is [height, half width, depth in front, depth behind].
## Square-ish in section, as if cut from one block, then weathered.
func _loft(rings: Array, amount: float, material: Material, square := .55) -> MeshInstance3D:
	var noise := FastNoiseLite.new()
	noise.seed = rng.randi()
	noise.frequency = 1.1
	noise.fractal_octaves = 5
	const AROUND := 56
	const BETWEEN := 6
	var rows: Array = []
	for k in rings.size() - 1:
		for j in BETWEEN:
			var u := float(j) / BETWEEN
			var row := []
			for n in 4:
				row.append(lerpf(rings[k][n], rings[k + 1][n], u))
			rows.append(row)
	rows.append(rings[-1])
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	st.set_smooth_group(0)
	var points: Array[Vector3] = []
	for row in rows:
		for a in AROUND:
			var turn := TAU * a / AROUND
			var x: float = signf(sin(turn)) * pow(absf(sin(turn)), square) * float(row[1])
			var z: float = signf(cos(turn)) * pow(absf(cos(turn)), square) * float(row[2] if cos(turn) > 0 else row[3])
			var p := Vector3(x, row[0], z)
			points.append(p + Vector3(x, 0, z).normalized() * noise.get_noise_3dv(p * 1.4) * amount)
	for p in points:
		st.add_vertex(p)
	for r in rows.size() - 1:
		for a in AROUND:
			var i0 := r * AROUND + a
			var i1 := r * AROUND + (a + 1) % AROUND
			for index in [i0, i0 + AROUND, i1, i1, i0 + AROUND, i1 + AROUND]:
				st.add_index(index)
	# Close the top.
	var top := (rows.size() - 1) * AROUND
	for a in range(1, AROUND - 1):
		for index in [top, top + a + 1, top + a]:
			st.add_index(index)
	st.generate_normals()
	var it := MeshInstance3D.new()
	it.mesh = st.commit()
	it.material_override = material
	return it

## One stone kitty after the figures of Rapa Nui: a long head on a squat body, a brow that overhangs deep
## eyes, a long nose, pursed lips, a jutting chin, and a topknot of red stone between two ears.
func _moai(stone: Material, shade: Material, red: Material, pale: Material, eyes: bool) -> Node3D:
	var root := Node3D.new()
	# Belly and shoulders, with the arms hugging it and long fingers meeting.
	_put(root, _loft([[0.0, 1.25, .8, .8], [1.0, 1.15, .85, .8], [1.9, 1.45, .75, .75], [2.35, 1.1, .5, .6], [2.55, .7, .45, .5]], .09, stone), Vector3.ZERO)
	for side in [-1.0, 1.0]:
		_put(root, _block(Vector3(.32, 1.6, .4), .06, stone), Vector3(side * 1.2, 1.15, .55), Vector3(0, 0, side * .08))
		_put(root, _block(Vector3(.95, .2, .22), .03, stone), Vector3(side * .65, .42, .9), Vector3(0, side * -.15, side * .2))
	# The head: chin, cheeks, and a flat forehead. Its face is nearly a plane.
	_put(root, _loft([[2.3, .7, .95, .55], [2.75, .85, .98, .65], [3.4, .92, .72, .75], [4.3, 1.02, .66, .8], [4.9, 1.1, .72, .82], [5.7, 1.0, .62, .75]], .08, stone), Vector3.ZERO)
	# Eye sockets, sunk in shadow under the brow.
	for side in [-1.0, 1.0]:
		_put(root, _block(Vector3(.66, .42, .16), .03, shade), Vector3(side * .5, 4.5, .66))
		if eyes:
			_put(root, _block(Vector3(.46, .24, .1), .01, pale), Vector3(side * .48, 4.48, .73))
			_put(root, _block(Vector3(.11, .22, .08), .005, shade), Vector3(side * .46, 4.48, .79))
		# Long ears down the sides, and the cat's ears on top.
		_put(root, _loft([[0.0, .08, .1, .1], [.25, .16, .22, .2], [1.5, .13, .18, .16], [1.75, .08, .1, .1]], .04, stone), Vector3(side * 1.02, 3.0, -.05), Vector3(0, side * .2, side * .02))
		var ear := CylinderMesh.new()
		ear.top_radius = 0
		ear.bottom_radius = .55
		ear.height = 1.15
		ear.radial_segments = 4
		ear.rings = 6
		_put(root, _rough(ear, .07, stone), Vector3(side * .78, 6.05, .1), Vector3(0, PI / 4, -side * .22))
		# Whiskers, carved.
		for k in 3:
			_put(root, _block(Vector3(.62, .045, .06), .01, shade), Vector3(side * .68, 3.72 - k * .15, .78 - k * .01), Vector3(0, side * .35, side * (.14 - k * .13)))
	# The brow, one heavy shelf.
	_put(root, _loft([[0.0, 1.0, .12, .2], [.14, 1.12, .34, .2], [.42, 1.08, .24, .2]], .05, stone, .3), Vector3(0, 4.7, .68))
	# The nose: narrow at the bridge, long, with a broad flat end.
	_put(root, _loft([[0.0, .44, .36, .2], [.16, .4, .52, .2], [.45, .2, .4, .2], [1.35, .17, .14, .2]], .03, stone, .4), Vector3(0, 3.35, .7))
	# The little cat mouth and pursed lips.
	_put(root, _loft([[0.0, .34, .1, .1], [.11, .52, .2, .1], [.2, .46, .12, .1]], .02, stone, .5), Vector3(0, 2.92, .82))
	_put(root, _loft([[0.0, .4, .1, .1], [.1, .5, .18, .1], [.2, .3, .08, .1]], .02, stone, .5), Vector3(0, 3.15, .78))
	_put(root, _block(Vector3(.82, .045, .12), .008, shade), Vector3(0, 3.14, .93))
	# The topknot.
	_put(root, _loft([[0.0, .5, .5, .5], [.12, .68, .66, .66], [.7, .66, .62, .62], [.95, .34, .32, .32]], .09, red, .8), Vector3(0, 5.7, -.05))
	return root

## A platform of them, shoulder to shoulder, each turned its own way. The middle one has its eyes in.
func _cat() -> Node3D:
	var root := Node3D.new()
	var stone := _rock("rock", Color(.95, .88, .78), .45)
	var mossy := _rock("moss", Color(.8, .82, .7), .3)
	var shade := _rock("rock", Color(.16, .13, .12), .5)
	var red := _rock("rock", Color(.85, .34, .22), .6)
	var pale := _rock("rock", Color(1.6, 1.55, 1.4), .7)
	# A low sun of their own, from one side, so that brows, noses and lips throw shadows.
	var sun := DirectionalLight3D.new()
	sun.rotation = Vector3(-.6, -.85, 0)
	sun.light_color = Color(1, .82, .58)
	sun.light_energy = 1.9
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 40
	root.add_child(sun)
	platform = _put(root, _block(Vector3(17.5, 1.1, 2.6), .2, mossy), Vector3(0, -.35, 0))
	for k in 5:
		var it := _moai(stone, shade, red, pale, k == 2)
		var size: float = [.8, .93, 1.12, .9, .83][k]
		it.scale = Vector3.ONE * size
		_put(root, it, Vector3((k - 2) * 3.35, 0, .4 if k == 2 else -.2 * absf(k - 2)), Vector3(0, -(k - 2) * .16 + rng.randf_range(-.06, .06), rng.randf_range(-.025, .025)))
		heads.append(it)
		karts.append(_put(it, _kart(), Vector3.ZERO))
		stands.append([it.position, it.rotation, size])
	return root

## Four kart wheels, low on a stone kitty: the big pair behind, the small pair before, toed out to show their hubs.
## They hang where the herd hides them, so they are seen when the kittens jump.
func _kart() -> Node3D:
	var root := Node3D.new()
	root.visible = false
	var rubber := _paint(Color(.02, .02, .03), .0)
	var chrome := _paint(Color(.85, .87, .95), .25)
	var yellow := _paint(Color(1, .72, .08), .5)
	# Where, and how big.
	for at in [[Vector3(1.3, .05, .8), .55], [Vector3(1.5, .15, -.55), .66]]:
		for side in [-1.0, 1.0]:
			var wheel := Node3D.new()
			_put(root, wheel, at[0] * Vector3(side, 1, 1), Vector3(0, side * .6, 0))
			var turning := Node3D.new()
			wheel.add_child(turning)
			var r: float = at[1]
			_put(turning, _disc(r, .46, rubber), Vector3.ZERO, Vector3(0, 0, PI / 2))
			_put(turning, _disc(r * .62, .5, chrome), Vector3.ZERO, Vector3(0, 0, PI / 2))
			_put(turning, _disc(r * .2, .6, yellow), Vector3.ZERO, Vector3(0, 0, PI / 2))
			for k in 3:
				var spoke := BoxMesh.new()
				spoke.size = Vector3(.54, r * 1.15, r * .13)
				var it := MeshInstance3D.new()
				it.mesh = spoke
				it.material_override = yellow
				_put(turning, it, Vector3.ZERO, Vector3(PI * k / 3, 0, 0))
	return root

## A little of its own light, so that the colors read against the dark.
func _paint(color: Color, glow: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.roughness = .5
	m.emission_enabled = glow > 0
	m.emission = color
	m.emission_energy_multiplier = glow
	return m

func _disc(radius: float, wide: float, material: Material) -> MeshInstance3D:
	var disc := CylinderMesh.new()
	disc.top_radius = radius
	disc.bottom_radius = radius
	disc.height = wide
	disc.radial_segments = 24
	var it := MeshInstance3D.new()
	it.mesh = disc
	it.material_override = material
	return it

## On the rainbow road they are karts: wheels on and turning, and no platform under them. `dancing` says
## that `dance` has already placed the platform this frame.
func drive(on: bool, dancing: bool, clock: float) -> void:
	for kart in karts:
		kart.visible = on
		for wheel in kart.get_children():
			wheel.get_child(0).rotation.x = clock * 9.0
	if on:
		platform.visible = false
	elif not dancing:
		platform.visible = true

## When statue `k` leaves the ground.
static func takeoff(k: int, blast: float) -> float:
	return blast + ORDER.find(k) * EVERY

## How far statue `k` has turned about itself: fast from `spin`, coming to rest facing front from `sway`.
static func turned(bar: float, spin: float, sway: float) -> float:
	if bar < spin:
		return 0.0
	var fast := func(at: float) -> float:
		var u := at - spin
		return TAU * 3.0 * (u - .25 * (1.0 - exp(-u * 4.0)))
	if bar < sway:
		return fast.call(bar)
	var was: float = fast.call(sway)
	var rest := ceilf(was / TAU + .25) * TAU
	return lerpf(was, rest, sin(minf((bar - sway) / 1.0, 1.0) * PI / 2))

## Where statue `k` is at `bar`, in the world: its foot, its turn, its size, and how hard it burns.
## An empty list means it is standing at home.
static func flight(k: int, bar: float, blast: float, finale: float, home: Vector3, size: float) -> Array:
	if bar >= finale:
		# Far off, each on its own loop, nose first.
		var path := func(at: float) -> Vector3:
			var b := at - finale
			return Vector3(12.0 * sin(b * (.55 + .06 * k) + k * 1.9), 3.2 + 3.4 * sin(b * (.9 - .07 * k) + k * 2.6), -9.0 - .8 * k)
		var here: Vector3 = path.call(bar)
		var going: Vector3 = path.call(bar + .02) - here
		var tilt := atan2(-going.x, going.y)
		var scale_ := size * .52
		return [here - Basis(Vector3.BACK, tilt) * Vector3(0, 3.0 * scale_, 0), Vector3(0, .35 * sin(bar * 2 + k), tilt), scale_, 1.0]
	var u := bar - takeoff(k, blast)
	if u < -.35:
		return []
	if u < 0:
		# Engines lit, straining on the pad.
		return [home + Vector3(sin(bar * 190) * .07, 0, 0), Vector3.ZERO, size, 1.0 + u / .35]
	var lean := (k - 2) * .045 * u * u
	return [home + Vector3(-lean * 3.0, 1.6 * u * u + .6 * u, 0), Vector3(0, 0, lean), size, 1.0]

## Turn the statues, sway them, and fly them. Returns [k, foot, tilt, size, throttle] of each that burns.
func dance(bar: float, spin: float, sway: float, blast: float, finale: float) -> Array:
	var root := things[2]
	var burning := []
	if bar < spin:
		platform.visible = true
		for k in heads.size():
			heads[k].position = stands[k][0]
			heads[k].rotation = stands[k][1]
			heads[k].scale = Vector3.ONE * stands[k][2]
			heads[k].visible = true
		return burning
	root.visible = true
	root.position = Vector3(0, FLOOR - 1.3 + LIFT * clampf(bar - spin, 0, 1), -1.5)  # Up, to be seen at it.
	root.rotation = Vector3.ZERO
	root.scale = Vector3.ONE * SIZE[2]
	platform.visible = bar < finale
	var turn := turned(bar, spin, sway)
	var rock := .13 * sin((bar - sway) * PI) * clampf(bar - sway - .5, 0, 1)
	for k in heads.size():
		var home: Vector3 = stands[k][0]
		var size: float = stands[k][2]
		var world := root.position + home * SIZE[2]
		var fly := flight(k, bar, blast, finale, world, size * SIZE[2])
		var it := heads[k]
		if fly.is_empty():
			it.position = home
			it.rotation = stands[k][1] + Vector3(0, turn, rock)
			it.scale = Vector3.ONE * size
			it.visible = true
			continue
		it.position = (fly[0] - root.position) / SIZE[2]
		it.rotation = fly[1]
		it.scale = Vector3.ONE * fly[2] / SIZE[2]
		it.visible = fly[0].y < 16.0
		burning.append([k, fly[0], fly[1].z, fly[2], fly[3]])
	return burning
