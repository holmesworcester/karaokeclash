extends Control
## One mic's window: a field of rings in a jeweled frame, a halo that turns, a figure of glass and four eyes.

const Glass := preload("res://themes/clarke/glass.gd")
const Bird := preload("res://themes/clarke/bird.gd")
const INK := Color(0.02, 0.012, 0.025)
const KINDS := [0, 2, 1, 2, 0]        ## Flowers in the sheet.
const OPEN := 4                       ## Eyes, one for each beat of the count.
const LONG := 1.6                     ## A word this many beats long is a held note.
# Places on a figure are parts of its picture. A bone is [middle, reach, pivot]. `head` is how it leans at rest and when
# its turn comes, `clear` is the room its face needs, and `act` is where its great gesture starts, from the face.
const CAST := [
	{art = "lady", halo = "rose", parts = 4, face = Vector2(0.548, 0.095), ring = Vector2(0.0839, 0.2935), tall = 0.90, stand = Vector2(0.19, 0.275), focus = Vector2(0.60, 0.20), head = Vector2(0.16, -0.04), clear = 0.07, act = Vector2(-0.045, 0.07),
		bones = [[Vector2(0.56, 0.09), Vector2(0.17, 0.11), Vector2(0.50, 0.18)], [Vector2(0.56, 0.54), Vector2(0.10, 0.12), Vector2(0.46, 0.34)],
			[Vector2(0.84, 0.72), Vector2(0.24, 0.28), Vector2(0.60, 0.30)], [Vector2(0.18, 0.72), Vector2(0.26, 0.36), Vector2(0.42, 0.24)]]},
	{art = "lute", halo = "star6", parts = 3, face = Vector2(0.437, 0.116), ring = Vector2(0.0976, 0.309), tall = 0.86, stand = Vector2(0.27, 0.305), focus = Vector2(0.50, 0.24), head = Vector2(-0.16, 0.04), clear = 0.07, act = Vector2(0.03, -0.05), wheel = Vector3(0.6, 0.842, 0.072),
		bones = [[Vector2(0.437, 0.11), Vector2(0.15, 0.12), Vector2(0.45, 0.21)], [Vector2(0.60, 0.278), Vector2(0.10, 0.05), Vector2(0.50, 0.285)],
			[Vector2(0.85, 0.18), Vector2(0.18, 0.11), Vector2(0.62, 0.26)], [Vector2(0.92, 0.66), Vector2(0.20, 0.34), Vector2(0.74, 0.32)]]},
	{art = "queen", halo = "rose", parts = 4, face = Vector2(0.4966, 0.19), ring = Vector2(0.115, 0.37), tall = 0.90, stand = Vector2(0.195, 0.325), focus = Vector2(0.50, 0.36), veil = 1.0, head = Vector2(0.09, -0.04), clear = 0.07, act = Vector2(0, 0.19),
		bones = [[Vector2(0.495, 0.18), Vector2(0.17, 0.17), Vector2(0.495, 0.32)], [Vector2(0.70, 0.16), Vector2(0.10, 0.24), Vector2(0.645, 0.38)],
			[Vector2(0.50, 0.95), Vector2(0.75, 0.40), Vector2(0.50, 0.40)], [Vector2(0.75, 0.52), Vector2(0.18, 0.12), Vector2(0.55, 0.42)]]},
	{art = "dove", halo = "star8", parts = 4, face = Vector2(0.503, 0.0964), ring = Vector2(0.0812, 0.303), tall = 0.86, stand = Vector2(0.19, 0.275), focus = Vector2(0.42, 0.36), head = Vector2(-0.04, 0.14), clear = 0.07, act = Vector2(-0.21, 0.277),
		bones = [[Vector2(0.50, 0.09), Vector2(0.17, 0.11), Vector2(0.55, 0.19)], [Vector2(0.16, 0.39), Vector2(0.20, 0.10), Vector2(0.38, 0.355)],
			[Vector2(0.82, 0.74), Vector2(0.32, 0.22), Vector2(0.53, 0.50)], [Vector2(0.20, 0.72), Vector2(0.26, 0.26), Vector2(0.36, 0.48)]]},
]
# How far each bone swings: with every beat, and slowly over two bars.
const SWING := {lady = [[-0.05, 0.02], [0.05, 0.04], [-0.035, 0.03], [0.02, 0.02]], lute = [[-0.07, 0.03], [0.16, 0.0], [-0.03, 0.02], [-0.03, 0.03]],
	queen = [[0.045, 0.03], [0.05, 0.05], [0.0, 0.035], [0.03, 0.0]], dove = [[-0.05, 0.02], [0.13, 0.05], [-0.05, 0.03], [0.04, -0.03]]}
