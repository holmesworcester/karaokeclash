extends CanvasLayer
## Homer's voice brings a commercial: a loud late-night one, for throat drops that do not exist. Its star
## is Uta-Ame Taisho, the Song Candy Boss, who sings along. It cuts hard on the bar. It is all flat
## drawing, because the voice needs the graphics card more than the picture does.

const Fx := preload("res://core/fx.gd")
const Lyrics := preload("res://core/lyrics.gd")
const HOMER := 3
const INK := Color(0.09, 0.03, 0.17)
const GRAPE := Color(0.48, 0.22, 0.88)
const MINT := Color(0.42, 0.96, 0.78)
const CORAL := Color(1.0, 0.42, 0.38)
const CREAM := Color(1.0, 0.95, 0.84)
const SEA := Color(0.05, 0.28, 0.62)
## What jumps out of the tin.
const FLAVORS := [GRAPE, Color(0.36, 0.78, 0.36), Color(1.0, 0.56, 0.62), Color(0.20, 0.62, 0.95), Color(0.98, 0.80, 0.20)]
const SHOUTS := ["ドーンッ!!", "スースー!", "うまい!!", "歌えッ!!", "ワァーオ!", "最強!!"]
const PRAISE := {1: "うまい!", 2: "すごい!!", 3: "最強!!!"}
const TOP := 0.60    # Where the caption starts, of the window's height.
const GLYPH := 64  # Type is set once at this size and scaled, so a pulse never fills the font's cache.

var stage: Node
var _panes: Array[Control] = []
var captions := CanvasLayer.new()  ## The words again, above the lens and every cut.
var _notes: Array[Control] = []
var _big: Lyrics
var _fx: Array = [Fx.new(), Fx.new(), Fx.new(), Fx.new()]
var _mouth := [0.0, 0.0, 0.0, 0.0]
var _open := [0.0, 0.0, 0.0, 0.0]

func _ready() -> void:
	layer = 11
	captions.layer = 21
	add_child(captions)
	for i in 4:
		_panes.append(_pane(self, _commercial.bind(i)))
		_notes.append(_pane(captions, _caption.bind(i)))

func _pane(home: Node, painter: Callable) -> Control:
	var pane := Control.new()
	pane.clip_contents = true
	pane.mouse_filter = Control.MOUSE_FILTER_IGNORE
	pane.visible = false
	pane.draw.connect(painter)
	home.add_child(pane)
	return pane

func on(i: int) -> bool:
	var lane = stage.lanes[i]
	return lane.look == "homer" or (lane.look == "auto" and lane.voice.get("character", 0) == HOMER)

## Whether nothing of the theme shows in a window any more.
func covers(i: int) -> bool:
	return _panes[i].visible and _open[i] >= 1.0

## How far it is open.
func opened(i: int) -> float:
	return _open[i] if _panes[i].visible else 0.0

func landed(lane, mark: Dictionary) -> void:
	var i: int = lane.index
	if not _panes[i].visible:
		return
	var size := _panes[i].size
	var spot: Vector2 = Vector2(size.x * (0.2 + 0.6 * _fx[i].rng.randf()), size.y * 0.42)
	_fx[i].add("star", spot, [Color.WHITE, MINT, Color(1, 0.8, 0.75)][absi(mark.id) % 3], size.y * (0.12 + 0.05 * mark.grade), 0.45, {points = 4})
	if mark.kind == 3 and stage.callouts:
		_fx[i].add("text", Vector2(size.x * 0.5, size.y * 0.2), MINT, size.y * 0.15, 1.0, {text = PRAISE[mark.grade], look = _shout})

func _process(delta: float) -> void:
	if not stage.theme:
		return
	for i in 4:
		var show: bool = on(i) and stage.theme.rects.has(i)
		_open[i] = clampf(_open[i] + delta * (4.0 if show else -5.0), 0, 1)
		var pane := _panes[i]
		pane.visible = _open[i] > 0 and stage.theme.rects.has(i)
		_notes[i].visible = pane.visible
		_fx[i].step(delta)
		if pane.visible:
			var r: Rect2 = stage.theme.rects[i]
			# Opens like a shutter.
			var tall: float = r.size.y * (1.0 - pow(1.0 - _open[i], 3))
			pane.position = Vector2(r.position.x, r.position.y + (r.size.y - tall) / 2)
			pane.size = Vector2(r.size.x, tall)
			pane.set_meta("full", r.size)
			var voice: float = stage.lanes[i].voice.get("voice", 0.0)
			_mouth[i] = lerpf(_mouth[i], clampf(voice * 1.25, 0, 1), 1 - exp(-delta * (30 if voice > _mouth[i] else 14)))
			pane.queue_redraw()
			_notes[i].position = pane.position
			_notes[i].size = pane.size
			_notes[i].queue_redraw()

