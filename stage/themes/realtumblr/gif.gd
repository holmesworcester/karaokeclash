extends SubViewport
## One animated GIF of a set. It is drawn anew twelve times a second and stands still in between, as they did.

const Scenes := preload("res://themes/realtumblr/scenes.gd")
const LOOP := 8.0          ## Beats, and then it jumps back to where it began.

var kind := ""
var shots := [0, 1]        ## Which photographs of its kind it shows.
var due := -1.0            ## When it was last drawn.
var _start := 0.0          ## How far into the loop it began.
var _sheet := ColorRect.new()

func _init(points: Vector2i, inks: PackedVector3Array) -> void:
	size = points
	disable_3d = true
	render_target_update_mode = SubViewport.UPDATE_DISABLED
	_sheet.size = points
	_sheet.material = Scenes.look(float(points.x) / points.y)
	_sheet.material.set_shader_parameter("ink", inks)
	add_child(_sheet)

func open(kind_: String, shots_: Array) -> void:
	kind = kind_
	cut(shots_)

## To other photographs of the same kind.
func cut(shots_: Array) -> void:
	shots = shots_
	_start = fposmod(shots[0] * 3.0, LOOP)
	due = -1.0
	Scenes.develop(_sheet.material, kind, shots)

## The next frame.
func turn(beat: float, feel: Dictionary) -> void:
	var at: float = fposmod(beat + _start, LOOP) + LOOP * (shots[0] % 5)
	var f := fposmod(beat, 1.0)
	feel.merge({t = at * 0.5, beat = at, go = floorf(at) + 1.0 - pow(1.0 - f, 3)})
	for key in feel:
		_sheet.material.set_shader_parameter(key, feel[key])
	render_target_update_mode = SubViewport.UPDATE_ONCE
