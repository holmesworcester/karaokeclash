extends CanvasLayer
## What the whole room shouts: a few very large words over the middle of the screen. They land on their
## beat, burn while they are shouted, turn to glass and leave, so that the singers' lines are never gone
## for long. How they look and how they arrive belongs to the theme, in its chant.gd:
##
##   const FACE := "Anton"      Another typeface than the theme's loudest.
##   const MOVE := "slam"       One of the arrivals in `_arrive`.
##   const SIZE := 1.0          Larger or smaller than usual.
##   const ROOM := 0.6          How far the paint reaches around the letters, in letter heights.
##   const TRACK := 0.0         More room between the letters, in letter heights.
##   const LOWER := true        Leave the capitals out.
##   const PAINT := "..."       vec4 chant(vec2 p, vec2 q, float d, float hot), see HEAD.

const Letters := preload("res://core/letters.gd")
const HEAD := """shader_type canvas_item;
render_mode unshaded;
uniform sampler2D letters : filter_linear, repeat_disable;
uniform vec2 whole;      // The screen, and
uniform vec4 card;       // where on it this is painted, in points.
uniform float em;        // The height of the type, in points.
uniform vec2 mid;        // The middle of the words, and
uniform float pitch;     // from one row to the next, in em.
uniform float rows;
uniform vec2 reach;     // From the middle to the edge of the words, in em.
uniform float t;         // Seconds, and
uniform float beat;      // beats.
uniform float age;       // Seconds since these words came.
uniform float hit;       // 1 as a word lands, and gone a moment later.
uniform float leave;     // 0, and to 1 as they go.
uniform float seed;      // Another number for each shout.
uniform vec4 own_rect[4]; uniform vec3 own_tone[4]; uniform int own_count;
const float REACH = .1875;
vec2 p_of(vec2 q) { return mid + q * em; }
// How deep inside the letters a point is, in em. Outside it is below 0, down to -REACH.
float deep(vec2 m) { return m.r * REACH + max(-REACH, log(max(m.g, 1e-6)) * (REACH / 9.)); }
float at(vec2 p) { return deep(textureLod(letters, p / whole, 0.).rg); }
float cover(float d) { return smoothstep(-.8, .8, d * em); }
float line(float d, float w) { return smoothstep(.8, -.8, (abs(d) - w) * em); }
float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float grain(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h1(i), h1(i + vec2(1., 0.)), f.x), mix(h1(i + vec2(0., 1.)), h1(i + vec2(1.)), f.x), f.y);
}
float rough(vec2 p) { return .5 * grain(p) + .3 * grain(p * 2.1 + 7.) + .2 * grain(p * 4.3 + 3.); }
vec3 hsv(float h, float s, float v) { return v * mix(vec3(1.), clamp(abs(fract(h + vec3(0., .667, .333)) * 6. - 3.) - 1., 0., 1.), s); }
vec4 over(vec4 a, vec4 b) { float o = a.a + b.a * (1. - a.a); return vec4((a.rgb * a.a + b.rgb * b.a * (1. - a.a)) / max(o, .001), o); }
// The color of whoever sings in this place.
vec3 tone(vec2 p) {
	for (int k = 0; k < own_count; k++) {
		vec2 f = (p - own_rect[k].xy) / own_rect[k].zw;
		if (f.x >= 0. && f.y >= 0. && f.x < 1. && f.y < 1.) return own_tone[k];
	}
	return vec3(1.);
}
// How the edge faces: a push away from the letter.
vec2 slope(vec2 p) { vec2 e = vec2(.012 * em, 0.); return vec2(at(p - e) - at(p + e), at(p - e.yx) - at(p + e.yx)) / .024; }
// The side of a solid letter that goes `far` (em) into the picture: 1 where there is one, and how deep.
vec2 solid(vec2 p, vec2 far, float w) {
	for (int k = 1; k <= 14; k++) {
		float f = float(k) / 14.;
		if (at(p - far * f * em) + w > 0.) return vec2(1., f);
	}
	return vec2(0.);
}
// Round lamps on a grid, wherever the middle of one lies between two depths. 1 in the middle of a lamp.
float lamp(vec2 q, float size, float lo, float hi, out vec2 cell) {
	vec2 g = q / size;
	cell = vec2(0., floor(g.y));
	g.x += .5 * mod(cell.y, 2.);
	cell.x = floor(g.x);
	vec2 off = g - cell - .5;
	float there = at(p_of((cell + .5 - vec2(.5 * mod(cell.y, 2.), 0.)) * size));
	return there > lo && there < hi ? max(0., 1. - 2. * length(off)) : 0.;
}
// Splinters: how far a point is from the edge of its own one, and a number for that.
vec2 cells(vec2 q) {
	vec2 i = floor(q); float a = 9.; float b = 9.; float id = 0.;
	for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
		vec2 c = i + vec2(float(x), float(y));
		float r = length(c + vec2(h1(c + 1.7), h1(c + 9.1)) - q);
		if (r < a) { b = a; a = r; id = h1(c + 4.4); } else if (r < b) { b = r; }
	}
	return vec2(b - a, id);
}
// From 1 at the top of the capitals to 0 at their foot, in every row.
float high(vec2 q) { return clamp((.36 - (fract(q.y / pitch + rows * .5) - .5) * pitch) / .72, 0., 1.); }
"""
const PLAIN := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	vec4 c = vec4(mix(vec3(1.), vec3(1., .9, .25), hot * high(q)), cover(d));
	return over(c, vec4(.03, .02, .06, cover(d + .07)));
}
"""
const TAIL := """
void fragment() {
	vec2 p = card.xy + UV * card.zw;
	vec3 m = textureLod(letters, p / whole, 0.).rgb;
	float hot = clamp(m.b / max(m.g, 1e-6), 0., 1.);
	COLOR = chant(p, (p - mid) / em, deep(m.rg), hot);
	COLOR.a *= mix(.66, 1., hot) * (1. - leave);   // Glass, once it has been shouted.
}
"""
const FAR := """shader_type canvas_item;
render_mode unshaded;
varying float hot;
void vertex() { hot = COLOR.a; }
void fragment() {
	float d = min(0., 2. * texture(TEXTURE, UV).r - 1.);
	COLOR = vec4(0., 1., hot, d > -.98 ? exp(9. * d) : 0.);
}
"""
const NEAR := """shader_type canvas_item;
render_mode unshaded, blend_add;
void fragment() {
	COLOR = vec4(max(0., 2. * texture(TEXTURE, UV).r - 1.), 0., 0., 1.);
}
"""
const FINE := 0.5       ## The letters' map, in points of the screen.
const EARLY := 0.05     ## Seconds that an arrival takes. It is over on the beat.
const APART := 0.06     ## Seconds between the first letter of a word and the last, where they come in turn.
const LEAVE := 0.08
const BRIEF := 0.22     ## Bars (~1 beat) that a shout stays at least, if no other one pushes it out.
const LEAD := 0.92

var stage: Node
var calls := []          ## Each {words, from, to}, in bars.
var call = null          ## The one on the screen, or null.
var box := Rect2()       ## Where its letters belong, and
var now := Rect2()       ## where those that have come are now.
var solid := 0.0         ## How much of it there is to see.

var _map := SubViewport.new()
var _far := Control.new()
var _near := Control.new()
var _card := ColorRect.new()
var _glyphs := []        ## [letter, where, how hot] of this frame.
var _lay := {}
var _dress := {}         ## This theme's: look, font, move, size, room, lower.
var _dressed := ""
var _warm := 0

func _ready() -> void:
	layer = 50
	_map.transparent_bg = true
	_map.disable_3d = true
	_map.use_hdr_2d = true
	_map.render_target_update_mode = SubViewport.UPDATE_DISABLED
	add_child(_map)
	for pair in [[_far, FAR], [_near, NEAR]]:
		var look := ShaderMaterial.new()
		look.shader = Shader.new()
		look.shader.code = pair[1]
		pair[0].material = look
		pair[0].draw.connect(_print.bind(pair[0]))
		_map.add_child(pair[0])
	_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_card.visible = false
	add_child(_card)

func load_calls(message: Dictionary) -> void:
	calls.clear()
	for words in message.calls:
		var said := []
		for w in words:
			said.append({text = str(w[0]), from = float(w[1]), to = float(w[2])})
		calls.append({words = said, from = said[0].from, to = maxf(said[-1].to + 0.02, said[0].from + BRIEF)})
	for n in calls.size() - 1:
		calls[n].to = minf(calls[n].to, calls[n + 1].from)
	_learn()

func _process(_delta: float) -> void:
	if stage.theme_name != _dressed and stage.theme:
		_put_on()
	if not _dress:
		return
	var early: float = (EARLY + APART / 2) * stage.tempo
	call = null
	for it in calls:   # The next one pushes the last one out.
		if stage.rate > 0 and stage.bar >= it.from - early and stage.bar < it.to + LEAVE * stage.tempo:
			call = it
	_warm = maxi(0, _warm - 1)
	_card.visible = call != null or _warm > 0
	solid = 0.0
	if call:
		_place()
	if _card.visible:
		_paint()
	if call and stage.witness:
		stage.witness.heard(call, box, now, solid)

## What a theme wears for the crowd.
func _put_on() -> void:
	_dressed = stage.theme_name
	var path := "res://themes/%s/chant.gd" % _dressed
	var own: Dictionary = load(path).get_script_constant_map() if ResourceLoader.exists(path) else {}
	var name_: String = own.get("FACE", stage.theme.big_face)
	var letters := Letters.new(stage.theme.face(name_))
	if _dress:
		_dress.letters.queue_free()
	add_child(letters)
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = HEAD + own.get("PAINT", PLAIN) + TAIL
	_card.material = look
	_dress = {look = look, letters = letters, move = own.get("MOVE", "slam"), size = own.get("SIZE", 1.0), room = own.get("ROOM", 0.6), lower = own.get("LOWER", false), track = own.get("TRACK", 0.0)}
	_lay = {}
	_warm = 4   # So that nothing has to be compiled on the first beat.
	_learn()

func _learn() -> void:
	if _dress:
		for it in calls:
			for w in it.words:
				_dress.letters.learn(_text(w))

func _text(word: Dictionary) -> String:
	return word.text if _dress.lower else word.text.to_upper()

func _width(text: String, px: float) -> float:
	return (_dress.letters.font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 100).x / 100.0 + text.length() * _dress.track) * px

## The rows that let the type be largest.
func _fit(it: Dictionary) -> Dictionary:
	var room: Vector2 = stage.size * Vector2(0.88, 0.66)
	var widths: Array = it.words.map(func(w): return _width(_text(w), 1.0))
	var best := {px = 0.0}
	for cuts in 1 << (widths.size() - 1):   # A bit for each place where a row could end.
		var lines := [[]]
		for n in widths.size():
			lines[-1].append(n)
			if cuts >> n & 1:
				lines.append([])
		var wide := 0.0
		for row in lines:
			wide = maxf(wide, row.reduce(func(sum, n): return sum + widths[n], 0.0) + 0.24 * (row.size() - 1))
		var px := minf(minf(room.x / wide, room.y / (lines.size() * LEAD)), 0.44 * stage.size.y) * float(_dress.size)
		if px > best.px * 1.04:
			best = {px = px, lines = lines, wide = wide}
	var spots := []
	spots.resize(widths.size())
	for r in best.lines.size():
		var row: Array = best.lines[r]
		var x: float = -(row.reduce(func(sum, n): return sum + widths[n], 0.0) + 0.24 * (row.size() - 1)) / 2
		for n in row:
			spots[n] = Vector2(x + widths[n] / 2, (r - (best.lines.size() - 1) / 2.0) * LEAD)
			x += widths[n] + 0.24
	best.spots = spots
	best.widths = widths
	return best

func _place() -> void:
	if _lay.get("call") != call or _lay.whole != stage.size:
		_lay = _fit(call)
		_lay.call = call
		_lay.whole = stage.size
	var age: float = (stage.bar - call.from) / stage.tempo + EARLY
	var gone := clampf((stage.bar - call.to) / stage.tempo / LEAVE, 0, 1)
	var px: float = _lay.px
	var seed_ := roundi(call.from * 4)
	var font: Font = _dress.letters.font
	var rise: float = (font.get_ascent(100) - font.get_descent(100)) / 200.0
	var all := Transform2D(0, Vector2.ONE * (1.0 + 0.3 * gone * gone) * px * FINE, 0, stage.size * FINE / 2)
	_glyphs.clear()
	var hit := 0.0
	for n in call.words.size():
		var word: Dictionary = call.words[n]
		var since: float = (stage.bar - word.from) / stage.tempo
		var kick := exp(-since * 9.0) if since >= 0 else 0.0
		hit = maxf(hit, kick)
		if since < -EARLY - APART / 2:
			continue   # Each word comes as it is shouted.
		var hot := 1.0 if stage.bar < word.to else maxf(0.0, 1.0 - (stage.bar - word.to) / stage.tempo * 5.0)
		var text := _text(word)
		var here := Transform2D(0, _lay.spots[n])
		for k in text.length():
			var left := _width(text.substr(0, k), 1.0)
			var wide := _width(text.substr(0, k + 1), 1.0) - left
			var spot := Vector2(left + wide / 2 - _lay.widths[n] / 2, 0)
			var come := _arrive(since + EARLY, float(k) / text.length(), spot, seed_ + n)
			_glyphs.append([text[k], all * here * Transform2D(0, spot) * come * Transform2D(0, Vector2(-wide / 2, rise)), hot])
	var half := Vector2(_lay.wide, _lay.lines.size() * LEAD) * px / 2
	box = Rect2(stage.size / 2 - half, half * 2)
	now = Rect2(box.get_center(), Vector2.ZERO)
	for n in _glyphs.size():
		var there: Rect2 = _glyphs[n][1] * Rect2(0, -0.8, 0.8, 1.0)
		there = Rect2(there.position / FINE, there.size / FINE)
		now = now.merge(there) if n else there
	solid = clampf(age / EARLY, 0, 1) * (1.0 - gone)
	_lay.hit = hit
	_lay.age = age
	_lay.gone = gone
	_lay.seed = float(posmod(seed_, 97))

## How a letter comes to its place, `where` in its word, in em from the middle. `k` runs from 0 to 1
## through the word. All of it is in em and in seconds.
func _arrive(age: float, k: float, where: Vector2, seed_: int) -> Transform2D:
	var side := 1 if seed_ % 2 else -1
	var u := clampf(age / EARLY, 0.0, 1.0)
	var after := maxf(0.0, age - EARLY)
	var turn := age - APART * (k - 0.5)   # Where they come one after another, the middle one is on the beat.
	var ring := exp(-after * 9.0) * cos(after * 34.0)   # What is left of the blow.
	match _dress.move:
		"slam":     # Out of the lens and onto the glass.
			var big := lerpf(2.6, 1.0, u * u) if u < 1 else 1.0 - 0.10 * exp(-after * 11.0) * cos(after * 30.0)
			var lean := 0.035 * side
			return _about(where, Transform2D(lean, Vector2.ONE * big, 0, Vector2.ZERO))
		"drop":     # Letter by letter, from above.
			var late := maxf(0.0, turn)
			var fall := clampf(late / EARLY, 0, 1)
			var rest := maxf(0.0, late - EARLY)
			var squash := 0.22 * exp(-rest * 10.0) * cos(rest * 32.0) if fall >= 1 else -0.2
			return Transform2D(0, Vector2(1.0 + squash * 0.6, 1.0 - squash), 0, Vector2(0, -1.6 * (1.0 - fall * fall) + 0.36 * squash))
		"rise":     # Up out of the ground.
			var late := clampf(turn / (EARLY * 1.3), 0, 1)
			return Transform2D(0, Vector2(1, maxf(0.02, 1.0 - pow(1.0 - late, 3))), 0, Vector2(0, 0.36 * pow(1.0 - late, 3)))
		"stamp":    # Pressed on, a little askew, and dead still.
			return _about(where, Transform2D((0.05 if seed_ % 3 == 0 else 0.028) * side, Vector2.ONE * lerpf(1.5, 1.0, u), 0, Vector2.ZERO))
		"swing":    # A sign on two hooks.
			return _about(where + Vector2(0, 1.2), Transform2D(0.16 * side * exp(-age * 4.0) * cos(age * 11.0), Vector2.ZERO + Vector2.ONE * lerpf(0.7, 1.0, u), 0, Vector2.ZERO))
		"zoom":     # From far away.
			var big := lerpf(0.15, 1.0, 1.0 - pow(1.0 - u, 2)) if u < 1 else 1.0 + 0.14 * exp(-after * 8.0) * sin(after * 26.0)
			return _about(where, Transform2D(0, Vector2.ONE * big, 0, Vector2.ZERO))
		"spin":     # Each on its own heel.
			var late := clampf(turn / EARLY, 0, 1)
			return Transform2D(0, Vector2(maxf(0.03, absf(sin(late * PI * 1.5))) if late < 1 else 1.0, 1.0), 0, Vector2.ZERO)
		"type":     # One key after another.
			return Transform2D(0, Vector2.ONE * (1.0 if turn > EARLY * 0.8 else 0.0001), 0, Vector2.ZERO)
		"dance":    # In at once, and then never still.
			var hop := absf(sin(PI * (stage.beat + 0.4 * k)))
			return Transform2D(0.05 * sin(PI * stage.beat + k * 5.0), Vector2.ONE * lerpf(1.7, 1.0, u), 0, Vector2(0, -0.09 * hop))
		"wave":     # On the water.
			return Transform2D(0.05 * sin(stage.beat * PI + where.x * 1.6), Vector2.ONE * lerpf(0.4, 1.0, 1.0 - pow(1.0 - u, 2)), 0, Vector2(0, 0.05 * sin(stage.beat * PI + where.x * 1.6 + 1.0) + 0.3 * (1.0 - u)))
		"bend":     # Pulled out of a slit.
			return _about(where, Transform2D(0, Vector2(lerpf(1.9, 1.0, u) + 0.06 * ring, lerpf(0.06, 1.0, u) - 0.08 * ring), 0, Vector2.ZERO))
	return Transform2D.IDENTITY

## A move of the whole sheet, for one letter of it.
func _about(where: Vector2, move: Transform2D) -> Transform2D:
	return Transform2D(0, -where) * move * Transform2D(0, where)

func _print(canvas: Control) -> void:
	for it in _glyphs:
		_dress.letters.paint(canvas, it[0], it[1], Color(1, 1, 1, it[2]))

func _paint() -> void:
	var whole: Vector2 = stage.size
	_map.size = Vector2i(whole * FINE)
	_map.render_target_update_mode = SubViewport.UPDATE_ONCE
	_far.queue_redraw()
	_near.queue_redraw()
	if not call:   # Two points in a corner, to have the paint ready.
		_glyphs.clear()
		_card.position = Vector2.ZERO
		_card.size = Vector2(2, 2)
		_dress.look.set_shader_parameter("leave", 1.0)
		return
	var px: float = _lay.px
	var area := box.merge(now).grow(px * float(_dress.room)).intersection(Rect2(Vector2.ZERO, whole))
	_card.position = area.position
	_card.size = area.size
	var rects := []
	var tones := []
	for i in stage.theme.rects:
		var r: Rect2 = stage.theme.rects[i]
		var c: Color = stage.lanes[i].color
		rects.append(Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
		tones.append(Vector3(c.r, c.g, c.b))
	var count := rects.size()
	while rects.size() < 4:
		rects.append(Vector4(0, 0, 1, 1))
		tones.append(Vector3.ONE)
	for pair in [["letters", _map.get_texture()], ["whole", whole], ["card", Vector4(area.position.x, area.position.y, area.size.x, area.size.y)], ["em", px],
			["mid", whole / 2], ["pitch", LEAD], ["rows", float(_lay.lines.size())], ["reach", box.size / 2 / px], ["t", stage.clock], ["beat", stage.beat], ["age", _lay.age], ["hit", _lay.hit],
			["leave", 1.0 - solid], ["seed", _lay.seed], ["own_rect", rects], ["own_tone", tones], ["own_count", count]]:
		_dress.look.set_shader_parameter(pair[0], pair[1])
