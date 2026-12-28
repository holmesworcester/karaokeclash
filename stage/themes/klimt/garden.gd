extends Node2D
## A garden of sunflowers. They stand tall while nobody reads, make room for words, and always turn
## their heads to whoever sings.

const HEADS := [8, 17, 10, 9, 17]   ## In the sheet of flowers.
## Where a point of a plant is now: it stands on `foot`, sways, and leans to the singer.
const PLANT := """
uniform float t; uniform float up; uniform float beat; uniform float heat; uniform vec2 singer;
vec2 plant(vec2 p, vec2 foot, float tall, float seed) {
	float h = -p.y; float s = tall * mix(.62 + .10 * sin(seed * 40.), 1., up);
	vec2 to = singer - (foot - vec2(0., s));
	float lean = .022 * sin(t * .7 + seed * 20.) + .07 * to.x / (length(to) + .5) + .010 * sin(beat * 3.14159 + seed * 3.) * heat;
	return foot + vec2(p.x * tall + lean * h * h, p.y * s);
}
"""

var up := 1.0
var looks: Array[ShaderMaterial] = []
var _look: Callable

func _init(wide: float, look: Callable, scene: Dictionary) -> void:
	_look = look
	var plants := []
	var n := maxi(5, roundi((wide - 0.5) / 0.20))
	for k in n:
		var deep := k * 2 % 3 / 2.0                      # 0 far to 1 near.
		var x := lerpf(0.56, wide - 0.10, (k + 0.30 * (k % 2)) / (n - 0.7))
		plants.append({foot = Vector2(x, lerpf(0.90, 1.0, deep)), tall = lerpf(0.42, 0.66, deep) + 0.10 * (k * 5 % 4 - 1.5) / 1.5, deep = deep, seed = fposmod(k * 0.618, 1.0), way = 1 - k % 2 * 2, head = HEADS[k % HEADS.size()]})
	plants.sort_custom(func(a, b): return a.deep < b.deep)
	for deep in [0.0, 0.5, 1.0]:
		var row := plants.filter(func(it): return it.deep == deep)
		if row:
			_bodies(row, scene)
			_heads(row)

func _many(row: Array, mesh: ArrayMesh) -> MultiMesh:
	var many := MultiMesh.new()
	many.use_custom_data = true
	many.use_colors = true
	many.mesh = mesh
	many.instance_count = row.size()
	for k in row.size():
		many.set_instance_transform_2d(k, Transform2D.IDENTITY)
		many.set_instance_custom_data(k, Color(row[k].foot.x, row[k].foot.y, row[k].tall, row[k].seed))
		many.set_instance_color(k, Color(row[k].way * 0.5 + 0.5, row[k].head / 32.0, row[k].deep))
	return many

func _bodies(row: Array, scene: Dictionary) -> void:
	var it := MultiMeshInstance2D.new()
	it.multimesh = _many(row, preload("res://themes/klimt/tree.gd")._strip(func(u: float) -> Vector2: return Vector2(0, -u), true))
	it.texture = preload("res://themes/klimt/painting.gd").picture(scene.figure)
	it.material = _look.call("shader_type canvas_item; uniform vec3 tone; varying float deep;" + PLANT + """
void vertex() {
	float side = UV.y; float h = UV.x;
	VERTEX = plant(vec2(side * .23 * (COLOR.r * 2. - 1.), -h), INSTANCE_CUSTOM.xy, INSTANCE_CUSTOM.z, INSTANCE_CUSTOM.w);
	UV = vec2(.485 + side * .235, 1. - h);
	deep = COLOR.b; COLOR = vec4(1.);
}
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	COLOR = vec4(mix(c.rgb, c.rgb * tone * 1.6 + tone * .05, .5 - .3 * deep) * mix(.70, .98, deep) * mix(.85, 1., heat), c.a * smoothstep(.98, .84, UV.y));
}""")
	_keep(it)

func _heads(row: Array) -> void:
	var it := MultiMeshInstance2D.new()
	it.multimesh = _many(row, preload("res://themes/klimt/tree.gd")._square())
	it.texture = preload("res://themes/klimt/painting.gd").picture("flowers")
	it.material = _look.call(_head("plant(vec2(0., -.92), INSTANCE_CUSTOM.xy, INSTANCE_CUSTOM.z, INSTANCE_CUSTOM.w)", "INSTANCE_CUSTOM.z * .36", "floor(COLOR.g * 32. + .5)", "mix(.6, 1., COLOR.b)"))
	_keep(it)

func _keep(it: Node2D) -> void:
	looks.append(it.material)
	add_child(it)

## The head of the great sunflower, which stands in front of its robe.
func face(at: Vector2, wide: float) -> Node2D:
	var it := MeshInstance2D.new()
	it.mesh = preload("res://themes/klimt/tree.gd")._square()
	it.texture = preload("res://themes/klimt/painting.gd").picture("flowers")
	it.material = _look.call(_head("vec2(%f, %f) + vec2(.004 * sin(t * .7), .004 * sin(beat * 3.14159) * heat)" % [at.x, at.y], "%f" % wide, "17.", "1."))
	return it

## A head is a shallow bowl. Turned away it gets narrow, and its middle slides toward the side it looks to.
func _head(place: String, wide: String, cell: String, light: String) -> String:
	return "shader_type canvas_item; varying vec2 disc; varying vec2 turn; varying float cell; varying float bright;" + PLANT + """
void vertex() {
	vec2 at = %s; cell = %s; bright = %s;
	vec2 to = singer - at;
	turn = to / (length(to) + .35) * .78;
	disc = VERTEX * 2.;
	float n = length(turn); vec2 axis = n > .001 ? turn / n : vec2(1., 0.);
	vec2 flat_ = disc + axis * dot(disc, axis) * (sqrt(1. - n * n) - 1.);
	VERTEX = at + (flat_ * .5 + turn * .10) * (%s) * (1. + .05 * heat * exp(-fract(beat) * 5.));
	COLOR = vec4(1.);
}
void fragment() {
	float r = length(disc);
	vec2 q = disc - turn * .34 * max(0., 1. - r * r * 1.4);
	vec4 c = texture(TEXTURE, (vec2(mod(cell, 8.), floor(cell / 8.)) + clamp(q * .5 + .5, .01, .99)) / vec2(8., 4.));
	c.rgb = pow(c.rgb, vec3(1.15)) * 1.18 * bright * (1. + .22 * dot(disc, turn)) * mix(.86, 1.05, heat);
	COLOR = c;
}""" % [place, cell, light, wide]

func tick(reading: float, delta: float) -> void:
	up = lerpf(up, 1.0 - reading, 1.0 - exp(-delta * 1.8))
	for it in looks:
		it.set_shader_parameter("up", up)
