extends "res://core/theme.gd"
## One unified Minecraft Overworld scene with a colossal Redstone Lamp Karaoke Building.
## Every karaoke word, beat-count lamp, long-note bar, sweep runner, and countdown digit is
## LITERALLY spelled out by individual 16x16 Minecraft Redstone Lamp blocks turning ON and OFF
## right on the 3D building wall, while the 3D camera orbits smoothly around the structure,
## foreground Redstone Repeater yard, oak trees, water pond, Creepers, Sheep, and Endermen.

const Atlas := preload("res://themes/redstone/atlas.gd")
const Builder := preload("res://themes/redstone/builder.gd")
const Mobs := preload("res://themes/redstone/mobs.gd")
const Words := preload("res://themes/redstone/words.gd")

const DEPTH := 14.0         ## Camera distance; at z=0, 1 world unit = 100 px on a 1080p screen.
const BLOCK := 0.28         ## Chunky Minecraft block at z=0 (28 px at 1080p -> ~68x38 blocks).
const PARTICLES := 180      ## Shared 3D blocky particles (redstone sparks, note pixels, Ender & XP hits).
const PRAISE := ["POWER 15!", "REDSTONE!", "LEVEL UP!", "XP +50!", "PERFECT!"]
const BUS_FRAC := 0.12      ## Bottom 12% of each bay is the exposed Redstone Repeater/Observer bus.

var text: Words
var lamp_font: FontFile     ## Non-antialiased Silkscreen for razor-sharp 1-pixel = 1-Redstone-Lamp glyphs!
var world: Node3D
var sky: ShaderMaterial
var block_mat: ShaderMaterial
var over: Control

var static_node: Node3D
var bays := {}              ## Lane -> bay metadata (wall_mat, lamp_vp, lamp_canvas, pistons, torches, beacons, waves).
var clock_repeaters := []
var mobs := []
var clouds: Array[MeshInstance3D] = []
var particles_mm: MultiMesh
var particles_node: MultiMeshInstance3D
var sparks := []
var _spark_cursor := 0
var _callouts_list := []
var _voice_smooth := [0.0, 0.0, 0.0, 0.0]
var _pitch_smooth := [0.5, 0.5, 0.5, 0.5]
var _rng := RandomNumberGenerator.new()

func _ready() -> void:
	big_face = "Silkscreen"
	own = 0.0
	# Load a crisp non-antialiased Silkscreen font so every glyph pixel snaps cleanly to whole Redstone Lamps!
	lamp_font = FontFile.new()
	lamp_font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/Silkscreen.ttf"))
	lamp_font.antialiasing = TextServer.FONT_ANTIALIASING_NONE
	lamp_font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
	text = Words.new(lamp_font)
	_rng.seed = 20261227

	# Minecraft Overworld sky + square sun + distant blocky hills panning with the 3D camera.
	sky = backdrop("""shader_type canvas_item;
uniform float t;
uniform float dusk;
uniform float energy;
uniform float cam_yaw;
uniform float cam_pitch;
float h1(float x) { return fract(sin(x * 127.1) * 43758.5453); }
void fragment() {
	vec2 uv = UV;
	vec2 p_uv = uv + vec2(cam_yaw * 0.38, -cam_pitch * 0.55);
	vec3 day_top = vec3(0.32, 0.59, 0.98);
	vec3 day_bot = vec3(0.72, 0.88, 1.00);
	vec3 eve_top = vec3(0.14, 0.22, 0.48);
	vec3 eve_bot = vec3(0.86, 0.48, 0.28);
	vec3 top_c = mix(day_top, eve_top, dusk);
	vec3 bot_c = mix(day_bot, eve_bot, dusk);
	vec3 c = mix(top_c, bot_c, smoothstep(0.0, 0.65, clamp(p_uv.y, 0.0, 1.0)));

	// Iconic square Minecraft sun in upper right sky.
	vec2 sun_pos = vec2(0.84, 0.08 + 0.03 * dusk);
	vec2 sd = abs((p_uv - sun_pos) * vec2(1.777, 1.0));
	float sun_dist = max(sd.x, sd.y);
	float sun_halo = smoothstep(0.10, 0.030, sun_dist) * (0.48 + 0.25 * energy);
	float sun_core = step(sun_dist, 0.034);
	c += vec3(1.0, 0.92, 0.62) * sun_halo * 0.55;
	c = mix(c, vec3(1.0, 0.99, 0.86), sun_core);

	// Pixel stars at dusk.
	vec2 sg = floor(p_uv * vec2(160.0, 90.0));
	float star = step(0.992, h1(sg.x + sg.y * 193.0)) * smoothstep(0.35, 0.85, dusk) * step(p_uv.y, 0.42);
	c += vec3(0.9, 0.95, 1.0) * star;

	// Distant blocky Minecraft terrain hills peeking behind the building.
	float col = floor(p_uv.x * 64.0);
	float hill = 0.62 - 0.15 * sin(col * 0.18 + 0.6) - 0.09 * h1(col);
	float hill_y = floor(hill * 32.0) / 32.0;
	if (p_uv.y > hill_y) {
		float depth = clamp((p_uv.y - hill_y) * 5.0, 0.0, 1.0);
		vec3 far_green = mix(vec3(0.28, 0.56, 0.28), vec3(0.14, 0.25, 0.24), dusk);
		c = mix(far_green, far_green * 0.65, depth);
	}
	COLOR = vec4(c, 1.0);
}""")

	world = flat_world(0.0, DEPTH)
	(world.get_meta("eye") as Camera3D).far = 120.0
	var air: Environment = world.get_meta("air")
	air.glow_enabled = true
	for lvl in 7:
		air.set_glow_level(lvl, 0.85 if lvl in [1, 2] else 0.0)
	air.glow_intensity = 0.36
	air.glow_bloom = 0.0
	air.glow_hdr_threshold = 0.98
	air.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE

	block_mat = ShaderMaterial.new()
	block_mat.shader = load("res://themes/redstone/block.gdshader")
	block_mat.set_shader_parameter("atlas", Atlas.texture())

	_build_clouds()
	_build_particles()

	# Notice: we do NOT call `words_on_top()`! Like `flight`, the words live solidly IN THE 3D
	# MINECRAFT WORLD (lit directly out of the Redstone Lamps on the wall), so `core/lens.gd`
	# automatically opens clear glass over `_box(i)` when screen effects bend the window!
	over = sheet(5, _over)

