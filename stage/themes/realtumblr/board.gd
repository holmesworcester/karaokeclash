extends Control
## One mic's dashboard, and the eye that looks at it: the whole page at rest, and only the GIF set while there are words.

const Kit := preload("res://themes/realtumblr/kit.gd")
const Copy := preload("res://themes/realtumblr/copy.gd")
const Frame := preload("res://themes/realtumblr/frame.gd")
const Post := preload("res://themes/realtumblr/post.gd")
const Talk := preload("res://themes/realtumblr/talk.gd")
const Set := preload("res://themes/realtumblr/set.gd")
const Gif := preload("res://themes/realtumblr/gif.gd")
const TOP := 212.0         ## Where the first post stands on the page.
const NEAR := Rect2(14, -3, 640, 360)      ## What is in the window while somebody sings, from the post's upper edge,
const BROAD := Rect2(16, 41, 853.4, 240)   ## and in a window over the whole width: from the first GIF to the notes and the heart.
const FAR := 540.0         ## How many points of the page's height are in the window at rest: the real size.
const SCROLL := 0.55       ## Seconds from one post to the next.
const EARLY := 0.34        ## It is nearly there on the bar line.

var stage
var lane
var pick: Callable         ## Asks for the next scene: one that is on no other page.
var near := -1.0           ## 0 at rest to 1 up close, and below 0 before the first look.
var rate := 12.0           ## Frames a second, for a GIF.
var post: Set              ## The one that the words are in.
var _broad := false
var _view: Rect2
var _page := Node2D.new()
var _frame := Frame.new()
var _posts: Array[Post] = []
var _racks := []           ## Two sets of GIFs: one is up while the other waits or comes in.
var _at := 0               ## The post that the page has scrolled to.
var _from := 0.0
var _scroll := 0.0
var _slide := 9.0          ## Seconds since the page began to scroll.
var _turned := -INF        ## The bar of the last change.
var _many := 0             ## Sets so far,
var _said := 0             ## and other posts.
var _rows := []            ## Which line each GIF has as its caption.
var _dim := []             ## How far each is darkened for it.
var _loud := 0.0
var _hit := {age = 9.0, at = Vector2(0.5, 0.5), n = 0}
var _held := 9.0
var _won := 9.0

func _init(stage_, lane_, rect: Rect2, pick_: Callable) -> void:
	stage = stage_
	lane = lane_
	pick = pick_
	position = rect.position
	size = rect.size
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_broad = size.aspect() > 2.5
	_view = BROAD if _broad else NEAR
	add_child(_page)
	_frame.tone = lane.color
	_frame.own = [8, 7, 3, 5][lane.index]
	_frame.fresh = 3 + 4 * lane.index
	_page.add_child(_frame)
	_said = lane.index * 3
	_many = lane.index * 4 + absi(stage.song.id.hash()) % 40
	_build()

## GIFs for as many lines as this song has in a window, and a page with nothing else on it yet.
func _build() -> void:
	for it in _posts:
		it.queue_free()
	for rack in _racks:
		for gif in rack:
			gif.queue_free()
	_posts.clear()
	_at = 0
	_racks = [[], []]
	_rows = []
	_dim = []
	var n: int = lane.rows
	var tall := floorf(((168.0 if _broad else 216.0) + 20 - 10 * (n - 1)) / n)
	var fine := 2 if _close() > 2.4 else 1
	for r in n:
		_rows.append(-1)
		_dim.append(0.0)
		for rack in _racks:
			rack.append(Gif.new(Vector2i(500, int(tall)) * fine, Kit.ramp(lane.color)))
			add_child(rack[-1])
	post = _new_set()
	_put(post)

func _close() -> float:
	return minf(size.x / _view.size.x, size.y / _view.size.y)

func _new_set() -> Set:
	var it := Set.new(_tall(), _sharp(), lane.color)
	it.bare = _broad
	it.open(pick.call(), _spare(), _many)
	_many += 1
	return it

func _tall() -> float:
	return _racks[0][0].size.y * 500.0 / _racks[0][0].size.x

## The GIFs that no post has.
func _spare() -> Array:
	return _racks[1] if _posts.any(func(it): return it is Set and it.gifs == _racks[0]) else _racks[0]

## Under all others.
func _put(it: Post) -> void:
	it.position.y = _posts[-1].position.y + _posts[-1].high + 20 if _posts else TOP
	_posts.append(it)
	_page.add_child(it)

