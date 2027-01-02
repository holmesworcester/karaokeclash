extends "res://core/theme.gd"
## A Bay Area sideshow, driven by kittens. There is one pit for everybody, in 3D, and every window looks at
## it through a camera of its own. The neon under the car has the color of whoever's window it is seen in.

const Kitten := preload("res://themes/sideshow/kitten.gd")
const Lot := preload("res://themes/sideshow/lot.gd")
const Smoke := preload("res://themes/sideshow/smoke.gd")
const Ride := preload("res://themes/sideshow/ride.gd")
const Ring := preload("res://themes/sideshow/ring.gd")
const Eye := preload("res://themes/sideshow/eye.gd")
const Cities := preload("res://themes/sideshow/cities.gd")
const Town := preload("res://themes/sideshow/town.gd")
const Street := preload("res://themes/sideshow/street.gd")
const Hills := preload("res://themes/sideshow/hills.gd")
const GREEN := Color(0.0, 0.33, 0.20)       ## Of a freeway sign.
const INK := Color(0.025, 0.012, 0.035)
const PIT := 1               ## Seen by every camera, and
const ROAD := 2              ## what the ones under the ground leave out.
const REAL := 4              ## Kittens with all their hairs, and
const GLASS := 8             ## the simpler ones that puddles show.

var text := Lyrics.new(face("BarlowCondensed"))
var sunny := false           ## It is afternoon here, not night.
var world := World3D.new()
var theatre := SubViewport.new()
var set_ := Node3D.new()
var smoke: Smoke
var ride: Ride
var ring: Ring
var ground: ShaderMaterial
var town: ShaderMaterial
var facades: ShaderMaterial  ## For cities shown as they stand.
var _far_glows: Array = []   ## [index, place, color] of the lamps along the four streets out of the pit.
var beams: Array[ShaderMaterial] = []
var search: MeshInstance3D   ## The searchlight, and
var chopper: Node3D          ## who holds it.
var spot: SpotLight3D
var train: MeshInstance3D
var plain := Environment.new()
var _arrivals := 0
var views := {}              ## Lane -> its window: two pictures, two cameras and who holds them.
var screens: Control
var over: Control
var loud := 0.0
var voice := 0.0
var bright := 0.0
var joy := 0.0
var shells: Array = []       ## Fireworks still to go up: [when, where, hue, size].
var _lamps: Array = []
var _shafts: Array = []      ## The beams of the car's own lamps.
var home := Node3D.new()     ## What is only in Oakland.
var cities := Cities.all()
var towns := {}              ## Slug -> its city, built.
var city := ""               ## Where the pit is now.
var tour: Array = []         ## [bar, slug] for every city the song names.
var _sheets := ""
var cities_override := ""    ## For the still camera in tools.
var _tired := 0.0
var _was_single := false
var _single_tone := Color(0.25, 0.55, 1.0)

func _ready() -> void:
	big_face = "BarlowCondensed"
	text.gap = 0.06
	theatre.world_3d = world
	theatre.render_target_update_mode = SubViewport.UPDATE_DISABLED
	theatre.size = Vector2i(2, 2)
	add_child(theatre)
	theatre.add_child(set_)
	_light()
	_build()
	screens = sheet(-10, _show)
	over = sheet(5, _over)
	words_on_top()

func _light() -> void:
	var sky := Lot.sky()
	for air in [plain, Environment.new()]:
		air.background_mode = Environment.BG_SKY
		air.sky = sky
		air.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		air.ambient_light_energy = 0.8
		air.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
		if air == plain:
			continue
		air.tonemap_mode = Environment.TONE_MAPPER_ACES
		air.tonemap_exposure = 1.0
		air.tonemap_white = 5.0
		air.glow_enabled = true
		for k in 7:
			air.set_glow_level(k, [0.0, 0.8, 1.0, 0.7, 0.4, 0.0, 0.0][k])
		air.glow_intensity = 0.55
		air.glow_bloom = 0.0
		air.glow_hdr_threshold = 0.95
		air.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
		var it := WorldEnvironment.new()
		it.environment = air
		set_.add_child(it)
		set_.set_meta("air", air)
	# Real lamps for what shines. The rest works its light out by itself.
	for lamp in Lot.LAMPS:
		var it := OmniLight3D.new()
		it.position = lamp * 0.82 + Vector3(0, 8.6, 0)
		it.light_color = Color(1.0, 0.56, 0.20)
		it.light_energy = 5.0
		it.omni_range = 26
		it.light_size = 0.4
		set_.add_child(it)
	spot = SpotLight3D.new()
	spot.light_color = Color(0.86, 0.93, 1.0)
	spot.spot_range = 60
	spot.spot_angle = 9
	spot.light_size = 0.5
	spot.spot_attenuation = 0.3
	set_.add_child(spot)

func _put(shape: Mesh, look: Material, layer := PIT) -> MeshInstance3D:
	var it := MeshInstance3D.new()
	it.mesh = shape
	it.material_override = look
	it.layers = layer
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	set_.add_child(it)
	return it