func _build_clouds() -> void:
	var specs := [
		[-8.5, 4.70, -4.5, 6, 3],
		[-2.2, 5.05, -6.8, 9, 4],
		[3.8, 4.62, -4.2, 6, 3],
		[9.2, 4.95, -6.0, 8, 3],
		[-5.4, 5.30, -8.5, 8, 4],
	]
	for sp in specs:
		var inst := MeshInstance3D.new()
		inst.mesh = Builder.cloud_mesh(sp[3], sp[4], BLOCK * 1.25)
		inst.material_override = block_mat
		inst.position = Vector3(sp[0], sp[1], sp[2])
		inst.set_meta("speed", 0.24 + 0.08 * (clouds.size() % 3))
		world.add_child(inst)
		clouds.append(inst)

func _build_particles() -> void:
	particles_mm = MultiMesh.new()
	particles_mm.transform_format = MultiMesh.TRANSFORM_3D
	particles_mm.use_colors = true
	particles_mm.mesh = Builder.unit_cube(Atlas.CONCRETE, Color.WHITE, 0.95)
	particles_mm.instance_count = PARTICLES
	for k in PARTICLES:
		particles_mm.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * 0.001), Vector3(0, -99, 0)))
		particles_mm.set_instance_color(k, Color.WHITE)
	particles_node = MultiMeshInstance3D.new()
	particles_node.multimesh = particles_mm
	particles_node.material_override = block_mat
	particles_node.custom_aabb = AABB(Vector3(-30, -20, -20), Vector3(60, 40, 40))
	world.add_child(particles_node)

func ease_off(to: int) -> void:
	super(to)
	var air: Environment = world.get_meta("air")
	air.glow_enabled = to < 2 and rects.size() < 3
	particles_node.visible = to < 3

func new_song() -> void:
	_callouts_list.clear()
	sparks.clear()
	for it in bays.values():
		it.waves.clear()
		it.piston_kick = 0.0
		it.beacon_boost = 0.0

