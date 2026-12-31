extends SceneTree
## The kitten chorus, headless: what the kittens do, and that the story finds its cues.

const Show := preload("res://themes/kittens/show.gd")
const Story := preload("res://themes/kittens/story.gd")
const Diamonds := preload("res://themes/kittens/diamonds.gd")
const Monuments := preload("res://themes/kittens/monuments.gd")
const Lane := preload("res://core/lane.gd")

func _init() -> void:
	_story()
	_windows()
	_plain()
	_statues()
	_show()
	_stones()
	print("Kitten motion passed")
	quit()

func _sheet(words: Array) -> RefCounted:
	var lane := Lane.new()
	lane.load_page({singers = [], lines = words.map(func(w): return [0, [[w[0], w[1], w[1] + .1, 0, []]], 0, 0, 999])})
	return lane

func _story() -> void:
	var story := Story.new()
	var meows := _sheet([["meow", .5], ["Meow!", 1.0], ["meow", 11.0]])
	var guest := _sheet([["friends", 78.0], ["records", 78.5]])
	var lead := _sheet([["Diamonds", 15.3], ["alive", 22.7]])
	story.read([meows, _sheet([["meow", 2.0]]), guest, lead])
	assert(story.first == .5 and story.meows[0].size() == 3 and story.meows[1] == [2.0])
	assert(story.gems == 15.3 and story.riff == 7 and story.alive == 22.7 and story.chorus == 31 and story.build == 39 and story.drop == 47)
	assert(story.since(["alive"], 22.0) == INF and absf(story.since(["alive"], 23.0) - .3) < .001)
	# Guest crossover words ("friends" / "records") trigger the gossiping cats gag on time.
	assert(story.since(["friends", "records"], 77.5) == INF)
	assert(absf(story.since(["friends", "records"], 78.2) - .2) < .001)
	assert(absf(story.since(["friends", "records"], 79.0) - .5) < .001)

func _windows() -> void:
	# The crossover: Kimbra (lane 3), then Gotye (lane 2) with the backing voice on the lead's mic.
	var lead := _sheet([["Shine", 40.0], ["aah", 79.5], ["ooh", 80.6], ["aah", 82.4], ["ooh", 85.0], ["aah", 87.3], ["Somebody", 90.9]])
	var meows := _sheet([["meow", 1.0], ["Meow!", 80.0]])
	var gotye := _sheet([["But", 75.3], ["rough", 82.2], ["know", 90.0], ["know", 97.0]])
	var kimbra := _sheet([["Now", 59.3], ["But", 63.0], ["And", 67.4], ["know", 74.9]])
	var lanes := [lead, meows, gotye, kimbra]
	var at := func(bar): return Story.windows(lanes, 0, bar)
	# The theme keeps these in a typed list.
	var shown: Array[int] = at.call(20.0)
	assert(shown == [0])
	# A meowing mic has a window of its own and keeps it through a short rest.
	assert(1 in at.call(1.0) and 1 in at.call(80.0))
	assert(1 in Story.windows([lead, _sheet([["meow", 10.0], ["meow", 17.0]]), _sheet([]), _sheet([])], 0, 14.0))
	# Kimbra's held note and Gotye's first line are on screen together.
	assert(2 in at.call(75.0) and 3 in at.call(75.0))
	# The backing voice keeps its window between its aahs and oohs, beside Gotye and the meows.
	assert(at.call(80.0) == [0, 1, 2] and 0 in at.call(86.0))

func _statues() -> void:
	# Karts on the rainbow road: the wheels are the stone kitties', and the platform goes.
	var world := Node3D.new()
	var stone := Monuments.new(world)
	assert(stone.karts.size() == 5 and range(5).all(func(k): return stone.karts[k].get_parent() == stone.heads[k]))
	stone.drive(true, false, 1.0)
	assert(stone.karts.all(func(kart): return kart.visible and kart.get_child_count() == 4) and not stone.platform.visible)
	stone.drive(false, false, 1.0)
	assert(stone.karts.all(func(kart): return not kart.visible) and stone.platform.visible)
	world.free()
	# The crossover's turns: spin at "cut me off", sway when the long "Somebody" drops the beat,
	# take off in the riser after Rihanna returns, fly in the finale. The lead is Blue, in lane 0.
	var lead := _sheet([["Diamonds", 15.3], ["alive", 22.7], ["meeeooow", 76.0], ["Somebody", 90.9], ["Somebody", 92.7], ["We", 101.1]])
	var gotye := _sheet([["But", 75.5], ["cut", 77.0], ["somebody", 89.5]])
	var story := Story.new()
	story.read([lead, _sheet([["meow", 2.0]]), gotye, _sheet([])], 0)
	assert(story.spin == 75.5 and story.sway == 91 and story.blast == 103 and story.finale == 111)
	assert(story.meows[0] == [76.0])  # A long meow is still a meow.
	# Fast while he sings, then at rest facing front once the beat has gone.
	assert(Monuments.turned(75.0, 75.6, 91) == 0 and Monuments.turned(81, 75.6, 91) - Monuments.turned(80, 75.6, 91) > TAU * 2.9)
	var rest := Monuments.turned(93, 75.6, 91)
	assert(absf(fposmod(rest + PI, TAU) - PI) < .001 and rest == Monuments.turned(100, 75.6, 91))
	# One at a time, each climbing out of sight, and then flying far away.
	var times: Array = range(5).map(func(k): return Monuments.takeoff(k, 103))
	times.sort()
	assert(times == [103.0, 104.25, 105.5, 106.75, 108.0])
	for k in 5:
		var home := Vector3(k - 2, -3.3, -1.5)
		assert(Monuments.flight(k, 102, 103, 111, home, 1.0).is_empty())
		assert(Monuments.flight(k, Monuments.takeoff(k, 103) + 2.5, 103, 111, home, 1.0)[0].y > 8)
		var far: Array = Monuments.flight(k, 114, 103, 111, home, 1.0)
		assert(far[0].z <= -9 and far[2] < .6 and far[0].distance_to(Monuments.flight(k, 114.5, 103, 111, home, 1.0)[0]) > .5)
	# A song without the crossover has none of it.
	story = Story.new()
	story.read([_sheet([["Diamonds", 15.3], ["alive", 22.7], ["meow", 1.0]]), _sheet([]), _sheet([]), _sheet([])])
	assert(story.spin == INF and story.blast == INF)

