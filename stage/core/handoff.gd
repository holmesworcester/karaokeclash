extends CanvasLayer
## When one mic hands over to another, something flies between them and lands on the first word.

var stage: Node
var _draw_node := Control.new()

func _ready() -> void:
	layer = 9
	_draw_node.set_anchors_preset(Control.PRESET_FULL_RECT)
	_draw_node.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var add := CanvasItemMaterial.new()
	add.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	_draw_node.material = add
	_draw_node.draw.connect(_draw_all)
	add_child(_draw_node)

func _process(_delta: float) -> void:
	_draw_node.queue_redraw()

## The mic that sang last before this bar, within two bars of it.
func giver(taker: int, bar: float) -> int:
	var best := -1
	var latest := bar - 2.0
	for i in stage.cast:
		if i == taker:
			continue
		for it in stage.lanes[i].lines:
			if it.from < bar and minf(it.to, bar) > latest:
				latest = minf(it.to, bar)
				best = i
	return best

func _draw_all() -> void:
	var theme: Node = stage.theme
	if not theme or not theme.handoffs or stage.rate <= 0:
		return
	for i in stage.cast:
		var lane = stage.lanes[i]
		if not lane.line or not lane.line.entry or lane.to_go > 0.25 or lane.to_go < -0.12:
			continue
		var from := giver(i, lane.line.from)
		if from < 0 or not theme.rects.has(from) or not theme.rects.has(i):
			continue
		var a: Vector2 = theme.target(from)
		var b: Vector2 = theme.target(i)
		var t := clampf(1.0 - lane.to_go / 0.25, 0.0, 1.0)
		theme.draw_handoff(_draw_node, a, b, t, clampf(-lane.to_go / 0.12, 0, 1), stage.lanes[from].color, lane.color)
