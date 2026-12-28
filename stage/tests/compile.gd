extends SceneTree
## Every script compiles and every theme folder is complete. Run with --headless --script.

func _init() -> void:
	var bad := 0
	for path in _scripts("res://"):
		var script: Script = load(path)
		if script == null or not script.can_instantiate():
			printerr("BROKEN ", path)
			bad += 1
	for name in DirAccess.get_directories_at("res://themes"):
		for file in ["theme.gd", "theme.json", "chant.gd"]:
			if not FileAccess.file_exists("res://themes/%s/%s" % [name, file]):
				printerr("MISSING themes/%s/%s" % [name, file])
				bad += 1
	print("scripts ", _scripts("res://").size(), " broken ", bad)
	quit(1 if bad else 0)

func _scripts(at: String) -> PackedStringArray:
	var found: PackedStringArray = []
	for file in DirAccess.get_files_at(at):
		if file.ends_with(".gd"):
			found.append(at.path_join(file))
	for folder in DirAccess.get_directories_at(at):
		if not folder.begins_with("."):
			found.append_array(_scripts(at.path_join(folder)))
	return found
