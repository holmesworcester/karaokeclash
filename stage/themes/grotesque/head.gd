extends Node3D
## One carved face. It sleeps, wakes with a grind, looks about and sings.

const Carving := preload("res://themes/grotesque/carving.gd")

var body: MeshInstance3D
var home := Vector3.ZERO ## Where it hangs, and how large. Both may change while it sings.
var size := 1.0
var rest := 0.0          ## Which way it hangs its head when it sleeps.
var wake := 0.0          ## 0 is stone, 1 is wide awake.
var lids := Vector2.ZERO
var jaw := 0.0
var turn := Vector3.ZERO ## Nod, turn and tilt, each on a stiff spring.
var _speed := Vector3.ZERO
var _jaw_speed := 0.0
var _jaw := Vector4.ZERO
var grind := 0.0         ## How hard stone scrapes on stone right now.
var seed_ := 0.0

func _init(name_: String, at: Vector3, size_: float, look: Material) -> void:
	home = at
	position = at
	size = size_
	seed_ = fposmod(at.x * 12.9, 1.0) * 6.0
	rest = 0.22 * sin(seed_ * 3.0)
	body = Carving.piece(self, name_, Vector3.ZERO, size_, look)
	var it: Dictionary = Carving.about(name_)
	_jaw = Vector4(it.hinge[0], it.hinge[1], it.shut, 0)
	body.set_instance_shader_parameter("eye", Vector4(it.eye[0], it.eye[1], it.eye[2], it.eye[3]))
	body.set_instance_shader_parameter("lens", it.lens)
	turn = Vector3(0.20, rest, 0)

## `want` holds: wake, left, right (lids), mouth, nod, yaw, tilt, gaze (Vector2), brow, pull, breeze, glow, pop.
func pose(want: Dictionary, delta: float) -> void:
	wake = lerpf(wake, want.wake, 1 - exp(-delta * (9 if want.wake > wake else 2.5)))
	for k in 2:
		var to: float = [want.left, want.right][k]
		lids[k] = lerpf(lids[k], to, 1 - exp(-delta * (22 if to > lids[k] else 12)))
	# A heavy jaw: quick to drop, and it bounces a little.
	_jaw_speed += ((want.mouth - jaw) * 900.0 - _jaw_speed * 38.0) * delta
	jaw = clampf(jaw + _jaw_speed * delta, -0.06, 1.15)
	# A heavy head: it overshoots and settles.
	var goal := Vector3(want.nod, want.yaw, want.tilt)
	var steps := ceili(delta / 0.009)
	for k in steps:
		_speed += ((goal - turn) * 190.0 - _speed * 17.0) * delta / steps
		turn += _speed * delta / steps
	grind = absf(_speed.y) + 0.4 * absf(_speed.z)
	rotation = turn
	position = home + Vector3(0, -0.10 * turn.x, 0) * size
	body.scale = Vector3.ONE * size
	_jaw.w = lerpf(_jaw.w, want.pop, 1 - exp(-delta * 16))
	body.set_instance_shader_parameter("jaw", _jaw)
	body.set_instance_shader_parameter("pose", Vector4(jaw, lids.x, lids.y, want.brow))
	body.set_instance_shader_parameter("look", Vector4(want.gaze.x, want.gaze.y, want.pull, want.breeze))
	body.set_instance_shader_parameter("glow", want.glow)
	body.set_instance_shader_parameter("awake", wake)