## Enough of the page to stand at the post that the page scrolls to.
func _fill() -> void:
	while _posts.size() <= _at or _posts[-1].position.y + _posts[-1].high < _posts[_at].position.y + FAR:
		if _posts[-1] is Set:
			_put(Talk.new(Copy.TALKS[_said % Copy.TALKS.size()], _sharp()))
			_said += 1
		else:
			_put(_new_set())

func _drop(it: Post) -> void:
	_posts.erase(it)
	it.queue_free()

## Up close nobody sees where on the page it is, so this post becomes the first again.
func _home() -> void:
	for it in _posts.duplicate():
		if it != post:
			_drop(it)
	post.position.y = TOP
	_at = 0
	_from = 0.0
	_scroll = 0.0
	_slide = SCROLL
	_frame.turn += 1
	_frame.queue_redraw()

## Where the GIF for this row is on the screen, up close. The words are set for this, wherever the page may be.
func strip(r: int) -> Rect2:
	var it := post.strip(mini(r, post.gifs.size() - 1))
	return Rect2(position + (it.position - _view.position) * _close(), it.size * _close())

## Where the eye is: the middle of what it sees, and how large.
func _eye(k: float) -> Vector3:
	var close := Vector3(_view.get_center().x, post.position.y + _view.get_center().y, _close())
	var far := Vector3(Frame.WIDE / 2, _scroll + FAR / 2, size.y / FAR)
	var z := far.z * pow(close.z / far.z, k)
	# The middle moves so that the zoom seems to pull towards one point.
	var u := (z - far.z) / maxf(0.001, close.z - far.z) * close.z / z
	return Vector3(lerpf(far.x, close.x, u), lerpf(far.y, close.y, u), z)

## The portrait beside the post, on the screen.
func face() -> Vector2:
	return position + _page.position + (post.position + Vector2(52, 32 + post.sunk)) * _page.scale

func ease_off(level: int) -> void:
	rate = [12.0, 12.0, 10.0, 8.0, 6.0][level]

func step(delta: float, free: bool) -> void:
	if lane.rows != _rows.size():
		_build()
	var was := near
	if not free and near == 0:
		post = _nearest()
	# With words up, after a jump in the song, there is no time to travel.
	var goal := 0.0 if free else 1.0
	near = move_toward(near, goal, delta / (1.0 if free else 0.8)) if near >= 0 and not lane.shown else goal
	if near == 1 and was < 1:
		_home()
	if near == 0 and was > 0:
		_turned = floorf(stage.bar)
	_turn(delta, free)
	var k := near * near * near * (near * (6 * near - 15) + 10)
	_sink((_view.position.y + 5) * k if _broad else 0.0)
	var eye := _eye(k)
	_page.scale = Vector2.ONE * eye.z
	_page.position = size / 2 - Vector2(eye.x, eye.y) * eye.z
	if near == 0 or near == 1:
		_page.position = _page.position.round()
	_sharpen()
	_hear(delta)

## The portrait counts in, so it comes along when the eye goes below it.
func _sink(to: float) -> void:
	if post.sunk != to:
		post.sunk = to
		post.queue_redraw()

func _nearest() -> Set:
	var best: Set = post
	for it in _posts:
		if it is Set and absf(it.position.y - _scroll) < absf(best.position.y - _scroll):
			best = it
	return best

## Type is set anew for the size at which it stands still.
func _sharp() -> float:
	return size.y / FAR if near == 0 else _close()

func _sharpen() -> void:
	if _frame.sharp == _sharp():
		return
	for it in [_frame] + _posts:
		it.sharp = _sharp()
		it.queue_redraw()

## On a bar line. At rest the page scrolls to its next post. With words up it never does, because white paper would
## pass behind them: another set loads in the same place, but not in the middle of a line unless it has waited long.
func _turn(delta: float, free: bool) -> void:
	_slide += delta
	if stage.bar < _turned - 0.5 or _turned == -INF:
		_turned = floorf(stage.bar) + lane.index
	var line := ceilf(stage.bar + 0.01)
	if stage.rate > 0 and _slide > SCROLL and (line - stage.bar) / stage.tempo < EARLY:
		if free and near == 0 and line - _turned >= 4:
			_turned = line
			_go_on()
		elif near == 1 and line - _turned >= 8:
			if line - _turned >= 12 or not lane.lines.any(func(it): return it.from < line - 0.12 and it.to > line + 0.12):
				_turned = line
				post.load_over(pick.call(), _spare(), _many)
				_many += 1
	var t := 1.0 - pow(1.0 - clampf(_slide / SCROLL, 0, 1), 4)
	_scroll = lerpf(_from, _posts[_at].position.y - 20 if _at else 0.0, t)

