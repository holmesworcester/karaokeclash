extends "res://core/theme.gd"
## Single toms: a dating app for every mic. All of them are cats, and every one is swiped right.

const Fx := preload("res://core/fx.gd")
const Deck := preload("res://themes/toms/deck.gd")
const Shelf := preload("res://themes/toms/shelf.gd")
const PRAISE := ["SAVAGE!", "ICONIC!", "FLAWLESS!", "UNBOTHERED!"]
const BACK := """shader_type canvas_item;
uniform float t; uniform float beat; uniform float pulse; uniform vec2 px; uniform vec4 cheer;
float heart(vec2 p) { p.x = abs(p.x); p.y += .55; return (p.y + p.x > 1. ? length(p - vec2(.25, .75)) - .3536 : min(length(p - vec2(0., 1.)), length(p - .5 * max(p.x + p.y, 0.)))* sign(p.x - p.y)); }
float paw(vec2 p) {
	float d = length(p * vec2(.95, 1.15) - vec2(0., .30)) - .34;
	p.x = abs(p.x);
	d = min(d, length((p - vec2(.17, -.38)) * vec2(1.25, 1.)) - .17);
	return min(d, length((p - vec2(.47, -.10)) * vec2(1.2, 1.)) - .155);
}
void fragment() {
	vec2 at = UV * px, mid = at, big = px;
	float glad = 0.;
	for (int k = 0; k < own_count; k++) {
		vec2 f = (at - own_rect[k].xy) / own_rect[k].zw;
		if (f.x >= 0. && f.y >= 0. && f.x < 1. && f.y < 1.) { mid = at - own_rect[k].xy - own_rect[k].zw * .5; big = own_rect[k].zw; glad = cheer[k]; }
	}
	vec2 p = mid / min(big.x, big.y);
	float away = length(p);
	// Warm behind the phone, and it breathes with the beat.
	float l = .58 - .30 * smoothstep(.1, 1.05, away) + .07 * pulse + .17 * glad;
	// Rings go out from it when somebody sings well.
	l += .10 * glad * smoothstep(.5, 1., sin(away * 26. - t * 9.));
	// Paws and hearts drift up the wall.
	vec2 g = mat2(vec2(.966, -.259), vec2(.259, .966)) * p * 5.2 + vec2(0., t * .22);
	vec2 cell = floor(g);
	vec2 q = (fract(g) - .5) * (2.7 - .35 * pulse * mod(cell.x + cell.y + floor(beat), 2.));
	float odd = mod(cell.x + cell.y, 2.);
	float d = odd < .5 ? paw(q) : heart(vec2(q.x, -q.y) * 1.05);
	float soft = 24. / min(big.x, big.y);
	l += (.13 + .12 * glad) * smoothstep(soft, -soft, d);
	l *= 1. - .35 * smoothstep(.43, .5, max(abs(mid.x / big.x), abs(mid.y / big.y)));
	vec3 c = vec3(l);
	COLOR = vec4(c, 1.);
}
"""

var fx := Fx.new()
var shelf := Shelf.new()
var decks := {}
var type_: Lyrics
var back: ShaderMaterial
var bits: Control
var _title_page: Control
var cheers := [0.0, 0.0, 0.0, 0.0]

func _ready() -> void:
	big_face = "ArchivoHeavy"
	own = .96
	type_ = Lyrics.new(face("Poppins"))
	fx.rng.seed = 7
	back = backdrop(BACK)
	var floor_ := CanvasLayer.new()
	floor_.name = "Decks"
	floor_.layer = 2
	add_child(floor_)
	bits = sheet(6, func(canvas: Control) -> void: fx.paint(canvas, ["text"]))
	_title_page = sheet(18, _title)
	words_on_top()

func _exit_tree() -> void:
	shelf.close()

func arranged() -> void:
	for i in decks.keys():
		if not rects.has(i):
			decks[i].queue_free()
			decks.erase(i)
	for i in rects:
		if not decks.has(i):
			var deck := Deck.new()
			deck.stage = stage
			deck.home = self
			deck.shelf = shelf
			deck.mic = i
			decks[i] = deck
			get_node("Decks").add_child(deck)
			deck.fit(rects[i])
			deck.start()
		decks[i].fit(rects[i])

func new_song() -> void:
	for deck in decks.values():
		deck.start()

## The next card for a mic. The card under an idle pile is anybody's: that mic gets another one when it wakes.
func pick(mic: int, holds: String) -> int:
	var shown := []
	var looked_at := []
	var waiting := []
	for i in decks:
		var deck: Deck = decks[i]
		for it in deck.outs + [deck.now] + ([] if deck.idle or i == mic else [deck.next]):
			if it and it.photo >= 0:
				shown.append(it.photo)
		if deck.now and deck.now.photo >= 0:
			looked_at.append(deck.now.photo)
		if i == mic:
			waiting.append_array(deck.outs.map(func(it): return it.photo))
		elif deck.next and not deck.idle:
			waiting.append(deck.next.photo)
	return shelf.deal(shown, looked_at, waiting, holds)