func _shout(canvas: CanvasItem, text: String, at: Vector2, px: int, scale: float, alpha: float, color: Color, turn := -0.08) -> void:
	_big.say(canvas, text, at + Vector2(px, px) * 0.05, px, Color(INK, alpha), Color(INK, alpha), int(px * 0.42), Vector2.ONE * scale, turn)
	_big.say(canvas, text, at, px, Color(1, 1, 1, alpha), Color(1, 1, 1, alpha), int(px * 0.26), Vector2.ONE * scale, turn)
	_big.say(canvas, text, at, px, Color(color, alpha), Color(GRAPE, alpha), int(px * 0.09), Vector2.ONE * scale, turn)

func _commercial(i: int) -> void:
	if not _big:
		_big = Lyrics.new(stage.theme.face("DelaGothicOne"))
		_big.gap = 0.18
	var canvas := _panes[i]
	var full: Vector2 = canvas.get_meta("full")
	var lane = stage.lanes[i]
	var shift := (canvas.size.y - full.y) / 2
	canvas.draw_set_transform(Vector2(0, shift))
	var beat: float = stage.beat
	var cut: int = floori(stage.bar) + i
	var into := fposmod(stage.bar, 1.0)
	var hit: float = stage.pulse
	var u := full.y
	var mid := Vector2(full.x * 0.5, u * 0.32)
	var wide := full.x / full.y
	match posmod(cut, 6):
		0:
			_swirl(canvas, full, mid, lane.color, CREAM, stage.bar * 0.6, 9)
			_candy(canvas, mid + Vector2(sin(beat * PI) * u * 0.06, -absf(sin(beat * PI)) * u * 0.03), u * (0.215 + 0.025 * hit), i, 0.13 * sin(beat * PI))
			for s in [-1, 1]:
				_note(canvas, mid + Vector2(s * u * 0.62, -u * 0.12 + s * u * 0.07), u * (0.08 + 0.03 * hit), CORAL, 0.25 * sin(beat * PI + s))
		1:
			_chorus(canvas, full, i, beat, wide)
		2:
			# Very close.
			canvas.draw_rect(Rect2(Vector2.ZERO, full), lane.color.lerp(Color.WHITE, 0.10 * hit))
			for k in 5:
				var x := full.x * (k * 0.3 - 0.35 + 0.1 * into)
				canvas.draw_colored_polygon(PackedVector2Array([Vector2(x, 0), Vector2(x + u * 0.12, 0), Vector2(x - u * 0.38, u), Vector2(x - u * 0.50, u)]), Color(1, 1, 1, 0.10))
			_place(canvas, Vector2(full.x * 0.5, u * (0.28 - 0.02 * hit)), 0.05 * sin(beat * PI), Vector2.ONE * u * (0.50 + 0.07 * into))
			_features(canvas, i)
		3:
			_throat(canvas, full, mid, i)
			_candy(canvas, mid + Vector2(cos(stage.bar * TAU) * full.x * 0.10, sin(stage.bar * TAU * 2) * u * 0.05), u * (0.11 + 0.15 * into), i, stage.bar * TAU * (1 if cut % 2 else -1))
		4:
			_before_after(canvas, full, i, into)
		5:
			_tin(canvas, full, i, into)
	# One loud word, in and out with the cut.
	var say: String = SHOUTS[posmod(cut * 5 + floori(stage.bar / 6), SHOUTS.size())]
	if into < 0.55 and lane.count == 0 and posmod(cut, 6) != 4:
		var left := cut % 2 == 0
		var turn := -0.16 if left else 0.16
		var px := int(minf(u * 0.13, full.x * 0.075))
		# All of it inside the window.
		var half: float = _big.width(say, px) * 0.6
		var at := Vector2(full.x * 0.5 + (-1 if left else 1) * maxf(0, minf(minf(full.x * 0.34, u * 0.62), full.x * 0.48 - half)), u * 0.15)
		var slam := 1.0 + 1.6 * exp(-into / maxf(0.01, stage.tempo) * 16)
		_shout(canvas, say, at, px, slam, clampf((0.55 - into) * 9, 0, 1), MINT, turn)
	canvas.draw_set_transform(Vector2(0, shift))
	_fx[i].paint(canvas, ["star", "text"])
	canvas.draw_set_transform(Vector2(0, shift))
	# A white frame on every cut.
	if into < 0.05 and stage.rate > 0:
		canvas.draw_rect(Rect2(Vector2.ZERO, full), Color(1, 1, 1, 0.75 * (1 - into / 0.05)))
	canvas.draw_set_transform(Vector2.ZERO)

