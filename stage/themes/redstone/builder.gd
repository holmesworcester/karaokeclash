extends RefCounted
## Builds merged 3D Minecraft voxel geometry (with authentic 16x16 atlas UVs) for the giant
## Redstone Karaoke Building, surrounding Minecraft Overworld terrain/trees, drifting clouds,
## and animated 3D Redstone machinery (sticky pistons, repeaters, redstone torches, beacons).

const Atlas := preload("res://themes/redstone/atlas.gd")

const FACE_NORMALS := [
	Vector3(0, 0, 1),   # +Z front
	Vector3(0, 0, -1),  # -Z back
	Vector3(1, 0, 0),   # +X right
	Vector3(-1, 0, 0),  # -X left
	Vector3(0, 1, 0),   # +Y top
	Vector3(0, -1, 0),  # -Y bottom
]

const FACE_VERTS := [
	[Vector3(0, 0, 1), Vector3(1, 0, 1), Vector3(1, 1, 1), Vector3(0, 1, 1)],  # +Z
	[Vector3(1, 0, 0), Vector3(0, 0, 0), Vector3(0, 1, 0), Vector3(1, 1, 0)],  # -Z
	[Vector3(1, 0, 1), Vector3(1, 0, 0), Vector3(1, 1, 0), Vector3(1, 1, 1)],  # +X
	[Vector3(0, 0, 0), Vector3(0, 0, 1), Vector3(0, 1, 1), Vector3(0, 1, 0)],  # -X
	[Vector3(0, 1, 1), Vector3(1, 1, 1), Vector3(1, 1, 0), Vector3(0, 1, 0)],  # +Y
	[Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(1, 0, 1), Vector3(0, 0, 1)],  # -Y
]

const FACE_UVS := [
	Vector2(0, 1), Vector2(1, 1), Vector2(1, 0), Vector2(0, 0),
]

var st := SurfaceTool.new()

func begin() -> void:
	st.clear()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

func box(pos: Vector3, size: Vector3, tiles: Array, tint := Color.WHITE, emissive := 0.0, mask := 63) -> void:
	var c := Color(tint.r, tint.g, tint.b, emissive)
	for f in 6:
		if (mask & (1 << f)) == 0:
			continue
		var tile: int = tiles[f] if f < tiles.size() else tiles[0]
		var r := Atlas.uv_rect(tile)
		var norm: Vector3 = FACE_NORMALS[f]
		var v: Array = FACE_VERTS[f]
		var pts := [
			pos + v[0] * size,
			pos + v[1] * size,
			pos + v[2] * size,
			pos + v[3] * size,
		]
		var uvs := [
			r.position + FACE_UVS[0] * r.size,
			r.position + FACE_UVS[1] * r.size,
			r.position + FACE_UVS[2] * r.size,
			r.position + FACE_UVS[3] * r.size,
		]
		for idx in [0, 1, 2, 0, 2, 3]:
			st.set_normal(norm)
			st.set_color(c)
			st.set_uv(uvs[idx])
			st.add_vertex(pts[idx])

func cube(pos: Vector3, s: float, tile: int, tint := Color.WHITE, emissive := 0.0, mask := 63) -> void:
	box(pos, Vector3(s, s, s), [tile, tile, tile, tile, tile, tile], tint, emissive, mask)

func grass(pos: Vector3, s: float) -> void:
	box(pos, Vector3(s, s, s), [
		Atlas.GRASS_SIDE, Atlas.GRASS_SIDE, Atlas.GRASS_SIDE, Atlas.GRASS_SIDE, Atlas.GRASS_TOP, Atlas.DIRT
	])

func oak_log(pos: Vector3, s: float) -> void:
	box(pos, Vector3(s, s, s), [
		Atlas.OAK_LOG, Atlas.OAK_LOG, Atlas.OAK_LOG, Atlas.OAK_LOG, Atlas.OAK_LOG_TOP, Atlas.OAK_LOG_TOP
	])

func oak_fence(pos: Vector3, s: float) -> void:
	var pw := s * 0.28
	var ox := (s - pw) * 0.5
	box(pos + Vector3(ox, 0, ox), Vector3(pw, s, pw), [Atlas.OAK_PLANKS])
	box(pos + Vector3(0, s * 0.72, ox + pw * 0.2), Vector3(s, s * 0.16, pw * 0.6), [Atlas.OAK_PLANKS])
	box(pos + Vector3(0, s * 0.34, ox + pw * 0.2), Vector3(s, s * 0.16, pw * 0.6), [Atlas.OAK_PLANKS])

func piston_base(pos: Vector3, s: float) -> void:
	box(pos, Vector3(s, s, s), [
		Atlas.PISTON_HEAD, Atlas.COBBLE, Atlas.PISTON_SIDE, Atlas.PISTON_SIDE, Atlas.PISTON_SIDE, Atlas.PISTON_SIDE
	])