func tick(delta: float) -> void:
	fx.step(delta)
	for i in decks:
		decks[i].tick(delta)
		cheers[i] = lerpf(cheers[i], stage.lanes[i].cheer, 1.0 - exp(-delta * 14))
	color_in()
	var by_window := Vector4.ZERO
	var k := 0
	for i in rects:
		by_window[k] = cheers[i]
		k += 1
	for pair in [["t", stage.clock], ["beat", stage.beat], ["pulse", stage.pulse], ["px", stage.size], ["cheer", by_window]]:
		back.set_shader_parameter(pair[0], pair[1])
	bits.queue_redraw()
	_title_page.queue_redraw()
	paint_page()

func landed(lane: Lane, mark: Dictionary) -> void:
	if not decks.has(lane.index):
		return
	var deck: Deck = decks[lane.index]
	deck.landed(mark)
	if mark.kind == 3 and stage.callouts:
		hush(lane.index)
		fx.add("text", rects[lane.index].position + deck.middle + Vector2(0, -.40 * deck.tall), Color.WHITE, deck.tall * .11, 1.1,
			{text = PRAISE[fx.rng.randi() % PRAISE.size()], look = _praise, lane = lane.index})

func _praise(canvas: CanvasItem, text: String, at: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	type_.say(canvas, text, at, px, Color(color, alpha), Color(.08, .02, .06, alpha), px / 4, Vector2.ONE * scale, -.06)

func box(i: int) -> Rect2:
	var r: Rect2 = rects[i]
	return Rect2(r.position.x + r.size.x * .04, r.position.y + r.size.y * .62, r.size.x * .92, r.size.y * .345)

func target(i: int) -> Vector2:
	return box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var spot = type_.spot(i, id)
	return spot if spot != null else target(i)

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane: Lane = stage.lanes[i]
	if alpha <= 0 or lane.shown.is_empty():
		return
	var room := box(i)
	var up := 0.0
	for line in lane.shown:
		up = maxf(up, Lyrics.presence(line, lane, stage, true))
	_shade(canvas, room, up * alpha)
	var tone := lane.color
	type_.read(canvas, lane, stage, room, int(minf(rects[i].size.y * .118, rects[i].size.x * .085)), func(line: Dictionary) -> Dictionary:
		var own_ := lane.role_colors(line.role)
		var base: Color = own_[0] if own_ else Color(1, .98, .96)
		var lit: Color = own_[1] if own_ else tone.lerp(Color.WHITE, .12)
		return {base = base, lit = lit, rim = Color(.05, .01, .04), edge = .22, shade = Color(0, 0, 0, .6), drop = Vector2(.0, .06), pop = .14, lift = .08, tilt = .03, flash = .7}, alpha)

## One soft cloud, dark where the words are and with no edge that anybody could see.
func _shade(canvas: Control, room: Rect2, much: float) -> void:
	var r := room.grow_individual(room.size.x * .04, room.size.y * .30, room.size.x * .04, room.size.y * .12)
	var deep := Color(.05, .01, .04, .62 * much)
	var none := Color(deep, 0)
	var y := [r.position.y, r.position.y + r.size.y * .34, r.end.y]
	var x := [r.position.x, r.position.x + r.size.x * .16, r.end.x - r.size.x * .16, r.end.x]
	for a in 3:
		for b in 2:
			var tones := PackedColorArray()
			for corner in [[a, b], [a + 1, b], [a + 1, b + 1], [a, b + 1]]:
				tones.append(deep if corner[0] in [1, 2] and corner[1] > 0 else none)
			canvas.draw_polygon(PackedVector2Array([Vector2(x[a], y[b]), Vector2(x[a + 1], y[b]), Vector2(x[a + 1], y[b + 1]), Vector2(x[a], y[b + 1])]), tones)

## The song introduces itself like everybody else here.
func _title(canvas: Control) -> void:
	var show := title_card()
	if show <= 0:
		return
	var s: Vector2 = stage.size
	canvas.draw_rect(Rect2(Vector2.ZERO, s), Color(.05, .01, .04, .35 * show))
	var wide := s.x * .84
	var title: String = stage.song.title
	var px := int(minf(s.y * .17, s.y * .17 * wide / maxf(1, type_.width(title, int(s.y * .17)))))
	type_.say(canvas, title, Vector2(s.x / 2, s.y * .44), px, Color(1, 1, 1, show), Color(.05, .01, .04, show), px / 5)
	if stage.song.artist:
		var small := int(s.y * .065)
		type_.say(canvas, stage.song.artist, Vector2(s.x / 2, s.y * .44 + px * .95), small, Color(1, .9, .93, show), Color(.05, .01, .04, show), small / 4)
