extends "res://core/theme.gd"
## Each window is a full-page advertisement of about 1981 for a stereo, in the color of its mic. Five
## stripes run through all of it: they frame the page, bend into the numbers of the count-in and carry
## the voice to the machine.

const Sparkle := preload("res://themes/hifi/sparkle.gd")
const Copy := preload("res://themes/hifi/copy.gd")
const Kit := preload("res://themes/hifi/kit.gd")
const Ribbon := preload("res://themes/hifi/ribbon.gd")
const MACHINES := {
	deck = preload("res://themes/hifi/deck.gd"),
	turntable = preload("res://themes/hifi/turntable.gd"),
	receiver = preload("res://themes/hifi/receiver.gd"),
	boombox = preload("res://themes/hifi/boombox.gd"),
	tape = preload("res://themes/hifi/tape.gd"),
}
## How each one stands: its tilt, its turn, its size and how far down.
const POSES := {deck = [0.20, -0.42, 1.0, 0.03], turntable = [0.66, -0.30, 0.90, 0.02], receiver = [0.22, -0.44, 1.0, 0.03], boombox = [0.10, -0.46, 0.86, 0.07], tape = [0.04, -0.46, 0.84, 0.03]}
const INK := Color(0.03, 0.025, 0.04)
const CREAM := Color(1.0, 0.97, 0.90)
const PAGE := 8.0         ## Bars until the layout is set again.

var text := Lyrics.new(face("InterTight"))
var logo := Lyrics.new(face("Michroma"))
var back: ShaderMaterial
var world: Node3D
var stripes: CanvasLayer
var over: Control
var light: Control
var cover: Control
var shade: Control
var fades := [_fade(false), _fade(true)]  ## For a page as tall as most, and for a broad one.
var fx := Sparkle.new()
var ads := {}             ## Lane -> its page.
var stock := {}           ## Lane -> machine name -> machine. They outlive a change of windows.
var due: Array[Callable] = []  ## Shaders and machines to make, one every other frame, so that no frame is late.

func _ready() -> void:
	big_face = "InterTight"
	own = 0.0             # The page is already in that color.
	text.gap = 0.10       # A word grows while it is sung, and must not touch the next one.
	back = backdrop("""shader_type canvas_item;
uniform vec4 spot[4]; uniform float joy[4]; uniform float pulse;
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
// A thin line where `off` is zero. `size` is how many points one unit takes.
float rule(float off, float size) { return smoothstep(1.1, .2, abs(off) * size); }
void fragment() {
	vec2 at = UV / own_px;
	vec3 c = vec3(0.);
	for (int k = 0; k < own_count; k++) {
		vec4 r = own_rect[k];
		vec2 f = (at - r.xy) / r.zw;
		if (f.x < 0. || f.y < 0. || f.x > 1. || f.y > 1.) continue;
		vec3 tone = own_tone[k];
		vec2 p = (at - r.xy) / r.w;
		vec2 to = (at - spot[k].xy) / spot[k].z;
		// Seamless paper: deep behind the words, full strength where the machine stands.
		float low = smoothstep(.30, .80, f.y);
		c = mix(pow(tone, vec3(1.35)) * .66, tone * .94, low) * mix(.84, 1., own_heat[k]);
		// Chart paper for a frequency response, only where no words are.
		float line = max(rule(fract(p.y / .045 - .5) - .5, .045 * r.w), .0);
		float ten = pow(10., fract(f.x * 3.));
		line = max(line, rule(ten - round(ten), r.z / (ten * 6.9)));
		c = mix(c, mix(tone, vec3(1.), .6), line * .30 * smoothstep(.57, .70, f.y));
		// The lamp behind the machine.
		float glow = exp(-dot(to, to) * 2.2);
		c = mix(c, mix(tone, vec3(1.), .55), glow * (.28 + .34 * own_heat[k] + .10 * pulse * own_heat[k] + .25 * joy[k]));
		// Its shadow on the paper.
		vec2 s = (to - vec2(.0, spot[k].w)) * vec2(1.0, 7.);
		c *= 1. - .62 * exp(-dot(s, s) * 1.6);
		break;
	}
	COLOR = vec4(c + (h1(UV * 731.) - .5) / 128., 1.);
}""")
	world = flat_world(0, 24)
	stripes = CanvasLayer.new()
	stripes.layer = -5
	add_child(stripes)
	cover = sheet(-4, _cover)
	shade = sheet(2, _shade)
	over = sheet(5, _over)
	light = sheet(6, func(canvas: Control) -> void: fx.paint(canvas, ["glint"]), true)
	words_on_top()

