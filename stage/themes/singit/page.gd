extends Control
## One singer's window: the site, so close up that the first post fills it. All places and sizes are in
## the site's own points of 2008, as its style sheet had them, times `u`. Only the lyrics are larger.

const Arrow := preload("res://themes/singit/arrow.gd")
const Ink := preload("res://themes/singit/ink.gd")
const Wit := preload("res://themes/singit/wit.gd")
const Thread_ := preload("res://themes/singit/thread.gd")
const HEAD := 23.0      ## The header, and
const GUTTER := 55.0    ## the rank, the arrows and the score.
const MID := 32.5       ## The middle of the arrows.
const SMALL := 34.0     ## Three lines of small type.
const LAST := 5         ## Where a post waits for its turn.
const TURN := 2.0       ## Bars of silence that make a new turn.
const FAR := 0.64       ## The size of the other posts.
const FLIGHT := 0.2     ## Seconds that a vote takes from the word to the arrow.
const TABS := ["what's hot", "new", "rising", "controversial", "top"]
const SHORT_TABS := ["what's hot", "new", "rising"]

var stage: Node
var lane
var ink: Ink
var plain: Font
var bold: Font
var arial: Font
var logo: Font
var singer: Texture2D     ## Howl.
var pictures := {}
var coarse := 0
var u := 4.0
var wide := 240.0        ## The window, in the site's points.
var high := 135.0
var em := 64             ## The title's size on the screen, at most.
var brow := 60.0         ## Where the title starts,
var foot := 80.0         ## and where its last line ends.
var shade := Rect2()     ## The quiet ground under it, on the screen,
var still := 0.0         ## and how much of that there is.
var due := false         ## Words are up, or will be in a moment.
var card := 0.0          ## How much of the song's own title shows.

var score := 0.0
var score_to := 0.0
var talk := 0.0
var talk_to := 0.0
var _posts: Array[Dictionary] = []
var _thread := Thread_.new()
var _votes: Array[Dictionary] = []
var _rings: Array[float] = []
var _rise := 0.0
var _hop := [0.0, 0.0]     ## Springs: where it is, and how fast it moves.
var _ours := [0.0, 0.0]
var _open := [1.0, 0.0]
var _digit := [0.0, 0.0]
var _tab := [0.0, 0.0]
var _like := 0.0
var _fire := 0.0
var _place := LAST
var _said := 1
var _sweep := 9.0
var _drip := 0.0
var _fresh := true
var _rng := RandomNumberGenerator.new()
var _on: CanvasItem = self   ## What is being painted on.
var _above: Control          ## The posts over ours, the ones under it, the wheels of the score,
var _below: Control          ## the header and the comments. Each is cut off at its own edge.
var _wheels: Control
var _talk: Control

func _ready() -> void:
	_above = _layer(func(): _others(0.0))
	_below = _layer(func(): _others(_ours[0]))
	_wheels = _layer(_score)
	_talk = _layer(_navigation)

func _navigation() -> void:
	if _open[0] > 0.005:
		_thread.paint(self, (1.0 - _open[0]) * high)
	if _open[0] > 0.5:
		header(0, Thread_.TABS, 0)
	else:
		header(0, TABS if wide > 400 else SHORT_TABS, _tab[0])

func _layer(painter: Callable) -> Control:
	var it := Control.new()
	it.clip_contents = true
	it.mouse_filter = Control.MOUSE_FILTER_IGNORE
	it.draw.connect(func():
		_on = it
		it.draw_set_transform(-it.position)
		painter.call()
		_on = self)
	add_child(it)
	return it

func dress(rect: Rect2, color: Color) -> void:
	position = rect.position
	size = rect.size
	ink = Ink.new(color)
	em = int(minf(rect.size.y * 0.15, rect.size.x * 0.068))
	u = minf(rect.size.x / 300, rect.size.y / 165)
	wide = rect.size.x / u
	high = rect.size.y / u
	_fresh = true

