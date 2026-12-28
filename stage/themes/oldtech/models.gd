extends RefCounted
## The machines on show: eleven designs of our own, each in two finishes. 1 unit is about 5 cm. The front is +z.
##
## A design has a base and a lid that turns about `hinge` from `shut` to `open`. What is on the inside
## of a lid is built in the frame INSIDE, where up is out of the lid.

const Plastic := preload("res://themes/oldtech/plastic.gd")
const Labels := preload("res://themes/oldtech/labels.gd")
const OWN := Plastic.OWN
const LAMP := Plastic.LAMP
const INSIDE := Transform3D(Vector3(1, 0, 0), Vector3(0, -1, 0), Vector3(0, 0, -1), Vector3.ZERO)
const FRONT := Transform3D(Vector3(1, 0, 0), Vector3(0, 0, 1), Vector3(0, -1, 0), Vector3.ZERO)
enum { PEMBLE, LODESTAR, PORTMANTEAU, BRISK, TUPPENCE, PIPKIN, SPOOLIE, TELLER, MODEM, PAGER, TICKER }

const CREAM := Color(0.92, 0.87, 0.76)
const BEIGE := Color(0.83, 0.76, 0.63)
const PUTTY := Color(0.64, 0.59, 0.50)
const BROWN := Color(0.27, 0.19, 0.15)
const CHARCOAL := Color(0.20, 0.20, 0.22)
const BLACK := Color(0.09, 0.09, 0.10)
const SILVER := Color(0.76, 0.77, 0.79)
const SLATE := Color(0.38, 0.41, 0.46)
const AMBER := Color(1.0, 0.62, 0.12)
const RUST := Color(0.86, 0.36, 0.14)
const RED := Color(1.0, 0.14, 0.08)
const TYPE := ["1234567890-=", "QWERTYUIOP[]", "ASDFGHJKL;:", "ZXCVBNM,./"]

## [case, deck, key, second key], in either finish.
const FINISH := {
	PEMBLE: [[CHARCOAL, BLACK, SLATE, SILVER], [BEIGE, BROWN, CREAM, PUTTY]],
	LODESTAR: [[BLACK, CHARCOAL, CHARCOAL, AMBER], [SLATE, CHARCOAL, SILVER, AMBER]],
	PORTMANTEAU: [[BEIGE, BROWN, CREAM, PUTTY], [SILVER, CHARCOAL, CREAM, SLATE]],
	BRISK: [[CREAM, BROWN, BROWN, RUST], [CHARCOAL, BLACK, CREAM, RUST]],
	TUPPENCE: [[CREAM, BLACK, CREAM, BROWN], [BLACK, SILVER, SILVER, RUST]],
	PIPKIN: [[BLACK, CREAM, BLACK, RUST], [CREAM, BROWN, BLACK, RUST]],
	SPOOLIE: [[BEIGE, CHARCOAL, CREAM, RUST], [BLACK, SLATE, SILVER, RUST]],
	TELLER: [[CREAM, BROWN, CREAM, PUTTY], [CHARCOAL, BLACK, SLATE, SILVER]],
	MODEM: [[BEIGE, BROWN, CREAM, RUST], [SLATE, BLACK, SILVER, AMBER]],
	PAGER: [[CHARCOAL, BLACK, SILVER, SLATE], [RUST, BROWN, CREAM, PUTTY]],
	TICKER: [[RUST, BLACK, RUST, CREAM], [CREAM, BROWN, CREAM, RUST]],
}
static var _built := {}

static func design(kind: int, finish: int) -> Dictionary:
	var name_ := [kind, finish]
	if not _built.has(name_):
		var it := {base = Plastic.new(), base_keys = Plastic.new(), lid = Plastic.new(), lid_keys = Plastic.new(), screens = [], reels = [], stick = null, mouth = null, size = 1.0,
			hinge = Vector3.ZERO, shut = 0.0, open = -2.0, foot = Vector2(2, 1.05), tall = 2.5}
		var c: Array = FINISH[kind][finish]
		[_pemble, _lodestar, _portmanteau, _brisk, _tuppence, _pipkin, _spoolie, _teller, _modem, _pager, _ticker][kind].call(it, c[0], c[1], c[2], c[3])
		for part in ["base", "base_keys", "lid", "lid_keys"]:
			it[part] = it[part].done()
		_built[name_] = it
	return _built[name_]

## A case with a seam around its middle.
static func _shell(on: Plastic, size: Vector3, at: Vector3, color: Color, more := {}) -> void:
	on.box(size, at, color, more.merged({beat = Plastic.SEAM}))

static func _screen(it: Dictionary, on: String, kind: String, place: Transform3D, size: Vector2, crop: Rect2) -> void:
	it.screens.append({on = on, kind = kind, place = place, size = size, crop = crop})

