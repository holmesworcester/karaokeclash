extends "res://core/theme.gd"
## A front yard with a blender too big to ignore, in the middle of it, a little house to one side and the words across the evening sky.

const Goo := preload("res://themes/liquefy/goo.gd")
const Men := preload("res://themes/yard/men.gd")
const Appliance := preload("res://themes/yard/appliance.gd")
const Heavens := preload("res://themes/yard/sky.gd")
const Twister := preload("res://themes/yard/twister.gd")
const Zap := preload("res://themes/yard/zap.gd")
const CREAM := Color(1.0, 0.96, 0.92)
const INK := Color(0.23, 0.08, 0.20)

var text := Lyrics.new(face("LeagueSpartan"))
var men := Men.new()
var appliance := Appliance.new()
var heavens := Heavens.new()
var twister := Twister.new()
var back: ShaderMaterial
var layers: Array = []
var within: Goo
var day: SubViewport     ## The sun is painted here first, so that the sky's shader can put clouds over it.
var dial: Control
var without: Goo
var go := [0.0, 0.0, 0.0, 0.0]
var praise := [0.0, 0.0, 0.0, 0.0]
var zapped := false

func _ready() -> void:
	big_face = "AlfaSlabOne"
	text.gap = 0.04
	own = 0.8
	back = backdrop("""shader_type canvas_item;
uniform vec2 px;
uniform float t;
uniform float zap;     // A strike on the blenders lights the whole lid.
uniform float decks;   // Rows of windows: each has a sky of its own.
uniform sampler2D sun : filter_linear;
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float grain(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h1(i), h1(i + vec2(1., 0.)), f.x), mix(h1(i + vec2(0., 1.)), h1(i + vec2(1.)), f.x), f.y);
}
// Heaped round tops: 1 in the middle of the nearest lump.
float puffs(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); float best = 0.;
	for (int y = 0; y <= 1; y++) for (int x = 0; x <= 1; x++) {
		vec2 c = vec2(float(x), float(y)) - step(f, vec2(.5));
		float h = h1(i + c);
		best = max(best, 1. - length(f - c - .5 - .35 * (vec2(h, fract(h * 7.3)) - .5)) / (.60 + .25 * h));
	}
	return best;
}
float billow(vec2 p) { return .50 * grain(p) + .26 * grain(p * 2.2 + 7.) + .15 * grain(p * 4.7 + 3.) + .09 * grain(p * 9.9 + 1.); }
// One bank of cloud: flat underneath at `base`, heaped up `tall` where it is thickest, with sky between
// one heap and the next. Returns how far inside it a point is (below 0 is out), then how far under its top.
vec2 bank(vec2 p, float speed, float base, float tall, float wide, float lumps, float seed) {
	float x = p.x + t * speed;
	float m = smoothstep(.36, .70, grain(vec2(x * wide, seed)));
	if (m <= 0.) return vec2(-1.);
	vec2 q = vec2(x, p.y) * lumps + vec2(seed * 7., 0.);
	q += .18 * vec2(grain(q * 2.1 + t * .3), grain(q * 2.1 + 5. - t * .3));     // It boils a little.
	float heap = .68 * puffs(q) + .32 * puffs(q * 2.4 + 3.);
	float top = base - tall * m - (heap - .45) * 1.1 / lumps;
	float under = base + (grain(vec2(x * lumps * 1.6, seed + 4.)) - .5) * .05 - (1. - m) * tall * .25;
	return vec2(min(p.y - top, under - p.y), p.y - top);
}
// A bolt from `top` of the sky down, somewhere across a stretch of it.
float bolt(vec2 p, float wide, float seed) {
	float x = (fract(p.x / wide) - .5) * wide + .18 * (h1(vec2(seed, 2.)) - .5);
	float path = .10 * (grain(vec2(p.y * 14., seed)) - .5) + .035 * (grain(vec2(p.y * 47., seed + 9.)) - .5);
	float off = abs(x - path);
	float fork = abs(x - path - (p.y - .30) * (h1(vec2(seed, 5.)) - .5) * 1.4 - .03 * (grain(vec2(p.y * 40., seed + 3.)) - .5));
	float d = min(off, p.y > .30 ? fork * 1.6 : 9.);
	return step(.14, p.y) * step(p.y, .60) * (smoothstep(.006, .001, d) + .35 * exp(-d * 70.));
}
void fragment() {
	// A storm coming on fast: a black, boiling lid of cloud with torn edges, lit from inside, and now
	// and then a fork of lightning.
	float y_ = fract(UV.y * decks * .9999);
	vec2 p = vec2(UV.x * px.x * decks / px.y, y_);
	float c_ = mix(.20, .80, smoothstep(.30, .76, y_));
	float cover = 0.;
	float tick = floor(t * 1.1);
	float since = fract(t * 1.1);
	float flash = step(.62, h1(vec2(tick, 7.))) * exp(-since * 7.) * step(-.4, sin(since * 60.));
	flash = max(flash, zap);
	if (y_ < .70) {
		float billows = billow(p * vec2(4., 8.) + vec2(t * .9, 0.));   // Where a flash shows through.
		// Far off, low and small and slow, still catching some light.
		vec2 b = bank(p, .10, .60, .20, 2.6, 13., 3.);
		float a = smoothstep(.0, .008, b.x);
		float body = mix(.62, .34, smoothstep(.0, .10, b.y)) + flash * .25;
		c_ = mix(c_, body, a * .92);
		cover = a * .5;
		// Nearer: taller, darker, going by faster.
		b = bank(p, .32, .47, .30, 1.7, 7.5, 11.);
		a = smoothstep(.0, .008, b.x);
		body = mix(.55, .15, smoothstep(.0, .075, b.y)) + .07 * puffs(p * 16. + vec2(t * 5., 0.)) - .10 * smoothstep(.1, .3, b.y) + flash * .55 * smoothstep(.3, .9, billows);
		c_ = mix(c_, body, a);
		cover = max(cover, a * .82);
		// Overhead: enormous, black, tearing past.
		b = bank(p, .95, .34, .44, 1.0, 4.2, 29.);
		a = smoothstep(.0, .012, b.x);
		float edge = smoothstep(.05, .0, b.x);
		body = .035 + .07 * puffs(p * 9. + vec2(t * 8.5, 0.)) + .22 * edge + .18 * smoothstep(.09, .0, b.y) + flash * (.2 + .9 * smoothstep(.35, .85, billows));
		c_ = mix(c_, body, a);
		cover = max(cover, a * .95);
		c_ = mix(c_, 1.25, flash * bolt(p, .9, tick));
	}
	c_ += .10 * flash * (1. - smoothstep(.45, .70, y_));
	vec3 c = vec3(c_);
	COLOR = vec4(c, 1.);
	vec4 s = texture(sun, UV);   // Gold in every window's color, and behind the weather.
	COLOR.rgb = mix(COLOR.rgb, s.rgb / max(s.a, .001), s.a * (1. - .86 * cover));
}""")
	day = SubViewport.new()
	day.transparent_bg = true
	day.disable_3d = true
	day.size_2d_override_stretch = true
	day.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	dial = Control.new()
	dial.draw.connect(func() -> void: heavens.paint_sun(dial, stage, rects))
	day.add_child(dial)
	add_child(day)
	back.set_shader_parameter("sun", day.get_texture())
	layers.append(sheet(2, _ground))
	layers.append(sheet(4, func(canvas: Control) -> void:
		_glory(canvas)
		_people(canvas, false)))
	layers.append(sheet(5, func(canvas: Control) -> void: _each(func(i, u): appliance.paint_base(canvas, stage, stage.lanes[i], rects[i], u, go[i]))))
	within = Goo.new(6, func(goo) -> void: _each(func(i, u): appliance.paint_within(goo, stage, stage.lanes[i], rects[i], u, go[i])))
	add_child(within)
	layers.append(sheet(7, func(canvas: Control) -> void: _each(func(i, u): appliance.paint_glass(canvas, stage, rects[i], u, go[i]))))
	without = Goo.new(8, func(goo) -> void:
		goo.place()
		_each(func(i, u): appliance.paint_without(goo, stage, stage.lanes[i], rects[i], u, go[i]))
		goo.place()
		goo.fly())
	add_child(without)
	layers.append(sheet(9, func(canvas: Control) -> void:
		_each(func(i, u): Zap.paint(canvas, stage.clock, rects[i].position.y, appliance.mouth(rects[i], u), u))
		_people(canvas, true)))
	layers.append(sheet(10, _title))
	words_on_top()