## Five inks for one mic: cream, two neighbors of its color on the way to yellow, a deep one and black.
static func inks(tone: Color) -> PackedVector3Array:
	var goal := 0.15 if absf(tone.h - 0.12) > 0.05 else 0.0
	var way := wrapf(goal - tone.h, -0.5, 0.5)
	way = clampf(way, -0.17, 0.17)
	var list := PackedVector3Array()
	for c: Color in [CREAM, Color.from_hsv(fposmod(tone.h + way, 1.0), 0.70, 1.0), Color.from_hsv(fposmod(tone.h + way * 0.5, 1.0), 0.88, 1.0), tone.darkened(0.45), INK]:
		list.append(Vector3(c.r, c.g, c.b))
	return list

func arranged() -> void:
	for ad in ads.values():
		for it in ad.routes + ad.digits.reduce(func(all, some): return all + some, []):
			it.queue_free()
	ads.clear()
	for i in stock:
		for it in stock[i].values():
			it.visible = false
			it.crop(_page(i))
	due.clear()
	for code in [Kit.studio(), Kit.studio("cone"), Kit.studio("clear"), Kit.LAMP, Kit.PRINT, MACHINES.turntable.GROOVES, MACHINES.tape.REELS, MACHINES.receiver.Bars.CODE]:
		due.append(Kit.shader.bind(code))
	for i in rects:
		ads[i] = _set_page(i)
		_turn_page(i, ads[i])
		due.append(_machine.bind(i, ads[i].next))
	for name_ in MACHINES:
		for i in rects:
			due.append(_machine.bind(i, name_))