static func _key(on: Plastic, what: String, size: Vector2, at: Vector3, color: Color, tall := 0.13) -> void:
	on.box(Vector3(size.x, tall, size.y), at, color, {r = 0.028, taper = 0.2, gloss = 0.6, beat = clampf(at.x / 4.4 + 0.5, 0, 1) + 0.08 * at.z, label = Labels.letter(what)})

## Four rows of type and a space bar, with the bright key at the end of the second row.
static func _type(on: Plastic, wide: float, deep: float, at: Vector3, color: Color, other: Color, tall := 0.13) -> void:
	var step := Vector2(wide / 13.0, deep / 5.0)
	var cap := step * Vector2(0.86, 0.84)
	for row in 5:
		var z := at.z + (row - 2) * step.y
		if row == 4:
			for k in [[-5.6, 1.6], [-3.9, 1.4], [0.2, 6.4], [4.4, 1.4], [5.9, 1.2]]:
				_key(on, " ", Vector2(step.x * k[1] - step.x * 0.14, cap.y), Vector3(at.x + k[0] * step.x, at.y, z), color if k[1] > 2 else other, tall)
			continue
		var shift: float = [-6.0, -5.7, -5.45, -5.1][row]
		for k in TYPE[row].length():
			_key(on, TYPE[row][k], cap, Vector3(at.x + (shift + k) * step.x, at.y, z), other if k == 0 and row > 0 else color, tall)
		var used: float = shift + TYPE[row].length() - 0.5
		var last := 6.5 - used
		_key(on, " ", Vector2(step.x * last - step.x * 0.14, cap.y), Vector3(at.x + (used + last / 2) * step.x, at.y, z), OWN if row == 2 else other, tall)

static func _ribs(on: Plastic, count: int, size: Vector3, from: Vector3, step: Vector3, color: Color) -> void:
	for k in count:
		on.box(size, from + step * k, color, {r = 0.03})

static func _plate(on: Plastic, n: int, wide: float, at: Vector3, color: Color) -> void:
	on.box(Vector3(wide, 0.03, wide / 4), at, color, {r = 0.012, gloss = 0.8, label = Labels.plate(n)})

static func _lamp(on: Plastic, n: int, at: Vector3, color: Color, size := Vector3(0.12, 0.05, 0.07)) -> void:
	on.box(size, at, color, {r = 0.02, gloss = 0.9, beat = LAMP + n})

## What nobody sees until it turns around: sockets, a row of slots and the lead.
static func _back(on: Plastic, wide: float, at: Vector3) -> void:
	var was := on.frame
	on.frame = was * Transform3D(Vector3(-1, 0, 0), Vector3(0, 0, -1), Vector3(0, -1, 0), at)
	on.box(Vector3(wide, 0.03, 0.2), Vector3.ZERO, BLACK, {r = 0.012})
	for k in 3:
		on.box(Vector3(wide * (0.1 + 0.05 * k), 0.05, 0.11), Vector3(wide * (0.24 * k - 0.32), 0.01, 0), SILVER if k == 1 else SLATE, {r = 0.02})
	on.turned([[0.07, 0.0], [0.07, 0.12], [0.03, 0.16], [0.03, 0.4], [0.0, 0.4]], Vector3(wide * 0.38, 0, 0), BLACK, {sides = 10})
	on.frame = was

static func _hinge(on: Plastic, at: Vector3, color: Color) -> void:
	for side in [-1, 1]:
		on.turned([[0.0, -0.32], [0.10, -0.32], [0.13, -0.29], [0.13, 0.29], [0.10, 0.32], [0.0, 0.32]], at + Vector3(side * 1.35, 0, 0), color,
			{turn = Basis(Vector3.BACK, PI / 2), sides = 14})

## Folds in the middle like a glasses case. A wide, low window of grey-green dots.
static func _pemble(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	_shell(it.base, Vector3(4, 0.34, 2.1), Vector3(0, 0.19, 0), case, {r = 0.12, steps = 3})
	it.base.box(Vector3(3.76, 0.03, 1.42), Vector3(0, 0.365, 0.24), deck, {r = 0.012})
	_type(it.base_keys, 3.6, 1.32, Vector3(0, 0.405, 0.24), key, other, 0.1)
	_plate(it.base, PEMBLE, 1.3, Vector3(-1.15, 0.37, -0.68), deck)
	for k in 4:
		_key(it.base_keys, " ", Vector2(0.28, 0.13), Vector3(0.75 + 0.33 * k, 0.385, -0.68), OWN if k == 3 else other, 0.07)
	_lamp(it.base, 0, Vector3(0.38, 0.38, -0.68), RED)
	_hinge(it.base, Vector3(0, 0.38, -1.02), deck)
	_back(it.base, 1.5, Vector3(0, 0.18, -1.05))
	it.hinge = Vector3(0, 0.38, -1.02)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0.15, 1.05))
	_shell(it.lid, Vector3(4, 0.27, 2.02), Vector3.ZERO, case, {r = 0.12, steps = 3})
	_plate(it.lid, PEMBLE, 1.7, Vector3(-0.9, 0.14, 0.55), case)
	it.lid.box(Vector3(3.7, 0.02, 0.05), Vector3(0, 0.135, 0.86), OWN, {r = 0.008})
	it.lid.frame = INSIDE
	it.lid.box(Vector3(3.76, 0.03, 1.78), Vector3(0, 0, -1.07), deck, {r = 0.012, gloss = 0.7})
	it.lid.box(Vector3(3.5, 0.02, 0.035), Vector3(0, 0.02, -0.32), OWN, {r = 0.008})
	_screen(it, "lid", "lcd", INSIDE * Transform3D(Basis.IDENTITY, Vector3(0, 0.03, -1.14)), Vector2(3.24, 1.22), Rect2(12, 11, 72, 27))
	it.open = -1.98
	it.size = 0.95

