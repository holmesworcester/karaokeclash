extends CanvasLayer
## Bends the picture. An effect that every mic on the screen has is one effect on the whole picture,
## with no seams between the windows. A song can also give it to one mic, and then it stays inside that
## window. Mirror always turns around each singer's own words, so every window keeps its mic's color.
## It works on every theme and costs nothing while every switch is off. The words are painted above it.
## Solid words are in the picture, so they get clear glass in front of them.

var stage: Node
var _card := ColorRect.new()
var _look := ShaderMaterial.new()

func _ready() -> void:
	layer = 15  # theme.gd counts on it.
	_look.shader = Shader.new()
	_look.shader.code = """shader_type canvas_item;
uniform sampler2D screen : hint_screen_texture, repeat_disable, filter_linear;
uniform vec4 rect[4];  // What each effect covers: a window, or the first one everything.
uniform vec4 pane[4];  // The windows.
uniform vec4 one[4];   // Shake, glitch, echo, pixel.
uniform vec4 two[4];   // Mirror, voice, seconds into the beat, -.
uniform vec4 keep[4];  // Clear glass: its middle and half its size.
uniform float t; uniform float bar; uniform float pulse; uniform float aspect;
float h(float n) { return fract(sin(n * 91.37) * 43758.5); }
vec2 fold(vec2 p, float amount, float ratio) {
	vec2 q = (p - .5) * vec2(ratio, 1.);
	float a = atan(q.y, q.x) + bar * .3927; float r = length(q);
	float part = 6.28318 / 6.;
	a = abs(mod(a, part) - part * .5);
	vec2 k = vec2(cos(a), sin(a)) * r;
	return mix(p, clamp(k / vec2(ratio, 1.) + .5, 0., 1.), amount);
}
void fragment() {
	vec2 uv = SCREEN_UV;
	COLOR = vec4(0.);
	for (int i = 0; i < 4; i++) {
		vec4 r = rect[i];
		if (r.z <= 0.) continue;
		vec2 p = (uv - r.xy) / r.zw;
		if (min(p.x, p.y) < 0. || max(p.x, p.y) > 1.) continue;
		vec4 a = one[i]; vec4 b = two[i];
		if (a.x + a.y + a.z + a.w + b.x <= 0.) continue;
		float ratio = aspect * r.z / r.w;
		float voice = b.y;
		for (int k = 0; k < 4; k++) {
			if (keep[k].z <= 0.) continue;
			vec2 off = abs(uv - keep[k].xy) / keep[k].zw;
			float open = smoothstep(.92, 1.08, max(off.x, off.y));
			a *= open; b.x *= open;
		}
		// Shake: a kick on the beat that settles, and a push in.
		float kick = a.x * (pulse * .8 + voice * .35);
		p += vec2(sin(t * 47.), cos(t * 41.)) * .014 * kick;
		p = (p - .5) * (1. - .05 * kick) + .5;
		if (a.w > 0.) {
			float rows = mix(170., 64., a.w);
			vec2 n = vec2(floor(rows * ratio), rows);
			p = (floor(p * n) + .5) / n;
		}
		float cut = 1.;
		for (int k = 0; k < 4 && b.x > 0.; k++) {
			vec2 m = (r.xy + p * r.zw - pane[k].xy) / pane[k].zw;
			if (pane[k].z <= 0. || min(m.x, m.y) < 0. || max(m.x, m.y) > 1.) continue;
			float wide = aspect * pane[k].z / pane[k].w;
			// Cut glass: each half of a wedge catches the light its own way, so a plain color has facets too.
			vec2 q = (m - .5) * vec2(wide, 1.);
			float wedge = fract((atan(q.y, q.x) + bar * .3927) / 6.28318 * 6.);
			// The words stay whole behind an oval of clear glass.
			float clear = smoothstep(.96, 1.04, length((m - vec2(.5, .45)) / vec2(.5, .36)));
			float amount = smoothstep(0., .5, b.x) * clear;
			cut = mix(1., wedge < .5 ? .66 + .3 * wedge : 1.5 - .5 * wedge, amount);
			m = clamp(fold(m, amount, wide), .002, .998);
			p = (pane[k].xy + m * pane[k].zw - r.xy) / r.zw;
			break;
		}
		float tear = 0.;
		if (a.y > 0.) {
			float tick = floor(t * 14.);
			float slice = floor(p.y * (9. + 7. * h(tick)));
			tear = step(1. - .5 * a.y * (.35 + voice), h(slice + tick * 3.1)) * (h(slice * 7. + tick) - .5) * .22 * a.y;
			p.x += tear;
		}
		vec2 lo = r.xy + r.zw * .002; vec2 hi = r.xy + r.zw * .998;
		vec2 s = clamp(r.xy + p * r.zw, lo, hi);
		vec3 c;
		if (a.y > 0.) {
			vec2 d = vec2((.004 + .014 * voice) * a.y + abs(tear) * .2, 0.) * r.zw;
			c = vec3(textureLod(screen, clamp(s + d, lo, hi), 0.).r, textureLod(screen, s, 0.).g, textureLod(screen, clamp(s - d, lo, hi), 0.).b);
			c *= 1. - .16 * a.y * step(.5, fract(p.y * r.w * 300.));
		} else {
			c = textureLod(screen, s, 0.).rgb;
		}
		if (a.z > 0.) {
			// Each copy is nearer to the eye than the last, and fainter.
			vec3 glow = vec3(0.);
			for (int k = 1; k <= 6; k++) {
				float f = float(k);
				vec2 q = (p - .5) / (1. + f * .055 * (1. + .8 * pulse)) + .5;
				vec3 e = textureLod(screen, clamp(r.xy + q * r.zw, lo, hi), 0.).rgb;
				glow = max(glow, e * pow(.72, f) * mix(vec3(1.), .5 + .5 * cos(6.2831 * (vec3(0., .33, .67) + f * .13 + bar * .25)), .65));
			}
			c = max(c, glow * a.z * 1.15);
		}
		COLOR = vec4(c * cut, 1.);
	}
}"""
	_card.material = _look
	_card.set_anchors_preset(Control.PRESET_FULL_RECT)
	_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.visible = false
	add_child(_card)