func _caption(i: int) -> void:
	if not _big:
		return
	var canvas := _notes[i]
	var full: Vector2 = _panes[i].get_meta("full")
	canvas.draw_set_transform(Vector2(0, (canvas.size.y - full.y) / 2))
	var lane = stage.lanes[i]
	var u := full.y
	canvas.draw_rect(Rect2(0, u * TOP, full.x, u * (1 - TOP)), Color(INK, 0.86))
	canvas.draw_rect(Rect2(0, u * TOP, full.x, u * 0.012), lane.color)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.WHITE, lit = lane.color if pair.is_empty() else pair[1], rim = Color(0.03, 0.01, 0.08), edge = 0.24,
			pop = 0.22, lift = 0.14, tilt = 0.06}
	_big.read(canvas, lane, stage, Rect2(full.x * 0.03, u * (TOP + 0.025) + (canvas.size.y - full.y) / 2, full.x * 0.94, u * (0.955 - TOP)), int(minf(u * 0.13, full.x * 0.075)), look)
	canvas.draw_set_transform(Vector2(0, (canvas.size.y - full.y) / 2))
	if lane.line and lane.line.entry and stage.rate > 0:
		if lane.count > 0:
			var t: float = lane.into
			_shout(canvas, str(lane.count), Vector2(full.x * 0.5 + minf(full.x * 0.34, u * 0.6), u * 0.34), int(u * 0.28), 1.0 + 1.2 * exp(-t * 12), 1.0, lane.color, 0.1 * (1 if lane.count % 2 else -1))
		elif lane.to_go > 1 and lane.to_go < 4 and stage.callouts:
			_shout(canvas, "NEXT: YOU!", Vector2(full.x * 0.5, u * 0.53), int(u * 0.08), 1.0 + 0.08 * stage.pulse, 1.0, MINT, 0.0)
		canvas.draw_set_transform(Vector2(0, (canvas.size.y - full.y) / 2))

## A lollipop, turning.
func _swirl(canvas: CanvasItem, full: Vector2, mid: Vector2, a: Color, b: Color, turn: float, arms: int) -> void:
	canvas.draw_rect(Rect2(Vector2.ZERO, full), a)
	var far := full.length() * 0.62
	for k in arms:
		var near := PackedVector2Array()
		var away := PackedVector2Array()
		for s in 15:
			var t := s / 14.0
			var bend: float = TAU * k / arms + turn + 2.1 * sqrt(t)
			near.append(mid + Vector2.from_angle(bend) * far * t)
			away.append(mid + Vector2.from_angle(bend + PI / arms) * far * t)
		for s in 14:
			if s == 0:
				canvas.draw_colored_polygon(PackedVector2Array([mid, near[1], away[1]]), b)
			else:
				canvas.draw_colored_polygon(PackedVector2Array([near[s], near[s + 1], away[s + 1], away[s]]), b)

func own_dark(i: int, much: float) -> Color:
	return (stage.lanes[i].color as Color).darkened(much)

## A chorus line in one flavor, on a stage with bulbs.
func _chorus(canvas: CanvasItem, full: Vector2, i: int, beat: float, wide: float) -> void:
	var u := full.y
	canvas.draw_rect(Rect2(Vector2.ZERO, full), own_dark(i, 0.72))
	for k in 9:
		var x := full.x * (k + 0.5) / 9
		var fold := full.x / 18
		canvas.draw_rect(Rect2(x - fold / 2, 0, fold, u * 0.60), own_dark(i, 0.55))
	canvas.draw_rect(Rect2(0, u * 0.50, full.x, u * 0.5), own_dark(i, 0.25))
	canvas.draw_rect(Rect2(0, u * 0.50, full.x, u * 0.02), CREAM)
	var own: Color = stage.lanes[i].color
	var bulbs := maxi(6, int(wide * 9))
	for k in bulbs:
		var lit := (k + floori(beat * 2)) % 2 == 0
		canvas.draw_circle(Vector2(full.x * (k + 0.5) / bulbs, u * 0.035), u * 0.017, Color(1, 0.96, 0.7) if lit else Color(0.55, 0.35, 0.45))
	var n := maxi(3, int(wide * 2.4)) | 1
	for k in n:
		var x := full.x * (k + 0.5) / n
		var way := 1 if (floori(beat) + k) % 2 == 0 else -1
		_dancer(canvas, Vector2(x, u * 0.54 - absf(sin(beat * PI)) * u * 0.05), u * 0.46, i, way, beat, own if k == n / 2 else own.lerp(Color.WHITE, 0.3 + 0.12 * (k % 3)))

