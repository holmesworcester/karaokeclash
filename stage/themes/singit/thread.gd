extends RefCounted
## The comments, for whoever has a rest. A new one arrives on every bar line, an answer to it two beats
## later, and the older ones make room.

const Wit := preload("res://themes/singit/wit.gd")
const Ink := preload("res://themes/singit/ink.gd")
const TABS := ["comments", "related", "stats"]
const K := 0.86      ## Of the site's own sizes.
const TOP := 43.0
var items: Array[Dictionary] = []
var _next := 0

func start(seed_: int) -> void:
	items.clear()
	_next = seed_ * 3
	for n in 3:
		_come(false)
		_come(true)
	for it in items:
		it.age = 9.0

func _come(answer: bool) -> void:
	var pair: Array = Wit.TALK[_next % Wit.TALK.size()]
	var who: String = Wit.NAMES[(_next * 3 + (5 if answer else 0)) % Wit.NAMES.size()]
	var it := {words = pair[1 if answer else 0], who = who, answer = answer, points = 1.0, to = 12.0 + _next * 7 % 40, age = 0.0, lit = 0.0, hop = [0.0, 0.0], grow = 0.0}
	if answer:
		items.insert(1, it)
		_next += 1
	else:
		items.push_front(it)
	if items.size() > 9:
		items.pop_back()

## Whether somebody has written something.
func beat(n: int) -> bool:
	var fresh := posmod(n, 2) == 0
	if fresh:
		_come(posmod(n, 4) == 2 and not items[0].answer)
	var lucky: Dictionary = items[posmod(n * 3, mini(5, items.size()))]
	lucky.lit = 1.0
	lucky.to += 3 + posmod(n * 7, 9)
	lucky.hop[1] += 9.0
	return fresh

func tick(delta: float) -> void:
	for it in items:
		it.age += delta
		it.points += (it.to - it.points) * (1 - exp(-delta * 3))
		it.lit = move_toward(it.lit, 0.35, delta)
		it.grow = 1.0 - pow(1.0 - clampf(it.age / 0.45, 0, 1), 3)
		it.hop[1] += (-it.hop[0] * 190 - it.hop[1] * 19) * delta
		it.hop[0] += it.hop[1] * delta

func paint(page, y: float) -> void:
	var ink = page.ink
	page.box(0, y, page.wide, page.high, ink.page)
	var down := y + TOP
	for it in items:
		var x := 6.0 + (15.0 if it.answer else 0.0)
		var room: float = page.wide - x - 6
		var rows: Array[String] = page.broken(it.words, 13 * K, room - 25, 4)
		var tall: float = (29 + rows.size() * 16) * K
		if down < page.high:
			_one(page, it, x, down - (1.0 - it.grow) * 12, room, rows, tall)
		down += (tall + 5) * it.grow
	page.box(0, y, page.wide, TOP - 3, ink.page)
	var end: float = page.text(6, y + 35, "all %d comments" % roundi(page.talk), 12, Color("222222"), page.bold)
	end = page.text(end + 9, y + 35, "sorted by: ", 10, ink.grey)
	page.text(end, y + 35, "new", 10, Ink.NAME, page.bold)

func _one(page, it: Dictionary, x: float, y: float, room: float, rows: Array[String], tall: float) -> void:
	var ink = page.ink
	var seen: float = it.grow
	page.box(x, y, room, tall, Color(ink.edge, 0.55 * seen))
	page.box(x + 0.5, y + 0.5, room - 1, tall - 1, Color(ink.tab.lerp(ink.page, 0.45 if it.answer else 0.0).lerp(ink.band, exp(-it.age * 1.5)), seen))
	var tone: Color = ink.faint.lerp(ink.strong, it.lit)
	page.arrow(x + 11, y + (9 - 4 * it.hop[0]) * K, 14 * K * (1 + 0.3 * maxf(0, it.hop[0])), Color(tone, seen))
	page.arrow(x + 11, y + 26 * K, 14 * K, Color(ink.faint, seen), true)
	var left := x + 22
	var end: float = page.text(left, y + 11 * K, it.who, 10 * K, Color(Ink.NAME, seen), page.bold)
	page.text(end + 5, y + 11 * K, "%d points" % roundi(it.points), 10 * K, Color(ink.grey, seen))
	for n in rows.size():
		page.text(left, y + (25 + 16 * n) * K, rows[n], 13 * K, Color(Color("111111"), seen))
	end = left
	for word in ["permalink", "report", "reply"]:
		end = page.text(end, y + tall - 4 * K, word, 10 * K, Color(ink.grey, seen), page.bold) + 8