func _build() -> void:
	town = Lot.city_look()
	facades = Street.look_material()
	set_.add_child(home)
	_put(Lot.city(), town).reparent(home, false)
	train = _put(Lot.train(), town)
	train.reparent(home, false)
	ground = Lot.ground()
	var floor_ := PlaneMesh.new()
	floor_.size = Vector2(900, 900)
	_put(floor_, ground, ROAD)
	ring = Ring.new(REAL, GLASS)
	set_.add_child(ring)
	# Everything that glares: street lamps, two to each car, the car's own, and what is under it.
	var glows := []
	for lamp in Lot.LAMPS:
		glows.append([Transform3D(Basis.from_scale(Vector3.ONE * 3.4), lamp * 0.78 + Vector3(0, 8.8, 0)), Color(1.0, 0.52, 0.17, 0)])
	for k in range(1, 4):
		for side in [-1.0, 1.0]:
			var far: float = 13.6 + 26.0 * k
			for at_ in [Vector3(10.2 * side, 8.8, far), Vector3(-10.2 * side, 8.8, -far), Vector3(far, 8.8, 10.2 * side), Vector3(-far, 8.8, -10.2 * side)]:
				glows.append([Transform3D(Basis.from_scale(Vector3.ONE * 3.0), at_), Color(1.0, 0.52, 0.17, 0)])
	for lamp in ring.lamps:
		glows.append([lamp.scaled_local(Vector3.ONE * 1.7), Color(1.0, 0.90, 0.72, 1)])
	_lamps = [glows.size(), glows.size() + 1, glows.size() + 2]
	for k in 3:
		glows.append([Transform3D.IDENTITY, Color(0.80, 0.90, 1.0, 1)])
	for k in Lot.LAMPS.size() + 24:
		_far_glows.append([k, glows[k][0], glows[k][1]])
	smoke = Smoke.new(set_, glows)
	ground.set_shader_parameter("rubber", smoke.rubber.get_texture())
	ground.set_shader_parameter("reach", Smoke.REACH)
	var cloud = ground.get_shader_parameter("cloud")
	for look in smoke.looks:
		look.set_shader_parameter("cloud", cloud)
	ride = Ride.new(smoke, face("BarlowCondensed"), REAL, GLASS)
	set_.add_child(ride)
	# Beams in the haze.
	for k in ring.lamps.size() + 2:
		var mine: bool = k >= ring.lamps.size()
		if k < 2 or k == ring.lamps.size():
			var look := ShaderMaterial.new()
			look.shader = beams[0].shader if beams else Shader.new()
			if not beams:
				look.shader.code = Smoke.BEAM
			look.render_priority = 5
			look.set_shader_parameter("cloud", cloud)
			look.set_shader_parameter("color", Color(0.80, 0.90, 1.0) if mine else Color(1.0, 0.90, 0.72))
			beams.append(look)
		var beam := _put(Smoke.cone(1.7 if mine else 1.9), beams[2] if mine else beams[k % 2])
		var from: Transform3D = ring.lamps[k] if not mine else Transform3D(Basis.IDENTITY, Vector3(-0.66 if k % 2 else 0.66, 0.62, -2.25))
		var long := 6.5 if mine else 8.0
		beam.transform = from * Transform3D(Basis(Vector3.RIGHT, PI / 2 - 0.02).scaled_local(Vector3(1, long, 1)), Vector3(0, 0, -long / 2))
		if mine:
			beam.reparent(ride, false)
			_shafts.append(beam)
	var ray := ShaderMaterial.new()
	ray.shader = beams[0].shader
	ray.render_priority = 5
	ray.set_shader_parameter("cloud", cloud)
	ray.set_shader_parameter("color", Color(0.80, 0.90, 1.0))
	beams.append(ray)
	search = _put(Smoke.cone(1.0), ray)
	chopper = _chopper()
	set_.add_child(chopper)
	_signs()

## What is written on the walls.
func _signs() -> void:
	for it in [["PURRBUNE", "Anton", 5.4, Color(1.0, 0.10, 0.06), Vector3(-27, 57, -99.0), 0.0, 3.0],
			["PURRFECT LIQUORS", "Bungee", 1.25, Color(1.0, 0.16, 0.42), Vector3(-24.0, 8.4, -17.6), 0.0, 2.6],
			["TACOS EL GATO", "LilitaOne", 1.35, Color(1.0, 0.45, 0.04), Vector3(24.0, 8.2, -17.6), 0.0, 1.6],
			["24 HR CATNIP", "Bungee", 1.15, Color(0.05, 1.0, 0.42), Vector3(-17.6, 8.0, 24.0), PI / 2, 1.5],
			["SMOG CHECK", "Anton", 1.5, Color(0.08, 0.42, 1.0), Vector3(17.6, 8.2, 24.0), -PI / 2, 1.8],
			["KITTEN DONUTS", "LilitaOne", 1.45, Color(1.0, 0.16, 0.55), Vector3(24.0, 8.4, 17.6), PI, 1.7],
			["WASH & FLUFF", "LilitaOne", 1.35, Color(0.10, 0.78, 1.0), Vector3(-24.0, 8.2, 17.6), PI, 1.5]]:
		var sign_ := Lot.neon(it[0], face(it[1]), it[2], it[3], it[6])
		sign_.position = it[4]
		sign_.rotation.y = it[5]
		home.add_child(sign_)
	_poster()