func _dancer(canvas: CanvasItem, at: Vector2, tall: float, i: int, way: int, beat: float, flavor: Color) -> void:
	var sway := 0.12 * way * absf(sin(beat * PI))
	_place(canvas, at, sway, Vector2.ONE * tall)
	for grow in [0.022, 0.0]:
		var tone := INK if grow > 0 else CREAM
		for s in [-1, 1]:
			var kick := 1.0 if s == way else 0.0
			var hip := Vector2(s * 0.07, -0.16)
			var foot := hip + Vector2(s * (0.03 + 0.24 * kick), 0.24 - 0.14 * kick)
			canvas.draw_line(hip, foot, tone, 0.05 + grow * 2)
			_oval(canvas, foot + Vector2(s * 0.025, 0), Vector2(0.06, 0.035) + Vector2.ONE * grow, INK if grow > 0 else CORAL)
			var hand := Vector2(s * 0.34, -0.62 + 0.24 * kick)
			canvas.draw_line(Vector2(s * 0.17, -0.38), hand, tone, 0.045 + grow * 2)
			canvas.draw_circle(hand, 0.045 + grow, tone)
	_candy(canvas, at + Vector2(0, -0.38 * tall).rotated(sway), tall * 0.21, i, sway * 1.4, flavor)

## Down the hatch.
func _throat(canvas: CanvasItem, full: Vector2, mid: Vector2, i: int) -> void:
	canvas.draw_rect(Rect2(Vector2.ZERO, full), own_dark(i, 0.82))
	var own: Color = stage.lanes[i].color
	var ring := floori(stage.bar * 8)
	for k in 9:
		# Far rings first, each one coming closer.
		var z := (k + fposmod(stage.bar * 8, 1.0)) / 9.0
		var r := full.length() * 0.75 * pow(z, 2.2) + full.y * 0.03
		var wall := PackedVector2Array()
		for s in 49:
			var a := TAU * s / 48
			wall.append(mid + Vector2.from_angle(a) * r * (1.0 + 0.045 * sin(a * 6 + (ring - k) * 1.9)))
		var tone: Color = [own, own.darkened(0.35), own.lerp(Color.WHITE, 0.4)][posmod(ring - k, 3)]
		canvas.draw_polyline(wall, tone, r * 0.24)
	# A cool wind goes with it.
	for k in 14:
		var t := fposmod(k * 0.37 + stage.bar * 2, 1.0)
		var way := Vector2.from_angle(k * 2.4)
		canvas.draw_line(mid + way * full.y * (0.1 + 0.9 * t), mid + way * full.y * (0.22 + 1.1 * t), Color(MINT, 0.8 * t), full.y * 0.012 * (0.3 + t))

