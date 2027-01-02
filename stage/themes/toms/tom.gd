extends Control
## One tom in his photo: a paper doll on springs. Everything is in heights of the card, from its middle.

const Shelf := preload("res://themes/toms/shelf.gd")
const FALL := 3.4            ## Gravity, in card heights a second squared.
const STAYS := ["sink", "wheel", "bag", "grill", "bill", "thumb", "counter", "desk", "nip", "dash", "haze", "leaf"]   ## What is left in the photo when he falls out of it.
const SHAPE := """shader_type canvas_item;
render_mode unshaded, skip_vertex_transform;
uniform mat3 card; uniform vec2 origin; uniform vec2 shift; uniform vec2 feet; uniform vec2 neck;
uniform float slide; uniform float lean; uniform float bend; uniform float tall; uniform float nod; uniform float wall; uniform float open; uniform float light; uniform float show;
varying vec2 here; varying float loose;
vec2 turn(vec2 p, vec2 at, float a) { p -= at; return at + vec2(p.x * cos(a) - p.y * sin(a), p.x * sin(a) + p.y * cos(a)); }
void vertex() {
	vec2 p = (MODEL_MATRIX * vec4(VERTEX, 0., 1.)).xy - origin;
	float head = COLOR.r, body = COLOR.g;
	loose = COLOR.b;
	p = mix(p, turn(p, neck, nod), head);
	vec2 q = p;
	float up = max(0., feet.y - q.y);
	q.y = feet.y - (feet.y - q.y) * tall; q.x = feet.x + (q.x - feet.x) / sqrt(tall);
	q.x += bend * up * up;
	q = turn(q, feet, lean) + vec2(slide, 0.);
	// Against the edge of the photo he flattens out.
	float edge = -.22, over = edge - q.x;
	if (over > 0.) q = mix(q, vec2(edge - .21 * (1. - exp(-over / .21)), q.y + (q.y + .05) * .28 * min(over, .5)), wall);
	p = mix(p, q, body);
	p += shift;
	here = p;
	VERTEX = origin + (card * vec3(p, 1.)).xy;
	COLOR = vec4(1.);
}
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	vec2 d = abs(here) - vec2(.45, .5) + .035;
	float in_ = length(max(d, 0.)) + min(max(d.x, d.y), 0.) - .035;
	c.a *= mix(clamp(.5 - in_ / max(fwidth(in_), .0001), 0., 1.), 1., max(open, loose)) * show;
	c.rgb *= 1. + light;
	COLOR = c;
}
"""

static var _shader: Shader

var shelf: Shelf
var photo := -1
var pictures := {}
var stage: Node
var look := ShaderMaterial.new()
var stays := Control.new()
var still := ShaderMaterial.new()
var seed_ := 0.0
var slide := Vector2.ZERO      ## Each one is where it is and how fast it goes.
var lean := Vector2.ZERO
var bend := Vector2.ZERO
var nod := Vector2.ZERO
var tall := Vector2(1, 0)
var tail := Vector2.ZERO
var lean_to := 0.0
var wall := 0.0
var open := 0.0
var shock := 0.0               ## Seconds that he still looks shocked.
var bag := -1.0                ## Seconds since the airbag went off.
var thrown := {}               ## Layer -> {at, go, turn, spin}: what has left him.
var away := Transform2D.IDENTITY   ## Where he is in the window once he has left his photo.
var out := false
var go := Vector2.ZERO
var spin := 0.0
var wait := 0.0
var age := 0.0

func _init() -> void:
	set_anchors_preset(PRESET_FULL_RECT)
	mouse_filter = MOUSE_FILTER_IGNORE
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	if not _shader:
		_shader = Shader.new()
		_shader.code = SHAPE
	look.shader = _shader
	material = look
	still.shader = _shader
	stays.material = still
	stays.set_anchors_preset(PRESET_FULL_RECT)
	stays.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(stays)
	draw.connect(_paint.bind(self, false))
	stays.draw.connect(_paint.bind(stays, true))

