extends Control
## The old story of one color. It sleeps on the ridge, stirs on each beat of the count, and is awake when the singing starts:
## a sword from a frozen lake, a king under a hill, fires from height to height, or a face in the leaves.

const Pictures := preload("res://themes/oldmagic/pictures.gd")
const FIRE := Color(1.0, 0.76, 0.34)
const STORIES := ["beacons", "king", "green", "sword"]   ## For the red, the gold, the green and the blue mic.
const AWAKE := 5.0
const HALL := Vector2(420, 250)
const FACE := Vector2(460, 460)
const BEACON := Vector2(260, 330)
const POSTS := [Vector3(-540, 4, 0.26), Vector3(-370, 0, 0.42), Vector3(-130, -2, 0.66), Vector3(250, 6, 1.0)]   ## Where each fire stands, and how large.
const RISEN := [0.0, 60.0, 190.0, 300.0, 380.0, 436.0]   ## How much of the arm is out of the water, step by step.
## Fires: where, how high, and which beat lights them. They flicker by themselves.
const FLAMES := """shader_type canvas_item;
uniform float t; uniform vec4 lit = vec4(-1.);
varying vec2 at; varying float seed;
void vertex() {
	float age = t - lit[int(INSTANCE_CUSTOM.y)];
	seed = INSTANCE_CUSTOM.z;
	float on = lit[int(INSTANCE_CUSTOM.y)] < 0. ? 0. : (1. - exp(-age * 16.)) * (1. + 1.1 * exp(-age * 5.));
	at = vec2(VERTEX.x * 2., .5 - VERTEX.y);
	VERTEX = vec2(VERTEX.x * .95, VERTEX.y - .42) * INSTANCE_CUSTOM.x * on;
}
void fragment() {
	float y = at.y, clock = t * 7. + seed * 9.;
	float x = at.x * 1.15 + (.16 * sin(y * 5. - clock) + .09 * sin(y * 11. - clock * 1.7)) * y;
	// Three tongues with hard edges, as in a print: the middle one is the tallest.
	float tongue = -1.;
	for (int k = -1; k < 2; k++) {
		float f = float(k), tall = (k == 0 ? .98 : .66) + .09 * sin(clock * 1.3 + f * 2.1);
		float u = clamp(y / tall, 0., 1.);
		float wide = (k == 0 ? .50 : .34) * pow(u + .02, .35) * pow(1. - u, .8) * 1.5;
		if (y < tall) tongue = max(tongue, wide - abs(x - f * .30 * (1. - .5 * u)));
	}
	float e = fwidth(at.x) * .8;
	vec3 c = mix(vec3(.90, .30, .06), vec3(1., .74, .26), smoothstep(.07 - e, .07 + e, tongue));
	c = mix(c, vec3(1., .97, .84), smoothstep(.19 - e, .19 + e, tongue + .10 * (1. - y)));
	COLOR = vec4(c, smoothstep(-e, e, tongue));
}"""

var story := ""
var one := 1.0           ## A point of a picture.
var tone := Color.WHITE
var step := 0.0          ## 0 asleep, 1 to 4 on the beats, 5 awake.
var voice := 0.0
var _painted := -1.0
var _mouth := 0
var _lit := Vector4(-1, -1, -1, -1)
var _flames := MultiMeshInstance2D.new()

func _init(lane, tall: float) -> void:
	story = STORIES[lane.index % 4]
	one = 0.0009 * tall
	tone = lane.color.lerp(Color.WHITE, 0.42)
	mouse_filter = MOUSE_FILTER_IGNORE
	texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_add_flames()

func _add_flames() -> void:
	var spots := []
	if story == "beacons":
		for k in 4:
			spots.append([Vector2(POSTS[k].x, POSTS[k].y - 238 * POSTS[k].z), 150 * POSTS[k].z, k])
	elif story == "king":
		spots = [[Vector2(-114, -127), 44, 0], [Vector2(114, -127), 44, 1], [Vector2(-62, -167), 44, 2], [Vector2(62, -167), 44, 3]]
	var card := QuadMesh.new()
	card.size = Vector2.ONE
	_flames.multimesh = MultiMesh.new()
	_flames.multimesh.transform_format = MultiMesh.TRANSFORM_2D
	_flames.multimesh.use_custom_data = true
	_flames.multimesh.mesh = card
	_flames.multimesh.instance_count = spots.size()
	for k in spots.size():
		_flames.multimesh.set_instance_transform_2d(k, Transform2D(0, spots[k][0] * one))
		_flames.multimesh.set_instance_custom_data(k, Color(spots[k][1] * one, spots[k][2], k * 0.37))
	_flames.material = Pictures.shaded(FLAMES)
	add_child(_flames)