func arranged() -> void:
	if static_node:
		static_node.queue_free()
	var old_bays := bays
	bays = {}
	clock_repeaters = []
	mobs = []
	static_node = Node3D.new()
	world.add_child(static_node)

	var b := Builder.new()
	b.begin()

	var full_w := at(Vector2(stage.size.x, 0)).x - at(Vector2(0, 0)).x
	var full_h := at(Vector2(0, 0)).y - at(Vector2(0, stage.size.y)).y
	var left_edge := -full_w * 0.5
	var right_edge := full_w * 0.5
	var bot_edge := -full_h * 0.5

	var single := rects.size() <= 1
	var sky_margin := BLOCK * (4.6 if single else 2.1)
	var ground_margin := BLOCK * (5.8 if single else 2.3)
	var side_margin := BLOCK * (4.2 if single else 1.1)

	# 1) Build each singer's giant 3D Redstone Lamp Display Bay + stone-brick piers!
	for i in rects:
		var r: Rect2 = rects[i]
		var tone: Color = stage.lanes[i].color
		var p_tl := at(r.position, 0.0)
		var p_br := at(r.end, 0.0)
		var x0 := p_tl.x
		var x1 := p_br.x
		var y1 := p_tl.y
		var y0 := p_br.y

		var is_top: bool = r.position.y <= 2.0
		var is_bot: bool = r.end.y >= stage.size.y - 2.0
		var is_left: bool = r.position.x <= 2.0
		var is_right: bool = r.end.x >= stage.size.x - 2.0

		var pad_t := sky_margin if is_top else BLOCK * 0.55
		var pad_b := ground_margin if is_bot else BLOCK * 0.55
		var pad_l := side_margin if is_left else BLOCK * 0.55
		var pad_r := side_margin if is_right else BLOCK * 0.55

		var bx0 := x0 + pad_l
		var bx1 := x1 - pad_r
		var by0 := y0 + pad_b
		var by1 := y1 - pad_t
		var bw := maxf(BLOCK * 4.0, bx1 - bx0)
		var bh := maxf(BLOCK * 4.0, by1 - by0)

		# Keep the Redstone Lamp matrix plane right at z = 0 (while the 3D stone-brick frame projects
		# boldly forward AND extends deep backward!) so the lamp-spelled words stay aligned with
		# `_box(i)` and `lens`'s clear-glass window while orbiting!
		var wall_z := 0.0
		# Megabuild Redstone Lamp grid (124x54 solo, 118x52 per bay in 4-pane):
		# Sized so our true 5x7 Redstone Lamp bitmap glyphs fill every bay with crisp 1-lamp spacing!
		var cols := 124 if single else 118
		var rows := 54 if single else 52
		var vp_scale := 4
		var lamp_vp := SubViewport.new()
		lamp_vp.size = Vector2i(cols * vp_scale, rows * vp_scale)
		lamp_vp.transparent_bg = true
		lamp_vp.disable_3d = true
		lamp_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		static_node.add_child(lamp_vp)

		var lamp_canvas := Control.new()
		lamp_canvas.set_anchors_preset(Control.PRESET_FULL_RECT)
		lamp_canvas.draw.connect(_draw_lamp_mask.bind(lamp_canvas, i))
		lamp_vp.add_child(lamp_canvas)

		var wall_quad := QuadMesh.new()
		wall_quad.size = Vector2(bw, bh)
		var wall_mat := ShaderMaterial.new()
		wall_mat.shader = load("res://themes/redstone/wall.gdshader")
		wall_mat.set_shader_parameter("atlas", Atlas.texture())
		wall_mat.set_shader_parameter("lamp_mask", lamp_vp.get_texture())
		wall_mat.set_shader_parameter("tone", Vector3(tone.r, tone.g, tone.b))
		wall_mat.set_shader_parameter("grid", Vector2(cols, rows))

		var wall_inst := MeshInstance3D.new()
		wall_inst.mesh = wall_quad
		wall_inst.material_override = wall_mat
		wall_inst.position = Vector3((bx0 + bx1) * 0.5, (by0 + by1) * 0.5, wall_z)
		static_node.add_child(wall_inst)

		# Screen-space rectangle corresponding to the upper 88% Redstone Lamp matrix of this bay!
		var unit: float = 1080.0 / float(stage.size.y) / 100.0
		var sx0: float = float(stage.size.x) * 0.5 + bx0 / unit
		var sx1: float = float(stage.size.x) * 0.5 + bx1 / unit
		var sy0: float = float(stage.size.y) * 0.5 - by1 / unit
		var sy1: float = float(stage.size.y) * 0.5 - by0 / unit
		var disp_screen := Rect2(sx0, sy0, sx1 - sx0, (sy1 - sy0) * (1.0 - BUS_FRAC))

		# Deep 3D Architectural Stone-Brick, Polished Deepslate & Colored Wool Building Mass!
		var fw := BLOCK * (1.05 if single else 0.76)
		var fd := BLOCK * (2.6 if single else 1.8)
		var fz := wall_z - BLOCK * (0.7 if single else 0.45)
		var back_depth := BLOCK * (7.0 if single else 3.5)
		var v_steps := maxi(4, int(roundf(bh / BLOCK)))
		for k in v_steps:
			var yy := by0 + k * (bh / v_steps)
			var step_h := bh / v_steps
			var tile := Atlas.DEEPSLATE if (k == 0 or k == v_steps - 1) else (Atlas.WOOL if k % 3 == 1 else Atlas.STONE_BRICK)
			var tint := tone.lerp(Color.WHITE, 0.10) if tile == Atlas.WOOL else Color.WHITE
			b.box(Vector3(bx0 - fw, yy, fz), Vector3(fw, step_h, fd), [tile], tint)
			b.box(Vector3(bx1, yy, fz), Vector3(fw, step_h, fd), [tile], tint)
			if is_left:
				for dz in range(1, 6 if single else 3):
					var sz := fz - dz * BLOCK
					var stile := Atlas.REDSTONE_ORE if (dz + k) % 5 == 0 else (Atlas.WOOL if k % 4 == 2 else (Atlas.COPPER_ON if dz == 2 and k % 3 == 0 else Atlas.STONE_BRICK))
					var stint := tone if stile == Atlas.WOOL else Color.WHITE
					b.box(Vector3(bx0 - fw, yy, sz), Vector3(fw, step_h, BLOCK), [stile], stint, 0.45 if stile == Atlas.COPPER_ON else 0.0)
			if is_right:
				for dz in range(1, 6 if single else 3):
					var sz := fz - dz * BLOCK
					var stile := Atlas.REDSTONE_ORE if (dz + k) % 5 == 0 else (Atlas.WOOL if k % 4 == 2 else (Atlas.COPPER_ON if dz == 2 and k % 3 == 0 else Atlas.STONE_BRICK))
					var stint := tone if stile == Atlas.WOOL else Color.WHITE
					b.box(Vector3(bx1, yy, sz), Vector3(fw, step_h, BLOCK), [stile], stint, 0.45 if stile == Atlas.COPPER_ON else 0.0)
			if single and k % 2 == 0:
				b.box(Vector3(bx0 - fw * 1.95, yy, fz + BLOCK * 0.2), Vector3(fw * 0.95, step_h, fd * 0.85), [Atlas.STONE_BRICK])
				b.box(Vector3(bx1 + fw, yy, fz + BLOCK * 0.2), Vector3(fw * 0.95, step_h, fd * 0.85), [Atlas.STONE_BRICK])

		var h_steps := maxi(6, int(roundf((bw + 2.0 * fw) / BLOCK)))
		var step_w := (bw + 2.0 * fw) / h_steps
		for k in h_steps:
			var xx := (bx0 - fw) + k * step_w
			var top_tile := Atlas.CHISELED_STONE if k % 4 == 0 else Atlas.STONE_BRICK
			b.box(Vector3(xx, by1, fz), Vector3(step_w, fw * 0.85, fd * 1.15), [top_tile])
			if is_top:
				b.box(Vector3(xx, by1, fz - back_depth * 0.6), Vector3(step_w, fw * 0.85, back_depth * 0.6), [Atlas.DEEPSLATE])
				if k % 2 == 0:
					var merlon_tile := Atlas.WOOL if k % 4 == 2 else Atlas.STONE_BRICK
					var mtint := tone if merlon_tile == Atlas.WOOL else Color.WHITE
					b.box(Vector3(xx, by1 + fw * 0.85, fz + fd * 0.45), Vector3(step_w * 0.92, BLOCK * 0.78, BLOCK * 1.05), [merlon_tile], mtint)
			var bot_tile := Atlas.NOTE_BLOCK if (k % 5 == 2) else (Atlas.WOOL if k % 5 == 0 else Atlas.DEEPSLATE)
			var btint := tone if bot_tile == Atlas.WOOL else Color.WHITE
			b.box(Vector3(xx, by0 - fw * 0.85, fz), Vector3(step_w, fw * 0.85, fd * 1.25), [bot_tile], btint)

		# 3D Sticky Pistons mounted on the piers!
		var pistons: Array[Node3D] = []
		var p_count := 2 if single else 1
		for side in [-1, 1]:
			for pk in p_count:
				var py := by0 + bh * (0.28 + 0.44 * pk if p_count == 2 else 0.50)
				var px := (bx0 - fw * 0.5) if side < 0 else (bx1 + fw * 0.5)
				b.piston_base(Vector3(px - BLOCK * 0.45, py - BLOCK * 0.45, fz + fd * 0.62), BLOCK * 0.9)
				var head := MeshInstance3D.new()
				head.mesh = Builder.piston_head_mesh(BLOCK * 0.9)
				head.material_override = block_mat
				var base_pos := Vector3(px, py, fz + fd + BLOCK * 0.25)
				head.position = base_pos
				head.set_meta("base", base_pos)
				head.set_meta("side", side)
				static_node.add_child(head)
				pistons.append(head)

		# 3D Climbing Redstone Torch Towers mounted on protruding stone corbels!
		var torches_on: Array[MeshInstance3D] = []
		var torches_off: Array[MeshInstance3D] = []
		var t_levels := 5 if single else 3
		for side in [-1, 1]:
			var tx := (bx0 - fw * 0.45) if side < 0 else (bx1 + fw * 0.45)
			for tk in t_levels:
				var ty := by0 + bh * (0.14 + 0.72 * float(tk) / maxf(1.0, float(t_levels - 1)))
				b.box(Vector3(tx - BLOCK * 0.35, ty - BLOCK * 0.30, fz + fd - BLOCK * 0.1), Vector3(BLOCK * 0.7, BLOCK * 0.30, BLOCK * 0.65), [Atlas.DEEPSLATE])
				var pos := Vector3(tx, ty, fz + fd + BLOCK * 0.22)
				var ton := MeshInstance3D.new()
				ton.mesh = Builder.torch_mesh(BLOCK * 0.92, true)
				ton.material_override = block_mat
				ton.position = pos
				ton.visible = false
				static_node.add_child(ton)
				torches_on.append(ton)
				var toff := MeshInstance3D.new()
				toff.mesh = Builder.torch_mesh(BLOCK * 0.92, false)
				toff.material_override = block_mat
				toff.position = pos
				static_node.add_child(toff)
				torches_off.append(toff)

		# 3D Roof 3x3 Iron-Pyramid Beacons + square translucent Minecraft Beacon Beams!
		var beacons: Array[MeshInstance3D] = []
		if is_top:
			for frac: float in [0.22, 0.78]:
				var bcx: float = bx0 + bw * frac
				var bcy := by1 + fw * 0.85
				for oz in [-1, 0, 1]:
					for ox in [-1, 0, 1]:
						b.cube(Vector3(bcx + ox * BLOCK * 0.95 - BLOCK * 0.47, bcy, fz + oz * BLOCK * 0.95), BLOCK * 0.95, Atlas.IRON_BLOCK)
				b.cube(Vector3(bcx - BLOCK * 0.44, bcy + BLOCK * 0.95, fz - BLOCK * 0.05), BLOCK * 0.88, Atlas.BEACON_GLASS, Color.WHITE, 0.78)
				var beam_mesh := BoxMesh.new()
				beam_mesh.size = Vector3(BLOCK * 0.44, 7.5, BLOCK * 0.44)
				var beam_mat := StandardMaterial3D.new()
				beam_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				beam_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
				beam_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
				beam_mat.albedo_color = Color(tone.lerp(Color.WHITE, 0.35), 0.38)
				var beam := MeshInstance3D.new()
				beam.mesh = beam_mesh
				beam.material_override = beam_mat
				beam.position = Vector3(bcx, bcy + BLOCK * 1.6 + 3.6, fz + BLOCK * 0.35)
				beam.set_meta("mat", beam_mat)
				static_node.add_child(beam)
				beacons.append(beam)

		var note_spots := [
			Vector3(bx0 + bw * 0.20, by0 - fw * 0.2, fz + fd + BLOCK * 0.3),
			Vector3(bx0 + bw * 0.50, by0 - fw * 0.2, fz + fd + BLOCK * 0.3),
			Vector3(bx0 + bw * 0.80, by0 - fw * 0.2, fz + fd + BLOCK * 0.3),
		]

		var prev: Dictionary = old_bays.get(i, {})
		bays[i] = {
			wall_mat = wall_mat,
			lamp_vp = lamp_vp,
			lamp_canvas = lamp_canvas,
			disp_screen = disp_screen,
			cols = cols,
			rows = rows,
			vp_scale = vp_scale,
			tone = tone,
			box = Rect2(bx0, by0, bw, bh),
			pistons = pistons,
			torches_on = torches_on,
			torches_off = torches_off,
			t_levels = t_levels,
			beacons = beacons,
			note_spots = note_spots,
			waves = prev.get("waves", []),
			piston_kick = prev.get("piston_kick", 0.0),
			beacon_boost = prev.get("beacon_boost", 0.0),
		}

	# 2) Wide, deep 3D Minecraft Overworld Foreground Redstone Courtyard + Rolling Grass Hills + Oak Trees!
	var ground_y := bot_edge + ground_margin - BLOCK * 0.90
	var extra_x := 16 if single else 6
	var g_cols := int(ceilf((right_edge - left_edge) / BLOCK)) + extra_x
	var z_start := -8 if single else -2
	var z_end := 13 if single else 7
	for gx in range(-extra_x, g_cols):
		var wx := left_edge + gx * BLOCK
		for gz in range(z_start, z_end):
			var wz := BLOCK * (0.2 + gz * 1.0)
			var side_hill := 0
			if single:
				if wx < left_edge + BLOCK * 4.4 and gz >= -2:
					side_hill = 1 + int(wx < left_edge + BLOCK * 2.2) + int(wx < left_edge - BLOCK * 2.0)
				elif wx > right_edge - BLOCK * 4.4 and gz >= -2:
					side_hill = 1 + int(wx > right_edge - BLOCK * 2.2) + int(wx > right_edge + BLOCK * 2.0)
			var in_bus := (gz == 2 or gz == 4 or gz == 6) and absf(wx) < right_edge - BLOCK * (4.8 if single else 1.5)
			var is_pond := single and gz >= 8 and gz <= 10 and absf(wx) > 2.2 and absf(wx) < 5.6
			if in_bus and side_hill == 0:
				b.cube(Vector3(wx, ground_y - BLOCK, wz), BLOCK, Atlas.STONE_BRICK)
				if (gz == 2 or gz == 6) and gx % 3 == 0:
					var ron := MeshInstance3D.new()
					ron.mesh = Builder.repeater_mesh(BLOCK, true)
					ron.material_override = block_mat
					ron.position = Vector3(wx + BLOCK * 0.5, ground_y, wz + BLOCK * 0.5)
					static_node.add_child(ron)
					var roff := MeshInstance3D.new()
					roff.mesh = Builder.repeater_mesh(BLOCK, false)
					roff.material_override = block_mat
					roff.position = ron.position
					static_node.add_child(roff)
					clock_repeaters.append({on = ron, off = roff, phase = posmod(gx + gz, 12)})
				else:
					b.redstone_dust_pad(Vector3(wx, ground_y, wz), BLOCK, (gx + gz) % 2 == 0)
			elif is_pond and side_hill == 0:
				b.cube(Vector3(wx, ground_y - BLOCK * 1.12, wz), BLOCK, Atlas.WATER, Color.WHITE, 0.15)
			else:
				for hy in side_hill + 1:
					var yy := ground_y - BLOCK + hy * BLOCK
					if hy == side_hill:
						b.grass(Vector3(wx, yy, wz), BLOCK)
					else:
						b.cube(Vector3(wx, yy, wz), BLOCK, Atlas.DIRT)
			if gz == z_end - 1:
				for dy in range(2, 6):
					b.cube(Vector3(wx, ground_y - BLOCK * float(dy), wz), BLOCK, Atlas.DIRT)

	if single:
		b.oak_tree(Vector3(left_edge + BLOCK * 1.1, ground_y + BLOCK * 2.0, BLOCK * 2.8), BLOCK * 1.0, 5)
		b.oak_tree(Vector3(right_edge - BLOCK * 2.1, ground_y + BLOCK * 2.0, BLOCK * 2.8), BLOCK * 1.0, 5)
		b.oak_tree(Vector3(left_edge - BLOCK * 5.2, ground_y + BLOCK * 3.0, BLOCK * 5.2), BLOCK * 1.05, 5)
		b.oak_tree(Vector3(right_edge + BLOCK * 4.2, ground_y + BLOCK * 3.0, BLOCK * 5.2), BLOCK * 1.05, 5)
		b.oak_tree(Vector3(left_edge + BLOCK * 0.6, ground_y + BLOCK * 1.0, -BLOCK * 4.2), BLOCK * 1.1, 6)
		b.oak_tree(Vector3(right_edge - BLOCK * 1.6, ground_y + BLOCK * 1.0, -BLOCK * 4.2), BLOCK * 1.1, 6)
		for px in [-5.6, -2.8, 0.0, 2.8, 5.6]:
			b.cube(Vector3(px - BLOCK * 0.5, ground_y, BLOCK * 3.2), BLOCK, Atlas.NOTE_BLOCK)
			b.redstone_torch(Vector3(px + BLOCK * 0.5, ground_y, BLOCK * 3.2), BLOCK, true)
		for fx in [-4.2, -1.4, 1.4, 4.2]:
			b.cube(Vector3(fx - BLOCK * 0.5, ground_y, BLOCK * 5.2), BLOCK, Atlas.REDSTONE_BLOCK, Color.WHITE, 0.55)
			b.oak_fence(Vector3(fx + BLOCK * 0.5, ground_y, BLOCK * 5.2), BLOCK)
		for lx in [-6.8, 6.8]:
			b.cube(Vector3(lx, ground_y, BLOCK * 7.5), BLOCK, Atlas.DEEPSLATE)
			b.cube(Vector3(lx, ground_y + BLOCK, BLOCK * 7.5), BLOCK, Atlas.LAMP_ON, Color.WHITE, 0.85)
			b.redstone_torch(Vector3(lx, ground_y + BLOCK * 2.0, BLOCK * 7.5), BLOCK, true)
	else:
		b.oak_tree(Vector3(left_edge - BLOCK * 0.3, ground_y, BLOCK * 1.2), BLOCK * 0.85, 3)
		b.oak_tree(Vector3(right_edge - BLOCK * 0.5, ground_y, BLOCK * 1.2), BLOCK * 0.85, 3)
		for px in [-6.0, -2.0, 2.0, 6.0]:
			b.cube(Vector3(px, ground_y, BLOCK * 3.0), BLOCK, Atlas.NOTE_BLOCK)

	var world_mesh := MeshInstance3D.new()
	world_mesh.mesh = b.finish()
	world_mesh.material_override = block_mat
	static_node.add_child(world_mesh)

	# 3) Spawn animated 3D Minecraft Creepers, Sheep, and Endermen on the foreground lawn & hills!
	var mob_scale := BLOCK * (1.85 if single else 1.25)
	var lead_tone: Color = stage.lanes[rects.keys()[0]].color if not rects.is_empty() else Color(0.95, 0.25, 0.25)
	if single:
		_add_mob(Mobs.make_creeper(block_mat, mob_scale), Vector3(-5.0, ground_y, BLOCK * 4.5), 1.5, 0.72, 0.4)
		_add_mob(Mobs.make_enderman(block_mat, mob_scale * 0.96, Atlas.REDSTONE_BLOCK, Atlas.REDSTONE_BLOCK), Vector3(5.4, ground_y, BLOCK * 4.2), 1.2, 0.36, 1.8)
		_add_mob(Mobs.make_sheep(block_mat, mob_scale, Color(0.98, 0.98, 0.96)), Vector3(-1.8, ground_y, BLOCK * 6.4), 1.7, 0.52, 2.5)
		_add_mob(Mobs.make_sheep(block_mat, mob_scale, lead_tone.lerp(Color.WHITE, 0.32)), Vector3(2.0, ground_y, BLOCK * 6.8), 1.5, 0.60, 4.1)
		_add_mob(Mobs.make_enderman(block_mat, mob_scale * 0.92, Atlas.GRASS_SIDE, Atlas.GRASS_TOP), Vector3(left_edge + BLOCK * 3.0, ground_y + BLOCK * 1.0, BLOCK * 3.4), 0.7, 0.28, 3.2)
		_add_mob(Mobs.make_creeper(block_mat, mob_scale * 0.95), Vector3(right_edge - BLOCK * 3.2, ground_y + BLOCK * 1.0, BLOCK * 3.8), 0.8, 0.64, 5.0)
	else:
		_add_mob(Mobs.make_creeper(block_mat, mob_scale), Vector3(-4.6, ground_y, BLOCK * 2.8), 1.4, 0.70, 0.3)
		_add_mob(Mobs.make_sheep(block_mat, mob_scale, Color(0.98, 0.98, 0.96)), Vector3(-0.9, ground_y, BLOCK * 3.6), 1.3, 0.55, 1.9)
		_add_mob(Mobs.make_sheep(block_mat, mob_scale, lead_tone.lerp(Color.WHITE, 0.35)), Vector3(2.2, ground_y, BLOCK * 3.4), 1.2, 0.62, 3.4)
		_add_mob(Mobs.make_enderman(block_mat, mob_scale * 0.92, Atlas.REDSTONE_BLOCK, Atlas.REDSTONE_BLOCK), Vector3(5.6, ground_y, BLOCK * 2.5), 1.0, 0.35, 2.7)