func new_song() -> void:
	men.new_song()
	twister.new_song()

func _each(paint: Callable) -> void:
	for i in rects:
		paint.call(i, _unit(i))

func tick(delta: float) -> void:
	men.gather(stage)
	for i in 4:
		var want := clampf(maxf(0.4 + 0.6 * stage.lanes[i].heat, stage.crowd.solid), 0.0, 1.0)
		go[i] = lerpf(go[i], want, 1.0 - exp(-delta * 5))
		praise[i] *= exp(-delta * 2.5)
	twister.watch(stage)
	back.set_shader_parameter("px", stage.size)
	back.set_shader_parameter("t", stage.clock)
	var struck := Zap.ago(stage.clock)
	back.set_shader_parameter("zap", exp(-struck * 6.0) if struck < Zap.LASTS else 0.0)
	if struck < Zap.LASTS and not zapped:   # The blenders go up.
		_each(func(i, u): without.throw(appliance.mouth(rects[i], u), Appliance.FLAVORS[i], u, 36, 1.6))
	zapped = struck < Zap.LASTS
	day.size = Vector2i(stage.size * 0.5)
	day.size_2d_override = Vector2i(stage.size)
	dial.queue_redraw()
	back.set_shader_parameter("decks", 2.0 if rects.values().any(func(r): return r.position.y > stage.size.y * 0.25) else 1.0)
	within.update(stage.size, stage.clock)
	without.update(stage.size, stage.clock)
	for it in layers:
		it.queue_redraw()

