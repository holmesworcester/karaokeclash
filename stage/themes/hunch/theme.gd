extends "res://core/theme.gd"
## An open case on up to four sheets of paper: who booked the room, why the second microphone is warm, where the tambourine
## went and what the bartender knows. The lyrics are its main statement, in capitals that are filled in with paint.

const Kit := preload("res://themes/hunch/kit.gd")
const Type := preload("res://themes/hunch/type.gd")
const Sheet := preload("res://themes/hunch/sheet.gd")

## The bare paper, and a little shadow where one sheet lies on the next.
const PAPER := """shader_type canvas_item;
uniform sampler2D tooth : repeat_enable, filter_linear; uniform vec4 rect[4]; uniform int count; uniform vec2 px; uniform float unit;
void fragment() {
	vec2 p = UV * px;
	vec3 c = vec3(.953, .945, .925);
	c *= 1. + .055 * (texture(tooth, p / 512.).r - .5) + .05 * (texture(tooth, p / 3900. + .3).r - .5) + .02 * (texture(tooth, p * vec2(.0004, .006)).r - .5);
	for (int k = 0; k < count; k++) {
		vec2 a = p - rect[k].xy; vec2 b = rect[k].xy + rect[k].zw - p;
		if (min(min(a.x, a.y), min(b.x, b.y)) < 0.) continue;
		float cut = 1.6 * (texture(tooth, p / 190.).r - .5);
		float near = min(min(a.x, a.y), min(b.x, b.y)) / unit + cut;
		c *= 1. - .20 * exp(-max(0., min(a.x, a.y) / unit - 2.) / 9.) ;
		c = mix(vec3(.42, .41, .42), c, smoothstep(1., 2.6, near));
	}
	COLOR = vec4(c, 1.);
}"""

## The middle of each sheet, painted over in broad strokes to have room for the words. What was there still shows a little.
const GROUND := """shader_type canvas_item;
uniform sampler2D tooth : repeat_enable, filter_linear; uniform sampler2D streaks : repeat_enable, filter_linear;
uniform vec4 box[4]; uniform vec4 pale[4]; uniform int count; uniform vec2 px; uniform float unit;
float h(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
void fragment() {
	vec2 p = UV * px;
	COLOR = vec4(0.);
	for (int k = 0; k < count; k++) {
		vec2 q = (p - box[k].xy) / unit; vec2 size = box[k].zw / unit;
		if (min(q.x, q.y) < -30. || q.x > size.x + 30. || q.y > size.y + 30.) continue;
		float rows = floor(size.y / 63.); float tall = size.y / rows;
		float y = q.y + 3.5 * sin(q.x / 210. + float(k)) + 2. * sin(q.x / 71.);
		float row = clamp(floor(y / tall), 0., rows - 1.); vec2 id = vec2(row, float(k));
		float hair = texture(streaks, vec2(row * .37, q.y / 150.)).r - .5;
		float left = -10. + 26. * h(id) + 22. * hair; float right = size.x + 10. - 26. * h(id + 7.) + 26. * hair;
		float in_ = smoothstep(-1., 1., q.x - left) * smoothstep(-1., 1., right - q.x) * smoothstep(-1., 1., y + 1.) * smoothstep(-1., 1., size.y - y + 1.);
		float seam = abs(y / tall - round(y / tall)) * tall;
		vec3 c = pale[k].rgb * (1. + .05 * (texture(streaks, q / vec2(900., 380.) + h(id)).r - .5) + .02 * (h(id + 3.) - .5));
		c *= 1. - .035 * smoothstep(5., 1., seam) * step(3., y) * step(y, size.y - 3.);
		COLOR = vec4(c, in_ * (.875 + .10 * (texture(streaks, q / vec2(1400., 500.) + .4).r - .5)));
	}
}"""

## A lamp over each sheet. Where nobody sings it is turned down, and the paper lies in a shade of the mic's color.
const LAMP := """shader_type canvas_item;
render_mode unshaded, blend_mul;
uniform vec4 rect[4]; uniform vec4 tone[4]; uniform vec4 heat; uniform int count; uniform vec2 px;
void fragment() {
	vec2 p = UV * px; vec3 c = vec3(1.);
	for (int k = 0; k < count; k++) {
		vec2 f = (p - rect[k].xy) / rect[k].zw;
		if (f.x < 0. || f.y < 0. || f.x >= 1. || f.y >= 1.) continue;
		vec2 d = (f - vec2(.5, .46)) * vec2(1.1, 1.);
		float far = dot(d, d);
		c = mix(mix(vec3(1.), tone[k].rgb, .17) * (.90 - .34 * far), vec3(1. - .13 * far), heat[k]);
	}
	COLOR = vec4(c, 1.);
}"""