## Where everything goes on one page.
func _set_page(i: int) -> Dictionary:
	var rect: Rect2 = rects[i]
	var tones := inks(stage.lanes[i].color)
	var broad := rect.size.aspect() > 2.5
	var spot := func(x: float, y: float) -> Vector2: return rect.position + rect.size * Vector2(x, y)
	var h := rect.size.y
	var ad := {rect = rect, broad = broad, tones = tones, routes = [], digits = [], page = null, name = "", flip = 9.0, set_at = -9.0, bow = 0.0, joy = 0.0,
		past = PackedVector2Array(), slip = 0.0, travel = 0.0, seal = {at = -9.0, text = "", stars = 0}, won = 0, grade = 0, free = 0.0, stand = Vector2.ZERO, wide = 0.0,
		# Where the machine stands beside the words, and where it hangs when there are none.
		stands = [spot.call(0.80, 0.50), spot.call(0.68, 0.46)] if broad else [spot.call(0.735, 0.765), spot.call(0.69, 0.47)],
		wides = [rect.size.x * 0.44, rect.size.x * 0.48] if broad else [rect.size.x * 0.68, rect.size.x * 0.82]}
	ad.past.resize(Ribbon.PAST)
	var ways := [
		[[-0.02, 0.62], [0.445, 0.62], [0.445, 0.92], [1.02, 0.92]],
		[[0.05, 1.04], [0.05, 0.62], [0.465, 0.62], [0.465, 1.04]],
		[[-0.02, 0.62], [0.33, 0.62], [0.50, 0.92], [1.02, 0.92]],
		[[-0.02, 0.62], [0.465, 0.62], [0.465, 0.945], [-0.02, 0.945]]]
	if broad:
		ways = [
			[[-0.01, 0.75], [0.665, 0.75], [0.665, -0.05]],
			[[-0.01, 0.75], [0.60, 0.75], [0.66, 0.92], [1.01, 0.92]],
			[[-0.01, 0.94], [0.665, 0.94], [0.665, -0.05]],
			[[0.03, 1.05], [0.03, 0.75], [0.60, 0.75], [0.60, 1.05]]]
	ad.nooks = [Vector2(0.05, 0.69), Vector2(0.095, 0.69), Vector2(0.05, 0.69), Vector2(0.05, 0.675)]
	if broad:
		ad.nooks = [Vector2(0.03, 0.81), Vector2(0.03, 0.81), Vector2(0.03, 0.70), Vector2(0.055, 0.81)]
	for way in ways:
		var points := PackedVector2Array()
		for p in way:
			points.append(spot.call(p[0], p[1]))
		ad.routes.append(Ribbon.new(points, 0.07 * h, tones, rect, 0.8, 0.3))
	var tall := h * (0.25 if broad else 0.32)
	var box := Rect2(rect.position + rect.size * Vector2(0.10 if broad else 0.14, 0.715 if broad else 0.625), Vector2(tall * 0.72, tall))
	var left := (rect.position.x - 0.02 * h - box.position.x) / box.size.x
	var right := 3.2
	var low := (rect.end.y + 0.05 * h - box.position.y) / box.size.y
	var figures := [[],
		[[[0.12, 0.25], [0.62, -0.02], [0.62, low]]],
		[[[left, 0], [1, 0], [1, 0.5], [0, 0.5], [0, 1], [right, 1]]],
		[[[left, 0], [1, 0], [1, 0.5], [0.25, 0.5]], [[0.25, 0.5], [1, 0.5], [1, 1], [left, 1]]],
		[[[0, 0], [0, 0.62], [right * 0.55, 0.62]], [[0.86, 0.1], [0.86, low]]]]
	for figure in figures:
		var set_ := []
		for way in figure:
			var points := PackedVector2Array()
			for p in way:
				points.append(box.position + box.size * Vector2(p[0], p[1]))
			set_.append(Ribbon.new(points, tall * 0.23, tones, rect, 0.24, 0.12, true))
		ad.digits.append(set_)
	for it in ad.routes + ad.digits.reduce(func(all, some): return all + some, []):
		stripes.add_child(it)
	return ad

func new_song() -> void:
	for ad in ads.values():
		ad.won = 0
		ad.grade = 0

func _machine(i: int, name_: String) -> Node3D:
	var mine: Dictionary = stock.get_or_add(i, {})
	if mine.has(name_) and mine[name_].tone != stage.lanes[i].color:
		mine[name_].queue_free()
		mine.erase(name_)
	if not mine.has(name_):
		var it: Node3D = MACHINES[name_].new()
		world.add_child(it)
		it.dress(stage.lanes[i].color, inks(stage.lanes[i].color))
		it.visible = false
		it.crop(_page(i))
		mine[name_] = it
	return mine[name_]

func _page(i: int) -> Vector4:
	var rect: Rect2 = rects.get(i, Rect2())
	return Vector4(rect.position.x, rect.position.y, rect.end.x, rect.end.y) / Vector4(stage.size.x, stage.size.y, stage.size.x, stage.size.y)

func tick(delta: float) -> void:
	fx.step(delta)
	if due and Engine.get_process_frames() % 2 == 0:
		due.pop_front().call()
	var spots := []
	var joys := PackedFloat32Array([0, 0, 0, 0])
	for i in ads:
		var ad: Dictionary = ads[i]
		joys[spots.size()] = ad.joy
		_turn_page(i, ad)
		_pose(i, ad, delta)
		_run_stripes(i, ad, delta)
		spots.append(Vector4(ad.stand.x, ad.stand.y, ad.wide * 0.62, 0.50))
	while spots.size() < 4:
		spots.append(Vector4(0, 0, 1, 0))
	back.set_shader_parameter("spot", spots)
	back.set_shader_parameter("joy", joys)
	back.set_shader_parameter("pulse", stage.pulse)
	cover.queue_redraw()
	shade.queue_redraw()
	over.queue_redraw()
	light.queue_redraw()