func _add_mob(mob: Dictionary, home: Vector3, range_x: float, speed: float, phase: float) -> void:
	mob.home = home
	mob.range_x = range_x
	mob.speed = speed
	mob.phase = phase
	mob.root.position = home
	static_node.add_child(mob.root)
	mobs.append(mob)

## Draws THIS bay's lyrics, beat lamps, sweep runner, and countdown directly into the bay's
## `cols x rows` Redstone Lamp framebuffer!
func _draw_lamp_mask(canvas: Control, i: int) -> void:
	if not bays.has(i) or not rects.has(i):
		return
	var it: Dictionary = bays[i]
	var lane = stage.lanes[i]
	var alpha := reading(i)
	if alpha <= 0.01:
		return
	var vp_size := Vector2(it.lamp_vp.size)
	# Generous box filling most of the Redstone Lamp wall so the 5x7 lamp-spelled words are HUGE!
	var lyric_vp := Rect2(vp_size * Vector2(0.03, 0.05), vp_size * Vector2(0.94, 0.68))
	# Big lamp glyphs (~56 vp-px = 14 lamps tall for short lines, auto-scaling cleanly down to 7 lamps tall for long lines!).
	var most := 56 if rects.size() <= 1 else 52
	text.paint_mask(canvas, lane, stage, lyric_vp, most, alpha)

	# Also spell the countdown digit & 4-lamp bar directly in the lower Redstone Lamps of the wall!
	if stage.rate > 0 and lane.count > 0:
		var step := float(it.vp_scale)
		var cx := vp_size.x * 0.5
		var bar_y := vp_size.y * 0.87
		var lamp_w := step * 6.0
		var lamp_h := step * 4.0
		var gap_w := step * 3.0
		var total_w := 4.0 * lamp_w + 3.0 * gap_w
		var housing := Rect2(cx - total_w * 0.5 - step * 2.0, bar_y - lamp_h * 0.5 - step, total_w + step * 4.0, lamp_h + step * 2.0)
		canvas.draw_rect(housing, Words.UNLIT_MOAT)
		var lit_n: int = 5 - int(lane.count)
		for k in 4:
			var lx := cx - total_w * 0.5 + k * (lamp_w + gap_w)
			var lrect := Rect2(lx, bar_y - lamp_h * 0.5, lamp_w, lamp_h)
			if k < lit_n:
				canvas.draw_rect(lrect, Words.LAMP_GOLD if k == lit_n - 1 else Words.LAMP_SUNG)
		# Crisp 5x7 (1x or 2x) Redstone Lamp countdown digit cleanly above the 4-lamp bar!
		var dmult := 1.0
		var dw := 5.0 * step * dmult
		var dh := 7.0 * step * dmult
		text.draw_glyph(canvas, str(lane.count), floorf((cx - dw * 0.5) / step) * step, floorf((bar_y - lamp_h * 0.5 - step * 2.5 - dh) / step) * step, dmult, Words.LAMP_GOLD, Words.UNLIT_MOAT)