## Moves toward `want`, a step of the story, and paints itself again only while something changes.
func tick(want: float, delta: float, clock: float, voice_: float) -> void:
	step = lerpf(step, want, 1.0 - exp(-delta * (13.0 if want > step else 2.0)))
	voice = voice_
	for k in 4:
		if want > k + 0.5 and _lit[k] < 0:
			_lit[k] = clock
			_flames.material.set_shader_parameter("lit", _lit)
		elif want == 0 and _lit[k] >= 0 and step < k + 0.5:
			_lit[k] = -1.0
			_flames.material.set_shader_parameter("lit", _lit)
	_flames.material.set_shader_parameter("t", clock)
	var mouth := roundi(2 * voice) if story == "green" and step > 4.5 else 0
	if absf(step - _painted) > 0.004 or mouth != _mouth:
		_painted = step
		_mouth = mouth
		queue_redraw()

func _draw() -> void:
	call(story)

func _put(name_: String, at: Vector2, from: Rect2, color: Color, scale_ := 1.0) -> void:
	draw_texture_rect_region(Pictures.named(name_), Rect2(at * one, from.size * scale_ * one), from, color)

func _shine(at: Vector2, half: Vector2, much: float) -> void:
	draw_texture_rect(Pictures.glow(), Rect2((at - half) * one, half * 2 * one), false, Color(FIRE, much))

## Fires from height to height, the far ones first. A watcher keeps the last one, where an ember waits.
func beacons() -> void:
	for k in 4:
		var post: Vector3 = POSTS[k]
		var on := clampf(step - k, 0, 1)
		var top := Vector2(post.x, post.y - 268 * post.z)
		_shine(top, Vector2(330, 300) * post.z, 0.08 * float(k == 3) + 0.62 * on)
		_put("beacon", Vector2(post.x - 130 * post.z, post.y - 322 * post.z), Rect2(Vector2.ZERO, BEACON), tone.lerp(FIRE.lightened(0.4), 0.45 * on), post.z)

## The king lies in the hollow hill with his men beside him. Four candles, and he sits up.
func king() -> void:
	draw_rect(Rect2(Vector2(-222, -244) * one, Vector2(444, 246) * one), Color(tone.darkened(0.93)))
	_shine(Vector2(0, -120), Vector2(250, 165), 0.22 + 0.17 * minf(step, 4))
	var n := clampi(roundi(7 * (step - 4)), 0, 7)
	_put("hall", Vector2(-210, -246), Pictures.cell(n, 4, HALL), tone.lerp(FIRE.lightened(0.5), 0.14 * minf(step, 4)))
	_put("barrow", Vector2(-560, -412), Rect2(0, 0, 1120, 420), tone)

## Leaves grow around a sleeping face. Then it looks at you, and sings along.
func green() -> void:
	var n := clampi(roundi(step), 0, 4) if step < 4.4 else 5 if step < 4.8 else 6 + int(_mouth > 0)
	var pop := 1.0 + 0.05 * sin(PI * (step - floorf(step)))
	var size_ := FACE * 1.02 * pop
	var at := Vector2(0, -222)
	_put("green", at - size_ / 2, Pictures.cell(n, 4, FACE), tone, size_.x / FACE.x)
	for side in [-1, 1]:
		var eye: Vector2 = at + Vector2(43 * side, -18) * size_.x / FACE.x
		_shine(eye, Vector2(60, 34) * (1 + 0.25 * step), 0.16 + 0.10 * step)
		if n > 4:
			_put("green", eye - Vector2(25, 11), Rect2(Pictures.cell(n, 4, FACE).position + FACE / 2 + Vector2(43 * side - 25, -29), Vector2(50, 22)), FIRE.lightened(0.35))

## The hand comes up out of black ice with a sword in it.
func sword() -> void:
	_put("lake", Vector2(-350, -66), Rect2(0, 0, 700, 130), tone)
	var low := floorf(step)
	var out := lerpf(RISEN[mini(int(low), 5)], RISEN[mini(int(low) + 1, 5)], step - low)
	_shine(Vector2(0, -6 - 0.35 * out), Vector2(110 + 0.35 * out, 34 + 0.62 * out), 0.34 + 0.05 * step)
	if out > 0:
		_put("arm", Vector2(-105, 4 - out), Rect2(0, 0, 210, out), tone.lerp(Color.WHITE, 0.4))
		_put("arm", Vector2(-18, 4 - out), Rect2(87, 0, 36, minf(out, 252)), FIRE.lightened(0.45))
	_put("lake", Vector2(-350, -66), Rect2(0, 130 + Pictures.GAP, 700, 130), tone)