## The board itself. It gives a little when something lands on it.
const DESK := """shader_type canvas_item;
render_mode unshaded;
uniform vec4 rect[4]; uniform vec4 kick; uniform int count; uniform vec2 px; uniform float unit;
void fragment() {
	vec2 p = UV * px; vec2 q = p;
	for (int k = 0; k < count; k++) {
		vec2 f = (p - rect[k].xy) / rect[k].zw;
		if (f.x >= 0. && f.y >= 0. && f.x < 1. && f.y < 1.) q = clamp(p + vec2(-2., -7.) * unit * kick[k], rect[k].xy + 1., rect[k].xy + rect[k].zw - 1.);
	}
	COLOR = vec4(texture(TEXTURE, q / px).rgb, 1.);
}"""

var kit := Kit.new()
var text: Type
var sheets: Array[Sheet] = []
var board := SubViewport.new()     ## The paper with all that is on it for good.
var paper: ShaderMaterial
var ground: ShaderMaterial
var lamp: ShaderMaterial
var desk: ShaderMaterial
var show_board := TextureRect.new()
var once: Array[Control] = []      ## Painted when the windows change, and not again.
var down: Array[Control] = []      ## Painted when something is finished.
var alive: Array[Control] = []     ## Painted in every frame.
var tones := PackedColorArray()
var panes := [[], [], [], []]      ## What each window cuts off at its edges.
var bare := false                  ## The paper has to be laid anew.

func _ready() -> void:
	big_face = "Hunch"
	handoffs = false
	text = Type.new(face("Hunch"), kit)
	tones.resize(48)
	for i in 4:
		var it := Sheet.new()
		it.stage = stage
		it.kit = kit
		it.lane = stage.lanes[i]
		sheets.append(it)
	_lay_board()
	var drawing := _layer(1)
	alive.append_array(_panes(drawing, func(it, canvas): it.live(canvas, true), kit.glaze))
	alive.append_array(_panes(drawing, func(it, canvas): it.live(canvas, false), kit.over))
	lamp = _cover(_layer(3), LAMP)
	alive.append(_drawn(sheet(3, _arrows), kit.over))
	alive.append_array(_panes(_layer(4), func(it, canvas): if level < 3: it.tool(canvas), kit.over))
	alive.append(_drawn(sheet(5, _title), kit.over))
	words_on_top()
	page.material = kit.over
	_ghost.material = kit.over

func _lay_board() -> void:
	board.render_target_update_mode = SubViewport.UPDATE_DISABLED
	board.disable_3d = true
	add_child(board)
	paper = _cover(board, PAPER)
	once.append(paper.get_meta("node"))
	once.append_array(_panes(board, func(it, canvas): it.base(canvas), kit.over))
	ground = _cover(board, GROUND)
	once.append(ground.get_meta("node"))
	down.append_array(_panes(board, func(it, canvas): it.put_down(canvas, true), kit.glaze))
	down.append_array(_panes(board, func(it, canvas): it.put_down(canvas, false), kit.over))
	show_board.texture = board.get_texture()
	show_board.set_anchors_preset(Control.PRESET_FULL_RECT)
	show_board.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_layer(-10).add_child(show_board)
	desk = ShaderMaterial.new()
	desk.shader = Shader.new()
	desk.shader.code = DESK
	show_board.material = desk

func _layer(z: int) -> CanvasLayer:
	var it := CanvasLayer.new()
	it.layer = z
	add_child(it)
	return it

## One canvas for each window, cut off at its edges.
func _panes(parent: Node, painter: Callable, look: Material) -> Array[Control]:
	var out: Array[Control] = []
	for i in 4:
		var pane := Control.new()
		pane.clip_contents = true
		pane.mouse_filter = Control.MOUSE_FILTER_IGNORE
		parent.add_child(pane)
		panes[i].append(pane)
		var it := Control.new()
		it.material = look
		it.draw.connect(func(): if rects.has(i): painter.call(sheets[i], it))
		pane.add_child(it)
		out.append(it)
	return out

func _drawn(it: Control, look: Material) -> Control:
	it.material = look
	return it