func _unit(i: int) -> float:
	return minf(rects[i].size.x / 960, rects[i].size.y / 540)

## The sky the words are written on, above the house and the blender.
func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.04, 0.02), rect.size * Vector2(0.92, 0.33))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return _box(i).get_center()

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not rects.has(i):
		return
	var u := _unit(i)
	var mouth := appliance.mouth(rects[i], u)
	praise[i] = 1.0
	if mark.kind == 0:
		men.word(i)
	var color: Color = Appliance.FLAVORS[i]
	match mark.kind:
		0:
			without.throw(mouth, color, u, 12 + 4 * mark.grade)
		1:
			without.throw(mouth, color.lerp(Color.WHITE, 0.45), u, 10)
		3:
			without.throw(mouth, color, u, 40, 1.7)
			without.throw(Appliance.spot(rects[i], u), color.lerp(Color.WHITE, 0.3), u, 18, 0.9)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var u := _unit(i)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color.lerp(Color.WHITE, 0.15) if pair.is_empty() else pair[1]
		return {base = CREAM if pair.is_empty() else pair[0].lightened(0.3), lit = tone, rim = INK, edge = 0.2, shade = Color(0, 0, 0, 0.45),
			pop = 0.14, lift = 0.12, tilt = 0.04, flash = 0.5}
	text.read(canvas, lane, stage, _box(i), int(84 * u), look, alpha, true)

