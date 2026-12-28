extends Control
## One mic's dashboard, and the eye that looks at it: the whole page at rest, and only the post while there are words.

const Kit := preload("res://themes/tumblr/kit.gd")
const Copy := preload("res://themes/tumblr/copy.gd")
const Post := preload("res://themes/tumblr/post.gd")
const Gif := preload("res://themes/tumblr/gif.gd")
const TOP := 137.0         ## Where a post stands on the page, under the row of post types.
const PITCH := Post.HIGH + 20
const NAV := 62.0
const SIDE := 210.0
const NEAR := Vector2(639, 359)   ## How much of the page is in the window while somebody sings, and
const FAR := 508.0                ## how many points of its height at rest.
const SCROLL := 0.62       ## Seconds from one post to the next.
const EARLY := 0.34        ## It is nearly there on the bar line.
const LIKES := 6

var stage
var lane
var pick: Callable         ## Asks for the next GIF: one that is on no other page.
var inks := {}
var broad := false
var wide := 540.0          ## Of a card.
var sharp := 1.0           ## Points of the screen in one point of the page, up close.
var near := -1.0           ## 0 at rest to 1 up close, and below 0 before the first look.
var posts: Array[Post] = []
var post: Post             ## The one that is on.
var likes := []            ## Who pressed the heart: {who, sign, age, y}.
var liked := 4620          ## All of them, for the column on the right.
var _next: Post
var _page := Node2D.new()
var _top := Node2D.new()
var _side := Node2D.new()
var _edge := Node2D.new()
var _kinds := Node2D.new()
var _slide := 9.0          ## Seconds since the page began to move.
var _turned := -INF        ## The bar of the last new post.
var _many := 0             ## Posts so far.
var _drawn := -9.0         ## When the GIF last moved.
var _loud := Vector2.ZERO
var _hit := {age = 9.0, at = Vector2(0.5, 0.5), n = 0}
var _held := 9.0
var _won := 9.0
var _own_portrait := 0
var rate := 15.0

func _init(stage_, lane_, rect: Rect2, pick_: Callable) -> void:
	stage = stage_
	lane = lane_
	pick = pick_
	position = rect.position
	size = rect.size
	clip_contents = true
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	inks = Kit.inks(lane.color)
	broad = size.aspect() > 2.5
	wide = 800.0 if broad else 540.0
	sharp = size.y / NEAR.y if broad else minf(size.x / NEAR.x, size.y / NEAR.y)
	_own_portrait = [8, 7, 3, 5][lane.index]
	add_child(_page)
	var fine := 2 if Gif.HIGH * sharp > 520 else 1
	for n in 2:
		posts.append(Post.new(wide, sharp, inks, Gif.new(wide, fine, Kit.ramp(lane.color))))
		_page.add_child(posts[n])
	post = posts[0]
	_next = posts[1]
	_page.draw.connect(_draw_ground.bind(_page, 1500.0))
	_edge.draw.connect(_draw_edge)
	_top.draw.connect(_draw_top)
	_side.draw.connect(_draw_side)
	_kinds.draw.connect(_draw_kinds)
	for part in [_edge, _top, _kinds, _side]:
		_page.add_child(part)
	_open(post)
	_next.visible = false

func _open(it: Post) -> void:
	it.open(pick.call(), _many * 4 + lane.index + absi(stage.song.id.hash()) % 40)
	_many += 1

func page_wide() -> float:
	return 105 + wide + 12 + SIDE + 13

## Where the GIF is on the screen, up close. The words are set for this, wherever the page may be.
func picture() -> Rect2:
	var it := post.picture()
	return Rect2(position + _spot(it.position + Vector2(0, TOP), 1.0), it.size * sharp)

func _spot(at: Vector2, k: float) -> Vector2:
	var eye := _eye(k)
	return size / 2 + (at - Vector2(eye.x, eye.y)) * eye.z

## Where the eye is: the middle of what it sees, and how large.
func _eye(k: float) -> Vector3:
	var close := Vector3(page_wide() / 2 if broad else 332.5, TOP + Post.HIGH / 2, sharp)
	var wide_ := Vector3(page_wide() / 2, FAR / 2 - NAV, size.y / FAR)
	if not broad:
		wide_.z = minf(wide_.z, size.x / (page_wide() + 16))
	var z := wide_.z * pow(close.z / wide_.z, k)
	# The middle moves so that the zoom seems to pull towards one point.
	var u := (z - wide_.z) / maxf(0.001, close.z - wide_.z) * wide_.z / z * close.z / wide_.z
	return Vector3(lerpf(wide_.x, close.x, clampf(u, -0.2, 1.2)), lerpf(wide_.y, close.y, clampf(u, -0.2, 1.2)), z)

