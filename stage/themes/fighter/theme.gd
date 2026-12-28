extends "res://core/theme.gd"

const Fx := preload("res://core/fx.gd")
const Brawler := preload("res://themes/fighter/brawler.gd")
const INK := Color(0.03, 0.01, 0.06)
const YELLOW := Color(1.0, 0.86, 0.1)
const PRAISE := {3: "PERFECT!!", 2: "EXCELLENT!", 1: "NICE!"}

var text := Lyrics.new(face("BarlowCondensed"))
var loud := Lyrics.new(face("Anton"))
var back: ShaderMaterial
var world: Node3D
var ink: Control
var light: Control
var fx := Fx.new()
var brawlers := {}
var slam := [0.0, 0.0, 0.0, 0.0]     ## A flash behind each singer.
var combo_at := [0.0, 0.0, 0.0, 0.0]
var counted := [0, 0, 0, 0]

func _ready() -> void:
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float t; uniform float bar; uniform float pulse; uniform float bass;
uniform vec4 rect[4]; uniform vec4 tint[4]; uniform vec4 now[4]; uniform int cast_[4]; uniform int count;
float h1(float p) { return fract(sin(p * 127.1) * 43758.5); }
float box(vec2 p, vec2 b) { vec2 d = abs(p) - b; return max(d.x, d.y); }
void fragment() {
	vec2 p = UV * px;
	float u = px.y / 1080.;
	vec3 c = vec3(.03, .01, .06);
	// The seams between singers lean, like the split screen before a round.
	float lean = (p.y - px.y * .5) * -.14;
	vec2 q = vec2(p.x + (count > 1 ? lean : 0.), p.y);
	for (int k = 0; k < count; k++) {
		vec4 r = rect[k];
		vec2 lo = r.xy; vec2 hi = r.xy + r.zw;
		if (lo.x < 1.) lo.x = -400. * u - px.x; if (hi.x > px.x - 1.) hi.x = px.x * 2.;
		vec2 inside = max(lo - q, q - hi);
		if (max(inside.x, inside.y) > 0.) continue;
		float heat = now[k].x, slam = now[k].y, cheer = now[k].z, side = now[k].w;
		vec3 col = tint[k].rgb;
		vec2 f = (p - r.xy) / r.zw;
		vec2 m = (p - (r.xy + r.zw * vec2(.5 + .24 * side, .66))) / r.w;
		// A hot sky, the city, and the street.
		vec3 deep = mix(vec3(.10, .03, .22), col * .28, .45);
		vec3 hot = mix(col, vec3(1., .42, .05), .28);
		vec3 bg = mix(deep, hot, smoothstep(.05, .82, f.y) * (.35 + .65 * heat));
		float ang = atan(m.y, m.x);
		float rays = step(.5, fract(ang / 6.2831 * 14. + bar * .5 * side));
		bg += col * rays * .11 * heat * smoothstep(.1, .8, length(m));
		// Dots, big near the action.
		vec2 g = mat2(vec2(.8, .6), vec2(-.6, .8)) * p / (13. * u);
		float dotr = clamp(.62 - .5 * length(m) + .25 * slam + .1 * pulse, 0., .62);
		bg = mix(bg, mix(hot, vec3(1., .85, .3), .5), (1. - smoothstep(dotr - .12, dotr, length(fract(g) - .5))) * (.12 + .35 * heat));
		float street = .86;
		for (int n = 0; n < 2; n++) {
			float s = (n == 0 ? 46. : 74.) * u;
			float x = (p.x + t * (n == 0 ? 6. : 14.) * u * side) / s;
			float id = floor(x) + float(k) * 31. + float(n) * 77.;
			float top = street - (n == 0 ? .16 : .06) - .2 * h1(id) * (n == 0 ? 1. : .6);
			if (f.y > top && f.y < street) {
				vec3 wall = mix(deep * .55, col * .3, n == 0 ? .5 : .08);
				vec2 w = vec2(fract(x) * 5., f.y * r.w / (13. * u));
				float lamp = step(.62, h1(floor(w.x) + floor(w.y) * 9. + id * 3.)) * step(.25, fract(w.x)) * step(.35, fract(w.y));
				bg = wall + lamp * vec3(1., .8, .35) * (n == 0 ? .16 : .42) * (.4 + .6 * h1(id + floor(w.y)) + .3 * bass);
			}
		}
		if (f.y > street) {
			float deepn = (f.y - street) / (1. - street);
			bg = mix(vec3(.10, .07, .16), col * .4, .4 + .3 * heat) * (1. - .5 * deepn);
			float tile = (f.x - .5) / (.25 + deepn) * 9.;
			bg += col * .3 * smoothstep(.06, 0., abs(fract(tile) - .5) - .01) * heat;
			bg += vec3(1.) * smoothstep(.05, 0., deepn) * .35;
		}
		// Impact: the whole panel jumps to light for a moment, with lines rushing in.
		float rush = step(.72, h1(floor(ang * 26.) + floor(t * 24.) * 7.)) * smoothstep(.45, 1.1, length(m));
		bg = mix(bg, vec3(1., .97, .86), clamp(slam * .55 + rush * (slam + .4 * cheer * heat), 0., .8));
		bg *= .34 + .66 * heat;
		c = bg;
	}
	c *= .96 + .04 * sin(p.y * 3.14159 / (1.5 * u));
	COLOR = vec4(c, 1.);
}""")
	world = flat_world()
	ink = sheet(5, _ink)
	light = sheet(6, _light, true)
	words_on_top()
	for px in [40, 60, 80]:
		text.warm(px, int(px * 0.16))

func plan(cast: Array[int], size: Vector2) -> Dictionary:
	return columns(cast, size) if cast.size() == 2 else super(cast, size)

func facing(i: int) -> float:
	return 1.0 if rects[i].get_center().x <= stage.size.x * 0.5 + 1 else -1.0

func arranged() -> void:
	for it in brawlers.values():
		it.queue_free()
	brawlers.clear()
	for i in rects:
		var it := Brawler.new(stage.lanes[i].color, facing(i))
		world.add_child(it)
		brawlers[i] = it

func tick(delta: float) -> void:
	fx.step(delta)
	var boxes := []
	var tints := []
	var nows := []
	for i in rects:
		var lane = stage.lanes[i]
		var rect: Rect2 = rects[i]
		slam[i] *= exp(-delta * 9)
		if lane.count != counted[i]:
			if lane.count > 0 or (lane.state == Lane.SING and counted[i] == 1):
				slam[i] = 0.35 if lane.count > 0 else 1.0
				if lane.count == 0:
					fx.add("ring", floor_spot(i, 0.5, 0.62), Color.WHITE, rect.size.y * 0.7, 0.4)
			counted[i] = lane.count
		boxes.append(Vector4(rect.position.x, rect.position.y, rect.size.x, rect.size.y))
		tints.append(Vector4(lane.color.r, lane.color.g, lane.color.b, 1))
		nows.append(Vector4(lane.heat, slam[i], lane.cheer, -facing(i)))
		var it: Brawler = brawlers[i]
		var tall = rect.size.y / stage.size.y * 10.8
		var fit := minf(tall * 0.43 / 2.5, rect.size.x / stage.size.y * 10.8 * 0.4 / 2.6)
		var shake = Vector2(sin(stage.clock * 91), cos(stage.clock * 77)) * slam[i] * 5 * stage.size.y / 1080
		it.position = at(floor_spot(i, 0.17, 0.93) + shake)
		it.scale = Vector3.ONE * fit
		it.pose(stage, lane, delta)
	while boxes.size() < 4:
		boxes.append(Vector4.ZERO)
		tints.append(Vector4.ZERO)
		nows.append(Vector4.ZERO)
	for pair in [["px", stage.size], ["t", stage.clock], ["bar", stage.bar], ["pulse", stage.pulse], ["bass", stage.music[0]],
			["rect", boxes], ["tint", tints], ["now", nows], ["count", rects.size()]]:
		back.set_shader_parameter(pair[0], pair[1])
	ink.queue_redraw()
	light.queue_redraw()

## A place in a singer's panel, counted from the side their fighter stands on.
func floor_spot(i: int, x: float, y: float) -> Vector2:
	var rect: Rect2 = rects[i]
	return rect.position + Vector2(rect.size.x * (x if facing(i) > 0 else 1.0 - x), rect.size.y * y)

func bag_spot(i: int) -> Vector2:
	var it: Brawler = brawlers[i]
	var p := it.position + it.spot() * it.scale.x
	return Vector2(p.x * 100, -p.y * 100) * stage.size.y / 1080 + stage.size / 2

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not brawlers.has(i):
		return
	var it: Brawler = brawlers[i]
	var spot := bag_spot(i)
	var unit: float = rects[i].size.y / 540
	match mark.kind:
		0:
			it.punch("hook" if mark.grade == 3 and mark.streak % 3 == 0 else "jab", 0.4 + 0.2 * mark.grade)
			combo_at[i] = stage.clock
			fx.add("star", spot, [Color(1, 0.6, 0.2), Color(1, 0.75, 0.2), YELLOW][mark.grade - 1], (46 + 22 * mark.grade) * unit, 0.24)
			fx.add("spark", spot, YELLOW, (90 + 30 * mark.grade) * unit, 0.42, {n = 5 + 3 * mark.grade, aim = 0.0 if facing(i) > 0 else PI, wide = 1.1})
			slam[i] = maxf(slam[i], 0.1 * mark.grade)
		1:
			it.punch("upper", 0.9)
			fx.add("ring", spot, lane.color.lightened(0.4), 120 * unit, 0.3)
			fx.add("slash", spot, Color.WHITE, 170 * unit, 0.22, {angle = -1.1 * facing(i)})
		2:
			it.punch("kick", 1.0)
			fx.add("slash", spot, YELLOW, 220 * unit, 0.3, {angle = 0.35 * facing(i)})
		3:
			it.punch("super", 1.3)
			slam[i] = 0.4 + 0.2 * mark.grade
			fx.add("star", spot, Color.WHITE, 210 * unit, 0.4, {points = 14})
			fx.add("text", floor_spot(i, 0.6, 0.78), YELLOW, 84 * unit, 1.0, {lane = i, text = PRAISE[mark.grade], look = _shout})

func target(i: int) -> Vector2:
	return floor_spot(i, 0.5, 0.3)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.07, 0.155), rect.size * Vector2(0.86, 0.45))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func _shout(canvas: CanvasItem, word: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	var lean := -0.2
	loud.say(canvas, word, spot + Vector2(px, px) * 0.07, px, Color(0.85, 0.1, 0.12, alpha), Color(INK, alpha), int(px * 0.26), Vector2.ONE * scale, -0.05, lean)
	loud.say(canvas, word, spot, px, Color(color, alpha), Color(INK, alpha), int(px * 0.12), Vector2.ONE * scale, -0.05, lean)

func _light(canvas: Control) -> void:
	fx.paint(canvas, ["star", "ring", "spark", "slash"])

func _ink(canvas: Control) -> void:
	var card := title_card()
	for i in rects:
		_panel(canvas, i, 1.0 - card)
	fx.paint(canvas, ["text"])
	if card > 0:
		_title(canvas, card)

func _panel(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var unit := minf(rect.size.y / 540, rect.size.x / 960 * 1.25)
	var face_ := facing(i)
	# The name and the gauge: it only ever fills.
	var plate := floor_spot(i, 0.03, 0.055)
	var long := rect.size.x * 0.4
	var high := 20 * unit
	var slant := high * 0.7
	var full: float = clampf(lane.voice.get("power", 0.0), 0, 1)
	var bar_ := func(from: float, to: float, y: float, h: float, color: Color) -> void:
		var x := plate.x + face_ * from
		var x2 := plate.x + face_ * to
		canvas.draw_colored_polygon(PackedVector2Array([Vector2(x - slant * 0.5, plate.y + y), Vector2(x2 - slant * 0.5, plate.y + y),
			Vector2(x2 + slant * 0.5 - slant, plate.y + y + h), Vector2(x + slant * 0.5 - slant, plate.y + y + h)]), color)
	var px := int(38 * unit)
	bar_.call(-6 * unit, long + 6 * unit, -5 * unit, high + 10 * unit, INK)
	bar_.call(-2 * unit, long + 2 * unit, -2 * unit, high + 4 * unit, Color.WHITE)
	bar_.call(0, long, 0, high, Color(0.16, 0.08, 0.2))
	if full > 0.01:
		var glow: Color = lane.color.lerp(Color.WHITE, 0.25 * full)
		if full > 0.97:
			glow = glow.lerp(Color.WHITE, 0.5 * stage.pulse)
		bar_.call(0, long * full, 0, high, glow)
		bar_.call(0, long * full, 0, high * 0.35, glow.lightened(0.45))
	if full > 0.97 and stage.callouts:
		loud.say(canvas, "MAX", plate + Vector2(face_ * (long - 34 * unit), high * 0.5), int(high * 1.5), Color.WHITE.lerp(YELLOW, stage.pulse), INK, int(8 * unit), Vector2.ONE * (1 + 0.15 * stage.pulse), 0, -0.18)
	if lane.streak >= 4:
		var age: float = stage.clock - combo_at[i]
		var show := clampf(3.0 - age, 0, 1) * alpha
		if show > 0:
			var punch := 1.0 + 0.55 * exp(-age * 13)
			var spot := floor_spot(i, 0.88, 0.74)
			loud.say(canvas, str(lane.streak), spot, int(92 * unit), Color(YELLOW.lerp(Color.WHITE, exp(-age * 9)), show), Color(INK, show), int(16 * unit), Vector2.ONE * punch, 0, -0.18)
			if stage.callouts:
				loud.say(canvas, "HITS", spot + Vector2(0, 62 * unit), int(34 * unit), Color(1, 1, 1, show), Color(INK, show), int(9 * unit), Vector2.ONE, 0, -0.18)
	if not lane.line or lane.to_go > 8:
		return
	if lane.line.entry and lane.to_go > 0 and stage.rate > 0:
		var spot := floor_spot(i, 0.64, 0.79)
		if lane.count > 0:
			var into: float = lane.into
			var size := 1.0 + 1.3 * exp(-into * 11)
			loud.say(canvas, str(lane.count), spot + Vector2(9, 9) * unit, int(150 * unit), lane.color, INK, int(30 * unit), Vector2.ONE * size, -0.06, -0.2)
			loud.say(canvas, str(lane.count), spot, int(150 * unit), Color.WHITE, INK, int(14 * unit), Vector2.ONE * size, -0.06, -0.2)
		elif lane.state == Lane.READY and stage.callouts and not praising(i):
			var beat_ = 1.0 + 0.1 * stage.pulse
			loud.say(canvas, "READY?", spot, int(96 * unit), Color.WHITE.lerp(lane.color, 0.6 * stage.pulse), INK, int(22 * unit), Vector2.ONE * beat_, -0.06, -0.2)
	var since: float = lane.since_entry(stage.bar, stage.rate)
	if since >= 0 and since < 0.7 and stage.callouts:
		_shout(canvas, "SING!", floor_spot(i, 0.64, 0.79), int(140 * unit), 1.0 + 1.6 * exp(-since * 18), clampf((0.7 - since) * 5, 0, 1), YELLOW)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var unit := minf(rect.size.y / 540, rect.size.x / 960 * 1.25)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.WHITE, lit = lane.color.lerp(Color.WHITE, 0.2) if pair.is_empty() else pair[1], rim = INK, shade = lane.color.darkened(0.25), edge = 0.17,
			drop = Vector2(0.05, 0.08), pop = 0.13, lift = 0.17, tilt = 0.05}
	text.read(canvas, lane, stage, _box(i), int(80 * unit), look, alpha, true)

func _title(canvas: Control, alpha: float) -> void:
	var u: float = stage.size.y / 1080
	var mid: Vector2 = stage.size / 2
	canvas.draw_colored_polygon(PackedVector2Array([Vector2(0, mid.y - 170 * u), Vector2(stage.size.x, mid.y - 230 * u), Vector2(stage.size.x, mid.y + 170 * u), Vector2(0, mid.y + 230 * u)]), Color(INK, 0.93 * alpha))
	canvas.draw_colored_polygon(PackedVector2Array([Vector2(0, mid.y + 214 * u), Vector2(stage.size.x, mid.y + 154 * u), Vector2(stage.size.x, mid.y + 170 * u), Vector2(0, mid.y + 230 * u)]), Color(YELLOW, alpha))
	var px := int(170 * u)
	var name_: String = stage.song.title.to_upper()
	while px > 40 and loud.width(name_, px) > stage.size.x * 0.86:
		px = int(px * 0.92)
	_shout(canvas, name_, mid - Vector2(0, 20 * u), px, 1.0 + 0.6 * pow(1 - alpha, 2), alpha, Color.WHITE)
	loud.say(canvas, stage.song.artist.to_upper(), mid + Vector2(0, 118 * u), int(56 * u), Color(YELLOW, alpha), Color(INK, alpha), int(8 * u), Vector2.ONE, -0.03, -0.2)