# How far it goes along with the great gesture.
const ACT := {lady = [-0.12, 0.10, -0.05, 0.08], lute = [0.12, 0.0, -0.10, -0.05], queen = [-0.04, 0.16, 0.0, 0.05], dove = [0.10, 0.30, -0.05, 0.05]}

static var _art := {}

var lane
var stage: Node
var who: Dictionary
var right := false                    ## Which side of the window the figure stands on.
var field: ColorRect
var halo: ColorRect
var act: CanvasItem                   ## The cloak, the gown or the veil. The fourth has a bird.
var bird: Bird
var figure := MeshInstance2D.new()
var garden := Control.new()
var talk := 0.0                       ## Whether there are words, which want it quiet behind them.
var gaze = null                       ## Where the song is on them.
var turn := 0.0
var flow := 0.0
var rise := 0.0
var rings := [0.0, 0.0, 0.0, 0.0]
var shine := 0.0
var front := 0.0                      ## How far the rings have come, in heights of the window.
var stream := 0.0
var wave := 9.0                       ## A band of light that runs out through them.
var eyes := [0.0, 0.0, 0.0, 0.0]
var blinks := [0.0, 0.0, 0.0, 0.0]
var looks := Vector2.ZERO
var deed := 0.0                       ## How far the great gesture has come. It swings a little beyond 1.
var speed := 0.0
var moment := 0.0                     ## Seconds that it still holds.
var rested := 9.0
var head := 0.0                       ## 0 bowed, 1 turned to the words.
var nods := 0.0
var bloom := 0.0                      ## How far the garden has grown. It never shrinks in a song.
var got := 0
var bumps := [0.0, 0.0, 0.0, 0.0, 0.0]
var _beat := 0.0
var _was := 0.0

## His ink is in the first channel. The others say how to light the piece of glass behind it.
static func art(name_: String) -> ImageTexture:
	if not _art.has(name_):
		var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/clarke/%s.webp" % name_))
		image.generate_mipmaps()
		_art[name_] = ImageTexture.create_from_image(image)
	return _art[name_]

func _init(lane_, stage_: Node, rect: Rect2) -> void:
	lane = lane_
	stage = stage_
	position = rect.position
	size = rect.size
	clip_contents = true
	mouse_filter = MOUSE_FILTER_IGNORE
	who = CAST[lane.index]
	right = lane.index % 2 == 1
	var tone := Vector3(lane.color.r, lane.color.g, lane.color.b)
	field = _card(Glass.FIELD, Rect2(Vector2.ZERO, size), {px = size, tone = tone, sun = face() / size.y, hub = who.ring.y * who.tall, rose = art("rose"), sheet = art("flowers")})
	_gesture(tone)
	var reach: float = who.ring.y * who.tall * size.y
	halo = _card(Glass.HALO, Rect2(face() - Vector2.ONE * reach, Vector2.ONE * reach * 2), {art = art(who.halo), tone = tone, parts = float(who.parts), ring = who.ring,
		cuts = Vector3(0.283, 0.426, 0.572) if who.halo == "rose" else Vector3(0.17, 0.4, 0.68), lod = _lod(512.0 / (reach * (1.0 - who.ring.x / who.ring.y))), bold = _bold(512.0 / reach),
		place = Vector4(face().x - reach, face().y - reach, 2 * reach, 2 * reach) / size.y})
	_dress(tone)
	garden.size = size
	garden.mouse_filter = MOUSE_FILTER_IGNORE
	garden.texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	garden.draw.connect(_plant)
	add_child(garden)