## The portrait beside the post, on the screen.
func face() -> Vector2:
	return position + _spot(Vector2(52, TOP + 32), _ease(near))

## Whether the page is on its way to somewhere.
func moving() -> bool:
	return near < 1 or _slide < SCROLL

static func _ease(t: float) -> float:
	return t * t * t * (t * (6 * t - 15) + 10)

func ease_off(level: int) -> void:
	rate = [15.0, 15.0, 12.0, 10.0, 8.0][level]

func step(delta: float, free: bool) -> void:
	var goal := 0.0 if free else 1.0
	# With words up, after a jump in the song, there is no time to travel.
	near = move_toward(near, goal, delta / (1.1 if free else 0.8)) if near >= 0 and not lane.shown else goal
	var eye := _eye(_ease(near))
	eye.z *= 1.0 + 0.010 * stage.thump * (1.0 - 0.6 * near)
	_page.scale = Vector2.ONE * eye.z
	_page.position = size / 2 - Vector2(eye.x, eye.y) * eye.z
	_scroll(delta, free)
	_listen(delta)
	for it in posts:
		if it.visible:
			it.step(delta)
	for n in likes.size():
		likes[n].age += delta
		likes[n].y = lerpf(likes[n].y, n, 1.0 - exp(-delta * 16.0))
	likes = likes.filter(func(it): return it.age < 9.0)
	_edge.queue_redraw()
	_kinds.visible = near < 1
	if _kinds.visible:
		_kinds.queue_redraw()

## To the next post, in time for a bar line, and not in the middle of a line that is being sung unless it has waited long.
## The page only scrolls while there is nothing to read. Otherwise white paper would pass behind the words, so the post
## changes where it stands.
func _scroll(delta: float, free: bool) -> void:
	_slide += delta
	if stage.bar < _turned - 0.5 or _turned == -INF:
		_turned = floorf(stage.bar) - lane.index
	if stage.rate > 0 and _slide > SCROLL:
		var line := ceilf(stage.bar + 0.01)
		if (line - stage.bar) / stage.tempo < EARLY and line - _turned >= 4:
			var busy: bool = lane.lines.any(func(it): return it.from < line - 0.12 and it.to > line + 0.12)
			if not busy or line - _turned >= 8:
				_turned = line
				_turn_to_next(free)
	if lane.shown:
		_slide = maxf(_slide, SCROLL)
	var t := clampf(_slide / SCROLL, 0, 1)
	# A short draw back, a push and a soft stop.
	var go := -0.035 * sin(PI * t / 0.22) if t < 0.22 else 1.0 - pow(1.0 - (t - 0.22) / 0.78, 4)
	post.position.y = TOP + PITCH * (1.0 - go)
	_next.position.y = TOP - PITCH * go
	_next.visible = t < 1

func _turn_to_next(free: bool) -> void:
	_open(_next)
	var was := post
	post = _next
	_next = was
	post.visible = true
	_side.queue_redraw()
	if free:
		_slide = 0.0
	else:
		post.load_over(was.gif, EARLY)
		_drawn = -9.0

## The GIF hears the singer, but only as often as it has a frame.
func _listen(delta: float) -> void:
	_hit.age += delta
	_held += delta
	_won += delta
	var word := 0.0
	for it in lane.line.get("words", []):
		if stage.bar >= it.from and stage.bar < it.to and stage.rate > 0:
			word = sin(PI * clampf((stage.bar - it.from) / maxf(0.01, it.to - it.from), 0.12, 0.88))
	var idle: float = 0.30 * (1.0 - lane.heat) * (0.5 - 0.5 * cos(stage.beat * PI / 2))
	var now := clampf(lane.voice.get("voice", 0.0) * 1.3 * minf(1.0, lane.heat * 1.5) + 0.22 * word + idle, 0, 1)
	_loud.x = lerpf(_loud.x, now, 1.0 - exp(-delta * (30.0 if now > _loud.x else 13.0)))
	_loud.y = lerpf(_loud.y, _loud.x, 1.0 - exp(-delta * 9.0))
	# Pages take turns, so that no frame has two GIFs to draw.
	var due := floorf((stage.clock + lane.index / 60.0) * rate)
	if due == _drawn:
		return
	_drawn = due
	var f := fposmod(stage.beat, 1.0)
	post.gif.turn({t = fposmod(stage.clock, 600.0), beat = stage.beat, go = floorf(stage.beat) + 1.0 - pow(1.0 - f, 3), pulse = stage.pulse, voice = _loud, heat = lane.heat,
		hit = Vector3(exp(-_hit.age * 4.5), _hit.at.x, _hit.at.y), held = exp(-_held * 1.6) if _held < 4 else 0.0, won = exp(-_won * 1.4) if _won < 4 else 0.0,
		prize = smoothstep(0.0, 0.7, _won) * (1.0 - smoothstep(6.0, 6.8, _won)), seed = float(_many % 7), since = maxf(0.0, (stage.bar - _turned) * 4)})

