extends Node2D
## The desktop: a stage curtain for every mic, behind its program, and the taskbar.

const Pen := preload("res://themes/office/pen.gd")
const Type := preload("res://themes/office/type.gd")
const TALL := 28            ## The taskbar, in points of the desktop.
const PLEAT := 40.0         ## From one fold of the curtain to the next.
const CURTAIN := """shader_type canvas_item;
uniform vec4 pane[4]; uniform vec3 tone[4]; uniform float heat[4]; uniform int count; uniform vec2 size; uniform float t; uniform float kick;
""" + Pen.STIPPLE + """
const float PLEAT = %.1f;
void fragment() {
	vec2 p = floor(UV * size);
	vec3 c = vec3(.30, .30, .36);   // The wall behind it.
	for (int k = 0; k < count; k++) {
		vec4 r = pane[k];
		// It hangs from the top of its pane, so it swings most at the foot, and a little more on the beat.
		float hang = clamp((p.y - r.y) / r.w, 0., 1.);
		float x = p.x + round((1.5 + 5. * hang) * sin(t * .9 + p.y * .012 + r.y * .01) + 2.5 * kick * hang);
		float fold = abs(sin(x * 3.14159 / PLEAT));
		vec2 q = vec2(x, p.y - round(6. * fold));   // The hem hangs lowest in the middle of a fold.
		vec2 lo = r.xy - 20. * vec2(lessThan(r.xy, vec2(1.)));
		vec2 hi = r.xy + r.zw + 20. * vec2(greaterThan(r.xy + r.zw, size - vec2(2., 32.)));
		vec2 a = q - lo; vec2 b = hi - q;
		if (min(min(a.x, a.y), min(b.x, b.y)) < 0.) continue;
		// Deep in the folds, pale on their backs, and dark where the next curtain hangs in front of it.
		float side = .5 + .5 * sin(x * 6.28318 / PLEAT - 1.1);
		float much = (.12 + .62 * fold * (.55 + .45 * side) + .26 * heat[k]) * 4.;
		much -= 2. * clamp(1. - a.x / 9., 0., 1.) + 2. * clamp(1. - a.y / 9., 0., 1.);
		vec2 dot_ = floor(p / 2.);
		much = clamp(floor(much) + step(bayer(dot_), fract(much)), 0., 4.);
		c = much < 2. ? mix(tone[k] * .42, tone[k], much / 2.) : mix(tone[k], vec3(1.), (much - 2.) * .16);
		if (b.y < 7.) c = b.y < 2. || b.y >= 6. ? tone[k] * .3 : mix(tone[k], vec3(1.), .55);   // A braid along the hem.
		break;
	}
	COLOR = vec4(c, 1.);
}""" % PLEAT
## What lies on it, to be seen while a window is small.
const THINGS := [[["mic", "My Voice"], ["key", "Lost Keys"]], [["open", "Old Songs"], ["brush", "Fan Art"]], [["chart", "Petty Cash"], ["save", "Choir.bak"]], [["sound", "Applause"], ["mail", "Fan Mail"]]]
const PLAIN := Color8(192, 192, 192)

var stage: Node
var whole := Vector2.ZERO
var frames := {}            ## Mic -> its window.
var _curtain := ColorRect.new()
var _bar := Node2D.new()
var _seen := []
var _panes := {}
var _gray := Pen.of(PLAIN)

func _init(stage_: Node) -> void:
	stage = stage_
	texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = CURTAIN
	_curtain.material = look
	_curtain.show_behind_parent = true
	add_child(_curtain)
	_bar.draw.connect(_draw_bar)

## The taskbar lies over the windows, so the theme puts it there.
func bar() -> Node2D:
	return _bar

