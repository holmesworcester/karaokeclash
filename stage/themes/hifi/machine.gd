extends Node3D
## What every machine in the catalog can do: wake up with its singer, answer the voice and take a bow.
## A machine is about 4.6 units wide.

const Kit := preload("res://themes/hifi/kit.gd")
const Stage := preload("res://core/theme.gd")
const INK := Color(0.03, 0.03, 0.04)
const CREAM := Color(1.0, 0.96, 0.86)

var tone: Color
var tones: PackedVector3Array
var wake := 0.0           ## 0 at rest to 1 in use.
var loud := 0.0           ## What a needle shows.
var kick := 0.0           ## Rises with a hit.
var speed := 0.0          ## Of whatever turns: heavy, so it starts and stops slowly.
var angle := 0.0
var apart := 0.0          ## 1 while nobody sings: an exploded drawing. It clicks together on the beats before a turn.
var tags := []            ## [what a part is called, where it is, where it goes].
var _shelves := []        ## [a node that holds parts, where it goes].
var _rush := 0.0
var _pull := 0.0

func dress(tone_: Color, tones_: PackedVector3Array) -> void:
	tone = tone_
	tones = tones_
	build()

## Cut the machine off at the edges of its page, given in parts of the screen.
func crop(page: Vector4) -> void:
	for it in find_children("*", "GeometryInstance3D", true, false):
		it.set_instance_shader_parameter("page", page)

func build() -> void: pass
func work(_stage: Node, _lane, _delta: float) -> void: pass

## A place for parts that move by themselves. It goes `away` with the rest of its layer.
func shelf(away: Vector3) -> Node3D:
	var it := Node3D.new()
	add_child(it)
	_shelves.append([it, away])
	return it

func _come_apart(stage: Node, lane, delta: float) -> void:
	var want := 0.0
	if lane.state == 0:
		want = 1.0
	elif lane.state == 1 and stage.rate > 0:
		want = clampf(ceilf((lane.to_go - 1.25) * 4) / 7.0, 0, 1)
	var stiff := 34.0 if want > apart and lane.state == 0 else 300.0
	_pull += ((want - apart) * stiff - _pull * sqrt(stiff) * 1.25) * delta
	apart = maxf(-0.02, apart + _pull * delta)
	Kit.spread(tone, apart)
	lay_out()

func lay_out() -> void:
	for it in _shelves:
		it[0].position = it[1] * apart

func feel(stage: Node, lane, delta: float) -> void:
	wake = lane.heat
	kick *= exp(-delta * 5.0)
	# A needle has weight. It overshoots a little and falls slower than it rises.
	var want: float = clampf(lane.voice.get("voice", 0.0) * 0.85 + 0.5 * kick, 0, 1.08)
	_rush += ((want - loud) * (260.0 if want > loud else 110.0) - _rush * 21.0) * delta
	loud = clampf(loud + _rush * delta, 0.0, 1.12)
	speed = lerpf(speed, 1.0 if lane.state >= 2 and stage.rate > 0 else 0.0, 1.0 - exp(-delta * 3.0))
	angle += speed * delta * 3.49
	_come_apart(stage, lane, delta)
	work(stage, lane, delta)

func words(canvas: Control, text: String, at: Vector2, px: int, color: Color, wide := false, middle := false) -> void:
	var font := Stage.face("Michroma" if wide else "InterTight")
	var long := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x
	canvas.draw_string(font, at - Vector2(long / 2 if middle else 0.0, 0), text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, color)

func stripe(n: int) -> Color:
	return Color(tones[n].x, tones[n].y, tones[n].z)
