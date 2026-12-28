extends "res://themes/office/frame.gd"
## The word processor. The lyrics are the headline of a letter, and singing selects them like a mouse that is pulled
## over the page. Below, the letter writes itself, and the helper stands on the edge of the window.

const Helper := preload("res://themes/office/helper.gd")
const RULER := 17
const LETTER := [
	"Dear neighbours, thank you for your note about Thursday.",
	"We have looked into the noise. It was the chorus.",
	"Enclosed: one (1) high note. It was found in the stairwell.",
	"Two people claim it. Neither can prove it.",
	"The committee has voted. The key stays where we can reach it.",
	"Action items: breathe before the singalong, not during it.",
	"Whoever borrowed the second tambourine, we can hear you.",
	"As per my last verse, there will be another verse.",
	"The fire exit is not a stage. The stage is not a fire exit.",
	"Yours in four-four time, the third floor",
]
const ODD := ["singalong", "tambourine", "neighbours", "stairwell"]   ## What the dictionary has never heard of.
const RINGS := """shader_type canvas_item;
uniform vec3 paper; uniform vec3 tint; uniform vec2 size; uniform vec2 mid; uniform float run; uniform float much; uniform float gap;
""" + Pen.STIPPLE + """
void fragment() {
	vec2 p = floor(UV * size);
	float d = length((p - mid) * vec2(1., 1.25));
	float wave = .5 + .5 * cos((d / gap - run) * 6.2832);
	float ink = smoothstep(.35, 1., wave) * much * exp(-d / size.x * 1.1);
	COLOR = vec4(mix(paper, tint, step(bayer(p), ink)), 1.);
}"""

var helper: Helper
var told := []             ## [eyebrows, eyes] while he talks, see tips.gd.
var _rings := ColorRect.new()
var _page: Node2D
var _letter: Node2D
var _typed := 0.0
var _shown := -1

func _init(stage_: Node, lane_: Lane) -> void:
	super(stage_, lane_)
	text = Lyrics.new(Type.outline("LiberationSerifBold"))
	helper = Helper.new(lane.color)
	var rings := ShaderMaterial.new()
	rings.shader = Shader.new()
	rings.shader.code = RINGS
	rings.set_shader_parameter("paper", _rgb(pen.paper))
	rings.set_shader_parameter("tint", _rgb(Color.WHITE.lerp(pen.tone, 0.34)))
	_rings.material = rings
	body.add_child(_rings)
	_page = layer(_draw_page)
	_letter = layer(_draw_letter)

func program() -> String: return "Falsetto Writer"
func paper_name() -> String: return "Apology.doc"
func badge() -> String: return "word"
func menus() -> Array: return ["File", "Edit", "View", "Insert", "Format", "Tools", "Verse", "Window", "Help"]
func tools() -> Array:
	if small:
		return ["new", "open", "save", "", "print", "spell", "", "cut", "copy", "paste", "", "bold", "italic", "under", "", "left", "center"]
	return ["new", "open", "save", "", "print", "spell", "", "cut", "copy", "paste", "", "undo", "", "chart", "mic", "", "zoom"]

func _tall() -> bool:
	return not small and home.size.y > 300

func inside(whole: Vector2) -> Rect2:
	var top := BORDER + TITLE + MENU + TOOLS * (2 if _tall() else 1) + 1
	var low := 20 if _tall() or small else 2
	return Rect2(BORDER, top, whole.x - 2 * BORDER, whole.y - top - low - BORDER)

func words_box() -> Rect2:
	var r := inside(home.size)
	var most := r.size.y - RULER - (0 if home.size.y < 300 and not small else 30 if small else 130)
	return Rect2(home.position + r.position + Vector2(8, RULER + 4), Vector2(r.size.x - 34, most - 4))

func look(line: Dictionary) -> Dictionary:
	var pair: Array = lane.role_colors(line.role)
	var dark: Color = pen.ink if pair.is_empty() else pair[0].darkened(0.75)
	return {base = dark, lit = Color.WHITE, rim = pen.paper, edge = 0.0, pop = 0.0, lift = 0.0,
		dot = pen.tone.darkened(0.25), dot_lit = pen.tone.darkened(0.1), dot_rim = pen.paper}

## The selection runs with the light, from the first word of a row, and the mouse with it.
func under_words(c: CanvasItem, alpha: float) -> void:
	var box := words_box()
	var most: int = stage.theme.type_size(lane.index)
	if stage.lens.bends(lane.index):   # Then the page under the letters has to stay clean.
		c.draw_rect(box, Color(pen.paper, alpha))
	for line in lane.shown:
		var lay := text.lay_out(line, lane, box, most)
		var top := text.top_of(line, lane, box, lay, most)
		var solid: float = alpha * Lyrics.presence(line, lane, stage)
		for n in lay.tracks.size():
			var first := INF
			for place in lay.places:
				if place.row == n:
					first = minf(first, place.x)
			var far: float = Lyrics.edge(lay.tracks[n], stage.bar)
			var y: float = top.y + n * lay.px * text.lead
			if far > first:
				var r := Rect2((top + Vector2(first - 3, 0)).x, y, far - first + 3, lay.px * text.lead).abs()
				c.draw_rect(Rect2(r.position.round(), r.size.round()), Color(pen.deep, solid))
			if far > first and stage.bar < lay.tracks[n].time[-1]:
				c.draw_rect(Rect2(roundf(top.x + far), roundf(y) + 1, 2, roundf(lay.px * text.lead) - 2), Color(pen.ink, solid))

