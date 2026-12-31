extends RefCounted
## Where the song is in its story. Every cue comes from the words on the lead's sheet and the meows of
## everybody else, so it follows a seek, a loop or another cut of the song.

var sheet := {}          ## Lead word -> the bars where it is sung.
var meows := [[], [], [], []]   ## By mic: the bar of every meow.
var gems := INF          ## The diamonds arrive.
var alive := INF         ## Everything starts to gleam.
var chorus := INF
var build := INF         ## The riser: eight bars in circles.
var drop := INF          ## The record explodes, and so do the kittens.
var riff := INF          ## The record starts.
var first := INF         ## The first meow of all.
## A crossover's later turns, all INF in a song without them.
var spin := INF          ## "cut me off": the statues spin.
var sway := INF          ## The beat drops out on the long "Somebody": they sway.
var blast := INF         ## The last riser: they take off, one by one.
var finale := INF        ## And are seen flying, far off.
var plain := false       ## A song with no meows: the kittens hop to its words instead.
var _pages := -1

func read(lanes: Array, lead := 0) -> void:
	var pages := 0
	for lane in lanes:
		pages = pages * 31 + lane.pages + lane.lines.size()
	if pages == _pages:
		return
	_pages = pages
	sheet.clear()
	first = INF
	for i in 4:
		meows[i] = []
		for line in lanes[i].lines:
			for w in line.words:
				var said := _plain(w.text)
				if said == "meow" or _long_meow(said):
					meows[i].append(w.from)
					first = minf(first, w.from)
				else:
					if not sheet.has(said):
						sheet[said] = []
					sheet[said].append(w.from)
		meows[i].sort()
	for at in sheet.values():
		at.sort()
	plain = first == INF
	if plain:
		for i in 4:
			for line in lanes[i].lines:
				for w in line.words:
					meows[i].append(w.from)
					first = minf(first, w.from)
			meows[i].sort()
	gems = INF if plain else _next(["diamond", "diamonds"], -INF)
	alive = _next(["alive"], gems)
	# Measured on the record: the chorus is eight bars after that line, the riser eight after that,
	# and the kick and bass slam in eight later again.
	chorus = floorf(alive + .5) + 8 if alive < INF else INF
	build = chorus + 8
	drop = build + 8
	# Eight bars of the riff to learn the meow come before the words.
	riff = floorf(gems + .25) - 8 if gems < INF else first + 10
	# From the start of the line: the "But" just before the "cut".
	var cut := _next(["cut"], drop + 8) if drop < INF else INF
	var opening := _next(["but"], cut - 2) if cut < INF else INF
	spin = opening if opening < cut else cut
	var own := _said(lanes[lead])
	var held := _after(own, "somebody", spin)
	sway = ceilf(held - .1) if held < INF else INF
	var back := _after(own, "we", sway)
	blast = floorf(back + .5) + 2 if back < INF else INF
	finale = blast + 8

static func _long_meow(said: String) -> bool:
	return said.length() > 4 and RegEx.create_from_string("^me+o+w+$").search(said) != null

## One mic's words, meows aside, as [word, bar] in order.
static func _said(lane) -> Array:
	var said := []
	for line in lane.lines:
		for w in line.words:
			said.append([_plain(w.text), w.from])
	return said

static func _after(said: Array, word: String, bar: float) -> float:
	var best := INF
	for w in said:
		if w[0] == word and w[1] > bar:
			best = minf(best, w[1])
	return best

## The mics with a window now: everybody who is singing, meows included, the standard grid. A window
## stays through rests of a few bars, so that it doesn't come and go.
static func windows(lanes: Array, lead: int, bar: float) -> Array[int]:
	var who: Array[int] = []
	for i in 4:
		if _voice(lanes[i], bar):
			who.append(i)
	if who.is_empty():
		who.assign([lead])
	return who

## Is this mic singing now, about to, or between two lines a few bars apart?
static func _voice(lane, bar: float) -> bool:
	var ended := -INF
	var from := INF
	for line in lane.lines:
		if line.from - 1.5 <= bar and bar <= line.to + 1:
			return true
		if line.to < bar:
			ended = maxf(ended, line.to)
		else:
			from = minf(from, line.from)
	return from - ended <= 8

static func _plain(text: String) -> String:
	return text.to_lower().lstrip("\"'(").rstrip("\"'),.!?…")

## The next bar, from this one on, at which any of these words is sung. INF if none is.
func coming(word: String, bar: float) -> float:
	for at in sheet.get(word, []):
		if at >= bar:
			return at
	return INF

func _next(words: Array, after: float) -> float:
	var best := INF
	for word in words:
		for at in sheet.get(word, []):
			if at > after:
				best = minf(best, at)
	return best

## How long since any of these words was last sung, in bars. INF if it never was.
func since(words: Array, bar: float) -> float:
	var best := INF
	for word in words:
		for at in sheet.get(word, []):
			if at <= bar:
				best = minf(best, bar - at)
	return best