## A hoarding on a roof, with the real kittens of the kitten chorus on it.
func _poster() -> void:
	var board := Node3D.new()
	board.position = Vector3(20.5, 14.4, -24.0)
	board.rotation.y = -0.62
	home.add_child(board)
	var look := func(color: Color, picture: Texture2D = null) -> StandardMaterial3D:
		var it := StandardMaterial3D.new()
		it.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		it.albedo_color = color
		if picture:
			it.albedo_texture = picture
			it.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
			it.alpha_scissor_threshold = 0.5
		return it
	var add := func(shape: Mesh, dress: Material, at_: Vector3) -> void:
		var it := MeshInstance3D.new()
		it.mesh = shape
		it.material_override = dress
		it.position = at_
		board.add_child(it)
	var frame := BoxMesh.new()
	frame.size = Vector3(11.4, 5.6, 0.3)
	add.call(frame, look.call(Color(0.06, 0.05, 0.06)), Vector3(0, 0, -0.2))
	var paper := QuadMesh.new()
	paper.size = Vector2(11, 5.2)
	add.call(paper, look.call(Color(0.86, 0.34, 0.52)), Vector3.ZERO)
	for leg in [-3.6, 3.6]:
		var post := BoxMesh.new()
		post.size = Vector3(0.3, 7, 0.3)
		add.call(post, look.call(Color(0.05, 0.04, 0.05)), Vector3(leg, -6.0, -0.3))
	for it in [["meow", -3.5, 4.4], ["sit", 3.3, 4.2]]:
		var cat := Image.load_from_file(ProjectSettings.globalize_path("res://themes/kittens/cats/%s.webp" % it[0]))
		cat.generate_mipmaps()
		var card := QuadMesh.new()
		card.size = Vector2(it[2] * cat.get_width() / cat.get_height(), it[2])
		add.call(card, look.call(Color(0.92, 0.88, 0.86), ImageTexture.create_from_image(cat)), Vector3(it[1], -0.35, 0.08))
	for line in [["GOT", 1.1, 1.15], ["MEOW?", 1.75, -0.45]]:
		var words := Lot.neon(line[0], face("Anton"), line[1], Color(1, 1, 0.96), 1.0)
		words.position = Vector3(-0.1, line[2], 0.12)
		board.add_child(words)

func _chopper() -> Node3D:
	var it := Node3D.new()
	var s := Lot.Solids.new()
	s.made_of = Lot.STEEL
	s.paint = Color(0.20, 0.22, 0.30)
	s.block(Vector3.ZERO, Vector3(0.9, 1.0, 1.9), 2.6, Basis.IDENTITY, 7)
	s.pipe(PackedVector3Array([Vector3(0, 0.3, 1.4), Vector3(0, 0.55, 5.6)]), [0.42, 0.14], 8)
	s.block(Vector3(0, 1.0, 5.6), Vector3(0.06, 0.8, 0.4), 6, Basis.IDENTITY, 2)
	s.block(Vector3(0, 1.35, 0), Vector3(0.12, 0.35, 0.12), 6, Basis.IDENTITY, 2)
	for side in [-0.9, 0.9]:
		s.pipe(PackedVector3Array([Vector3(side, -1.35, -1.6), Vector3(side, -1.35, 1.5)]), 0.06, 5)
	Lot._lamp(s, Vector3(-0.95, 0, 0), 0.14, Color(1, 0.05, 0.04), 6)
	Lot._lamp(s, Vector3(0.95, 0, 0), 0.14, Color(0.05, 1, 0.3), 6)
	Lot._lamp(s, Vector3(0, -1.0, -1.2), 0.32, Color(0.85, 0.94, 1), 8)
	var hull := MeshInstance3D.new()
	hull.mesh = s.mesh()
	hull.material_override = town
	it.add_child(hull)
	var blades := MeshInstance3D.new()
	var bar := BoxMesh.new()
	bar.size = Vector3(10.4, 0.04, 0.30)
	blades.mesh = bar
	blades.position.y = 1.7
	blades.material_override = Ride._flat(Color(0.05, 0.05, 0.06))
	it.add_child(blades)
	it.set_meta("blades", blades)
	return it

# The windows

func _single() -> bool:
	return stage != null and stage.extra and rects.size() > 1

func arranged() -> void:
	_sync_views()

func _sync_views() -> void:
	_was_single = _single()
	var want: Array = [0] if _was_single else rects.keys()
	for i in views.keys():
		if not want.has(i):
			views[i].view.queue_free()
			views.erase(i)
	for i in want:
		if not views.has(i):
			views[i] = _view(i)
	_sizes()

func _view(i: int) -> Dictionary:
	var it := {who = Eye.new(), lit = 0.0}
	for part in [["view", "eye"], ["mirror", "under"]]:
		var view := SubViewport.new()
		view.world_3d = world
		view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		view.positional_shadow_atlas_size = 0
		var eye := Camera3D.new()
		view.add_child(eye)
		eye.current = true
		it[part[0]] = view
		it[part[1]] = eye
	it.eye.cull_mask = PIT | ROAD | REAL
	it.under.cull_mask = PIT | GLASS
	it.under.environment = plain
	it.view.add_child(it.mirror)     # A child is drawn before its parent.
	add_child(it.view)
	for view in [it.view, it.mirror]:
		RenderingServer.viewport_set_measure_render_time(view.get_viewport_rid(), true)
	_point(it.who)
	it.who.cut(stage.bar, i + 1, false, _others(i))
	ground.set_shader_parameter("mirror%d" % i, it.mirror.get_texture())
	return it

