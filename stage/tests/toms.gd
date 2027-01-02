extends SceneTree
## Single toms, headless: when a mic swipes, and that every layer of every photo is there.

const Swipes := preload("res://themes/toms/swipes.gd")
const Shelf := preload("res://themes/toms/shelf.gd")
const Tom := preload("res://themes/toms/tom.gd")
const Lane := preload("res://core/lane.gd")

func _init() -> void:
	_words()
	_times()
	_photos()
	_dealing()
	_springs()
	print("Toms passed")
	quit()

func _lines(lines: Array) -> Array:
	var lane := Lane.new()
	lane.load_page({singers = [], lines = lines.map(func(words): return [0, words.map(func(w): return [w[0], w[1], w[2], 0, []]), 0, 0, 999])})
	return lane.lines

func _words() -> void:
	for said in ["no", "No,", "NO!", "Nooooo", "(no)", "“No.”", "nope", "nah"]:
		assert(Swipes.is_no(said.replace("“", "").replace("”", "")), said)
	for said in ["know", "now", "not", "none", "number", "on", "n", "nowhere", ""]:
		assert(not Swipes.is_no(said), said)

func _times() -> void:
	# At 120 beats a minute a swipe takes two beats.
	assert(Swipes.stride(.5) == 2 and Swipes.stride(.3) == 2 and Swipes.stride(.2) == 1 and Swipes.stride(.9) == 4)
	var plain := Swipes.of(_lines([[["I", 1.1, 1.3], ["don't", 1.3, 1.9], ["want", 2.0, 2.9]]]), .5)
	assert(plain.map(func(it): return it.at) == [1.5, 2.0, 2.5] and not plain.any(func(it): return it.no))
	# A "no" has the swipe on its own word, and the beat beside it gives way.
	var sung := Swipes.of(_lines([[["I", 1.1, 1.3], ["want", 1.3, 1.9], ["no", 2.1, 2.3], ["scrub", 2.3, 2.9]]]), .5)
	assert(sung.map(func(it): return [it.at, it.no]) == [[1.5, false], [2.1, true], [2.5, false]], str(sung))
	# Nobody swipes faster than a thumb can.
	var many := Swipes.of(_lines([[["no", 1.0, 1.05], ["no", 1.05, 1.1], ["no", 1.25, 1.3]]]), .5)
	assert(many.map(func(it): return it.at) == [1.0, 1.25], str(many))
	# And nobody swipes where nobody sings.
	assert(Swipes.of(_lines([[["I", 1.0, 1.1]], [["do", 9.0, 9.1]]]), .5).map(func(it): return it.at) == [1.0, 9.0])

func _photos() -> void:
	var shelf := Shelf.new()
	assert(shelf.toms.size() == 20 and shelf.photos.size() == 71)
	for tom in shelf.toms:       # There is nothing to read but his name and his age, and it is a cat's age.
		assert(tom.keys() == ["name", "age", "photos"] and tom.age >= 1 and tom.age <= 18, str(tom))
	var moves := FileAccess.get_file_as_string("res://themes/toms/tom.gd")
	for n in shelf.photos.size():
		var photo: Dictionary = shelf.photos[n]
		assert(float(n) in shelf.toms[int(photo.tom)].photos)
		shelf.soon(n)
		var pictures := shelf.take(n)
		assert(pictures[photo.name].get_size().x > 300, photo.name)
		for part in photo.parts:
			for face in part.art:
				assert(pictures[part.art[face][0]].get_size().x > 0, part.art[face][0])
			assert(not part.move or moves.contains('"%s"' % part.move), "Nobody knows how to " + part.move)
		assert(photo.parts.any(func(it): return it.art.has("shock")), photo.name + ": nobody is shocked")
	assert(shelf._ready_.size() <= Shelf.KEEP)
	shelf.close()

## Four mics that all swipe on the same beat still get everybody, and never the same photo.
func _dealing() -> void:
	var shelf := Shelf.new()
	for singing in [1, 4]:
		var menu := [0, 3, 6, 9]
		var now := []
		var next := []
		for mic in 4:
			now.append(shelf.deal(now, now, next))
			next.append(shelf.deal(now + next, now, next) if mic < singing else -1)
		var met := [{}, {}, {}, {}]
		var held := [[], [], [], []]
		for round_ in 40:
			for mic in singing:
				var gone: int = now[mic]
				now[mic] = next[mic]
				var others: Array = next.filter(func(n): return n >= 0 and n != next[mic])
				var what: String = Shelf.MENU[menu[mic] % Shelf.MENU.size()]
				menu[mic] += 1
				next[mic] = shelf.deal(now + others + [gone], now, others + [gone], what)
				held[mic].append(next[mic])
				assert(shelf.photos[next[mic]].holds == what, "%s, and not %s" % [shelf.photos[next[mic]].name, what])
				met[mic][int(shelf.photos[now[mic]].tom)] = true
				assert(shelf.photos[now[mic]].tom != shelf.photos[gone].tom, "The same tom twice in a row")
				if singing == 1:
					assert(not now.slice(1).any(func(n): return shelf.photos[n].tom == shelf.photos[now[0]].tom), "An idle mic has him")
			for a in 4:
				assert(now.count(now[a]) == 1, "The same photo in two windows")
		for mic in singing:
			assert(met[mic].size() >= (16 if singing == 1 else 14), "%d singing: mic %d met %d toms" % [singing, mic, met[mic].size()])
			# One in four holds a fish and one in eight a can, and it is another cat every time.
			for what in [["fish", 10], ["tuna", 5]]:
				var them: Array = held[mic].filter(func(n): return shelf.photos[n].holds == what[0])
				assert(them.size() == what[1], "%d with %s" % [them.size(), what[0]])
				var apart := 1 if what[0] == "tuna" else 8 if singing == 1 else 2     # Three idle mics may keep half of the six with a can.
				for k in them.size():
					assert(not them[k] in them.slice(k + 1, k + 1 + apart), "The same cat with a %s again" % what[0])
	shelf.close()

## Shoved by a swipe to the right he goes to the left, and then he comes to rest again.
func _springs() -> void:
	var tom := Tom.new()
	tom.shelf = Shelf.new()
	tom.photo = 0
	tom.shove(-1.3)
	var least := 0.0
	for k in 20:
		tom.tick(1 / 60.0)
		least = minf(least, tom.slide.x)
	assert(least < -.10, str(least))
	for k in 240:
		tom.tick(1 / 60.0)
	assert(absf(tom.slide.x) < .004 and absf(tom.lean.x) < .01 and absf(tom.tall.x - 1) < .01)
	tom.free()
