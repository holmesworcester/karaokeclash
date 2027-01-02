extends Control
## One mic's phone: the pile of toms, the paw that swipes them, and when.

const Card := preload("res://themes/toms/card.gd")
const Shelf := preload("res://themes/toms/shelf.gd")
const Swipes := preload("res://themes/toms/swipes.gd")
const Hearts := preload("res://themes/toms/hearts.gd")
const WAYS := ["splat", "lean", "fall", "cloth", "slosh"]   ## What a swipe can do to a tom.
const TUG := .16         ## Seconds that the paw takes to pull back before it swipes.

var stage: Node
var home: Node
var shelf: Shelf
var mic := 0
var tall := 1.0                 ## The card's height on the screen.
var middle := Vector2.ZERO
var now: Card
var next: Card
var outs: Array[Card] = []
var spare: Array[Card] = []
var paw := Control.new()
var fx := Hearts.new()
var bits := Control.new()      ## Broken hearts, which stay in this window.
var swipes: Array[Dictionary] = []
var count := 0                  ## Swipes so far.
var dealt := 0                  ## Cards so far, which is the place on the menu.
var _pages := -1
var _stride := 0
var _last := -INF
var idle := false                ## Nobody sings here for a while, so the next card is not needed.
var _done := -INF              ## The bar of the last swipe.
var _jolt := Vector2.ZERO
var _reach := 0.0               ## How near the paw is, 0 to 1.
var _press := 0.0
var _hold := Vector2.ZERO       ## Where it is, on the card.
var _flip := 0

func _init() -> void:
	clip_contents = true
	mouse_filter = MOUSE_FILTER_IGNORE
	paw.set_anchors_preset(PRESET_FULL_RECT)
	paw.mouse_filter = MOUSE_FILTER_IGNORE
	fx.rng.seed = 7
	paw.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	paw.draw.connect(_paw)
	add_child(paw)
	bits.set_anchors_preset(PRESET_FULL_RECT)
	bits.mouse_filter = MOUSE_FILTER_IGNORE
	bits.draw.connect(func() -> void: fx.paint(bits, ["ring", "paper"]))
	add_child(bits)

func fit(box: Rect2) -> void:
	position = box.position
	size = box.size
	tall = minf(box.size.y * .93, box.size.x * .74 / Shelf.WIDE)
	middle = Vector2(box.size.x / 2, minf(box.size.y / 2, tall * .5 + box.size.y * .045))

func start() -> void:
	fx.half = shelf.single("half")
	for it in [now, next] + outs:
		if it:
			_put_away(it)
	outs.clear()
	now = null
	next = null
	_deal()
	_deal()

## The next tom goes under the pile, and it is never one that somebody else is looking at.
func _deal() -> void:
	now = next
	next = spare.pop_back() if spare else _card()
	next.deal(shelf, stage, home.pick(mic, Shelf.MENU[(dealt + mic * 3) % Shelf.MENU.size()]))     # Not everybody gets his fish at the same time.
	dealt += 1
	move_child(next, 0)

func _card() -> Card:
	var it := Card.new()
	add_child(it)
	return it

func _put_away(it: Card) -> void:
	it.visible = false
	spare.append(it)

## The card under an idle pile may have gone to another window in the meantime.
func _wake() -> void:
	idle = false
	for deck in home.decks.values():
		for it in [deck.now, deck.next]:
			if deck != self and it and not (it == deck.next and deck.idle) and shelf.photos[it.photo].tom == shelf.photos[next.photo].tom:
				next.deal(shelf, stage, home.pick(mic, shelf.photos[next.photo].holds))
				return

func base() -> Transform2D:
	return Transform2D(0, Vector2.ONE * tall, 0, middle)

