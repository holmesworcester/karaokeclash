extends RefCounted
## One woolly mammoth. A machine says where its feet are and what it thinks of it; weight, hair and trunk follow late.

const Pieces := preload("res://themes/mammoths/pieces.gd")
const HIPS := [Vector2(22, -51), Vector2(37, -48), Vector2(-39, -51), Vector2(-27, -48)]   ## Near and far foreleg, near and far hind leg.
const STAND := [Vector2(23, 0), Vector2(39, -3), Vector2(-40, 0), Vector2(-25, -3)]
const TURN := [0.25, 0.75, 0.0, 0.5]     ## When each foot lands in a stride: near hind, near fore, far hind, far fore.
const DOWN := 0.70                       ## How much of a stride a foot stays on the ground.
const HALF := 26.0                       ## Of a leg.
const JOINTS := 12
const TRUNK := 6.4                       ## From one joint to the next.
const NECK := Vector2(44, -84)
## Which way the trunk points at four places from its root to its tip: 90 is down, 0 is forward, -90 is up.
const HANG := [86.0, 95.0, 80.0, 28.0]
const DOZE := [90.0, 94.0, 92.0, 78.0]
const TRUMPET := [38.0, -22.0, -62.0, -96.0]
const TUCK := [82.0, 60.0, 98.0, 175.0]
const HOLD := [40.0, 2.0, -26.0, -62.0]
const REACH := [70.0, 34.0, 8.0, 24.0]

var at := Vector2.ZERO           ## The ground between its feet.
var size := 1.0
var flip := 1.0                  ## -1 looks to the left.
var turn := 0.0                  ## Of the body, about its middle.
var roll := 0.0                  ## Of all of it, about its feet: for a mammoth that stands on a wall.
var squash := 0.0                ## Above 0 it is pressed down.
var feet := []                   ## Where they should be, in its own units.
var nod := 0.0                   ## Of the head, down is above 0.
var trunk: Array = HANG
var trunk_wave := 0.0            ## How far a wave runs along it, in degrees.
var lid := 0.45                  ## 0 wide open, 1 shut.
var look := Vector2.ZERO         ## From -1 to 1.
var worry := 0.0
var mouth := 0.0
var wind := 0.0                  ## From the front, 0 to 1: it lays the hair flat.
var goggles := -1.0              ## 0 on its forehead, 1 over its eyes, and below 0 it has none.
var wears: Array = []            ## Pieces on its head.
var dressed: Array = []          ## Pieces on its body.
var grip := Vector2.INF          ## Where the end of the trunk is, in the machine's units, if it holds on to something, and
var firm := 0.0                  ## how firmly.
var holds := ""                  ## What the trunk has: "cup".
var tip := Vector2.ZERO          ## The end of the trunk in the machine's units, and
var tip_way := Vector2.RIGHT     ## where it points.
var _bent := PackedFloat32Array()
var _speed := PackedFloat32Array()
var _hair := Vector2.ZERO
var _hair_speed := Vector2.ZERO
var _ear := 0.0
var _ear_speed := 0.0
var _tail := 0.0
var _tail_speed := 0.0
var _head := 0.0
var _head_speed := 0.0
var _lid := 0.45
var _was := Vector2.INF
var _moved := Vector2.ZERO
var _seed := 0.0

func _init(seed_ := 0.0) -> void:
	_seed = seed_
	feet = STAND.duplicate()
	for k in JOINTS:
		_bent.append(deg_to_rad(_way(HANG, k)))
		_speed.append(0.0)

func _way(pose: Array, k: int) -> float:
	var s := k / (JOINTS - 1.0) * 3
	var n := mini(int(s), 2)
	return lerpf(pose[n], pose[n + 1], smoothstep(0, 1, s - n))

static func mixed(a: Array, b: Array, t: float) -> Array:
	return [lerpf(a[0], b[0], t), lerpf(a[1], b[1], t), lerpf(a[2], b[2], t), lerpf(a[3], b[3], t)]

