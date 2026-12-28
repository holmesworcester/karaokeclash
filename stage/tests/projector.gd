extends SceneTree
## Plays the film "x" as a film of the stage does, and says which picture was up at each moment.
## godot --headless -s tests/projector.gd -- PICK SECONDS STEP THRIFT

const Film := preload("res://core/film.gd")

func _init() -> void:
	var asked := OS.get_cmdline_user_args()
	var film := Film.new()
	film.play("x", float(asked[0]))
	film.thrift = asked[3] == "1"
	var shown := []
	var here := []
	var step := float(asked[2])
	for n in int(float(asked[1]) / step):
		film.tick(5.0 + n * step, step, true)
		shown.append(film.up.get_pixel(9, 9).r8 - 16 if film.up else -1)
		here.append(film.here())
	print(JSON.stringify({legs = film._legs, shown = shown, here = here}))
	film.close()
	quit()