## The layout is set again every eight bars, one window after the other, a beat apart.
func _turn_page(i: int, ad: Dictionary) -> void:
	var page := floori((stage.bar - i * 0.25) / PAGE)
	if ad.page == page:
		return
	var first: bool = ad.page == null
	ad.page = page
	var names := MACHINES.keys()
	ad.next = names[posmod(page + i + absi(stage.song.id.hash()) % 5, names.size())]
	ad.head = Copy.pick(Copy.HEADS[ad.next], page + i)
	ad.set_at = stage.clock
	ad.flip = 0.5 if first else 0.0

func _pose(i: int, ad: Dictionary, delta: float) -> void:
	var lane = stage.lanes[i]
	_find_room(i, ad, delta)
	if not stock.get(i, {}).has(ad.next):
		return
	ad.flip += delta / 0.7
	if ad.flip >= 0.5 and ad.name != ad.next:
		if ad.name:
			_machine(i, ad.name).visible = false
		ad.name = ad.next
	ad.bow = maxf(0.0, ad.bow - delta / 1.1)
	ad.joy *= exp(-delta * 2.0)
	var it := _machine(i, ad.name)
	it.visible = true
	it.feel(stage, lane, delta)
	var pose: Array = POSES[ad.name]
	# A short draw back, a whip and a soft stop. The next machine comes round from the other side.
	var whip := 0.0
	if ad.flip < 1.0:
		var t: float = ad.flip
		whip = PI / 2 * (pow(t * 2, 3) - 0.35 * sin(PI * t * 2) if t < 0.5 else -pow(2 - t * 2, 3) + 0.16 * sin(TAU * (t * 2 - 1)))
	if ad.bow > 0:
		whip += 0.55 * sin(TAU * 1.5 * (1.0 - ad.bow)) * ad.bow * ad.bow
	var rest: float = 1.0 - lane.heat
	it.position = at(ad.stand + Vector2(0, ad.rect.size.y * (pose[3] - 0.02 * it.apart + 0.010 * (stage.pulse * lane.heat - sin(stage.clock * 0.9 + i)))), 0)
	it.position.y += 0.5 * ad.wide / stage.size.y * absf(sin(TAU * ad.bow)) * ad.bow
	it.scale = Vector3.ONE * ad.wide / stage.size.y * 10.8 / 4.9 * pose[2] * (1.0 + 0.035 * it.kick + 0.03 * lane.heat - 0.24 * it.apart)
	it.rotation = Vector3(pose[0] * (1.0 - 0.25 * it.apart) + 0.03 * stage.thump * lane.heat, pose[1] * (0.75 + 0.4 * rest + 0.8 * it.apart) + 0.10 * sin(stage.bar * TAU / 8 + i) + whip, 0)

## A machine has the page to itself while there is nothing to read, and makes room a bar before there is.
func _find_room(i: int, ad: Dictionary, delta: float) -> void:
	var lane = stage.lanes[i]
	var free: bool = lane.shown.is_empty() and not lane.lines.any(func(line): return line.until > stage.bar and line.at < stage.bar + 1.0)
	ad.free = move_toward(ad.free, 1.0 if free and not _titled(ad) else 0.0, delta / 0.9)
	var t: float = smoothstep(0.0, 1.0, ad.free)
	ad.stand = ad.stands[0].lerp(ad.stands[1], t)
	ad.wide = lerpf(ad.wides[0], ad.wides[1], t)

## Whether the title is printed on this page.
func _titled(ad: Dictionary) -> bool:
	return title_card() > 0 and ad.rect.position.y <= stage.size.y * 0.1

