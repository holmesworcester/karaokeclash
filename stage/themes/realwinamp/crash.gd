extends Control
## A long rest: the desktop halts and says so, as machines did, and starts again well before the next entry. All of
## it follows from the song (see `plan`), so a seek or a loop needs no care, and no word is ever covered.

const QUIET := 5.0      ## Seconds of rest before it, and
const LEAST := 7.0      ## the shortest time that is worth it.
const START := 4.0      ## Seconds that the machine takes to come back.
const AHEAD := 2.0      ## Eight beats before the entry, in bars, the desktop is there again at the latest.
const TEXT := "Nobody is singing into this microphone at the moment.

SINGER_NOT_REQUIRED_IN_THIS_VERSE

If this is the first time that you see this screen,
drink some water. Do not hum, humming is logged.

*** LARYNX.SYS at rest since bar %d, temperature normal"
const LETTER := Vector2(16, 32)
const ROW := 38.0       ## From one row of letters to the next.
const CORNER := Vector2(30, 48)
const CHECKS := ["Looking for a microphone ....... 1 found", "Looking for a singer ........... 1 found", "Looking for the next line ...... found"]

static var _letters: ImageTexture = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/realwinamp/console.png")))

var _tone: Color
var _page := Control.new()
var _since := 0
var _last := []         ## What moved last, so that nothing is drawn twice.

func _init(size_: Vector2, tone: Color) -> void:
	size = size_
	_tone = tone
	hide()
	_page.size = size
	_page.draw.connect(func():
		_page.draw_rect(Rect2(Vector2.ZERO, size), Color8(0, 0, 168))
		_say(_page, TEXT % _since, CORNER, Color.WHITE))
	add_child(_page)
	var over := Control.new()
	over.draw.connect(_live.bind(over))
	add_child(over)

## Which windows halt, and when: [lane, from, start, back], in bars. Never before a singer's first turn or after
## the last, never while the title is up, at most half of the windows at once, and not in every rest.
static func plan(lanes: Array, cast: Array, tempo: float) -> Array:
	var rests := []
	for i in cast:
		var lines: Array = lanes[i].lines
		for k in range(1, lines.size()):
			var back: float = lines[k].from - AHEAD
			for later in lines.slice(k):
				back = minf(back, later.at)
			var from: float = lines[k - 1].to + QUIET * tempo
			if back - from >= (LEAST + START) * tempo and cast.any(func(j): return lanes[j].lines.any(func(it): return it.to > from and it.from < from + 4)):
				rests.append([i, from, back - START * tempo, back])
	rests.sort_custom(func(a, b): return a[1] < b[1])
	var out := []
	var skip := {}
	for it in rests:
		if skip.get(it[0], false) or out.filter(func(other): return other[3] > it[1]).size() >= cast.size() / 2:
			skip[it[0]] = false
			continue
		skip[it[0]] = true
		out.append(it)
	return out

## `it` is this window's place in the plan, or empty.
func step(it: Array, stage: Node, next: float) -> void:
	visible = not it.is_empty()
	if not visible:
		_last = []
		return
	var halted: bool = stage.bar < it[2]
	var now := []
	if halted:
		now = [int(100 * inverse_lerp(it[1], it[2], stage.bar)), ceili((next - stage.bar) / stage.tempo)]
	else:
		now = [int((stage.bar - it[2]) / stage.tempo * 10)]
	if now == _last:
		return
	_last = now
	_page.visible = halted
	_since = int(it[1] - QUIET * stage.tempo)
	_page.queue_redraw()
	get_child(1).queue_redraw()

func _live(c: Control) -> void:
	if _last.size() == 2:
		_say(c, "Saving breath to disk: %3d%%\nThis microphone is needed again in %d seconds." % _last, CORNER + Vector2(0, 9 * ROW), Color.WHITE)
	elif _last.size() == 1:
		c.draw_rect(Rect2(Vector2.ZERO, size), Color.BLACK)
		for k in CHECKS.size():
			if _last[0] > 5 + k * 8:
				_say(c, CHECKS[k], CORNER + Vector2(0, k * ROW), Color(0.72, 0.72, 0.72))
		# Three small blocks that wander through a slot, over and over.
		var slot := Rect2((size / 2 + Vector2(-145, 90)).round(), Vector2(290, 24))
		_say(c, "Starting again", slot.position + Vector2(33, -50), Color.WHITE)
		c.draw_rect(slot, Color(0.55, 0.55, 0.58), false, 1)
		for k in 3:
			var x: int = (_last[0] % 19 - k) * 19
			if x >= 0 and x < 280:
				c.draw_rect(Rect2(slot.position + Vector2(4 + x, 4), Vector2(15, 16)), _tone.lerp(Color.WHITE, 0.15 * k))

func _say(c: Control, text: String, at: Vector2, tint: Color) -> void:
	var pen := at
	for letter in text:
		var n := letter.unicode_at(0) - 32
		if n > 0:
			c.draw_texture_rect_region(_letters, Rect2(pen, LETTER), Rect2(Vector2(n % 32, n / 32) * LETTER, LETTER), tint)
		pen = Vector2(pen.x + LETTER.x, pen.y) if n >= 0 else Vector2(at.x, pen.y + ROW)
