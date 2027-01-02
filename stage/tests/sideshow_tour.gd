extends SceneTree
## A tour through the real stage, headless: the desk's messages bring the words and the bar, and the pit
## moves. With --shot=FILE.png (and a screen) it also keeps a picture of four singers in one city.

var failed := 0

func _init() -> void:
	_run.call_deferred()

func _check(good: bool, what: String) -> void:
	if not good:
		failed += 1
		printerr(what)

func _frames(n: int) -> void:
	for i in n:
		await process_frame

func _song(main: Node, id: String, title: String, words: Array) -> void:
	main._take({t = "song", id = id, title = title, artist = "", names = ["A", "B", "C", "D"], colors = ["#ff3b7a", "#3bc8ff", "#ffd23b", "#7dff5a"]})
	var rows := []
	for k in words.size():
		var line := []      # [text, bar, ...] is one line; a space makes two words of it.
		var parts: PackedStringArray = words[k][0].split(" ")
		for n in parts.size():
			line.append([parts[n], words[k][1] + 0.25 * n, words[k][1] + 0.25 * n + 0.2, k * 8 + n, []])
		rows.append([0, line, k % 2, 0, 999])
	for lane in 4:
		main._take({t = "page", lane = lane, singers = [], lines = rows})

func _run() -> void:
	var main: Node = load("res://core/main.tscn").instantiate()
	root.add_child(main)
	await _frames(3)
	main.governor.fixed = true
	main._take({t = "panes", show = [0, 1, 2, 3]})
	_song(main, "tour", "The Sound of San Francisco", [["San Francisco", 2.0], ["Paris", 4.0], ["London", 6.0], ["Berlin", 8.0]])
	main._wanted = "sideshow"
	var theme: Node
	for pair in [[0.0, "san-francisco"], [4.1, "paris"], [6.5, "london"], [9.0, "berlin"], [4.1, "paris"]]:
		main._take({t = "desk", bar = pair[0]})
		await _frames(8)
		theme = main.theme
		_check(theme != null and theme.city == pair[1], "at bar %s the pit is in '%s', not %s" % [pair[0], theme.city if theme else "nothing", pair[1]])
		if theme and theme.city == pair[1]:
			_check(theme.towns[pair[1]].visible and not theme.home.visible, "%s is not what is shown" % pair[1])
			_check(theme.towns.values().filter(func(t): return t.visible).size() == 1, "two cities at once")
	for word in OS.get_cmdline_user_args():
		if word.begins_with("--shot="):
			await _frames(200)
			root.get_texture().get_image().save_png(word.trim_prefix("--shot="))
	# San Francisco is a hill: its own scene, a ground that stops at the lookout, and cameras that see far.
	main._take({t = "desk", bar = 0.0})
	await _frames(8)
	var shown_on: String = theme.towns[theme.city].get_script().resource_path.get_file()
	_check(theme.city == "san-francisco" and shown_on == "hills.gd", "%s is drawn by %s, not as a hill" % [theme.city, shown_on])
	var who = theme.views[0].who
	_check(who.views.size() == 8 and who.name.begins_with("shot") and who.reach > 20000 and theme.ground.get_shader_parameter("edge") < 30, "the cameras are not set up for a hill")
	main._take({t = "desk", bar = 4.1})
	await _frames(8)
	_check(theme.city == "paris" and theme.views[0].who.views.is_empty() and theme.views[0].who.reach < 1000 and theme.ground.get_shader_parameter("edge") > 1000, "Paris still has the hill's cameras or ground")
	# Every city has its own car, ready before it is needed, and only one is ever seen.
	var Garage: Script = load("res://themes/sideshow/garage.gd")
	_song(main, "cars", "The Sound of San Francisco", [["Paris", 2.0], ["Moscow", 4.0], ["Dallas", 6.0], ["San Francisco", 8.0]])
	for pair in [[2.1, "ds"], [4.1, "lada"], [6.1, "pickup"], [8.1, "mustang"], [4.2, "lada"]]:
		main._take({t = "desk", bar = pair[0]})
		await _frames(30)
		_check(theme.ride.car == Garage.KINDS[pair[1]], "at bar %s they do not drive the %s" % [pair[0], pair[1]])
		_check(theme.ride.body.get_children().filter(func(it): return it.visible).size() == 1, "two cars at once")
		_check(theme._shafts.size() == 2 and range(2).all(func(k): return absf(theme._shafts[k].position.x - theme.ride.lamps[k].x) < 0.01), "the beams are not on the %s's lamps" % pair[1])
		var within: Array = theme.views.values().filter(func(it): return it.who.name in it.who.INSIDE)
		_check((within.size() > 0) == (pair[1] == "lada"), "at bar %s %d windows are in the car" % [pair[0], within.size()])
		for it in within:
			_check(it.who.at.distance_to(theme.ride.position) < 2.0, "the camera in the car is not in the car")
	_song(main, "tour", "The Sound of San Francisco", [["San Francisco", 2.0], ["Paris", 4.0], ["London", 6.0], ["Berlin", 8.0]])
	# Every window arrives in a city with a camera of its own, and one of them has the view of the place.
	for pair in [[2.1, "shot0"], [4.1, "postcard"], [6.1, "postcard"], [2.1, "shot0"]]:
		main._take({t = "desk", bar = pair[0]})
		await _frames(8)
		var shots: Array = theme.views.values().map(func(it): return it.who.name)
		var different := {}
		for shot in shots:
			different[shot] = true
		_check(shots.size() == 4 and different.size() == 4 and pair[1] in shots, "at bar %s the four windows show %s" % [pair[0], shots])
	# San Francisco is the hill every time it comes round. Asked for by name, it is Market Street, among real houses
	# in the sun, and the tour still goes to the other cities.
	_song(main, "again", "The Sound of San Francisco", [["San Francisco", 2.0], ["Paris", 4.0], ["London", 6.0], ["San Francisco", 8.0], ["Berlin", 10.0], ["San Francisco", 12.0]])
	for pair in [[2.1, "san-francisco"], [4.1, "paris"], [8.1, "san-francisco"], [12.1, "san-francisco"]]:
		main._take({t = "desk", bar = pair[0]})
		await _frames(8)
		_check(theme.city == pair[1], "at bar %s of the second song the pit is in '%s', not %s" % [pair[0], theme.city, pair[1]])
	OS.set_environment("KARAOKE_CITY", "san-francisco-market")
	main._take({t = "desk", bar = 8.1})
	await _frames(8)
	_check(theme.city == "san-francisco-market", "asked for Market Street, the pit is in '%s'" % theme.city)
	var built: Node = theme.towns["san-francisco-market"]
	_check(built.street and built.get_children().any(func(c): return c.get_script() and c.get_script().resource_path.get_file() == "street.gd"), "no houses on Market Street")
	_check(theme.facades.get_shader_parameter("day") > 0.5 and theme.facades.get_shader_parameter("shady") > 100 and theme.ground.get_shader_parameter("edge") > 300, "Market Street has no sun or no ground")
	_check(theme.sunny, "the words on Market Street still have the night's dusk behind them")
	main._take({t = "desk", bar = 4.1})
	await _frames(8)
	_check(theme.facades.get_shader_parameter("day") < 0.5 and theme.ground.get_shader_parameter("shady") < 1.0, "the sun of Market Street still shines in Paris")
	_check(not theme.sunny, "the words in Paris have no dusk behind them")
	OS.set_environment("KARAOKE_CITY", "")
	_song(main, "tour", "The Sound of San Francisco", [["San Francisco", 2.0], ["Paris", 4.0], ["London", 6.0], ["Berlin", 8.0]])
	main._take({t = "desk", bar = 4.1})
	await _frames(8)
	# A square is shown as it stands, unless the made landmarks are asked for.
	_check(theme.towns[theme.city].get_script().resource_path.get_file() == "street.gd", "%s is not shown as it stands" % theme.city)
	OS.set_environment("KARAOKE_CITY_LOOK", "models")
	for slug in theme.towns:
		theme.towns[slug].queue_free()
	theme.towns.clear()
	theme.city = ""
	for pair in [[6.5, "london", "town.gd"], [0.0, "san-francisco", "town.gd"], [4.1, "paris", "town.gd"]]:
		main._take({t = "desk", bar = pair[0]})
		await _frames(8)
		var shown: String = theme.towns[theme.city].get_script().resource_path.get_file() if theme.city else ""
		_check(theme.city == pair[1] and shown == pair[2], "%s is drawn by '%s', not %s" % [theme.city, shown, pair[2]])
	OS.set_environment("KARAOKE_CITY_LOOK", "")
	_song(main, "other", "A Song About Nowhere", [["hello", 1.0]])
	await _frames(8)
	_check(theme.city == "" and theme.home.visible, "a song without cities is not back in Oakland, but in '%s'" % theme.city)
	_check(theme.ride.car.is_empty(), "in Oakland they do not drive the convertible")
	print("Sideshow tour passed" if not failed else "%d sideshow tour checks failed" % failed)
	quit(1 if failed else 0)