## Every good commercial has one of these.
func _before_after(canvas: CanvasItem, full: Vector2, i: int, into: float) -> void:
	var u := full.y
	var well := into > 0.42
	var drop: float = clampf((into - 0.42) / 0.10, 0, 1)
	canvas.draw_rect(Rect2(Vector2.ZERO, full), own_dark(i, 0.45).lerp(Color(0.5, 0.52, 0.55), 0.45))
	for k in 12:
		canvas.draw_line(Vector2(full.x * k / 11.0, 0), Vector2(full.x * k / 11.0 - u * 0.15, u), Color(0, 0, 0, 0.10), u * 0.03)
	var left := Vector2(full.x * 0.25, u * 0.36)
	var right := Vector2(full.x * 0.75, u * 0.36)
	_frog(canvas, left, u * 0.16, 0.10 + 0.05 * sin(stage.clock * 30), false)
	var gap := (full.x * 0.5 + u * 0.1) * (1.0 - (1.0 - pow(1.0 - drop, 3)))
	if well:
		# The good half slides in over the grey one.
		var x := full.x * 0.5 + gap
		canvas.draw_set_transform(Vector2(0, ((canvas as Control).size.y - full.y) / 2))
		canvas.draw_rect(Rect2(x, 0, full.x * 0.5 + 1, u), stage.lanes[i].color)
		for k in 7:
			var a := -PI / 2 + (k - 3) * 0.42 + 0.06 * sin(stage.beat * PI)
			canvas.draw_colored_polygon(_inside(PackedVector2Array([right + Vector2(gap, 0), right + Vector2(gap, 0) + Vector2.from_angle(a - 0.1) * u * 1.4, right + Vector2(gap, 0) + Vector2.from_angle(a + 0.1) * u * 1.4]), x), CREAM)
		canvas.draw_rect(Rect2(x - u * 0.012, 0, u * 0.024, u), INK)
		_frog(canvas, right + Vector2(gap, -absf(sin(stage.beat * PI)) * u * 0.05), u * 0.175, _mouth[i], true)
		for k in 3:
			var t := fposmod(stage.bar * 2 + k / 3.0, 1.0)
			_note(canvas, right + Vector2(gap + u * (0.16 + 0.10 * k) * (1 if k % 2 else -1), -u * (0.12 + 0.26 * t)), u * 0.055 * minf(1.0, 4 * (1 - t)), [GRAPE, CORAL, SEA][k], 0.3 * sin(t * 9))
	else:
		_candy(canvas, Vector2(right.x, lerpf(-u * 0.3, u * 0.33, 1.0 - pow(1.0 - clampf(into / 0.16, 0, 1), 3))), u * 0.15, i, 0.1 * sin(stage.beat * PI))
	var px := int(minf(u * 0.10, full.x * 0.09))
	_shout(canvas, "使用前", Vector2(left.x, u * 0.10), px, 1.0, 1.0, Color(0.82, 0.86, 0.9), -0.05)
	if well:
		_shout(canvas, "使用後!!", Vector2(right.x + gap, u * 0.10), px, 1.0 + 0.8 * exp(-(into - 0.42) * 20), 1.0, Color(1, 0.93, 0.35), 0.05)

func _inside(shape: PackedVector2Array, left: float) -> PackedVector2Array:
	for k in shape.size():
		shape[k].x = maxf(shape[k].x, left)
	return shape

func _frog(canvas: CanvasItem, at: Vector2, r: float, open: float, well: bool) -> void:
	var skin := Color(0.32, 0.80, 0.36) if well else Color(0.44, 0.52, 0.42)
	var pale := Color(0.93, 1.0, 0.72) if well else Color(0.66, 0.70, 0.60)
	_place(canvas, at, 0.07 * sin(stage.beat * PI) if well else 0.0, Vector2(1, 1.0 if well else 0.9) * r)
	for grow in [0.07, 0.0]:
		var tone := INK if grow > 0 else skin
		_oval(canvas, Vector2(0, 0.62), Vector2(0.82, 0.55) + Vector2.ONE * grow, tone)
		for s in [-1, 1]:
			_oval(canvas, Vector2(s * 0.50, -0.55), Vector2(0.30, 0.30) + Vector2.ONE * grow, tone)
			_oval(canvas, Vector2(s * 0.80, 1.02), Vector2(0.34, 0.14) + Vector2.ONE * grow, tone)
		_oval(canvas, Vector2(0, -0.10), Vector2(1.0, 0.60) + Vector2.ONE * grow, tone)
	_oval(canvas, Vector2(0, 0.72), Vector2(0.52, 0.38), pale)
	for s in [-1, 1]:
		var eye := Vector2(s * 0.50, -0.57)
		_oval(canvas, eye, Vector2(0.21, 0.21), CREAM)
		if well:
			canvas.draw_arc(eye + Vector2(0, 0.06), 0.13, PI * 1.05, PI * 1.95, 10, INK, 0.07)
			_oval(canvas, Vector2(s * 0.70, 0.02), Vector2(0.15, 0.09), CORAL)
		else:
			_oval(canvas, eye + Vector2(0, 0.08), Vector2(0.07, 0.07), INK)
			canvas.draw_line(eye + Vector2(-0.24, -0.02 - s * 0.05), eye + Vector2(0.24, -0.02 + s * 0.05), INK, 0.07)
	if well:
		var half := Vector2(0.44, 0.06 + 0.34 * open)
		_oval(canvas, Vector2(0, 0.10 + half.y * 0.6), half + Vector2.ONE * 0.05, INK)
		_oval(canvas, Vector2(0, 0.10 + half.y * 0.6), half, Color(0.55, 0.08, 0.25))
		_oval(canvas, Vector2(0, 0.10 + half.y * 1.15), half * Vector2(0.6, 0.4), CORAL)
	else:
		var sad := PackedVector2Array()
		for k in 9:
			sad.append(Vector2(-0.44 + k * 0.11, 0.14 + 0.05 * (1 if k % 2 else -1) + open * 0.2 * absf(k - 4) / 4))
		canvas.draw_polyline(sad, INK, 0.07)
		# A scarf, for the poor throat.
		canvas.draw_rect(Rect2(-0.72, 0.42, 1.44, 0.20), Color(0.70, 0.52, 0.55))

