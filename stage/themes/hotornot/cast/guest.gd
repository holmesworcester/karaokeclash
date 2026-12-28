extends Node3D
## What every contestant does: it sleeps until its turn comes, bounces on its foot, leans from side to
## side, sings with the voice in the mic and shows its best sides when a line was good.

const Shape := preload("res://themes/hotornot/shape.gd")
const Look := preload("res://themes/hotornot/look.gd")
const Face := preload("res://themes/hotornot/face.gd")

var tone := Color.RED
var body := Node3D.new()     ## Whatever bounces, standing on its own origin.
var face := Face.new()
var looks := []              ## Its materials, to follow the light in the room.
var posed := -9.0             ## The beat that a pose began.
var stand := 0.0             ## What it stands on.
var brow := Vector3.ZERO     ## The top of its face, and
var chin := Vector3.ZERO     ## the foot of it, when it is still.
var swing := 0.35            ## How far it leans.
var _was := 0.0

func _init(tone_: Color) -> void:
	tone = tone_
	add_child(body)
	body.add_child(face)
	build()
	body.position.y = stand
	brow = _still(Vector3(0, face.top, 0))
	chin = _still(Vector3(0, face.foot, 0))
	for it in find_children("*", "MeshInstance3D", true, false):
		if not it.material_override in looks:
			looks.append(it.material_override)

## Where a point of the face is.
func _still(p: Vector3) -> Vector3:
	var part: Node3D = face
	while part != self:
		p = part.transform * p
		part = part.get_parent()
	return p

func build() -> void: pass
func perform(_beat: float, _heat: float, _voice: float, _cheer: float) -> void: pass

## One side, then the other, if it has not just done so. The face stays in the picture.
func pose(beat: float) -> void:
	if beat - posed > 7:
		posed = beat

func paint(tint: Color, more := {}) -> ShaderMaterial:
	return Look.make(tint, tone, more)

func act(delta: float, beat: float, heat: float, voice: float, cheer: float, flash: float, lamp: float) -> void:
	var t := fposmod(beat, 1.0)
	var hit := exp(-t * 5.5) * cos(t * 11.0)       # Down on the beat, and what is left of it.
	var side := -1.0 if posmod(floori(beat), 2) else 1.0
	var go := 1.0 - exp(-t * 6.0) * cos(t * 9.0)    # From one side to the other, a little too far.
	var lean := side * (2.0 * go - 1.0) * heat
	var breath := sin(beat * PI / 4) * (1.0 - heat)
	var hop := absf(sin(PI * t)) * (0.05 * heat + 0.16 * cheer)
	var turn := clampf((beat - posed) / 2.0, 0, 1)
	body.scale = Vector3(1 + 0.045 * hit * heat - 0.012 * breath, 1 - 0.06 * hit * heat + 0.02 * breath, 1 + 0.045 * hit * heat)
	body.rotation = Vector3(0.05 * hit * heat, 0.95 * sin(TAU * turn) * sqrt(sin(PI * turn)) + 0.12 * lean, -0.24 * swing * lean + 0.10 * (1.0 - heat))
	body.position = Vector3(0.20 * swing * lean, stand + hop, 0)
	var push := lean - _was
	_was = lean
	var jolt := Vector2(-push * 9.0, -hit * heat * 60.0 * delta)
	face.act(delta, 1.0 - smoothstep(0.15, 0.55, heat), voice, jolt, flash, Vector2(0.25 * sin(beat * PI / 4), -0.35 + 0.5 * heat))
	for look in looks:
		look.set_shader_parameter("lamp", lamp)
	perform(beat, heat, voice, cheer)