func on_beat(beat: int) -> void:
	for k in mobs.size():
		var m: Dictionary = mobs[k]
		if (beat + k) % 2 == 0:
			m.hop = 1.0
		if m.kind == "creeper" and beat % 4 == 0:
			m.puff = maxf(float(m.puff), 0.55)
	for i in bays:
		var it: Dictionary = bays[i]
		var lane = stage.lanes[i]
		it.piston_kick = maxf(it.piston_kick, 0.45 + 0.38 * lane.heat)
		if it.note_spots.size() > 0:
			var spot: Vector3 = it.note_spots[beat % it.note_spots.size()]
			var note_col := Color.from_hsv(fposmod(beat * 0.17 + i * 0.25, 1.0), 0.88, 1.0)
			_spawn_spark(spot + Vector3(0, BLOCK * 0.45, 0), Vector3(_rng.randf_range(-0.3, 0.3), _rng.randf_range(1.2, 2.3), 0.35), note_col, 0.9, BLOCK * 0.42)

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not bays.has(i):
		return
	var it: Dictionary = bays[i]
	var strength: float = 0.88 + 0.25 * float(mark.grade)
	var spot_2d := word_spot(i, mark.id)
	var r: Rect2 = rects[i]
	var rel := Vector2(
		clampf((spot_2d.x - r.position.x) / maxf(1.0, r.size.x), 0.12, 0.88),
		clampf((spot_2d.y - r.position.y) / maxf(1.0, r.size.y), 0.15, 0.82)
	)
	it.waves.append({pos = rel, born = stage.clock, strength = strength})
	if it.waves.size() > 3:
		it.waves.pop_front()
	it.piston_kick = 1.0
	it.beacon_boost = minf(1.6, it.beacon_boost + 0.55 + 0.22 * float(mark.grade))

	for m in mobs:
		m.hop = 1.0
		m.puff = minf(1.2, float(m.puff) + 0.65 + 0.2 * float(mark.grade))
		if m.kind == "enderman":
			var epos: Vector3 = m.root.position + Vector3(0, BLOCK * 2.2, 0)
			for ek in 5:
				_spawn_spark(epos + Vector3(_rng.randf_range(-0.4, 0.4), _rng.randf_range(-0.6, 0.6), _rng.randf_range(-0.3, 0.3)),
					Vector3(_rng.randf_range(-0.6, 0.6), _rng.randf_range(0.6, 1.8), _rng.randf_range(-0.3, 0.4)),
					Color(0.84, 0.24, 1.0), _rng.randf_range(0.5, 0.95), BLOCK * 0.28)
			if mark.kind == 3 and stage.clock > float(m.get("tp_cooldown", 0.0)):
				m.home = Vector3(-float(m.home.x), float(m.home.y), float(m.home.z))
				m.tp_cooldown = stage.clock + 2.5
				var npos: Vector3 = m.home + Vector3(0, BLOCK * 2.2, 0)
				for ek in 10:
					_spawn_spark(npos + Vector3(_rng.randf_range(-0.5, 0.5), _rng.randf_range(-0.8, 0.8), _rng.randf_range(-0.4, 0.4)),
						Vector3(_rng.randf_range(-1.4, 1.4), _rng.randf_range(0.5, 2.2), _rng.randf_range(-0.5, 0.5)),
						Color(0.92, 0.35, 1.0), 0.8, BLOCK * 0.32)

	var world_hit := at(spot_2d, 0.38)
	var count := 6 + 4 * int(mark.grade) + (10 if mark.kind == 3 else 0)
	for k in count:
		var ang := _rng.randf_range(0, TAU)
		var spd := _rng.randf_range(1.2, 3.8)
		var col: Color = [lane.color.lerp(Color.WHITE, 0.3), Color(1.0, 0.92, 0.32), Color(1.0, 0.22, 0.08)][k % 3]
		_spawn_spark(world_hit, Vector3(cos(ang) * spd, sin(ang) * spd + 1.2, _rng.randf_range(0.2, 1.4)), col, _rng.randf_range(0.55, 1.1), BLOCK * _rng.randf_range(0.30, 0.50))

	if stage.callouts and (mark.kind == 3 or mark.grade >= 2):
		var label: String = PRAISE[int(mark.id + mark.grade) % PRAISE.size()]
		_callouts_list.append({
			lane = i,
			text = label,
			pos = Vector2(r.get_center().x, r.position.y + r.size.y * 0.72),
			born = stage.clock,
			color = lane.color.lerp(Color.WHITE, 0.35),
		})
		if _callouts_list.size() > 8:
			_callouts_list.pop_front()