func _run_stripes(i: int, ad: Dictionary, delta: float) -> void:
	var lane = stage.lanes[i]
	var count: int = lane.count if stage.rate > 0 else 0
	# The page clears just before the first number.
	var counting: bool = count > 0 or (lane.line and lane.line.entry and lane.line.beats and stage.rate > 0 and lane.to_go > 0 and stage.bar > lane.line.beats[0] - 0.08)
	var step: float = ad.rect.size.y * 0.045
	ad.slip += delta * 60.0
	ad.travel += delta * 60.0 * step
	while ad.slip >= 1.0:
		ad.slip -= 1.0
		ad.past.remove_at(Ribbon.PAST - 1)
		ad.past.insert(0, Vector2(lane.voice.get("voice", 0.0) * lane.heat, 0.6 * ad.joy * stage.pulse + 0.8 * lane.cheer * lane.cheer + 0.30 * stage.pulse * lane.heat))
	for n in 4:
		ad.routes[n].run(not counting and n == posmod(ad.page + i, 4))
	for n in range(1, 5):
		for it in ad.digits[n]:
			it.run(count == n)
	for it in ad.routes + ad.digits.reduce(func(all, some): return all + some, []):
		it.step(delta)
		if it.visible:
			it.carry(ad.past, ad.slip, step, ad.travel, 0.82 + 0.18 * lane.heat if count == 0 else 1.0)

func landed(lane: Lane, mark: Dictionary) -> void:
	var ad: Dictionary = ads.get(lane.index, {})
	if ad.is_empty():
		return
	var h: float = ad.rect.size.y
	match mark.kind:
		0:
			_kick(lane.index, 0.35 + 0.2 * mark.grade)
			ad.won += 10 * mark.grade
			_glint(word_spot(lane.index, mark.id) - Vector2(0, h * 0.045), CREAM, h * (0.05 + 0.02 * mark.grade))
		1:
			ad.won += 20
			_glint(ad.stand + Vector2(ad.wide * fx.rng.randf_range(-0.4, 0.4), -h * 0.12), Color.WHITE, h * 0.22)
		2:
			ad.won += 50
			ad.joy = maxf(ad.joy, 0.6)
			ad.seal = {at = stage.clock, text = "LONG\nPLAY!" if stage.callouts else "+50", stars = 0}
		3:
			ad.won += 100 * mark.grade
			ad.joy = 1.0
			ad.bow = 1.0
			_kick(lane.index, 1.0)
			ad.seal = {at = stage.clock, text = Copy.pick(Copy.PRAISE[mark.grade], ad.won / 100) if stage.callouts else "", stars = mark.grade}
	ad.grade = maxi(ad.grade, mini(Copy.GRADES.size() - 1, lane.streak / 12))

func _kick(i: int, much: float) -> void:
	if ads[i].name:
		var it := _machine(i, ads[i].name)
		it.kick = minf(1.0, it.kick + much)

func _glint(spot: Vector2, color: Color, size: float) -> void:
	if title_card() <= 0:
		fx.add("glint", spot, color, size, 0.4)

func target(i: int) -> Vector2:
	return ads[i].stand

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if ads[i].broad:
		return Rect2(rect.position + rect.size * Vector2(0.025, 0.05), rect.size * Vector2(0.61, 0.62))
	return Rect2(rect.position + rect.size * Vector2(0.04, 0.05), rect.size * Vector2(0.92, 0.51))

## The mic's own color, light enough for its dark page: coral, gold, lime and sky. No other singer's.
static func _sung(tone: Color) -> Color:
	var cool := tone.h > 0.25 and tone.h < 0.7
	return Color.from_hsv(tone.h - (0.07 if cool else 0.0), 0.80 if tone.get_luminance() > 0.65 else 0.47, 1.0)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var sung := _sung(lane.color)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var lit: Color = sung if pair.is_empty() else pair[1]
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.35), lit = lit, rim = lane.color.darkened(0.96), edge = 0.21, pop = 0.035, lift = 0.07}
	text.read(canvas, lane, stage, _box(i), int(minf(rect.size.y * 0.15, rect.size.x * 0.064)), look, alpha)

func _over(canvas: Control) -> void:
	for i in ads:
		_print(canvas, i, ads[i])