func sit(shelf_: Shelf, stage_: Node, n: int) -> void:
	shelf = shelf_
	stage = stage_
	photo = n
	pictures = shelf.take(n)
	seed_ = fmod(n * 2.399, 1.0) + n
	slide = Vector2.ZERO
	lean = Vector2.ZERO
	bend = Vector2.ZERO
	nod = Vector2.ZERO
	tall = Vector2(1, 0)
	tail = Vector2.ZERO
	thrown.clear()
	out = false
	lean_to = 0
	wall = 0
	open = 0
	shock = 0
	bag = -1
	wait = 0
	age = 0
	visible = true
	var it_: Dictionary = shelf.photos[n]
	for it in [look, still]:       # A camera that was held badly has him somewhere else.
		it.set_shader_parameter("feet", Shelf.spot(it_.get("feet", [0, .30])))
		it.set_shader_parameter("neck", Shelf.spot(it_.get("neck", [0, -.076])))

static func _spring(it: Vector2, to: float, stiff: float, damp: float, dt: float) -> Vector2:
	it.y += ((to - it.x) * stiff - it.y * damp) * dt
	it.x += it.y * dt
	return it

func tick(delta: float) -> void:
	age += delta
	shock = maxf(0, shock - delta)
	if bag >= 0:
		bag += delta
	for step in 2:
		var dt := minf(delta, .05) / 2
		slide = _spring(slide, 0, 60, 6.5, dt)
		lean = _spring(lean, lean_to, 95, 6.0, dt)
		bend = _spring(bend, 0, 150, 7.0, dt)
		nod = _spring(nod, -lean.x * .3, 130, 6.0, dt)
		tall = _spring(tall, 1, 260, 9.0, dt)
		tail = _spring(tail, 0, 70, 3.5, dt)
		tall.x = clampf(tall.x, .55, 1.5)
		lean.x = clampf(lean.x, -1.5, 1.5)
		if out:
			wait -= dt
			if wait <= 0:
				go.y += FALL * size.y * dt
				away.origin += go * dt
				away = Transform2D(away.get_rotation() + spin * dt, away.get_scale(), 0, away.origin)
		for it in thrown.values():
			it.go.y += FALL * dt
			it.at += it.go * dt
			it.turn += it.spin * dt

## A shove, in the photo's own terms: below 0 is what a swipe to the right does to him.
func shove(hard: float) -> void:
	slide.y += 1.5 * hard
	lean.y += 5.5 * hard
	bend.y += 9.0 * hard
	nod.y += 9.0 * hard
	tail.y -= 12.0 * hard

func hop(much: float) -> void:
	tall.y += 3.2 * much
	nod.y += 2.0 * much * (1 if int(seed_ * 7 + age * 3) % 2 else -1)
	tail.y += 4.0 * much

## Whatever he holds or wears goes its own way.
func fling(hard: float) -> void:
	var n := 0
	for part in shelf.photos[photo].parts:
		if part.loose and not thrown.has(part.name):
			var way := -1.0 if n % 2 else .5
			thrown[part.name] = {at = Vector2.ZERO, go = Vector2((-.55 + .5 * way) * hard, -1.25 - .25 * n), turn = 0.0, spin = (-7.0 + 11.0 * (n % 2)) * hard}
			n += 1

## He leaves the photo, which goes on without him.
func drop(card: Transform2D, go_: Vector2, spin_: float, wait_ := 0.0) -> void:
	out = true
	away = card
	go = go_ * size.y
	spin = spin_
	wait = wait_

func gone() -> bool:
	return out and away.origin.y > size.y * 1.9

func place(card: Transform2D, shift: Vector2, light: float, show_: float) -> void:
	for pair in [[look, away if out else card], [still, card]]:
		var it: Transform2D = pair[1]
		pair[0].set_shader_parameter("card", Basis(Vector3(it.x.x, it.x.y, 0), Vector3(it.y.x, it.y.y, 0), Vector3(it.origin.x, it.origin.y, 1)))
		pair[0].set_shader_parameter("origin", global_position)
		pair[0].set_shader_parameter("shift", shift)
		pair[0].set_shader_parameter("light", light)
		pair[0].set_shader_parameter("show", show_)
	still.set_shader_parameter("tall", 1.0)
	for pair in [["slide", slide.x], ["lean", lean.x], ["bend", bend.x], ["tall", tall.x + .006 * sin(age * 2.1 + seed_)], ["nod", nod.x + .018 * sin(age * .9 + seed_ * 3)],
			["wall", wall], ["open", 1.0 if out else open]]:
		look.set_shader_parameter(pair[0], pair[1])
	queue_redraw()
	stays.queue_redraw()