func hush(i: int) -> void:
	super(i)
	_callouts_list = _callouts_list.filter(func(c): return c.lane != i)

func _spawn_spark(pos: Vector3, vel: Vector3, color: Color, life: float, sz: float) -> void:
	if sparks.size() < PARTICLES:
		sparks.append({pos = pos, vel = vel, color = color, life = life, max_life = life, size = sz})
	else:
		sparks[_spark_cursor] = {pos = pos, vel = vel, color = color, life = life, max_life = life, size = sz}
		_spark_cursor = (_spark_cursor + 1) % PARTICLES

func tick(delta: float) -> void:
	# Smoothly orbit the 3D Minecraft camera around the Redstone building (pivoted right on the wall
	# plane z = 0 so the Redstone-Lamp-spelled words stay rock-steady and readable while showcasing
	# deep 3D voxel parallax on the building sides, piers, pistons, yard, oak trees, and mobs!).
	var single := rects.size() <= 1
	var yaw_amp := 0.24 if single else 0.11      # ~±14 deg solo 3D showcase, ~±6.3 deg multi-bay.
	var pitch_base := 0.085 if single else 0.045
	var pitch_amp := 0.055 if single else 0.035
	var cam_yaw := sin(stage.clock * 0.48 + 0.45) * yaw_amp
	var cam_pitch := pitch_base + sin(stage.clock * 0.31 + 0.8) * pitch_amp
	var cam_dist := DEPTH * ((0.98 + 0.02 * cos(stage.clock * 0.35)) if single else 0.96)
	var pivot := Vector3(0.0, -0.14 if single else -0.04, 0.0)
	var eye: Camera3D = world.get_meta("eye")
	eye.position = pivot + Vector3(sin(cam_yaw) * cos(cam_pitch), sin(cam_pitch), cos(cam_yaw) * cos(cam_pitch)) * cam_dist
	eye.look_at(pivot, Vector3.UP)

	for c in clouds:
		c.position.x += float(c.get_meta("speed")) * delta
		if c.position.x > 13.5:
			c.position.x = -13.5

	var energy := 0.0
	for i in bays:
		energy = maxf(energy, stage.lanes[i].heat)
	var dusk := 0.10 + 0.24 * (0.5 - 0.5 * cos(stage.clock * 0.08))
	sky.set_shader_parameter("t", stage.clock)
	sky.set_shader_parameter("dusk", dusk)
	sky.set_shader_parameter("energy", energy)
	sky.set_shader_parameter("cam_yaw", cam_yaw)
	sky.set_shader_parameter("cam_pitch", cam_pitch)
	block_mat.set_shader_parameter("dusk", dusk * 0.55)
	block_mat.set_shader_parameter("glow_boost", 0.24 * stage.pulse + 0.24 * energy)

	var step_clk := int(floorf(stage.clock * 5.0 + stage.beat * 2.0))
	for rep in clock_repeaters:
		var lit: bool = posmod(step_clk - int(rep.phase), 6) < 2
		rep.on.visible = lit
		rep.off.visible = not lit

	for m in mobs:
		Mobs.step(m, stage.clock, stage.beat, stage.pulse, energy, delta)
		if m.kind == "enderman" and _rng.randf() < delta * 4.5:
			var epos: Vector3 = m.root.position + Vector3(_rng.randf_range(-0.3, 0.3), BLOCK * _rng.randf_range(1.0, 2.8), _rng.randf_range(-0.2, 0.3))
			_spawn_spark(epos, Vector3(_rng.randf_range(-0.2, 0.2), _rng.randf_range(0.3, 0.9), 0.0), Color(0.84, 0.24, 1.0), 0.7, BLOCK * 0.22)

	var bands := Vector4(stage.music[0], stage.music[1], stage.music[2], stage.music[3])

	for i in bays:
		var it: Dictionary = bays[i]
		var lane = stage.lanes[i]
		var raw_v := clampf(float(lane.voice.get("voice", 0.0)) * 1.45, 0.0, 1.0)
		_voice_smooth[i] = lerpf(_voice_smooth[i], raw_v, 1.0 - exp(-delta * (18.0 if raw_v > _voice_smooth[i] else 5.0)))
		var raw_p := clampf((float(lane.voice.get("pitch", 60.0)) - 44.0) / 32.0, 0.0, 1.0)
		_pitch_smooth[i] = lerpf(_pitch_smooth[i], raw_p, 1.0 - exp(-delta * 10.0))

		it.piston_kick *= exp(-delta * 9.0)
		it.beacon_boost *= exp(-delta * 2.2)

		# Repaint this bay's Redstone Lamp lyric framebuffer!
		(it.lamp_canvas as Control).queue_redraw()
		_report_witness(i, lane)

		var wm: ShaderMaterial = it.wall_mat
		wm.set_shader_parameter("t", stage.clock)
		wm.set_shader_parameter("beat", stage.beat)
		wm.set_shader_parameter("pulse", stage.pulse)
		wm.set_shader_parameter("heat", lane.heat)
		wm.set_shader_parameter("voice", _voice_smooth[i])
		wm.set_shader_parameter("pitch", _pitch_smooth[i])
		wm.set_shader_parameter("cheer", lane.cheer)
		wm.set_shader_parameter("count_lit", float(5 - int(lane.count)) if lane.count > 0 else 0.0)
		wm.set_shader_parameter("words_up", 1.0 if not lane.shown.is_empty() else 0.0)
		wm.set_shader_parameter("bands", bands)

		for wi in 3:
			var wname: String = ["wave_a", "wave_b", "wave_c"][wi]
			if wi < it.waves.size():
				var w: Dictionary = it.waves[wi]
				wm.set_shader_parameter(wname, Vector4(w.pos.x, w.pos.y, stage.clock - w.born, w.strength))
			else:
				wm.set_shader_parameter(wname, Vector4(0.5, 0.5, 99.0, 0.0))

		var ext := clampf(it.piston_kick * 0.78 + _voice_smooth[i] * 0.55, 0.0, 1.0)
		for head: MeshInstance3D in it.pistons:
			var base_pos: Vector3 = head.get_meta("base")
			head.position = base_pos + Vector3(0, 0, ext * BLOCK * 0.75)

		var level_f := clampf(0.22 + 0.30 * lane.heat + 0.55 * _voice_smooth[i] + 0.35 * stage.pulse + 0.35 * lane.cheer, 0.0, 1.0)
		var lit_count := clampi(int(ceilf(level_f * it.t_levels)), 1, it.t_levels)
		for idx in it.torches_on.size():
			var row: int = idx % int(it.t_levels)
			var on: bool = row < lit_count
			it.torches_on[idx].visible = on
			it.torches_off[idx].visible = not on

		for beam: MeshInstance3D in it.beacons:
			var bmat: StandardMaterial3D = beam.get_meta("mat")
			var glow := clampf(0.22 + 0.25 * lane.heat + 0.35 * _voice_smooth[i] + 0.45 * it.beacon_boost, 0.16, 0.92)
			bmat.albedo_color = Color(it.tone.lerp(Color.WHITE, 0.30 + 0.35 * clampf(it.beacon_boost, 0.0, 1.0)), glow)
			beam.rotation.y = stage.clock * 0.85

		if _rng.randf() < delta * (3.5 + 8.0 * lane.heat + 12.0 * _voice_smooth[i]):
			var bx: Rect2 = it.box
			var sx := _rng.randf_range(bx.position.x, bx.end.x)
			var sy := bx.position.y + BLOCK * 0.5
			_spawn_spark(Vector3(sx, sy, 0.35), Vector3(_rng.randf_range(-0.2, 0.2), _rng.randf_range(0.45, 1.1), 0.1), Color(1.0, 0.18, 0.07), _rng.randf_range(0.4, 0.85), BLOCK * 0.24)

	for k in PARTICLES:
		if k < sparks.size():
			var sp: Dictionary = sparks[k]
			sp.life -= delta
			if sp.life > 0.0:
				sp.pos += sp.vel * delta
				sp.vel.y -= 1.6 * delta
				var frac := clampf(sp.life / sp.max_life, 0.0, 1.0)
				var s: float = sp.size * (0.45 + 0.55 * frac)
				particles_mm.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * s), sp.pos))
				particles_mm.set_instance_color(k, sp.color)
			else:
				particles_mm.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * 0.001), Vector3(0, -99, 0)))
		else:
			particles_mm.set_instance_transform(k, Transform3D(Basis.from_scale(Vector3.ONE * 0.001), Vector3(0, -99, 0)))

	_callouts_list = _callouts_list.filter(func(c): return stage.clock - c.born < 1.1)
	over.queue_redraw()