## The cameras of the other windows.
func _others(but: int) -> Array:
	return views.keys().filter(func(i): return i != but).map(func(i): return views[i].who)

func ease_off(to: int) -> void:
	super(to)
	_sizes()

## Smaller pictures, fewer hairs and in the end no mirror, when the GPU is needed elsewhere.
func _sizes() -> void:
	var level_ := level
	var one := _single()
	var cams := 1 if one else rects.size()
	if ring:
		ring.fuss(mini(4, level_ + int(cams > 2)))
		ride.fuss(level_ < 2 and cams < 3)
	(set_.get_meta("air") as Environment).glow_enabled = level_ < 3
	ground.set_shader_parameter("glass", 1.0 if level_ < 3 else 0.0)
	for i in views:
		var it: Dictionary = views[i]
		var size: Vector2 = stage.size if one else rects[i].size
		it.view.size = Vector2i((size * [1.0, 0.85, 0.72, 0.60, 0.50][level_]).max(Vector2(16, 16)))
		it.view.msaa_3d = Viewport.MSAA_4X if level_ == 0 else Viewport.MSAA_2X if level_ < 3 else Viewport.MSAA_DISABLED
		it.mirror.size = Vector2i((size * [0.6, 0.45, 0.35, 0.1, 0.1][level_]).max(Vector2(16, 16)))
		it.mirror.render_target_update_mode = SubViewport.UPDATE_ALWAYS if level_ < 3 else SubViewport.UPDATE_DISABLED

func new_song() -> void:
	joy = 0.0
	shells.clear()
	_sheets = ""
	for i in views:
		views[i].who.cut(stage.bar, i + 1, false, _others(i))

func tick(delta: float) -> void:
	if _single() != _was_single:
		_sync_views()
	var playing: bool = stage.rate > 0
	var hottest := 0.0
	var singing := 0.0
	var lead_mic := -1
	var lead_score := -1.0
	for i in rects:
		var lane = stage.lanes[i]
		var v: float = clampf(lane.voice.get("voice", 0.0) * 1.3, 0, 1) * lane.heat
		hottest = maxf(hottest, lane.heat)
		singing = maxf(singing, v)
		var sc: float = v + 0.15 * lane.heat
		if sc > lead_score:
			lead_score = sc
			lead_mic = i
	if lead_mic >= 0:
		_single_tone = _single_tone.lerp(stage.lanes[lead_mic].color, 1 - exp(-delta * 4.0))
	loud = lerpf(loud, hottest if playing else 0.0, 1 - exp(-delta * 2.5))
	voice = lerpf(voice, singing if playing else 0.0, 1 - exp(-delta * 9.0))
	joy *= exp(-delta * 1.1)
	bright = lerpf(bright, 0.55 + 0.45 * maxf(loud, joy), 1 - exp(-delta * 3.0))
	ride.step(delta, stage.clock, stage.bar, stage.rate, loud, voice, stage.pulse)
	ring.step(stage.clock, stage.beat, 0.25 + 0.75 * loud, playing)
	smoke.draw_rubber(playing)
	while shells and shells[0][0] <= stage.clock:
		var it: Array = shells.pop_front()
		smoke.firework(it[1], stage.clock, it[2], it[3])
	_travel()
	_sweep()
	_look_on(delta)
	_tell()
	_mind_the_gpu(delta)
	screens.queue_redraw()
	over.queue_redraw()

## The helicopter goes round above, and its light stays on the car while anybody sings.
func _sweep() -> void:
	var t: float = stage.clock
	var a := t * 0.11 + 1.0
	chopper.position = Vector3(cos(a) * 24, 27 + 1.2 * sin(t * 0.6), sin(a) * 24)
	chopper.rotation = Vector3(-0.10, -a, 0.12)
	chopper.get_meta("blades").rotation.y = t * 31.0
	var aim: Vector3 = ride.position.lerp(Vector3(sin(t * 0.5) * 3.0, 0, cos(t * 0.37) * 3.0), 0.5 * (1.0 - loud))
	var from := chopper.position + Vector3(0, -1.2, 0)
	var way := aim - from
	spot.look_at_from_position(from, aim, Vector3.UP)
	spot.light_energy = 14.0 * bright
	var turn := Basis(Quaternion(Vector3.DOWN, way.normalized()))
	search.transform = Transform3D(turn.scaled_local(Vector3(4.6, way.length(), 4.6)), from + way / 2)
	train.position = Vector3(Lot.RAIL, 8.6, fposmod(t * 24.0, 620.0) - 310.0)
	for k in 2:
		smoke.halo(_lamps[k], ride.global_transform * Transform3D(Basis.from_scale(Vector3.ONE * 1.25), ride.lamps[k]), Color(0.80, 0.90, 1.0, 1))
	smoke.halo(_lamps[2], Transform3D(spot.basis.scaled_local(Vector3.ONE * 5.0), from), Color(0.80, 0.90, 1.0, 1))

