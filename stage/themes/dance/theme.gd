extends "res://core/theme.gd"

const Fx := preload("res://core/fx.gd")
const Dancer := preload("res://themes/dance/dancer.gd")
const VIEW := 1.35            ## Bars of road below the targets.
const HOLD := 0.3             ## A word this long, in bars, has a tail.
const TURNS := [PI / 2, 0.0, PI, -PI / 2]    ## Left, down, up and right from an arrow that points down.
# By the part of the beat that a word starts on: on it, halfway, a quarter, and the rest.
const INK := Color(0.05, 0.02, 0.12)
const JUDGE := {3: ["PERFECT!!", Color(1, 0.93, 0.35)], 2: ["GREAT!", Color(0.45, 1, 0.45)], 1: ["GOOD!", Color(0.5, 0.85, 1)]}
const CHEERS := {3: "FULL COMBO!!", 2: "SO GOOD!", 1: "NICE!"}

var loud := Lyrics.new(face("BarlowCondensed"))
var text := Lyrics.new(face("LilitaOne"))
var back: ShaderMaterial
var over: Control
var glow: Control
var fx := Fx.new()
var arrow := PackedVector2Array()
var heart := PackedVector2Array()
var steps := {}       ## Word id -> column.
var boom := {}        ## Lane -> [seconds at each column's last hit, grade].
var judged := {}      ## Lane -> {text, color, at}.
var power := [0.0, 0.0, 0.0, 0.0]
var got := [0, 0, 0, 0]
var leap := [0.0, 0.0, 0.0, 0.0]

