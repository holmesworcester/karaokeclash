extends "res://core/theme.gd"
## A page of hell. Each window is a miniature with a hellmouth of its own. Whoever sings falls through it, jaw behind jaw.

const Paint := preload("res://themes/hellmouth/paint.gd")
const Tunnel := preload("res://themes/hellmouth/tunnel.gd")
const Company := preload("res://themes/hellmouth/company.gd")
const IN := 0.75        ## Seconds a soul falls, out of sight.
const OUT := 1.25       ## And how long it takes to come back.
const DEEP := 4.2       ## A falling soul is halved this many times.

## What one window holds.
class Pane:
	var pic: Rect2          ## The picture inside its frame.
	var root := Control.new()
	var tunnel: Tunnel
	var shade := ColorRect.new()
	var devils := Control.new()
	var front := Control.new()
	var leaves := Control.new()
	var toss := 0.0         ## Everybody is thrown up when the beast swallows.
	var boil := 0.0         ## The fire under it all climbs with the streak.
	var eaten := 0
	var souls: Array[Dictionary] = []

var text := Lyrics.new(face("Almendra"))
var loud := Lyrics.new(face("NewRocker"))
var page_look: ShaderMaterial
var shade_look := Shader.new()
var panes := {}
var over: Control
var company := Company.new()
var dice := RandomNumberGenerator.new()
var stands := CanvasLayer.new()

func _ready() -> void:
	big_face = "NewRocker"
	page_look = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float margin; uniform sampler2D vellum : repeat_enable, filter_linear_mipmap;
float band(float d, float a, float b) { return smoothstep(a - .6, a + .6, d) * (1. - smoothstep(b - .6, b + .6, d)); }
void fragment() {
	vec2 at = UV * px;
	vec3 skin = texture(vellum, at / vec2(700., 440.)).rgb;
	float grain = dot(skin, vec3(.333)) / .72;
	vec3 c = skin * 1.12;
	float u = px.y / 1080.;
	for (int k = 0; k < own_count; k++) {
		vec4 r = own_rect[k];
		if (at.x < r.x || at.y < r.y || at.x > r.x + r.z || at.y > r.y + r.w) continue;
		vec3 tone = own_tone[k];
		c = mix(c, c * mix(tone, vec3(1.), .45), .45);
		vec2 p = at - r.xy;
		// From the edge of the picture outward: ink, the mic's color with a white thread, ink, gold leaf, ink.
		float d = margin - min(min(p.x, p.y), min(r.z - p.x, r.w - p.y));
		c = mix(c, vec3(.07, .04, .05), band(d, 0., 15. * u));
		c = mix(c, tone, band(d, 2. * u, 8. * u));
		c = mix(c, mix(tone, vec3(1.), .75), band(d, 4.2 * u, 5.4 * u));
		c = mix(c, vec3(.86, .62, .20) * (.8 + .45 * grain * sin(at.x * .013 + at.y * .017)), band(d, 9.5 * u, 13.5 * u));
		if (d > 0.) break;
		// The ground: a dark shade of the color in quiet lozenges, warm around the mouth.
		float h = r.w - 2. * margin;
		vec2 q = vec2(p.x - r.z * .5, p.y - margin) / h;
		float glow = exp(-dot((q - vec2(0., .86)) * vec2(1.2, 1.7), (q - vec2(0., .86)) * vec2(1.2, 1.7)) * 1.6);
		vec2 l = vec2(q.x + q.y, q.x - q.y) * 9.;
		vec2 f = abs(fract(l) - .5);
		float line = smoothstep(.455, .485, max(f.x, f.y));
		float stud = smoothstep(.075, .05, length(fract(l + .5) - .5));
		c = tone * (.135 + .035 * line + .06 * stud) + tone * glow * (.16 + .20 * own_heat[k]);
		// A floor of rock in the painters' round steps.
		float top = .925 - .018 * abs(sin(q.x * 9.)) - .01 * abs(sin(q.x * 23. + 1.));
		c = mix(c, tone * (.34 - .6 * (q.y - top)), smoothstep(top - .002, top + .002, q.y));
		c *= 1. - .75 * smoothstep(.007, .003, abs(q.y - top));
		c *= .75 + .35 * grain;
		break;
	}
	COLOR = vec4(c, 1.);
}""".replace("COLOR = vec4(c, 1.)", "COLOR.rgb = c"))
	page_look.set_shader_parameter("vellum", Paint.pic("vellum"))
	# Night behind the words, so that they read while the jaws go by.
	shade_look.code = """shader_type canvas_item; uniform vec3 tone; uniform float much;
