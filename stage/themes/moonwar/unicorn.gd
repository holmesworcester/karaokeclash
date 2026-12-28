extends Node2D
## An etched horse of 1651 that has grown a horn. A net over the picture hangs on bones in its neck,
## head, ear, tail, hips and legs, so that the one drawing can graze, look up, shift its weight, stamp and rear.

const Needle := preload("res://themes/moonwar/needle.gd")
const Lane := preload("res://core/lane.gd")
const SCALE := 0.62              ## Of the scan, in the picture. Joints are in points of the scan.
const PAD := Vector2(150, 190)
const NECK := [Vector2(455, 205), Vector2(158, 150)]
const JOINTS := 8
const TAIL := [Vector2(1098, 122), Vector2(1138, 190), Vector2(1155, 268), Vector2(1160, 345), Vector2(1165, 430)]
const HOOF := Vector2(1050, 885)
const HORN := Vector2(-46, -116)
const FEET := 885.0
const HEAD := 9
const EAR := 14
const NEAR := 15                 ## Upper and lower bone of the nearer foreleg, then of the other one.
const FAR := 17
const HIPS := 19
const GROUND := 20               ## It never moves, and the hind hooves are on it.
const LEGS := {15: Vector2(545, 430), 16: Vector2(560, 645), 17: Vector2(470, 385), 18: Vector2(512, 610)}
const SKIN := """shader_type canvas_item;
""" + Needle.SHADE + """
uniform vec4 bone[21]; uniform vec3 paper; uniform vec3 ink; uniform vec3 horn; uniform float glow;
vec2 put(vec4 b, vec2 p) { return vec2(b.x * p.x - b.y * p.y, b.y * p.x + b.x * p.y) + b.zw; }
void vertex() {
	int a = int(COLOR.r * 255. + .5);
	int b = int(COLOR.g * 255. + .5);
	VERTEX = mix(put(bone[a], VERTEX), put(bone[b], VERTEX), COLOR.b);
}
void fragment() {
	vec4 d = texture(TEXTURE, UV);
	vec3 c = mix(ink, paper, d.r);
	c = mix(c, horn * (.35 + .75 * d.r), d.g * glow) + horn * d.b * glow * .8;
	COLOR = vec4(mix(c, night, (.66 - .40 * d.g) * page(SCREEN_UV)), d.a);
}"""

var look := Needle.look(SKIN)
var bones := PackedVector4Array()
var moves: Array[Transform2D] = []
var neck := Vector2(-0.9, 0)     ## Each of these is a spring: where it is and how fast it goes.
var nod := Vector2(0.5, 0)
var bend := Vector2.ZERO         ## How far the forelegs give way.
var rear := Vector2.ZERO
var weight := Vector2.ZERO       ## Toward the hind legs, in points.
var sink := Vector2.ZERO         ## How far the hips hang.
var paw := 0.0
var flicked := 9.0               ## Seconds since the tail was flicked.
var toss := 0.0
var ear := 0.0

func _init(body: Texture2D, leg: Texture2D) -> void:
	bones.resize(21)
	moves.resize(21)
	for picture in [[leg, _leg_bones], [body, _body_bones]]:
		var part := MeshInstance2D.new()
		part.texture = picture[0]
		part.mesh = _net(picture[0].get_size(), picture[1])
		part.material = look
		add_child(part)

