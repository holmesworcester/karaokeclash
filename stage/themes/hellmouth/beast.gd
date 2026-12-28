extends RefCounted
## One mouth of hell. Its picture hangs on a net with two poses, open as it was painted and shut, and
## the jaw is a mix of them. It is drawn in the pixels of its picture, with the middle of the mouth at zero.
## The throat and the head are apart, so that the next beast fits between them.

const Paint := preload("res://themes/hellmouth/paint.gd")
const SIZE := Vector2(1000, 870)
const HEART := Vector2(482, 542)
const UPPER := [[218, 510], [228, 440], [248, 390], [275, 355], [310, 332], [350, 322], [390, 326], [430, 332], [460, 325], [482, 322]]
const LOWER := [[218, 510], [228, 595], [250, 650], [280, 695], [320, 728], [370, 750], [425, 760], [482, 762]]
const GAP := 440.0
const EYES := [Vector2(373, 117), Vector2(638, 129)]

static var _net: Shader

var tone: Color
var shut := 1.0
var lids := 1.0          ## 1 is asleep.
var gaze := Vector2.ZERO ## Where it looks, from -1 to 1.
var fire := 0.0          ## How high the flames stand behind its teeth.
var light := 1.0
var flat := 0.0          ## Pushes the brow down on the lip.
var awe := 0.0           ## Small pupils.
var throat: MeshInstance2D
var head := Node2D.new()
var now := 0.0           ## Seconds, for all that sways.
var _face: MeshInstance2D
var _eyes := Node2D.new()
var _lids := Node2D.new()

func _init(tone_: Color) -> void:
	tone = tone_
	if not _net:
		_net = Shader.new()
		_net.code = "shader_type canvas_item;\n" + Paint.DYE + """uniform float shut; uniform float puff; uniform float flat_; uniform float t; uniform float light; uniform float glow;
uniform sampler2D vellum : repeat_enable, filter_linear_mipmap;
void vertex() {
	VERTEX = mix(UV * vec2(1000., 870.) - vec2(482., 542.), VERTEX, shut);
	VERTEX.y += max(0., 322. - UV.y * 870.) * flat_;
	float off = VERTEX.x;
	VERTEX.x += off * puff * exp(-pow(VERTEX.y / 200., 2.));
	VERTEX.y += sin(t * 2.6 + off * .012) * 9. * smoothstep(230., 480., abs(off));
}
void fragment() {
	// The tooth of the page stays the same size, however near the picture comes.
	float tooth = dot(texture(vellum, FRAGCOORD.xy / vec2(610., 380.)).rgb, vec3(.46));
	COLOR.rgb = dye(COLOR.rgb) * light * (1. + glow) * mix(.55, 1.45, tooth * .5 + .02);
}"""
	throat = _part("throat")
	_face = _part("face")
	_eyes.draw.connect(_draw_eyes)
	_lids.draw.connect(_draw_lids)
	_lids.material = Paint.dye(tone)
	_lids.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	head.add_child(_eyes)
	head.add_child(_lids)
	head.add_child(_face)

func _part(name: String) -> MeshInstance2D:
	var it := MeshInstance2D.new()
	it.mesh = _mesh(name)
	it.texture = Paint.pic(name)
	it.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	it.material = Paint.tinted(_net, tone)
	it.material.set_shader_parameter("vellum", Paint.pic("vellum"))
	RenderingServer.canvas_item_set_custom_rect(it.get_canvas_item(), true, Rect2(-600, -600, 1200, 1200))
	return it

func place(spot: Vector2, scale: Vector2, puff: float, clock: float) -> void:
	now = clock
	for it in [throat, head]:
		it.position = spot
		it.scale = scale
	for part in [throat, _face]:
		for pair in [["shut", shut], ["puff", puff], ["flat_", flat], ["t", clock], ["light", light], ["glow", 0.5 * fire if part == throat else 0.0]]:
			part.material.set_shader_parameter(pair[0], pair[1])
	_eyes.queue_redraw()
	_lids.queue_redraw()

func show(on: bool) -> void:
	throat.visible = on
	head.visible = on

## The middle of an eye, which comes down with the head.
func _eye(k: int) -> Vector2:
	return EYES[k] - HEART + Vector2(0, 0.5 * GAP * shut + (322 - EYES[k].y) * flat)

## How far above the middle of the mouth the eyes are.
func brow() -> float:
	return _eye(0).lerp(_eye(1), 0.5).y