func landed(mark: Dictionary) -> void:
	var grade: int = mark.get("grade", 1)
	match mark.kind:
		0:
			_hit = {age = 0.0, at = Vector2(fposmod(_hit.n * 0.618, 1.0), fposmod(_hit.n * 0.414 + 0.2, 1.0)), n = _hit.n + 1}
			_press(0.6 + 0.2 * grade, 11 * grade + _hit.n % 7, Kit.HEART)
		1:
			_press(0.9, 40, Kit.REBLOG)
			post.say(_who(), Copy.NOTES[_hit.n % Copy.NOTES.size()])
		2:
			_held = 0.0
			_press(1.2, 120, Kit.REBLOG)
			post.say(_who(), Copy.NOTES[(_hit.n + 2) % Copy.NOTES.size()])
		3:
			_won = 0.0
			_press(1.4, 250 * grade, Kit.REBLOG)
			post.say(_who(), Copy.NOTES[(_hit.n + 4) % Copy.NOTES.size()])

func _press(much: float, many: int, sign_: int) -> void:
	post.press(much, many)
	liked += 1
	_side.queue_redraw()
	likes.push_front({who = _who(), sign = sign_, age = 0.0, y = -1.0})
	if likes.size() > LIKES:
		likes.pop_back()

func _who() -> int:
	return posmod(liked * 5 + lane.index * 3, 12)

func new_song() -> void:
	likes.clear()

## The page's own ground, lighter at the top, and the dark panel that everything lies on. Down to `foot`.
func _draw_ground(c: CanvasItem, foot: float) -> void:
	var far := 3000.0
	c.draw_rect(Rect2(-far, -900, 2 * far, 901), inks.top)
	var low: Color = inks.top.lerp(inks.low, minf(1.0, foot / 500))
	c.draw_polygon(PackedVector2Array([Vector2(-far, 0), Vector2(far, 0), Vector2(far, minf(foot, 500)), Vector2(-far, minf(foot, 500))]), PackedColorArray([inks.top, inks.top, low, low]))
	if foot > 500:
		c.draw_rect(Rect2(-far, 499, 2 * far, foot - 499), inks.low)
	c.draw_style_box(Kit.box(inks.page, 15), Rect2(0, 0, page_wide(), 60))
	c.draw_rect(Rect2(0, 30, page_wide(), foot - 30), inks.page)

## The portrait, the count in its place, and everybody who pressed the heart.
func _draw_edge() -> void:
	for it in posts:
		if it.visible and it != post:
			Kit.portrait(_edge, it.owner_(), Rect2(20, it.position.y, 64, 64))
	var mid := Vector2(52, post.position.y + 32)
	var loud: float = _loud.x * lane.heat
	if loud > 0.05:
		for k in 2:
			_edge.draw_style_box(Kit.box(Color(inks.pale, 0.28), 6 + 7 * loud), Rect2(mid - Vector2.ONE * (32 + (7 + 7 * k) * loud), Vector2.ONE * (64 + (14 + 14 * k) * loud)))
	if lane.count > 0 and stage.rate > 0:
		_count(mid)
	else:
		var size_: float = 64 * (1.0 + 0.06 * loud)
		Kit.portrait(_edge, post.owner_(), Rect2(mid - Vector2.ONE * size_ / 2, Vector2.ONE * size_))
	for n in range(likes.size() - 1, -1, -1):
		var it: Dictionary = likes[n]
		var come := clampf(it.age / 0.16, 0, 1)
		var grow := (0.4 + 0.6 * come + 0.35 * sin(PI * clampf(it.age / 0.34, 0, 1)))
		var fade := minf(clampf((9.0 - it.age) / 0.6, 0, 1), clampf(LIKES - it.y - 0.2, 0, 1)) * come
		var spot := Vector2(52, TOP + 104 + 43 * maxf(0.0, it.y))
		Kit.portrait(_edge, it.who, Rect2(spot - Vector2.ONE * 17 * grow, Vector2.ONE * 34 * grow), Color(1, 1, 1, fade))
		var badge := spot + Vector2(16, 13) * grow
		_edge.draw_circle(badge, 9.5 * grow, Color(1, 1, 1, fade), true, -1, true)
		Kit.icon(_edge, it.sign, badge + Vector2(0, 0.6), 12.5 * grow, Color(inks.link, fade))

