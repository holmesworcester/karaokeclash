extends CanvasLayer
## Big words and bursts: effects that add to a window instead of bending it. The type is the
## theme's own. A big word stands under the lines, so it never covers one that somebody has to read.

const Fx := preload("res://core/fx.gd")
const Lyrics := preload("res://core/lyrics.gd")

var stage: Node
var fx := Fx.new()
var over := Fx.new()
var _type := {}
var _back := Control.new()
var _far := Control.new()
var _seen := [0, 0, 0, 0]
const PAPER := [Color(1, 0.3, 0.4), Color(1, 0.85, 0.2), Color(0.3, 0.9, 0.6), Color(0.35, 0.7, 1), Color(0.9, 0.5, 1), Color.WHITE]

func _ready() -> void:
	layer = 12  # Over the commercial.
	_back.set_anchors_preset(Control.PRESET_FULL_RECT)
	_back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_back.draw.connect(_draw_all)
	add_child(_back)
	var behind := CanvasLayer.new()
	behind.layer = 10  # Over the theme.
	add_child(behind)
	_far.set_anchors_preset(Control.PRESET_FULL_RECT)
	_far.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_far.draw.connect(_draw_far)
	behind.add_child(_far)

func type() -> Lyrics:
	var name_: String = stage.theme.big_face
	if not _type.has(name_):
		_type[name_] = Lyrics.new(stage.theme.face(name_))
	return _type[name_]

func _process(delta: float) -> void:
	fx.step(delta)
	over.step(delta)
	if not stage.theme:
		return
	for i in stage.theme.rects:
		var lane = stage.lanes[i]
		if lane.fx.get("burst", 0) <= 0 or not lane.line:
			continue
		for word in lane.line.words:
			var since: float = stage.bar - word.from
			if since >= 0 and since < 0.12 and _seen[i] != word.id and stage.rate > 0:
				_seen[i] = word.id
				var r: Rect2 = stage.theme.rects[i]
				var ad: bool = stage.takeover.covers(i)
				var spot: Vector2 = r.position + r.size * Vector2(0.5, 0.18) if ad else stage.theme.word_spot(i, word.id)
				for k in 4:
					(over if ad else fx).add("paper", spot, PAPER[(k + i + absi(word.id)) % PAPER.size()], r.size.y * (0.3 if ad else 0.62) * lane.fx.burst, 0.95, {n = 7})
				(over if ad else fx).add("ring", spot, lane.color, r.size.y * 0.22, 0.28)
	_back.queue_redraw()
	_far.queue_redraw()

func _draw_all() -> void:
	over.paint(_back, ["paper", "ring"])

func _draw_far() -> void:
	fx.paint(_far, ["paper", "ring"])
	if not stage.theme:
		return
	for i in stage.theme.rects:
		var lane = stage.lanes[i]
		if lane.fx.get("big", 0) > 0 and lane.line and lane.to_go < 1.0:
			_big(i, lane, lane.fx.big)

func _big(i: int, lane, amount: float) -> void:
	var r: Rect2 = stage.theme.rects[i]
	var word := {}
	for w in lane.line.words:
		if stage.bar >= w.from or not word:
			word = w
	var shown := clampf(1.0 - lane.to_go * 4, 0, 1) if lane.to_go > 0 else 1.0
	var it := type()
	var text: String = word.text.to_upper()
	var px := int(r.size.y * 0.40)
	var wide := it.width(text, 100) / 100.0
	px = int(minf(px, r.size.x * 0.8 / maxf(0.1, wide)))
	var since: float = maxf(0.0, (stage.bar - word.from) / stage.tempo)
	var slam := 1.0 + 0.22 * exp(-since * 16) + 0.05 * minf(since, 1.5)
	var tone: Color = lane.color.lerp(Color.WHITE, 0.55 * exp(-since * 7)) if stage.bar >= word.from else lane.color.darkened(0.35)
	var mid: Vector2 = r.position + r.size * Vector2(0.5, 0.79)
	it.say(_far, text, mid, px, Color(tone, 0.95 * amount * shown), Color(0.02, 0.01, 0.04, 0.8 * amount * shown), int(px * 0.05), Vector2.ONE * slam, 0.03 * sin(word.id))
