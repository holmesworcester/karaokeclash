extends Node2D
## A war that passes behind the wall like weather, too big for the window: a locomotive on legs, a gun on rails, a tank, and after a
## good line a flying dome. Nobody is in them.

const Unicorn := preload("res://themes/moonwar/unicorn.gd")
## The pieces, in points of the machines. Their picture has two pixels for each.
const AT := {loco = Rect2(4, 4, 800, 420), dome = Rect2(808, 4, 792, 370), shin = Rect2(4, 428, 70, 358), tank = Rect2(78, 428, 800, 330), thigh = Rect2(882, 428, 86, 278),
	gun = Rect2(4, 790, 960, 250), barrel = Rect2(4, 1044, 900, 110), wheel = Rect2(908, 1044, 100, 100), foot = Rect2(1012, 1044, 150, 60)}
const TRACK := [Vector2(43, 196), Vector2(62, 158), Vector2(258, 48), Vector2(306, 36), Vector2(636, 36), Vector2(680, 52), Vector2(750, 126), Vector2(754, 170), Vector2(716, 268), Vector2(120, 282)]
const PARADE := ["walker", "gun", "walker", "tank"]
const OPENS := [0, 1, 3, 2]  ## Which of them a window starts with, on its way into the gap beside the house.
const PACE := 0.05         ## Heights of the window in a beat.
const GAP := 2.3           ## From one machine to the next.
const EDGE := 0.95         ## Out of sight.
const WALKER := 0.00130    ## The size of one of its points.
const STEP := 400.0        ## Its legs, from the hip to the ground.
const HIP := 232.0
const REACH := PACE * 1.5
const FLIGHT := 16.0       ## Beats that the dome takes to cross the sky.

var art: Dictionary
var wide := 1.0            ## In heights of the window, and so is every place here.
var first := 0
var beat := 0.0
var began := INF           ## The first beat that was seen here.
var flown := -INF          ## The beat on which the dome set out.
var recoil := Vector2.ZERO
var muzzle := Vector2.INF  ## Where the gun's mouth is, if there is a gun.

func _init(art_: Dictionary, print_: ShaderMaterial, wide_: float, first_: int) -> void:
	art = art_
	material = print_
	wide = wide_
	first = OPENS[first_]
	draw.connect(_paint)

func tick(beat_: float, delta: float) -> void:
	beat = beat_
	began = minf(began, beat)
	recoil = Unicorn.spring(recoil, 0, 7, 0.75, delta)
	queue_redraw()

## Where machine k of the parade is.
func _where(k: int, at_beat: float) -> float:
	return wide + EDGE - fposmod((at_beat - began) * PACE + (0.43 + first - k) * GAP, PARADE.size() * GAP)

func _seen(x: float) -> bool:
	return x > -EDGE and x < wide + EDGE

## Where a near foot comes down on this beat, or INF. The fore one has the first beat of the bar and the hind one the third.
func tread(at_beat: int) -> float:
	for k in PARADE.size():
		var x := _where(k, at_beat)
		if PARADE[k] == "walker" and _seen(x) and at_beat % 2 == 0:
			var foot := x + (-HIP if at_beat % 4 == 0 else HIP) * WALKER - REACH
			if foot > 0.0 and foot < wide:
				return foot
	return INF

## What stands in the sky, so that a flash can be behind it.
func shape() -> float:
	for k in PARADE.size():
		var x := _where(k, beat)
		if x > -0.3 and x < wide + 0.3:
			return clampf(x, 0.1, wide - 0.1)
	return INF

## The gun fires away over the hills. Nobody is there.
func fire() -> bool:
	if muzzle == Vector2.INF:
		return false
	recoil = Vector2(1, 0)
	return true

func fly() -> bool:
	if beat - flown < FLIGHT * 1.5:
		return false
	flown = beat
	return true

func _paint() -> void:
	muzzle = Vector2.INF
	for k in PARADE.size():
		var x := _where(k, beat)
		if _seen(x):
			call("_" + PARADE[k], x)
	if beat - flown < FLIGHT:
		_dome(lerpf(wide + EDGE, -EDGE, (beat - flown) / FLIGHT))
	draw_set_transform_matrix(Transform2D.IDENTITY)

func _piece(name_: String, frame: Transform2D, at_: Vector2, mist := 0.0) -> void:
	var from: Rect2 = AT[name_]
	draw_set_transform_matrix(frame)
	draw_texture_rect_region(art.war, Rect2(at_, from.size), Rect2(from.position * 2, from.size * 2), Color(mist, 0, 0))

func _walker(x: float) -> void:
	var s := WALKER
	var part := fposmod(beat, 2.0)
	# The whole weight comes down on one and on three.
	var bob := 0.022 * exp(-part * 4.0) * cos(part * 9.0)
	var hip := Vector2(x, 0.735 - STEP * s + bob)
	var body := Transform2D(0.012 * sin(PI * beat / 2) + bob * 0.5, Vector2(s, s), 0, hip)
	for far in [true, false]:
		if not far:
			_piece("loco", body, Vector2(-383, -300))
			_steam(body * Vector2(-330, 40), part)
		for back in [false, true]:
			var turn := fposmod(beat / 4 + (0.5 if far != back else 0.0), 1.0)
			var foot := Vector2(lerpf(-REACH, REACH, turn / 0.75), 0)
			if turn > 0.75:
				# It hangs in the air, and then it comes down on the beat.
				var u := (turn - 0.75) * 4
				foot = Vector2(lerpf(REACH, -REACH, smoothstep(0.0, 0.92, u)), -0.13 * sin(PI * pow(u, 0.75)))
			var root := body * Vector2(HIP if back else -HIP, 4 if far else 14)
			var down := Vector2(root.x + foot.x, 0.735 + foot.y - (0.012 if far else 0.0))
			_leg(root, down, s, 0.30 if far else 0.0, -1.0 if back else 1.0)
			if not far and turn < 0.5:
				_dust(down, turn * 4)

