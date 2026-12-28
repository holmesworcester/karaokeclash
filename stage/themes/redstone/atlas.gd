extends RefCounted
## Procedural 16x16 pixel-art Minecraft block texture atlas.
## Packs 64 distinct 16x16 tiles into an 8x8 grid (128x128 RGBA image) with nearest-neighbor filtering.

const TILE := 16
const GRID := 8
const SIZE := TILE * GRID

enum {
	GRASS_TOP = 0,
	GRASS_SIDE = 1,
	DIRT = 2,
	STONE = 3,
	STONE_BRICK = 4,
	DEEPSLATE = 5,
	COBBLE = 6,
	OAK_LOG = 7,
	OAK_PLANKS = 8,
	OAK_LEAVES = 9,
	LAMP_OFF = 10,
	LAMP_ON = 11,
	STAINED_GLASS = 12,
	WOOL = 13,
	CONCRETE = 14,
	REDSTONE_BLOCK = 15,
	OBSERVER_FRONT = 16,
	OBSERVER_SIDE = 17,
	OBSERVER_BACK = 18,
	NOTE_BLOCK = 19,
	PISTON_SIDE = 20,
	PISTON_HEAD = 21,
	PISTON_SLIME = 22,
	COPPER_OFF = 23,
	COPPER_ON = 24,
	GLOWSTONE = 25,
	SEA_LANTERN = 26,
	IRON_BLOCK = 27,
	CHISELED_STONE = 28,
	REDSTONE_ORE = 29,
	DUST_OFF = 30,
	DUST_ON = 31,
	REPEATER_OFF = 32,
	REPEATER_ON = 33,
	COMPARATOR_OFF = 34,
	COMPARATOR_ON = 35,
	TORCH_WOOD = 36,
	TORCH_HEAD_ON = 37,
	TORCH_HEAD_OFF = 38,
	WATER = 39,
	CLOUD = 40,
	OAK_LOG_TOP = 41,
	BEACON_GLASS = 42,
	GOLD_BLOCK = 43,
	CREEPER_FACE = 44,
	CREEPER_BODY = 45,
	SHEEP_FACE = 46,
	SHEEP_WOOL = 47,
	ENDERMAN_FACE = 48,
	ENDERMAN_BODY = 49,
	SHEEP_SKIN = 50,
}

static var _cached: ImageTexture

static func texture() -> ImageTexture:
	if _cached:
		return _cached
	var img := Image.create(SIZE, SIZE, false, Image.FORMAT_RGBA8)
	img.fill(Color(0, 0, 0, 1))
	_paint_grass_top(img, GRASS_TOP)
	_paint_grass_side(img, GRASS_SIDE)
	_paint_dirt(img, DIRT)
	_paint_stone(img, STONE)
	_paint_stone_brick(img, STONE_BRICK)
	_paint_deepslate(img, DEEPSLATE)
	_paint_cobble(img, COBBLE)
	_paint_oak_log(img, OAK_LOG)
	_paint_oak_planks(img, OAK_PLANKS)
	_paint_oak_leaves(img, OAK_LEAVES)
	_paint_lamp_off(img, LAMP_OFF)
	_paint_lamp_on(img, LAMP_ON)
	_paint_stained_glass(img, STAINED_GLASS)
	_paint_wool(img, WOOL)
	_paint_concrete(img, CONCRETE)
	_paint_redstone_block(img, REDSTONE_BLOCK)
	_paint_observer_front(img, OBSERVER_FRONT)
	_paint_observer_side(img, OBSERVER_SIDE)
	_paint_observer_back(img, OBSERVER_BACK)
	_paint_note_block(img, NOTE_BLOCK)
	_paint_piston_side(img, PISTON_SIDE)
	_paint_piston_head(img, PISTON_HEAD)
	_paint_piston_slime(img, PISTON_SLIME)
	_paint_copper_bulb(img, COPPER_OFF, false)
	_paint_copper_bulb(img, COPPER_ON, true)
	_paint_glowstone(img, GLOWSTONE)
	_paint_sea_lantern(img, SEA_LANTERN)
	_paint_iron_block(img, IRON_BLOCK)
	_paint_chiseled_stone(img, CHISELED_STONE)
	_paint_redstone_ore(img, REDSTONE_ORE)
	_paint_dust(img, DUST_OFF, false)
	_paint_dust(img, DUST_ON, true)
	_paint_repeater(img, REPEATER_OFF, false)
	_paint_repeater(img, REPEATER_ON, true)
	_paint_comparator(img, COMPARATOR_OFF, false)
	_paint_comparator(img, COMPARATOR_ON, true)
	_paint_solid_noise(img, TORCH_WOOD, Color(0.46, 0.31, 0.16), 0.08, 101)
	_paint_torch_head(img, TORCH_HEAD_ON, true)
	_paint_torch_head(img, TORCH_HEAD_OFF, false)
	_paint_water(img, WATER)
	_paint_solid_noise(img, CLOUD, Color(0.95, 0.97, 1.0), 0.02, 202)
	_paint_oak_log_top(img, OAK_LOG_TOP)
	_paint_beacon_glass(img, BEACON_GLASS)
	_paint_gold_block(img, GOLD_BLOCK)
	_paint_creeper_face(img, CREEPER_FACE)
	_paint_creeper_body(img, CREEPER_BODY)
	_paint_sheep_face(img, SHEEP_FACE)
	_paint_sheep_wool(img, SHEEP_WOOL)
	_paint_enderman_face(img, ENDERMAN_FACE)
	_paint_enderman_body(img, ENDERMAN_BODY)
	_paint_solid_noise(img, SHEEP_SKIN, Color(0.84, 0.70, 0.58), 0.04, 211)
	_cached = ImageTexture.create_from_image(img)
	return _cached