func _look_on(delta: float) -> void:
	var one := _single()
	for i in views:
		var it: Dictionary = views[i]
		var who: Eye = it.who
		var on: float
		var busy: bool
		var narrow: bool
		if one:
			on = voice if stage.rate > 0 else 0.0
			busy = loud > 0.6
			narrow = stage.size.aspect() < 1.1
		else:
			var lane = stage.lanes[i]
			on = clampf(lane.voice.get("voice", 0.0) * 1.3, 0, 1) * lane.heat if stage.rate > 0 else 0.0
			busy = lane.heat > 0.6
			narrow = rects[i].size.aspect() < 1.1
		it.lit = lerpf(it.lit, on, 1 - exp(-delta * 5.0))
		# On the bar line, when its time is up, and at once for whoever comes in.
		var in_bar := fposmod(stage.bar, 1.0)
		if stage.rate > 0 and (who.since > stage.bar or (in_bar < 0.12 and stage.bar - who.since >= who.long - 0.13)):
			who.cut(floorf(stage.bar), i + 1, busy, _others(i))
		who.follow(delta, stage.clock, stage.bar if stage.rate > 0 or stage.bar - who.since < 6 else who.since + 1.0, ride, it.lit, stage.pulse, ride.kick, narrow)
		who.aim(it.eye, it.under)

## Everything the shaders have to know in this frame.
func _tell() -> void:
	var eyes := []
	var tones := []
	var one := _single()
	for i in 4:
		var here: bool = views.has(i)
		var at_: Vector3 = views[i].who.at if here else Vector3.ZERO
		var c: Color = _single_tone if (one and i == 0) else stage.lanes[i].color
		var pure := Color.from_hsv(c.h, minf(1.0, c.s * 1.08), 1.0).srgb_to_linear()
		eyes.append(Vector4(at_.x, at_.y, at_.z, 1.0 if here else 0.0))
		tones.append(Vector4(pure.r, pure.g, pure.b, views[i].lit if here else 0.0))
	var car := Vector4(ride.position.x, 0, ride.position.z, bright)
	var nose := Vector4(ride.facing.x, ride.facing.z, 0.75 + 0.25 * loud, 0.75 + 0.35 * voice + 0.35 * stage.pulse * loud)
	var lamps: float = 0.70 + 0.20 * loud + 0.35 * stage.pulse * loud + 0.4 * joy
	var facts := {eyes = eyes, tones = tones, car = car, nose = nose, lamps = lamps, t = stage.clock, beat = stage.beat, heat = loud, voice = voice, pops = ride.pop, cheer = joy}
	var high: Array = towns[city].looks if _on_a_hill(city) else []
	for look in [ground, town, facades, ride.paint, ride.fur, ring.fur, ring.smooth] + smoke.looks + beams + high:
		for key in facts:
			look.set_shader_parameter(key, facts[key])
	for look in [ring.fur, ring.smooth]:
		look.set_shader_parameter("hop", (0.35 + 0.65 * maxf(loud, joy)) if stage.rate > 0 else 0.001)
	for k in ring.looks.size():
		ring.looks[k].set_shader_parameter("shine", 0.55 + 0.30 * loud + 0.35 * stage.pulse * loud)
	ride.paint.set_shader_parameter("shine", 0.9 + 0.3 * voice)
	ride.paint.set_shader_parameter("neon", Vector3(tones[0].x, tones[0].y, tones[0].z))
	var cars := []
	for k in ring.spots.size():
		var where: Transform3D = ring.spots[k][0]
		var way := -where.basis.z
		cars.append(Vector4(where.origin.x + way.x * 1.2, where.origin.z + way.z * 1.2, atan2(way.z, way.x), 0.55 * lamps))
	ground.set_shader_parameter("ring", cars)
	for k in beams.size():
		beams[k].set_shader_parameter("power", [0.075 * lamps * (1.0 + 0.5 * stage.pulse * loud), 0.075 * lamps, 0.11, 0.055 + 0.045 * bright][k])

## The governor only sees what the main picture costs, so it is told about these.
func _mind_the_gpu(delta: float) -> void:
	_tired += delta
	if _tired < 1.0 or stage.governor.fixed:
		return
	var took := 0.0
	for it in views.values():
		took += RenderingServer.viewport_get_measured_render_time_gpu(it.view.get_viewport_rid())
		if level < 3:
			took += RenderingServer.viewport_get_measured_render_time_gpu(it.mirror.get_viewport_rid())
	if took > stage.governor.budget() * 1.5:
		_tired = -1.5
		stage.governor.step_down()
	else:
		_tired = 0.0

func on_beat(_beat: int) -> void:
	pass

func landed(lane: Lane, mark: Dictionary) -> void:
	match mark.kind:
		0:
			ride.shove(0.28 + 0.16 * mark.grade, stage.clock)
			joy = minf(1.0, joy + 0.10)
		1:
			joy = minf(1.0, joy + 0.12)
		2:
			ride.shove(0.8, stage.clock)
			joy = minf(1.0, joy + 0.4)
		3:
			# A line sung well: over the roofs behind the car, where this window looks.
			joy = 1.0
			ride.shove(0.9, stage.clock)
			var src_view = views.get(lane.index, views.get(0, null))
			var who: Eye = src_view.who if src_view != null else null
			var way := Vector3(who.goal.x - who.at.x, 0, who.goal.z - who.at.z).normalized() if who else Vector3.FORWARD
			for k in 1 + mark.grade:
				var side := way.cross(Vector3.UP) * randf_range(-26, 26)
				shells.append([stage.clock + 0.22 * k, way * 62 + side + Vector3(0, randf_range(24, 38), 0), randf(), randf_range(20, 28)])

