extends RefCounted
## One mic: what it sings next, and whose turn it is. Everything here follows from the room's bar,
## so a seek, a loop or a queued launch needs no special care.

enum { REST, READY, COUNT, SING }
const GAP := 0.7      ## A silence this long, in bars, makes the next line a new entry with its own count-in.
const NOTICE := 4.0   ## Bars of warning before an entry.

var index := 0
var color := Color.WHITE
var name := ""
var singers: Array = []
var lines: Array[Dictionary] = []
var pages := 0        ## Counts the pages that have come.
var marks := {}       ## Word id -> {grade, tuned, held, at}.

var focus := -1       ## The line on show, or -1.
var line: Dictionary = {}
var after: Dictionary = {}
var rows := 2         ## How many lines the window has room for.
var shown: Array[Dictionary] = []  ## Every line on the screen now. Each one keeps its row.
var state := REST
var to_go := INF      ## Bars until the focus line starts. Zero or less once it has.
var count := 0        ## 4, 3, 2, 1 on the last beats before an entry.
var into := 0.0       ## How far through that beat, from 0 to 1.
var entry_bar := -INF ## Where this turn started.
var heat := 0.0       ## 0 at rest to 1 while singing, eased.
var streak := 0
var cheer := 0.0      ## Rises with every hit and settles by itself.
var voice: Dictionary = {}
var base := {}        ## This mic's effects from the desk: 0 to 100, and its look.
var spans := []       ## [from, to, {effect: amount or [start, end]}] for single words.
var fx := {}          ## What holds right now, 0 to 1.
var look := "auto"

func load_page(page: Dictionary) -> void:
	singers = page.singers
	rows = int(page.get("rows", 2))
	lines.clear()
	pages += 1
	var until := -INF
	for row in page.lines:
		var words: Array[Dictionary] = []
		var stop := -INF
		for w in row[1]:
			words.append({text = str(w[0]), from = float(w[1]), to = float(w[2]), id = int(w[3]), notes = w[4]})
			stop = maxf(stop, float(w[2]))
		if words.is_empty():
			continue
		var start: float = words[0].from
		lines.append({role = int(row[0]), words = words, from = start, to = stop, id = words[0].id,
			gap = start - until, entry = start - until >= GAP, beats = beats_before(start, start - until),
			row = int(row[2]), at = float(row[3]), until = float(row[4]),
			shadow = str(row[5]) if row.size() > 5 else ""})
		until = maxf(until, stop)

## The beats that lead into a line: up to four real ones, as far as the silence before it reaches.
static func beats_before(start: float, gap: float) -> Array[float]:
	var beats: Array[float] = []
	var last := ceili(start * 4 - 0.3) - 1
	for k in range(last - 3, last + 1):
		if k / 4.0 >= start - gap - 0.02:
			beats.append(k / 4.0)
	return beats

func dress(base_: Dictionary, spans_: Array) -> void:
	base = base_
	spans = spans_

func wear(bar: float) -> void:
	look = base.get("look", "auto")
	for key in base:
		if key != "look":
			fx[key] = base[key] / 100.0
	for span in spans:
		if bar >= span[0] and bar < span[1]:
			for key in span[2]:
				var value = span[2][key]
				if key == "look":
					look = value
				elif value is Array:
					fx[key] = lerpf(value[0], value[1], (bar - span[0]) / (span[1] - span[0])) / 100.0
				else:
					fx[key] = value / 100.0

func follow(bar: float, delta: float) -> void:
	focus = -1
	for i in lines.size():
		var it := lines[i]
		var linger := 0.3
		if i + 1 < lines.size():
			linger = clampf(lines[i + 1].from - 0.25 - it.to, 0.0, 0.3)
		if bar < it.to + linger:
			focus = i
			break
	line = lines[focus] if focus >= 0 else {}
	after = lines[focus + 1] if focus >= 0 and focus + 1 < lines.size() else {}
	shown.clear()
	for it in lines:
		if bar >= it.at and bar < it.until:
			shown.append(it)
	to_go = line.from - bar if line else INF
	count = 0
	into = fposmod(bar * 4, 1.0)
	if not line:
		state = REST
	elif to_go <= 0 or not line.entry:
		state = SING
	elif line.beats and bar >= line.beats[0]:
		state = COUNT
		count = maxi(1, line.beats.reduce(func(n, b): return n + int(b > bar - 0.25), 0))
	else:
		state = READY if to_go <= NOTICE else REST
	if state == SING and line.entry:
		entry_bar = line.from
	var want := [0.0, 0.45, 0.8, 1.0][state] as float
	heat = lerpf(heat, want, 1.0 - exp(-delta * (14.0 if want > heat else 4.0)))
	cheer *= exp(-delta * 3.5)

## Seconds since this turn began, or -1.
func since_entry(bar: float, rate: float) -> float:
	return (bar - entry_bar) / rate if state == SING and rate > 0 and bar >= entry_bar else -1.0

func role_colors(role: int) -> Array:
	## [unsung, sung] when several singers share this mic's window, else [].
	if singers.size() > 1 and role < singers.size() and singers[role][1] != null:
		return [Color.hex((int(singers[role][1]) << 8) | 255), Color.hex((int(singers[role][2]) << 8) | 255)]
	return []

func hit(mark: Dictionary, clock: float) -> void:
	streak = mark.streak
	var known: Dictionary = marks.get_or_add(mark.id, {grade = 0, tuned = false, held = false, at = clock})
	match mark.kind:
		0:
			known.grade = maxi(known.grade, mark.grade)
			known.at = clock
			cheer = minf(1.0, cheer + 0.14 + 0.05 * mark.grade)
		1:
			known.tuned = true
			cheer = minf(1.0, cheer + 0.2)
		2:
			known.held = true
			cheer = minf(1.0, cheer + 0.3)
		3:
			cheer = 1.0
	if marks.size() > 400:
		for id in marks.keys().slice(0, 200):
			marks.erase(id)

func forget() -> void:
	marks.clear()
	streak = 0
