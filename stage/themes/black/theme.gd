extends "res://themes/classic/theme.gd"
## The ordinary karaoke letters on pure black, and nothing else: no title, no lines between windows.

func _ready() -> void:
	handoffs = false
	big_face = "Poppins"
	# Not a `backdrop`, which would take on the color of the mic.
	sheet(-10, func(canvas: Control) -> void: canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color.BLACK))
	words_on_top()

func new_song() -> void: pass
func tick(_delta: float) -> void: pass

func title_card() -> float:
	return 0.0