func forget() -> void:
	_rng.seed = lane.index * 77 + 5
	score = 1184.0 + 311 * lane.index
	score_to = score
	talk = 204.0 + 87 * lane.index
	talk_to = talk
	_posts.clear()
	for n in 8:
		var k: int = (n * 3 + lane.index * 5) % Wit.POSTS.size()
		_posts.append({post = Wit.POSTS[k], y = [0.0, 0.0], score = 940.0 - n * 97 + _rng.randi_range(0, 60), lit = 0.0})
	_votes.clear()
	_thread.start(lane.index)
	_fresh = true

func thumb() -> float:
	return 83.0 if wide > 400 else 0.0

## The title's own room, where the lyrics go.
func block() -> Rect2:
	var x := GUTTER + thumb()
	return Rect2(x, HEAD + 3, wide - x - 4, high - HEAD - 3 - SMALL + 2)

func middle() -> Vector2:
	return Vector2(MID, block().get_center().y)

static func pull(it: Array, to: float, delta: float, stiff := 190.0, slow := 19.0) -> void:
	for step in 2:
		it[1] += ((to - it[0]) * stiff - it[1] * slow) * delta / 2
		it[0] += it[1] * delta / 2

func tick(delta: float) -> void:
	delta = minf(delta, 0.05)
	_choose_place()
	_settle(1.0 if _fresh else delta)
	_fresh = false
	score = move_toward(score, score_to, delta * maxf(12.0, (score_to - score) * 7.0))
	talk = move_toward(talk, talk_to, delta * maxf(6.0, (talk_to - talk) * 5.0))
	var sings: bool = lane.state == lane.SING and lane.line
	_like = move_toward(_like, 1.0 if sings else 0.0, delta * (9.0 if sings else 1.6))
	_fire = lerpf(_fire, clampf(lane.streak / 24.0, 0, 1) * _like, 1 - exp(-delta * 3))
	_rise += delta * (4.0 + 11.0 * lane.heat + 24.0 * lane.cheer) * (0.7 + 0.9 * stage.pulse)
	_sweep += delta
	_fly(delta)
	_thread.tick(delta)
	_lay_layers()
	_quiet(delta)

## A new turn waits in fifth place, moves up one with every beat of the count, and is first when it sings.
## A breath in the middle of a turn costs nobody their place.
func _choose_place() -> void:
	if lane.count > 0:
		_said = lane.count
	if card > 0 or (lane.line and (lane.state == lane.SING or lane.line.gap < TURN)):
		_place = 1
	else:
		_place = lane.count if lane.count > 0 else LAST

func _settle(delta: float) -> void:
	var now := delta >= 1.0
	var open_to := 0.0 if due or card > 0 else 1.0
	var end := foot + SMALL + 3
	var y := HEAD + 1
	for n in _place - 1:
		y -= tall(_posts[n].post)
	var wants := [[_open, open_to], [_digit, 1.0 if lane.count > 0 else 0.0], [_hop, 0.0], [_tab, 4.0 if lane.streak >= 24 and wide > 400 else 0.0], [_ours, end]]
	for n in _posts.size():
		if n == _place - 1:
			y = end
		wants.append([_posts[n].y, y])
		y += tall(_posts[n].post)
	for it in wants:
		if now:
			it[0][0] = it[1]
			it[0][1] = 0.0
		else:
			var quick: bool = it[0] == _open and open_to == 0.0 or it[0] == _ours
			pull(it[0], it[1], delta, 420.0 if quick else 190.0, 38.0 if quick else 19.0)

func _lay_layers() -> void:
	var line := 15.0 * u
	var mid := middle().y * u
	for it in [[_above, 0.0, (HEAD + 1) * u], [_below, _ours[0] * u, size.y], [_wheels, mid - line * 0.58, mid + line * 0.58], [_talk, 0.0, size.y]]:
		it[0].position = Vector2(0, it[1])
		it[0].size = Vector2(size.x, maxf(0, it[2] - it[1]))
		it[0].queue_redraw()
	queue_redraw()