## Each figure has one great gesture: a cloak opens, a veil flies, a gown spreads its panes, a dove leaves the hand.
func _gesture(tone: Vector3) -> void:
	var values := {px = size, tone = tone, pivot = face() / size.y + who.act, sheet = art("flowers"), rose = art("rose")}
	var room: float = size.x / size.y - who.stand.x
	match who.art:
		"lady":
			act = _card(Glass.SPREAD, Rect2(Vector2.ZERO, size), values.merged({reach = clampf(room - 0.06, 1.2, 2.2), panes = false}))
		"queen":
			act = _card(Glass.SPREAD, Rect2(Vector2.ZERO, size), values.merged({reach = clampf(room - 0.25, 1.0, 1.5), panes = true}))
		"lute":
			act = MeshInstance2D.new()
			act.mesh = _sheet(64, 4, size, func(_uv): return Color.WHITE)
			act.material = _look(Glass.VEIL, values.merged({reach = clampf(room - 0.08, 1.2, 2.4)}))
			add_child(act)
		"dove":
			bird = Bird.new()

func _card(code: String, box: Rect2, values: Dictionary) -> ColorRect:
	var it := ColorRect.new()
	it.position = box.position
	it.size = box.size
	it.mouse_filter = MOUSE_FILTER_IGNORE
	it.material = _look(code, values)
	add_child(it)
	return it

func _look(code: String, values: Dictionary) -> ShaderMaterial:
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = code
	for key in values:
		look.set_shader_parameter(key, values[key])
	return look

## His lines are thin. The smaller they are drawn, the more light the glass between them needs.
static func _bold(shrunk: float) -> float:
	return clampf(0.75 + 0.3 * shrunk, 1.0, 1.7)

static func _lod(shrunk: float) -> float:
	return maxf(0.0, log(shrunk) / log(2.0))

## Where the figure's head is.
func face() -> Vector2:
	return Vector2(size.x - who.stand.x * size.y if right else who.stand.x * size.y, who.stand.y * size.y)

