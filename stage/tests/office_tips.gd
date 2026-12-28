extends SceneTree
## The order in which the office theme's helper says his lines, for tests/test_stage_office.py. Every other time there is
## only a short rest, so that he has to leave longer lines for later.

func _init() -> void:
	var tips: Script = load("res://themes/office/tips.gd")
	var shown := []
	for n in tips.book().ends.size() * 6:
		var line: int = tips.pick(4.7 if n % 2 else 6.0, OS.get_cmdline_user_args()[0])
		if line >= 0:
			tips.spend(line)
			shown.append(line)
	print("SHOWN ", shown)
	quit()
