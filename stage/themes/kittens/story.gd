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
var _pages := -1

func read(lanes: Array) -> void:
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
				var said: String = w.text.to_lower().lstrip("\"'(").rstrip("\"'),.!?…")
				if said == "meow":
					meows[i].append(w.from)
					first = minf(first, w.from)
				else:
					if not sheet.has(said):
						sheet[said] = []
					sheet[said].append(w.from)
		meows[i].sort()
	gems = _next(["diamond", "diamonds"], -INF)
	alive = _next(["alive"], gems)
	# Measured on the record: the chorus is eight bars after that line, the riser eight after that,
	# and the kick and bass slam in eight later again.
	chorus = floorf(alive + .5) + 8 if alive < INF else INF
	build = chorus + 8
	drop = build + 8
	# Eight bars of the riff to learn the meow come before the words.
	riff = floorf(gems + .25) - 8 if gems < INF else first + 10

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
