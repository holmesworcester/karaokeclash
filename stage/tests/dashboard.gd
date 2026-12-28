extends SceneTree
## The page of the realtumblr theme, close up as somebody sings, in windows of every shape. This writes where on the
## screen the things are that a singer looks for. Run with --headless --script.

const Board := preload("res://themes/realtumblr/board.gd")
const Post := preload("res://themes/realtumblr/post.gd")
const Scenes := preload("res://themes/realtumblr/scenes.gd")
const WINDOWS := {one = Vector2(1920, 1080), two = Vector2(1920, 540), four = Vector2(960, 540)}

func _init() -> void:
	var seen := []
	for name_ in WINDOWS:
		for index in 4:
			for rows in [2, 3, 4]:
				seen.append(_look(name_, index, rows))
	print("DASHBOARD ", JSON.stringify(seen))
	print("PHOTOS ", JSON.stringify(Scenes.ALL.values().map(func(kind): return kind.map(func(one): return one[0]))))
	quit()

func _look(name_: String, index: int, rows: int) -> Dictionary:
	var line := {id = 1, row = 0, from = 1.0, to = 2.0, at = 0.0, until = 3.0, words = []}
	var stage := {song = {id = "demo"}, bar = 0.0, beat = 0.0, clock = 0.0, rate = 1.0, tempo = 0.5, pulse = 0.0}
	var lane := {index = index, color = Color.RED, rows = rows, shown = [], lines = [line], line = {}, heat = 0.0, voice = {}, count = 0}
	var scenes := ["shoes", "denim", "shades", "pug", "hats"]
	var at := [0]
	var board := Board.new(stage, lane, Rect2(Vector2.ZERO, WINDOWS[name_]), func():
		at[0] += 1
		return scenes[at[0] % 5])
	root.add_child(board)
	var far := {}
	for k in 60:   # At rest, and then a singer's turn comes.
		board.step(1.0 / 30, k < 30)
		if k == 29:
			far = _where(board)
	lane.shown = [line]
	for kind in [0, 1, 2, 3, 2, 3]:   # Notes, and lines that went well. Each may add a tag.
		board.landed({kind = kind, grade = 3})
		board.step(1.0 / 30, false)
	var cuts := [board.post.gifs.map(func(it): return it.shots)]
	for r in [0, 0, 1, 0, 1, 1]:   # Lines do not always come in the order of their rows.
		board.post.cut(r)
		cuts.append(board.post.gifs.map(func(it): return it.shots))
	var it := _where(board).merged({cuts = cuts, window = name_, index = index, rows = rows, size = [WINDOWS[name_].x, WINDOWS[name_].y], far = far})
	board.free()
	return it

func _where(board) -> Dictionary:
	var post = board.post
	var foot: float = post.high - Post.FOOT
	var spots := {
		notes = Rect2(Post.LEFT, foot + 14, 90, 17), signs = Rect2(Post.LEFT + Post.WIDE - 96, foot + 11, 96, 24),
		portrait = Rect2(20, post.sunk, 64, 64)}
	for r in post.gifs.size():
		spots["line %d" % r] = post.strip(r)
	var said := {tags = post.tags.size(), face = [board.face().x, board.face().y]}
	for key in spots:
		var on: Rect2 = Rect2(board._page.position + (post.position + spots[key].position) * board._page.scale, spots[key].size * board._page.scale)
		said[key] = [on.position.x, on.position.y, on.end.x, on.end.y]
	return said