func piston_head(pos: Vector3, s: float) -> void:
	box(pos + Vector3(0, 0, s * 0.72), Vector3(s, s, s * 0.28), [
		Atlas.PISTON_SLIME, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS
	])
	box(pos + Vector3(s * 0.36, s * 0.36, -s * 0.25), Vector3(s * 0.28, s * 0.28, s * 1.0), [
		Atlas.OAK_PLANKS, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS, Atlas.OAK_PLANKS
	])

func redstone_torch(pos: Vector3, s: float, lit: bool) -> void:
	var w := s * 0.22
	var ox := (s - w) * 0.5
	box(pos + Vector3(ox, 0, ox), Vector3(w, s * 0.64, w), [Atlas.TORCH_WOOD])
	box(pos + Vector3(ox - w * 0.12, s * 0.60, ox - w * 0.12), Vector3(w * 1.24, w * 1.35, w * 1.24),
		[Atlas.TORCH_HEAD_ON if lit else Atlas.TORCH_HEAD_OFF], Color.WHITE, 0.95 if lit else 0.0)

## 3D Minecraft Redstone Repeater (stone slab base + two protruding mini redstone torches!).
func repeater_3d(pos: Vector3, s: float, lit: bool) -> void:
	box(pos, Vector3(s, s * 0.20, s), [
		Atlas.STONE, Atlas.STONE, Atlas.STONE, Atlas.STONE,
		Atlas.REPEATER_ON if lit else Atlas.REPEATER_OFF, Atlas.STONE
	], Color.WHITE, 0.35 if lit else 0.0)
	var tw := s * 0.14
	for offset in [Vector3(s * 0.26, s * 0.20, s * 0.43), Vector3(s * 0.62, s * 0.20, s * 0.43)]:
		box(pos + offset, Vector3(tw, s * 0.26, tw), [Atlas.TORCH_WOOD])
		box(pos + offset + Vector3(-tw * 0.1, s * 0.24, -tw * 0.1), Vector3(tw * 1.2, tw * 1.2, tw * 1.2),
			[Atlas.TORCH_HEAD_ON if lit else Atlas.TORCH_HEAD_OFF], Color.WHITE, 0.95 if lit else 0.0)

## 3D glowing Redstone Dust carpet laid on top of a block.
func redstone_dust_pad(pos: Vector3, s: float, lit: bool) -> void:
	box(pos, Vector3(s, s * 0.08, s), [
		Atlas.DUST_ON if lit else Atlas.DUST_OFF
	], Color.WHITE, 0.85 if lit else 0.0)

## Classic blocky Minecraft oak tree rooted at `base` (block unit `s`).
func oak_tree(base: Vector3, s: float, trunk_h := 4) -> void:
	for y in trunk_h:
		oak_log(base + Vector3(0, y * s, 0), s)
	for ly in [trunk_h - 1, trunk_h]:
		for lx in range(-2, 3):
			for lz in range(-2, 3):
				if absi(lx) == 2 and absi(lz) == 2 and (ly == trunk_h or (lx + lz) % 2 == 0):
					continue
				if lx == 0 and lz == 0 and ly < trunk_h:
					continue
				cube(base + Vector3(lx * s, ly * s, lz * s), s, Atlas.OAK_LEAVES)
	for lx in range(-1, 2):
		for lz in range(-1, 2):
			cube(base + Vector3(lx * s, (trunk_h + 1) * s, lz * s), s, Atlas.OAK_LEAVES)
	for pt in [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]:
		cube(base + Vector3(pt[0] * s, (trunk_h + 2) * s, pt[1] * s), s, Atlas.OAK_LEAVES)

func finish() -> ArrayMesh:
	return st.commit()

static func unit_cube(tile: int, tint := Color.WHITE, emissive := 0.0) -> ArrayMesh:
	var b := new()
	b.begin()
	b.cube(Vector3(-0.5, -0.5, -0.5), 1.0, tile, tint, emissive)
	return b.finish()

static func piston_head_mesh(s: float) -> ArrayMesh:
	var b := new()
	b.begin()
	b.piston_head(Vector3(-s * 0.5, -s * 0.5, -s * 0.5), s)
	return b.finish()

static func torch_mesh(s: float, lit: bool) -> ArrayMesh:
	var b := new()
	b.begin()
	b.redstone_torch(Vector3(-s * 0.5, 0.0, -s * 0.5), s, lit)
	return b.finish()

static func repeater_mesh(s: float, lit: bool) -> ArrayMesh:
	var b := new()
	b.begin()
	b.repeater_3d(Vector3(-s * 0.5, 0.0, -s * 0.5), s, lit)
	return b.finish()

static func cloud_mesh(w: int, d: int, s: float) -> ArrayMesh:
	var b := new()
	b.begin()
	b.box(Vector3(-w * s * 0.5, 0.0, -d * s * 0.5), Vector3(w * s, s * 0.58, d * s),
		[Atlas.CLOUD, Atlas.CLOUD, Atlas.CLOUD, Atlas.CLOUD, Atlas.CLOUD, Atlas.CLOUD],
		Color(0.96, 0.98, 1.0), 0.24)
	return b.finish()