# The tour

## The city the desk was told to stay in (KARAOKE_CITY or --city), else the one the title names.
func _home_city() -> String:
	var asked := _asked_city()
	return asked if asked else Cities.named(cities, stage.song.title)

func _asked_city() -> String:
	if cities_override:
		return cities_override
	var asked := OS.get_environment("KARAOKE_CITY")
	for word in OS.get_cmdline_user_args():
		if word.begins_with("--city="):
			asked = word.trim_prefix("--city=")
	return asked if cities.has(asked) else ""

func _travel() -> void:
	var sheets := "%s %s" % [stage.song.id, stage.lanes.map(func(l): return l.pages)]
	if sheets != _sheets:
		_sheets = sheets
		tour = Cities.timeline(cities, stage.lanes.map(func(l): return l.lines))
	var want := Cities.spot(cities, Cities.at(tour, stage.bar, _home_city()), _asked_city())
	if want and cities[want].has("spot_of") and not _on_a_hill(want):     # It has no made landmarks of its own.
		want = cities[want].spot_of
	# Build the others one at a time before they are needed, so that no cut has to wait.
	if Cities.is_tour(tour):
		for it in tour:
			var next := Cities.spot(cities, it[1], _asked_city())
			if not towns.has(next) and next != want:
				_town(next)
				break
			if ride.coming(cities[next].get("car", {})):
				break
	if want != city:
		_go(want)

## Whether this city is shown as it stands, from its street map: it is, if there is one, unless the desk or
## the stage asks for "models", the close-up made landmarks.
func _as_it_stands(slug: String) -> bool:
	var asked := OS.get_environment("KARAOKE_CITY_LOOK")
	for word in OS.get_cmdline_user_args():
		if word.begins_with("--look="):
			asked = word.trim_prefix("--look=")
	return asked != "models" and cities[slug].has("street") and FileAccess.file_exists("%s/%s.street.json" % [Cities.DIR, slug])

## Whether this city is seen from a hill at its true shape.
func _on_a_hill(slug: String) -> bool:
	return not slug.is_empty() and _as_it_stands(slug) and cities[slug].has("hills") and FileAccess.file_exists("%s/%s.hills.json" % [Cities.DIR, slug])

func _town(slug: String) -> Node3D:
	if not towns.has(slug) and _on_a_hill(slug):
		var data = JSON.parse_string(FileAccess.get_file_as_string("%s/%s.hills.json" % [Cities.DIR, slug]))
		var lights := Image.load_from_file(ProjectSettings.globalize_path("%s/%s.lights.png" % [Cities.DIR, slug]))
		var fog := Image.load_from_file(ProjectSettings.globalize_path("%s/%s.fog.png" % [Cities.DIR, slug]))
		var it := Hills.new(cities[slug], data, lights, fog)
		if it.street:   # Downtown: the real buildings and roads round the pit.
			var map = JSON.parse_string(FileAccess.get_file_as_string("%s/%s.street.json" % [Cities.DIR, slug]))
			var near := Street.new(cities[slug], map if map is Dictionary else {}, town, facades, face)
			for child in near.get_children():
				child.layers = PIT
			it.add_child(near)
			var above := Image.load_from_file(ProjectSettings.globalize_path("%s/%s.roofs.png" % [Cities.DIR, slug]))
			above.generate_mipmaps()
			it.roofs = ImageTexture.create_from_image(above)
		it.visible = false
		set_.add_child(it)
		towns[slug] = it
	if not towns.has(slug):
		var real := _as_it_stands(slug)
		var map = JSON.parse_string(FileAccess.get_file_as_string("%s/%s.%s.json" % [Cities.DIR, slug, "street" if real else "map"]))
		if not map is Dictionary:
			map = {}
		var it: Node3D = Street.new(cities[slug], map, town, facades, face) if real else Town.new(cities[slug], map, town, face)
		for child in it.get_children():
			child.layers = PIT
		it.visible = false
		set_.add_child(it)
		towns[slug] = it
	return towns[slug]

