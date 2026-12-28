extends RefCounted
## Articulated 3D Minecraft mobs for the Redstone Wall Overworld:
## Creepers (prowling, nodding, puffing & hopping on beats/hits),
## Sheep (wandering, grazing grass, bouncing on beats, white or dyed in mic colors),
## and Endermen (tall pitch-black teleporting figures with blazing purple eyes carrying a block).

const Atlas := preload("res://themes/redstone/atlas.gd")
const Builder := preload("res://themes/redstone/builder.gd")

static func _part(mat: Material, mesh: ArrayMesh, pos := Vector3.ZERO) -> MeshInstance3D:
	var inst := MeshInstance3D.new()
	inst.mesh = mesh
	inst.material_override = mat
	inst.position = pos
	return inst

static func _box_mesh(size: Vector3, tiles: Array, tint := Color.WHITE, emissive := 0.0, offset := Vector3.ZERO) -> ArrayMesh:
	var b := Builder.new()
	b.begin()
	b.box(offset - size * 0.5, size, tiles, tint, emissive)
	return b.finish()

## Build an articulated 3D Minecraft Creeper rooted at feet (y = 0). `s` is 1 Minecraft block.
static func make_creeper(mat: Material, s: float) -> Dictionary:
	var root := Node3D.new()
	# Authentic Creeper proportions: 4 stubby feet (0.42s), tall torso (0.75s), cube head (0.52s).
	var leg_h := s * 0.40
	var body_h := s * 0.74
	var head_s := s * 0.54
	var body := _part(mat, _box_mesh(Vector3(s * 0.50, body_h, s * 0.30), [Atlas.CREEPER_BODY]), Vector3(0, leg_h + body_h * 0.5, 0))
	root.add_child(body)

	var head_pivot := Node3D.new()
	head_pivot.position = Vector3(0, leg_h + body_h, 0)
	var head := _part(mat, _box_mesh(Vector3(head_s, head_s, head_s), [
		Atlas.CREEPER_FACE, Atlas.CREEPER_BODY, Atlas.CREEPER_BODY, Atlas.CREEPER_BODY, Atlas.CREEPER_BODY, Atlas.CREEPER_BODY
	]), Vector3(0, head_s * 0.5, 0))
	head_pivot.add_child(head)
	root.add_child(head_pivot)

	var legs: Array[Node3D] = []
	var leg_mesh := _box_mesh(Vector3(s * 0.24, leg_h, s * 0.24), [Atlas.CREEPER_BODY], Color(0.92, 0.96, 0.92), 0.0, Vector3(0, -leg_h * 0.5, 0))
	for pt in [[-0.14, 0.16], [0.14, 0.16], [-0.14, -0.16], [0.14, -0.16]]:
		var piv := Node3D.new()
		piv.position = Vector3(pt[0] * s, leg_h, pt[1] * s)
		piv.add_child(_part(mat, leg_mesh))
		root.add_child(piv)
		legs.append(piv)

	return {
		kind = "creeper",
		root = root,
		head = head_pivot,
		legs = legs,
		arms = [],
		puff = 0.0,
		hop = 0.0,
		home = Vector3.ZERO,
		range_x = 1.6,
		speed = 0.75,
		phase = 0.0,
	}

