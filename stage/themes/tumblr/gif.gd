extends SubViewport
## One animated GIF. It is drawn anew fifteen times a second and stands still in between, as they did.

const Scenes := preload("res://themes/tumblr/scenes.gd")
const HIGH := 250          ## Its height in points of the page.

var name_ := ""
var _sheet := ColorRect.new()
var _looks := {}
var _inks: PackedVector3Array

func _init(wide: float, sharp: int, inks: PackedVector3Array) -> void:
	size = Vector2i(roundi(wide * sharp), HIGH * sharp)
	disable_3d = true
	render_target_update_mode = SubViewport.UPDATE_DISABLED
	_inks = inks
	_sheet.size = size
	add_child(_sheet)

func open(which: String) -> void:
	name_ = which
	if not _looks.has(which):
		var look := Scenes.look(which)
		look.set_shader_parameter("ink", _inks)
		look.set_shader_parameter("asp", float(size.x) / size.y)
		_looks[which] = look
	_sheet.material = _looks[which]

## The next frame.
func turn(feel: Dictionary) -> void:
	for key in feel:
		_sheet.material.set_shader_parameter(key, feel[key])
	render_target_update_mode = SubViewport.UPDATE_ONCE