func _go(slug: String) -> void:
	if city:
		towns[city].visible = false
	city = slug
	home.visible = city.is_empty()
	var spec: Dictionary = cities.get(city, {})
	if city:
		_town(city).visible = true
	ride.dress(spec.get("car", {}))
	for k in _shafts.size():
		_shafts[k].position = ride.lamps[k] + Vector3(0, -0.02, -_shafts[k].transform.basis.y.length() / 2)
	var sky: ShaderMaterial = plain.sky.sky_material
	var real := not city.is_empty() and _as_it_stands(city)
	var high := _on_a_hill(city)
	sunny = high
	var air: Dictionary = spec.street.get("sky", spec.get("sky", {})) if real else spec.get("sky", {})
	if high:
		air = spec.hills.get("sky", air)
	var low := Color.html(air.get("low", "#3f1c0d"))
	var mid := Color.html(air.get("mid", "#0e0816"))
	sky.set_shader_parameter("glow_low", Vector3(low.r, low.g, low.b))
	sky.set_shader_parameter("glow_mid", Vector3(mid.r, mid.g, mid.b))
	sky.set_shader_parameter("hills", 0.0 if city else 1.0)
	sky.set_shader_parameter("stars", 0.0 if high else 1.0)
	sky.set_shader_parameter("day", 1.0 if high else 0.0)
	ground.set_shader_parameter("marked", 0.0 if city and (real or not spec.get("crossing", false)) else 1.0)
	# On a hill the flat ground stops at the lookout, and the lamps of the streets that are not there go out.
	var lookout: bool = high and not towns[city].street
	ground.set_shader_parameter("edge", Hills.EDGE if lookout else Hills.LEVEL if high else 100000.0)
	var shade: Texture2D = towns[city].roofs if high else null
	for look in [ground, town, facades]:
		look.set_shader_parameter("day", 1.0 if high else 0.0)
		look.set_shader_parameter("roofs", shade)
		look.set_shader_parameter("shady", 2.0 * Hills.LEVEL + 80.0 if shade else 0.0)
	for lamp in _far_glows:
		smoke.halo(lamp[0], lamp[1].translated(Vector3(0, -5000 if high else 0, 0)), lamp[2])
	# Every singer arrives with a camera of their own. Who gets the postcard goes round.
	var order := views.keys()
	var there := []
	_arrivals += 1
	for n in order.size():
		var i: int = order[(n + _arrivals - 1) % order.size()]
		var who: Eye = views[i].who
		_point(who)
		if city:
			who.show_off(stage.bar, i + 1, there)
		else:
			who.cut(stage.bar, i + 1, false, there)
		there.append(who)

## Tells a camera what there is to look at from here.
func _point(who: Eye) -> void:
	who.hops = ring.lowriders()
	who.inside = not ride.inside().is_empty()
	who.hero = towns[city].hero if city else Vector3.ZERO
	who.views = towns[city].views if _on_a_hill(city) else []
	who.floor_ = towns[city].height if _on_a_hill(city) else Callable()
	who.reach = towns[city].reach if _on_a_hill(city) else 900.0

# Words and signs

func _unit(i: int) -> float:
	if _single():
		var b := _box(i)
		return minf(b.size.y / 330.0, b.size.x / 920.0)
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if _single():
		var s: Vector2 = stage.size
		var ctr := rect.get_center()
		if rects.size() == 2:
			var bx := s.x * (0.025 if ctr.x < s.x * 0.5 else 0.54)
			return Rect2(bx, s.y * 0.03, s.x * 0.435, s.y * 0.34)
		var is_top := ctr.y < s.y * 0.5
		var is_wide := rect.size.x > s.x * 0.70
		var bx := s.x * (0.28 if is_wide else (0.025 if ctr.x < s.x * 0.5 else 0.555))
		var bw := s.x * (0.44 if is_wide else 0.42)
		var by := s.y * (0.03 if is_top else 0.67)
		return Rect2(bx, by, bw, s.y * 0.30)
	return Rect2(rect.position + rect.size * Vector2(0.04, 0.045), rect.size * Vector2(0.92, 0.44))

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

## The night has no mic's color of its own, so the words have it: pale until they are sung.
func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.35), lit = Color.from_hsv(tone.h, tone.s * 0.86, 1.0), rim = INK, edge = 0.20,
			halo = Color(INK, 0.75 if sunny else 0.45), halo_edge = 0.46 if sunny else 0.36, pop = 0.08, lift = 0.08, flash = 0.6}
	text.read(canvas, lane, stage, _box(i), int(96 * _unit(i)), look, alpha, true)

func _show(canvas: Control) -> void:
	if _single() and views.has(0):
		var u: float = stage.size.y / 1080
		canvas.draw_texture_rect(views[0].view.get_texture(), Rect2(Vector2.ZERO, stage.size), false)
		for i in rects:
			var rd := reading(i)
			if rd <= 0.01:
				continue
			var b := _box(i).grow(14 * u)
			var plate := StyleBoxFlat.new()
			plate.bg_color = Color(INK, 0.50 * rd * (1.0 if stage.lanes[i].shown else 0.35))
			plate.set_corner_radius_all(int(18 * u))
			canvas.draw_style_box(plate, b)
		return
	for i in views:
		var r: Rect2 = rects[i]
		canvas.draw_texture_rect(views[i].view.get_texture(), r, false)
		# Dusk behind the words, and only while there are any. By day it would turn the sky grey, so there is little
		# of it there, and the words bring their own shadow.
		var dark := Color(INK, (0.20 if sunny else 0.50) * reading(i) * (1.0 if stage.lanes[i].shown else 0.3))
		var none := Color(INK, 0.0)
		canvas.draw_polygon(PackedVector2Array([r.position, r.position + Vector2(r.size.x, 0), r.position + r.size * Vector2(1, 0.34), r.position + r.size * Vector2(0, 0.34)]), PackedColorArray([dark, dark, Color(dark, dark.a * 0.7), Color(dark, dark.a * 0.7)]))
		canvas.draw_polygon(PackedVector2Array([r.position + r.size * Vector2(0, 0.34), r.position + r.size * Vector2(1, 0.34), r.position + r.size * Vector2(1, 0.62), r.position + r.size * Vector2(0, 0.62)]), PackedColorArray([Color(dark, dark.a * 0.7), Color(dark, dark.a * 0.7), none, none]))

