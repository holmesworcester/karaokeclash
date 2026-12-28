extends "res://core/cinema.gd"
## The picture behind every song in every karaoke box: cherry blossoms, from a real laserdisc of 1991.
## A voice puts the soft-focus filter on the lens, and each word that lands shakes petals loose. The words
## are the subtitles of the disc, and went through the same yellow plug as the picture.

const DiscLines := preload("res://themes/laserdisc/lines.gd")
const PETALS := 170

var air: Control
var glow := [0.0, 0.0, 0.0, 0.0]
var petals: Array[Dictionary] = []
var dice := RandomNumberGenerator.new()
var _owed := 0.0

func _init() -> void:
	text = DiscLines.new(face("PaytoneOne"))
	text.dot = blossom
	big_face = "PaytoneOne"
	rows = 540
	edge = 0.22
	pop = 0.0
	place = Rect2(0.06, 0.50, 0.88, 0.44)
	print_ = {smear = 1.0, shadow = 0.35, wrap = 0.30}

const CAMERA := """
uniform vec2 px; uniform vec2 shape; uniform int panes; uniform vec4 pane[4]; uniform vec2 state[4]; uniform vec2 words_at;
vec2 shot(vec2 at, out float soft, out float shade) {
	float wide = (px.x / px.y) / (shape.x / shape.y);
	vec2 uv = (at - .5) * (wide > 1. ? vec2(1., 1. / wide) : vec2(wide, 1.)) + .5;
	soft = 0.; shade = 0.; float sum = 1e-4;
	for (int k = 0; k < panes; k++) {
		// The windows run into one another. It is one picture.
		vec2 f = (at - pane[k].xy) / pane[k].zw;
		vec2 side = smoothstep(vec2(-.10), vec2(.10), f) * smoothstep(vec2(1.10), vec2(.90), f);
		float here = panes == 1 ? 1. : side.x * side.y;
		soft += here * state[k].x;
		shade += here * state[k].y * smoothstep(words_at.x - .24, words_at.x + .24, f.y) * smoothstep(words_at.y + .30, words_at.y - .06, f.y);
		sum += here;
	}
	soft /= sum; shade /= sum;
	return .5 + (uv - .5) / (1.015 + .045 * soft);
}
vec2 camera(vec2 at) { float a; float b; return shot(at, a, b); }
"""

func _ready() -> void:
	dice.seed = 7
	project(CAMERA, """
uniform float cheap; uniform float veil;
void fragment() {
	float soft; float shade;
	vec2 uv = shot(UV, soft, shade);
	float y = grey(uv);
	vec3 c = film(uv, y);
	if (soft > .01) {
		// A stocking over the lens: the light spreads, and the highlights turn into stars.
		vec2 e = vec2(shape.y / shape.x, 1.) * .020;
		vec3 mist = vec3(0.); float n = cheap > .5 ? 6. : 12.;
		for (float k = 0.; k < n; k++) {
			float a = k * 2.39996; float r = sqrt((k + .5) / n);
			vec2 at = uv + vec2(cos(a), sin(a)) * r * e * (1. + soft);
			mist += film(at, grey(at));
		}
		mist /= n;
		float star = 0.;
		if (cheap < .5) for (float k = 1.; k < 7.; k++) {
			float far = k * .0075; vec2 d = vec2(shape.y / shape.x, 1.) * far;
			star += (max(0., grey(uv + d) - .86) + max(0., grey(uv - d) - .86) + max(0., grey(uv + vec2(d.x, -d.y)) - .86) + max(0., grey(uv - vec2(d.x, -d.y)) - .86)) * (1. - k / 7.);
		}
		vec3 lit = mist * mist * vec3(1.02, .95, .98);
		c = mix(c, 1. - (1. - c) * (1. - lit * .80), soft) + vec3(1., .93, .95) * star * .22 * soft;
		c = mix(c, vec3(dot(c, vec3(.3, .6, .1))) * vec3(1.06, .97, 1.0), .10 * soft);
	}
	c *= (1. - .30 * shade) * (1. - .35 * veil);
	COLOR = vec4(c, 1.);
}""")
	air = sheet(4, _petals)

func ease_off(to: int) -> void:
	super(to)
	back.set_shader_parameter("cheap", 1.0 if to >= 1 else 0.0)

