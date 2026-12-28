extends Node3D
## A strip of paper that a machine puts out like a tongue while somebody sings. It draws the voice as
## a wave of bars. For a good line it is torn off, and `torn` flutters away.

const Light := preload("res://themes/oldtech/light.gd")
const LONG := 2.6            ## As long as it gets. After that it only runs on.
const STEP := 0.085          ## From one bar to the next.
const ROWS := 40
const WIDE := 1.9
const FLIGHT := 2.2          ## Seconds.
## How steeply it hangs, along its way out of the mouth, down to the floor and up into a curl.
const SLOPES := [14, 4, -12, -28, -38, -40, -38, -34, -28, -20, -10, -2, 0, 0, 10, 35, 70]

var out := 0.0               ## How much of it one sees.
var fed := 0.0               ## How much was ever printed.
var rows := PackedFloat32Array()   ## How loud, newest first.
var strip: MeshInstance3D
var torn: MeshInstance3D     ## Lives on the floor, not in the machine.
var age := FLIGHT
var side := 1.0              ## Where it flies to.
var start := Transform3D.IDENTITY
var looks: Array[ShaderMaterial] = [Light.paint("paper"), Light.paint("paper")]

func _init() -> void:
	rows.resize(ROWS)
	var sheet := PlaneMesh.new()
	sheet.size = Vector2.ONE
	sheet.subdivide_depth = 39
	var path := PackedVector2Array([Vector2.ZERO])
	for degrees in SLOPES:
		path.append(path[-1] + Vector2.from_angle(deg_to_rad(degrees)) * LONG / SLOPES.size())
	strip = Light.solid(self, sheet, looks[0])
	torn = Light.solid(null, sheet, looks[1])
	torn.visible = false
	for it in [strip, torn]:
		it.custom_aabb = AABB(Vector3(-3, -3, -3), Vector3(6, 6, 9))
	for look in looks:
		look.set_shader_parameter("path", path)
		look.set_shader_parameter("size", Vector3(WIDE, LONG, STEP))

## `voice` 0 to 1 feeds it, and without anybody singing it goes back in.
func step(delta: float, singing: bool, voice: float) -> void:
	if singing:
		var row := floori(fed / STEP)
		var go := delta * (0.12 + 0.8 * minf(1.0, voice * 2.0))
		fed += go
		out = minf(LONG, out + go)
		if floori(fed / STEP) > row:
			rows.remove_at(ROWS - 1)
			rows.insert(0, 0.0)
		rows[0] = maxf(rows[0], voice)
	else:
		out *= exp(-delta * 6)
	strip.visible = visible and out > 0.02
	_draw(looks[0], 0.0)
	age += delta
	torn.visible = age < FLIGHT
	if torn.visible:
		_flutter()

func _draw(look: ShaderMaterial, loose: float) -> void:
	look.set_shader_parameter("loose", loose)
	if loose == 0.0:
		look.set_shader_parameter("rows", rows)
		look.set_shader_parameter("run", Vector2(out, fed))

## `from` is where the strip is now, on the floor that `torn` belongs to.
func tear(from: Transform3D, side_: float) -> void:
	if out < 0.5:
		return
	_draw(looks[1], 0.0)
	start = from
	side = side_
	age = 0.0
	out = 0.0

## It is blown up and out to the side, and swings like a leaf.
func _flutter() -> void:
	var middle := Vector3(0, -0.3, 1.1)
	var blown := Vector3(side * (0.9 * age + 1.3 * age * age), 1.5 * age - 0.8 * age * age + 0.12 * sin(8 * age), 0.5 * age)
	var swing := Basis(Vector3.BACK, -side * 0.45 * sin(5 * age)) * Basis(Vector3.UP, side * 1.3 * age) * Basis(Vector3.RIGHT, 0.5 * sin(3.4 * age))
	torn.transform = Transform3D(Basis.IDENTITY, blown) * start * Transform3D(swing * clampf((FLIGHT - age) * 3, 0.01, 1), middle) * Transform3D(Basis.IDENTITY, -middle)
	looks[1].set_shader_parameter("loose", clampf(age * 5, 0.001, 1))
	looks[1].set_shader_parameter("wave", age * 8)