## A grid over the picture. Each knot knows its two bones and how far it is from one to the other.
func _net(size: Vector2, hang: Callable) -> ArrayMesh:
	var across := 48
	var down := 40
	var points := PackedVector2Array()
	var uvs := PackedVector2Array()
	var hold := PackedColorArray()
	var order := PackedInt32Array()
	for y in down + 1:
		for x in across + 1:
			var uv := Vector2(x / float(across), y / float(down))
			var p := uv * size / SCALE - PAD
			var it: Vector3 = hang.call(p)
			points.append(p)
			uvs.append(uv)
			hold.append(Color(it.x / 255, it.y / 255, it.z))
			if x < across and y < down:
				var k := y * (across + 1) + x
				order.append_array([k, k + 1, k + across + 1, k + 1, k + across + 2, k + across + 1])
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = points
	parts[Mesh.ARRAY_TEX_UV] = uvs
	parts[Mesh.ARRAY_COLOR] = hold
	parts[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return mesh

func _between(x: float) -> Vector3:
	var a := int(floorf(x))
	return Vector3(a, mini(a + 1, HEAD), x - a)

func _body_bones(p: Vector2) -> Vector3:
	var tail_line := lerpf(1088, 1122, clampf((p.y - 110) / 190, 0, 1))
	if p.x > tail_line - 14 and p.y < 500:
		var t := clampf((p.y - 122) / 77.0, 0, 3.999)
		if t < 0.5 or p.x < tail_line + 10:
			return Vector3(HIPS, 10, smoothstep(tail_line - 14, tail_line + 22, p.x) * clampf(t * 2, 0, 1))
		return Vector3(10 + int(t - 0.5), 10 + mini(3, int(t - 0.5) + 1), fposmod(t - 0.5, 1.0))
	if p.x > 868 and p.y > 430:
		return Vector3(HIPS, GROUND, smoothstep(430, 830, p.y))
	if p.x > 700:
		return Vector3(0, HIPS, smoothstep(700, 868, p.x))
	if p.y > 420 and p.x > 482 and p.x < 645:
		if p.y < 530:
			return Vector3(0, NEAR, smoothstep(420, 530, p.y))
		return Vector3(NEAR, NEAR + 1, smoothstep(610, 685, p.y))
	var axis: Vector2 = (NECK[1] - NECK[0]).normalized()
	var s: float = clampf((p - NECK[0]).dot(axis) / NECK[0].distance_to(NECK[1]), 0, 1)
	if s <= 0 or p.y > 500:
		return Vector3.ZERO
	# Behind the ear and the jaw the neck ends, and the head keeps its shape.
	var from := Vector2(168, 118)
	var way := (Vector2(228, 270) - from).normalized()
	var skull := smoothstep(-34.0, 12.0, (p - from).dot(Vector2(-way.y, way.x)))
	if p.y < 122 and p.x > 60 and p.x < 152 and p.y > 70:
		return Vector3(HEAD, EAR, smoothstep(122, 100, p.y))
	return _between(minf(HEAD - 0.001, lerpf(clampf(s * JOINTS + 0.5, 0, 8.5), HEAD, skull)))

func _leg_bones(p: Vector2) -> Vector3:
	if p.y < 500:
		return Vector3(0, FAR, smoothstep(370, 470, p.y))
	return Vector3(FAR, FAR + 1, smoothstep(575, 650, p.y))

static func spring(it: Vector2, to: float, quick: float, firm: float, delta: float) -> Vector2:
	var steps := maxi(1, ceili(delta * 120))
	var dt := delta / steps
	for n in steps:
		it.y += ((to - it.x) * quick * quick - 2 * firm * quick * it.y) * dt
		it.x += it.y * dt
	return it

func _turn(parent: Transform2D, joint: Vector2, angle: float) -> Transform2D:
	return parent * Transform2D(0, joint) * Transform2D(angle, Vector2.ZERO) * Transform2D(0, -joint)

func flick() -> void:
	flicked = 0.0

## Asleep it grazes. It looks up when its singer is due, paws at the count, and nods and stamps while they sing.
func pose(stage: Node, lane: Lane, delta: float) -> void:
	var beat: float = stage.beat
	var t: float = stage.clock
	var part := fposmod(beat, 1.0)
	var down: float = exp(-part * 5.0) if stage.rate > 0 else 0.0
	toss *= exp(-delta * 2.6)
	var up := -0.80 + 0.05 * sin(t * 0.7)
	var chin := 0.62 + 0.05 * sin(t * 3.1) * maxf(0, sin(t * 0.45))
	var quick := 3.4
	match lane.state:
		Lane.READY:
			up = 0.62
			chin = -0.24
			quick = 6.0
		Lane.COUNT:
			up = 0.68 + 0.12 * (4 - lane.count) - 0.18 * down
			chin = -0.30 - 0.08 * (4 - lane.count) + 0.18 * down
			quick = 13.0
		Lane.SING:
			up = 0.98 - 0.20 * down + 0.10 * lane.voice.get("voice", 0.0)
			chin = -0.62 + 0.24 * down
			quick = 13.0
	neck = spring(neck, up + 0.35 * toss, quick, 0.62, delta)
	nod = spring(nod, chin - 0.45 * toss * sin(t * 13), quick * 1.15, 0.6, delta)
	rear = spring(rear, 0.17 * toss, 9, 0.6, delta)
	ear = maxf(0, sin(t * 1.3)) * maxf(0, sin(t * 17)) * 0.35 - 0.25 * lane.heat * down
	flicked += delta
	if flicked > 7.0 + 2.0 * sin(t):
		flick()
	# Through the bar the weight goes back, a forefoot goes up, and on the one it stamps.
	var on: bool = stage.rate > 0 and lane.state == Lane.SING
	var stride := fposmod(beat, 4.0)
	var want := 0.0
	var back := 9.0 * sin(t * 0.55)
	var stamp := 0.0
	if on:
		want = smoothstep(2.55, 3.15, stride) * (1.0 - smoothstep(3.84, 3.98, stride))
		back = 24.0 if stride > 2.0 and stride < 3.85 else -20.0
		stamp = exp(-stride * 4.0)
	elif lane.state == Lane.COUNT:
		want = 0.45 * smoothstep(0.35, 0.65, part) * (1.0 - smoothstep(0.86, 0.98, part))
		back = 12.0
		stamp = 0.5 * down
	want = maxf(want, minf(1.0, toss * 1.3))
	paw = lerpf(paw, want, 1 - exp(-delta * (18 if want > paw else 60)))
	weight = spring(weight, back, 8.0 if on else 3.0, 0.55, delta)
	sink = spring(sink, 12.0 * sin(PI * beat / 2) * lane.heat + 0.5 * weight.x, 9, 0.6, delta)
	bend = spring(bend, 0.03 + (0.10 * down + 0.16 * stamp) * lane.heat, 18, 0.6, delta)
	_hang(t, beat, lane.heat)
	look.set_shader_parameter("bone", bones)

func _hang(t: float, beat: float, heat: float) -> void:
	# Two bent bones of a leg are shorter than a straight leg by this much, and the chest comes down with it.
	var low := 430.0 * (1 - cos(bend.x))
	moves[0] = _turn(Transform2D(0, Vector2(weight.x, low)), HOOF, rear.x)
	moves[HIPS] = moves[0] * Transform2D(0, Vector2(0, sink.x))
	moves[GROUND] = Transform2D.IDENTITY
	var joint: Vector2 = NECK[0]
	var step: Vector2 = (NECK[1] - NECK[0]) / JOINTS
	for k in JOINTS:
		moves[k + 1] = _turn(moves[k], joint, neck.x / JOINTS)
		joint += step
	moves[HEAD] = _turn(moves[JOINTS], NECK[1], nod.x)
	moves[EAR] = _turn(moves[HEAD], Vector2(128, 122), ear)
	for k in 4:
		var swing := 0.10 * sin(t * 1.1 - k * 0.6) + (0.16 * heat + 0.05) * sin(PI * beat * 0.5 - k * 0.75)
		var late := maxf(0, flicked - k * 0.08)
		swing -= 0.62 * exp(-late * 3.2) * sin(late * 9.0)
		# It swings out and back, never into the legs.
		moves[10 + k] = _turn(moves[9 + k] if k else moves[HIPS], TAIL[k], minf(swing - 0.08, 0.02))
	# The forelegs lean against the weight, so that the hooves stay where they are.
	var lean := weight.x / 455.0
	moves[NEAR] = _turn(moves[0], LEGS[NEAR], lean + bend.x - rear.x * 0.7)
	moves[NEAR + 1] = _turn(moves[NEAR], LEGS[NEAR + 1], -2 * bend.x - rear.x * 1.4)
	moves[FAR] = _turn(moves[0], LEGS[FAR], lean + bend.x + 0.95 * paw)
	moves[FAR + 1] = _turn(moves[FAR], LEGS[FAR + 1], -2 * bend.x - 1.75 * paw)
	for k in 21:
		var m := moves[k]
		bones[k] = Vector4(m.x.x, m.x.y, m.origin.x, m.origin.y)

## Where the tip of the horn is, in the window.
func tip() -> Vector2:
	return transform * (moves[HEAD] * HORN)