## Reports the screen-space layout of the Redstone-Lamp-spelled words to `stage.witness`
## (just like `stage/themes/flight/theme.gd` does for its solid 3D words).
func _report_witness(i: int, lane) -> void:
	if not stage.witness or not bays.has(i):
		return
	var alpha := reading(i)
	if alpha <= 0.01:
		return
	var box := _box(i)
	var it: Dictionary = bays[i]
	var vp_size := Vector2(it.lamp_vp.size)
	var scale_y := (it.disp_screen as Rect2).size.y / maxf(1.0, vp_size.y)
	var most_vp := 56 if rects.size() <= 1 else 52
	var most_scr := maxi(14, int(roundf(most_vp * scale_y)))
	for line in lane.shown:
		var lay := text.lay_out(line, lane, box, most_scr, true)
		var top := text.top_of(line, lane, box, lay, most_scr)
		var a := alpha * Lyrics.presence(line, lane, stage)
		stage.witness.saw(self, lane, line, lay, top, a)

# Lyrics & Screen Coordinates (also read by `core/lens.gd` for clear glass over solid 3D wall words!)

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540.0, rects[i].size.x / 960.0)

func _box(i: int) -> Rect2:
	if bays.has(i):
		var d: Rect2 = bays[i].disp_screen
		return Rect2(d.position + d.size * Vector2(0.03, 0.05), d.size * Vector2(0.94, 0.68))
	var r: Rect2 = rects[i]
	return Rect2(r.position + r.size * Vector2(0.08, 0.12), r.size * Vector2(0.84, 0.62))

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	if bays.has(i):
		var it: Dictionary = bays[i]
		var known = text.spot(i, id)
		if known != null:
			var vp_size := Vector2(it.lamp_vp.size)
			var d: Rect2 = it.disp_screen
			return d.position + Vector2(known.x / maxf(1.0, vp_size.x) * d.size.x, known.y / maxf(1.0, vp_size.y) * d.size.y)
	return target(i)

