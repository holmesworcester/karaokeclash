extends "res://core/theme.gd"
## An old manor under a gray sky, cut from old prints and photographs. Its lamps count the singer in, and a war goes by behind the wall.

const Meadow := preload("res://themes/moonwar/meadow.gd")
const Figures := preload("res://themes/moonwar/figures.gd")
const HERE := "res://themes/moonwar/"
const INK := Color(0.045, 0.02, 0.05)
const PIGS := 6              ## They carry the turn from mic to mic.

var text := Lyrics.new(face("YoungSerif"))
var back: ShaderMaterial
var flown := -INF                   ## The beat on which the last dome set out.
var over: Control
var floor_: CanvasLayer
var meadows := {}
var art := {}
var dash: Figures
var _dashed := -1.0

func _ready() -> void:
	big_face = "YoungSerif"
	own = 0.56
	for name_ in ["house", "war", "yard", "sow", "wing", "hat", "rider", "bell", "unicorn", "leg", "eye", "ball", "sky", "turf", "smoke"]:
		var picture := Image.load_from_file(ProjectSettings.globalize_path(HERE + name_ + ".webp"))
		picture.generate_mipmaps()
		art[name_] = ImageTexture.create_from_image(picture)
	art.figures = Figures.read(HERE + "figures.json")
	var shine := GradientTexture2D.new()
	shine.fill = GradientTexture2D.FILL_RADIAL
	shine.fill_from = Vector2(0.5, 0.5)
	shine.fill_to = Vector2(1.0, 0.5)
	shine.gradient = Gradient.new()
	shine.gradient.offsets = PackedFloat32Array([0, 0.25, 0.55, 1])
	shine.gradient.colors = PackedColorArray([Color.WHITE, Color(1, 1, 1, 0.45), Color(1, 1, 1, 0.12), Color(1, 1, 1, 0)])
	art.shine = shine
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float t; uniform vec4 rect[4]; uniform vec4 now[4]; uniform vec4 words[16]; uniform vec4 night[4]; uniform int count;
uniform sampler2D sky : filter_linear_mipmap;
vec3 pastel(vec2 v) { return texture(sky, abs(fract(v * .5) * 2. - 1.)).rgb; }
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
void fragment() {
	vec2 p = UV * px;
	vec3 c = vec3(0.);
	float page = 0.; vec3 calm = vec3(0.);
	for (int k = 0; k < count; k++) {
		vec4 r = rect[k];
		if (p.x < r.x || p.y < r.y || p.x >= r.x + r.z || p.y >= r.y + r.w) continue;
		float heat = now[k].x, flash = now[k].y, boom_x = now[k].z, boom = now[k].w;
		// Everything is counted in heights of the window, from the middle of its top edge.
		vec2 q = vec2((p.x - r.x - r.z * .5) / r.w, (p.y - r.y) / r.w);
		// The shade is a cloud too, with no edge that one can see.
		float ragged = .16 * (pastel(q * vec2(.40, .70) + .37 * float(k) + t * .003).g - .5);
		float clear = 1.;
		for (int n = 0; n < 4; n++) {
			vec4 w = words[k * 4 + n];
			vec2 d = max(vec2(abs(q.x) - w.z, abs(q.y - w.y) - w.w) + .05, 0.);
			clear *= 1. - w.x * smoothstep(.23, 0., length(d) + ragged * smoothstep(.03, .12, length(d)));
		}
		page = 1. - clear;
		calm = night[k].rgb;
		float kk = float(k);
		float low = clamp(q.y / .70, 0., 1.);
		// One gray cover of cloud, with the light low down behind it.
		vec3 far = pastel(q * vec2(.34, .62) + vec2(.50 + .23 * kk + t * .0024, .06 + .31 * kk));
		vec3 near = pastel(q * vec2(.22, .80) + vec2(.21 * kk - t * .0040, .43));
		vec3 cloud = mix(far, near, .45);
		float gray = dot(cloud, vec3(.35, .45, .20));
		float tone = mix(.86, 1.16, low) * (.62 + .66 * gray) * mix(.80, 1.04, heat);
		c = mix(vec3(tone), cloud * tone * 1.5, .22);
		// The sky is drawn in long lines, as on a copper plate. They swell where the cloud is dark.
		float line = abs(fract(q.y * 118. + 3.4 * near.g + .5 * sin(q.x * 2.1 + kk)) - .5) * 2.;
		float dark = clamp(1.10 - tone, 0., 1.);
		c *= 1. - .34 * smoothstep(dark + .22, dark - .22, line) * smoothstep(260., 800., r.w) * (1. - .85 * page);
		vec3 light = vec3(1., .95, .86);
		c += light * exp(-abs(q.y - .70) * 9.) * (.10 + .16 * heat + .30 * flash);
		// Far hills, and guns behind them. One sees them and hears nothing.
		vec2 g = (q - vec2(boom_x - r.z / r.w * .5, .61)) * vec2(.8, 1.);
		c += vec3(1., .86, .64) * boom * (exp(-dot(g, g) / .03) * .55 + exp(-dot(g, g) / .30) * .30);
		float hill = .622 + .017 * sin(q.x * 2.3 + kk * 1.7) + .006 * sin(q.x * 6.1 + kk);
		c *= 1. - .34 * smoothstep(hill, hill + .003, q.y) * smoothstep(.76, .62, q.y);
		c = mix(c, pastel(q * vec2(1.1, 3.2)) * mix(.34, .20, smoothstep(.70, 1., q.y)) * mix(.75, 1., heat), smoothstep(.725, .73, q.y));
		vec2 e = min(p - r.xy, r.xy + r.zw - p) / r.w;
		c *= .72 + .28 * smoothstep(0., .13, min(e.x, e.y));
		c += (h1(floor(p * 1080. / px.y)) - .5) * .05;
	}
	COLOR = vec4(c, 1.);
	COLOR.rgb = mix(COLOR.rgb, calm, .62 * page);
}""")
	back.set_shader_parameter("sky", art.sky)
	floor_ = CanvasLayer.new()
	floor_.layer = 2
	add_child(floor_)
	var runway := CanvasLayer.new()
	runway.layer = 9
	add_child(runway)
	dash = Figures.new(art.figures.piglet, art.sow, PIGS)
	dash.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	dash.visible = false
	runway.add_child(dash)
	over = sheet(5, _over)
	words_on_top()
	for px in [40, 60, 90]:
		text.warm(px, int(px * 0.2))

func arranged() -> void:
	for it in meadows.values():
		it.queue_free()
	meadows.clear()
	for i in rects:
		# Side by side the two houses stand at the outer edges.
		var it := Meadow.new(self, stage.lanes[i], rects[i], rects[i].size.x < stage.size.x * 0.9 and rects[i].position.x > 1)
		floor_.add_child(it)
		meadows[i] = it

func on_beat(beat: int) -> void:
	for it in meadows.values():
		it.on_beat(beat)
		if beat % 4 == 0:
			it.on_bar()

func landed(lane: Lane, mark: Dictionary) -> void:
	meadows[lane.index].landed(mark)

func tick(delta: float) -> void:
	var boxes := []
	var now := []
	var words := PackedVector4Array()
	var night := []
	for i in rects:
		var it: Meadow = meadows[i]
		it.tick(delta)
		boxes.append(Vector4(it.position.x, it.position.y, it.size.x, it.size.y))
		now.append(Vector4(it.lane.heat, it.flash, it.wide - it.boom.x if it.flip else it.boom.x, it.boom.y))
		words.append_array(it.words)
		night.append(it.lane.color.darkened(0.80))
	words.resize(16)
	while boxes.size() < 4:
		boxes.append(Vector4.ZERO)
		now.append(Vector4.ZERO)
		night.append(Color.BLACK)
	for pair in [["px", stage.size], ["t", stage.clock], ["rect", boxes], ["now", now], ["words", words], ["night", night], ["count", rects.size()]]:
		back.set_shader_parameter(pair[0], pair[1])
	dash.visible = stage.clock - _dashed < 0.1
	over.queue_redraw()

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.05, 0.05), rect.size * Vector2(0.90, 0.53))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, 0.4)

## Where the light in a mic's words is now.
func light(i: int) -> Vector2:
	var seen: Array = text.spots.get(i, {}).get(stage.lanes[i].line.get("id"), [])
	if seen:
		for r in seen[0].tracks.size():
			var track: Dictionary = seen[0].tracks[r]
			if stage.bar < track.time[-1] or r == seen[0].tracks.size() - 1:
				return seen[1] + Vector2(Lyrics.edge(track, stage.bar), (r + 0.5) * seen[0].px * text.lead)
	return target(i)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		# Sung words are paler than the picture. Gold stays rich, or it would be the cream of the words to come.
		var gold := smoothstep(0.2, 0.5, minf(lane.color.r, lane.color.g) - lane.color.b)
		var tone: Color = lane.color.lerp(Color.WHITE, lerpf(0.42, 0.06, gold)) if pair.is_empty() else pair[1]
		return {base = Color(1, 0.985, 0.95) if pair.is_empty() else pair[0].lightened(0.25), lit = tone, rim = INK, edge = 0.22,
			halo = Color(INK, 0.40), halo_edge = 0.40, pop = 0.03, lift = 0.05}
	text.read(canvas, lane, stage, _box(i), int(minf(rect.size.y * 0.15, rect.size.x * 0.066) * (0.82 if rects.size() == 1 else 1.0)), look, alpha)

## A litter of piglets carries the turn: out of the one window and into the other.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	_dashed = stage.clock
	var one := _under(a)
	var two := _under(b)
	var tone := from.lerp(to, t)
	dash.material.set_shader_parameter("paper", Meadow.vec(Color(1, 0.97, 0.92).lerp(tone, 0.42)))
	dash.material.set_shader_parameter("ink", Meadow.vec(INK))
	for i in rects:
		if rects[i].has_point(a if t < 0.5 else b):
			meadows[i].shade_behind_words(dash.material)
	for k in PIGS:
		var u := t * 1.35 + after * 0.6 - k * 0.07
		var way := two.x - one.x
		var spot := one.lerp(two, clampf(u, -0.2, 1.5))
		if absf(two.y - one.y) > 1:
			# From row to row they leave at the side and come in again below.
			way = 1.0
			var edge: float = stage.size.x + 0.1 * one.z
			spot = Vector3(lerpf(one.x, edge, u * 2), one.y, one.z) if u < 0.5 else Vector3(lerpf(-0.1 * one.z, two.x, u * 2 - 1), two.y, two.z)
		var high := spot.z
		var hop := absf(sin(PI * (stage.beat * 2 + k * 0.37))) * 0.02 * high
		canvas.draw_texture_rect(art.shine, Rect2(spot.x - 0.13 * high, spot.y - 0.10 * high, 0.26 * high, 0.14 * high), false, Color(tone, 0.55 * (1 - after)))
		dash.pose(k, Meadow.SOW, Vector2(spot.x, spot.y - hop), signf(way) * 0.00016 * high * (1.0 - 0.06 * k), dash.loop("run"), 0, Vector2(stage.beat * 2 + k * 0.29, 0), 0)

## The ground below a place: x, y and the height of the window it is in.
func _under(spot: Vector2) -> Vector3:
	for i in rects:
		if rects[i].has_point(spot):
			return Vector3(spot.x, rects[i].position.y + rects[i].size.y * 0.945, rects[i].size.y)
	return Vector3(spot.x, spot.y, stage.size.y / 2)

## Two shutters open, and the title stands in the lit window.
func _over(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	var px := int(128 * u)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.58:
		px = int(px * 0.92)
	var half := Vector2(maxf(text.width(stage.song.title, px) / 2 + 90 * u, 330 * u), 215 * u)
	canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(INK, 0.34 * card))
	canvas.draw_texture_rect(art.shine, Rect2(mid - half * 2.2, half * 4.4), false, Color(1, 0.72, 0.36, 0.55 * card))
	_stones(canvas, mid, half, u, card)
	canvas.draw_rect(Rect2(mid - half, half * 2), Color(1, 0.955, 0.86, card))
	var angle := PI * 0.80 * smoothstep(0.0, 0.8, card)
	for side in [-1.0, 1.0]:
		_leaf(canvas, mid + Vector2(side * (half.x + 5 * u), 0), -side * half.x * cos(angle), half.y, 0.16 * sin(angle), u, card)
	text.say(canvas, stage.song.title, mid - Vector2(0, 14 * u if stage.song.artist else 0.0), px, Color(INK, card), Color(1, 0.955, 0.86, card), 0)
	if stage.song.artist:
		text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.80), int(46 * u), Color(INK.lightened(0.25), card), Color(1, 0.955, 0.86, card), 0)

## Dressed stone around the window, no two blocks alike.
func _stones(canvas: Control, mid: Vector2, half: Vector2, u: float, card: float) -> void:
	canvas.draw_rect(Rect2(mid - half - Vector2(6, 6) * u, half * 2 + Vector2(12, 12) * u), Color(INK, card))
	for side in [-1.0, 1.0]:
		for k in 5:
			var wide := (46.0 if (k + int(side)) % 2 else 34.0) * u
			var high := half.y * 2 / 5
			_stone(canvas, Rect2(mid.x + side * (half.x + 6 * u) - (wide if side < 0 else 0.0), mid.y - half.y + k * high, wide, high), k * 3 + side, u, card)
		for k in 7:
			var wide := (half.x * 2 + 92 * u) / 7
			_stone(canvas, Rect2(mid.x - half.x - 46 * u + k * wide, mid.y + side * (half.y + 6 * u) - (38 * u if side < 0 else 0.0), wide, 38 * u), k * 5 + side, u, card)

func _stone(canvas: Control, box: Rect2, seed_: float, u: float, card: float) -> void:
	canvas.draw_rect(box, Color(INK, card))
	var face_ := box.grow(-2.2 * u)
	canvas.draw_rect(face_, Color(Color(0.90, 0.87, 0.80).darkened(0.10 * (1 + sin(seed_ * 7.7))), card))
	# Strokes of the needle in the shade at the foot of each block.
	var y := face_.end.y
	while y > face_.end.y - face_.size.y * (0.5 + 0.2 * sin(seed_)):
		canvas.draw_line(Vector2(face_.position.x + 3 * u, y), Vector2(face_.end.x, y - 1.5 * u), Color(INK, 0.55 * card), 1.3 * u, true)
		y -= 5 * u

## One leaf of planks, seen a little from the side, with the grain of the wood and two iron hinges.
func _leaf(canvas: Control, hinge: Vector2, reach: float, half: float, near: float, u: float, card: float) -> void:
	var spot := func(x: float, y: float) -> Vector2: return hinge + Vector2(reach * x, y * half * (1 + near * x))
	canvas.draw_colored_polygon(PackedVector2Array([spot.call(0, -1), spot.call(1, -1), spot.call(1, 1), spot.call(0, 1)]), Color(0.70, 0.66, 0.60, card))
	for k in 56:
		var x := (k + 0.5) / 56.0
		var line := PackedVector2Array()
		for n in 9:
			line.append(spot.call(clampf(x + 0.006 * sin(n * 1.3 + k * 2.1), 0, 1), n / 4.0 - 1))
		canvas.draw_polyline(line, Color(INK, card * (0.30 + 0.25 * sin(k * 1.7))), (1.0 + 0.8 * absf(sin(k * 2.3))) * u, true)
	for k in 9:
		canvas.draw_line(spot.call(k / 8.0, -1), spot.call(k / 8.0, 1), Color(INK, card), (5.0 if k % 8 == 0 else 3.2) * u, true)
	for y in [-0.72, 0.72]:
		canvas.draw_line(spot.call(0, y), spot.call(1, y), Color(INK, card), 46 * u)
		canvas.draw_line(spot.call(0.01, y), spot.call(0.99, y), Color(0.80, 0.76, 0.69, card), 39 * u)
		for k in 5:
			canvas.draw_line(spot.call(0.01, y + 0.02 * k), spot.call(0.99, y + 0.02 * k), Color(INK, 0.45 * card), 1.4 * u, true)
		canvas.draw_line(spot.call(0, y), spot.call(0.62, y), Color(INK, card), 11 * u, true)
		for k in 4:
			canvas.draw_circle(spot.call(0.08 + 0.16 * k, y), 3 * u, Color(0.75, 0.72, 0.66, card))
	for y in [-1.0, 1.0]:
		canvas.draw_line(spot.call(0, y), spot.call(1, y), Color(INK, card), 5 * u, true)
