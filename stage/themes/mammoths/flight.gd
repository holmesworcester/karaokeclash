extends Control
## A mammoth on its way up: out of the sling, across every window, and off the top of the screen. It flies over all the
## plates and under all the words. What it leaves behind stays for a while: smoke, and a line in red pencil.

const Pieces := preload("res://themes/mammoths/pieces.gd")
const Mammoth := preload("res://themes/mammoths/mammoth.gd")
const Plate := preload("res://themes/mammoths/plate.gd")
const PAPER := Color(0.984, 0.972, 0.940)
const STEEP := deg_to_rad(-71)
const BURST := 70.0            ## So far the sling throws it at once, in points on a screen 1080 high.
const BEND := 0.00016          ## How the path leans over to the right.
const MIDDLE := Vector2(0, -58)        ## Of a mammoth, above its feet.
const RUSH := [Vector2(66, -34), Vector2(20, -10), Vector2(-82, -26), Vector2(-74, -14)]     ## Its feet: one foreleg points the way.
const STREAM := [112.0, 142.0, 168.0, 184.0]           ## Its trunk trails.
const SMOKE := 1.3             ## Seconds that a puff hangs in the air.
const EVERY := 46.0            ## From puff to puff.
const HEIGHTS := [[0.81, "50 yards"], [0.33, "200 yards"], [0.017, "not measured"]]    ## Parts of the screen, from its top.

var stage: Node
var hand: Font
var veil: Callable             ## How far a spot on the screen lies behind words, 0 to 1.
var bar := 2.0                 ## Seconds: so long the red line stays.
var _beast: Mammoth
var _at := -INF                ## When it left the sling, by the stage's clock.
var _from := Vector2.ZERO      ## The middle of the mammoth then,
var _roll := 0.0               ## how it lay, and
var _unit := 1.0               ## a unit of its plate in points.
var _far := 0.0                ## The way to the top, and
var _long := 1.0               ## the seconds that it takes.
var _k := 1.0                  ## The screen's height over 1080.
var _marks := Control.new()
var _body := Control.new()
var _pen := Pieces.new()

func _init() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	var look := ShaderMaterial.new()
	look.shader = load("res://themes/mammoths/pieces.gdshader")
	look.set_shader_parameter("washes", Pieces.washes)
	_body.material = look
	_body.texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	for it in [[_marks, _draw_marks], [_body, _draw_body]]:
		it[0].mouse_filter = MOUSE_FILTER_IGNORE
		it[0].draw.connect(it[1])
		add_child(it[0])
	_pen.on = _body

func launch(beast: Mammoth, from: Vector2, unit: float, color: Color, late: float) -> void:
	_beast = beast
	_beast.wind = 1.0
	_beast.goggles = 1.0
	_beast.trunk = STREAM
	_beast.feet = RUSH.duplicate()
	_roll = beast.roll
	_unit = unit
	_k = stage.size.y / 1080
	_from = from + (MIDDLE * beast.size * unit).rotated(_roll)
	_far = (_from.y + 150 * _k * maxf(1, unit / 2)) / -sin(STEEP) * 1.02
	_long = remap(clampf(_far / _k, 650, 1050), 650, 1050, 0.68, 0.95)
	_at = stage.clock - late
	for pair in [["soak", Plate.soak(color)], ["whole", stage.size], ["unit", unit]]:
		_body.material.set_shader_parameter(pair[0], pair[1])

func forget() -> void:
	_at = -INF

func tick(delta: float) -> void:
	var age: float = stage.clock - _at
	visible = age < _long + SMOKE + bar
	if not visible:
		return
	if age < _long:
		_beast.size = _large(age)
		_beast.roll = _heading(age)
		_beast.at = _spot(_gone(age)) - (MIDDLE * _beast.size).rotated(_beast.roll)
		_beast.step(delta, stage.clock)
	_marks.queue_redraw()
	_body.queue_redraw()

## How far along its path it is, in points.
func _gone(age: float) -> float:
	var first := BURST * _k
	return first * (1 - exp(-14 * age)) + (_far - first) * (1 - exp(-0.7 * age)) / (1 - exp(-0.7 * _long))

func _spot(s: float) -> Vector2:
	return _from + Vector2.from_angle(STEEP) * s + Vector2.from_angle(STEEP + PI / 2) * BEND * s * s / _k

func _way(s: float) -> float:
	return (_spot(s + 2) - _spot(s)).angle()

## It leaves the plate toward us, and gets smaller the higher it is.
func _large(age: float) -> float:
	return 0.5 * _unit * (1 + 0.95 * smoothstep(0, 0.13, age)) * lerpf(1.0, 0.62, smoothstep(0.1, _long, age))