## The product, as seen on this screen only.
func _tin(canvas: CanvasItem, full: Vector2, i: int, into: float) -> void:
	var u := full.y
	var own: Color = stage.lanes[i].color
	canvas.draw_rect(Rect2(Vector2.ZERO, full), own)
	# Dots, like a printed flyer.
	var step := u * 0.09
	for x in ceili(full.x / step) + 1:
		for y in 9:
			var at := Vector2((x + 0.5 * (y % 2)) * step, y * step)
			canvas.draw_circle(at, step * (0.10 + 0.024 * y + 0.05 * stage.pulse), own.lerp(Color.WHITE, 0.35))
	var base := Vector2(full.x * 0.5, u * 0.43)
	# Sweets jump out of it.
	for k in 11:
		var t := fposmod(stage.bar * 1.5 + k * 0.273, 1.0)
		var x := (k - 5) * 0.2
		var at := base + Vector2(x * t * minf(full.x * 0.48, u * 0.9), -u * 0.12 - u * 1.5 * t * (1 - t))
		_place(canvas, at, k + t * 7, Vector2.ONE * u * 0.045)
		canvas.draw_colored_polygon(_hexagon(1.22), INK)
		canvas.draw_colored_polygon(_hexagon(1.0), FLAVORS[k % 5])
		canvas.draw_line(Vector2(-0.45, -0.35), Vector2(0.15, -0.62), Color(1, 1, 1, 0.8), 0.2)
	_candy(canvas, base + Vector2(0, -u * (0.18 + 0.04 * absf(sin(stage.beat * PI)))), u * 0.14, i, 0.14 * sin(stage.beat * PI))
	var wide := minf(u * 0.52, full.x * 0.42)
	var lift: float = u * 0.012 * stage.pulse
	_place(canvas, base + Vector2(0, -lift))
	var edge := u * 0.014
	canvas.draw_rect(Rect2(-wide - edge, -u * 0.10 - edge, wide * 2 + edge * 2, u * 0.26 + edge * 2), INK)
	canvas.draw_rect(Rect2(-wide, -u * 0.10, wide * 2, u * 0.26), SEA)
	canvas.draw_rect(Rect2(-wide, -u * 0.10, wide * 2, u * 0.035), MINT)
	canvas.draw_rect(Rect2(-wide * 0.94, -u * 0.10, wide * 0.05, u * 0.26), Color(1, 1, 1, 0.25))
	var drop := ((canvas as Control).size.y - u) / 2
	_type(canvas, "ウタアメ大将", base + Vector2(0, u * 0.005 - lift + drop), minf(u * 0.13, wide * 0.27), CREAM, INK)
	if into > 0.25:
		var slam := 1.0 + 1.2 * exp(-(into - 0.25) * 22)
		_shout(canvas, "新発売", base + Vector2(wide * 0.92, -u * 0.12), int(u * 0.075), slam, 1.0, Color(1, 0.93, 0.35), 0.2)

## Type whose size changes every frame.
func _type(canvas: CanvasItem, text: String, at: Vector2, tall: float, fill: Color, rim := Color.TRANSPARENT, turn := 0.0) -> void:
	_big.say(canvas, text, at, GLYPH, fill, rim, 14 if rim.a > 0 else 0, Vector2.ONE * tall / GLYPH, turn)

func _note(canvas: CanvasItem, at: Vector2, r: float, tone: Color, turn := 0.0) -> void:
	_place(canvas, at, turn, Vector2.ONE * r)
	for grow in [0.16, 0.0]:
		var c := INK if grow > 0 else tone
		_oval(canvas, Vector2(-0.62, 0.72), Vector2(0.36, 0.27) + Vector2.ONE * grow, c, -0.3)
		_oval(canvas, Vector2(0.58, 0.52), Vector2(0.36, 0.27) + Vector2.ONE * grow, c, -0.3)
		canvas.draw_line(Vector2(-0.34, 0.72 + grow * 0.5), Vector2(-0.34, -0.80 - grow), c, 0.17 + grow * 2)
		canvas.draw_line(Vector2(0.86, 0.52 + grow * 0.5), Vector2(0.86, -1.0 - grow), c, 0.17 + grow * 2)
		canvas.draw_line(Vector2(-0.42 - grow, -0.74), Vector2(0.94 + grow, -0.96), c, 0.36 + grow * 2)

