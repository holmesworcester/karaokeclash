extends "res://core/theme.gd"
## An arcade cabinet from 1980 whose tube draws lines of light. Each window is one tube, in its mic's phosphor.

const Beam := preload("res://themes/wireframe/beam.gd")
const Models := preload("res://themes/wireframe/models.gd")
const Tube := preload("res://themes/wireframe/tube.gd")
const OFF := 0.6            ## Seconds that a tube takes to go dark.

## The words are painted in shades of gray: how hard the gun drives the tube. This gives them their window's phosphor,
## the same curve as the picture and the same mask, so that there is one color on each tube and nothing else.
const TYPE := """shader_type canvas_item;
render_mode skip_vertex_transform;
uniform vec4 pane[4]; uniform vec4 box[4]; uniform vec3 tone[4]; uniform float t; uniform float fine;
varying vec2 spot; varying vec4 ink;
""" + Beam.TUBE + """
int whose(vec2 p) {
	for (int k = 0; k < 4; k++) {
		vec2 b = abs(p - box[k].xy) - box[k].zw;
		if (max(b.x, b.y) <= 0.) return k;
	}
	return 0;
}
void vertex() {
	vec2 p = (MODEL_MATRIX * vec4(VERTEX, 0., 1.)).xy;
	int k = whose(p);
	vec2 q = p - pane[k].xy;
	spot = pane[k].xy + q * bow(q / pane[k].zw);
	VERTEX = spot; ink = COLOR;
}
void fragment() {
	int k = whose(spot);
	vec2 r = (spot - pane[k].xy) / pane[k].zw;
	// Toward the rim the edge gets softer and the three colors part a little.
	vec2 soft = vec2((.35 + .55 * dot(r, r)) * fine, 0.) * TEXTURE_PIXEL_SIZE;
	vec2 slip = vec2(.9 * r.x * abs(r.x) * fine, 0.) * TEXTURE_PIXEL_SIZE;
	vec3 solid = vec3(0.);
	for (int s = -1; s < 2; s += 2) {
		vec2 u = UV + soft * float(s);
		solid += .5 * vec3(texture(TEXTURE, u - slip).a, texture(TEXTURE, u).a, texture(TEXTURE, u + slip).a);
	}
	float most = max(solid.r, max(solid.g, solid.b));
	COLOR = vec4(1.14 * glow(tone[k], min(ink.r, .90), 3.9) * solid / max(most, .001) * roll(r, t) * (1. - .13 * dot(r, r)) * mask(FRAGCOORD.xy, .05) * scan(FRAGCOORD.y, pane[k].w, .19), ink.a * most);
}"""
const DUE := 0.70          ## How hard the gun is driven for a line that is still to be sung: all of the phosphor's own color.
const LATER := 0.80        ## As much of that is left for the last line that waits. The kit alone would leave 0.68.
const SUNG := 0.89         ## For what has been sung: white-hot, a quarter of the color left. The light itself is as hot.

var text := Lyrics.new(_type())
var type := ShaderMaterial.new()
var behind := ShaderMaterial.new()
var beam := Beam.new()
var models := Models.new()
var tubes := {}
var glass: ShaderMaterial
var over: Control
var card: Control
var calm := range(12).map(func(_n): return Vector4.ZERO)              ## Where each line of words is, three to a window, for the picture to stay dim there.
var hushed := range(12).map(func(_n): return 0.0)
var shell: Array = []      ## The lines of what flies to the next tube, as of the last frame.
var gone: Array = []       ## Windows that have just closed: {rect, color, at}.