func settle(whole_: Vector2, panes: Dictionary) -> void:
	whole = whole_
	_curtain.size = whole
	var boxes := []
	var tones := []
	for i in panes:
		var r: Rect2 = panes[i]
		boxes.append(Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
		tones.append(Vector3(stage.lanes[i].color.r, stage.lanes[i].color.g, stage.lanes[i].color.b))
	while boxes.size() < 4:
		boxes.append(Vector4.ZERO)
		tones.append(Vector3.ZERO)
	for pair in [["pane", boxes], ["tone", tones], ["count", panes.size()], ["size", whole]]:
		_curtain.material.set_shader_parameter(pair[0], pair[1])
	_seen = []
	_panes = panes
	queue_redraw()

func _draw() -> void:
	for i in _panes:
		var r: Rect2 = _panes[i]
		for n in 2:
			var pen := Pen.of(stage.lanes[i].color)
			var spot := Vector2(r.position.x + 52, r.position.y + 26 + n * 68).round()
			draw_texture(pen.large(THINGS[i][n][0]), spot - Vector2(16, 0))
			var wide: float = pen.wide(THINGS[i][n][1])
			draw_rect(Rect2((spot + Vector2(-wide / 2 - 2, 37)).round(), Vector2(wide + 3, 13)), pen.deep)
			pen.say(self, (spot + Vector2(-wide / 2, 38)).round(), THINGS[i][n][1], Color.WHITE)

func step() -> void:
	var heats := frames.keys().map(func(i): return stage.lanes[i].heat)
	heats.resize(4)
	for k in 4:
		heats[k] = heats[k] if heats[k] != null else 0.0
	for pair in [["heat", heats], ["t", stage.clock], ["kick", stage.pulse]]:
		_curtain.material.set_shader_parameter(pair[0], pair[1])
	var seen := [_time(), stage.pulse > 0.6 and stage.thump > 0.6, stage.music[0] > 0.35]
	for i in frames:
		seen.append([i, stage.lanes[i].heat > 0.5, frames[i].flash(), frames[i].paper_name()])
	if seen != _seen:
		_seen = seen
		_bar.queue_redraw()

static func _time() -> String:
	var now := Time.get_time_dict_from_system()
	return "%d:%02d %s" % [(now.hour + 11) % 12 + 1, now.minute, "PM" if now.hour > 11 else "AM"]

func _draw_bar() -> void:
	var y := whole.y - TALL
	_bar.draw_rect(Rect2(0, y, whole.x, TALL), PLAIN)
	_bar.draw_rect(Rect2(0, y + 1, whole.x, 1), Color.WHITE)
	var start := Rect2(2, y + 4, 60, 22)
	_gray.button(_bar, start, _seen[1])
	_gray.icon(_bar, "mark", start.position + Vector2(4, 3))
	_gray.say(_bar, start.position + Vector2(22, 6), "Begin", Color.BLACK, true)
	var tray := Rect2(whole.x - 108, y + 4, 106, 22)
	_gray.edge(_bar, tray, _gray.shade, Color.WHITE)
	_gray.icon(_bar, "mail", tray.position + Vector2(4, 3))
	_gray.icon(_bar, "sound", tray.position + Vector2(24, 3 - int(_seen[2])))
	var time := _time()
	_gray.say(_bar, Vector2(tray.end.x - 8 - _gray.wide(time), tray.position.y + 6), time)
	if not frames:
		return
	var wide := floorf(minf(180, (tray.position.x - 68) / frames.size()))
	var x := 66.0
	for i in frames:
		var it: Node2D = frames[i]
		var on: bool = stage.lanes[i].heat > 0.5
		var r := Rect2(x, y + 4, wide - 3, 22)
		it.pen.button(_bar, r, on and not it.flash())
		it.pen.icon(_bar, it.badge(), r.position + Vector2(4, 3 + int(on)))
		it.pen.say(_bar, r.position + Vector2(23, 6 + int(on)), it.pen.cut("%s - %s" % [it.program(), it.paper_name()], r.size.x - 30, on), Color.BLACK, on)
		x += wide
