extends RefCounted
## The essay that somebody writes by singing. Its opening is there from the start, and every hit adds a word or two. New words
## have the color of a link for a moment. A good line gets the rest of its sentence and a note that takes it back, both selected.

const Type := preload("res://themes/graham/type.gd")
const Essays := preload("res://themes/graham/essays.gd")
const WIDE := 408.0                 ## Of its rows. The scroll bar of a small window needs the rest of the column.
const MARK := 33.0                  ## Room for the number of a note.
const GAP := 0.4                    ## Between a sentence and its note, in rows.

var words: Array[Dictionary] = []   ## {text, x, row, style, wide, turn, until, block}
var notes := 0
var _rest: Array = []               ## What is left of the sentence.
var _next := 0
var _noted := true                  ## Whether the last sentence has its note.
var _x := 0.0
var _row := 0.0
var _shift := 0.0                   ## Rows that have gone up and away.

func _init(turn: int, date: String, opening: String) -> void:
	_next = turn
	for word in (date + ".").split(" "):
		_put(word, 0.0, Type.SLANT)
	for word in opening.split(" "):
		_put(word, 0.0)
	_break(1.0 + GAP)

func _pair() -> Array:
	return Essays.DRAFT[_next % Essays.DRAFT.size()]

func go_on(much: int, until: float) -> void:
	for n in much:
		if not _rest:
			_next += 1
			_noted = false
			_rest = Array(_pair()[0].split(" "))
		var word: String = _rest.pop_front()
		_put(word, until, Type.PLAIN, false, 0.0 if _rest else MARK)   # The last word waits for its mark.

func finish(until: float) -> void:
	if _noted:
		go_on(1, until)
	go_on(_rest.size(), until)
	for w in words:
		if w.turn == _next:
			w.until = until
			w.block = true
	_noted = true
	notes += 1
	_put("[%d]" % notes, until, Type.LINK, true)
	_break(1.0 + GAP)
	for text in ("[%d] %s" % [notes, _pair()[1]]).split(" "):
		_put(text, until, Type.PLAIN, true)
	_break(1.0 + GAP)

func _break(rows := 1.0) -> void:
	_row += rows
	_x = 0.0

func _put(text: String, until: float, style := Type.PLAIN, block := false, more := 0.0) -> void:
	var wide := Type.wide(text, style)
	if _x > 0 and _x + wide + more > WIDE:
		_break()
	words.append({text = text, x = _x, row = _row, style = style, wide = wide, turn = _next, until = until, block = block})
	_x += wide + Type.wide(" ")

func step(delta: float, rows: float) -> void:
	var first: float = maxf(0.0, words[-1].row + 1 - rows)
	var whole := words.filter(func(w): return w.row >= first)   # No row stops halfway out.
	_shift = lerpf(_shift, whole[0].row if first > 0 else 0.0, 1.0 - exp(-delta * 16.0))
	while words[0].row < _shift - 1.0:
		words.pop_front()

func paint(canvas: CanvasItem, at: Vector2, now: float, link: Color, block: Color, on_block: Color, alpha: float) -> void:
	for n in words.size():
		var w := words[n]
		var y: float = w.row - _shift
		var here := at + Vector2(w.x, y * Type.LEAD)
		var shown := alpha * clampf(1.0 + y * 3.0, 0, 1)
		var young: bool = now < w.until
		var lit: bool = young and w.block
		if lit:
			var on: bool = n + 1 < words.size() and words[n + 1].row == w.row and words[n + 1].block and now < words[n + 1].until
			canvas.draw_rect(Rect2(here, Vector2(words[n + 1].x - w.x if on else w.wide, Type.LEAD)), Color(block, shown))
		Type.put(canvas, w.text, here + Vector2(0, Type.FOOT), Color(on_block if lit else link if young or w.style == Type.LINK else Color.BLACK, shown), w.style)