func _ready() -> void:
	big_face = "VT323"
	text.lead = 0.96
	type.shader = Shader.new()
	type.shader.code = TYPE
	add_child(beam)
	glass = backdrop("shader_type canvas_item;" + Beam.TUBE + """
uniform sampler2D light : filter_linear; uniform vec2 px; uniform float round_; uniform float unit; uniform float t;
uniform vec4 pane[4]; uniform vec3 tone[4]; uniform float lit[4]; uniform vec4 box[4];
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
// What the curved glass shows of the dark room: a far window with its bars, and a lamp along the upper edge.
float room(vec2 r, float wide) {
	vec2 s = r * (1. + .16 * dot(r, r));
	vec2 w = (s - vec2(.60, -.60)) * vec2(wide, 1.);
	w.x += w.y * .22;
	vec2 far = abs(w) - vec2(.30, .22);
	float bars = smoothstep(.0, .05, min(abs(w.x), abs(w.y + .03)));
	return smoothstep(.10, -.06, max(far.x, far.y)) * (.45 + .55 * bars) + .55 * smoothstep(-.52, -1.25, s.y + .30 * s.x * s.x);
}
void fragment() {
	vec2 p = UV * px; vec3 o = vec3(0.);
	for (int k = 0; k < 4; k++) {
		vec2 b = abs(p - box[k].xy) - box[k].zw;
		if (max(b.x, b.y) > 0.) continue;
		float d = off(p, pane[k], round_);
		vec2 r = (p - pane[k].xy) / pane[k].zw;
		if (d < 0.) {
			vec4 g = texture(light, UV);
			float hushed = quiet(p, k);
			float see = room(r + vec2(.17, .09) * vec2(ivec2(k % 2, k / 2)), pane[k].z / pane[k].w) * (1. - .7 * hushed);
			o = tone[k] * (haze(r, lit[k], hushed, t) + (1. - exp(-g.r)) * .22 + (1. - exp(-g.g * .5)) * .42 + see * .075) + see * .014;
			o *= mask(FRAGCOORD.xy, .16) * scan(FRAGCOORD.y, pane[k].w, .34) * mix(.35, 1., smoothstep(0., -26. * unit, d));
		} else {
			// A dark rubber rim, then the bezel, which has nothing but the light of the tube.
			vec2 e = vec2(1., 0.);
			vec2 n = normalize(vec2(off(p + e.xy, pane[k], round_) - off(p - e.xy, pane[k], round_), off(p + e.yx, pane[k], round_) - off(p - e.yx, pane[k], round_)) + .0001);
			vec4 g = textureLod(light, (p - n * (2. * d + 8. * unit)) / px, 0.);
			float edge = d - 7. * unit;
			o = tone[k] * ((.20 - .09 * n.y) * (.6 + .4 * lit[k]) * (.6 + .8 * exp(-edge / (9. * unit))) + (1. - exp(-g.g * .4)) * .4);
			o *= mix(.10, 1., smoothstep(-1., 1., edge / unit)) * smoothstep(0., -3. * unit, max(b.x, b.y));
		}
	}
	COLOR = vec4(o + (h1(UV * 731.) - .5) / 255., 1.);
}""")
	glass.set_shader_parameter("light", beam.sheet.get_texture())
	over = sheet(5, _over)
	card = sheet(6, _card)
	words_on_top()
	behind.shader = Shader.new()
	behind.shader.code = "shader_type canvas_item;" + Beam.TUBE + """
void fragment() {
	float most = 0.;
	for (int k = 0; k < 4; k++) most = max(most, quiet(FRAGCOORD.xy, k));
	COLOR.a = under(COLOR.a, most);
}"""
	over.material = behind
	for it in [card, page, _ghost]:
		it.material = type

## The letters of a terminal, a little fatter than they were, to be read from across a room.
static func _type() -> FontVariation:
	var type_ := FontVariation.new()
	type_.base_font = face("VT323")
	type_.variation_embolden = 0.35
	return type_

func arranged() -> void:
	beam.fit(stage.size)
	for i in tubes.keys():
		if not rects.has(i):
			gone.append({rect = tubes[i].rect, color = _phosphor(i), at = stage.clock})
			tubes.erase(i)
	for i in rects:
		if not tubes.has(i):
			tubes[i] = Tube.new(i, stage, beam, models)
		tubes[i].fit(rects[i])
	for n in 12:
		if not rects.has(n / 3):
			hushed[n] = 0.0
	var unit: float = stage.size.y / 1080
	var edge := (30.0 if rects.size() == 1 else 19.0) * unit
	var panes := []
	var boxes := []
	var tones := []
	for i in 4:
		var r: Rect2 = rects.get(i, Rect2(-9999, -9999, 1, 1))
		boxes.append(_place(r))
		panes.append(_place(r, edge))
		var c := _phosphor(i)
		tones.append(Vector3(c.r, c.g, c.b))
	for pair in [["pane", panes], ["tone", tones], ["round_", (76.0 if rects.size() == 1 else 48.0) * unit]]:
		beam.tell(pair[0], pair[1])
		glass.set_shader_parameter(pair[0], pair[1])
		type.set_shader_parameter(pair[0], pair[1])
	type.set_shader_parameter("box", boxes)
	type.set_shader_parameter("fine", clampf(unit, 0.5, 1.5))
	for pair in [["box", boxes], ["px", stage.size], ["unit", unit]]:
		glass.set_shader_parameter(pair[0], pair[1])