func _place(canvas: CanvasItem, at: Vector2, turn := 0.0, scale := Vector2.ONE) -> void:
	var pane := canvas as Control
	canvas.draw_set_transform(at + Vector2(0, (pane.size.y - (pane.get_meta("full") as Vector2).y) / 2), turn, scale)

func _oval(canvas: CanvasItem, at: Vector2, half: Vector2, tone: Color, turn := 0.0) -> void:
	var shape := PackedVector2Array()
	for k in 36:
		shape.append(at + (Vector2(cos(TAU * k / 36), sin(TAU * k / 36)) * half).rotated(turn))
	canvas.draw_colored_polygon(shape, tone)

## A hexagon with its corners sucked round, one across.
func _hexagon(r: float, tall := 1.0) -> PackedVector2Array:
	var shape := PackedVector2Array()
	for k in 48:
		var a := TAU * k / 48
		var flat := cos(PI / 6) / cos(fposmod(a, PI / 3) - PI / 6)
		shape.append(Vector2.from_angle(a) * r * lerpf(flat, 0.93, 0.35) * Vector2(1, tall))
	return shape

## The star of the show. `r` is half its width without the wrapper.
func _candy(canvas: CanvasItem, at: Vector2, r: float, i: int, turn: float, flavor = null) -> void:
	if flavor == null:
		flavor = stage.lanes[i].color
	_place(canvas, at, turn, Vector2.ONE * r)
	var flap: float = 0.10 * sin(stage.beat * TAU) + 0.12 * _mouth[i]
	for grow in [0.075, 0.0]:
		for s in [-1, 1]:
			# The twisted ends of the wrapper, pinked along the edge.
			var root := Vector2(s * 0.86, 0)
			for k in 5:
				var a: float = (k - 2.5) * (0.36 + flap * 0.4)
				var b: float = (k - 1.5) * (0.36 + flap * 0.4)
				var tip: float = (a + b) / 2
				var fold := PackedVector2Array([root, root + Vector2(s * cos(a), sin(a)) * (0.70 + grow), root + Vector2(s * cos(tip), sin(tip)) * (0.86 + grow * 1.3), root + Vector2(s * cos(b), sin(b)) * (0.70 + grow)])
				if grow > 0:
					fold = PackedVector2Array([root + Vector2(0, -grow), fold[1] + Vector2(0, -grow), fold[2], fold[3] + Vector2(0, grow), root + Vector2(0, grow)])
				canvas.draw_colored_polygon(fold, INK if grow > 0 else MINT if k % 2 == 0 else CREAM)
		canvas.draw_colored_polygon(_hexagon(1.0 + grow), INK if grow > 0 else flavor)
	# Boiled sugar: a pale face inside, a dark foot, and a hard shine.
	canvas.draw_colored_polygon(_moved(_hexagon(0.86, 0.94), Vector2(0, -0.03)), flavor.lerp(Color.WHITE, 0.20))
	_oval(canvas, Vector2(0, 0.77), Vector2(0.44, 0.06), flavor.darkened(0.25))
	canvas.draw_line(Vector2(-0.80, -0.12), Vector2(-0.62, -0.42), Color(1, 1, 1, 0.75), 0.07)
	# The headband means business. Its tails have not been told to stop.
	var tail := 0.12 * sin(stage.beat * PI * 2)
	for k in 2:
		var knot := Vector2(0.72, -0.50)
		var end := knot + Vector2(0.52, -0.34 + 0.30 * k + tail * (1 - 2 * k))
		var side := (end - knot).orthogonal().normalized() * 0.10
		canvas.draw_colored_polygon(PackedVector2Array([knot - side * 0.5, end - side * 1.5, end + side * 1.5, knot + side * 0.5]), INK)
		canvas.draw_colored_polygon(PackedVector2Array([knot - side * 0.2, end - side * 0.9 - (end - knot) * 0.08, end + side * 0.9 - (end - knot) * 0.08, knot + side * 0.2]), CREAM)
	canvas.draw_colored_polygon(PackedVector2Array([Vector2(-0.77, -0.68), Vector2(0.77, -0.68), Vector2(0.89, -0.36), Vector2(-0.89, -0.36)]), INK)
	canvas.draw_colored_polygon(PackedVector2Array([Vector2(-0.74, -0.63), Vector2(0.74, -0.63), Vector2(0.82, -0.41), Vector2(-0.82, -0.41)]), CREAM)
	_oval(canvas, Vector2(0, -0.55), Vector2(0.25, 0.25), INK)
	_oval(canvas, Vector2(0, -0.55), Vector2(0.205, 0.205), CORAL)
	var pane := canvas as Control
	var drop := Vector2(0, (pane.size.y - (pane.get_meta("full") as Vector2).y) / 2)
	_type(canvas, "歌", at + drop + (Vector2(0, -0.55) * r).rotated(turn), r * 0.27, CREAM, Color.TRANSPARENT, turn)
	_place(canvas, at + Vector2(0, 0.10 * r).rotated(turn), turn, Vector2.ONE * r * 0.92)
	_features(canvas, i)