## Feet for a walk on the spot: `phase` counts strides, `long` is how far a foot goes back on the ground, and
## `floor_(x)` says how high the ground is there.
func walk(phase: float, long: float, much: float, floor_: Callable) -> void:
	for k in 4:
		var t := fposmod(phase - TURN[k], 1.0)
		var x: float
		var lift := 0.0
		if t < DOWN:
			x = lerpf(long / 2, -long / 2, t / DOWN)
		else:
			var u := (t - DOWN) / (1 - DOWN)
			x = lerpf(-long / 2, long / 2, u * u * (3 - 2 * u))
			lift = 9.0 * pow(sin(PI * u), 1.3)
		var spot: Vector2 = STAND[k] + Vector2(x * much, 0)
		feet[k] = Vector2(spot.x, floor_.call(spot.x) + STAND[k].y - lift * much)

func step(delta: float, clock: float) -> void:
	var moved := (at - _was) / maxf(delta, 0.001) if _was != Vector2.INF else Vector2.ZERO
	var push := ((moved - _moved) / maxf(delta, 0.001)).limit_length(9000) / size
	push.x *= flip
	_was = at
	_moved = moved
	var fall := clampf(moved.y / size / 260.0, -1.2, 1.2)
	# What hangs, hangs down, also from a mammoth on its side.
	var down := Vector2(sin(roll) * flip, cos(roll))
	var lean := down.angle() - PI / 2
	# Hair lags behind whatever the body does.
	_hair_speed += ((down - Vector2.DOWN) * 9 + Vector2(-push.x * 0.010, -fall * 7.0 - push.y * 0.002) + Vector2(sin(clock * 1.7 + _seed) * 0.5 - 12 * wind, -4 * wind) - _hair) * 130 * delta - _hair_speed * 9 * delta
	_hair = (_hair + _hair_speed * delta).limit_length(12)
	_ear_speed += (0.05 * sin(clock * 0.9 + _seed) - fall * 0.75 + 0.5 * maxf(0, sin(clock * 0.43 + _seed * 3) - 0.97) * 30 * sin(clock * 22) * 0.1 - 0.7 * wind - _ear) * 170 * delta - _ear_speed * 11 * delta
	_ear += _ear_speed * delta
	_tail_speed += (0.18 * sin(clock * 1.3 + _seed) - fall * 0.8 - push.x * 0.0004 + 0.7 * wind - _tail) * 90 * delta - _tail_speed * 6 * delta
	_tail += _tail_speed * delta
	_head_speed += (nod - fall * 0.10 - _head) * 150 * delta - _head_speed * 16 * delta
	_head += _head_speed * delta
	for k in JOINTS:
		var s := k / (JOINTS - 1.0)
		var want := deg_to_rad(_way(trunk, k) + trunk_wave * s * sin(clock * 5.0 - s * 4.2)) + lean * s - fall * 0.9 * s + push.x * 0.00035 * s + 0.05 * s * sin(clock * 1.1 - s * 2.5 + _seed)
		var tight := lerpf(210.0, 62.0, s)
		_speed[k] += (want - _bent[k]) * tight * delta - _speed[k] * 2.0 * sqrt(tight) * 0.62 * delta
		_bent[k] += _speed[k] * delta
	var wink := 1.0 if fposmod(clock + _seed * 1.7, 4.3) < 0.13 else 0.0
	_lid = lerpf(_lid, maxf(lid, wink), 1 - exp(-delta * (30 if wink > lid else 14)))

func frame() -> Transform2D:
	return Transform2D(roll, Vector2(size * flip, size), 0, at)