func _over(canvas: Control) -> void:
	var u: float = stage.size.y / 1080
	if _single():
		for i in rects:
			var rd := reading(i)
			if rd <= 0.01:
				continue
			var b := _box(i).grow(14 * u)
			var c: Color = stage.lanes[i].color
			var is_top: bool = b.get_center().y < stage.size.y * 0.5
			var y: float = b.position.y if is_top else b.end.y
			var x0: float = b.position.x + 18 * u
			var x1: float = b.end.x - 18 * u
			var glow: float = clampf(stage.lanes[i].voice.get("voice", 0.0) * 1.3, 0, 1) * stage.lanes[i].heat
			canvas.draw_line(Vector2(x0, y), Vector2(x1, y), Color(c, 0.28 * rd), 10 * u, true)
			canvas.draw_line(Vector2(x0, y), Vector2(x1, y), Color(c.lerp(Color.WHITE, 0.25 + 0.4 * glow), 0.90 * rd), 3.5 * u, true)
	elif rects.size() > 1:
		for i in rects:   # Each window has a tube of its mic's neon around it.
			var r: Rect2 = rects[i].grow(-3 * u)
			var c: Color = stage.lanes[i].color
			canvas.draw_rect(r, Color(c, 0.22), false, 10 * u)
			canvas.draw_rect(r, c.lerp(Color.WHITE, 0.25 + 0.4 * views[i].lit), false, 3.5 * u)
	var card := title_card()
	if card > 0:
		_sign(canvas, card, u)

## The song hangs over the road as a freeway sign.
func _sign(canvas: Control, card: float, u: float) -> void:
	var title: String = stage.song.title
	var px := int(120 * u)
	while px > 30 and text.width(title, px) > stage.size.x * 0.62:
		px = int(px * 0.94)
	var small := int(54 * u)
	var half := Vector2(maxf(text.width(title, px), text.width(stage.song.artist, small)) / 2 + 80 * u, px * 0.62 + 66 * u)
	half.x = maxf(half.x, 330 * u)
	var mid := Vector2(stage.size.x / 2, stage.size.y * 0.27)
	var drop: float = (1.0 - card) * -0.6 * stage.size.y
	mid.y += drop
	for x in [-0.6, 0.6]:
		canvas.draw_rect(Rect2(mid.x + half.x * x - 7 * u, 0, 14 * u, maxf(0.0, mid.y - half.y)), Color(0.36, 0.38, 0.40))
	var tab := Rect2(mid.x + half.x - 250 * u, mid.y - half.y - 62 * u, 230 * u, 66 * u)
	for it in [tab, Rect2(mid - half, half * 2)]:
		var plate := StyleBoxFlat.new()
		plate.bg_color = GREEN
		plate.set_corner_radius_all(int(22 * u))
		plate.border_color = Color(0.94, 0.96, 0.94)
		plate.set_border_width_all(int(6 * u))
		plate.shadow_color = Color(0, 0, 0, 0.45)
		plate.shadow_size = int(16 * u)
		canvas.draw_style_box(plate, it)
	var white := Color(0.97, 0.98, 0.96)
	text.say(canvas, "EXIT 510", tab.get_center() - Vector2(0, 2 * u), int(42 * u), white)
	text.say(canvas, title, mid - Vector2(0, 26 * u if stage.song.artist else 0.0), px, white)
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.52 + 14 * u), small, white)

## A wheel rolls from one singer to the next, with smoke behind it. This layer only adds light, so it is
## drawn as a rim and spokes, and the tire is a faint ring.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var go := t * t * (3 - 2 * t)
	var path := func(k: float) -> Vector2: return a.lerp(b, k) - Vector2(0, 70 * u * absf(sin(PI * 2 * k)))
	if after > 0:
		canvas.draw_arc(b, 50 * u * (1 + 2.4 * after), 0, TAU, 48, Color(to, 1 - after), 10 * u * (1 - after), true)
		return
	for k in 12:
		var back := maxf(0, go - 0.022 * (k + 1))
		canvas.draw_circle(path.call(back) + Vector2(0, 26 * u), (16 + 5 * k) * u, Color(from.lerp(to, back).lerp(Color.WHITE, 0.6), 0.16 * (1 - k / 12.0)))
	canvas.draw_set_transform(path.call(go), go * (b - a).length() / (46 * u) * signf(b.x - a.x + 0.01))
	canvas.draw_arc(Vector2.ZERO, 42 * u, 0, TAU, 48, Color(0.20, 0.20, 0.24), 12 * u, true)
	canvas.draw_arc(Vector2.ZERO, 31 * u, 0, TAU, 48, from.lerp(to, go), 7 * u, true)
	for k in 5:
		canvas.draw_line(Vector2.ZERO, Vector2.from_angle(k * TAU / 5) * 29 * u, Color(0.92, 0.94, 0.97), 7 * u, true)
	canvas.draw_circle(Vector2.ZERO, 8 * u, Color.WHITE, true, -1, true)
	canvas.draw_set_transform(Vector2.ZERO)