## Build an articulated 3D Minecraft Sheep rooted at feet (y = 0). `wool_tint` can be white or a mic color!
static func make_sheep(mat: Material, s: float, wool_tint := Color.WHITE) -> Dictionary:
	var root := Node3D.new()
	var leg_h := s * 0.48
	var body_w := s * 0.64
	var body_h := s * 0.58
	var body_l := s * 0.92
	var body := _part(mat, _box_mesh(Vector3(body_w, body_h, body_l), [Atlas.SHEEP_WOOL], wool_tint), Vector3(0, leg_h + body_h * 0.5, 0))
	root.add_child(body)

	var head_pivot := Node3D.new()
	head_pivot.position = Vector3(0, leg_h + body_h * 0.68, body_l * 0.44)
	# Woolly hood + protruding iconic sheep face!
	var hood := _part(mat, _box_mesh(Vector3(s * 0.44, s * 0.44, s * 0.36), [Atlas.SHEEP_WOOL], wool_tint), Vector3(0, 0.0, s * 0.12))
	var face := _part(mat, _box_mesh(Vector3(s * 0.38, s * 0.38, s * 0.16), [
		Atlas.SHEEP_FACE, Atlas.SHEEP_SKIN, Atlas.SHEEP_SKIN, Atlas.SHEEP_SKIN, Atlas.SHEEP_WOOL, Atlas.SHEEP_SKIN
	]), Vector3(0, -s * 0.01, s * 0.28))
	head_pivot.add_child(hood)
	head_pivot.add_child(face)
	root.add_child(head_pivot)

	var legs: Array[Node3D] = []
	var leg_mesh := _box_mesh(Vector3(s * 0.18, leg_h, s * 0.18), [Atlas.SHEEP_SKIN], Color.WHITE, 0.0, Vector3(0, -leg_h * 0.5, 0))
	for pt in [[-0.20, 0.30], [0.20, 0.30], [-0.20, -0.30], [0.20, -0.30]]:
		var piv := Node3D.new()
		piv.position = Vector3(pt[0] * s, leg_h, pt[1] * s)
		piv.add_child(_part(mat, leg_mesh))
		root.add_child(piv)
		legs.append(piv)

	return {
		kind = "sheep",
		root = root,
		head = head_pivot,
		legs = legs,
		arms = [],
		puff = 0.0,
		hop = 0.0,
		home = Vector3.ZERO,
		range_x = 2.0,
		speed = 0.55,
		phase = 0.0,
	}

## Build an articulated 3D Minecraft Enderman (tall, pitch-black, glowing purple eyes, carrying a block!).
static func make_enderman(mat: Material, s: float, carried_tile := Atlas.GRASS_SIDE, carried_top := Atlas.GRASS_TOP) -> Dictionary:
	var root := Node3D.new()
	# Towering 3-block Enderman proportions!
	var leg_h := s * 1.65
	var body_h := s * 0.78
	var head_s := s * 0.54
	var body := _part(mat, _box_mesh(Vector3(s * 0.50, body_h, s * 0.26), [Atlas.ENDERMAN_BODY]), Vector3(0, leg_h + body_h * 0.5, 0))
	root.add_child(body)

	var head_pivot := Node3D.new()
	head_pivot.position = Vector3(0, leg_h + body_h, 0)
	# Emissive 0.85 on the head face so the neon purple Enderman eyes blaze vividly!
	var head := _part(mat, _box_mesh(Vector3(head_s, head_s, head_s), [
		Atlas.ENDERMAN_FACE, Atlas.ENDERMAN_BODY, Atlas.ENDERMAN_BODY, Atlas.ENDERMAN_BODY, Atlas.ENDERMAN_BODY, Atlas.ENDERMAN_BODY
	], Color.WHITE, 0.72), Vector3(0, head_s * 0.5, 0))
	head_pivot.add_child(head)
	root.add_child(head_pivot)

	# Extra-long spindly legs!
	var legs: Array[Node3D] = []
	var leg_mesh := _box_mesh(Vector3(s * 0.14, leg_h, s * 0.14), [Atlas.ENDERMAN_BODY], Color.WHITE, 0.0, Vector3(0, -leg_h * 0.5, 0))
	for sx in [-0.14, 0.14]:
		var piv := Node3D.new()
		piv.position = Vector3(sx * s, leg_h, 0)
		piv.add_child(_part(mat, leg_mesh))
		root.add_child(piv)
		legs.append(piv)

	# Extra-long skinny arms reaching forward holding a stolen Minecraft block!
	var arms: Array[Node3D] = []
	var arm_h := s * 1.45
	var arm_mesh := _box_mesh(Vector3(s * 0.13, arm_h, s * 0.13), [Atlas.ENDERMAN_BODY], Color.WHITE, 0.0, Vector3(0, -arm_h * 0.5, 0))
	for sx in [-0.33, 0.33]:
		var apiv := Node3D.new()
		apiv.position = Vector3(sx * s, leg_h + body_h - s * 0.08, 0)
		apiv.rotation.x = -0.78  # Arms angled forward carrying the block!
		apiv.add_child(_part(mat, arm_mesh))
		root.add_child(apiv)
		arms.append(apiv)

	# The stolen 3D Grass/Redstone block held between the Enderman's long hands!
	var held_tiles := [carried_tile, carried_tile, carried_tile, carried_tile, carried_top, Atlas.DIRT]
	var held := _part(mat, _box_mesh(Vector3(s * 0.52, s * 0.52, s * 0.52), held_tiles, Color.WHITE, 0.35 if carried_tile == Atlas.REDSTONE_BLOCK else 0.0),
		Vector3(0, leg_h - s * 0.05, s * 0.92))
	root.add_child(held)

	return {
		kind = "enderman",
		root = root,
		head = head_pivot,
		legs = legs,
		arms = arms,
		held = held,
		puff = 0.0,
		hop = 0.0,
		home = Vector3.ZERO,
		range_x = 1.4,
		speed = 0.38,
		phase = 0.0,
		tp_cooldown = 0.0,
	}