func face() -> String:
	if shock > 0:
		return "shock"
	var blink := fmod(age + seed_ * 1.7, 3.1 + fmod(seed_, 1.0) * 2)
	if blink < .13:
		return "blink"
	return "side" if fmod(age * .31 + seed_ * .37, 1.0) > .74 else "calm"

static func _about(at: Vector2, turn: float, grow := Vector2.ONE, move := Vector2.ZERO) -> Transform2D:
	return Transform2D(0, at + move) * Transform2D(turn, grow, 0, Vector2.ZERO) * Transform2D(0, -at)

## What a layer does all day, living as it does in a living photo.
func _move(part: Dictionary) -> Transform2D:
	var t := age + seed_
	var beat: float = stage.beat
	match part.move:
		"wag":
			return _about(part.at, .16 * sin(beat * PI) + tail.x * .5)
		"flop":   # It is not dead yet.
			var fit := maxf(0, sin(t * 1.1)) * maxf(0, sin(t * .37 + 1)) + minf(1, absf(slide.y))
			return _about(part.at, .11 * fit * sin(t * 31), Vector2.ONE, Vector2(0, -.012 * fit * absf(sin(t * 31))))
		"tip":
			return _about(part.at, .07 * sin(t * 1.3) + nod.x * .8)
		"sway":
			return _about(part.at, .022 * sin(beat * PI / 2 + part.at.x * 9) + lean.x * .55 + bend.x * .15, Vector2(1, 1 + .5 * (tall.x - 1)), Vector2(slide.x * .6, 0))
		"flutter":
			return _about(part.at, .05 * sin(t * 5), Vector2(1 + .05 * sin(t * 9), 1))
		"rumble":
			return _about(part.at, .004 * sin(t * 47) + lean.x * .12, Vector2.ONE, Vector2(slide.x * .35, .003 * sin(t * 53)))
		"strum":
			return _about(part.at, .02 * sin(beat * TAU), Vector2.ONE, Vector2(0, .004 * sin(beat * TAU)))
		"lift":
			return Transform2D(0, Vector2(0, -.075 * pow(.5 - .5 * cos(beat * PI / 2), 1.5)))
		"pump":
			var squeeze := pow(.5 + .5 * sin(beat * PI), 3)
			return _about(part.at, -.05 * squeeze, Vector2.ONE * (1 + .05 * squeeze))
		"swing":
			return _about(part.at, .10 * sin(t * 1.2) + bend.x * .5)
		"fan":
			return _about(part.at, .09 * sin(t * 7) * signf(part.at.x), Vector2(1 + .05 * sin(t * 7), 1))
		"wind":
			return _about(part.at, .035 * sin(t * 17) + .03 * sin(t * 2.3), Vector2.ONE, Vector2(0, .012 * sin(t * 1.9)))
		"rock":
			return _about(part.at, .10 * sin(t * 1.1) + slide.x)
		"bounce":
			return _about(part.at, .04 * sin(beat * PI), Vector2.ONE, Vector2(0, -.018 * absf(sin(beat * PI))))
		"breathe":
			return _about(part.at, lean.x * .15, Vector2(1, 1 + .02 * sin(t * 1.5)), Vector2(slide.x * .4, 0))
		"pant":
			return _about(part.at, .03 * sin(beat * PI) + lean.x * .5, Vector2(1, 1 + .012 * sin(t * 22)), Vector2(slide.x * .7, -.006 * absf(sin(t * 11))))
		"snore":
			var up := fmod(t * .35, 1.0)
			return _about(part.at, .1 * sin(t * 2), Vector2.ONE * (.6 + .5 * up), Vector2(.02 * sin(t * 3), .05 - .12 * up))
		"peek":
			return _about(part.at, .05 * sin(t * .8), Vector2.ONE, Vector2(.03 * sin(t * .8) + slide.x * .8, 0))
		"twirl":      # Wax gives a little, and springs back.
			return _about(part.at, .05 * sin(beat * PI) + nod.x * .5, Vector2(1 + .05 * sin(beat * TAU) - .9 * (tall.x - 1), 1 + 1.4 * (tall.x - 1)))
		"shake":
			var hard := pow(.5 + .5 * sin(beat * PI), 2)
			return _about(part.at, .07 * sin(t * 34) * hard, Vector2.ONE, Vector2(0, -.016 * absf(sin(t * 34)) * hard))
		"doff":       # Every other bar. Both the hat and the paw on its brim.
			return _about(part.at, -.26 * pow(maxf(0, sin(beat * PI / 4)), 8))
		"topple":     # Nothing holds it once he lets go.
			return _about(part.at, .012 * sin(t * 1.4) + lean.x * .9 + slide.x * 1.4)
		"flap":
			return _about(part.at, lean.x * .3, Vector2(1 - .10 * pow(.5 + .5 * sin(beat * PI), 2), 1 + .03 * sin(beat * PI)), Vector2(slide.x * .5, 0))
		"spin":
			return _about(part.at, t * 27)
		"chew":
			return _about(part.at, .025 * sin(beat * PI / 2) + lean.x * .35, Vector2(1, 1 + .006 * sin(t * 11)), Vector2(slide.x * .6, 0))
		"puff":       # It gets larger when somebody annoys it.
			return _about(part.at, .05 * sin(t * 2), Vector2.ONE * (1 + .03 * sin(beat * PI) + minf(.35, absf(lean.x) * .6)))
		"munch":
			return Transform2D(0, Vector2(0, -.02 * absf(sin(t * 2.4))))
		"preach":
			return Transform2D(0, Vector2(0, -.02 * absf(sin(beat * PI / 2))))
		"slow":
			return _about(part.at, .12 * sin(t * .8) + tail.x * .5)
		"haze":
			return _about(part.at, .05 * sin(t * .4), Vector2(1.06 + .06 * sin(t * .5), 1 + .05 * sin(t * .7)), Vector2(.04 * sin(t * .33), .015 * sin(t * .6)))
		"twitch":     # It is in the way, and it stays there.
			return _about(part.at, .06 * sin(t * .9) + lean.x * .25, Vector2.ONE * (1 + .02 * sin(t * 1.7)), Vector2(.02 * sin(t * .7) - slide.x * .3, 0))
		"gleam", "flash", "smoke":
			return _about(part.at, .015 * sin(t * 1.7))
	if part.on == "dog":
		return Transform2D(0, Vector2(slide.x * .6, 0)) * _about(part.at, lean.x * .3)
	if part.on == "big":
		return Transform2D(0, Vector2(slide.x * .4, 0))
	if part.on == "pro":
		return Transform2D(0, Vector2(slide.x * .6, 0))
	return Transform2D.IDENTITY

