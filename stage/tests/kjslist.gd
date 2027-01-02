extends SceneTree
## Plays a film's feed to the real stage and writes what the kjslist theme does, frame by frame. First it writes down every page
## of the site at the widths that windows have.
## Run with --headless --fixed-fps, --script and, after --, --film=STEM --theme=kjslist.

const Window_ := preload("res://themes/kjslist/window.gd")
const Sheet := preload("res://themes/kjslist/sheet.gd")
const Type := preload("res://themes/kjslist/type.gd")
const Copy := preload("res://themes/kjslist/copy.gd")
const WIDTHS := [505.0, 1010.0]   ## A quarter of the screen or a column of it, and a whole row.

var stage: Node
var asked := false

func _initialize() -> void:
	var screen := SubViewport.new()   # Without a real one the window is tiny.
	screen.size = Vector2i(1920, 1080)
	root.add_child(screen)
	stage = load(ProjectSettings.get_setting("application/run/main_scene")).instantiate()
	screen.add_child(stage)
	var tones := Sheet.tones(Color("ff3a44"))
	for wide in WIDTHS:
		_tell("front", wide, Sheet.front(wide, "A Song With Quite a Long Name (Remix)", "Somebody and the Somebodies", tones))
		for section in Copy.SECTIONS:
			_tell("list " + section.name, wide, Sheet.listing(wide, section, tones))
			for n in section.posts.size():
				_tell("post " + section.posts[n][0], wide, Sheet.posting(wide, section, n, tones))

## Every text with where it starts and ends, every link's name, and every box, as [x, y, wide, tall].
func _tell(name_: String, wide: float, sheet: Sheet) -> void:
	print("PAGE ", JSON.stringify({name = name_, wide = wide, tall = sheet.tall, links = sheet.links.map(func(it): return it.name),
		texts = sheet._texts.map(func(it): return [it[0], it[1].x, it[1].y, it[1].x + Type.wide(it[0], it[2], it[4])]),
		boxes = sheet._boxes.map(func(it): return [it[0].position.x, it[0].position.y, it[0].size.x, it[0].size.y])}))

## Comes before the stage draws again, so this is the frame that has just been drawn.
func _process(_delta: float) -> bool:
	if stage.theme:
		print("FRAME ", JSON.stringify({bar = stage.bar, windows = stage.theme.pages.map(func(page: Window_) -> Dictionary:
			return {front = page.front, kind = page._kind, best = page.best, mails = page.mails, section = page.section().name,
				offers = page.offers.keys().map(func(id): return [id, page.offers[id].price, page.offers[id].shown, page.offers[id].place])})}))
	return false