func draw(pen: Pieces, tint := Color(0, 0, 0, 1)) -> void:
	var here := frame()
	var mid := Vector2(-2, -58)
	var body := here * Pieces.place(mid + Vector2(0, 20 * squash), turn, Vector2(1 + 0.10 * squash, 1 - 0.16 * squash)) * Pieces.place(-mid)
	var head := body * Pieces.place(NECK, _head) * Pieces.place(-NECK)
	var back := Color(tint.r, clampf(tint.g + 0.62, 0, 1), tint.b, tint.a)
	pen.put("tusk", head * Pieces.place(Vector2(71, -68), -0.10, Vector2(0.94, 0.94)), Color(back.r, 0.35, back.b, back.a))
	_leg(pen, here, body, 1, back)
	_leg(pen, here, body, 3, back)
	var tail := PackedVector2Array()
	var spot := Vector2(-50, -62)
	for k in 6:
		tail.append(spot)
		spot += Vector2.from_angle(PI / 2 + 0.34 + _tail * (0.4 + k * 0.25) - 0.05 * k) * 7.0
	pen.bend("tail", body, tail, tint)
	_leg(pen, here, body, 0, tint)
	_leg(pen, here, body, 2, tint)
	pen.net("body", body, 6, func(p: Vector2) -> Vector2:
		var low := clampf((p.y + 74) / 50, 0, 1)
		return _hair * low * low * (1.0 + 0.25 * sin(p.x * 0.12)), tint)
	for it in dressed:
		pen.put(it, body, tint)
	pen.put("lip", head * Pieces.place(Vector2(55, -61), 0.42 * mouth), tint)
	pen.put("head", head, tint)
	_eye(pen, head, tint)
	for it in wears:
		pen.put(it, head, tint)
	if goggles >= 0:
		pen.put("goggles", head * Pieces.place(Vector2(-3, -15) * (1 - goggles)), tint)
	pen.put("ear", head * Pieces.place(Vector2(47, -88), 0.10 - _ear), tint)
	_nose(pen, head, tint)
	pen.put("tusk", head * Pieces.place(Vector2(63, -65)), tint)

func _leg(pen: Pieces, here: Transform2D, body: Transform2D, k: int, tint: Color) -> void:
	var hip: Vector2 = here.affine_inverse() * (body * HIPS[k])
	var foot: Vector2 = feet[k]
	var sole := foot + Vector2(0, -8)
	var d := sole - hip
	var reach := minf(d.length(), HALF * 2 - 8.2)
	var way := d.normalized()
	var out := sqrt(maxf(0, pow((HALF * 2 - 8) / 2, 2) - reach * reach / 4))
	var knee := hip + way * reach / 2 + way.orthogonal() * out
	sole = hip + way * reach
	var spine := PackedVector2Array()
	for n in 7:
		var t := n / 6.0
		var bent := hip.lerp(knee, t).lerp(knee.lerp(sole, t), t)
		spine.append(bent)
	spine.append(sole + Vector2(0, 8).rotated((way.angle() - PI / 2) * 0.35))
	pen.bend("foreleg" if k < 2 else "hindleg", here, spine, tint)

func _nose(pen: Pieces, head: Transform2D, tint: Color) -> void:
	var spine := PackedVector2Array([Vector2(70.0, -75)])
	for k in JOINTS:
		spine.append(spine[k] + Vector2.from_angle(_bent[k]) * TRUNK)
	if firm > 0 and grip != Vector2.INF:     # Bend it until it reaches.
		var off := head.affine_inverse() * grip - spine[JOINTS]
		for k in range(1, JOINTS + 1):
			spine[k] += off * firm * smoothstep(0, 1, k / float(JOINTS))
	var end := head * spine[JOINTS]
	tip_way = (end - head * spine[JOINTS - 1]).normalized()
	tip = end + tip_way * 3 * size
	pen.bend("trunk", head, spine, tint)
	if holds == "cup":
		pen.put("cup", Pieces.place(tip + Vector2(0, 1) * size, 0.5 * flip * (sin(tip_way.angle()) - 0.6) * 0.4, Vector2(-flip, 1) * size), tint)

func _eye(pen: Pieces, head: Transform2D, tint: Color) -> void:
	pen.put("pupil", head * Pieces.place(Vector2(61.9, -86.4) + look.limit_length(1.0) * Vector2(1.5, 1.2)), tint)
	pen.put("lid", head * Pieces.place(Vector2(61.8, lerpf(-90.6, -84.8, _lid)), 0.10 * worry), tint)
	pen.put("brow", head * Pieces.place(Vector2(61.2, -93.4 - 2.2 * worry + 1.6 * _lid), -0.34 * worry), tint)
