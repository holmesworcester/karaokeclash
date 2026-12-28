extends Node2D
## Snow in the air, and whatever flies through it: snow from the hooves, breath, and sparks from the words to the thorn.
## Each fleck is told once where it starts and where it goes. The shader does the rest.

const Pictures := preload("res://themes/oldmagic/pictures.gd")
const FALLING := """shader_type canvas_item;
uniform vec2 room; uniform vec2 now; uniform float unit; uniform vec4 tone : source_color;
varying float solid; varying vec2 at;
float h(float n) { return fract(sin(n * 91.7) * 4375.5); }
void vertex() {
	float n = float(INSTANCE_ID);
	float near = .35 + .65 * h(n + .3) * h(n + .3);
	vec2 p = vec2(h(n + .1) * room.x - now.y * near * .5 + sin(now.x * (.4 + h(n)) + n) * 16. * unit, h(n + .2) * room.y + now.x * near * 38. * unit);
	p = mod(p, room + 20. * unit) - 10. * unit;
	at = VERTEX * 2.;
	VERTEX = VERTEX * near * 8.5 * unit + p;
	// Hardly there behind the words.
	vec2 f = p / room;
	solid = mix(.80, .20, smoothstep(.02, .1, f.x) * smoothstep(.98, .9, f.x) * smoothstep(.03, .1, f.y) * smoothstep(.64, .56, f.y));
}
void fragment() { COLOR = vec4(tone.rgb, solid * smoothstep(1., .55, length(at))); }"""
## Custom data: when it set out, where it goes, how large it is. The color's alpha tells what it is.
const FLYING := """shader_type canvas_item;
uniform float t; uniform float tall;
varying vec2 at; varying vec4 tone;
void vertex() {
	float kind = COLOR.a;   // Above .8 it is snow, above .4 breath, and below that a spark.
	float age = (t - INSTANCE_CUSTOM.x) / (kind > .8 ? .75 : kind > .4 ? 1.7 : .55);
	bool on = age >= 0. && age < 1.;
	float slow = 1. - (1. - age) * (1. - age), side = fract(float(INSTANCE_ID) * .618) - .5;
	vec2 go = INSTANCE_CUSTOM.yz;
	float r = INSTANCE_CUSTOM.w * (kind > .8 ? .5 + 1.1 * age : kind > .4 ? .5 + 2.6 * slow : 1.);
	tone = vec4(COLOR.rgb, kind > .8 ? .9 * (1. - age) : kind > .4 ? .34 * smoothstep(0., .12, age) * (1. - age) : smoothstep(.12, .4, age));
	vec2 p = go * slow;
	if (kind > .8) p.y += .30 * tall * age * age;
	else if (kind < .4) p = go * smoothstep(0., 1., age) + vec2(-go.y, go.x) * side * .5 * sin(3.1416 * age);
	at = VERTEX;
	VERTEX = on ? VERTEX * r + p : vec2(-1e5);
}
void fragment() { COLOR = vec4(tone.rgb, tone.a * pow(max(0., 1. - length(at)), 1.4)); }"""
const MOST := 90
enum { SNOW, BREATH, SPARK }

var _falling := MultiMeshInstance2D.new()
var _flying := MultiMeshInstance2D.new()
var _next := 0

func _init(size: Vector2, unit: float, color: Color) -> void:
	_falling.material = Pictures.shaded(FALLING, {room = size, unit = unit, tone = color.lerp(Color.WHITE, 0.8)})
	_flying.material = Pictures.shaded(FLYING, {tall = size.y})
	for it in [[_falling, 1.0, int(46 * size.x / size.y)], [_flying, 2.0, MOST]]:
		var card := QuadMesh.new()
		card.size = Vector2.ONE * it[1]
		var many := MultiMesh.new()
		many.transform_format = MultiMesh.TRANSFORM_2D
		many.use_custom_data = true
		many.use_colors = true
		many.mesh = card
		many.instance_count = it[2]
		for k in it[2]:
			many.set_instance_transform_2d(k, Transform2D.IDENTITY)
			many.set_instance_custom_data(k, Color(-99, 0, 0, 0))
		it[0].multimesh = many
		add_child(it[0])

func ease_off(level: int) -> void:
	_falling.visible = level < 3

func tick(clock: float, wind: float) -> void:
	_falling.material.set_shader_parameter("now", Vector2(clock, wind))
	_flying.material.set_shader_parameter("t", clock)

func send(kind: int, at: Vector2, go: Vector2, wide: float, color: Color, clock: float) -> void:
	_next = (_next + 1) % MOST
	_flying.multimesh.set_instance_transform_2d(_next, Transform2D(0, at))
	_flying.multimesh.set_instance_custom_data(_next, Color(clock, go.x, go.y, wide))
	_flying.multimesh.set_instance_color(_next, Color(color, [1.0, 0.6, 0.2][kind]))