func _ready() -> void:
	big_face = "LilitaOne"
	text.gap = 0.05
	for p in [[0, 0.5], [0.46, 0.04], [0.29, -0.13], [0.13, 0.03], [0.13, -0.5], [-0.13, -0.5], [-0.13, 0.03], [-0.29, -0.13], [-0.46, 0.04]]:
		arrow.append(Vector2(p[0], p[1]))
	for p in [[0, 0.34], [0.3, 0.04], [0.21, -0.05], [0.05, 0.11], [0.05, -0.1], [-0.05, -0.1], [-0.05, 0.11], [-0.21, -0.05], [-0.3, 0.04]]:
		heart.append(Vector2(p[0], p[1]))
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float t; uniform float bar; uniform float pulse; uniform vec4 music; uniform float heat;
vec3 hue(float h) { return .5 + .5 * cos(6.28318 * (h + vec3(0., .33, .67))); }
mat2 rot(float a) { return mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))); }
float edge(float d) { return smoothstep(-.012, .012, d); }
void fragment() {
	vec2 p = (UV * px - px * .5) / px.y;
	float scene = mod(floor(bar / 4.), 4.);
	float h = floor(bar / 4.) * .31;
	vec3 a = hue(h); vec3 b = hue(h + .42);
	float m;
	if (scene < 1.) {
		// A checkered floor that turns and breathes.
		vec2 q = rot(bar * .7854) * p * (3.2 - .5 * pulse);
		q += bar * .5;
		m = edge(sin(q.x * 3.1416) * sin(q.y * 3.1416) * .3);
	} else if (scene < 2.) {
		float r = length(p); float k = atan(p.y, p.x) / 6.28318 * 12. + log(r + .05) * 1.6 - bar;
		m = edge((abs(fract(k) - .5) - .25) * r * 2.);
	} else if (scene < 3.) {
		vec2 q = p * 3.; q.y += abs(fract(q.x * .5) - .5) * 1.6 + bar * 2.;
		m = edge(abs(fract(q.y) - .5) - .25);
	} else {
		float r = length(p * vec2(1., 1.1));
		m = edge(abs(fract(r * 3.4 - bar) - .5) - .25);
	}
	vec3 c = mix(a, b, m);
	c = pow(c, vec3(1.3)) * (.62 + .22 * pulse);
	// Stars that burst out on the beat.
	for (int i = 0; i < 9; i++) {
		float f = float(i); float life = fract(bar + f * .37);
		vec2 o = vec2(sin(f * 12.9), cos(f * 7.7)) * (.2 + life) * vec2(.95, .55);
		vec2 q = rot(f + bar * 1.5) * (p - o); float an = atan(q.y, q.x);
		float s = length(q) * (1. + .45 * cos(an * 5.));
		c = mix(c, vec3(1.), .55 * (1. - life) * smoothstep(.005, 0., s - .055 * life));
	}
	vec2 dots = fract(rot(.785) * UV * px / 7.) - .5;
	c *= .9 + .1 * step(length(dots), .36);
	COLOR = vec4(c, 1.);
}""")
	over = sheet(5, _over)
	glow = sheet(6, _glow, true)
	words_on_top()

func new_song() -> void:
	got = [0, 0, 0, 0]
	power = [0.0, 0.0, 0.0, 0.0]
	steps.clear()

func tick(delta: float) -> void:
	fx.step(delta)
	var heat := 0.0
	for i in 4:
		leap[i] *= exp(-delta * 4)
		power[i] = lerpf(power[i], minf(1.0, got[i] / 60.0), 1 - exp(-delta * 6))
		heat = maxf(heat, stage.lanes[i].cheer)
	for pair in [["px", stage.size], ["t", stage.clock], ["bar", stage.bar], ["pulse", stage.pulse], ["music", Vector4(stage.music[0], stage.music[1], stage.music[2], stage.music[3])], ["heat", heat]]:
		back.set_shader_parameter(pair[0], pair[1])
	over.queue_redraw()
	glow.queue_redraw()

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960)

## The road is on the outside, so that two singers face each other.
func _road(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	var wide := minf(rect.size.x * 0.32, rect.size.y * 0.6)
	var edge := 0.03 * rect.size.x
	var right: bool = rect.get_center().x > stage.size.x / 2 + 1 or (rects.size() == 2 and rect.position.y > 1)
	return Rect2(rect.end.x - edge - wide if right else rect.position.x + edge, rect.position.y, wide, rect.size.y)

func _aim(road: Rect2, column: int) -> Vector2:
	var one := road.size.x / 4
	return Vector2(road.position.x + (column + 0.5) * one, road.position.y + road.size.y * 0.085 + one * 0.55)

## Up in pitch steps right and down steps left, and no foot moves twice.
func _column(word: Dictionary, before: Dictionary) -> int:
	if not steps.has(word.id):
		var was: int = steps.get(before.id, 1) if before else 1
		var move := 0.0
		if before and word.notes and before.notes:
			move = float(word.notes[0][2]) - float(before.notes[-1][2])
		var next = was + (1 if move > 0.4 else (-1 if move < -0.4 else [1, -1, 2, -2][absi(hash(word.text)) % 4]))
		steps[word.id] = posmod(next, 4)
	return steps[word.id]

## On the beat an arrow is all color. Between beats it is paler.
func _tone(word: Dictionary, own_: Color) -> Color:
	var part := fposmod(word.from * 4.0, 1.0)
	for k in [[0.0, 0.0], [1.0, 0.0], [0.5, 0.4], [0.25, 0.72], [0.75, 0.72]]:
		if absf(part - k[0]) < 0.085:
			return own_.lerp(Color.WHITE, k[1])
	return own_.lerp(Color.WHITE, 0.9)

func word_spot(i: int, id: int) -> Vector2:
	return _aim(_road(i), steps.get(id, 1))

func target(i: int) -> Vector2:
	return _road(i).get_center()

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	var road := _road(i)
	var one := road.size.x / 4
	var column: int = steps.get(mark.id, 1)
	var spot := _aim(road, column)
	match mark.kind:
		0:
			got[i] += 1
			leap[i] = maxf(leap[i], 0.35)
			boom[i * 4 + column] = [stage.clock, mark.grade]
			judged[i] = {text = JUDGE[mark.grade][0], color = JUDGE[mark.grade][1], at = stage.clock}
			fx.add("ring", spot, JUDGE[mark.grade][1], one * 0.95, 0.28)
			fx.add("spark", spot, Color(1, 1, 0.8), one * 1.3, 0.4, {n = 5 + 3 * mark.grade})
		1:
			got[i] += 1
			fx.add("star", spot, Color(0.6, 0.95, 1), one * 0.9, 0.35, {points = 4})
		2:
			got[i] += 2
			judged[i] = {text = "O.K.!", color = Color(0.45, 1, 0.75), at = stage.clock}
			fx.add("star", spot, Color(0.4, 1, 0.6), one * 1.5, 0.45, {points = 6})
		3:
			got[i] += 2 * mark.grade
			leap[i] = 1.0
			fx.add("text", _floor(i).position + _floor(i).size * Vector2(0.5, 0.6), Color(1, 0.9, 0.25), 60 * _unit(i), 1.1, {lane = i, text = CHEERS[mark.grade], look = _shout})

func _dancer(i: int) -> float:
	return minf(rects[i].size.y * 0.33, _side(i).size.x * 0.42)

## The room beside the dancer, under the words.
func _floor(i: int) -> Rect2:
	var side := _side(i)
	var wide := _dancer(i) * 0.86
	var left = _road(i).get_center().x < rects[i].get_center().x
	return Rect2(side.position.x + (0.0 if left else wide), side.position.y + side.size.y * 0.56, side.size.x - wide, side.size.y * 0.42)

func _side(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	var road := _road(i)
	if road.get_center().x < rect.get_center().x:
		return Rect2(road.end.x, rect.position.y, rect.end.x - road.end.x, rect.size.y)
	return Rect2(rect.position.x, rect.position.y, road.position.x - rect.position.x, rect.size.y)

func _fit(words: String, i: int, most: float) -> int:
	return int(minf(most * _unit(i), 100 * _floor(i).size.x * 0.92 / text.width(words, 100)))

func _shout(canvas: CanvasItem, word: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	text.say(canvas, word, spot + Vector2(0, px * 0.07), px, Color(INK, alpha), Color(INK, alpha), int(px * 0.32), Vector2.ONE * scale, -0.05)
	text.say(canvas, word, spot, px, Color(color, alpha), Color(1, 1, 1, alpha), int(px * 0.14), Vector2.ONE * scale, -0.05)
	text.say(canvas, word, spot, px, Color(color, alpha), Color(0.75, 0.1, 0.35, alpha), int(px * 0.05), Vector2.ONE * scale, -0.05)

func _arrow(canvas: CanvasItem, at_: Vector2, size: float, column: int, tone: Color, inside: Color, alpha := 1.0) -> void:
	canvas.draw_set_transform(at_, TURNS[column], Vector2.ONE * size)
	var closed := arrow.duplicate()
	closed.append(arrow[0])
	canvas.draw_polyline(closed, Color(INK, alpha), 0.17)
	canvas.draw_colored_polygon(arrow, Color(tone, alpha))
	canvas.draw_polyline(closed, Color(1, 1, 1, 0.95 * alpha), 0.045)
	canvas.draw_colored_polygon(heart, Color(inside, alpha))
	canvas.draw_set_transform(Vector2.ZERO)

func _over(canvas: Control) -> void:
	var card := title_card()
	for i in rects:
		_dance(canvas, i, 1.0 - card)
	fx.paint(canvas, ["text"])
	if card > 0:
		var u: float = stage.size.y / 1080
		var mid: Vector2 = stage.size / 2
		canvas.draw_rect(Rect2(0, mid.y - 170 * u, stage.size.x, 340 * u), Color(INK, 0.85 * card))
		for s in [-1, 1]:
			canvas.draw_rect(Rect2(0, mid.y + s * 170 * u - 5 * u, stage.size.x, 10 * u), Color(1, 0.85, 0.2, card))
		var px := int(150 * u)
		while px > 30 and text.width(stage.song.title.to_upper(), px) > stage.size.x * 0.88:
			px = int(px * 0.92)
		_shout(canvas, stage.song.title.to_upper(), mid - Vector2(0, 34 * u), px, 1.0, card, Color(1, 0.88, 0.2))
		loud.say(canvas, stage.song.artist.to_upper(), mid + Vector2(0, 104 * u), int(60 * u), Color(1, 1, 1, card))

func _dance(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var road := _road(i)
	var side := _side(i)
	var unit := _unit(i)
	var one := road.size.x / 4
	var quiet: float = 0.45 + 0.55 * lane.heat
	canvas.draw_rect(rect, Color(lane.color.darkened(0.75), 0.35 - 0.2 * lane.heat))
	# The road.
	canvas.draw_rect(road, Color(lane.color.darkened(0.84), 0.82))
	for k in 5:
		canvas.draw_line(road.position + Vector2(k * one, 0), road.position + Vector2(k * one, road.size.y), Color(1, 1, 1, 0.5 if k % 4 == 0 else 0.1), 2 * unit)
	var speed := (road.size.y * 0.915 - one * 0.55) / VIEW
	var aim_y := _aim(road, 0).y
	for k in range(floori(stage.beat), floori(stage.beat + VIEW * 4) + 1):
		var y: float = aim_y + (k / 4.0 - stage.bar) * speed
		if y > aim_y and y < road.end.y:
			canvas.draw_line(Vector2(road.position.x, y), Vector2(road.end.x, y), Color(lane.color.lerp(Color.WHITE, 0.5), 0.55 if k % 4 == 0 else 0.16), (5 if k % 4 == 0 else 2) * unit)
	for c in 4:
		var hit: Array = boom.get(i * 4 + c, [-9.0, 0])
		var since: float = stage.clock - hit[0]
		var push: float = 1.0 + 0.09 * stage.pulse - 0.18 * exp(-since * 14)
		_arrow(canvas, _aim(road, c), one * 0.92 * push, c, Color(0.34, 0.34, 0.42).lerp(Color.WHITE, 0.55 * stage.pulse), Color(0.1, 0.1, 0.15).lerp(Color.WHITE, 0.3 * stage.pulse), 0.9)
	_arrows(canvas, i, road, one, speed)
	# The dancer has the corner by the words.
	var tall := _dancer(i)
	var spot := Vector2(side.end.x - tall * 0.42 if road.get_center().x < rect.get_center().x else side.position.x + tall * 0.42, rect.end.y - tall * 0.1)
	canvas.draw_set_transform(spot, 0, Vector2(1, 0.22))
	canvas.draw_circle(Vector2.ZERO, tall * 0.3 * (1 - 0.4 * leap[i]), Color(INK, 0.6))
	canvas.draw_set_transform(Vector2.ZERO)
	Dancer.draw(canvas, spot, tall, i, lane.color.lerp(Color.WHITE, 0.12), stage.beat, clampf(0.25 + lane.heat, 0, 1), lane.voice.get("voice", 0.0), leap[i] * absf(sin(PI * minf(1.0, leap[i]))))
	_gauge(canvas, i, side, unit)
	var talk := _floor(i).position + _floor(i).size * Vector2(0.5, 0.62)
	if lane.line and lane.line.entry and stage.rate > 0:
		if lane.count > 0:
			var into: float = lane.into
			_shout(canvas, str(lane.count), talk, int(150 * unit), 1.0 + 1.3 * exp(-into * 12), clampf((1.0 - into) * 5, 0, 1), lane.color.lerp(Color.WHITE, 0.25))
		elif lane.state == Lane.READY and stage.callouts and not praising(i):
			_shout(canvas, "ARE YOU READY?", talk, _fit("ARE YOU READY?", i, 66), 1.0 + 0.09 * stage.pulse, 1.0, Color(1, 0.88, 0.2))
	var since: float = lane.since_entry(stage.bar, stage.rate)
	if since >= 0 and since < 0.75 and stage.callouts:
		_shout(canvas, "HERE WE GO!", talk, _fit("HERE WE GO!", i, 88), 1.0 + 1.3 * exp(-since * 16), clampf((0.75 - since) * 5, 0, 1), Color(0.5, 1, 0.45))
	# The judge speaks over the road and never says anything unkind.
	var call_: Dictionary = judged.get(i, {})
	if call_:
		var age: float = stage.clock - call_.at
		if age < 0.7:
			var fade_ := clampf((0.7 - age) * 5, 0, 1)
			var mid := Vector2(road.get_center().x, road.position.y + road.size.y * 0.5)
			var px := int(one * 0.78)
			if stage.callouts:
				loud.say(canvas, call_.text, mid, px, Color(call_.color, fade_), Color(INK, fade_), int(px * 0.24), Vector2.ONE * (1 + 0.45 * exp(-age * 18)), 0, -0.12)
			if lane.streak > 3:
				loud.say(canvas, str(lane.streak), mid + Vector2(0, one * 0.95), int(one * 1.05), Color(1, 1, 1, fade_), Color(INK, fade_), int(one * 0.18), Vector2.ONE * (1 + 0.25 * exp(-age * 18)), 0, -0.12)
				if stage.callouts:
					loud.say(canvas, "COMBO", mid + Vector2(0, one * 1.62), int(one * 0.42), Color(1, 0.85, 0.25, fade_), Color(INK, fade_), int(one * 0.1), Vector2.ONE, 0, -0.12)

func _arrows(canvas: Control, i: int, road: Rect2, one: float, speed: float) -> void:
	var lane = stage.lanes[i]
	var before := {}
	var last: float = stage.bar + VIEW + 0.2
	for line in lane.lines:
		if line.from > last:
			break
		for word in line.words:
			var c := _column(word, before)
			before = word
			var away: float = word.from - stage.bar
			var tail: float = word.to - word.from if word.to - word.from >= HOLD else 0.0
			if away > last - stage.bar or away + tail < -0.14:
				continue
			var spot := _aim(road, c)
			var y := spot.y + maxf(0.0, away) * speed
			var hit: Dictionary = lane.marks.get(word.id, {})
			var show := 1.0 if away > 0 or (tail > 0 and away + tail > 0) else clampf(1.0 + (away + tail) / 0.14, 0, 1) * (0.0 if hit else 0.7)
			show *= clampf((road.end.y - y) / one, 0, 1)
			if tail > 0:
				var end := minf(road.end.y, spot.y + maxf(0.0, away + tail) * speed)
				if end > y:
					var lit: bool = away <= 0 and (hit or lane.voice.get("singing", 0))
					var body := Color(0.35, 1, 0.45) if lit else Color(0.15, 0.6, 0.32)
					canvas.draw_rect(Rect2(spot.x - one * 0.3, y, one * 0.6, end - y), Color(INK, show))
					canvas.draw_rect(Rect2(spot.x - one * 0.24, y, one * 0.48, end - y - one * 0.05), Color(body.lerp(Color.WHITE, 0.4 * stage.pulse if lit else 0.0), show))
			if show > 0:
				var tone := _tone(word, lane.color)
				var beat: float = fposmod(stage.beat, 1.0)
				_arrow(canvas, Vector2(spot.x, y), one * 0.92, c, tone, tone.lerp(Color.WHITE, 0.9 - 0.7 * beat), show)

func _gauge(canvas: Control, i: int, side: Rect2, unit: float) -> void:
	var lane = stage.lanes[i]
	var x := side.position.x + side.size.x * 0.05
	var bar_ := Rect2(x, side.position.y + 29 * unit, side.end.x - x - side.size.x * 0.05, 28 * unit)
	canvas.draw_rect(bar_.grow(4 * unit), INK)
	canvas.draw_rect(bar_.grow(2 * unit), Color.WHITE, false, 2 * unit)
	var cells := 32
	for k in cells:
		var full := clampf(power[i] * cells - k, 0, 1)
		if full > 0:
			var tone: Color = lane.color.lerp(Color.WHITE, (0.5 + 0.5 * sin(k * 0.6 - stage.beat * 4)) * 0.6 if power[i] > 0.98 else 0.25 * k / cells)
			var jump: float = 0.75 + 0.25 * absf(sin(PI * stage.beat + k * 0.3))
			canvas.draw_rect(Rect2(bar_.position.x + k * bar_.size.x / cells, bar_.position.y + bar_.size.y * (1 - jump), bar_.size.x / cells * 0.82 * full, bar_.size.y * jump), tone)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var side := _side(i)
	var unit := _unit(i)
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = Color.WHITE, lit = (lane.color if pair.is_empty() else pair[1]).lerp(Color.WHITE, 0.1), rim = INK, edge = 0.24,
			shade = Color(INK, 0.6), pop = 0.24, lift = 0.16, tilt = 0.05}
	text.read(canvas, lane, stage, Rect2(side.position + side.size * Vector2(0.03, 0.12), side.size * Vector2(0.94, 0.47)), int(80 * unit), look, alpha)

func _glow(canvas: Control) -> void:
	for i in rects:
		var road := _road(i)
		var one := road.size.x / 4
		for c in 4:
			var hit: Array = boom.get(i * 4 + c, [-9.0, 0])
			var since: float = stage.clock - hit[0]
			if since < 0.3:
				var tone: Color = JUDGE[maxi(1, hit[1])][1]
				canvas.draw_set_transform(_aim(road, c), TURNS[c], Vector2.ONE * one * (1.0 + since * 2.2))
				canvas.draw_colored_polygon(arrow, Color(tone, 0.9 * (1 - since / 0.3)))
				canvas.draw_set_transform(Vector2.ZERO)
				canvas.draw_rect(Rect2(road.position.x + c * one, _aim(road, c).y, one, road.size.y * 0.5), Color(tone, 0.16 * (1 - since / 0.3)))
	fx.paint(canvas, ["ring", "spark", "star"])