## Animate one mob each frame: walking/pacing, leg swing, sheep grazing, creeper beat-puff, enderman sway.
static func step(mob: Dictionary, clock: float, beat: float, pulse: float, heat: float, delta: float) -> void:
	var root: Node3D = mob.root
	var t := clock * float(mob.speed) + float(mob.phase)
	var offset_x := sin(t) * float(mob.range_x)
	var vel_x := cos(t) * float(mob.range_x) * float(mob.speed)
	mob.hop = maxf(0.0, float(mob.hop) - delta * 3.8)
	mob.puff = maxf(0.0, float(mob.puff) - delta * 2.8)
	var jump_y := sin(clampf(float(mob.hop), 0.0, 1.0) * PI) * 0.24

	root.position = (mob.home as Vector3) + Vector3(offset_x, jump_y, 0.0)
	# Face mostly toward camera with gentle turn toward walking direction so faces & glowing eyes read clearly!
	var face_yaw := clampf(vel_x * 0.32, -0.42, 0.42)
	root.rotation.y = lerpf(root.rotation.y, face_yaw, 1.0 - exp(-delta * 6.0))

	# Swing legs in walking stride!
	var stride := sin(clock * 6.0 + float(mob.phase)) * clampf(absf(vel_x) * 0.55, 0.08, 0.65)
	for k in mob.legs.size():
		var sgn := 1.0 if (k == 0 or k == 3) else -1.0
		mob.legs[k].rotation.x = stride * sgn

	var head: Node3D = mob.head
	match mob.kind:
		"creeper":
			# Curious head look + iconic Creeper puff swell on beats & hits!
			head.rotation.y = sin(clock * 1.4 + float(mob.phase)) * 0.42
			head.rotation.x = -0.10 + sin(beat * PI) * 0.08
			var swell := 1.0 + float(mob.puff) * 0.16 + pulse * 0.04 * heat
			root.scale = Vector3(swell, 1.0 + float(mob.puff) * 0.08, swell)
		"sheep":
			# Periodically dips head down to munch Minecraft grass, pops up on beats!
			var graze := smoothstep(0.55, 0.85, sin(clock * 0.7 + float(mob.phase))) * (1.0 - heat * 0.6)
			var chew := sin(clock * 14.0) * 0.12 * graze
			head.rotation.x = graze * 0.65 + chew - pulse * 0.14 * heat
			head.rotation.y = sin(clock * 1.1 + float(mob.phase)) * 0.30 * (1.0 - graze)
		"enderman":
			# Eerie tall sway + occasional jaw/head jitter when singer is hot + glowing block bob!
			head.rotation.y = sin(clock * 0.9 + float(mob.phase)) * 0.35
			head.rotation.x = 0.05 * sin(clock * 2.3) + (sin(clock * 38.0) * 0.04 * float(mob.puff))
			var arm_bob := -0.78 + sin(beat * PI + float(mob.phase)) * 0.10 - float(mob.puff) * 0.18
			for arm: Node3D in mob.arms:
				arm.rotation.x = arm_bob
			if mob.has("held"):
				mob.held.position.y = mob.held.get_meta("base_y", mob.held.position.y) + sin(beat * PI + float(mob.phase)) * 0.04
				if not mob.held.has_meta("base_y"):
					mob.held.set_meta("base_y", mob.held.position.y)