func _plain() -> void:
	# A song with no meows and no diamonds: the kittens hop to whatever is sung.
	var story := Story.new()
	story.read([_sheet([["we", 2.0], ["found", 2.5], ["diamonds", 3.0]]), _sheet([]), _sheet([]), _sheet([])])
	assert(story.plain and story.meows[0].size() == 3 and story.first == 2.0 and story.gems == INF)
	assert(story.coming("found", 0.0) < 2.51 and story.coming("found", 3.0) == INF)

func _show() -> void:
	var show := Show.new(16.0 / 9)
	assert(show.cats.size() == Show.EACH * 3)
	# The first meow is one kitten's alone; then they come in, more with every meow.
	show.meow(1, 1.0, 1)
	assert(show.cats.filter(func(c): return c.born >= 0).size() == 1)
	for n in 12:
		for team in [1, 2, 3]:
			show.meow(team, .5, n + 2)
		for f in 30:
			show.tick(1.0 / 60, Show.SIT, 0, 0)
	for f in 240:
		show.tick(1.0 / 60, Show.SIT, 0, 0)
	assert(show.cats.all(func(c): return c.born >= 0 and c.mode == Show.SIT and absf(c.p.y - c.home.y) < .001))
	# A meow makes its own team jump, and nobody else.
	show.meow(2, 1.0, 20)
	for f in 12:
		show.tick(1.0 / 60, Show.SIT, 0, 0)
	for c in show.cats:
		assert((c.p.y < c.home.y - .03) == (c.team == 2))
	for f in 120:
		show.tick(1.0 / 60, Show.SIT, 0, 0)
	# The launch: off the screen, in from the other side, a tumble, and back on their feet.
	show.launch()
	var above := {}
	var wrapped := {}
	var tumbled := {}
	var last := {}
	for f in 600:
		show.tick(1.0 / 60, Show.SIT, 0, 0)
		for c in show.cats:
			if c.p.y < 0:
				above[c] = true
			if last.has(c) and (c.p.y - last[c].y > .7 or absf(c.p.x - last[c].x) > 1):
				wrapped[c] = true
			if c.mode == Show.TUMBLE:
				tumbled[c] = true
			last[c] = c.p
			assert(c.p.is_finite() and c.p.y < 1.4 and c.p.x > -.5 and c.p.x < show.wide + .5)
	assert(wrapped.size() > Show.EACH * 2 and above.size() > Show.EACH and tumbled.size() > Show.EACH)
	assert(show.cats.all(func(c): return c.mode == Show.SIT))
	# Two in the air that meet go their separate ways.
	var a: Show.Kitten = show.cats[0]
	var b: Show.Kitten = show.cats[1]
	for c in [a, b]:
		c.mode = Show.FLY
		c.p = Vector2(.5 if c == a else .52, .4)
		c.v = Vector2(1.5 if c == a else -1.5, 0)
	show._bump()
	assert(a.v.x < b.v.x)
	for c in show.cats:
		c.mode = Show.SIT
		c.p = c.home
		c.v = Vector2.ZERO
	# A dog's bark sends them flying away from it, and a faint one reaches only the nearest.
	var from := Vector2(show.wide * .5, .6)
	show.scatter(from, 1.0)
	assert(show.cats.all(func(c): return c.mode == Show.FLY and signf(c.v.x) == (signf(c.p.x - from.x) if c.p.x != from.x else 1.0)))
	for f in 600:
		show.tick(1.0 / 60, Show.SIT, 0, 0)
	show.scatter(from, .3)
	var startled := show.cats.filter(func(c): return c.mode == Show.FLY).size()
	assert(startled > 0 and startled < show.cats.size() / 3)
	for f in 600:
		show.tick(1.0 / 60, Show.SIT, 0, 0)

func _stones() -> void:
	var gems := Diamonds.new()
	var sung := {singing = true, voice = .78}
	var rest := {singing = false, voice = .07}
	for n in 180:
		gems.tick(1.0 / 60, 1.8, sung)
	assert(gems.stones.size() >= 200 and gems.stones.size() <= Diamonds.LIMIT)
	for n in 180:
		gems.tick(1.0 / 60, 1.8, rest)
	assert(gems.stones.is_empty())
