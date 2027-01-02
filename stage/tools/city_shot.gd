extends Node
## Stills of the sideshow in one city after another, without the desk:
##   godot --path stage res://tools/city_shot.tscn -- --cities=paris,london --out=DIR

var out := ""

func _ready() -> void:
	var options := {}
	for word in OS.get_cmdline_user_args():
		var pair := word.trim_prefix("--").split("=", true, 1)
		options[pair[0]] = pair[1] if pair.size() > 1 else "1"
	out = options.get("out", "user://")
	var main: Node = load("res://core/main.tscn").instantiate()
	add_child(main)
	await get_tree().process_frame
	main.governor.fixed = true
	main._take({t = "song", id = "shots", title = "", artist = "", names = ["", "", "", ""], colors = ["#ff3b7a", "#3bc8ff", "#ffd23b", "#7dff5a"]})
	main._take({t = "panes", show = [0]})
	main._wanted = "sideshow"
	for i in 20:
		await get_tree().process_frame
	# A theme that did not compile must end this with an error, not leave it waiting.
	if not main.theme or not main.theme.has_method("_go"):
		printerr("SCRIPT ERROR: the sideshow did not load")
		get_tree().quit(1)
		return
	for slug in options.get("cities", "").split(",", false):
		var theme = main.theme
		theme.cities_override = slug
		theme._go(slug)
		var who = theme.views[0].who
		# [file, camera, how far into its move] of each still: the landmark, a high one and a wide one, and where
		# a place has moves of its own, the start, the middle and the end of each.
		var shots := [["postcard", "postcard", 0.0], ["crane", "crane", 0.0], ["town", "town", 0.0]]
		if who.views:
			shots = []
			for k in who.views.size():
				for part in [0.0, 0.5, 1.0]:
					shots.append(["shot%d-%s" % [k, "abc"[roundi(part * 2)]], "shot%d" % k, part])
			shots.append_array([["low", "low", 0.3], ["crowd", "crowd", 0.3]])
		for shot in shots:
			if who.views:
				who._look_at(int(shot[1].trim_prefix("shot")) if shot[1].begins_with("shot") else 0)
			who.long = 4.0
			who._from = atan2(-who.hero.z, -who.hero.x) if who.views else 1.9
			for i in (8 if who.views else 24):
				who.name = shot[1]
				who.since = main.bar - shot[2] * who.long
				await get_tree().process_frame
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s/%s-%s.png" % [out, slug, shot[0]])
		print("shot ", slug)
	get_tree().quit()