func _go_on() -> void:
	while _at > 0 and _posts[0].position.y + _posts[0].high < _scroll + 1:
		if _posts[0] == post:
			var sets := _posts.filter(func(it): return it is Set)
			if sets.size() < 2:
				break
			post = sets[1]
		_drop(_posts[0])
		_at -= 1
	_at += 1
	_from = _scroll
	_slide = 0.0
	_fill()
	_frame.fresh += 1
	_frame.queue_redraw()

## The GIFs hear the singer, but only as often as they have a frame, and only the one whose line it is.
func _hear(delta: float) -> void:
	_hit.age += delta
	_held += delta
	_won += delta
	var word := 0.0
	for it in lane.line.get("words", []):
		if stage.bar >= it.from and stage.bar < it.to and stage.rate > 0:
			word = sin(PI * clampf((stage.bar - it.from) / maxf(0.01, it.to - it.from), 0.12, 0.88))
	var now := clampf(lane.voice.get("voice", 0.0) * 1.3 * minf(1.0, lane.heat * 1.5) + 0.22 * word, 0, 1)
	_loud = lerpf(_loud, now, 1.0 - exp(-delta * (30.0 if now > _loud else 13.0)))
	var live: int = lane.line.get("row", 0)
	for r in _rows.size():
		var up: Array = lane.shown.filter(func(it): return it.row == r)
		_dim[r] = move_toward(_dim[r], 1.0 if up else 0.0, delta * 5)
		if up and up[-1].id != _rows[r]:
			_rows[r] = up[-1].id
			post.cut(r)
	for it in _posts:
		if it is Set:
			it.step(delta, lane.count if it == post and stage.rate > 0 else 0, snappedf(_loud * lane.heat, 0.34))
			if it.position.y * _page.scale.y + _page.position.y < size.y:
				_play(it, live if it == post else -1)

## All in turn, so that no frame has many of them to draw.
func _play(it: Set, live: int) -> void:
	for r in it.gifs.size():
		var due := floorf((stage.clock + (lane.index + 4 * r) / 60.0) * rate)
		if due == it.gifs[r].due:
			continue
		it.gifs[r].due = due
		var mine := 1.0 if r == live else 0.0
		var idle: float = 0.80 * pow(0.5 - 0.5 * cos((stage.beat + r) * PI / 2), 2)
		it.gifs[r].turn(stage.beat, {pulse = stage.pulse, voice = maxf(_loud * mine, idle * (1.0 - 0.7 * lane.heat)), heat = lane.heat * mine, dim = _dim[r],
			hit = Vector3(exp(-_hit.age * 4.5) * mine, _hit.at.x, _hit.at.y), held = exp(-_held * 1.6) * mine if _held < 4 else 0.0, won = exp(-_won * 1.4) * mine if _won < 4 else 0.0,
			prize = smoothstep(0.0, 0.7, _won) * (1.0 - smoothstep(6.0, 6.8, _won)), seed = float(it.gifs[r].shots[0])})

## What people do when somebody sings well: the heart, the arrows, one more tag. Each is a note.
func landed(mark: Dictionary) -> void:
	var grade: int = mark.get("grade", 1)
	match mark.kind:
		0:
			_hit = {age = 0.0, at = Vector2(fposmod(_hit.n * 0.618, 1.0), fposmod(_hit.n * 0.414 + 0.2, 1.0)), n = _hit.n + 1}
			post.press(0.4 + 0.2 * grade, 3 * grade + _hit.n % 5)
		1:
			post.press(0.8, 14)
			post.share()
		2:
			_held = 0.0
			post.press(1.0, 41)
			post.add(Copy.ADDED[(_hit.n + 1) % Copy.ADDED.size()])
		3:
			_won = 0.0
			post.press(1.0, 87 * grade)
			post.add(Copy.ADDED[0] if grade > 2 else Copy.ADDED[_hit.n % Copy.ADDED.size()])
	_frame.liked += 1
	if _broad:
		_frame.queue_redraw()