## A black slab whose screen lifts out of the middle, in front of cooling ribs.
static func _lodestar(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	_shell(it.base, Vector3(4, 0.42, 3.5), Vector3(0, 0.23, 0), case, {r = 0.05})
	it.base.box(Vector3(4, 0.26, 1.2), Vector3(0, 0.56, -1.15), case, {r = 0.05})
	_ribs(it.base, 19, Vector3(0.1, 0.12, 0.94), Vector3(-1.8, 0.7, -1.16), Vector3(0.2, 0, 0), case)
	it.base.box(Vector3(3.76, 0.03, 1.5), Vector3(0, 0.44, 0.86), deck, {r = 0.012})
	_type(it.base_keys, 3.6, 1.36, Vector3(0, 0.49, 0.86), key, other, 0.13)
	_plate(it.base, LODESTAR, 1.2, Vector3(-1.2, 0.445, -0.14), case)
	for k in 5:
		_lamp(it.base, 10 + 2 * k, Vector3(1.0 + 0.2 * k, 0.45, -0.14), AMBER)
	_back(it.base, 2.8, Vector3(0, 0.34, -1.75))
	it.hinge = Vector3(0, 0.46, -0.5)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0.12, 1.12))
	it.lid.box(Vector3(4, 0.22, 2.2), Vector3.ZERO, case, {r = 0.05, steps = 2})
	it.lid.box(Vector3(3.5, 0.02, 1.7), Vector3(0, 0.11, 0), case, {r = 0.008, gloss = 0.75})
	_plate(it.lid, LODESTAR, 1.5, Vector3(0.8, 0.125, 0.55), case)
	it.lid.frame = INSIDE
	it.lid.box(Vector3(3.8, 0.04, 2.0), Vector3(0, 0, -1.12), deck, {r = 0.015, gloss = 0.7})
	it.lid.box(Vector3(2.66, 0.05, 1.66), Vector3(-0.3, 0.02, -1.14), BLACK, {r = 0.02, gloss = 0.85})
	_ribs(it.lid, 6, Vector3(0.5, 0.05, 0.05), Vector3(1.5, 0.03, -1.6), Vector3(0, 0, 0.11), BLACK)
	it.lid.box(Vector3(0.5, 0.05, 0.16), Vector3(1.5, 0.03, -0.62), OWN, {r = 0.02})
	_screen(it, "lid", "amber", INSIDE * Transform3D(Basis.IDENTITY, Vector3(-0.3, 0.05, -1.14)), Vector2(2.46, 1.46), Rect2(20, 8, 56, 33))
	it.open = -1.9
	it.foot = Vector2(2, 1.75)
	it.size = 0.9

