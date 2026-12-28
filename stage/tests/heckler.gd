extends SceneTree
## Plays a film's feed to the real stage and writes what stands in each bar of the hackernews theme, frame by frame.
## Run with --headless --fixed-fps, --script and, after --, --film=STEM --theme=hackernews.

const Page := preload("res://themes/hackernews/window.gd")

var stage: Node
var notebook: Notebook

func _initialize() -> void:
	var screen := SubViewport.new()   # Without a real one the window is tiny.
	screen.size = Vector2i(1920, 1080)
	root.add_child(screen)
	stage = load(ProjectSettings.get_setting("application/run/main_scene")).instantiate()
	screen.add_child(stage)

## Comes before the stage draws again, so this is the frame that has just been drawn.
func _process(_delta: float) -> bool:
	if not stage.theme:
		return false
	if notebook:
		print("BARS ", JSON.stringify({bar = stage.bar, windows = stage.theme.pages.map(func(page: Page) -> Dictionary:
			return {mark = _mark(page), wide = page.size.x, titles = page.front, karma = page.karma, words = notebook.said.get(page, [])})}))
		notebook.said.clear()
	else:
		notebook = Notebook.new()
		for page in stage.theme.pages:
			page.type = notebook
	return false

## The square of the site's mark, as [left, top, right, foot].
func _mark(page: Page) -> Array:
	var u: float = minf(page.unit, page.seat.bar) * (1.0 + 0.022 * stage.thump)
	var at := Page.Mark.square(2.5 * u, 24 * u)
	return [at.position.x, at.position.y, at.end.x, at.end.y]

## The page's type, which also remembers what it wrote in the bar: [text, from, to].
class Notebook extends "res://themes/hackernews/type.gd":
	var said := {}
	func put(canvas: CanvasItem, text: String, at: Vector2, px: float, color: Color, heavy := false, narrow := 1.0) -> float:
		var to := super(canvas, text, at, px, color, heavy, narrow)
		if canvas is Page and at.y < 24 * canvas.seat.bar:
			said.get_or_add(canvas, []).append([text, at.x, to])
		return to