func furnish(c: CanvasItem) -> void:
	var r := inside(size)
	if _tall():
		var y := BORDER + TITLE + MENU + TOOLS + 2.0
		pen.groove(c, BORDER, y - 3, size.x - 2 * BORDER)
		var x := BORDER + 4.0
		for it in [["Headline", 110], ["Liberation Serif", 150], ["48", 50]]:
			pen.field(c, Rect2(x, y + 1, it[1], 21), it[0])
			x += it[1] + 8
		for name_ in ["bold", "italic", "under", "", "left", "center", "", "sum"]:
			if x > size.x - 30:
				break
			if name_:
				pen.tool(c, name_, Vector2(x, y), name_ == "bold")
			x += 23.0 if name_ else 7.0
	if r.end.y < size.y - 10:
		_draw_status(c, r.end.y + 2)

func _draw_status(c: CanvasItem, y: float) -> void:
	var x := BORDER + 2.0
	for it in [["Page 1   Sec 1", 92], ["At 4.4\"  Ln 4", 84], ["Floor 3", 56]]:
		if x + it[1] > size.x - 100:
			break
		pen.edge(c, Rect2(x, y, it[1], 17), pen.shade, pen.white)
		pen.say(c, Vector2(x + 5, y + 3), it[0])
		x += it[1] + 3

func arrange() -> void:
	var well := Rect2(0, RULER, body.size.x - 16, body.size.y - RULER)
	_rings.position = well.position
	_rings.size = well.size
	for pair in [["size", well.size], ["mid", Vector2(well.size.x - 30, well.size.y - 20)], ["gap", 34.0 if small else 56.0]]:
		_rings.material.set_shader_parameter(pair[0], pair[1])
	_page.queue_redraw()
	_letter.queue_redraw()

func _draw_page(c: CanvasItem) -> void:
	var wide := body.size.x
	c.draw_rect(Rect2(0, 0, wide, RULER), pen.face)
	var r := Rect2(18, 3, wide - 40, 11)
	pen.well(c, r, pen.paper)
	for k in range(1, int(r.size.x / 12)):
		var x := r.position.x + k * 12
		if k % 8 == 0:
			pen.say(c, Vector2(x - 2, 4), str(k / 8))
		else:
			c.draw_rect(Rect2(x, 7 if k % 4 == 0 else 8, 1, 4 if k % 4 == 0 else 2), Color.BLACK)
	pen.scroll(c, Rect2(wide - 16, 0, 16, body.size.y), 0.3)
	pen.edge(c, Rect2(0, RULER - 1, wide - 16, body.size.y), Color.BLACK, pen.shade)

func work(delta: float) -> void:
	if lane.state == Lane.SING and stage.rate > 0:
		_typed += delta * stage.tempo * 26 * (0.6 + loud)
	var whole := int(_typed)
	if whole != _shown:
		_shown = whole
		_letter.queue_redraw()
	var run: float = floorf(stage.beat) + smoothstep(0.0, 0.45, fposmod(stage.beat, 1.0))
	_rings.material.set_shader_parameter("run", run * 0.5)
	_rings.material.set_shader_parameter("much", 0.12 + 0.30 * lane.heat + 0.75 * loud)
	var to := Vector2(-0.9, -0.5) if lane.heat > 0.5 else Vector2(sin(stage.clock * 0.7), 0.5 * sin(stage.clock * 0.43))
	helper.step(delta, told[0] if told else lane.heat * 0.6 + loud * 0.6, told[1] if told else to)

## Two lines of it, or as many as there is room for. The last one is still being written.
func _draw_letter(c: CanvasItem) -> void:
	var face := Type.outline("LiberationSerif")
	var px := 13 if small else 21
	var lead := int(px * 1.35)
	var top := words_box().end.y - home.position.y - body.position.y + 4 if open > 0.5 else RULER + 12.0
	var rows := maxi(1, int((body.size.y - top) / lead))
	var left := maxi(0, _shown)
	var n := 0
	while left > LETTER[n % LETTER.size()].length() + 6:
		left -= LETTER[n % LETTER.size()].length() + 6
		n += 1
	for k in range(maxi(0, n - rows + 1), n + 1):
		var said: String = LETTER[k % LETTER.size()]
		var done := said.left(left) if k == n else said
		var at := Vector2(14 if small else 30, top + (k - maxi(0, n - rows + 1)) * lead + px)
		c.draw_string(face, at, done, HORIZONTAL_ALIGNMENT_LEFT, -1, px, pen.ink)
		if done == said:   # The mark that ends a paragraph.
			c.draw_string(face, at + Vector2(_width(face, said, px) + 2, 0), "¶", HORIZONTAL_ALIGNMENT_LEFT, -1, px, pen.tone)
		for word in ODD:
			var from := done.find(word)
			if from >= 0:
				_squiggle(c, at + Vector2(_width(face, done.left(from), px), 3), _width(face, word, px))

static func _width(face: Font, what: String, px: int) -> float:
	return face.get_string_size(what, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x

func _squiggle(c: CanvasItem, at: Vector2, wide: float) -> void:
	for x in int(wide):
		c.draw_rect(Rect2(at + Vector2(x, absi(x % 4 - 2) - 1), Vector2.ONE), Color.RED)

func beat(_n: int) -> void:
	if lane.count > 0:
		helper.knock()
		helper.hop(70)
	elif lane.heat > 0.5:
		helper.hop(55)

func landed(mark: Dictionary) -> void:
	helper.hop([95, 110, 130, 210][mark.kind])
	_typed += 2

## The helper's height, and where he stands in the window.
func tall(window := size) -> float:
	return 0.86 if small else 1.05 if window.y < 300 else 2.3

func stand(window := size) -> Vector2:
	return Vector2(window.x - 34 * tall(window), window.y - 5).round()

func before(c: CanvasItem) -> void:
	helper.paint(c, stand(), tall(), fposmod(stage.clock, 3.7) < 0.12, 0.06 * sin(PI * stage.beat / 2) * lane.heat)