## The portrait has turned over and has a number on its back. It turns just before the beat, so that the next one is up on it.
func _count(mid: Vector2) -> void:
	var turn: float = clampf((lane.into - 0.84) / 0.16, 0, 1) if lane.count > 1 else 0.0
	var wide_ := maxf(0.04, absf(cos(PI * turn)))
	var big: float = 70 + 14 * exp(-lane.into * 5.0)
	_edge.draw_style_box(Kit.box(Color(0, 0, 0, 0.25), 8), Rect2(mid - Vector2(wide_, 1) * big / 2 + Vector2(0, 3), Vector2(wide_, 1) * big))
	_edge.draw_style_box(Kit.box(Kit.PAPER, 8), Rect2(mid - Vector2(wide_, 1) * big / 2, Vector2(wide_, 1) * big))
	if wide_ > 0.2:
		var font := Kit.type("bold")
		var px := roundi(62 * sharp)
		var text := str(lane.count if turn < 0.5 else lane.count - 1)
		_edge.draw_set_transform(mid, 0, Vector2(wide_, 1) / sharp * big / 70)
		_edge.draw_string(font, Vector2(-font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / 2, px * 0.36), text, HORIZONTAL_ALIGNMENT_LEFT, -1, px, inks.link)
		_edge.draw_set_transform(Vector2.ZERO)

## A heart as large as the picture, behind the words, when a good line ends.
func pop(canvas: CanvasItem) -> void:
	if _won > 0.75:
		return
	var t := _won / 0.75
	var u := minf(t / 0.35, 1.0) - 1.0
	var mid := position + _page.position + (post.position + post.picture().get_center()) * _page.scale
	Kit.icon(canvas, Kit.HEART, mid, 235 * _page.scale.x * (1.0 + 1.7 * u * u * u + 0.7 * u * u), Color(inks.link.darkened(0.15), 0.72 * (1.0 - smoothstep(0.55, 1.0, t))))

## The name of the site, the links and the row of post types. Posts pass under it.
func _draw_top() -> void:
	var c := _top
	var all := page_wide()
	_draw_ground(c, TOP - 10)
	Kit.write(c, "tumblr.", Vector2(20, -14), 37, Color(0, 0, 0, 0.30), sharp, "logo")
	Kit.write(c, "tumblr.", Vector2(20, -16), 37, Color(1, 1, 1, 0.96), sharp, "logo")
	var x := all - 210.0
	for n in range(Copy.PAGES.size() - 1, -1, -1):
		var long := Kit.write(c, Copy.PAGES[n], Vector2(x, -27), 15, Color.WHITE if n == 0 else Color(1, 1, 1, 0.55), sharp, "bold", HORIZONTAL_ALIGNMENT_RIGHT)
		if n == 0:
			var mid := x - long / 2
			c.draw_colored_polygon(PackedVector2Array([Vector2(mid - 11, 1), Vector2(mid, -10), Vector2(mid + 11, 1)]), inks.page)
			c.draw_style_box(Kit.box(Color.WHITE, 3), Rect2(x - 12, -56, 22, 15))
			c.draw_colored_polygon(PackedVector2Array([Vector2(x - 6, -42), Vector2(x + 3, -42), Vector2(x - 5, -36)]), Color.WHITE)
			Kit.write(c, "10", Vector2(x - 1, -44), 12, inks.link, sharp, "bold", HORIZONTAL_ALIGNMENT_CENTER)
		x -= long + 26
	for n in 5:
		Kit.icon(c, [Kit.LIST, Kit.MAIL, Kit.HELP, Kit.GEAR, Kit.POWER][n], Vector2(all - 180 + 41 * n, -32), 20, Color(1, 1, 1, 0.58))
	Kit.portrait(c, _own_portrait, Rect2(20, 20, 64, 64))
	c.draw_colored_polygon(PackedVector2Array([Vector2(96, 52), Vector2(106, 42), Vector2(106, 62)]), Kit.PAPER)
	c.draw_style_box(Kit.box(Kit.PAPER, 10, inks.foot), Rect2(105, 20, wide, 97))
	for n in range(1, 7):
		c.draw_rect(Rect2(109 + _cell() * n, 34, 1, 68), Color(0, 0, 0, 0.07))