## The mic's color. Red and blue are dark ones, so their phosphor is a little lighter.
func _phosphor(i: int) -> Color:
	var color: Color = stage.lanes[i].color
	return color.lerp(Color.WHITE, 0.18 * smoothstep(0.62, 0.5, color.get_luminance()))

func landed(lane: Lane, mark: Dictionary) -> void:
	tubes[lane.index].hit(mark)

func tick(delta: float) -> void:
	for i in rects:
		_hush(i, delta)
	for near in [false, true]:
		for tube in tubes.values():
			tube.frame(delta, near, level)
	var all := range(4)
	for pair in [["calm", calm], ["hush", hushed], ["t", stage.clock], ["lit", all.map(_lit)]]:
		beam.tell(pair[0], pair[1])
		glass.set_shader_parameter(pair[0], pair[1])
		behind.set_shader_parameter(pair[0], pair[1])
	var thick: float = (1.5 if rects.size() == 1 else 1.15) * stage.size.y / 1080
	beam.tell("eye", all.map(func(i): return Vector4(tubes[i].middle.x, tubes[i].middle.y, tubes[i].focal, thick) if tubes.has(i) else Vector4.ONE))
	beam.tell("wave", all.map(func(i): return tubes[i].wave if tubes.has(i) else Vector2.ZERO))
	beam.tell("open", all.map(_open))
	beam.draw(delta)
	type.set_shader_parameter("t", stage.clock)
	over.queue_redraw()
	card.queue_redraw()

## How warm this tube is. It comes on slowly, idles low and comes up for whoever is next.
func _lit(i: int) -> float:
	if not tubes.has(i):
		return 0.0
	return (0.4 + 0.6 * smoothstep(0.1, 1.8, stage.clock - tubes[i].born)) * (0.5 + 0.5 * minf(1, stage.lanes[i].heat * 1.5))

## A tube that comes on draws a dot, then a line, then the picture.
func _open(i: int) -> Vector2:
	var age: float = stage.clock - tubes[i].born if tubes.has(i) else 0.0
	return Vector2(smoothstep(0.0, 0.16, age), lerpf(0.004, 1, ease(clampf((age - 0.12) / 0.34, 0, 1), 0.4)))

## The picture goes dim behind each line of this window's words, as far as that line shows.
func _hush(i: int, delta: float) -> void:
	var want := [0.0, 0.0, 0.0]
	var places: Dictionary = text.spots.get(i, {})
	for line in stage.lanes[i].shown:
		if not places.has(line.id):
			continue
		var seen: Array = places[line.id]
		var lay: Dictionary = seen[0]
		var n: int = line.row % 3
		want[n] = minf(1, Lyrics.presence(line, stage.lanes[i], stage) * 1.5) * reading(i)
		calm[i * 3 + n] = _place(Rect2(seen[1].x - lay.width / 2, seen[1].y, lay.width, lay.height).grow_individual(lay.px * 0.2, 0, lay.px * 0.2, 0))
	for n in 3:
		hushed[i * 3 + n] = lerpf(hushed[i * 3 + n], want[n], 1 - exp(-delta * 20))

## A box as its middle and half its size, as the shaders want it.
func _place(box: Rect2, less := 0.0) -> Vector4:
	var m := box.get_center()
	return Vector4(m.x, m.y, box.size.x / 2 - less, box.size.y / 2 - less)

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.055, 0.075), rect.size * Vector2(0.89, 0.50))

func target(i: int) -> Vector2:
	return tubes[i].spot(0.5, 0.71)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	# A light phosphor leaves less room above it, so there the words that wait stay darker.
	var room := 1 - 0.14 * smoothstep(0.5, 0.75, lane.color.get_luminance())
	var look := func(line: Dictionary) -> Dictionary:
		var shown := maxf(0.001, Lyrics.presence(line, lane, stage))
		var more := LATER / 0.68 if shown < 0.68 else remap(shown, 0.68, 1, LATER, 1) / shown
		# A second singer in the same window has no color of their own on this tube, so their lines lean.
		return {alpha = more, base = _drive(DUE * room), lit = _drive(SUNG), rim = Color.BLACK, edge = 0.0, tile = _plate,
			dot_rim = Color(0, 0, 0, 0.94), pop = 0.05, lift = 0.05, lean = 0.24 if line.role > 0 and lane.singers.size() > 1 else 0.0}
	text.read(canvas, lane, stage, _box(i), int((104 if rects.size() > 1 else 94) * _unit(i)), look, alpha)