func tick(delta: float) -> void:
	roll(delta)
	var boxes := []
	var states := []
	var air_ := 0.0
	for i in rects:
		var lane = stage.lanes[i]
		var want: float = clampf(0.55 * float(lane.voice.get("singing", false)) + 0.75 * lane.voice.get("voice", 0.0) + 0.35 * lane.cheer, 0, 1)
		glow[i] = lerpf(glow[i], want, 1.0 - exp(-delta * (5.0 if want > glow[i] else 1.3)))
		dark[i] = move_toward(dark[i], reading(i) if lane.shown else 0.0, delta * 3)
		air_ += glow[i]
		var r: Rect2 = rects[i]
		boxes.append(Vector4(r.position.x / stage.size.x, r.position.y / stage.size.y, r.size.x / stage.size.x, r.size.y / stage.size.y))
		states.append(Vector2(glow[i], dark[i]))
	while boxes.size() < 4:
		boxes.append(Vector4(0, 0, 1, 1))
		states.append(Vector2.ZERO)
	shoot([["panes", rects.size()], ["pane", boxes], ["state", states]])
	_owed += delta * minf(air_, 1.5) * 9.0
	while _owed > 1.0:
		_owed -= 1.0
		_shed(Vector2(dice.randf_range(-0.05, 1.0) * stage.size.x, -0.03 * stage.size.y), Vector2(40, 60))
	_fall(delta)
	air.queue_redraw()

func landed(lane: Lane, mark: Dictionary) -> void:
	var from := word_spot(lane.index, mark.id)
	for k in 5 + 3 * int(mark.get("grade", 0)):
		_shed(from + Vector2(dice.randf_range(-90, 90), dice.randf_range(-40, 10)) * stage.size.y / 1080, Vector2(dice.randf_range(-120, 260), dice.randf_range(-330, -120)))

## One more petal, in points of a 1080-line screen.
func _shed(at_: Vector2, push: Vector2) -> void:
	if petals.size() >= PETALS:
		petals.pop_front()
	petals.append({at = at_, go = push, turn = dice.randf_range(0, TAU), spin = dice.randf_range(-3, 3), roll = dice.randf_range(0, TAU), rate = dice.randf_range(2.0, 5.0),
		size = dice.randf_range(11, 23), tone = Color(1.0, dice.randf_range(0.78, 0.90), dice.randf_range(0.85, 0.94))})

func _fall(delta: float) -> void:
	var unit: float = stage.size.y / 1080
	for it in petals:
		var wind := Vector2(70 + 45 * sin(stage.clock * 0.7 + it.roll), 105 + 40 * sin(it.roll * 1.3))
		it.go = it.go.lerp(wind, 1.0 - exp(-delta * 2.2))
		it.at += it.go * delta * unit
		it.turn += it.spin * delta
		it.roll += it.rate * delta
	petals = petals.filter(func(it): return it.at.y < stage.size.y + 40 and it.at.x < stage.size.x + 40)

const LEAF: Array[Vector2] = [Vector2(0, 1), Vector2(0.42, 0.55), Vector2(0.55, -0.05), Vector2(0.36, -0.72), Vector2(0.14, -0.92), Vector2(0, -0.70),
	Vector2(-0.14, -0.92), Vector2(-0.36, -0.72), Vector2(-0.55, -0.05), Vector2(-0.42, 0.55)]

func _petals(canvas: Control) -> void:
	var unit: float = stage.size.y / 1080
	for it in petals:
		var flat := cos(it.roll)
		var move := Transform2D(it.turn, Vector2(it.size, it.size * maxf(0.12, absf(flat))) * unit, 0, it.at)
		var points := PackedVector2Array()
		var tones := PackedColorArray()
		for p in LEAF:
			points.append(move * p)
			tones.append(Color((it.tone as Color).lerp(Color(0.97, 0.52, 0.66), clampf(p.y, 0, 1) * 0.65) * (1.0 if flat > 0 else 0.90), 0.92))
		canvas.draw_polygon(points, tones)

func most_of(i: int) -> float:
	var rect: Rect2 = rects[i]
	return minf(rect.size.y * 0.16, rect.size.x * 0.064) * (0.90 if rects.size() == 1 else 1.0)

static func blossom(canvas: CanvasItem, at_: Vector2, r: float, color: Color, since: float, alpha: float, _clock: float) -> void:
	var bloom := 1.0 if since < 0 else 1.0 + 0.5 * exp(-since * 8.0)
	for pass_ in 2:
		for k in 5:
			var way := Vector2.from_angle(k * TAU / 5 - PI / 2)
			canvas.draw_set_transform_matrix(Transform2D(0, Vector2.ONE * bloom, 0, at_))
			canvas.draw_circle(way * r * 0.56, r * (0.52 if pass_ else 0.80), Color(color.lerp(Color.WHITE, 0.75 if since < 0 else 0.0), alpha) if pass_ else Color(0.04, 0.02, 0.06, alpha))
	canvas.draw_circle(Vector2.ZERO, r * 0.24, Color(1, 1, 1, alpha) if since >= 0 else Color(color, alpha))