## The song's title, printed across the top of the page where the words will be. The machines stand in
## front of it, as they do on the cover of a magazine.
func _cover(canvas: CanvasItem) -> void:
	var card := title_card()
	if card <= 0:
		return
	var size: Vector2 = stage.size
	var top: Rect2 = rects.values().reduce(func(a, b): return b if b.position.y < a.position.y else a)
	var room := Vector2(size.x * (0.64 if ads[rects.find_key(top)].broad else 1.0), top.size.y)
	var u := room.y / 540
	var mid := top.position.y + room.y * 0.285
	var half := 88 * u
	canvas.draw_rect(Rect2(0, mid - half, size.x, half * 2), Color(INK, card))
	for n in 5:
		var run := 1.0 - pow(1.0 - clampf((stage.clock - stage.song_at) * 1.4 - n * 0.09, 0, 1), 3)
		var ink: Color = CREAM if n == 4 else stage.lanes[n].color
		canvas.draw_rect(Rect2(0, mid - half - (n + 1) * 9 * u, size.x * run, 7.5 * u), Color(ink, card))
		canvas.draw_rect(Rect2(size.x * (1 - run), mid + half + (n * 9 + 1.5) * u, size.x * run, 7.5 * u), Color(ink, card))
	var px := int(112 * u)
	while px > 30 and text.width(stage.song.title, px) > room.x * 0.88:
		px = int(px * 0.94)
	text.say(canvas, stage.song.title, Vector2(room.x / 2, mid - 25 * u), px, Color(CREAM, card))
	logo.say(canvas, stage.song.artist.to_upper(), Vector2(room.x / 2, mid + 63 * u), int(25 * u), Color(CREAM, 0.9 * card))

## A page's own dark, laid softly over whatever reaches up behind the words.
func _shade(canvas: CanvasItem) -> void:
	for i in ads:
		var ad: Dictionary = ads[i]
		var tone: Color = stage.lanes[i].color
		var deep := Color(pow(tone.r, 1.35), pow(tone.g, 1.35), pow(tone.b, 1.35)) * 0.38
		var ink := Color(deep, 0.78 * (1.0 - ad.free) * reading(i))
		if ink.a > 0.01:
			var size: Vector2 = ad.rect.size * (Vector2(0.80, 0.76) if ad.broad else Vector2(1.0, 0.64))
			canvas.draw_texture_rect(fades[int(ad.broad)], Rect2(ad.rect.position, size), false, ink)

## Solid at the top left, soft towards the bottom and, for a broad page, towards the right.
static func _fade(broad: bool) -> ImageTexture:
	var it := Image.create_empty(32, 32, false, Image.FORMAT_RGBA8)
	for y in 32:
		for x in 32:
			it.set_pixel(x, y, Color(1, 1, 1, smoothstep(1.0, 0.68, y / 31.0) * (smoothstep(1.0, 0.68, x / 31.0) if broad else 1.0)))
	return ImageTexture.create_from_image(it)

## Five stripes that turn two corners on their way from one page to another.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var wide: float = stage.size.y * 0.035
	if after > 0:
		for n in 3:
			canvas.draw_arc(b, stage.size.y * (0.05 + 0.10 * after + 0.018 * n), 0, TAU, 48, Color(to if n != 1 else CREAM, 1.0 - after), wide * 0.3 * (1 - after), true)
		return
	# Down the middle of the screen, where no words are.
	var mid: float = stage.size.x / 2
	var straight: bool = absf(a.y - b.y) < wide or minf(a.x, b.x) > stage.size.x * 0.8
	var path := Ribbon.bend(PackedVector2Array([a, b] if straight else [a, Vector2(mid, a.y), Vector2(mid, b.y), b]), wide)
	var total := 0.0
	for k in path.size() - 1:
		total += path[k].distance_to(path[k + 1])
	var go := t * t * (3 - 2 * t) * 1.4
	for n in 5:
		var row := PackedVector2Array()
		var done := 0.0
		for k in path.size() - 1:
			var way := path[k + 1] - path[k]
			var long := maxf(way.length(), 0.01)
			var lo := clampf(((go - 0.4 - n * 0.02) * total - done) / long, 0, 1)
			var hi := clampf(((go - n * 0.02) * total - done) / long, 0, 1)
			if hi > lo:
				var side := way.orthogonal() / long * (n - 2) * wide * 0.24
				row.append(path[k] + way * lo + side)
				row.append(path[k] + way * hi + side)
			done += long
		if row.size() > 1:
			canvas.draw_polyline(row, CREAM if n == 0 else from.lerp(to, t).darkened(0.12 * (n - 1)), wide * 0.2, true)