func _features(canvas: CanvasItem, i: int) -> void:
	var open: float = _mouth[i]
	var hit: float = stage.pulse
	var glad: bool = stage.lanes[i].cheer > 0.5
	var blink := fposmod(stage.clock * 0.31 + i * 0.3, 1.0) > 0.965
	for s in [-1, 1]:
		# Brows like two little flames.
		var y := -0.36 - 0.07 * hit - 0.05 * open
		var brow := PackedVector2Array([Vector2(s * 0.12, y + 0.13), Vector2(s * 0.30, y - 0.05), Vector2(s * 0.42, y + 0.01), Vector2(s * 0.70, y - 0.17), Vector2(s * 0.60, y + 0.10), Vector2(s * 0.36, y + 0.17)])
		var line := brow.duplicate()
		line.append(brow[0])
		canvas.draw_polyline(line, INK, 0.08)
		canvas.draw_colored_polygon(brow, CORAL)
		var eye := Vector2(s * 0.34, -0.03)
		if blink:
			canvas.draw_line(eye - Vector2(0.15, 0), eye + Vector2(0.15, 0), INK, 0.07)
		elif glad:
			canvas.draw_arc(eye + Vector2(0, 0.08), 0.15, PI * 1.05, PI * 1.95, 12, INK, 0.085)
		else:
			_oval(canvas, eye, Vector2(0.125, 0.175), INK)
			canvas.draw_colored_polygon(_moved(Fx.star(4, 0.105 + 0.03 * hit, 0.034, 0), eye + Vector2(0.02 + 0.03 * sin(stage.bar * PI), -0.05)), MINT)
		# Cheeks that spin.
		var cheek := PackedVector2Array()
		for k in 15:
			cheek.append(Vector2(s * 0.63, 0.24) + Vector2.from_angle(s * (k * 0.62 + stage.clock * 2)) * 0.0082 * k)
		_oval(canvas, Vector2(s * 0.63, 0.24), Vector2(0.135, 0.12), CORAL)
		canvas.draw_polyline(cheek, CREAM, 0.028)
	# A mouth like a megaphone. It follows the mic.
	var top := 0.20
	var tall := 0.06 + 0.40 * open
	var near := 0.17 + 0.05 * open
	var far := 0.22 + 0.17 * open
	for grow in [0.05, 0.0]:
		canvas.draw_colored_polygon(PackedVector2Array([Vector2(-near - grow, top - grow), Vector2(near + grow, top - grow), Vector2(far + grow * 1.4, top + tall * 0.8), Vector2(far * 0.8 + grow, top + tall + grow), Vector2(-far * 0.8 - grow, top + tall + grow), Vector2(-far - grow * 1.4, top + tall * 0.8)]), INK if grow > 0 else Color(0.42, 0.04, 0.28))
	if open > 0.12:
		_oval(canvas, Vector2(0, top + tall * 0.80), Vector2(far * 0.66, tall * 0.17), CORAL)
		canvas.draw_colored_polygon(PackedVector2Array([Vector2(-near * 0.9, top), Vector2(near * 0.9, top), Vector2(near * 0.86, top + tall * 0.18), Vector2(-near * 0.86, top + tall * 0.18)]), CREAM)

func _moved(shape: PackedVector2Array, by: Vector2) -> PackedVector2Array:
	for k in shape.size():
		shape[k] += by
	return shape