## Steam from the cylinders, blown out with every step.
func _steam(from: Vector2, part: float) -> void:
	for k in 3:
		var age := (k * 2 + part) / 6.0
		var big := 0.0004 + 0.0014 * sqrt(age)
		var turned := int(floorf(beat / 2)) - k
		draw_set_transform(from + Vector2(-0.05 - 0.10 * sqrt(age) + 0.25 * age * age, 0.02 - 0.10 * age), turned * 2.4, Vector2(big, big))
		draw_texture_rect_region(art.smoke, Rect2(-128, -128, 256, 256), Rect2(256 * (turned & 1), 0, 256, 256), Color(0.75, 0, 0, 0.8 * minf(1, age * 20) * (1 - age)))

## Earth and mist jump up where a foot came down, `age` beats ago.
func _dust(foot: Vector2, age: float) -> void:
	for side in [-1.0, 1.0]:
		var big := 0.0003 + 0.0007 * sqrt(age)
		draw_set_transform(foot + Vector2(side * (0.05 + 0.12 * sqrt(age)), -0.03 - 0.03 * sqrt(age)), side * age, Vector2(big * side, big * 0.7))
		draw_texture_rect_region(art.smoke, Rect2(-128, -128, 256, 256), Rect2(0 if side < 0 else 256, 0, 256, 256), Color(0.9, 0, 0, 0.9 * maxf(0, 1 - age / 1.9)))

func _leg(hip: Vector2, foot: Vector2, s: float, mist: float, bend: float) -> void:
	var a := 250.0 * s
	var b := 330.0 * s
	var way := foot - hip
	var d := clampf(way.length(), 0.1 * a, (a + b) * 0.999)
	var angle := way.angle() + bend * acos(clampf((a * a + d * d - b * b) / (2 * a * d), -1, 1))
	var knee := hip + Vector2.from_angle(angle) * a
	_piece("shin", Transform2D((foot - knee).angle() - PI / 2, Vector2(s, s), 0, knee), Vector2(-35, -14), mist)
	_piece("thigh", Transform2D(angle - PI / 2, Vector2(s, s), 0, hip), Vector2(-43, -14), mist)
	_piece("wheel", Transform2D(angle * 2, Vector2(s, s) * 0.70, 0, knee), Vector2(-50, -50), mist)
	_piece("wheel", Transform2D(angle * 2, Vector2(s, s) * 0.80, 0, hip), Vector2(-50, -50), mist)
	_piece("foot", Transform2D(0, Vector2(s, s), 0, foot), Vector2(-75, -46), mist)

func _gun(x: float) -> void:
	var s := 0.00172
	var frame := Transform2D(0, Vector2(s, s), 0, Vector2(x, 0.728))
	var barrel := frame * Transform2D(0.50 + 0.03 * sin(beat * 0.2), Vector2(-1, 1), 0, Vector2(-10, -248)) * Transform2D(0, Vector2(-300 - 70 * recoil.x, -55))
	_piece("barrel", barrel, Vector2.ZERO)
	_piece("gun", frame, Vector2(-480, -262))
	for k in 12:
		var at_ := Vector2(-404 + 61.0 * k + 26 * (k / 3), -46)
		_piece("wheel", frame * Transform2D(-beat * PACE / s / 34 + k, Vector2(0.68, 0.68), 0, at_), Vector2(-50, -50))
	muzzle = barrel * Vector2(890, 55)

func _tank(x: float) -> void:
	var s := 0.00190
	var frame := Transform2D(0.012 * sin(PI * beat / 2), Vector2(s, s), 0, Vector2(x, 0.745 - 0.005 * absf(sin(PI * beat))))
	_piece("tank", frame, Vector2(-400, -300))
	# The plates of the track lie still on the ground, and the tank rolls over them.
	var on := fposmod(-beat * PACE / s, 30.0)
	for k in TRACK.size():
		var a: Vector2 = TRACK[k]
		var b: Vector2 = TRACK[(k + 1) % TRACK.size()]
		var long := a.distance_to(b)
		var way := (b - a) / long
		while on < long:
			var p := a + way * on - Vector2(400, 300)
			var side := way.orthogonal() * 15
			draw_line(p - side, p + side, Color(0.16, 0, 0), 4)
			on += 30
		on -= long

func _dome(x: float) -> void:
	var s := 0.0015
	var frame := Transform2D(0.04 * sin(beat * 0.4), Vector2(s, s), 0, Vector2(x, 0.21 + 0.02 * sin(beat * 0.6)))
	# A white line around it keeps it apart from the machines that it passes.
	for off in [Vector2(-3, 0), Vector2(3, 0), Vector2(0, -3), Vector2(0, 3)]:
		_piece("dome", frame, Vector2(-396, -185) + off, 1.0)
	_piece("dome", frame, Vector2(-396, -185))
