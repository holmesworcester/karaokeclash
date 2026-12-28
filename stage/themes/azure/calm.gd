extends SubViewport
## A small, soft picture of where the words are: one cloud a window. Whatever moves behind the words looks here how
## much light to give up.

const Cut := preload("res://themes/azure/cut.gd")
var _paint := ColorRect.new()
var _clouds := {}      ## Lane -> [the box round its lines, how soft and how thick the cloud is].

func _init() -> void:
	disable_3d = true
	render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_paint.set_anchors_preset(Control.PRESET_FULL_RECT)
	_paint.material = Cut.look(CLOUD)
	add_child(_paint)

## For new windows.
func clear(size_: Vector2) -> void:
	size = Vector2i(size_ / 4)
	_clouds.clear()
	_paint.material.set_shader_parameter("px", size_)

## The clouds drift after the lines that `text` last painted.
func follow(text, lanes: Array, rects: Dictionary, delta: float) -> void:
	var box := []
	var soft := []
	for i in rects:
		var seen: Array = text.spots.get(i, {}).values().filter(func(it): return lanes[i].shown.has(it[2]))
		var cloud: Array = _clouds.get(i, [Rect2(), Vector2(1, 0)])
		if seen:
			var now := _round(seen)
			cloud[0] = now if cloud[1].y < 0.02 else _toward(cloud[0], now, 1.0 - exp(-delta * 5))
			cloud[1].x = seen[0][0].px
		cloud[1].y = lerpf(cloud[1].y, 1.0 if seen else 0.0, 1.0 - exp(-delta * 7))
		_clouds[i] = cloud
		var mid: Vector2 = cloud[0].get_center()
		box.append(Vector4(mid.x, mid.y, cloud[0].size.x / 2, cloud[0].size.y / 2))
		soft.append(cloud[1])
	while box.size() < 4:
		box.append(Vector4.ZERO)
		soft.append(Vector2(1, 0))
	_paint.material.set_shader_parameter("box", box)
	_paint.material.set_shader_parameter("soft", soft)

static func _toward(a: Rect2, b: Rect2, t: float) -> Rect2:
	return Rect2(a.position.lerp(b.position, t), a.size.lerp(b.size, t))

## The box round some lines, with the dots before them.
static func _round(seen: Array) -> Rect2:
	var all := Rect2()
	for it in seen:
		for track in it[0].tracks:
			var row := Rect2(it[1].x + track.x[0], it[1].y, track.x[-1] - track.x[0], it[0].height)
			all = all.merge(row) if all.has_area() else row
	return all

const CLOUD := """shader_type canvas_item;
uniform vec4 box[4]; uniform vec2 soft[4]; uniform vec2 px;
void fragment() {
	float thick = 0.;
	for (int k = 0; k < 4; k++) {
		vec2 off = max(abs(UV * px - box[k].xy) - box[k].zw + soft[k].x * vec2(.5, .3), 0.) / soft[k].x / vec2(2.1, 1.6);
		thick = max(thick, soft[k].y * smoothstep(1., 0., length(off)));
	}
	COLOR = vec4(vec3(thick), 1.);
}"""