static func uv_rect(tile: int) -> Rect2:
	var pad := 0.0012
	var step := 1.0 / GRID
	return Rect2((tile % GRID) * step + pad, (tile / GRID) * step + pad, step - 2.0 * pad, step - 2.0 * pad)

static func _org(tile: int) -> Vector2i:
	return Vector2i((tile % GRID) * TILE, (tile / GRID) * TILE)

static func _h(x: int, y: int, seed_: int) -> float:
	var n := (x * 374761393 + y * 668265263 + seed_ * 1442695041) & 0x7fffffff
	n = ((n ^ (n >> 13)) * 1274126177) & 0x7fffffff
	return float((n ^ (n >> 16)) & 0xffff) / 65535.0

static func _put(img: Image, tile: int, x: int, y: int, c: Color) -> void:
	var o := _org(tile)
	img.set_pixel(o.x + x, o.y + y, c)

static func _paint_solid_noise(img: Image, tile: int, base: Color, amp: float, seed_: int) -> void:
	for y in TILE:
		for x in TILE:
			var d := (_h(x, y, seed_) - 0.5) * 2.0 * amp
			_put(img, tile, x, y, Color(clampf(base.r + d, 0, 1), clampf(base.g + d, 0, 1), clampf(base.b + d, 0, 1), 1))

static func _paint_grass_top(img: Image, tile: int) -> void:
	var pal := [Color(0.36, 0.66, 0.22), Color(0.41, 0.72, 0.25), Color(0.32, 0.60, 0.19), Color(0.47, 0.77, 0.29)]
	for y in TILE:
		for x in TILE:
			var r := _h(x, y, 11)
			_put(img, tile, x, y, pal[int(r * pal.size()) % pal.size()])

static func _paint_dirt(img: Image, tile: int) -> void:
	var pal := [Color(0.51, 0.36, 0.24), Color(0.45, 0.31, 0.20), Color(0.56, 0.40, 0.27), Color(0.39, 0.26, 0.17)]
	for y in TILE:
		for x in TILE:
			var r := _h(x, y, 17)
			var c: Color = pal[int(r * pal.size()) % pal.size()]
			if _h(x, y, 19) > 0.91:
				c = Color(0.55, 0.54, 0.52)  # Tiny stone pebble.
			_put(img, tile, x, y, c)

static func _paint_grass_side(img: Image, tile: int) -> void:
	_paint_dirt(img, tile)
	var overhang := [3, 4, 3, 2, 4, 5, 3, 4, 2, 3, 5, 4, 3, 2, 4, 3]
	var pal := [Color(0.36, 0.67, 0.22), Color(0.43, 0.74, 0.26), Color(0.31, 0.59, 0.18)]
	for x in TILE:
		for y in overhang[x]:
			var c: Color = pal[int(_h(x, y, 23) * pal.size()) % pal.size()]
			if y == overhang[x] - 1:
				c = c.darkened(0.14)
			_put(img, tile, x, y, c)