## The sling lets it go feet first, but it flies head first.
func _heading(age: float) -> float:
	var t := clampf(age / 0.24, 0, 1)
	return lerpf(_roll, TAU + _way(_gone(age)), 1 - (1 - t) * (1 - t)) + 0.05 * sin(age * 21) * t

func _draw_body() -> void:
	var age: float = stage.clock - _at
	for k in ceili(_far / (EVERY * _k)):
		var s := (k + 0.4) * EVERY * _k
		if s > _gone(age) - 40 * _k:
			break
		var old := age - _when(s)
		var t := old / SMOKE
		if t < 1:
			var off := 9 * sin(k * 2.4) * _k * (1 + 1.5 * t)
			var spot := _spot(s) + Vector2(off, 16 * _k * t)
			var large := _unit * lerpf(0.8, 0.45, s / _far) * (0.6 + 0.9 * (1 - pow(1 - t, 3))) * (1 + 0.25 * sin(k * 3.7))
			_pen.world = Transform2D(k * 1.3 + 0.5 * t, Vector2.ONE * large, 0, spot)
			_pen.put("puff%d" % (k % 3), Transform2D.IDENTITY, Color(0, 0.9, 0.3 * t, smoothstep(1.0, 0.5, t) * (1 - 0.8 * veil.call(spot))))
	if age < _long:
		var way := _way(_gone(age))
		var pull := 0.13 + 0.4 * exp(-9 * age)       # Drawn out along its path.
		var middle := _spot(_gone(age))
		_pen.world = Transform2D(way, middle) * Transform2D(0, Vector2(1 + pull, 1 / (1 + 0.6 * pull)), 0, Vector2.ZERO) * Transform2D(-way, Vector2.ZERO) * Transform2D(0, -middle)
		_beast.draw(_pen)

## When it passed there, found by halving.
func _when(s: float) -> float:
	var low := 0.0
	var high := _long
	for k in 12:
		var middle := (low + high) / 2
		if _gone(middle) < s:
			low = middle
		else:
			high = middle
	return high

func _draw_marks() -> void:
	var age: float = stage.clock - _at
	var now := _gone(age)
	if age < _long + 0.15:
		for k in 7:                                  # Lines of speed, close behind it.
			var side := (k - 3) * 13.0 * _large(minf(age, _long))
			var start := now - (46 + 14 * absf(k - 3)) * _large(minf(age, _long))
			var end := maxf(start - (150 + 70 * float(k % 2)) * _k, 0)
			if start > end + 4:
				_line(start, end, side, k)
	var left := smoothstep(0.35 + bar, 0.35 + bar * 0.65, age)
	var step := 17.0 * _k
	for k in ceili(minf(now - 60 * _k, _far) / step):
		var a := _spot((k + 1.5) * step)
		_marks.draw_line(a, _spot((k + 2.05) * step), Color(Pieces.RED, 0.8 * left * (1 - 0.8 * veil.call(a))), 2.6 * _k, true)
	for it in HEIGHTS:
		var y: float = it[0] * stage.size.y
		if y > _from.y + 120 * _k:
			continue
		var there := left * smoothstep(0, 60 * _k, y - _spot(now).y)
		_height(y, it[1], there)

func _line(start: float, end: float, side: float, k: int) -> void:
	for n in 6:
		var a := lerpf(end, start, n / 6.0)
		var b := lerpf(end, start, (n + 1) / 6.0)
		var p := _spot(a) + Vector2.from_angle(_way(a) + PI / 2) * side
		var q := _spot(b) + Vector2.from_angle(_way(b) + PI / 2) * side
		_marks.draw_line(p, q, Color(Pieces.INK, 0.13 * (n + 1) * (1 - 0.8 * veil.call(p))), (0.6 + 0.35 * n) * _k * (1.0 if k % 2 else 0.7), true)

## A small mark at the side of the screen, and how high that is.
func _height(y: float, words: String, there: float) -> void:
	var spot := Vector2(34 * _k, y)
	there *= 1 - 0.8 * veil.call(spot + Vector2(40 * _k, 0))
	if there < 0.02:
		return
	_marks.draw_line(Vector2(8 * _k, y), Vector2(28 * _k, y), Color(Pieces.RED, 0.8 * there), 2.4 * _k, true)
	var high := int(21 * _k)
	spot.y += 6 * _k
	_marks.draw_string_outline(hand, spot, words, HORIZONTAL_ALIGNMENT_LEFT, -1, high, int(7 * _k), Color(PAPER, there))
	_marks.draw_string(hand, spot, words, HORIZONTAL_ALIGNMENT_LEFT, -1, high, Color(Pieces.INK, there))