func _cover(parent: Node, code: String) -> ShaderMaterial:
	var it := ColorRect.new()
	it.set_anchors_preset(Control.PRESET_FULL_RECT)
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = code
	look.set_shader_parameter("tooth", kit.tooth)
	look.set_shader_parameter("streaks", kit.streaks)
	look.set_meta("node", it)
	it.material = look
	parent.add_child(it)
	return look

# The windows.

func arranged() -> void:
	var spare := range(4).filter(func(n): return not rects.has(n))
	var boxes := []
	var grounds := []
	for i in rects:
		var mine := [i]
		if rects[i].size.x > rects[i].size.y * 2.6 and spare:
			mine.append(spare.pop_front())   # A wide window has room for a sheet that nobody else shows.
		var new: bool = sheets[i].plot.is_empty()
		sheets[i].sit(rects[i], mine)
		if new:
			sheets[i].begin()
		sheets[i].again()
		var r: Rect2 = rects[i]
		var g := sheets[i].ground
		boxes.append(Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
		grounds.append(Vector4(g.position.x, g.position.y, g.size.x, g.size.y))
	while boxes.size() < 4:
		boxes.append(Vector4(-9, -9, 1, 1))
		grounds.append(Vector4(-99, -99, 1, 1))
	_mix_paint()
	board.size = Vector2i(stage.size)
	for i in 4:
		for pane in panes[i]:
			pane.visible = rects.has(i)
			if rects.has(i):
				pane.position = rects[i].position
				pane.size = rects[i].size
				pane.get_child(0).position = -rects[i].position
	for look in [paper, ground, lamp, desk]:
		for pair in [["rect", boxes], ["box", grounds], ["count", rects.size()], ["px", stage.size], ["unit", _unit()], ["pale", _row(Kit.PALE)], ["tone", _row(Kit.MIC)]]:
			look.set_shader_parameter(pair[0], pair[1])
	board.render_target_clear_mode = SubViewport.CLEAR_MODE_ONCE
	bare = true
	_print()

func _unit() -> float:
	return rects.values()[0].size.y / Sheet.WHOLE.y if rects else 1.0

func _row(from: int) -> Array:
	var out := []
	for i in rects:
		out.append(tones[from + i])
	while out.size() < 4:
		out.append(Color.WHITE)
	return out

## Gouache from the mic's color: a little less loud than light, and a pale one for the ground.
func _mix_paint() -> void:
	for i in 4:
		var c: Color = stage.lanes[i].color
		tones[Kit.MIC + i] = Color(Color.from_hsv(c.h, c.s * 0.97, c.v * 0.93), 1.0)
		tones[Kit.PALE + i] = Color(Color.from_hsv(c.h, c.s * 0.34, 0.965), 0.0)
	tones[Kit.WHITE] = Color(0.985, 0.978, 0.960, 0.0)
	tones[Kit.SLIP] = Color(0.975, 0.970, 0.955, 0.0)
	tones[Kit.TAPE] = Color(0.870, 0.835, 0.750, 0.0)
	tones[Kit.COFFEE] = Color(0.470, 0.340, 0.230, 0.0)
	tones[Kit.SHADOW] = Color(0.100, 0.095, 0.120, 0.0)
	for i in 4:   # Where several singers share a window, each has a paint of their own.
		for role in mini(4, stage.lanes[i].singers.size()):
			var pair: Array = stage.lanes[i].role_colors(role)
			if pair:
				tones[Kit.ROLES + 8 * i + 2 * role] = Color(pair[0].lerp(Color.WHITE, 0.72), 0.0)
				tones[Kit.ROLES + 8 * i + 2 * role + 1] = Color(pair[1], 1.0)
	kit.set_tones(tones)

## What was finished goes onto the board, where it costs nothing any more.
func _print() -> void:
	for it in once:
		it.visible = bare
	for it in down:
		it.queue_redraw()
	board.render_target_update_mode = SubViewport.UPDATE_ONCE
	_printed.call_deferred()

func _printed() -> void:
	await RenderingServer.frame_post_draw
	bare = false
	for it in sheets:
		it.fresh.clear()

## A new case, also for those who have no window yet.
func new_song() -> void:
	for it in sheets:
		it.plot.clear()
	arrange()

func on_beat(_beat: int) -> void:
	_mix_paint()
	for i in rects:
		sheets[i].beat()

func landed(lane: Lane, mark: Dictionary) -> void:
	sheets[lane.index].hit(mark)

func tick(delta: float) -> void:
	for i in rects:
		sheets[i].step(delta)
		sheets[i].move_tool(delta)
	if rects.keys().any(func(i): return not sheets[i].fresh.is_empty()):
		_print()
	var heat := Vector4.ZERO
	var kick := Vector4.ZERO
	var n := 0
	for i in rects:
		heat[n] = stage.lanes[i].heat
		kick[n] = sheets[i].kick
		n += 1
	lamp.set_shader_parameter("heat", heat)
	desk.set_shader_parameter("kick", kick)
	for it in alive:
		it.queue_redraw()

func _arrows(canvas: Control) -> void:
	for i in rects:
		_arrow(canvas, i)

# The words.

func _box(i: int) -> Rect2:
	var g := sheets[i].ground
	return g.grow_individual(-26 * sheets[i].u, -10 * sheets[i].u, -26 * sheets[i].u, -18 * sheets[i].u)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane: Lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		if lane.role_colors(line.role).is_empty():
			return {base = Kit.WHITE, lit = Kit.MIC + i}
		return {base = Kit.ROLES + 8 * i + 2 * mini(3, line.role), lit = Kit.ROLES + 8 * i + 2 * mini(3, line.role) + 1}
	text.read(canvas, lane, stage, _box(i), int(minf(rects[i].size.y * 0.165, rects[i].size.x * 0.085)), look, alpha, true)

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

## The song is on a sheet of its own, which is pulled away when the first singer gets ready.
func _title(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var unit: float = stage.size.y / 1080
	var away := (1.0 - card) * (1.0 - card)
	var px := 150.0 * unit
	var rows := _split(stage.song.title)
	for row in rows:
		px = minf(px, px * stage.size.x * 0.74 / maxf(1.0, text.width(row, 100) * px / 100.0))
	var wide := 0.0
	for row in rows:
		wide = maxf(wide, text.width(row, 100) * px / 100.0)
	var tall := rows.size() * px * 1.05
	var half := Vector2(maxf(wide / 2, 420 * unit) + 90 * unit, tall / 2 + 130 * unit)
	var mid: Vector2 = stage.size / 2 + Vector2(0, -away * (stage.size.y / 2 + half.y + 60 * unit))
	canvas.draw_set_transform(mid, -0.012 - 0.12 * away)
	canvas.draw_rect(Rect2(-half + Vector2(12, 16) * unit, half * 2), Kit.how(0, 1, Kit.SHADOW, 0.28))
	canvas.draw_rect(Rect2(-half, half * 2), Kit.how(0, 1, Kit.SLIP))
	var base := Transform2D(-0.012 - 0.12 * away, mid)
	var done := fposmod(stage.clock - stage.song_at, 9.0) / 4.0
	for r in rows.size():
		var row: String = rows[r]
		var w := text.width(row, 100) * px / 100.0
		var tone: int = rects.keys()[r % rects.size()] if rects else 0
		canvas.draw_set_transform_matrix(base)
		text.write(canvas, row, Vector2(-w / 2, -tall / 2 + (r + 0.92) * px * 1.05 - 0.02 * px), px, clampf(done * rows.size() - r, 0, 1) * w, Kit.MIC + tone, Kit.WHITE, 1.0, r + 3)
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
	kit.lay(canvas, "question", base * Vector2(-half.x + 372 * unit, -half.y + 62 * unit), unit, Kit.how(clampf((stage.clock - stage.song_at) / 1.4, 0, 1), 0, 0), -0.012)
	for x in [-1, 1]:
		kit.lay(canvas, "tape", base * Vector2(x * half.x * 0.93, -half.y + 4 * unit), 1.1 * unit, Kit.how(0, 1, Kit.TAPE, 0.85), 0.7 * x)
	if stage.song.artist:
		var size := 46 * unit
		var w := text.width(stage.song.artist, 100) * size / 100.0
		kit.lay(canvas, "according", base * Vector2(-w / 2 - 20 * unit, half.y - 48 * unit), unit, Kit.how(1, 0, 0), -0.012)
		canvas.draw_set_transform_matrix(base)
		text.write(canvas, stage.song.artist, Vector2(-w / 2 + 130 * unit, half.y - 32 * unit), size, 0, Kit.WHITE, Kit.WHITE, 1.0, 5)
		canvas.draw_set_transform_matrix(Transform2D.IDENTITY)

## A long title in two rows, as even as they can be.
func _split(title: String) -> Array:
	var words := title.split(" ", false)
	if title.length() < 15 or words.size() < 2:
		return [title]
	var best := 1
	for n in range(1, words.size()):
		if absi(" ".join(words.slice(0, n)).length() * 2 - title.length()) < absi(" ".join(words.slice(0, best)).length() * 2 - title.length()):
			best = n
	return [" ".join(words.slice(0, best)), " ".join(words.slice(best))]

# From one sheet to the next.

## An arrow that runs off one sheet and arrives on the next, on the beat on which the next one sings.
func _arrow(canvas: Control, i: int) -> void:
	var lane: Lane = stage.lanes[i]
	if stage.rate <= 0 or not lane.line or not lane.line.entry or lane.to_go > 0.5 or lane.to_go < -0.5:
		return
	var from: int = stage.handoff.giver(i, lane.line.from)
	if from < 0 or not rects.has(from):
		return
	var a: Rect2 = sheets[from].ground
	var b: Rect2 = sheets[i].ground
	var u := sheets[i].u
	var path := _way(a, b, u)
	var t := clampf(1.0 - lane.to_go / 0.5, 0, 1)
	t = t * t * (3 - 2 * t)
	var gone := clampf(-lane.to_go / 0.5, 0, 1)
	var there := 1.0 - gone * gone
	var length := path.size()
	var upto := int(t * (length - 1))
	for half in [[0, mini(upto, length / 2), from], [length / 2, upto, i]]:
		var one := PackedVector2Array()
		var other := PackedVector2Array()
		for k in range(half[0], half[1] + 1):
			var f := float(k) / length
			var side := (path[mini(k + 1, length - 1)] - path[maxi(k - 1, 0)]).normalized().orthogonal() * (7.5 + 4.5 * sin(f * 5.0 + 0.6) + 0.8 * sin(k * 2.3)) * u
			one.append(path[k] + side)
			other.append(path[k] - side)
		if one.size() > 1:
			Kit.band(canvas, one, other, Kit.how(0, 1, Kit.MIC + half[2], there))
	if upto > 2:
		var end := path[upto]
		var way := (end - path[upto - 2]).normalized()
		var side := way.orthogonal()
		canvas.draw_colored_polygon(PackedVector2Array([end + way * 44 * u, end + side * 34 * u - way * 10 * u, end + way * 4 * u, end - side * 32 * u - way * 12 * u]), Kit.how(0, 1, Kit.MIC + (from if t < 0.5 else i), there))
	var sign_ := path[0] + Vector2(0, -52 * u)
	var it: Dictionary = kit.prop["see %d" % i]
	var half := Vector2(it.cell[2], it.cell[3]) / kit.fine * u / 2 + Vector2(16, 12) * u
	canvas.draw_rect(Rect2(sign_ - half, half * 2), Kit.how(0, 1, Kit.SLIP, there * clampf(t * 5, 0, 1)))
	kit.lay(canvas, "see %d" % i, sign_, u, Kit.how(clampf(t * 2.2, 0, 1), 0, 0, there))

## From the edge of one ground to the nearest edge of the other, in an arc.
func _way(a: Rect2, b: Rect2, u: float) -> PackedVector2Array:
	var from: Vector2
	var to: Vector2
	var bow: Vector2
	if absf(a.get_center().y - b.get_center().y) < a.size.y / 2:   # Side by side.
		var way := signf(b.get_center().x - a.get_center().x)
		from = Vector2(a.end.x - 250 * u if way > 0 else a.position.x + 250 * u, a.end.y + 120 * u)
		to = Vector2(b.position.x - 6 * u if way > 0 else b.end.x + 6 * u, b.end.y + 40 * u) + Vector2(way * 200 * u, 0)
		bow = Vector2(0, 170 * u)
	else:
		var way := signf(b.get_center().y - a.get_center().y)
		from = Vector2(a.position.x + 0.56 * a.size.x, a.end.y + 60 * u if way > 0 else a.position.y - 20 * u)
		to = Vector2(clampf(b.get_center().x, b.position.x, b.end.x), b.position.y - 50 * u if way > 0 else b.end.y + 60 * u)
		bow = Vector2(260 * u, 0)
	var path := PackedVector2Array()
	for k in 41:
		var f := k / 40.0
		path.append(from.lerp(to, f) + bow * sin(PI * f) + Vector2(0, 5 * u * sin(f * 17.0)))
	return path