func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080.0
	var blk := maxf(6.0, 20.0 * u)
	var mid := Vector2(b.x, a.y)
	var d1 := a.distance_to(mid)
	var d2 := mid.distance_to(b)
	var total := maxf(1.0, d1 + d2)
	if after > 0.0:
		var sz := (28.0 + 70.0 * after) * u
		var sq := Rect2(b - Vector2(sz, sz) * 0.5, Vector2(sz, sz))
		canvas.draw_rect(sq, Color(to.lerp(Color.WHITE, 0.4), 1.0 - after), false, maxf(3.0, 8.0 * u * (1.0 - after)))
		return
	var head := t * t * (3.0 - 2.0 * t) * total
	for k in 14:
		var dist := head - k * blk * 1.15
		if dist < 0.0:
			break
		var pos := a.move_toward(mid, dist) if dist <= d1 else mid.move_toward(b, dist - d1)
		pos = (pos / blk).floor() * blk
		var fade_k := 1.0 - k / 14.0
		var col := Color(1.0, 0.22, 0.08).lerp(from.lerp(to, clampf(dist / total, 0.0, 1.0)), 0.5)
		canvas.draw_rect(Rect2(pos - Vector2(2, 2), Vector2(blk + 4, blk + 4)), Color(0.08, 0.03, 0.03, 0.7 * fade_k))
		canvas.draw_rect(Rect2(pos, Vector2(blk, blk)), Color(col.lerp(Color.WHITE, 0.65 if k == 0 else 0.0), 0.95 * fade_k))

func _over(canvas: Control) -> void:
	if stage.callouts:
		for c in _callouts_list:
			var age: float = stage.clock - float(c.born)
			var a := clampf(1.0 - age / 1.1, 0.0, 1.0)
			var u := _unit(c.lane)
			var px := int(38.0 * u)
			text.say(canvas, c.text, c.pos - Vector2(0, age * 42.0 * u), px, Color(c.color, a), Color(0.05, 0.04, 0.06, a), maxi(2, int(px * 0.22)))

	var card := title_card()
	if card > 0.0:
		_draw_title(canvas, card)

func _draw_title(canvas: Control, card: float) -> void:
	var u: float = stage.size.y / 1080.0
	var mid: Vector2 = stage.size * Vector2(0.5, 0.46)
	var title_txt: String = stage.song.title.to_upper()
	var px := int(90.0 * u)
	while px > 24 and text.width(title_txt, px) > stage.size.x * 0.68:
		px = int(px * 0.92)
	var artist_px := int(36.0 * u)
	var w := maxf(text.width(title_txt, px), text.width(stage.song.artist, artist_px)) + 148.0 * u
	var h := px * 1.7 + (artist_px * 1.45 if stage.song.artist else 44.0 * u)
	var box := Rect2(mid - Vector2(w, h) * 0.5, Vector2(w, h))
	canvas.draw_rect(box.grow(18.0 * u), Color(0.14, 0.15, 0.18, 0.95 * card))
	canvas.draw_rect(box.grow(12.0 * u), Color(0.42, 0.43, 0.46, 0.96 * card))
	canvas.draw_rect(box.grow(6.0 * u), Color(0.24, 0.16, 0.09, 0.97 * card))
	canvas.draw_rect(box, Color(0.46, 0.34, 0.20, 0.96 * card))
	for row in 5:
		var sy := box.position.y + box.size.y * (float(row + 1) / 6.0)
		canvas.draw_line(Vector2(box.position.x, sy), Vector2(box.end.x, sy), Color(0.26, 0.18, 0.10, 0.85 * card), maxf(1.5, 3.0 * u))
	canvas.draw_rect(box.grow(-18.0 * u), Color(0.14, 0.09, 0.05, 0.72 * card))
	var lamp := 22.0 * u
	for corner in [box.position, Vector2(box.end.x - lamp, box.position.y), Vector2(box.position.x, box.end.y - lamp), box.end - Vector2(lamp, lamp)]:
		var lr := Rect2(corner, Vector2(lamp, lamp))
		canvas.draw_rect(lr, Color(0.48, 0.30, 0.14, card))
		canvas.draw_rect(lr.grow(-3.0 * u), Color(0.98, 0.84, 0.40, card))
		canvas.draw_rect(lr.grow(-6.5 * u), Color(1.0, 0.98, 0.86, card))
	text.say(canvas, title_txt, mid - Vector2(0, (artist_px * 0.55) if stage.song.artist else 0.0), px, Color(1.0, 0.98, 0.90, card), Color(0.08, 0.05, 0.03, card), maxi(2, int(px * 0.18)))
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.65), artist_px, Color(1.0, 0.88, 0.50, card), Color(0.08, 0.05, 0.03, card), maxi(2, int(artist_px * 0.18)))
