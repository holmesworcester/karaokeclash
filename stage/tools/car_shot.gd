extends Node
## A sheet of the sideshow's car in one city after another, from ahead, behind, the side and within, without the desk:
##   godot --path stage res://tools/car_shot.tscn -- --cities=moscow,rome --out=DIR --alone

const SEEN := [[Vector3(-3.0, 1.55, -4.2), Vector3(0, 0.75, 0), 42.0], [Vector3(3.3, 1.75, 4.1), Vector3(0, 0.75, 0), 42.0], [Vector3(-5.6, 1.0, 0.0), Vector3(0, 0.75, 0), 40.0], [Vector3(0, 1.1, -5.4), Vector3(0, 0.75, 0), 32.0]]

func _ready() -> void:
	var options := {}
	for word in OS.get_cmdline_user_args():
		var pair := word.trim_prefix("--").split("=", true, 1)
		options[pair[0]] = pair[1] if pair.size() > 1 else "1"
	var main: Node = load("res://core/main.tscn").instantiate()
	add_child(main)
	await get_tree().process_frame
	main.governor.fixed = true
	main._take({t = "song", id = "shots", title = "", artist = "", names = ["", "", "", ""], colors = ["#ff3b7a", "#3bc8ff", "#ffd23b", "#7dff5a"]})
	main._take({t = "panes", show = [0]})
	main._wanted = "sideshow"
	for i in 20:
		await get_tree().process_frame
	if not main.theme or not main.theme.has_method("_go"):
		printerr("SCRIPT ERROR: the sideshow did not load")
		get_tree().quit(1)
		return
	var theme = main.theme
	var size := Vector2i(800, 450)
	var view := SubViewport.new()
	view.world_3d = theme.world
	view.size = size
	view.msaa_3d = Viewport.MSAA_4X
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	var eye := Camera3D.new()
	view.add_child(eye)
	add_child(view)
	eye.cull_mask = theme.PIT | theme.ROAD | theme.REAL
	eye.near = 0.05
	for slug in options.get("cities", "").split(",", false):
		theme.cities_override = slug
		theme._go(slug)
		for i in 12:
			await get_tree().process_frame
		var seen: Array = SEEN + theme.ride.inside().values()
		var sheet := Image.create(size.x * 2, size.y * ceili(seen.size() / 2.0), false, Image.FORMAT_RGB8)
		for k in seen.size():
			var where: Transform3D = theme.ride.global_transform
			for i in 3:
				eye.fov = seen[k][2]
				where = theme.ride.global_transform
				eye.look_at_from_position(where * seen[k][0], where * seen[k][1])
				await get_tree().process_frame
			await RenderingServer.frame_post_draw
			var got := view.get_texture().get_image()
			got.convert(Image.FORMAT_RGB8)
			sheet.blit_rect(got, Rect2i(Vector2i.ZERO, size), Vector2i(k % 2, k / 2) * size)
		sheet.save_png("%s/car-%s.png" % [options.get("out", "user://"), slug])
		print("car ", slug)
	get_tree().quit()
