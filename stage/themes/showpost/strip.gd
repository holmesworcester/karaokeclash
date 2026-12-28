extends RefCounted
## A piece of the thread. A reply comes in at the lower end and pushes the older ones up, until they are gone.

const Type := preload("res://themes/hackernews/type.gd")
const Copy := preload("res://themes/hackernews/copy.gd")
const LEAD := 1.26            ## From one row to the next, of the type size.
const STEP := 1.5             ## How far an answer is moved in, of the type size.
const SHRINK := 0.2           ## Seconds that a sung line takes to become small.
const NAME := Color("8c8c8c")
const TEXT := Color("666666")

var type: Type
var px := 20.0
var room := 400.0
var full := false             ## With a row for the name, where there is space for one.
var most := 9                 ## Rows that there is space for.
var said := []                ## Each {who, text, ago, deep, age, from, rows, tall}.
var todo := []                ## What comes next here: [how deep, text, who].
var wait := 0                 ## Beats until then.
var pace := 3                 ## Beats from one reply to the next.
var _push := 0.0              ## How far the older ones still have to go up.

func fit(px_: float, room_: float, full_: bool, most_ := 9) -> void:
	if [px, room, full, most] == [px_, room_, full_, most_]:
		return
	most = most_
	px = px_
	room = room_
	full = full_
	for it in said:
		_lay(it)

func _lay(it: Dictionary) -> void:
	var text: String = it.text if full else it.who + "  " + it.text
	it.rows = type.wrap(text, px, room - it.deep * STEP * px)
	if it.rows.size() > most:
		it.rows = it.rows.slice(0, most)
		it.rows[-1] += " …"
	it.tall = (it.rows.size() * LEAD + (1.36 if full else 0.0)) * px

func say(deep: int, text: String, who: String, from := {}) -> void:
	var it := {who = who, text = text, ago = 1 + absi(text.hash()) % 4, deep = deep, age = 0.0, from = from}
	_lay(it)
	said.append(it)
	_push += it.tall
	if said.size() > 40:
		said.pop_front()

## The next reply that is waiting. True if there was one.
func next() -> bool:
	wait -= 1
	if wait > 0 or not todo:
		return false
	var it: Array = todo.pop_front()
	say(it[0], it[1], it[2])
	wait = pace
	return true

func step(delta: float) -> void:
	_push *= exp(-delta * 11.0)
	for it in said:
		it.age += delta

func settle() -> void:
	_push = 0.0
	for it in said:
		it.age = 9.0

func paint(canvas: CanvasItem, area: Rect2, alpha: float) -> void:
	var foot := area.end.y
	for n in range(said.size() - 1, -1, -1):
		var it: Dictionary = said[n]
		foot -= it.tall
		var last := n == said.size() - 1
		var top := foot + (0.0 if last else _push)
		var shown := clampf(1.0 + (top - area.position.y) / (0.4 * px), 0, 1)   # It fades as it passes the upper end.
		if shown <= 0:
			return
		if last and not it.from:
			shown *= clampf(1.0 - 3.0 * _push / it.tall, 0, 1)
		_paint_one(canvas, it, Vector2(area.position.x, top), alpha * shown)

func _paint_one(canvas: CanvasItem, it: Dictionary, at: Vector2, alpha: float) -> void:
	var tone := TEXT.lerp(Color(Copy.GRAYS[3]), clampf(1.0 - it.age * 1.5, 0, 1))
	var x: float = at.x + it.deep * STEP * px
	var foot := at.y + 0.96 * px
	if full:
		type.put(canvas, "%s %d minute%s ago [–]" % [it.who, it.ago, "" if it.ago == 1 else "s"], Vector2(x, foot), px * 0.88, Color(NAME, alpha))
		foot += 1.16 * px
	for r in it.rows.size():
		var text: String = it.rows[r]
		var left := x
		if r == 0 and not full:
			left = type.put(canvas, it.who, Vector2(x, foot), px, Color(NAME, alpha))
			text = text.substr(it.who.length())
		if it.from and it.age < SHRINK:
			_shrink(canvas, it, text, Vector2(left, foot), tone, alpha)
		else:
			type.put(canvas, text, Vector2(left, foot), px, Color(tone, alpha))
		foot += LEAD * px

## A line that has just been sung, on its way from its own place to this one.
func _shrink(canvas: CanvasItem, it: Dictionary, text: String, to: Vector2, tone: Color, alpha: float) -> void:
	var u := 1.0 - pow(1.0 - it.age / SHRINK, 3)
	var size := lerpf(it.from.px, px, u)
	type.put(canvas, text, Vector2(it.from.at).lerp(to, u), size, Color(Color.BLACK.lerp(tone, u), alpha * lerpf(0.5, 1.0, u)))
