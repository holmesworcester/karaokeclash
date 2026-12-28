extends "res://core/lyrics.gd"
## The dots of the count are things to collect, drawn by the theme: `dot` gets the canvas, the place,
## the size, the color of the mic, how long ago the light passed (below 0: not yet) and how solid it is.

var dot := Callable()
var spin := 0.0

func _guide(canvas: CanvasItem, set_: Dictionary, line: Dictionary, stage, top: Vector2, look: Dictionary) -> void:
	if not dot.is_valid():
		return super(canvas, set_, line, stage, top, look)
	var plain := set_.duplicate()
	plain.tracks = set_.tracks.map(func(track: Dictionary) -> Dictionary: return track.merged({dots = []}, true))
	super(canvas, plain, line, stage, top, look)
	var px: float = set_.px
	for r in set_.tracks.size():
		for it in set_.tracks[r].dots:
			dot.call(canvas, Vector2(top.x + it.x + 0.12 * px, top.y + (r + 0.5) * px * lead + 0.03 * px), 0.20 * px, look.lit,
				(stage.bar - it.time) / stage.tempo, look.get("alpha", 1.0), stage.clock)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
