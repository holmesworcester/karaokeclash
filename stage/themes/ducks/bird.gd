extends RefCounted
## A duck with a name: a singer, a duckling at their feet or one that flies past. It moves on springs.

var kind := 0
var at := Vector3.ZERO
var home := Vector3.ZERO
var turn := 0.0
var size := 1.0
var most := 1.0         ## Its size when there is room.
var hop := 0.0          ## Above the ground, and how fast.
var rise := 0.0
var ground := Vector3.ZERO   ## Where it stands or runs, when it does not ride on another one.
var behind := 0.0       ## Its place in the line: how far behind the first.
var pace := 0.0         ## How fast it runs to the right, or below 0 to the left.
var face := 1.0         ## Which way it looks, at home and now, and how far it turns from there when it stands.
var home_face := 1.0
var stand := 0.0
var step := 0.0         ## Steps, in pairs.
var beat := 0.0         ## Of the wings.
var go := 0.0
var swim := 0.0
var dunk := 0.0
var nap := 0.0
var flap := 0.0
var neck := 0.0
var bill := 0.0
var look := 0.0
var nod := 0.0
var slip := 0.0
var belly := 0.0
var wag := 0.0
var spin := 0.0         ## Round and round on the ice.
var tilt := 0.0         ## Nose up or down in flight.
var shake := 0.0        ## How long the tail still wiggles, in seconds.
var quack := 0.0        ## How long the bill stays open.
var glee := 0.0         ## How long the wings still beat.
var _pace := {}

func _init(kind_: int, at_: Vector3, turn_: float, size_: float) -> void:
	kind = kind_
	at = at_
	home = at_
	ground = at_
	home_face = signf(cos(turn_))
	face = home_face
	stand = turn_ if face > 0 else -PI - turn_
	turn = turn_
	size = size_
	most = size_

## Pull one of its values to where it should be, with a little overshoot.
func pull(what: String, to: float, delta: float, stiff := 14.0, damp := 0.62) -> void:
	var v: float = _pace.get(what, 0.0)
	var x: float = get(what)
	var left := minf(delta, 0.05)
	while left > 0:
		var dt := minf(left, 0.012)
		v += ((to - x) * stiff * stiff - 2.0 * damp * stiff * v) * dt
		x += v * dt
		left -= dt
	_pace[what] = v
	set(what, x)

## Run along with the others at the speed `flow`, and faster or slower while `way` is left to one's own place among them.
## With no flow it goes home and stands. What leaves on the right comes in again on the left, `lap` further back.
func run(way: float, flow: float, top: float, lap: float, strides: float, delta: float) -> void:
	way = wrapf(way, -lap / 2, lap / 2)
	var want := clampf(flow + way * 3.0, 0.4 * flow if flow > 0 else -top, top)
	var ahead := signf(want) if absf(want) > 0.4 else 0.0
	face = ahead if ahead else home_face
	var off := -0.25 if ahead else stand
	pull("turn", off if face > 0 else -PI - off, delta, 12.0, 0.9)
	var free := clampf(cos(turn) * ahead * 1.6, 0.05, 1.0) if ahead else 1.0   # First it turns round.
	pace = move_toward(pace, want * free, delta * 60.0)
	ground.x = wrapf(ground.x + pace * delta, -lap / 2, lap / 2)
	go = gait(pace, strides)

## How far the feet must swing at this speed, so that they hold the ground. The same sum is in `rig.gd`.
func gait(speed: float, strides: float) -> float:
	return clampf(absf(speed) / 5.0, 0.12, 1.5) if swim > 0.5 else sqrt(1.0 + 1.24 * absf(speed) / (0.54 * strides * maxf(size, 0.1))) - 1.0

func jump(speed: float) -> void:
	if hop < 0.05:
		rise = speed

func live(delta: float) -> void:
	hop += rise * delta
	rise -= 17.0 * delta
	if hop <= 0:
		hop = 0.0
		rise = maxf(0.0, rise)
	shake = maxf(0, shake - delta)
	quack = maxf(0, quack - delta)
	glee = maxf(0, glee - delta)
	beat += delta * 6.5

func write(many: MultiMesh, n: int, clock: float, lift := 0.0) -> void:
	var tail := wag + 0.5 * sin(clock * 23.0) * minf(1.0, shake * 3.0)
	many.set_instance_transform(n, Transform3D(Basis(at + Vector3(0, hop + lift, 0), Vector3(turn + spin, size, step), Vector3(go, swim, clampf(dunk, 0, 1))),
		Vector3(clampf(nap, 0, 1), clampf(flap, 0, 1), beat)))
	many.set_instance_color(n, Color(neck, clampf(bill, 0, 1.2), look, nod))
	many.set_instance_custom_data(n, Color(kind + clampf(tilt, -1, 1) * 0.4, slip, belly, tail))