void fragment() {
	vec2 q = abs((UV - vec2(.5, .27)) / vec2(.56, .36));
	COLOR = vec4(tone * .07, much * exp(-1.1 * pow(pow(q.x, 3.) + pow(q.y, 3.), 1.2)));
}"""
	stands.layer = 3
	add_child(stands)
	over = sheet(5, _over)
	words_on_top()
	text.gap = 0.20
	for px in [36, 52, 74]:
		text.warm(px, int(px * 0.2))

func _margin() -> float:
	return stage.size.y * (0.026 if rects.size() > 1 else 0.032)

func arranged() -> void:
	for pane in panes.values():
		pane.root.queue_free()
	panes.clear()
	for i in rects:
		panes[i] = _open(i)

func _open(i: int) -> Pane:
	var it := Pane.new()
	it.pic = rects[i].grow(-_margin())
	it.root.position = it.pic.position
	it.root.size = it.pic.size
	var tone: Color = stage.lanes[i].color
	var clip := Control.new()
	clip.size = it.pic.size
	clip.clip_contents = true
	it.tunnel = Tunnel.new(tone, it.pic.size)
	it.shade.size = it.pic.size
	it.shade.material = Paint.tinted(shade_look, tone)
	it.devils.material = Paint.dye(tone)
	it.leaves.material = it.devils.material
	for pair in [[it.devils, _devils], [it.front, _front], [it.leaves, _leaves]]:
		pair[0].texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		pair[0].draw.connect(pair[1].bind(i))
	for part in [it.tunnel, it.devils, it.shade, it.front]:
		clip.add_child(part)
	it.root.add_child(clip)
	it.root.add_child(it.leaves)
	stands.add_child(it.root)
	return it

func new_song() -> void:
	for pane in panes.values():
		pane.souls.clear()

func tick(delta: float) -> void:
	page_look.set_shader_parameter("px", stage.size)
	page_look.set_shader_parameter("margin", _margin())
	var next := _next()
	for i in panes:
		_live(i, panes[i], delta, next)
	over.queue_redraw()

## Whose turn comes first.
func _next() -> int:
	var next := -1
	for i in rects:
		var lane = stage.lanes[i]
		if lane.line and lane.line.entry and lane.to_go > 0 and lane.to_go < 2 and (next < 0 or lane.to_go < stage.lanes[next].to_go):
			next = i
	return next

func _live(i: int, it: Pane, delta: float, next: int) -> void:
	var lane = stage.lanes[i]
	it.boil = lerpf(it.boil, clampf(lane.streak / 14.0, 0, 1), 1 - exp(-delta * 3))
	var before := it.tunnel.home
	it.tunnel.live(stage, lane, delta, _gaze(i, it, next))
	it.toss = 1.0 if it.tunnel.home != before else maxf(0, it.toss - delta / 0.55)
	it.shade.material.set_shader_parameter("much", 0.74 * it.tunnel.low)
	for soul in it.souls:
		soul.age += delta
	it.souls = it.souls.filter(func(soul): return soul.age < (OUT if soul.out else IN))
	it.devils.queue_redraw()
	it.front.queue_redraw()

## The eyes run along with the light over the words, or look at the next singer.
func _gaze(i: int, it: Pane, next: int) -> Vector2:
	var eyes := target(i) - Vector2(0, 0.2 * it.pic.size.y)
	var goal := eyes + Vector2(0, 0.2 * it.pic.size.y)
	var lane = stage.lanes[i]
	var seen: Array = text.spots.get(i, {}).get(lane.line.get("id", -1), [])
	if seen:
		goal = _light(seen)
	elif next >= 0 and next != i:
		goal = rects[next].get_center()
	return ((goal - eyes) / (0.55 * it.pic.size.y)).limit_length(1)

func _light(seen: Array) -> Vector2:
	var row := 0
	for r in seen[0].tracks.size():
		if stage.bar >= seen[0].tracks[r].time[0]:
			row = r
	return seen[1] + Vector2(Lyrics.edge(seen[0].tracks[row], stage.bar), (row + 0.5) * seen[0].px * text.lead)

## Two scenes from the page, one on each side, and two more in a wide window. Every color has its own.
func _devils(i: int) -> void:
	var it: Pane = panes[i]
	var lane = stage.lanes[i]
	var h := it.pic.size.y
	var half := it.pic.size.x / 2
	var unit := h * 0.00095
	company.canvas = it.devils
	company.now = stage.clock + i * 3
	company.beat = stage.beat
	company.on = stage.rate > 0
	company.zeal = smoothstep(0.1, 0.75, lane.heat)
	company.voice = clampf(lane.voice.get("voice", 0.0), 0, 1)
	for k in 2 if half > 1.5 * h and level < 3 else 1:
		var off := minf([0.86, 1.46][k] * h, half - 0.27 * h)
		for side in [-1, 1]:
			var spot := Vector2(half + side * off, h * (0.985 - 0.07 * sin(PI * it.toss)))
			company.home = Transform2D(0, Vector2(-side * unit, unit), 0, spot)
			company.play(Company.SETS[(i + 2 * k) % 4][(side + 1) / 2])
	if i % 4 == 0:
		it.tunnel.blaze = maxf(it.tunnel.blaze, 0.7 * company.strike(stage.beat, 4))

## The fire at our feet, the count between the teeth, and whoever falls in or is let out.
func _front(i: int) -> void:
	var it: Pane = panes[i]
	var lane = stage.lanes[i]
	var h := it.pic.size.y
	var many := int(it.pic.size.x / h * (7 - level))
	var warm: float = 0.05 + 0.03 * lane.heat + 0.07 * it.boil
	for k in many:
		var edge := absf(2.0 * k / (many - 1) - 1)
		var tall: float = warm * (0.55 + 0.75 * edge) * (0.8 + 0.2 * sin(stage.clock * 5 + k * 2.1)) * (1 + 0.25 * stage.pulse * lane.heat)
		Paint.flame(it.front, Transform2D.IDENTITY, Vector2(it.pic.size.x * k / (many - 1), h * 1.01), (0.15 if k % 2 else -0.15) * h, tall * h, k * 2, stage.clock * 3 + k * 1.7)
	if lane.count > 0:
		var hit: float = exp(-lane.into * 8)
		loud.say(it.front, str(lane.count), it.tunnel.mouth + Vector2(0, 0.012 * h), int(0.16 * h), Paint.GOLD.lerp(Color.WHITE, hit), Paint.INK, int(0.03 * h), Vector2.ONE * (0.8 + 0.1 * (4 - lane.count) + 0.45 * hit))
	for soul in it.souls:
		_soul(it, soul, h)

## Everybody falls along a straight line into the middle, and comes back along another.
func _soul(it: Pane, soul: Dictionary, h: float) -> void:
	if soul.age < 0:
		return
	var u: float = soul.age / (OUT if soul.out else IN)
	var near := pow(0.5, DEEP * (1 - 1.12 * u if soul.out else u))
	var spot: Vector2 = it.tunnel.mouth + (soul.way * h - Vector2(0, 0.55 * h * sin(PI * minf(1, 1.5 * u)) * float(not soul.out))) * near
	var turn: float = soul.spin * u * TAU
	var alpha := minf(1, u * 6) if soul.out else minf(1, (1 - u) * 5)
	var at := Transform2D(turn, Vector2.ONE * 0.00100 * h * near, 0, spot) * Transform2D(0, Vector2(0, 120))
	Paint.put(it.front, "soul%d!" % posmod(soul.kind, 4), at, Color(1, 1, 1, alpha))

## The margin's leaves: two up each side and one over the top.
func _leaves(i: int) -> void:
	var it: Pane = panes[i]
	var size := it.pic.size
	var fit := size.y * 0.47 / 1332
	var off := 102 * fit - _margin()
	for side in [-1, 1]:
		for y in [0.26, 0.74]:
			Paint.stamp(it.leaves, "leaf", Vector2(size.x / 2 + side * (size.x / 2 - off), size.y * y), Vector2(-side * fit, fit), 0, Vector2(110, 666))
	Paint.stamp(it.leaves, "leaf", Vector2(size.x / 2, off), Vector2(-fit, fit), -PI / 2, Vector2(110, 666))

## A burning soul flies from the singer who is done into the mouth of the one who is next.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	if after > 0:
		return
	var go := t * t * (3 - 2 * t)
	var tall: float = 0.13 * stage.size.y * (1 - 0.7 * smoothstep(0.75, 1, t))
	var bend := (b - a).orthogonal() * 0.14
	var path := func(u: float) -> Vector2: return a.lerp(b, u) + bend * sin(PI * u)
	for k in range(7, -1, -1):
		var u := maxf(0, go - k * 0.03)
		var way: Vector2 = path.call(u + 0.02) - path.call(u)
		Paint.put(canvas, "flame%d" % (k % 3), Transform2D(way.angle() - PI / 2, Vector2(0.75, 0.7) * tall / 300 * (1 - k * 0.09), 0, path.call(u)), Color(from.lerp(to, u).lerp(Color.WHITE, 0.35), 0.9 - 0.1 * k))
	Paint.put(canvas, "soul1!", Transform2D(0.5 * sin(t * 14), Vector2.ONE * tall / 300, 0, path.call(go)) * Transform2D(0, Vector2(0, 120)))

func target(i: int) -> Vector2:
	return panes[i].pic.position + panes[i].tunnel.mouth

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func landed(lane: Lane, mark: Dictionary) -> void:
	var it: Pane = panes[lane.index]
	match mark.kind:
		0:
			it.eaten += 1
			var side := -1 if it.eaten % 2 else 1
			it.souls.append({out = false, age = 0.0, kind = it.eaten, way = Vector2(side * 0.62, 0.42), spin = side * 0.6})
			it.tunnel.bite()
		1:
			it.tunnel.blaze = maxf(it.tunnel.blaze, 0.5)
		2:
			it.tunnel.blaze = 1.0
		3:
			it.tunnel.blaze = 0.9
			it.tunnel.burp = 1.0
			it.tunnel.awe = 1.0
			var many: int = 3 + 2 * mark.grade
			for k in many:
				# They fan out below the words.
				var way := Vector2.from_angle(lerpf(-0.12, PI + 0.12, (k + 0.5) / many)) * dice.randf_range(0.85, 1.15)
				it.souls.append({out = true, age = -0.04 * (k * 3 % many), kind = k + mark.id, way = way, spin = dice.randf_range(-0.5, 0.5)})

func _over(canvas: Control) -> void:
	var card := title_card()
	if card > 0:
		var px := int(0.12 * stage.size.y)
		var room: float = stage.size.x * 0.76
		px = int(minf(px, px * room / loud.width(stage.song.title, px)))
		var mid: Vector2 = stage.size * Vector2(0.5, 0.5)
		_scroll(canvas, stage.song.title, mid, px, card)
		if stage.song.artist:
			text.say(canvas, stage.song.artist, mid + Vector2(0, px * 1.25), int(px * 0.5), Color(Paint.CREAM, card), Color(Paint.INK, card), int(px * 0.14))

## The title is on a scroll, which unrolls from its middle.
func _scroll(canvas: CanvasItem, words: String, spot: Vector2, px: int, open: float) -> void:
	var alpha := minf(1, open * 4)
	var half := (loud.width(words, px) * 0.5 + px * 0.25) * open
	var fit := px * 1.45 / 132
	for side in [-1, 1]:
		Paint.stamp(canvas, "scroll", spot + Vector2(side * half, 0), Vector2(-side * fit, fit), 0, Vector2(130, 98), Rect2(0, 0, 130, 200), Color(1, 1, 1, alpha))
	var sheet_ := Rect2(spot.x - half - 1, spot.y - 66 * fit, 2 * half + 2, 132 * fit)
	canvas.draw_texture_rect_region(Paint.pic("vellum"), sheet_, Rect2(Vector2.ZERO, sheet_.size * minf(1, 500 / sheet_.size.x)), Color(1.22, 1.24, 1.22, alpha))
	for y in [sheet_.position.y, sheet_.end.y]:
		canvas.draw_line(Vector2(sheet_.position.x, y), Vector2(sheet_.end.x, y), Color(Paint.INK, alpha), 5 * fit)
	loud.say(canvas, words, spot, px, Color(Paint.INK, clampf(open * 3 - 2, 0, 1)))

func _box(i: int) -> Rect2:
	var pic: Rect2 = panes[i].pic
	return Rect2(pic.position + pic.size * Vector2(0.045, 0.035), pic.size * Vector2(0.91, 0.52))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var size: Vector2 = panes[i].pic.size
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		# Dark colors are lit paler, to stand out from the page. Gold stays rich, to stand out from the cream.
		var pale := 0.42 * clampf((0.73 - tone.get_luminance()) / 0.25, 0, 1)
		return {base = Color(1, 0.98, 0.93), lit = tone.lerp(Color.WHITE, pale), rim = tone.darkened(0.92), edge = 0.30, pop = 0.05, lift = 0.12, tilt = 0.02}
	text.read(canvas, lane, stage, _box(i), int(minf(size.y * 0.15, size.x * 0.085)), look, alpha)