## The small type of one page.
func _print(canvas: Control, i: int, ad: Dictionary) -> void:
	var lane = stage.lanes[i]
	var h: float = ad.rect.size.y
	var ink := CREAM if lane.color.get_luminance() < 0.55 else INK
	if lane.count > 0 and stage.rate > 0:
		ad.seal.at = minf(ad.seal.at, stage.clock - 1.25)  # Praise gives way to the count.
	if ad.name and lane.shown.is_empty() and not stage.takeover.covers(i):
		_name_parts(canvas, ad, _machine(i, ad.name), ink)
	_seal(canvas, ad, h)
	if lane.count > 0 and stage.rate > 0:
		return
	var words: String = ad.head
	var px := int(h * (0.070 if ad.broad else 0.054))
	var since: float = lane.since_entry(stage.bar, stage.rate)
	var age: float = stage.clock - ad.set_at
	if since >= 0 and since < 1.2:
		words = "Out\nnow."
		age = since * 2
	elif lane.state == Lane.READY and lane.line.entry and stage.rate > 0:
		words = "Coming\nsoon."
		age = (Lane.NOTICE - lane.to_go) / stage.tempo
	var spot: Vector2 = ad.rect.position + ad.rect.size * ad.nooks[posmod(ad.page + i, 4)]
	_set_type(canvas, words, spot, px, ink, age, ad.broad)
	# The model number goes up with every word that lands.
	var small := int(h * 0.030)
	spot.y += px * (1.0 if ad.broad else 2.0) + small * 1.7 if words else small
	_line(canvas, logo, "AQ-%d%s" % [1000 + ad.won, Copy.GRADES[ad.grade]], spot, small, ink)
	if small > 13:
		_line(canvas, logo, Copy.SPECS[ad.next], spot + Vector2(0, small * 1.35), int(small * 0.62), Color(ink, 0.85 * ink.a))

## Names for the parts of a machine that has come apart, on thin lines like those of a service manual.
func _name_parts(canvas: CanvasItem, ad: Dictionary, it: Node3D, ink: Color) -> void:
	var show_ := clampf(it.apart * 4 - 3, 0, 1) if ad.flip > 1 and stage.clock - ad.seal.at > 1.5 else 0.0
	if show_ <= 0:
		return
	var h: float = ad.rect.size.y
	var px := maxi(9, int(h * 0.036))
	var eye: Camera3D = world.get_meta("eye")
	for n in it.tags.size():
		var tag: Array = it.tags[n]
		var from := eye.unproject_position(it.to_global(tag[1] + tag[2] * it.apart))
		var up := -1.0 if tag[1].y > 0 else 1.0
		var side := signf(from.x - ad.stand.x)
		var wide := text.width(tag[0], px)
		var room: float = ad.rect.end.x - from.x if side > 0 else from.x - ad.rect.position.x
		if room < wide + h * 0.1:
			side = -side
		var to := from + Vector2(side * 0.05, up * 0.07) * h * show_
		var end := to + Vector2(side * 0.03 * h, 0)
		if not ad.rect.grow(-px).has_point(end) or _titled(ad) and end.y < ad.rect.position.y + h * 0.58:
			continue
		var tint := Color(CREAM if end.y < ad.rect.position.y + h * 0.5 else ink, show_)
		canvas.draw_polyline(PackedVector2Array([from, to, end]), tint, maxf(1.0, h * 0.003), true)
		canvas.draw_circle(from, h * 0.007, tint)
		_line(canvas, text, tag[0], end + Vector2(px * 0.3 if side > 0 else -wide - px * 0.3, px * 0.36), px, tint)

