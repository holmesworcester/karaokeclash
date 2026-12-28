extends SceneTree
## Plays the four sessions of the realtmux theme and writes what each pane shows, as text. Run with --headless --script.

const Ink := preload("res://themes/realtmux/ink.gd")
const Agent := preload("res://themes/realtmux/agent.gd")

func _init() -> void:
	var sessions: Array = JSON.parse_string(FileAccess.get_file_as_string("res://themes/realtmux/sessions.json"))
	for session in sessions:
		var agent := Agent.new(Text.new(), session, 0)
		agent.fit(87, 24)
		agent.rehearse()
		var shown := []
		for beat in 1500:   # First somebody sings without a break, then with pauses.
			agent.singing = beat < 700 or beat % 150 > 40
			agent.covered = agent.singing
			if beat > 700 and beat % 150 == 41:
				agent.wake()
			agent.advance()
			agent.tick(0.5, beat, true)
			shown.append({beat = beat, covered = agent.covered, asking = agent.asking, spinner = agent._spinner(), rows = agent.screen()})
		print("SCREENS ", JSON.stringify({window = session.window, steps = session.steps.size(), screens = shown}))
	quit()

## Stands in for the atlas: a row stays the text that it is.
class Text:
	const NAMES := Ink.NAMES
	func style(fg, bg = 0, bold := false) -> int:
		return Ink.style(fg, bg, bold)
	func row(runs: Array, cols: int, _ground := 0) -> String:
		var line := ""
		for k in range(0, runs.size(), 2):
			line += runs[k]
		return line.left(cols)