func _quiet(delta: float) -> void:
	still = move_toward(still, 0.0 if lane.shown.is_empty() else 1.0, delta * 6)
	var x := (block().position.x - 4) * u
	var top := maxf(brow * u - 0.3 * em, (HEAD + 1) * u)
	var goal := Rect2(x, top, size.x - x, foot * u + 0.12 * em - top)
	var ease := 1 - exp(-delta * 12) if still > 0.2 else 1.0
	shade = Rect2(shade.position.lerp(goal.position, ease), shade.size.lerp(goal.size, ease))

func tall(post: Array) -> float:
	return (46.0 if not post[4] else 75.0) * FAR + 4

func beat(n: int) -> void:
	if _thread.beat(n):
		talk_to += 1
	if lane.state == lane.SING and lane.line and posmod(n, 8) == 4:
		# The third post overtakes the second one.
		var a: Dictionary = _posts[0]
		_posts[0] = _posts[1]
		_posts[1] = a
		_posts[0].score = maxf(_posts[0].score, a.score + _rng.randi_range(3, 40))
		_posts[0].lit = 1.0

## A vote comes out of the word's own line, at its left end, so that it never crosses a word to come.
func landed(mark: Dictionary, spot: Vector2) -> void:
	var worth: float = [2.0 + 3.0 * mark.grade + minf(lane.streak, 24) / 6, 4.0, 8.0, 34.0][mark.kind]
	var many: int = [1 + mark.grade / 2, 1, 2, 5][mark.kind]
	for n in many:
		_votes.append({from = Vector2(GUTTER - 3, spot.y / u), age = -0.05 * n, worth = worth / many, lean = _rng.randf_range(-6, 6), aim = true})
	if mark.kind == 3:
		_sweep = 0.0
		talk_to += 11
		for n in _posts.size():   # Whatever is under ours is shoved down, and settles.
			_posts[n].y[1] += 110.0 - 12 * n

## Votes fly from the word to the arrow. Those the voice shakes loose just float up.
func _fly(delta: float) -> void:
	_drip += delta * (10.0 * clampf(lane.voice.voice, 0, 1) if lane.state == lane.SING else 0.0)
	if _drip > 1.0:
		_drip -= 1.0
		if _votes.size() < (40 if coarse == 0 else 12):
			_votes.append({from = middle() + Vector2(0, -26), age = 0.0, worth = 0.0, lean = _rng.randf_range(-18, 22), aim = false})
	for it in _votes:
		it.age += delta
		if it.aim and it.age >= FLIGHT:
			score_to += ceilf(it.worth)
			talk_to += 1 if _rng.randf() < 0.6 else 0
			_hop[1] += 9.0
			_rings.append(0.0)
	_votes = _votes.filter(func(it): return it.age < (FLIGHT if it.aim else 1.3))
	for n in _rings.size():
		_rings[n] += delta
	_rings = _rings.filter(func(age): return age < 0.5)
	for it in _posts:
		it.lit = move_toward(it.lit, 0.0, delta * 0.5)

func text(x: float, y: float, words: String, points: float, color: Color, font: Font = null) -> float:
	var face := font if font else plain
	var px := maxi(1, roundi(points * u))
	_on.draw_string(face, Vector2(x, y) * u, words, HORIZONTAL_ALIGNMENT_LEFT, -1, px, color)
	return x + face.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / u