func _line(canvas: CanvasItem, type: Lyrics, words: String, spot: Vector2, px: int, ink: Color) -> void:
	canvas.draw_string(type.font, spot, words, HORIZONTAL_ALIGNMENT_LEFT, -1, px, ink)

## A headline that snaps into place, one row after the other. Everything is a registered trademark.
func _set_type(canvas: CanvasItem, words: String, spot: Vector2, px: int, ink: Color, age: float, flat: bool) -> void:
	var rows := [words.replace("\n", " ")] if flat else Array(words.split("\n", false))
	for n in rows.size():
		var t := clampf((age - 0.10 * n) / 0.28, 0, 1)
		var slide := pow(1.0 - t, 3) * px * 3.0
		var base := spot + Vector2(-slide, px * (0.75 + n * 0.98))
		_line(canvas, text, rows[n], base, px, Color(ink, t * ink.a))
		if n == rows.size() - 1:
			_line(canvas, text, "®", base + Vector2(text.width(rows[n], px) + px * 0.06, -px * 0.38), int(px * 0.42), Color(ink, t * ink.a))

## A round sticker slapped on the page, as on every wrapper that had news.
func _seal(canvas: CanvasItem, ad: Dictionary, h: float) -> void:
	var age: float = stage.clock - ad.seal.at
	if age > 1.5:
		return
	var inn := clampf(age / 0.13, 0, 1)
	var out := clampf((age - 1.25) / 0.25, 0, 1)
	var size := h * 0.15
	var grow := (lerpf(2.2, 1.0, 1.0 - pow(1.0 - inn, 3)) + 0.10 * sin(minf(1.0, age / 0.45) * PI)) * (1.0 - out * out)
	var spot: Vector2 = ad.stand + (Vector2(ad.wide * 0.26, h * 0.27) if ad.broad else Vector2(-ad.wide * 0.40, -h * 0.02))
	canvas.draw_set_transform(spot, -0.21, Vector2.ONE * grow)
	canvas.draw_colored_polygon(Sparkle.star(22, size * 1.12, size * 1.0, 0), Color(INK, inn))
	canvas.draw_colored_polygon(Sparkle.star(22, size * 1.05, size * 0.94, 0), Color(1.0, 0.90, 0.12, inn))
	canvas.draw_set_transform(Vector2.ZERO)
	var red := Color(0.86, 0.05, 0.08, inn)
	if not ad.seal.text:
		_stars(canvas, spot, size, ad.seal.stars, grow, red)
		return
	var rows: PackedStringArray = ad.seal.text.split("\n")
	var px := int(size * 0.60)
	while px > 8 and maxf(text.width(rows[0], px), text.width(rows[-1], px)) > size * 1.72:
		px -= 1
	for n in rows.size():
		var down := Vector2(0, (n - (rows.size() - 1) / 2.0) * px * 0.92 * grow).rotated(-0.21)
		text.say(canvas, rows[n], spot + down, px, red, Color.TRANSPARENT, 0, Vector2.ONE * grow, -0.21)

## One to three stars in a row between two bars.
func _stars(canvas: CanvasItem, spot: Vector2, size: float, many: int, grow: float, ink: Color) -> void:
	canvas.draw_set_transform(spot, -0.21, Vector2.ONE * grow)
	for side in [-1, 1]:
		canvas.draw_line(Vector2(-0.52, 0.46 * side) * size, Vector2(0.52, 0.46 * side) * size, ink, size * 0.09)
	var r: float = size * [0, 0.40, 0.33, 0.27][many]
	for n in many:
		canvas.draw_set_transform(spot + Vector2((n - (many - 1) / 2.0) * r * 2.05 * grow, 0).rotated(-0.21), -0.21, Vector2.ONE * grow)
		canvas.draw_colored_polygon(Sparkle.star(5, r, r * 0.42, -PI / 2), ink)
	canvas.draw_set_transform(Vector2.ZERO)