## The size of a sewing machine. The keyboard is its front door.
static func _portmanteau(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	it.base.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0, -0.85))
	_shell(it.base, Vector3(3.9, 1.96, 1.7), Vector3(0, 1.02, 0), case, {r = 0.17, steps = 3})
	_ribs(it.base, 9, Vector3(0.09, 0.06, 1.1), Vector3(0.5, 2.0, 0), Vector3(0.15, 0, 0), case)
	for side in [-1, 1]:
		it.base.box(Vector3(0.16, 0.3, 0.24), Vector3(side * 0.95 - 0.55, 2.1, 0), deck, {r = 0.05})
	it.base.box(Vector3(2.1, 0.14, 0.3), Vector3(-0.55, 2.28, 0), deck, {r = 0.06})
	_back(it.base, 2.6, Vector3(0, 0.45, -0.85))
	it.base.frame *= Transform3D(FRONT.basis, Vector3(0, 1.02, 0.85))
	it.base.box(Vector3(3.64, 0.06, 1.7), Vector3(0, 0, 0), deck, {r = 0.03, gloss = 0.6})
	it.base.box(Vector3(1.72, 0.12, 1.42), Vector3(-0.1, 0.02, -0.04), case, {r = 0.06, steps = 2})
	for side in [-1, 1]:
		for k in 2 if side > 0 else 1:
			var at := Vector3(-1.4 if side < 0 else 1.28, 0.03, 0.44 * k - 0.38)
			it.base.box(Vector3(0.78, 0.05, 0.36), at, BLACK, {r = 0.02, gloss = 0.7})
			it.base.box(Vector3(0.66, 0.06, 0.035), at + Vector3(0, 0.01, 0.02), case, {r = 0.012})
			it.base.box(Vector3(0.12, 0.09, 0.15), at + Vector3(0, 0.02, 0.05), case, {r = 0.03})
			_lamp(it.base, 1 if side < 0 else k * 2, at + Vector3(-0.3, 0.02, 0.12), RED, Vector3(0.09, 0.05, 0.06))
	_plate(it.base, PORTMANTEAU, 0.82, Vector3(-1.4, 0.03, 0.5), case)
	for k in 2:
		it.base.turned([[0.13, 0.0], [0.13, 0.1], [0.09, 0.14], [0.0, 0.14]], Vector3(1.1 + 0.36 * k, 0.03, 0.62), OWN if k else case, {sides = 18})
	_screen(it, "base", "green", it.base.frame * Transform3D(Basis.IDENTITY, Vector3(-0.1, 0.085, -0.04)), Vector2(1.46, 1.14), Rect2(26, 7, 44, 34))
	it.hinge = Vector3(0, 0.16, 0.06)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0, 0.94))
	it.lid.box(Vector3(3.9, 0.24, 1.84), Vector3.ZERO, case, {r = 0.08, steps = 2})
	it.lid.box(Vector3(3.62, 0.03, 1.46), Vector3(0, 0.12, 0), deck, {r = 0.012})
	it.lid_keys.frame = it.lid.frame
	_type(it.lid_keys, 3.46, 1.34, Vector3(0, 0.17, 0), key, other)
	it.shut = -1.52
	it.open = 0.02
	it.foot = Vector2(1.95, 1.75)
	it.size = 0.88

## A keyboard with a computer inside, and a small set that nods on its back like a head.
static func _brisk(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	it.base.box(Vector3(4.2, 0.74, 2.5), Vector3(0, 0.39, 0.05), case, {r = 0.09, slope = 0.42, steps = 2})
	it.base.box(Vector3(4.06, 0.1, 2.36), Vector3(0, 0.04, 0.05), BLACK, {r = 0.02})
	var slope := Transform3D(Basis(Vector3.RIGHT, 0.169), Vector3(0, 0.55, 0.05))
	it.base.frame = slope
	it.base_keys.frame = slope
	it.base.box(Vector3(3.9, 0.03, 1.5), Vector3(0, 0, 0.38), deck, {r = 0.012})
	_type(it.base_keys, 3.4, 1.36, Vector3(-0.2, 0.06, 0.38), key, other, 0.15)
	for k in 5:
		_key(it.base_keys, " ", Vector2(0.3, 0.22), Vector3(1.74, 0.05, -0.17 + 0.27 * k), OWN if k == 0 else RUST, 0.13)
	for side in [-1, 1]:
		_ribs(it.base, 7, Vector3(0.07, 0.07, 0.6), Vector3(side * 1.55 - 0.33, 0.01, -0.82), Vector3(0.11, 0, 0), case)
	_plate(it.base, BRISK, 1.1, Vector3(-0.1, 0.01, -0.62), case)
	it.base.frame = Transform3D.IDENTITY
	it.base.turned([[0.5, 0.0], [0.5, 0.1], [0.34, 0.16], [0.3, 0.34], [0.0, 0.34]], Vector3(0, 0.72, -0.62), deck)
	_back(it.base, 2.6, Vector3(0, 0.36, -1.2))
	it.hinge = Vector3(0, 1.02, -0.62)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0.72, 0.1))
	it.lid.box(Vector3(2.06, 1.5, 0.5), Vector3(0, 0, 0.32), case, {r = 0.12, steps = 2})
	it.lid.box(Vector3(1.7, 1.2, 0.8), Vector3(0, 0, -0.2), case, {r = 0.2, steps = 2, taper = 0.12})
	_ribs(it.lid, 6, Vector3(1.0, 0.04, 0.05), Vector3(0, 0.58, -0.45), Vector3(0, 0, 0.1), deck)
	it.lid.frame *= Transform3D(FRONT.basis, Vector3(0, 0, 0.57))
	it.lid.box(Vector3(1.8, 0.05, 1.22), Vector3(0, 0, -0.08), BLACK, {r = 0.02, gloss = 0.7})
	for k in 3:
		it.lid.turned([[0.06, 0.0], [0.06, 0.06], [0.0, 0.08]], Vector3(0.42 + 0.2 * k, 0, 0.62), OWN if k == 2 else deck, {sides = 12})
	_lamp(it.lid, 0, Vector3(-0.8, 0.01, 0.62), RED)
	_screen(it, "lid", "green", it.lid.frame * Transform3D(Basis.IDENTITY, Vector3(0, 0.03, -0.08)), Vector2(1.58, 1.06), Rect2(23, 8, 50, 33.5))
	it.shut = 0.34
	it.open = -0.07
	it.foot = Vector2(2.1, 1.25)
	it.size = 0.94