static func _paint_stone(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var n := _h(x / 2, y, 31) * 0.6 + _h(x, y, 37) * 0.4
			var v := lerpf(0.42, 0.56, n)
			_put(img, tile, x, y, Color(v, v, v * 1.02))

static func _paint_stone_brick(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var mortar := (y == 0 or y == 8) or (y < 8 and x == 0) or (y >= 8 and x == 8)
			var hilite := (y == 1 or y == 9) or (y < 8 and x == 1) or (y >= 8 and x == 9)
			var shade := (y == 7 or y == 15) or (y < 8 and x == 15) or (y >= 8 and x == 7)
			var v := lerpf(0.44, 0.55, _h(x, y, 41))
			if mortar:
				v = 0.27
			elif hilite:
				v += 0.08
			elif shade:
				v -= 0.07
			_put(img, tile, x, y, Color(v, v, v * 1.03))

static func _paint_deepslate(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var inner := x == 1 or y == 1
			var shade := x == 14 or y == 14
			var v := lerpf(0.20, 0.27, _h(x, y / 2, 47))
			if border:
				v = 0.13
			elif inner:
				v += 0.07
			elif shade:
				v -= 0.05
			_put(img, tile, x, y, Color(v * 0.96, v * 0.98, v * 1.07))

static func _paint_cobble(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var cell := ((x / 4) + (y / 4) * 3) % 4
			var edge := (x % 4 == 0 and y % 4 != cell) or (y % 4 == 0 and (x + cell) % 5 != 0)
			var v := lerpf(0.36, 0.57, _h(x, y, 53))
			if edge:
				v *= 0.62
			_put(img, tile, x, y, Color(v, v, v * 1.02))

static func _paint_oak_log(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var stripe := _h(x, y / 3, 59)
			var c := Color(0.41, 0.32, 0.20).lerp(Color(0.28, 0.21, 0.13), stripe)
			if x % 4 == 0 and _h(x, y, 61) > 0.45:
				c = c.darkened(0.2)
			_put(img, tile, x, y, c)

static func _paint_oak_log_top(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var r := maxi(absi(x - 7), absi(y - 7))
			var c := Color(0.65, 0.52, 0.34)
			if r >= 7:
				c = Color(0.32, 0.24, 0.15)
			elif r == 5 or r == 3 or r == 1:
				c = Color(0.52, 0.40, 0.24)
			c = c.lerp(c.darkened(0.15), _h(x, y, 63))
			_put(img, tile, x, y, c)

static func _paint_oak_planks(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var seam := (y % 4 == 0) or (x == ((y / 4) * 5 + 3) % 16)
			var c := Color(0.64, 0.50, 0.30).lerp(Color(0.56, 0.43, 0.25), _h(x / 2, y, 67))
			if seam:
				c = c.darkened(0.30)
			elif y % 4 == 1:
				c = c.lightened(0.08)
			_put(img, tile, x, y, c)

static func _paint_oak_leaves(img: Image, tile: int) -> void:
	var pal := [Color(0.17, 0.39, 0.11), Color(0.23, 0.48, 0.14), Color(0.30, 0.57, 0.17), Color(0.12, 0.29, 0.08)]
	for y in TILE:
		for x in TILE:
			var cluster := _h(x / 2, y / 2, 71) * 0.5 + _h(x, y, 73) * 0.5
			_put(img, tile, x, y, pal[int(cluster * pal.size()) % pal.size()])

## Classic Minecraft Redstone Lamp (OFF): dark wooden border + diagonal/cross mahogany lattice + dark amber glass.
static func _paint_lamp_off(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var dx := absi(x - 7) if x <= 7 else absi(x - 8)
			var dy := absi(y - 7) if y <= 7 else absi(y - 8)
			var lattice := (x == 1 or y == 1 or x == 14 or y == 14) or (dx + dy == 6) or (dx == 0 and dy >= 4) or (dy == 0 and dx >= 4)
			var c := Color(0.36, 0.23, 0.13)
			if border:
				c = Color(0.16, 0.09, 0.05)
			elif lattice:
				c = Color(0.24, 0.14, 0.08)
			else:
				var center := 1.0 - clampf((dx + dy) / 10.0, 0.0, 1.0)
				c = Color(0.32, 0.20, 0.11).lerp(Color(0.49, 0.33, 0.18), center)
				c = c.lerp(c.darkened(0.12), _h(x, y, 79))
			_put(img, tile, x, y, c)

## Classic Minecraft Redstone Lamp (ON): warm golden-cream glowing center + warm oak lattice.
static func _paint_lamp_on(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var dx := absi(x - 7) if x <= 7 else absi(x - 8)
			var dy := absi(y - 7) if y <= 7 else absi(y - 8)
			var lattice := (x == 1 or y == 1 or x == 14 or y == 14) or (dx + dy == 6)
			var c := Color(0.99, 0.93, 0.72)
			if border:
				c = Color(0.56, 0.38, 0.19)
			elif lattice:
				c = Color(0.76, 0.56, 0.30)
			else:
				var center := 1.0 - clampf((dx + dy) / 9.0, 0.0, 1.0)
				c = Color(0.92, 0.76, 0.44).lerp(Color(1.0, 0.98, 0.88), center)
				c = c.lerp(c.darkened(0.05), _h(x, y, 83))
			_put(img, tile, x, y, c)

## White-base stained glass (multiplied by mic color in shaders/vertex color).
static func _paint_stained_glass(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var inner := x == 1 or y == 1 or x == 14 or y == 14
			var glint := (x + y == 5 and x >= 2 and x <= 4) or (x + y == 25 and x >= 11 and x <= 13) or (x == 3 and y == 4)
			var v := 0.80 + 0.06 * _h(x, y, 89)
			if border:
				v = 0.52
			elif inner:
				v = 0.90
			elif glint:
				v = 1.0
			_put(img, tile, x, y, Color(v, v, v, 1.0))

## White-base woven wool (multiplied by mic color).
static func _paint_wool(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var weave := 0.04 if ((x + y) % 2 == 0) else -0.04
			var v := clampf(0.84 + weave + (_h(x, y, 97) - 0.5) * 0.14, 0.65, 1.0)
			_put(img, tile, x, y, Color(v, v, v, 1.0))

static func _paint_concrete(img: Image, tile: int) -> void:
	_paint_solid_noise(img, tile, Color(0.86, 0.86, 0.86), 0.03, 103)

static func _paint_redstone_block(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var bevel := x == 1 or y == 1
			var n := _h(x, y, 107)
			var c := Color(0.76, 0.09, 0.05).lerp(Color(0.98, 0.24, 0.12), n)
			if border:
				c = Color(0.45, 0.04, 0.02)
			elif bevel:
				c = c.lightened(0.2)
			_put(img, tile, x, y, c)

static func _paint_observer_front(img: Image, tile: int) -> void:
	_paint_cobble(img, tile)
	for y in range(4, 7):
		for x in range(2, 6):
			_put(img, tile, x, y, Color(0.12, 0.12, 0.14))
		for x in range(10, 14):
			_put(img, tile, x, y, Color(0.12, 0.12, 0.14))
	_put(img, tile, 4, 5, Color(0.85, 0.85, 0.88))
	_put(img, tile, 11, 5, Color(0.85, 0.85, 0.88))
	for y in range(10, 13):
		for x in range(4, 12):
			_put(img, tile, x, y, Color(0.16, 0.16, 0.18))
	for x in range(5, 11):
		_put(img, tile, x, 11, Color(0.28, 0.28, 0.30))

static func _paint_observer_side(img: Image, tile: int) -> void:
	_paint_stone_brick(img, tile)
	for y in range(5, 11):
		for x in range(3, 13):
			_put(img, tile, x, y, Color(0.24, 0.24, 0.27))

static func _paint_observer_back(img: Image, tile: int) -> void:
	_paint_deepslate(img, tile)
	for y in range(6, 10):
		for x in range(6, 10):
			_put(img, tile, x, y, Color(0.95, 0.16, 0.08))

static func _paint_note_block(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var slat := (y == 4 or y == 8 or y == 12) and x >= 2 and x <= 13
			var c := Color(0.45, 0.27, 0.16).lerp(Color(0.36, 0.21, 0.12), _h(x, y, 109))
			if border:
				c = Color(0.24, 0.13, 0.07)
			elif slat:
				c = Color(0.22, 0.12, 0.06)
			_put(img, tile, x, y, c)

static func _paint_piston_side(img: Image, tile: int) -> void:
	_paint_cobble(img, tile)
	for y in range(0, 4):
		for x in TILE:
			var c := Color(0.64, 0.50, 0.30).lerp(Color(0.54, 0.41, 0.24), _h(x, y, 113))
			if y == 3:
				c = Color(0.28, 0.28, 0.30)
			_put(img, tile, x, y, c)
	for x in [2, 3, 12, 13]:
		for y in range(4, 15):
			_put(img, tile, x, y, Color(0.38, 0.38, 0.42))

static func _paint_piston_head(img: Image, tile: int) -> void:
	_paint_oak_planks(img, tile)
	for y in range(5, 11):
		for x in range(5, 11):
			_put(img, tile, x, y, Color(0.46, 0.46, 0.49) if (x == 5 or x == 10 or y == 5 or y == 10) else Color(0.32, 0.32, 0.35))

static func _paint_piston_slime(img: Image, tile: int) -> void:
	_paint_piston_head(img, tile)
	for y in range(3, 13):
		for x in range(3, 13):
			if _h(x, y, 127) > 0.35 and (x - 7) * (x - 7) + (y - 7) * (y - 7) < 28:
				_put(img, tile, x, y, Color(0.45, 0.78, 0.32).lerp(Color(0.58, 0.88, 0.42), _h(x, y, 131)))

static func _paint_copper_bulb(img: Image, tile: int, lit: bool) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var rivet := (x == 2 or x == 13) and (y == 2 or y == 13)
			var core := x >= 5 and x <= 10 and y >= 5 and y <= 10
			var c := Color(0.70, 0.40, 0.27).lerp(Color(0.58, 0.33, 0.22), _h(x, y, 137))
			if border:
				c = Color(0.35, 0.19, 0.12)
			elif rivet:
				c = Color(0.84, 0.56, 0.40)
			elif core:
				var inner := x >= 6 and x <= 9 and y >= 6 and y <= 9
				c = (Color(1.0, 0.94, 0.70) if inner else Color(0.95, 0.62, 0.22)) if lit else (Color(0.24, 0.16, 0.14) if inner else Color(0.32, 0.22, 0.18))
			_put(img, tile, x, y, c)

static func _paint_glowstone(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var n := _h(x / 2, y / 2, 139) * 0.55 + _h(x, y, 149) * 0.45
			var c := Color(0.52, 0.36, 0.16).lerp(Color(1.0, 0.94, 0.62), smoothstep(0.15, 0.85, n))
			_put(img, tile, x, y, c)

static func _paint_sea_lantern(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var d := maxi(absi(x - 7), absi(y - 7))
			var c := Color(0.88, 0.98, 0.96).lerp(Color(0.56, 0.78, 0.76), clampf(d / 8.0, 0.0, 1.0))
			if d >= 7:
				c = Color(0.45, 0.66, 0.65)
			_put(img, tile, x, y, c)

static func _paint_iron_block(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var diag := x == 1 or y == 1
			var v := 0.84 + (_h(x, y, 151) - 0.5) * 0.05
			if border:
				v = 0.62
			elif diag:
				v = 0.93
			_put(img, tile, x, y, Color(v, v, v * 1.02))

static func _paint_chiseled_stone(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var d := maxi(absi(x - 7), absi(y - 7))
			var v := 0.48 + (_h(x, y, 157) - 0.5) * 0.08
			if d == 7 or d == 4 or d == 2:
				v = 0.28
			elif d == 6 or d == 3:
				v += 0.10
			_put(img, tile, x, y, Color(v, v, v * 1.03))

static func _paint_redstone_ore(img: Image, tile: int) -> void:
	_paint_deepslate(img, tile)
	for spot in [[3, 4], [11, 3], [6, 9], [12, 11], [4, 13], [9, 6]]:
		_put(img, tile, spot[0], spot[1], Color(0.95, 0.14, 0.08))
		_put(img, tile, spot[0] + 1, spot[1], Color(0.75, 0.07, 0.05))

static func _paint_dust(img: Image, tile: int, lit: bool) -> void:
	_paint_stone(img, tile)
	var wire := Color(1.0, 0.18, 0.08) if lit else Color(0.36, 0.04, 0.03)
	var core := Color(1.0, 0.62, 0.45) if lit else Color(0.46, 0.06, 0.04)
	for y in TILE:
		for x in TILE:
			var on_h := y >= 6 and y <= 9
			var on_v := x >= 6 and x <= 9
			if on_h or on_v:
				var center := (y == 7 or y == 8) and (x == 7 or x == 8)
				if center or ((on_h and (y == 7 or y == 8)) or (on_v and (x == 7 or x == 8))):
					_put(img, tile, x, y, core if _h(x, y, 163) > 0.45 else wire)
				else:
					_put(img, tile, x, y, wire)

static func _paint_repeater(img: Image, tile: int, lit: bool) -> void:
	_paint_stone_brick(img, tile)
	var glow := Color(1.0, 0.22, 0.09) if lit else Color(0.32, 0.05, 0.04)
	# Dark track groove.
	for y in range(2, 14):
		for x in range(7, 9):
			_put(img, tile, x, y, Color(0.20, 0.20, 0.22))
	# Two redstone torch pegs.
	for ty in [3, 11]:
		for dy in range(-1, 2):
			for dx in range(-1, 2):
				_put(img, tile, 7 + dx, ty + dy, glow)
		_put(img, tile, 7, ty, Color(1.0, 0.84, 0.55) if lit else Color(0.45, 0.09, 0.06))
	# Triangle arrow indicator.
	for x in range(5, 11):
		_put(img, tile, x, 7, glow if lit else Color(0.30, 0.30, 0.32))

static func _paint_comparator(img: Image, tile: int, lit: bool) -> void:
	_paint_stone_brick(img, tile)
	var glow := Color(1.0, 0.24, 0.10) if lit else Color(0.32, 0.05, 0.04)
	for pt in [[4, 12], [11, 12], [7, 3]]:
		for dy in range(-1, 2):
			for dx in range(-1, 2):
				_put(img, tile, pt[0] + dx, pt[1] + dy, glow)
		_put(img, tile, pt[0], pt[1], Color(1.0, 0.88, 0.60) if lit else Color(0.45, 0.09, 0.06))

static func _paint_torch_head(img: Image, tile: int, lit: bool) -> void:
	for y in TILE:
		for x in TILE:
			var edge := x == 0 or y == 0 or x == 15 or y == 15
			var core := x >= 4 and x <= 11 and y >= 4 and y <= 11
			var c := Color(0.95, 0.16, 0.07) if lit else Color(0.34, 0.05, 0.04)
			if edge:
				c = Color(0.62, 0.06, 0.03) if lit else Color(0.22, 0.03, 0.02)
			elif core and lit:
				c = Color(1.0, 0.72, 0.42)
			_put(img, tile, x, y, c)

static func _paint_water(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var wave := sin((x + y * 0.5) * 0.8) * 0.5 + 0.5
			var c := Color(0.14, 0.38, 0.78).lerp(Color(0.24, 0.54, 0.92), wave * 0.6 + _h(x, y, 173) * 0.4)
			_put(img, tile, x, y, c)

static func _paint_beacon_glass(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var d := maxi(absi(x - 7), absi(y - 7))
			var c := Color(0.65, 0.96, 0.94) if d < 5 else Color(0.28, 0.65, 0.70) if d < 7 else Color(0.12, 0.24, 0.34)
			_put(img, tile, x, y, c)

static func _paint_gold_block(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var border := x == 0 or y == 0 or x == 15 or y == 15
			var c := Color(0.97, 0.81, 0.22).lerp(Color(1.0, 0.93, 0.45), _h(x, y, 179))
			if border:
				c = Color(0.72, 0.52, 0.10)
			_put(img, tile, x, y, c)

static func _paint_creeper_body(img: Image, tile: int) -> void:
	var pal := [Color(0.24, 0.66, 0.21), Color(0.35, 0.78, 0.30), Color(0.55, 0.86, 0.48), Color(0.18, 0.52, 0.16), Color(0.76, 0.92, 0.72)]
	for y in TILE:
		for x in TILE:
			var r := _h(x / 2, y / 2, 181) * 0.65 + _h(x, y, 191) * 0.35
			var idx := clampi(int(r * pal.size()), 0, pal.size() - 1)
			_put(img, tile, x, y, pal[idx])

## Iconic Minecraft Creeper pixel face (8x8 blocky features mapped to 16x16).
static func _paint_creeper_face(img: Image, tile: int) -> void:
	_paint_creeper_body(img, tile)
	var blk := Color(0.05, 0.06, 0.05)
	var dark := Color(0.10, 0.16, 0.10)
	# Two 4x4 black eyes.
	for y in range(4, 8):
		for x in range(2, 6):
			_put(img, tile, x, y, blk)
		for x in range(10, 14):
			_put(img, tile, x, y, blk)
	# Nose bridge (4x2).
	for y in range(8, 10):
		for x in range(6, 10):
			_put(img, tile, x, y, blk)
	# Classic frowning mouth + fangs.
	for y in range(10, 14):
		for x in range(4, 12):
			_put(img, tile, x, y, blk)
	for y in range(14, 16):
		for x in [4, 5, 10, 11]:
			_put(img, tile, x, y, blk)
	# Subtle dark-green pixel edge on brow.
	for x in range(2, 6):
		_put(img, tile, x, 3, dark)
	for x in range(10, 14):
		_put(img, tile, x, 3, dark)

static func _paint_sheep_wool(img: Image, tile: int) -> void:
	var pal := [Color(0.92, 0.92, 0.90), Color(0.86, 0.85, 0.82), Color(0.97, 0.96, 0.94), Color(0.79, 0.78, 0.75)]
	for y in TILE:
		for x in TILE:
			var r := _h(x / 2, y / 2, 193) * 0.55 + _h(x, y, 197) * 0.45
			_put(img, tile, x, y, pal[int(r * pal.size()) % pal.size()])

## Classic Minecraft Sheep face: fluffy wool brow/cheeks, peach skin, wide-set goofy eyes, pink snout!
static func _paint_sheep_face(img: Image, tile: int) -> void:
	_paint_sheep_wool(img, tile)
	var skin := Color(0.86, 0.72, 0.60)
	var snout := Color(0.92, 0.64, 0.66)
	for y in range(4, 15):
		for x in range(2, 14):
			_put(img, tile, x, y, skin.lerp(skin.darkened(0.08), _h(x, y, 199)))
	# Wide-set Minecraft sheep eyes (white outer, dark inner pupil).
	for y in range(6, 9):
		for x in [2, 3]:
			_put(img, tile, x, y, Color(0.98, 0.98, 0.98))
		for x in [4, 5]:
			_put(img, tile, x, y, Color(0.12, 0.10, 0.14))
		for x in [10, 11]:
			_put(img, tile, x, y, Color(0.12, 0.10, 0.14))
		for x in [12, 13]:
			_put(img, tile, x, y, Color(0.98, 0.98, 0.98))
	# Cute pink nose/mouth at the bottom.
	for y in range(11, 14):
		for x in range(5, 11):
			_put(img, tile, x, y, snout if y < 13 else snout.darkened(0.18))

static func _paint_enderman_body(img: Image, tile: int) -> void:
	for y in TILE:
		for x in TILE:
			var v := lerpf(0.05, 0.11, _h(x, y, 223))
			_put(img, tile, x, y, Color(v * 0.95, v * 0.90, v * 1.10))

## Iconic tall pitch-black Enderman face with blazing glowing neon-purple eyes!
static func _paint_enderman_face(img: Image, tile: int) -> void:
	_paint_enderman_body(img, tile)
	var purple := Color(0.84, 0.24, 1.0)
	var bright := Color(0.98, 0.78, 1.0)
	# Two glowing 6x2 horizontal eyes (purple outer, glowing lilac-white center pupil).
	for y in [7, 8]:
		for x in [1, 2, 5, 6]:
			_put(img, tile, x, y, purple)
		for x in [3, 4]:
			_put(img, tile, x, y, bright)
		for x in [9, 10, 13, 14]:
			_put(img, tile, x, y, purple)
		for x in [11, 12]:
			_put(img, tile, x, y, bright)
