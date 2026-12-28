extends "res://themes/hackernews/theme.gd"
## The page of one post, another one for each mic. The thread below it is the karaoke: every line is a comment by
## the singer, and the others argue in between. The posts and all that is said about them are in posts.json.

const Rows := preload("res://themes/showpost/rows.gd")
const Post := preload("res://themes/showpost/window.gd")
const Book := preload("res://themes/showpost/book.gd")
const STAY := 14.0   ## Seconds of quiet before a window opens another post.

var book := Book.new()

func _init() -> void:
	titles = Rows.new(face("LinkSans"))

func _page() -> Control:
	var it := Post.new()
	it.book = book
	return it

func arranged() -> void:
	titles.tall = stage.size.y
	super()
	for i in 4:
		if not rects.has(i):
			pages[i].post = -1
	_deal()

func new_song() -> void:
	for it in pages:
		it.post = -1
	_deal()
	super()

## The first window gets the first post, the second one the second.
func _deal() -> void:
	for i in rects:
		if pages[i].post < 0:
			pages[i].turn(_free(-1, i))

## The next post after `from` that no window has open.
func _free(from: int, otherwise: int) -> int:
	var count := maxi(1, book.posts.size())
	for k in range(1, count + 1):
		var to := posmod(from + k, count)
		if not pages.any(func(it) -> bool: return it.post == to):
			return to
	return from if from >= 0 else otherwise % count

## The page blushes with every hit, but never so much that the selection is lost on it.
func warmth(lane: Lane) -> float:
	return lane.heat + 2.6 * smoothstep(0.0, 0.45, lane.cheer)

func tick(delta: float) -> void:
	super(delta)
	for i in rects:
		var it = pages[i]
		if it.quiet > STAY and stage.lanes[i].to_go > 6.0:
			it.quiet = 0.0
			var to := _free(it.post, i)
			if to != it.post:
				it.turn(to)