## Round keys and a red window. It leans back in its cradle, and lies down to rest.
static func _tuppence(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	it.base.box(Vector3(2.6, 0.3, 1.9), Vector3(0, 0.17, 0), other, {r = 0.1, steps = 2})
	it.base.box(Vector3(2.2, 0.16, 0.3), Vector3(0, 0.36, 0.62), other, {r = 0.07})
	it.hinge = Vector3(0, 0.4, 0.4)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0, -1.6))
	_shell(it.lid, Vector3(2.1, 0.42, 3.3), Vector3.ZERO, case, {r = 0.13, steps = 2})
	it.lid.box(Vector3(1.86, 0.05, 0.72), Vector3(0, 0.2, -1.16), BLACK, {r = 0.02, gloss = 0.95})
	it.lid.box(Vector3(1.86, 0.03, 2.16), Vector3(0, 0.205, 0.4), deck, {r = 0.012})
	_plate(it.lid, TUPPENCE, 0.94, Vector3(-0.4, 0.21, -0.72), case)
	it.lid_keys.frame = it.lid.frame
	for row in 5:
		for k in 4:
			var tone := OWN if row == 4 and k == 3 else (other if k == 3 or row == 0 else key)
			var at := Vector3(-0.66 + 0.44 * k, 0.21, -0.45 + 0.42 * row)
			it.lid_keys.turned([[0.18, 0.0], [0.17, 0.08], [0.13, 0.13], [0.07, 0.155], [0.0, 0.16]], at, tone, {sides = 16, gloss = 0.85, beat = 0.25 + 0.16 * k + 0.08 * row})
	_screen(it, "lid", "led", it.lid.frame * Transform3D(Basis.IDENTITY, Vector3(0, 0.23, -1.16)), Vector2(1.72, 0.5), Rect2(0, 49, 48, 14))
	it.shut = 0.14
	it.open = 1.05
	it.tall = 3.0
	it.foot = Vector2(1.3, 1.0)
	it.size = 0.84