## Paper that can bend.
func _sheet(across: int, down: int, room: Vector2, paint: Callable) -> ArrayMesh:
	var points := PackedVector2Array()
	var uvs := PackedVector2Array()
	var colors := PackedColorArray()
	var order := PackedInt32Array()
	for y in down + 1:
		for x in across + 1:
			var uv := Vector2(float(x) / across, float(y) / down)
			points.append(uv * room)
			uvs.append(uv)
			colors.append(paint.call(uv))
			if x < across and y < down:
				var n := y * (across + 1) + x
				order.append_array([n, n + 1, n + across + 1, n + 1, n + across + 2, n + across + 1])
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = points
	parts[Mesh.ARRAY_TEX_UV] = uvs
	parts[Mesh.ARRAY_COLOR] = colors
	parts[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return mesh

## The figure. Each point of it knows how much it belongs to each bone.
func _dress(tone: Vector3) -> void:
	var picture := art(who.art)
	var tall: float = who.tall * size.y
	var wide := float(picture.get_width()) / picture.get_height()
	figure.mesh = _sheet(18, 28, Vector2(wide, 1) * tall, func(uv: Vector2) -> Color:
		var w := Color(0, 0, 0, 0)
		for k in 4:
			w[k] = smoothstep(1.35, 0.6, ((uv - who.bones[k][0]) / who.bones[k][1]).length())
		return w)
	figure.position = face() - who.face * Vector2(wide, 1) * tall
	var pivots := []
	for bone in who.bones:
		pivots.append(Vector4(bone[2].x * wide, bone[2].y, 0, 0))
	figure.material = _look(Glass.FIGURE, {place = Vector3(figure.position.x / size.y, figure.position.y / size.y, who.tall), rose = art("rose"), lod = _lod(512.0 * 0.37 / tall), bold = _bold(picture.get_height() / tall), art = picture, px = Vector2(tall * wide, tall), tone = tone, wide = wide, focus = who.focus, veil = who.get("veil", 0.0), pivot = pivots, wheel = who.get("wheel", Vector3.ZERO)})
	add_child(figure)

## A clock's hand: it draws back, strikes on the beat and settles.
static func strike(beat: float) -> float:
	var f := fposmod(beat, 1.0)
	if f < 0.62:
		return floorf(beat) + 0.2 * exp(-f * 9.0) * cos(f * 20.0)
	var x := (f - 0.62) / 0.38
	return floorf(beat) + (-0.14 * sin(PI * x * 2) if x < 0.5 else 1.2 * pow(x * 2 - 1, 2))

## The same, but it comes back: 1 on the beat.
static func nod(beat: float) -> float:
	var f := fposmod(beat, 1.0)
	return exp(-f * 5.0) if f < 0.7 else -0.3 * sin(PI * (f - 0.7) / 0.6) + 1.3 * pow((f - 0.7) / 0.3, 3) if f > 0.7 else 0.0

func step(delta: float, light) -> void:
	var heat: float = lane.heat
	var beat: float = stage.beat
	var awake := smoothstep(0.3, 0.9, heat)
	var went := strike(beat) - strike(_beat)
	if absf(went) < 2 and stage.rate > 0:
		turn += went * (0.12 + 0.88 * awake) * (1.0 if heat > 0.05 else 0.0)
	_beat = beat
	flow += delta * (0.05 + heat * (0.30 + 0.9 * lane.voice.voice))
	var counting: bool = lane.count > 0
	var done: float = (4 - lane.count) + minf(1.0, lane.into * 5) if counting else 0.0
	var singing: bool = lane.state == lane.SING
	rise = lerpf(rise, 1.15 if singing else (0.12 + 0.13 * done if counting else 0.3 * heat), 1 - exp(-delta * (7.0 if singing else 5.0)))
	shine = maxf(0.0, shine - delta * 1.6)
	var hub: float = who.ring.y * who.tall
	front = lerpf(front, 2.6 if singing else (hub + 0.16 * done if counting else 0.0), 1 - exp(-delta * (3.2 if singing or counting else 1.2)))
	stream += delta * (0.02 + awake * (0.12 + 0.35 * lane.voice.voice))
	talk = lerpf(talk, 0.0 if lane.shown.is_empty() else 1.0, 1 - exp(-delta * 5))
	_move(delta, singing or counting)
	if bird:
		bird.step(delta, moment > 0 or _holding(), beat - _was, face() + who.act * size.y, size)
	_was = beat
	wave += delta * 1.5
	var near := lerpf(0.35, 1.0, stage.pulse)
	for k in bumps.size():
		bumps[k] *= exp(-delta * 5)
	for k in 4:
		# The light closes in on the head: the outer ring on four, the inner one on one.
		var want: float = (0.75 + 0.35 * stage.pulse) if singing else (1.0 if counting and done > 3 - k else (0.25 * near if lane.state == lane.READY else 0.0))
		rings[k] = lerpf(rings[k], want, 1 - exp(-delta * (22.0 if want > rings[k] else 4.0)))
		var open: float = 1.0 if singing or (counting and done > k) else 0.0
		eyes[k] = lerpf(eyes[k], open, 1 - exp(-delta * (16.0 if open > 0 else 5.0)))
		blinks[k] = maxf(0.0, blinks[k] - delta * 5)
	bloom = lerpf(bloom, minf(1.0, got / 40.0), 1 - exp(-delta * 4))
	gaze = light
	looks = looks.lerp(Vector2.ZERO if light == null else ((light - position - size / 2) / size * 2.4).limit_length(), 1 - exp(-delta * 6))
	_show(heat, awake, beat)

## Whether a long word is being held by the voice right now.
func _holding() -> bool:
	if lane.state != lane.SING or lane.voice.voice < 0.3:
		return false
	return lane.line.words.any(func(w): return (w.to - w.from) * 4 >= LONG and stage.bar > w.from + 0.1 and stage.bar < w.to)

## Springs: the gesture draws back, swings out and settles. The head comes up for the count and turns to the words.
func _move(delta: float, up: bool) -> void:
	var dt := minf(delta, 0.033)
	var go := moment > 0 or _holding()
	moment -= delta
	rested = 0.0 if go else rested + delta
	if go and deed < 0.02 and speed >= 0 and speed < 0.1:
		speed = -0.8
	speed += ((1.0 - deed) * 46 - speed * 8.5 if go else -deed * 14 - speed * 7.5) * dt
	deed += speed * dt
	nods += (((1.0 if up else 0.0) - head) * 110 - nods * 11) * dt
	head += nods * dt

func _show(heat: float, awake: float, beat: float) -> void:
	var box := page()
	for it in [field, act, halo, figure]:
		if it:
			it.material.set_shader_parameter("talk", talk)
			it.material.set_shader_parameter("words", Vector4(box.position.x, box.position.y, box.end.x, box.end.y) / size.y)
	if act:
		act.visible = deed > 0.012
		act.material.set_shader_parameter("open", maxf(deed, 0))
		act.material.set_shader_parameter("clock", stage.clock)
	var look: ShaderMaterial = field.material
	for pair in [["heat", heat], ["pulse", stage.pulse], ["power", clampf(lane.voice.power, 0, 1)], ["cheer", lane.cheer], ["front", front], ["wave", wave], ["stream", stream], ["turn", turn], ["eyes", 0.3 + 0.6 * bloom], ["gaze", looks], ["clock", stage.clock]]:
		look.set_shader_parameter(pair[0], pair[1])
	look = halo.material
	var part := 1.0 / 6.0
	look.set_shader_parameter("turn", Vector4(turn * part, -turn * part * 0.5, turn * part * 0.5, -turn * part / 3) if who.halo == "rose" else Vector4.ONE * turn * part * 0.5)
	look.set_shader_parameter("lit", Vector4(rings[0], rings[1], rings[2], rings[3]))
	look.set_shader_parameter("cheer", lane.cheer * 0.6)
	look.set_shader_parameter("shine", shine)
	look = figure.material
	var slow := sin(PI * beat / 4)
	var hit := nod(beat) * awake
	var half := nod(beat * 2) * awake
	var lean: float = 0.022 * slow * (0.3 + 0.7 * awake) + (-0.05 if right else 0.05) * deed
	var hop: float = 0.012 * hit + 0.02 * lane.cheer + 0.03 * deed
	var up: float = 1.0 - who.face.y
	halo.position = face() - halo.size / 2 + Vector2(lean * up * up, -hop * up) * who.tall * size.y
	var swing := Vector4.ZERO
	for k in 4:
		var by: Array = SWING[who.art][k]
		var quick := half if k == 1 and who.art in ["lute", "dove"] else hit   # The hand that plays, the hand with the dove.
		swing[k] = by[0] * quick * (0.6 + 0.6 * lane.voice.voice) + by[1] * slow * (0.35 + 0.65 * awake) + ACT[who.art][k] * deed
	swing[0] += lerpf(who.head.x, who.head.y, head)
	for pair in [["heat", heat], ["rise", rise], ["flow", flow], ["voice", lane.voice.voice], ["cheer", lane.cheer], ["swing", swing], ["lean", lean], ["hop", hop],
			 ["squash", 0.2 * (1 - head)], ["sway", 0.004 + 0.007 * awake], ["spin", turn * TAU / 20]]:
		look.set_shader_parameter(pair[0], pair[1])
	garden.queue_redraw()

## A whole line went well: light runs out through the halo, and every eye blinks.
func praise() -> void:
	shine = 1.0
	wave = 0.1
	blinks = [1.0, 1.0, 1.0, 1.0]
	if rested > 3:
		moment = 1.5

func planted(k: int) -> void:
	got += 1
	bumps[k] = 1.0

## Where the garden stands: the first eye, the room for each, how tall they are and the ground.
func ground() -> Vector4:
	var high := size.y
	var room := beside()
	var each := minf(room.size.x / OPEN, high * 0.42)
	return Vector4(room.get_center().x - each * 1.5, each, high * 0.29, high)

## Where the garden's flowers stand.
func bed(k: int) -> Vector2:
	var row := ground()
	return Vector2(row.x + (k - 0.5) * row.y, row.w - size.y * (0.02 + 0.045 * clampf(bloom * 5 - k, 0, 1)))

## Where the words go. Only the face stays clear of them. They never move.
func page() -> Rect2:
	var start: float = (who.stand.x + who.clear) * size.y
	var edge := 0.035 * size.y
	return Rect2(edge if right else start, 0.075 * size.y, size.x - start - edge, 0.68 * size.y)

## How bright a thing may be, there where it is.
func shade(at: Vector2) -> float:
	var box := page().grow(-0.06 * size.y)
	var off := (at - at.clamp(box.position, box.end)) / size.y
	return 1.0 - 0.55 * talk * exp(-off.length_squared() * 140)

## The room beside the figure, for the garden.
func beside() -> Rect2:
	var figure_: float = minf(0.56 * size.y, size.x * 0.33)
	var edge := 0.075 * size.y
	return Rect2(edge if right else figure_, 0, size.x - figure_ - edge, size.y)

## Flowers and peacock eyes along the bottom. An eye opens on each beat of the count, and reads along.
func _plant() -> void:
	var row := ground()
	var high := size.y
	var tone: Color = lane.color
	var heat: float = lane.heat
	for k in 5:
		var grown := clampf(bloom * 5 - k, 0, 1)
		var big: float = row.z * (0.28 + 0.17 * grown) * (1.0 + 0.07 * nod(stage.beat + k * 0.5) * heat + 0.3 * bumps[k])
		var light: float = 0.45 + 0.12 * heat + 0.35 * grown + 0.5 * bumps[k]
		_flower(garden, KINDS[k], bed(k), big, turn * 0.26 * (1 if k % 2 else -1), Color(tone.lerp(Color.WHITE, 0.4 * bumps[k]) * light, 1))
	for k in OPEN:
		var up: float = 0.25 + 0.45 * smoothstep(0.1, 0.5, heat) + 0.3 * eyes[k]
		var bob := nod(stage.beat - k * 0.25) * 0.012 * heat
		var foot := Vector2(row.x + k * row.y, row.w + row.z * 0.59 * (1 - up) - high * bob)
		_eye(foot, row.z, k, sin(PI * (stage.beat / 4 + k * 0.4)) * 0.07 * (0.4 + heat), tone)
	if bird:
		bird.draw(garden, art("bird"), face() + who.act * size.y, size, who.tall * high / 1650 / 3, tone.lerp(Color.WHITE, 0.5) * (0.6 + 0.4 * heat), shade)

static func _flower(canvas: CanvasItem, kind: int, at: Vector2, r: float, angle: float, tone: Color) -> void:
	canvas.draw_set_transform(at, angle, Vector2.ONE * r)
	canvas.draw_texture_rect_region(art("flowers"), Rect2(-1, -1, 2, 2), Rect2(256 * kind, 0, 256, 256), tone)
	canvas.draw_set_transform(Vector2.ZERO)

func _eye(foot: Vector2, tall: float, k: int, tilt: float, tone: Color) -> void:
	var open: float = eyes[k] * (1.0 - blinks[k] * 0.9)
	var glow: float = 0.55 + 0.45 * eyes[k]
	var frame := Transform2D(tilt, foot)
	garden.draw_set_transform_matrix(frame)
	garden.draw_texture_rect_region(art("flowers"), Rect2(-0.29 * tall, -tall, 0.615 * tall, tall), Rect2(768, 0, 197, 320), Color(tone * glow, 1))
	var mid := Vector2(0.115, -0.52) * tall
	var r := 0.20 * tall
	var aim: Vector2 = looks if gaze == null else (gaze - position - frame * mid).limit_length(size.y * 0.35) / (size.y * 0.35)
	if open > 0.12:
		garden.draw_set_transform_matrix(frame * Transform2D(0, Vector2(1, open), 0, mid + aim * Vector2(0.24, 0.16) * r))
		garden.draw_texture_rect_region(art("flowers"), Rect2(-r, -r, 2 * r, 2 * r), Rect2(984, 0, 128, 128), Color(tone.lerp(Color(1, 0.97, 0.9), 0.75) * glow, 1))
	# The lid, with its lashes, comes down over a closed eye.
	var shut := 1.0 - open
	garden.draw_set_transform_matrix(frame * Transform2D(0, mid + Vector2(0, (0.55 * shut - 0.75) * r)))
	var line := Color(tone.lerp(Color.WHITE, 0.25) * glow, shut)
	garden.draw_arc(Vector2(0, -0.35 * r), 0.95 * r, 0.6, PI - 0.6, 16, line, 0.09 * r, true)
	for n in 7:
		var way := Vector2.from_angle(lerpf(0.65, PI - 0.65, n / 6.0))
		garden.draw_line(way * 0.95 * r - Vector2(0, 0.35 * r), way * 1.28 * r - Vector2(0, 0.35 * r), line, 0.055 * r, true)
	garden.draw_set_transform_matrix(Transform2D.IDENTITY)