## The house, the lawn and the walk.
func _ground(canvas: Control) -> void:
	for i in rects:
		var rect: Rect2 = rects[i]
		var u := _unit(i)
		var tone: Color = stage.lanes[i].color
		var x := rect.position.x
		var w := rect.size.x
		var lawn := rect.end.y - 190 * u
		twister.paint(canvas, stage, rect, u, i)   # Behind the house and the fence.
		# A little house at the side, low enough to leave the sky to the words.
		var end := x + w * 0.17
		var eave := lawn - 96 * u
		var wall := tone.lerp(CREAM, 0.25).darkened(0.22)
		var peak := Vector2(x + (end - x) * 0.46, eave - 56 * u)
		canvas.draw_rect(Rect2(end - 46 * u, peak.y + 8 * u, 20 * u, 40 * u), tone.darkened(0.6))
		canvas.draw_rect(Rect2(x, eave, end - x, lawn - eave), wall)
		canvas.draw_colored_polygon(PackedVector2Array([Vector2(x, eave), peak, Vector2(end, eave)]), wall)
		var y := eave + 18 * u
		while y < lawn:
			canvas.draw_line(Vector2(x, y), Vector2(end, y), wall.darkened(0.16), 3 * u)
			y += 18 * u
		for side in [Vector2(x - 6 * u, eave + 4 * u), Vector2(end + 20 * u, eave + 4 * u)]:
			canvas.draw_line(peak, side, tone.darkened(0.55), 14 * u)
		canvas.draw_circle(peak, 7 * u, tone.darkened(0.55))
		canvas.draw_rect(Rect2(x + 20 * u, lawn - 74 * u, 40 * u, 74 * u), tone.darkened(0.55))
		canvas.draw_circle(Vector2(x + 51 * u, lawn - 36 * u), 4 * u, Color(1.0, 0.85, 0.4))
		var window := Vector2(end - 46 * u, eave + 46 * u)
		canvas.draw_rect(Rect2(window - Vector2(26, 24) * u, Vector2(52, 48) * u), CREAM)
		canvas.draw_rect(Rect2(window - Vector2(21, 19) * u, Vector2(42, 38) * u), Color(1.0, 0.83, 0.46))
		canvas.draw_line(window - Vector2(0, 19 * u), window + Vector2(0, 19 * u), CREAM, 4 * u)
		canvas.draw_line(window - Vector2(21 * u, 0), window + Vector2(21 * u, 0), CREAM, 4 * u)
		# Picket fence on the far side.
		var px := end + 14 * u
		while px < rect.end.x:
			canvas.draw_rect(Rect2(px, lawn - 58 * u, 16 * u, 62 * u), CREAM.darkened(0.08))
			canvas.draw_circle(Vector2(px + 8 * u, lawn - 58 * u), 8 * u, CREAM.darkened(0.08))
			px += 30 * u
		canvas.draw_rect(Rect2(end + 10 * u, lawn - 40 * u, maxf(0.0, rect.end.x - end - 10 * u), 8 * u), CREAM.darkened(0.15))
		var grass := Color(0.42, 0.72, 0.36).lerp(tone, 0.34)
		canvas.draw_rect(Rect2(x, lawn, w, rect.end.y - lawn), grass)
		for k in int(w / (64 * u)) + 1:   # Mown in stripes.
			canvas.draw_rect(Rect2(x + k * 64 * u, lawn, minf(32 * u, w - k * 64 * u), rect.end.y - lawn), grass.darkened(0.07))
		canvas.draw_rect(Rect2(x, rect.end.y - 30 * u, w, 30 * u), Color(0.82, 0.80, 0.82))
		for k in int(w / (90 * u)) + 1:
			canvas.draw_line(Vector2(x + k * 90 * u, rect.end.y - 30 * u), Vector2(x + k * 90 * u - 12 * u, rect.end.y), Color(0.62, 0.60, 0.66), 3 * u)

## It has begun to shine. Slow beams, wider as the crowd grows.
func _glory(canvas: Control) -> void:
	for i in rects:
		var grown := clampf(men.out[i].size() / 30.0, 0.0, 1.0)
		var u := _unit(i)
		var at := appliance.mouth(rects[i], u) + Vector2(0, 130 * u)
		var far: float = minf(rects[i].size.x * 0.26, (210 + 120 * grown) * u)
		for k in 12:
			var a: float = k * TAU / 12 + stage.clock * 0.12
			canvas.draw_polygon(PackedVector2Array([at, at + Vector2.from_angle(a - 0.11) * far, at + Vector2.from_angle(a + 0.11) * far]),
				PackedColorArray([Color(1.0, 0.95, 0.7, 0.20 + 0.25 * grown + 0.2 * praise[i]), Color(1.0, 0.95, 0.7, 0.0), Color(1.0, 0.95, 0.7, 0.0)]))

func _people(canvas: Control, in_front: bool) -> void:
	for i in rects:
		men.paint(canvas, stage, rects[i], _unit(i), i, in_front, 40 if rects.size() < 3 else 26)

func _title(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2 - Vector2(0, 110 * u)
	var title: String = stage.song.title.to_upper()
	var px := int(130 * u)
	while px > 30 and text.width(title, px) > 1180 * u:
		px = int(px * 0.92)
	text.say(canvas, title, mid - Vector2(0, 30 * u), px, Color(1, 1, 1, card), Color(INK, card), int(px * 0.16))
	text.say(canvas, stage.song.artist.to_upper(), mid + Vector2(0, 100 * u), int(48 * u), Color(CREAM, 0.9 * card))