## An arcade for one hand, with a stick, two buttons and a hood that swings up from its screen.
static func _pipkin(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	_shell(it.base, Vector3(2.7, 0.62, 2.6), Vector3(0, 0.33, 0.1), case, {r = 0.16, steps = 3})
	it.base.box(Vector3(2.34, 0.04, 1.0), Vector3(0, 0.65, 0.76), deck, {r = 0.015, gloss = 0.8})
	it.base.box(Vector3(2.34, 0.05, 0.06), Vector3(0, 0.66, 1.16), OWN, {r = 0.015})
	it.base.turned([[0.24, 0.0], [0.24, 0.05], [0.16, 0.12], [0.0, 0.13]], Vector3(-0.62, 0.66, 0.76), key, {sides = 20})
	for k in 2:
		it.base_keys.turned([[0.2, 0.0], [0.2, 0.09], [0.15, 0.14], [0.0, 0.15]], Vector3(0.36 + 0.5 * k, 0.65, 0.84 - 0.16 * k), other if k else OWN, {sides = 20, gloss = 0.85, beat = 0.3 + 0.4 * k})
	it.stick = Vector3(-0.62, 0.74, 0.76)
	var back := Transform3D(Basis(Vector3.RIGHT, -0.2), Vector3(0, 0.6, -0.35))
	it.base.frame = back
	it.base.box(Vector3(2.7, 2.1, 0.9), Vector3(0, 0.85, -0.3), case, {r = 0.18, steps = 3})
	for side in [-1, 1]:
		it.base.box(Vector3(0.05, 1.7, 0.6), Vector3(side * 1.35, 0.9, -0.26), other, {r = 0.02})
	it.base.frame = back * Transform3D(FRONT.basis, Vector3(0, 0.86, 0.15))
	it.base.box(Vector3(2.34, 0.05, 1.62), Vector3(0, 0, 0), deck, {r = 0.02, gloss = 0.8})
	it.base.box(Vector3(1.94, 0.06, 1.3), Vector3(0, 0.02, 0.05), BLACK, {r = 0.025, gloss = 0.95})
	_screen(it, "base", "tube", it.base.frame * Transform3D(Basis.IDENTITY, Vector3(0, 0.055, 0.05)), Vector2(1.72, 1.14), Rect2(23, 8, 50, 33))
	it.hinge = back * Vector3(0, 1.88, 0.1)
	# The hood hangs over the screen, and stands up like a sign.
	it.lid.frame = Transform3D(FRONT.basis, Vector3(0, -0.76, 0.12))
	it.lid.box(Vector3(2.5, 0.16, 1.5), Vector3.ZERO, case, {r = 0.07, steps = 2})
	it.lid.box(Vector3(2.2, 0.03, 0.55), Vector3(0, 0.08, 0.2), other, {r = 0.012, gloss = 0.8, label = Labels.plate(PIPKIN)})
	it.lid.box(Vector3(2.2, 0.03, 0.06), Vector3(0, 0.08, -0.2), OWN, {r = 0.012})
	it.shut = -0.2
	it.open = -1.62
	it.tall = 2.9
	it.foot = Vector2(1.35, 1.3)
	it.size = 1.12

## Keeps a program on a cassette. Fat keys along the front, a door that pops up, and reels that turn.
static func _spoolie(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	_shell(it.base, Vector3(3.6, 0.66, 2.7), Vector3(0, 0.36, 0), case, {r = 0.1, steps = 2})
	it.base.box(Vector3(2.3, 0.03, 1.5), Vector3(-0.5, 0.7, -0.4), BLACK, {r = 0.012})
	it.base.box(Vector3(1.96, 0.14, 1.24), Vector3(-0.5, 0.76, -0.4), CREAM, {r = 0.05, label = Labels.tape()})
	it.base.box(Vector3(1.24, 0.03, 0.42), Vector3(-0.5, 0.83, -0.36), BLACK, {r = 0.012, gloss = 0.9})
	for side in [-1, 1]:
		it.reels.append(Vector3(-0.5 + side * 0.4, 0.84, -0.36))
	for k in 6:
		it.base_keys.box(Vector3(0.5, 0.26, 0.44), Vector3(-1.4 + 0.56 * k, 0.72, 0.98), OWN if k == 0 else (other if k == 5 else key), {r = 0.05, taper = 0.08, gloss = 0.65, beat = 0.1 + 0.15 * k})
	for k in 8:
		_lamp(it.base, 10 + k, Vector3(1.05, 0.71, 0.3 - 0.14 * k), RED if k > 5 else AMBER, Vector3(0.3, 0.05, 0.09))
	it.base.box(Vector3(0.42, 0.03, 1.36), Vector3(1.48, 0.69, -0.2), case, {r = 0.012, label = Labels.holes()})
	_plate(it.base, SPOOLIE, 1.0, Vector3(1.2, 0.7, -1.08), case)
	it.hinge = Vector3(-0.5, 0.72, -1.14)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0.16, 0.76))
	for side in [-1, 1]:
		it.lid.box(Vector3(0.34, 0.1, 1.54), Vector3(side * 1.0, 0, 0), deck, {r = 0.04})
		it.lid.box(Vector3(1.7, 0.1, 0.44), Vector3(0, 0, side * 0.55), deck, {r = 0.04})
	it.lid.box(Vector3(0.7, 0.04, 0.1), Vector3(0, 0.05, 0.6), OWN, {r = 0.015})
	it.shut = 0.0
	it.open = -0.62
	it.foot = Vector2(1.8, 1.35)

## It stands between two others, counts them in and has a pet inside.
static func _teller(it: Dictionary, case: Color, deck: Color, _key: Color, other: Color) -> void:
	it.base.turned([[1.0, 0.0], [1.0, 0.12], [0.8, 0.2], [0.34, 0.24], [0.3, 0.5], [0.0, 0.5]], Vector3(0, 0.02, 0), deck)
	it.hinge = Vector3(0, 0.45, 0)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 1.2, 0))
	it.lid.box(Vector3(2.3, 2.3, 0.5), Vector3(0, 0, 0.1), case, {r = 0.2, steps = 3})
	it.lid.box(Vector3(1.8, 1.8, 0.7), Vector3(0, 0, -0.2), case, {r = 0.25, steps = 2})
	it.lid.box(Vector3(0.5, 0.12, 0.3), Vector3(0.6, 1.18, 0.1), OWN, {r = 0.05})
	for side in [-1, 1]:
		it.lid.turned([[0.03, 0.0], [0.03, 0.9], [0.0, 0.9]], Vector3(-0.5, 1.1, 0), other, {sides = 8, turn = Basis(Vector3.BACK, side * 0.42)})
		it.lid.turned([[0.0, -0.09], [0.07, -0.06], [0.09, 0.0], [0.07, 0.06], [0.0, 0.09]], Vector3(-0.5, 1.1, 0) + Basis(Vector3.BACK, side * 0.42) * Vector3(0, 0.92, 0), OWN, {sides = 12})
	it.lid.frame *= Transform3D(FRONT.basis, Vector3(0, 0, 0.35))
	it.lid.box(Vector3(2.0, 0.05, 2.0), Vector3.ZERO, BLACK, {r = 0.02, gloss = 0.95})
	_screen(it, "lid", "own", it.lid.frame * Transform3D(Basis.IDENTITY, Vector3(0, 0.03, 0)), Vector2(1.84, 1.84), Rect2(32, 8, 32, 32))
	it.shut = 0.5
	it.open = -0.06
	it.tall = 3.0
	it.foot = Vector2(1.0, 0.7)