func _paint(on: Control, left: bool) -> void:
	if photo < 0:
		return
	RenderingServer.canvas_item_set_custom_rect(on.get_canvas_item(), true, Rect2(Vector2.ZERO, size))
	var now := face()
	for part in shelf.photos[photo].parts:
		if (part.name in STAYS) != left:
			continue
		var which: String = now if part.art.has(now) else "calm"
		var art: Texture2D = pictures[part.art.calm[0]]
		if part.move == "burst":    # Only when he crashes.
			if bag >= 0:
				var big := 1.0 - exp(-bag * 22.0) * cos(bag * 30.0)
				on.draw_mesh(part.solid.calm, art, _about(part.at, 0, Vector2.ONE * maxf(.02, big)))
			continue
		if part.move in ["rain", "drift"]:     # One bill, or one leaf, is a layer for a whole storm of them.
			var t := age if part.move == "rain" else age * .45
			for k in 9:
				var fall := fmod(t * (.20 + .05 * (k % 3)) + k * .37, 1.0)
				on.draw_mesh(part.solid.calm, art, Transform2D(t * (1.1 - .5 * (k % 4)) + k, Vector2(.9 * cos(t * 2.2 + k), .9), 0, Vector2(-.42 + .105 * k + .03 * sin(t * 2 + k), -.65 + 1.3 * fall)))
			continue
		if thrown.has(part.name):
			var it: Dictionary = thrown[part.name]
			on.draw_mesh(part.free, art, _about(part.at, it.turn, Vector2.ONE, it.at))
			continue
		var at := _move(part)
		on.draw_mesh(part.solid.calm, art, at)
		if which != "calm":         # Another face is only what changes in it.
			on.draw_mesh(part.solid[which], pictures[part.art[which][0]], at)
