extends Node2D
## The crowd's words, built of machine parts that work on the beat. It hangs in the crowd's own sheet, on top of its paint,
## and puts a drawn letter wherever the crowd has one. See LETTERS.md.

const HOME := "res://themes/mammoths/"
const UNIT := 0.007       ## A hundredth of a capital, in em. The font for the crowd is made for it.
const GLASS := 0.66       ## What is left of a word that has been shouted, as in core/crowd.gd.
const MARKS := {"´": ["acute", "ÁÉÍÓÚÝ", "AEIOUY"], "`": ["grave", "ÀÈÌÒÙ", "AEIOU"], "^": ["hat", "ÂÊÎÔÛ", "AEIOU"], "¨": ["dots", "ÄËÏÖÜŸ", "AEIOUY"],
	"~": ["wave", "ÃÑÕ", "ANO"], "°": ["ring", "Å", "A"], "¸": ["tail", "Ç", "C"]}

static var picture: ImageTexture
static var book := {}     ## Letter -> {wide, room, halo, parts}. A piece is [x, y, w, h in the picture, left, top, points per unit].

var stage: Node
var _sheets: Array[CanvasGroup] = []   ## One for each word, so that it can fade as a whole.
var _words := []          ## [[drawing, transform, color], ...] for each of them.

func _init(stage_: Node) -> void:
	stage = stage_
	if not book:
		var it := Image.load_from_file(ProjectSettings.globalize_path(HOME + "art/letters.webp"))
		it.generate_mipmaps()
		picture = ImageTexture.create_from_image(it)
		book = JSON.parse_string(FileAccess.get_file_as_string(HOME + "art/letters.json"))
	material = ShaderMaterial.new()
	material.shader = load(HOME + "letters.gdshader")
	texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS

## The crowd has laid out its letters just before this, because this is its child.
func _process(_delta: float) -> void:
	_words.clear()
	if stage.crowd.call:
		_read()
	while _sheets.size() < _words.size():
		var sheet := CanvasGroup.new()
		var pen := Node2D.new()
		pen.material = material
		pen.draw.connect(_draw_word.bind(pen, _sheets.size()))
		sheet.add_child(pen)
		add_child(sheet)
		_sheets.append(sheet)
	for n in _sheets.size():
		_sheets[n].visible = n < _words.size()
		if _sheets[n].visible:
			_sheets[n].self_modulate.a = lerpf(GLASS, 1.0, _words[n].hot) * stage.crowd.solid
			_sheets[n].get_child(0).queue_redraw()

func _read() -> void:
	var crowd = stage.crowd
	var glyphs: Array = crowd._glyphs
	var seen := {}
	var k := 0
	for word in crowd.call.words:
		var letters := []
		for c in crowd._text(word):
			if k >= glyphs.size():
				break
			var name_: String = c
			var mark := ""
			for it in MARKS.values():
				var at: int = it[1].find(c)
				if at >= 0:
					name_ = it[2][at]
					mark = it[0]
			if name_ == "’":
				name_ = "'"
			if book.has(name_):
				var often: int = seen.get(name_, 0)
				seen[name_] = often + 1
				var slot: Dictionary = book[name_]
				var drawn: Dictionary = book[name_ + "2"] if often % 2 and book.has(name_ + "2") else slot
				# From units of the drawing, which stands on y = 100, to points of the screen.
				var there: Transform2D = Transform2D(0, Vector2.ONE / crowd.FINE, 0, Vector2.ZERO) * glyphs[k][1] * Transform2D(0, Vector2.ONE * UNIT, 0, Vector2.ZERO)
				var tone: Color = stage.lanes[k % 4].color
				letters.append([drawn, there * Transform2D(0, Vector2(slot.room[0] + (slot.wide - drawn.wide) / 2, -100)), tone])
				if mark:
					letters.append([book[mark], there * Transform2D(0, Vector2(slot.room[0] + slot.wide / 2, -100)), tone])
			k += 1
		if letters:
			_words.append({letters = letters, hot = glyphs[k - 1][2]})

func _draw_word(pen: Node2D, n: int) -> void:
	if n >= _words.size():
		return
	for it in _words[n].letters:
		_put(pen, it[0].halo, it[1], Color.WHITE)
	for it in _words[n].letters:
		for part in it[0].parts:
			for where in moved(part, stage.beat):
				_put(pen, part[0], it[1] * where[0], Color(it[2], where[1]))

func _put(pen: Node2D, s: Array, where: Transform2D, tone: Color) -> void:
	pen.draw_set_transform_matrix(where)
	pen.draw_texture_rect_region(picture, Rect2(s[4], s[5], s[2] / s[6], s[3] / s[6]), Rect2(s[0], s[1], s[2], s[3]), tone)