## It talks down a telephone. The receiver lies in two rubber cups and lifts to sing, and lamps show how loud.
static func _modem(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	_shell(it.base, Vector3(3.7, 0.62, 2.4), Vector3(0, 0.33, 0), case, {r = 0.14, steps = 3})
	it.base.box(Vector3(3.4, 0.03, 1.36), Vector3(0, 0.645, -0.38), deck, {r = 0.012})
	for side in [-1, 1]:
		it.base.turned([[0.62, 0.0], [0.62, 0.14], [0.55, 0.26], [0.44, 0.24], [0.36, 0.08], [0.0, 0.06]], Vector3(side * 1.05, 0.65, -0.4), BLACK, {gloss = 0.25})
	for k in 8:
		_lamp(it.base, 10 + k, Vector3(-1.47 + 0.42 * k, 0.66, 0.42), RED if k > 5 else AMBER, Vector3(0.3, 0.06, 0.12))
	_back(it.base, 2.4, Vector3(0, 0.33, -1.2))
	var slope := Transform3D(Basis(Vector3.RIGHT, 0.8), Vector3(0, 0.56, 0.98))
	it.base.frame = slope
	it.base_keys.frame = slope
	it.base.box(Vector3(3.4, 0.3, 0.74), Vector3.ZERO, case, {r = 0.09, steps = 2})
	it.base.box(Vector3(1.9, 0.04, 0.58), Vector3(-0.62, 0.15, 0), BLACK, {r = 0.015, gloss = 0.95})
	_screen(it, "base", "led", slope * Transform3D(Basis.IDENTITY, Vector3(-0.62, 0.175, 0)), Vector2(1.72, 0.48), Rect2(0, 49, 48, 14))
	for k in 3:
		_key(it.base_keys, " ", Vector2(0.34, 0.4), Vector3(0.64 + 0.42 * k, 0.2, 0), OWN if k == 2 else key, 0.14)
	it.hinge = Vector3(0, 0.98, -1.05)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0, 0.65))
	it.lid.box(Vector3(3.0, 0.32, 0.56), Vector3(0, 0.3, 0), other, {r = 0.15, steps = 3})
	for side in [-1, 1]:
		it.lid.turned([[0.0, -0.06], [0.4, -0.06], [0.47, 0.0], [0.47, 0.2], [0.36, 0.36], [0.0, 0.38]], Vector3(side * 1.05, 0, 0), other)
	it.lid.box(Vector3(0.34, 0.16, 0.9), Vector3(0, 0.2, -0.42), deck, {r = 0.05})
	_plate(it.lid, MODEM, 1.2, Vector3(0, 0.46, 0), deck)
	it.open = -0.8
	it.foot = Vector2(1.85, 1.2)
	it.size = 1.0