func tick(delta: float) -> void:
	var lane = stage.lanes[mic]
	var stride := Swipes.stride(stage.tempo)
	if lane.pages != _pages or stride != _stride:
		_pages = lane.pages
		_stride = stride
		swipes = Swipes.of(lane.lines, stage.tempo)
	var bar: float = stage.bar
	if bar < _last - .05 or bar > _last + 1.0:    # A jump in the song swipes nobody.
		_last = bar
		_done = -INF
	var coming := INF
	var n := 0
	for it in swipes:
		if it.at > _last and it.at <= bar and stage.rate > 0 and it.at > _done + Swipes.TIGHT * .8 * stage.tempo:   # A new page may have moved the word a little.
			_done = it.at
			var then := INF
			if n + 1 < swipes.size():
				then = (swipes[n + 1].at - it.at) / stage.tempo
			_swipe(it, then)
		elif it.at > bar:
			coming = minf(coming, (it.at - bar) / stage.tempo)
		n += 1
	_last = bar

	_jolt.y += (-_jolt.x * 420 - _jolt.y * 13) * minf(delta, .03)
	_jolt.x += _jolt.y * minf(delta, .03)
	var pull := 0.0
	if coming < TUG and stage.rate > 0:
		pull = sin((1.0 - coming / TUG) * PI / 2)
	# The count: a little pull on every beat of it.
	var eager := 0.0
	if lane.count > 0:
		eager = exp(-lane.into * 4.5)
	if idle and (coming < 1.5 or not _quiet(lane)):
		_wake()
	elif not idle and coming > 2.5 and outs.is_empty() and _quiet(lane):
		idle = true
	_rest(lane)
	now.about = move_toward(now.about, 1.0 if _quiet(lane) else 0.0, delta * 5)
	now.since += delta
	now.tom.tick(delta)
	now.shift.x = lerpf(now.shift.x, 0, 1.0 - exp(-delta * 13)) if absf(now.shift.x) > .001 else 0.0
	var push := -.035 * pull + .05 * eager
	var settle := exp(-now.since * 7) * cos(now.since * 24) if now.since < 1.5 else 0.0
	now.at = Transform2D(-.035 * pull + .03 * eager + _jolt.x * .05, Vector2.ONE * tall * (1 - .05 * settle + .012 * stage.pulse * lane.heat), 0, middle + Vector2(push * tall, absf(_jolt.x) * -.02 * tall))
	now.show_it(lane.color, clampf(lane.cheer + .3 * lane.heat * stage.pulse, 0, 1), false)
	# The pile under it: a corner of the next one.
	next.tom.visible = not outs.is_empty() or pull > 0 or eager > 0
	next.at = Transform2D(.022 * (1 if count % 2 else -1), Vector2.ONE * tall * .965, 0, middle + Vector2(0, -.030 * tall))
	next.show_it(lane.color.darkened(.35), 0, false)
	for it in outs.duplicate():
		_go(it, delta, lane)
	_reach = move_toward(_reach, 1.0 if coming < .5 or eager > 0 or not outs.is_empty() and outs[-1].how != "flip" and outs[-1].since < .5 else 0.0, delta * 5.5)
	paw.queue_redraw()
	fx.step(delta)
	bits.queue_redraw()
	if stage.witness and stage.witness.frame:   # A test wants to know who is swiped, when and where to.
		stage.witness.frame.get_or_add("toms", {})[mic] = {bar = stage.bar, tom = int(shelf.photos[now.photo].tom), under = int(shelf.photos[next.photo].tom), photo = now.photo, swipes = count,
			out = outs.filter(func(it): return it.how != "flip").map(func(it): return [it.number, snappedf((it.at.origin.x - middle.x) / tall, .001), it.stamp >= 0, it.big])}

func _quiet(lane) -> bool:
	return lane.shown.is_empty() and home.title_card() < .01

## An idle mic has time to look through all his photos, one every two bars.
func _rest(lane) -> void:
	var turn := floori((stage.bar + mic * .5) / 2)
	if turn == _flip:
		return
	_flip = turn
	if lane.state > 1 or lane.to_go < 1.5 or now.since < .8 or stage.rate <= 0 or not _quiet(lane):
		return
	var his: Array = shelf.toms[int(shelf.photos[now.photo].tom)].photos
	var other := int(his[(his.find(float(now.photo)) + 1) % his.size()])
	var old := now
	now = spare.pop_back() if spare else _card()
	now.deal(shelf, stage, other)
	shelf.seen(other)
	now.about = old.about
	now.since = 3
	now.shift.x = -Shelf.WIDE
	now.tom.shove(.5)
	old.how = "flip"
	old.since = 0
	old.framed = false
	old.about = 0
	old.tom.shove(-.5)
	outs.append(old)
	move_child(now, 1)
	_stack()

func _stack() -> void:
	for it in outs:
		move_child(it, get_child_count() - 3)

## Right, of course.
func _swipe(event: Dictionary, room: float) -> void:
	for it in outs.duplicate():
		if it.how == "flip":
			outs.erase(it)
			_put_away(it)
	var it := now
	var hard := 1.5 if event.no else 1.0
	it.how = WAYS[(count * 2 + mic + int(it.photo * 1.7)) % WAYS.size()]
	if event.no:
		it.how = ["fall", "cloth", "splat"][count % 3]
	elif stage.lanes[mic].streak > 12 and it.how == "slosh":
		it.how = "fall"
	it.since = 0
	it.shift.x = 0
	it.span = clampf(room * .95, .34, .78)
	it.from = it.at.origin
	it.turned = it.at.get_rotation()
	it.tom.shock = 9
	it.tom.shove(-hard * 1.3)
	it.tom.hop(.6)
	if stage.extra or event.no:
		it.stamp = 0
		it.big = event.no
	if shelf.photos[it.photo].name == "car":
		it.tom.bag = 0
	match it.how:
		"splat":
			it.tom.wall = 1
			it.tom.slide.y -= .7
			it.tom.bend.y *= .4
		"lean":
			it.tom.open = 1
			it.tom.lean_to = -.75
	if count % 2 == 0 or event.no:
		it.tom.fling(hard)
	count += 1
	it.number = count
	outs.append(it)
	_deal()
	now.since = 0
	now.tom.shove(-.45)
	now.tom.hop(.9)
	_stack()