func bends(i: int) -> bool:
	var fx: Dictionary = stage.lanes[i].fx
	return ["shake", "glitch", "echo", "pixel", "mirror"].any(func(name_): return fx.get(name_, 0) > 0)

func _process(_delta: float) -> void:
	var rects := []
	var keep := []
	var one := []
	var two := []
	var any := 0.0
	for i in 4:
		var lane = stage.lanes[i]
		var fx: Dictionary = lane.fx
		var r: Rect2 = stage.theme.rects.get(i, Rect2()) if stage.theme else Rect2()
		rects.append(Vector4(r.position.x / stage.size.x, r.position.y / stage.size.y, r.size.x / stage.size.x, r.size.y / stage.size.y))
		one.append(Vector4(fx.get("shake", 0), fx.get("glitch", 0), fx.get("echo", 0), fx.get("pixel", 0)))
		two.append(Vector4(fx.get("mirror", 0), lane.voice.get("voice", 0.0), 0, 0))
		var box := Rect2()
		if r.has_area() and not stage.theme.page and not stage.takeover.covers(i):
			box = stage.theme._box(i)
		keep.append(Vector4(box.get_center().x / stage.size.x, box.get_center().y / stage.size.y, box.size.x / stage.size.x / 2, box.size.y / stage.size.y / 2) if box.has_area() else Vector4.ZERO)
		if r.has_area():
			any += one[i].length() + two[i].x
	_card.visible = any > 0
	if any > 0:
		var panes := rects.duplicate()
		var on := range(4).filter(func(i): return rects[i].z > 0 and rects[i].w > 0)
		var first: int = on[0]
		if on.all(func(i): return one[i] == one[first] and two[i].x == two[first].x):
			var loudest: float = on.map(func(i): return two[i].y).max()
			one[0] = one[first]
			two[0] = Vector4(two[first].x, loudest, 0, 0)
			rects = [Vector4(0, 0, 1, 1), Vector4.ZERO, Vector4.ZERO, Vector4.ZERO]
		for pair in [["rect", rects], ["pane", panes], ["keep", keep], ["one", one], ["two", two], ["t", stage.clock], ["bar", stage.bar], ["pulse", stage.pulse], ["aspect", stage.size.x / stage.size.y]]:
			_look.set_shader_parameter(pair[0], pair[1])