# --- How the parts move. `b` is the time in beats.

## From one beat to the next in a quick step that starts on the beat.
static func step(b: float) -> float:
	return floorf(b) + 1 - pow(1 - minf(1, fposmod(b, 1) / 0.4), 3)

## 1 on the beat, with a short run-up, and gone before the next one.
static func pulse(b: float) -> float:
	var f := fposmod(b, 1)
	return exp(-4 * f) if f < 0.85 else lerpf(exp(-3.4), 1, (f - 0.85) / 0.15)

## The pivot comes to `at`, and the part is turned about it.
static func about(at: Vector2, pivot: Vector2, turn := 0.0, size := Vector2.ONE) -> Transform2D:
	return Transform2D(turn, size, 0, at) * Transform2D(0, -pivot)

## Where a part is now, and how much of it there is. A link of a chain is in many places.
static func moved(part: Array, b: float) -> Array:
	var p := Vector2(part[1][0], part[1][1])
	if part.size() < 3:
		return [[Transform2D.IDENTITY, 1.0]]
	var much = part[3]
	var t: float = b * part[4] + part[5]
	var f := fposmod(b, 1)
	match part[2]:
		"turn":
			return [[about(p, p, TAU * much * step(b)), 1.0]]
		"slide":
			return [[about(p + Vector2(much[0], much[1]) * pow(0.5 + 0.5 * cos(TAU * t), 1.5), p), 1.0]]
		"rock":
			return [[about(p, p, deg_to_rad(much) * cos(PI * b)), 1.0]]
		"crank":      # Seen from the side.
			var c := cos(PI * step(b))
			return [[about(p, p, 0, Vector2(1, maxf(0.2, absf(c)) * signf(c))), 1.0]]
		"walk":       # A small wheel inside a large one: its middle, and how often it turns for one round.
			var a := deg_to_rad(62) * cos(PI * b)
			var mid := Vector2(much[0], much[1])
			return [[about(mid + (p - mid).rotated(a), p, -much[2] * a), 1.0]]
		"sails":      # Shorter while they turn, so that they stay in their square.
			var a := PI / 2 * step(b)
			return [[about(p, p, a, Vector2.ONE * sqrt(0.5) / maxf(absf(cos(a + PI / 4)), absf(sin(a + PI / 4)))), 1.0]]
		"hop":        # A ball that jumps up its slope and is back on the beat.
			return [[about(p - Vector2(much[0], much[1]) * 4 * f * (1 - f), p), 1.0]]
		"puff":
			return [[about(p + Vector2(much[0], much[1]) * f, p, 0, Vector2.ONE * (0.35 + 0.75 * sqrt(f))), 1 - f * f]]
		"drip":       # A drop grows for a beat, and falls in the next.
			var u := fposmod(b, 2)
			if u < 1:
				return [[about(p, p, 0, Vector2.ONE * maxf(u, 0.01)), 1.0]]
			return [[about(p + Vector2(0, much * pow(u - 1, 2)), p), 1 - maxf(0, (u - 1.6) / 0.4)]]
		"needle":
			return [[about(p, p, deg_to_rad(lerpf(much[0], much[1], pulse(b)))), 1.0]]
		"rattle":
			var k: float = much * exp(-3 * f)
			return [[about(p + Vector2(k * sin(29 * b), -absf(k * sin(23 * b))), p, 0.08 * exp(-3 * f) * sin(31 * b)), 1.0]]
		"squash":
			var k: float = much * pulse(b)
			return [[about(p, p, 0, Vector2(1 + 0.6 * k, 1 - k)), 1.0]]
	# A chain: half of its straight side, the radius of its ends, how many links, and which one is first.
	var all := []
	for k in int(much[2]):
		all.append([track((k + much[3] + step(b)) / much[2], much[0], much[1]).translated(p) * Transform2D(0, -p), 1.0])
	return all

## A place on a loop with two straight sides, turned the way that it goes there. `u` runs from 0 to 1.
static func track(u: float, half: float, r: float) -> Transform2D:
	var d := fposmod(u, 1) * (4 * half + TAU * r)
	var second := d >= 2 * half + PI * r     # The other half is the same, turned round.
	d = fposmod(d, 2 * half + PI * r)
	var it := Transform2D(PI / 2, Vector2(r, d - half))
	if d >= 2 * half:
		var a := (d - 2 * half) / r
		it = Transform2D(a + PI / 2, Vector2(0, half) + Vector2.from_angle(a) * r)
	return Transform2D(PI, Vector2.ZERO) * it if second else it