func _cell() -> float:
	return (wide - 8) / 7

## The seven kinds of post. One after the other hops on the beat, while the page has nothing else to do.
func _draw_kinds() -> void:
	var c := _kinds
	var f := fposmod(stage.beat, 1.0)
	for n in 7:
		var mid := 109 + _cell() * (n + 0.5)
		var on: bool = stage.rate > 0 and posmod(floori(stage.beat), 7) == n
		var hop := 13.0 * sin(PI * minf(f / 0.55, 1.0)) if on else 0.0
		var squash := 0.16 * sin(PI * clampf((f - 0.5) / 0.3, 0, 1)) if on else 0.0
		if n == 0:
			Kit.write(c, "Aa", Vector2(mid, 69 - hop), 37, Color("444444"), sharp, "bold", HORIZONTAL_ALIGNMENT_CENTER)
		else:
			c.draw_set_transform(Vector2(mid, 75 - hop), 0, Vector2(1 + squash, 1 - squash))
			Kit.icon(c, Kit.CAMERA + n - 1, Vector2(0, -19), 38)
			c.draw_set_transform(Vector2.ZERO)
		Kit.write(c, ["Text", "Photo", "Quote", "Link", "Chat", "Audio", "Video"][n], Vector2(mid, 98), 14.5, Color("777777"), sharp, "plain", HORIZONTAL_ALIGNMENT_CENTER)

## The column on the right: numbers, the radar and some blogs to follow.
func _draw_side() -> void:
	var c := _side
	var x := 105 + wide + 12
	_module(c, Rect2(x, 20, SIDE, 97))
	for n in 3:
		var y := 20 + 32.3 * n
		if n:
			_rule(c, x, y)
		Kit.icon(c, [Kit.PERSON, Kit.HEART, Kit.TAG][n], Vector2(x + 20, y + 16), 17, Color(1, 1, 1, 0.6))
		Kit.write(c, ["Following 587 blogs", "Liked %s posts" % Kit.comma(liked), "#karaoke"][n], Vector2(x + 38, y + 21), 13, Color(1, 1, 1, 0.86), sharp)
	_module(c, Rect2(x, TOP, SIDE, 176))
	Kit.write(c, "RADAR", Vector2(x + 11, TOP + 20), 11, Color(1, 1, 1, 0.55), sharp)
	var plates := ["moon", "pines", "nebula", "bokeh"]
	var plate := Gif.Scenes.plate(plates[(_many + lane.index) % 4])
	var part := Rect2(Vector2(0, 0.22) * plate.get_size(), Vector2(plate.get_width(), plate.get_width() * 112.0 / 190))
	c.draw_rect(Rect2(x + 10, TOP + 29, 190, 112), inks.deep)
	c.draw_texture_rect_region(plate, Rect2(x + 10, TOP + 29, 190, 112), part, lane.color.lerp(Color.WHITE, 0.15))
	Kit.write(c, Copy.RADAR[_many % 3], Vector2(x + 11, TOP + 161), 12, Color(1, 1, 1, 0.8), sharp, "plain")
	_module(c, Rect2(x, TOP + 192, SIDE, 154))
	Kit.write(c, "RECOMMENDED BLOGS", Vector2(x + 11, TOP + 212), 11, Color(1, 1, 1, 0.55), sharp)
	for n in 3:
		var y := TOP + 222 + 41 * n
		var who := posmod(_many * 3 + n * 5 + lane.index, 12)
		_rule(c, x, y)
		Kit.portrait(c, who, Rect2(x + 10, y + 6, 29, 29))
		Kit.write(c, Copy.BLOGS[who], Vector2(x + 47, y + 25), 12, Color(1, 1, 1, 0.86), sharp)

func _module(c: CanvasItem, at: Rect2) -> void:
	c.draw_style_box(Kit.box(inks.side, 5), at)

func _rule(c: CanvasItem, x: float, y: float) -> void:
	c.draw_rect(Rect2(x, y - 1, SIDE, 1), Color(0, 0, 0, 0.13))
	c.draw_rect(Rect2(x, y, SIDE, 1), Color(1, 1, 1, 0.06))