## How a card leaves: a jerk on the beat, a moment to see what that did to him, and off.
func _go(it: Card, delta: float, lane) -> void:
	it.since += delta
	it.tom.tick(delta)
	it.about = maxf(0, it.about - delta * 8)
	if it.stamp >= 0:
		it.stamp += delta
	if it.how == "flip":
		it.at = now.at
		it.shift.x = now.shift.x + Shelf.WIDE
		it.show_it(lane.color, 0, false)
		if it.since > .5:
			outs.erase(it)
			_put_away(it)
		return
	var u := it.since / it.span
	var jerk := 1.0 - exp(-it.since * 15)
	var leave := maxf(0, u - .52) / .48
	var far := size.x / 2 / tall + .8
	var x := .30 * jerk + .10 * minf(u, 1) + far * leave * leave
	var turn := .13 * jerk + .05 * u + .35 * leave * leave
	it.at = Transform2D(lerpf(it.turned, turn, minf(1, jerk * 1.2)), Vector2.ONE * tall, 0, it.from.lerp(middle, jerk) + Vector2(x, -.03 * jerk + .22 * leave * leave) * tall)
	if not it.struck:
		if it.how == "fall" and it.since > .07:
			it.struck = true
			it.tom.drop(it.at, Vector2(-.50, -1.25), -4.2 if count % 2 else 3.4)
		elif it.how == "cloth" :
			# The trick with the tablecloth. It works for a moment.
			it.struck = true
			it.tom.slide.y *= .1
			it.tom.lean.y *= .25
			it.tom.drop(Transform2D(0, Vector2.ONE * tall, 0, it.from), Vector2(0, .15), .5, minf(.42, it.span * .6))
			for part in it.tom.thrown.values():
				part.go *= .35
		elif u > .5:
			it.struck = true
			it.tom.lean_to *= 1.6
			it.tom.shove(-1.2)
	var left := it.at.origin.x - .62 * tall > size.x
	it.show_it(lane.color, .6, left)
	it.ink.visible = not left
	if left and (not it.tom.out or it.tom.gone()) or it.since > 3:
		it.ink.visible = true
		outs.erase(it)
		_put_away(it)

func landed(mark: Dictionary) -> void:
	if not now:
		return
	var pale: Color = stage.lanes[mic].color.lerp(Color.WHITE, .55)
	var side := -1 if int(stage.beat * 2) % 2 else 1
	var at := middle + Vector2(side * .47, -.25 + .4 * fx.rng.randf()) * tall
	match mark.kind:
		0:
			if mark.grade > 0:
				fx.add("paper", at, pale, tall * (.28 + .07 * mark.grade), .9, {n = 3 + 2 * mark.grade, aim = -PI / 2 + side * .6, wide = .9})
		1, 2:
			fx.add("ring", at, pale, tall * .18, .45)
		3:
			for s in [-1, 1]:
				fx.add("paper", middle + Vector2(s * .47, .1) * tall, pale, tall * .6, 1.2, {n = 10, aim = -PI / 2 + s * .5, wide = .7})
	var hard: float = .35 + .15 * mark.get("grade", 1)
	_jolt.y += (5.0 if count % 2 else -5.0) * hard
	now.tom.hop(hard)
	now.tom.nod.y += (3.0 if int(stage.beat) % 2 else -3.0) * hard
	if mark.kind == 3:
		now.tom.shock = maxf(now.tom.shock, .7)

## Hers. She wears the singer's color on her nails.
func _paw() -> void:
	if _reach <= .01 or not shelf.paw:
		return
	var lane = stage.lanes[mic]
	var rest := middle + Vector2(.62, .52) * tall
	var spot: Vector2 = now.at * Vector2(.06, .17)
	var press := 1.0
	if outs and outs[-1].how != "flip" and outs[-1].since < .5:
		var it := outs[-1]
		spot = it.at * Vector2(.06, .17)
		var lift := smoothstep(.30, .5, it.since)
		spot = spot.lerp(rest, lift)
		press = 1.0 - lift
	spot = rest.lerp(spot, smoothstep(0, 1, _reach)) + Vector2(0, .10 * tall * (1.0 - _reach))
	var grow := tall * (.92 - .05 * press)
	for part in shelf.paw:
		var art: Array = part.art.calm
		var box: Array = art[1]
		var pivot := Vector2(part.pivot[0], part.pivot[1])
		paw.draw_set_transform_matrix(Transform2D(-.06 + .10 * (1 - press), Vector2.ONE * grow, 0, spot) * Transform2D(0, -pivot))
		paw.draw_texture_rect(shelf.single(art[0]), Rect2(box[0], box[1], box[2], box[3]), false, Color.WHITE if part.name == "arm" else lane.color.lerp(Color.WHITE, .05))
	paw.draw_set_transform_matrix(Transform2D.IDENTITY)
