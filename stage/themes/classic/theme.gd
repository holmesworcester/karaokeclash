extends "res://core/theme.gd"
## What anyone expects from a karaoke screen.

var text := Lyrics.new(face("Poppins"))
var back: ShaderMaterial
var over: Control

func _ready() -> void:
	handoffs = false
	big_face = "Poppins"
	back = backdrop("""shader_type canvas_item;
uniform float t; uniform float hue; uniform vec2 px; uniform float beat;
vec3 hsv(float h, float s, float v) { return v * mix(vec3(1.), clamp(abs(fract(h + vec3(0., 2./3., 1./3.)) * 6. - 3.) - 1., 0., 1.), s); }
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
void fragment() {
	vec2 p = UV * vec2(px.x / px.y, 1.);
	float a = .5 + .5 * sin(p.x * 1.3 + p.y * 1.9 + t * .11);
	float b = .5 + .5 * sin(p.x * -1.7 + p.y * 1.1 - t * .07 + 2.);
	vec3 c = mix(hsv(hue, .72, .17), hsv(hue + .09, .62, .42), a);
	c = mix(c, hsv(hue - .12, .66, .30), b * .7);
	for (int k = 0; k < 3; k++) {
		float s = 2.2 + float(k) * 1.4;
		vec2 q = p * s + vec2(t * .03 * float(k + 1), -t * .045 * float(k + 1));
		vec2 cell = floor(q); vec2 f = fract(q) - .5;
		float r = .12 + .22 * h1(cell + float(k));
		vec2 o = (vec2(h1(cell + 3.1), h1(cell + 7.7)) - .5) * .4;
		float d = length(f - o);
		float glow = smoothstep(r, r - .05, d) * (.45 + .55 * smoothstep(r - .1, r, d));
		c += hsv(hue + .05 * float(k), .35, 1.) * glow * .055 * (.6 + .4 * sin(t * .5 + h1(cell) * 6.28));
	}
	c = c * 1.1 + .02;
	c *= 1. - .55 * pow(length(UV - .5) * 1.25, 2.6);
	COLOR = vec4(c + (h1(UV * 731.) - .5) / 128., 1.);
}""")
	over = sheet(5, _over)
	words_on_top()

func new_song() -> void:
	back.set_shader_parameter("hue", 0.52 + 0.36 * hash01(stage.song.id))

func tick(_delta: float) -> void:
	back.set_shader_parameter("t", stage.clock)
	back.set_shader_parameter("px", stage.size)
	over.queue_redraw()

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.05, 0.14), rect.size * Vector2(0.90, 0.72))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return rects[i].get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color.lerp(Color.WHITE, 0.12) if pair.is_empty() else pair[1]
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.25), lit = tone, rim = Color(0.03, 0.03, 0.08), edge = 0.17, pop = 0.0, lift = 0.0}
	text.read(canvas, lane, stage, _box(i), int(minf(rect.size.y * 0.16, rect.size.x * 0.066) * (0.85 if rects.size() == 1 else 1.0)), look, alpha)

func _over(canvas: Control) -> void:
	var unit: float = stage.size.y / 1080
	if rects.size() > 1:
		for i in rects:
			var rect: Rect2 = rects[i]
			if rect.position.y > 0:
				canvas.draw_rect(Rect2(rect.position + Vector2(rect.size.x * 0.03, -unit), Vector2(rect.size.x * 0.94, 2 * unit)), Color(1, 1, 1, 0.12))
	var card := title_card()
	if card > 0:
		canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0, 0, 0.02, 0.55 * card))
		var px := int(110 * unit)
		while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.88:
			px = int(px * 0.92)
		var mid: Vector2 = stage.size / 2
		text.say(canvas, stage.song.title, mid - Vector2(0, 30 * unit), px, Color(1, 1, 1, card), Color(0.03, 0.03, 0.08, card), int(px * 0.12))
		if stage.song.artist:
			text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.75), int(46 * unit), Color(1, 1, 1, 0.8 * card), Color(0.03, 0.03, 0.08, card), int(6 * unit))