## Everything between the throat and the teeth: flames, then the eyes.
func _draw_eyes() -> void:
	var open := 1.0 - shut
	if fire * open > 0.05:
		for k in 5:
			Paint.flame(_eyes, Transform2D.IDENTITY, Vector2((k - 2) * 84, 205 * open + 10), 135, 270 * open * fire * (0.75 + 0.25 * sin(now * 6 + k * 2.4)), k, now * 3.1 + k * 1.3, Color(light, light, light))
	for k in 2:
		var eye := _eye(k)
		_eyes.draw_rect(Rect2(eye - Vector2(48, 28), Vector2(96, 56)), Color(light, 0.84 * light, 0.32 * light))
		var iris := eye + gaze * Vector2(19, 11)
		var wide := 1 - 0.38 * minf(1, 1.5 * awe)
		_eyes.draw_set_transform(iris, 0, Vector2(head.scale.y / head.scale.x, 1))   # Round, however wide the head is.
		for ring in [[Vector2.ZERO, 25 * wide, Paint.INK], [Vector2.ZERO, 20.5 * wide, Color(0.90 * light, 0.55 * light, 0.12 * light)], [Vector2.ZERO, 13.5 * wide, Paint.INK], [Vector2(-6, -7), 4.5, Color(light, 0.98 * light, 0.9 * light)]]:
			_eyes.draw_circle(ring[0], ring[1], ring[2], true, -1, true)
		_eyes.draw_set_transform(Vector2.ZERO)

## The lids are of the same painted skin as the brow, with a fold and a lash.
func _draw_lids() -> void:
	var tall := 54.0 * lids
	for k in 2:
		var corner := _eye(k) - Vector2(48, 28)
		_lids.draw_texture_rect_region(Paint.pic("face"), Rect2(corner, Vector2(96, tall)), Rect2(442, 120, 90, 46), Color(light, light, light))
		for fold in [[0.45, 2.5, 0.5], [0.72, 2.5, 0.35], [1.0, 6.0, 1.0]]:
			var y: float = tall * fold[0]
			_lids.draw_polyline([corner + Vector2(0, y - 5), corner + Vector2(26, y), corner + Vector2(70, y), corner + Vector2(96, y - 5)], Color(Paint.INK, fold[2]), fold[1], true)

static func _lip(points: Array, x: float) -> float:
	var near := HEART.x - absf(x - HEART.x)
	if near <= points[0][0]:
		return points[0][1]
	for n in range(1, points.size()):
		if near <= points[n][0]:
			return lerpf(points[n - 1][1], points[n][1], inverse_lerp(points[n - 1][0], points[n][0], near))
	return points[-1][1]

## How far a point travels when the mouth shuts.
static func _travel(x: float, y: float, upper: bool) -> float:
	var a := _lip(UPPER, x)
	var b := _lip(LOWER, x)
	var far := absf(x - HEART.x)
	if upper:
		var top := 0.5 * GAP * (1 - 0.45 * smoothstep(190, 420, far))
		return lerpf(top, 0.5 * (b - a), smoothstep(200 if far > 230 else 250, maxf(a, 260), y))
	return lerpf(-0.5 * (b - a), -0.5 * GAP * (1 - 0.5 * smoothstep(200, 460, far)), smoothstep(b, maxf(b + 60, 740), y))

static func _mesh(part: String) -> ArrayMesh:
	var spots := PackedVector2Array()
	var uvs := PackedVector2Array()
	var order := PackedInt32Array()
	var columns := range(0, 1000, 24) + [218, 482, 746, 1000]
	columns.sort()
	var tall := 0
	for x: float in columns:
		var a := _lip(UPPER, x)
		var b := _lip(LOWER, x)
		var rows := []
		if part == "throat":
			for u in [-14.0, 0.0]:
				rows.append([a + u, a + u + _travel(x, a, true)])
			for u in [0.0, 14.0]:
				rows.append([b + u, b + u + _travel(x, b, false)])
		else:
			for y in [0.0, 80.0, 160.0, 240.0, (a + 240) / 2, a, lerpf(a, b, 0.25), (a + b) / 2 + 6 * smoothstep(240, 264, absf(x - HEART.x))]:  # Beside the mouth the halves overlap.
				rows.append([y, y + _travel(x, y, true)])
			for y in [(a + b) / 2, lerpf(a, b, 0.75), b, lerpf(b, 870, 0.25), lerpf(b, 870, 0.5), lerpf(b, 870, 0.75), 870.0]:
				rows.append([y, y + _travel(x, y, false)])
		tall = rows.size()
		for row in rows:
			spots.append(Vector2(x, row[1]) - HEART)
			uvs.append(Vector2(x, row[0]) / SIZE)
	for r in tall - 1:
		if part == "face" and r == 7:
			continue
		for c in columns.size() - 1:
			var n := c * tall + r
			order.append_array([n, n + tall, n + 1, n + tall, n + tall + 1, n + 1])
	var data := []
	data.resize(Mesh.ARRAY_MAX)
	data[Mesh.ARRAY_VERTEX] = spots
	data[Mesh.ARRAY_TEX_UV] = uvs
	data[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, data)
	return mesh
