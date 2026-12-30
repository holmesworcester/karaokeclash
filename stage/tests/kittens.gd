extends SceneTree
## The kitten chorus, headless: what the kittens do, and that the story finds its cues.

const Show := preload("res://themes/kittens/show.gd")
const Story := preload("res://themes/kittens/story.gd")
const Diamonds := preload("res://themes/kittens/diamonds.gd")
const Lane := preload("res://core/lane.gd")

func _init() -> void:
	_story()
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
	var lead := _sheet([["Diamonds", 15.3], ["alive", 22.7]])
	story.read([meows, _sheet([["meow", 2.0]]), _sheet([]), lead])
	assert(story.first == .5 and story.meows[0].size() == 3 and story.meows[1] == [2.0])
	assert(story.gems == 15.3 and story.riff == 7 and story.alive == 22.7 and story.chorus == 31 and story.build == 39 and story.drop == 47)
	assert(story.since(["alive"], 22.0) == INF and absf(story.since(["alive"], 23.0) - .3) < .001)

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