## Clips on a belt and chirps. It leans in its cradle, one line of dots wide awake.
static func _pager(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	it.base.box(Vector3(2.6, 0.34, 1.7), Vector3(0, 0.19, 0), other, {r = 0.12, steps = 2})
	it.base.box(Vector3(2.9, 0.22, 0.36), Vector3(0, 0.4, 0.56), other, {r = 0.09, steps = 2})
	it.hinge = Vector3(0, 0.42, 0.34)
	it.lid.frame = Transform3D(Basis.IDENTITY, Vector3(0, 0, -1.12))
	_shell(it.lid, Vector3(3.3, 0.56, 2.3), Vector3.ZERO, case, {r = 0.2, steps = 3})
	it.lid.box(Vector3(2.9, 0.05, 1.24), Vector3(0, 0.27, -0.34), BLACK, {r = 0.02, gloss = 0.95})
	it.lid.box(Vector3(2.9, 0.03, 0.05), Vector3(0, 0.275, 0.36), OWN, {r = 0.012})
	_plate(it.lid, PAGER, 1.0, Vector3(-0.92, 0.28, 0.66), case)
	_ribs(it.lid, 5, Vector3(0.05, 0.05, 0.34), Vector3(-0.2, 0.27, 0.68), Vector3(0.12, 0, 0), deck)
	it.lid_keys.frame = it.lid.frame
	for k in 2:
		it.lid_keys.turned([[0.2, 0.0], [0.19, 0.09], [0.14, 0.14], [0.0, 0.16]], Vector3(0.72 + 0.52 * k, 0.27, 0.7), OWN if k else key, {sides = 20, gloss = 0.85, beat = 0.6 + 0.2 * k})
	_lamp(it.lid, 1, Vector3(1.2, 0.2, -1.12), RED, Vector3(0.3, 0.12, 0.1))
	it.lid.box(Vector3(0.7, 0.1, 1.5), Vector3(0, -0.36, 0.1), SILVER, {r = 0.04, gloss = 0.9})
	it.lid.box(Vector3(0.7, 0.2, 0.2), Vector3(0, -0.3, -0.6), SILVER, {r = 0.04, gloss = 0.9})
	_screen(it, "lid", "lcd", it.lid.frame * Transform3D(Basis.IDENTITY, Vector3(0, 0.3, -0.34)), Vector2(2.66, 1.0), Rect2(12, 11, 72, 27))
	it.shut = 0.14
	it.open = 1.05
	it.foot = Vector2(1.65, 0.9)
	it.size = 1.05

## It adds up out loud: a paper strip comes out of its mouth. One skin, and round keys that swell out of it.
static func _ticker(it: Dictionary, case: Color, deck: Color, key: Color, other: Color) -> void:
	var stand := Transform3D(Basis(Vector3.RIGHT, -0.16), Vector3(0, 1.14, -0.2))
	it.base.box(Vector3(3.0, 0.2, 1.8), Vector3(0, 0.11, -0.05), deck, {r = 0.09, steps = 2})
	it.base.frame = stand
	it.base.box(Vector3(3.3, 2.1, 1.5), Vector3.ZERO, case, {r = 0.34, steps = 4, gloss = 0.35})
	_ribs(it.base, 7, Vector3(0.9, 0.05, 0.06), Vector3(-0.6, 1.05, -0.3), Vector3(0, 0, 0.12), case)
	_plate(it.base, TICKER, 1.0, Vector3(0.72, 1.05, 0.02), case)
	_back(it.base, 2.0, Vector3(0, -0.5, -0.75))
	var face := stand * Transform3D(FRONT.basis, Vector3(0, 0, 0.75))
	it.base.frame = face
	it.base.box(Vector3(1.76, 0.07, 1.16), Vector3(-0.46, 0, -0.28), BLACK, {r = 0.035, gloss = 0.95})
	_screen(it, "base", "tube", face * Transform3D(Basis.IDENTITY, Vector3(-0.46, 0.04, -0.28)), Vector2(1.56, 0.98), Rect2(26, 9, 44, 27.6))
	it.base.box(Vector3(2.34, 0.06, 0.3), Vector3(0, 0, 0.64), BLACK, {r = 0.028, gloss = 0.8})
	it.base.box(Vector3(2.5, 0.16, 0.1), Vector3(0, 0.03, 0.83), other, {r = 0.045, steps = 2})
	it.base_keys.frame = face
	for row in 3:
		for k in 2:
			it.base_keys.turned([[0.22, 0.0], [0.19, 0.05], [0.16, 0.14], [0.12, 0.17], [0.06, 0.15], [0.0, 0.14]], Vector3(0.74 + 0.46 * k, -0.01, -0.68 + 0.4 * row),
				OWN if row == 2 and k == 1 else (other if row == 0 else key), {sides = 20, gloss = 0.5, beat = 0.6 + 0.15 * k + 0.1 * row})
	it.mouth = face * Vector3(0, 0, 0.7)
	# The upper lip is clear, and lifts to sing.
	it.hinge = face * Vector3(0, 0.03, 0.46)
	it.lid.frame = Transform3D(FRONT.basis, Vector3(0, -0.13, 0.03))
	it.lid.box(Vector3(2.44, 0.05, 0.3), Vector3.ZERO, deck, {r = 0.022, gloss = 0.95})
	it.lid.box(Vector3(2.2, 0.03, 0.04), Vector3(0, 0.03, 0.08), OWN, {r = 0.012})
	it.open = -1.35
	it.foot = Vector2(1.65, 1.0)
	it.size = 1.02

## A stick with the bright ball on top.
static func stick() -> ArrayMesh:
	if not _built.has("stick"):
		var it := Plastic.new()
		it.turned([[0.045, 0.0], [0.045, 0.5], [0.0, 0.5]], Vector3.ZERO, SILVER, {sides = 10, gloss = 0.95})
		it.turned([[0.0, -0.17], [0.1, -0.14], [0.155, -0.07], [0.17, 0.0], [0.155, 0.07], [0.1, 0.14], [0.0, 0.17]], Vector3(0, 0.58, 0), OWN, {sides = 18, gloss = 0.95})
		_built.stick = it.done()
	return _built.stick

## The hub of a reel, with six teeth so that one sees it turn.
static func reel() -> ArrayMesh:
	if not _built.has("reel"):
		var it := Plastic.new()
		it.turned([[0.17, 0.0], [0.17, 0.05], [0.11, 0.06], [0.10, 0.0], [0.0, 0.0]], Vector3.ZERO, CREAM, {sides = 18})
		for k in 6:
			var turn := Basis(Vector3.UP, k * TAU / 6)
			it.box(Vector3(0.09, 0.05, 0.045), turn * Vector3(0.085, 0.04, 0), CREAM, {r = 0.01, turn = turn})
		_built.reel = it.done()
	return _built.reel