func breadth(words: String, points: float, font: Font) -> float:
	var px := maxi(1, roundi(points * u))
	return font.get_string_size(words, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / u

func box(x: float, y: float, w: float, h: float, color: Color) -> void:
	_on.draw_rect(Rect2(Vector2(x, y) * u, Vector2(w, h) * u), color)

func arrow(x: float, y: float, w: float, color: Color, down := false, flat := false) -> void:
	Arrow.draw(_on, Vector2(x, y) * u, w * u, color, down, flat)

## The animals nod along while somebody sings above them.
func thumbnail(name_: String, x: float, y: float, side: float) -> void:
	var nod: float = 0.055 * sin(PI * stage.beat) * lane.heat
	var hop: float = 0.05 * side * stage.pulse * lane.heat
	_on.draw_set_transform(Vector2(x + side / 2, y + side - hop) * u - (_on.position if _on != self else Vector2.ZERO), nod)
	_on.draw_texture_rect(pictures[name_], Rect2(Vector2(-side / 2, -side) * u, Vector2(side, side) * u), false)
	_on.draw_set_transform(-_on.position if _on != self else Vector2.ZERO)

func broken(words: String, points: float, room: float, most: int) -> Array[String]:
	var rows: Array[String] = [""]
	for word in words.split(" "):
		var longer: String = word if rows[-1].is_empty() else rows[-1] + " " + word
		if breadth(longer, points, plain) > room and not rows[-1].is_empty():
			if rows.size() == most:
				return rows
			rows.append(word)
		else:
			rows[-1] = longer
	return rows

func _draw() -> void:
	box(0, 0, wide, high, ink.page)
	if _open[0] < 0.995:
		_storm()
		_first()

## The other posts, as many as show in one layer.
func _others(from: float) -> void:
	if _open[0] > 0.995:
		return
	for n in range(_posts.size() - 1, -1, -1):
		var it: Dictionary = _posts[n]
		if it.y[0] < (high if from > 0 else HEAD + 1) and it.y[0] + tall(it.post) > from:
			_other(it, it.y[0], n + (2 if n >= _place - 1 else 1))

## Large pale votes that never stop rising behind everything.
func _storm() -> void:
	for n in [15, 9, 5, 0, 0][coarse]:
		var a := fposmod(n * 0.618034 + lane.index * 0.21, 1.0)
		var b := fposmod(n * 0.754878 + 0.31, 1.0)
		var w := lerpf(20, 80, b * b)
		var run := high + w * 2
		var y := high + w - fposmod(a * 997.0 + _rise * lerpf(0.6, 1.5, b), run)
		arrow(lerpf(-6, wide + 6, a), y, w * (1.0 + 0.05 * stage.pulse), Color(ink.mist.lerp(ink.strong, 0.10 * _fire), 0.8), false, true)
	if _sweep < 1.0:
		var go := 1.0 - pow(1.0 - _sweep, 2.2)
		arrow(wide * 0.56, lerpf(high + 70, -90, go), 160, Color(ink.strong, 0.30 * (1.0 - _sweep * _sweep)), false, true)

func _first() -> void:
	var mid := middle()
	var x := block().position.x
	if card > 0:
		_title(x)
	var hot: Color = ink.faint.lerp(ink.strong, _like)
	var seen := _seen()
	var sing := _sing()
	if seen > 0:
		var w := 27.0 + 10 * _fire
		for age in _rings:
			arrow(mid.x, mid.y - 24, w * (1 + 3.0 * age), Color(ink.strong, 0.45 * seen * (1 - age * 2)), false, true)
		for it in _votes:
			if not it.aim:
				var t: float = it.age / 1.3
				arrow(it.from.x + it.lean * t, it.from.y - 90 * t * t - 20 * t, 12 * (1 - 0.4 * t), Color(ink.strong, 0.6 * (1 - t)), false, true)
		var up: float = _hop[0]
		arrow(mid.x, mid.y - 23 - 4.5 * _fire - 8 * up - 0.8 * stage.pulse - 3 * sing, w * (1 + 0.22 * up + 0.10 * sing), Color(hot, seen))
		arrow(mid.x, mid.y + 23, 25, Color(ink.faint, seen), true)
	_rank(mid)
	for it in _votes:
		if it.aim and it.age > 0:
			var t: float = it.age / FLIGHT
			var at: Vector2 = it.from.lerp(mid + Vector2(0, -24), t * t) + Vector2(it.lean, -6) * sin(PI * t)
			arrow(at.x, at.y, lerpf(10, 24, t), Color(ink.strong, 0.9 * seen), false, true)
	if thumb() > 0:
		var pic: Array = Wit.POSTS.filter(func(it): return it[4])[(lane.index * 2 + 1) % 9]
		thumbnail(pic[4], GUTTER + 5, mid.y - 34, 68)
	var y: float = _ours[0] - SMALL - 3
	var site: String = "(%s)" % (stage.song.artist if card > 0 and stage.song.artist else Wit.SITES[lane.index])
	text(x, y + 8.5, site, 9.5, ink.grey)
	tagline(x, y + 20, "%d hours ago" % (3 + lane.index), Wit.NAMES[lane.index], Wit.PLACES[lane.index], 0.95, 1.0)
	buttons(x, y + 31.5, talk, 0.95, 1.0)

## The score and its arrows leave before the digit of the count grows over them, and come back after it.
func _seen() -> float:
	return 1.0 - clampf(_digit[0] / 0.3, 0, 1)

func _sing() -> float:
	return clampf(lane.voice.voice, 0, 1) * _like

## The score turns like a counter and trembles while somebody sings. A song's title has none.
func _score() -> void:
	var mid := middle()
	var sing := _sing()
	var tone := Color(ink.faint.lerp(ink.strong, _like), _seen() * (1.0 - _open[0]))
	if card > 0:
		text(mid.x - 4, mid.y + 4.8, "\u2022", 13, tone, bold)
	else:
		number(score, mid.x + sin(stage.clock * 71) * 0.8 * sing, mid.y + 4.8 + cos(stage.clock * 57) * 0.6 * sing, 13.0 if score < 9999 else 10.6, tone)

## The place of the post. It is also the count: 4, 3, 2, and 1 is the time to breathe in.
func _rank(mid: Vector2) -> void:
	if _place > 1 and _digit[0] < 0.02:
		return
	var big: float = clampf((_digit[0] - 0.3) / 0.7, 0, 1.2)
	var kick: float = exp(-lane.into * 6.0) if lane.count > 0 else 0.0
	var points := lerpf(19, 84 + 22 * kick, big)
	var what := str(_said if _digit[0] > 0.02 else _place)
	var at := Vector2(6.8, mid.y).lerp(Vector2(26, mid.y), big)
	text(at.x - breadth(what, points, arial) / 2, at.y + 0.358 * points, what, points, ink.rank.lerp(ink.strong, clampf(big, 0, 1)), arial)

func _title(x: float) -> void:
	var rows := broken(stage.song.title, em / u, block().size.x, 4)
	var step := 1.19 * em / u
	var y: float = block().get_center().y - rows.size() * step / 2
	for row in rows:
		y += step
		text(x, y - 0.28 * em / u, row, em / u, Color(Ink.LINK, card))

func title_foot() -> float:
	return block().get_center().y + broken(stage.song.title, em / u, block().size.x, 4).size() * 0.595 * em / u

func tagline(x: float, y: float, ago: String, who: String, where: String, k: float, alpha: float) -> void:
	x = text(x, y, "submitted %s by " % ago, 10 * k, Color(ink.grey, alpha))
	x = text(x, y, who, 10 * k, Color(Ink.NAME, alpha))
	x = text(x, y, " to ", 10 * k, Color(ink.grey, alpha))
	text(x, y, where, 10 * k, Color(Ink.NAME, alpha))

func buttons(x: float, y: float, many: float, k: float, alpha: float) -> void:
	for word in ["%d comments" % roundi(many), "share", "save", "hide", "report"]:
		x = text(x + k, y, word, 10 * k, Color(ink.grey, alpha), bold) + 9 * k

## Somebody else's post, a little further away. One that passes another has a ground of its own.
func _other(it: Dictionary, y: float, rank: int) -> void:
	var k := FAR
	var post: Array = it.post
	if it.lit > 0.4 and absf(it.y[1]) > 4:
		box(0, y, wide, tall(post), ink.page)
	y += 2.5
	var tone: Color = ink.faint.lerp(ink.strong, it.lit)
	var mid := y + (22 if not post[4] else 35) * k
	text(17 - breadth(str(rank), 17 * k, arial), mid + 6 * k, str(rank), 17 * k, ink.rank, arial)
	arrow(MID, mid - (15 + 5 * it.lit) * k, 16 * k, tone)
	arrow(MID, mid + 15 * k, 16 * k, ink.faint, true)
	var points := str(int(it.score))
	text(MID - breadth(points, 13 * k, bold) / 2, mid + 4.6 * k, points, 13 * k, tone, bold)
	var x := GUTTER
	if post[4]:
		thumbnail(post[4], x + 1, y, 70 * k)
		x += 77 * k
	var end := text(x, y + 14 * k, post[0], 16 * k, Color(Ink.LINK, 0.62))
	text(end + 5 * k, y + 14 * k, "(%s)" % post[1], 10 * k, ink.grey)
	tagline(x, y + 27 * k, "%d hours ago" % (2 + rank), post[2], post[3], k, 0.85)
	buttons(x, y + 39 * k, it.score * 0.43, k, 0.85)

func number(value: float, x: float, y: float, points: float, color: Color) -> void:
	var digits := str(int(value)).length()
	var each := breadth("0", points, bold)
	x += digits * each / 2
	var base := 1.0
	for n in digits:
		x -= each
		var turn: float = value - floorf(value) if n == 0 else maxf(0.0, fmod(value, base) - base + 1)
		var here := int(value / base) % 10
		_wheel(x, y - turn * points * 1.16, here, points, color)
		if turn > 0:
			_wheel(x, y + (1 - turn) * points * 1.16, (here + 1) % 10, points, color)
		base *= 10

## A digit with a rim, so that votes can pass behind it.
func _wheel(x: float, y: float, digit: int, points: float, color: Color) -> void:
	_on.draw_string_outline(bold, Vector2(x, y) * u, str(digit), HORIZONTAL_ALIGNMENT_LEFT, -1, roundi(points * u), roundi(3.0 * u), Color(ink.page, color.a))
	text(x, y, str(digit), points, color, bold)

func header(y: float, tabs: Array, chosen: float) -> void:
	if y < -HEAD - 2:
		return
	box(0, y - 60, wide, 60 + HEAD - 1, ink.band)
	box(0, y + HEAD - 1, wide, 1, ink.edge)
	var x := _masthead(y)
	for n in tabs.size():
		var w := breadth(tabs[n], 11.5, bold) + 12
		var on := clampf(1.0 - absf(chosen - n), 0, 1)
		var up := 2.5 * on
		if on > 0:
			box(x - 1, y + 5 - up, w + 2, HEAD - 5 + up, Color(ink.edge, on))
		box(x, y + 6 - up, w, HEAD - (7 if on < 0.5 else 6) + up, ink.tab.lerp(ink.page, on))
		text(x + 6, y + 18.2 - up * 0.6, tabs[n], 11.5, Ink.NAME.lerp(ink.strong, on), bold)
		x += w + 6

func _masthead(y: float) -> float:
	# Center Howl and the wordmark together before the first tab.
	var extent := singer.get_size() * ((HEAD - 3) / singer.get_height())
	var left := (90.0 - extent.x - 2.0 - breadth("reddit", 17.5, logo)) / 2
	_on.draw_texture_rect(singer, Rect2(Vector2(left, y + 1) * u, extent * u), false)
	text(left + extent.x + 2, y + 17, "reddit", 17.5, Color("111111"), logo)
	return 90.0