static func _drive(much: float, alpha := 1.0) -> Color:
	return Color(much, much, much, alpha)

## Under each word the unlit tube, and round what has been sung of it the bloom of its phosphor.
func _plate(canvas: CanvasItem, word: Dictionary, place: Dictionary, px: int, alpha: float) -> void:
	var at := Vector2(-place.w / 2, text.font.get_ascent(px) - text.font.get_height(px) / 2)
	var ring := func(words: String, wide: float, color: Color) -> void:
		text.font.draw_string_outline(canvas.get_canvas_item(), at, words, HORIZONTAL_ALIGNMENT_LEFT, -1, px, int(px * wide), color)
	ring.call(place.text, 0.42, Color(0, 0, 0, 0.94 * alpha))
	ring.call(place.text, 0.07, _drive(0.16, alpha))
	var sung: String = place.text.left(int(Lyrics.through(word, stage.bar) * place.text.length()))
	if sung:
		for wide in [0.34, 0.24, 0.14]:
			ring.call(sung, wide, _drive(0.62, 0.24 * alpha))

## A shell that arcs from one tube to the next. It is drawn with what is behind the words.
func draw_handoff(_canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var path := func(k: float) -> Vector2: return a.lerp(b, k) - Vector2(0, 150 * u * sin(PI * k))
	if after <= 0:
		for k in 12:
			shell.append([path.call(maxf(0, t - k * 0.022)), path.call(maxf(0, t - (k + 0.7) * 0.022)), 1.0 - k / 12.0, from.lerp(to, t)])
	else:
		for k in 14:
			var way := Vector2.from_angle(TAU * k / 14 + 0.2) * u
			shell.append([b + way * 150 * after, b + way * (60 + 150 * after), 1.0 - after, to])

## A tube that goes off: it is black at once, its picture falls to a line, and the line to a dot that lingers. All that
## happens below the words, because the tube beside it has the room by then.
func _go_dark(canvas: Control, it: Dictionary, age: float, u: float) -> void:
	var wide: float = it.rect.size.x * 0.46 * pow(1 - minf(1, age * 1.5), 2)
	var mid: Vector2 = it.rect.position + it.rect.size * Vector2(0.5, 0.72)
	var pale: Color = it.color.lerp(Color.WHITE, 0.6)
	var way := Vector2(wide, 0)
	canvas.draw_rect(it.rect, Color(0, 0, 0, 1 - smoothstep(0.55, 1, age)))
	for k in range(1, 7):
		canvas.draw_line(mid - way, mid + way, Color(it.color, 0.09 * (1 - age)), (4 + k * (3 + 9 * exp(-age * 10))) * u, true)
	canvas.draw_line(mid - way, mid + way, Color(pale, 1 - age * age), 5 * u, true)
	canvas.draw_circle(mid, 20 * u * (1 - age), Color(it.color, 0.4 * (1 - age)), true, -1, true)
	canvas.draw_circle(mid, 9 * u * (1 - age), Color(pale, 1 - age * age), true, -1, true)

func _over(canvas: Control) -> void:
	var u: float = stage.size.y / 1080
	gone = gone.filter(func(it): return stage.clock - it.at < OFF)
	for it in gone:
		_go_dark(canvas, it, (stage.clock - it.at) / OFF, u)
	for line in shell:
		canvas.draw_line(line[0], line[1], Color(line[3], 0.15 * line[2]), 9 * u, true)
		canvas.draw_line(line[0], line[1], Color(line[3].lerp(Color.WHITE, 0.3), line[2]), 3 * u, true)
	shell.clear()

func _card(canvas: Control) -> void:
	var show := title_card()
	if show <= 0:
		return
	var u: float = stage.size.y / 1080
	# Inside the top row, so that no letter lies across the edge between an upper and a lower tube.
	var high: float = rects.values()[0].size.y if rects else stage.size.y
	var mid := Vector2(stage.size.x / 2, high * 0.42)
	var px := int(190 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.84:
		px = int(px * 0.92)
	text.say(canvas, stage.song.title, mid, px, Color(SUNG, SUNG, SUNG, show), Color(0, 0, 0, show), int(px * 0.24))
	text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.8), int(76 * u), Color(DUE, DUE, DUE, show), Color(0, 0, 0, show), int(16 * u))
