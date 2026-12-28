extends RefCounted
## The pins of one window. At rest they hang in columns and the page scrolls. When lines come, the pins
## move together so that every line runs through photos, with the captions in the gaps between lines.
## While somebody sings, new pins roll in from below, one column after the other.

const Sheet := preload("res://themes/pinterest/sheet.gd")
const FLIGHT := 0.80     ## Seconds that a pin takes to its new place.
const TURN := 0.75       ## Seconds that a column takes to roll on.
const STEP := Sheet.WIDE + Sheet.PAD

class Pin:
	var card := 0
	var col := 0
	var y := 0.0             ## In its column, in points of the page.
	var pic := 0.0           ## How tall its photo is now,
	var tail := 0.0          ## and what is under the photo.
	var at := Vector2.ZERO   ## Its middle, as last drawn,
	var big := 1.0           ## and its scale.
	var to_pic := 0.0
	var to_tail := 0.0
	var from := Vector2.ZERO
	var was := Vector3()     ## The scale, photo and tail it had there.
	var go := 2.0            ## 0 to 1 on the way to a new place.
	var wait := 0.0
	var stuck := -1.0        ## Seconds since a pushpin hit it.
	var spin := 0.0
	var swung := 9.0         ## Seconds since the whale's tail went by,
	var push := 0.0          ## and how hard.

var box := Rect2()       ## The window below the site's own bar.
var cols := 4
var big := 1.0           ## Points of the screen for one of the page.
var pins: Array[Pin] = []
var cards: Array[Dictionary]
var lines := PackedFloat32Array()   ## The middles of the lines that cross it, on the screen. None at rest.
var roll := PackedFloat32Array()
var aim := PackedFloat32Array()
var speed := PackedFloat32Array()
var long := PackedFloat32Array()
var late := PackedFloat32Array()    ## Seconds since each column began to roll.
var gone: Array[Pin] = []           ## The pins that roll out.
var spare := 0.0
var rng := RandomNumberGenerator.new()
var _wide := 0           ## The columns it has when nothing has happened yet.
var _half := 0.0
var _turn := 0

func _init(cards_: Array[Dictionary], seed_: int) -> void:
	cards = cards_
	rng.seed = seed_
	for card in cards:
		spare = maxf(spare, card.high + Sheet.PAD)

func fill(box_: Rect2, cols_: int, first: int) -> void:
	box = box_
	_wide = cols_
	pins.clear()
	# Enough for one column more, too, so that nothing has to be fetched later.
	for n in mini(cards.size(), cols_ * 6):
		var pin := Pin.new()
		pin.card = (first + n) % cards.size()
		pins.append(pin)
	_hang(cols_)
	for pin in pins:
		pin.go = 2.0
		_arrive(pin)

func _columns(cols_: int) -> void:
	cols = cols_
	big = box.size.x / (cols * STEP + Sheet.PAD)
	for list: PackedFloat32Array in [roll, aim, speed, long, late]:
		list.resize(cols)
		list.fill(0.0)
	late.fill(TURN)
	gone.clear()

func _shortest() -> int:
	var col := 0
	for n in cols:
		if long[n] < long[col]:
			col = n
	return col

## Every pin in the shortest column, as the site does it.
func _hang(cols_: int) -> void:
	_columns(cols_)
	for pin in pins:
		var card := cards[pin.card]
		pin.col = _shortest()
		pin.y = long[pin.col]
		pin.to_pic = card.pic
		pin.to_tail = card.high - card.pic - Sheet.PAD
		long[pin.col] += card.high + Sheet.PAD
	for n in cols:
		long[n] = maxf(long[n], box.size.y / big + spare)

## Hang them for lines in the middles `lines_`, whose letters reach `half` up and down. Where a column
## has no caption between two lines, one tall photo carries both.
func _deal(cols_: int) -> void:
	_columns(cols_)
	_turn += 1
	var free := pins.duplicate()
	for col in cols:
		var r := 0
		var top := NAN
		while r < lines.size():
			var last := r
			while last + 1 < lines.size() and (last + col + _turn) % 2:
				last += 1
			var need := Vector2(_page(lines[r] - _half), _page(lines[last] + _half))
			var ends := last + 1 == lines.size()
			var pin := _choose(free, need.y - need.x if is_nan(top) and not ends else need.y - need.x + 24, not ends)
			var card := cards[pin.card]
			var foot := need.y + 12.0
			if not ends:
				foot = _page((lines[last] + lines[last + 1]) / 2) - card.note / 2 - Sheet.PAD
			if is_nan(top):   # The first one reaches up as far as its photo does.
				top = minf(need.x - 12.0, foot - card.pic * (rng.randf_range(0.65, 0.9) if ends else 1.0))
				_above(free, col, top - Sheet.PAD)
			if ends:
				foot = maxf(foot, top + card.pic)
			_put(pin, col, top, foot - top, card.high - card.pic - Sheet.PAD if ends else card.note)
			top = foot + card.note + 2 * Sheet.PAD
			if ends:
				_below(free, col, foot + pin.to_tail)
			r = last + 1
	for n in free.size():   # The rest waits below the page.
		_put(free[n], n % cols, box.size.y / big + 60, cards[free[n].card].pic, 60)

func _page(y: float) -> float:
	return (y - box.position.y) / big

func _put(pin: Pin, col: int, top: float, pic: float, tail: float) -> void:
	pin.col = col
	pin.y = top - Sheet.PAD
	pin.to_pic = pic
	pin.to_tail = tail

## The photo that suits a frame of this height best. `short` asks for a short caption, too.
func _choose(free: Array, tall: float, short: bool) -> Pin:
	var best: Pin = null
	var least := INF
	for pin: Pin in free:
		var card := cards[pin.card]
		var off: float = card.pic - tall
		var cost: float = (off * 0.35 if off > 0 else -off) + (card.note * 1.5 if short else 0.0) + (900 if card.post.has("poster") else 0) + rng.randf() * 60
		if cost < least:
			least = cost
			best = pin
	free.erase(best)
	return best

func _above(free: Array, col: int, y: float) -> void:
	while y > Sheet.PAD and free:
		var pin: Pin = free.pop_at(rng.randi_range(0, free.size() - 1))
		var card := cards[pin.card]
		y -= Sheet.PAD + card.high
		_put(pin, col, y + Sheet.PAD, card.pic, card.high - card.pic - Sheet.PAD)

func _below(free: Array, col: int, y: float) -> void:
	while y < box.size.y / big and free:
		var pin: Pin = free.pop_at(rng.randi_range(0, free.size() - 1))
		var card := cards[pin.card]
		_put(pin, col, y + 2 * Sheet.PAD, card.pic, card.high - card.pic - Sheet.PAD)
		y += Sheet.PAD + card.high

func high(pin: Pin) -> float:
	return Sheet.PAD + pin.pic + pin.tail

func _goal(pin: Pin) -> Vector2:
	var y := pin.y + roll[pin.col] + _ahead(pin.col)
	if not lines:
		y = fposmod(y, long[pin.col]) - spare + Sheet.PAD
	return box.position + Vector2(Sheet.PAD + pin.col * STEP + Sheet.WIDE / 2, y + (Sheet.PAD + pin.to_pic + pin.to_tail) / 2) * big

func _arrive(pin: Pin) -> void:
	pin.at = _goal(pin)
	pin.big = big
	pin.pic = pin.to_pic
	pin.tail = pin.to_tail

## The page scrolls by `far` points, in the columns that `mine` says. Under a line it only hops.
func scroll(far: float, mine: Callable) -> void:
	for n in cols:
		if mine.call(n):
			if lines:
				speed[n] -= 95.0
			else:
				aim[n] -= far / big

## Make room for lines, or with none let the page be a page again.
func make_room(lines_: PackedFloat32Array, half: float, middle: Vector2) -> void:
	lines = lines_
	_half = half
	_leave(middle)

## The next pins, each column a moment after the one before it.
func roll_on() -> void:
	var old: Array[Pin] = []
	for pin in pins:
		if absf(pin.at.y - box.get_center().y) < (box.size.y + high(pin) * big) / 2:
			var it := Pin.new()
			for key in ["card", "col", "y", "pic", "tail", "to_pic", "to_tail", "at", "big", "stuck", "swung", "push"]:
				it.set(key, pin.get(key))
			old.append(it)
		pin.go = 2.0
		pin.stuck = -1.0
	_shuffle()
	_deal(cols)
	gone = old
	for n in cols:
		late[n] = -0.055 * n

## How far a column still has to roll, in points of the page.
func _ahead(col: int) -> float:
	var u := clampf(late[col] / TURN, 0, 1)
	return (box.size.y / big + 40) * (1.0 - u * u * (3 - 2 * u) - 0.035 * sin(PI * u) * u * u)

## Every pin leaves for another place. The words stay where they are.
func reflow(middle: Vector2) -> void:
	_wide = -_wide
	_leave(middle)

func _leave(middle: Vector2) -> void:
	for pin in pins:
		pin.from = pin.at
		pin.was = Vector3(pin.big, pin.pic, pin.tail)
		pin.go = 0.0
		pin.wait = clampf(pin.at.distance_to(middle) / box.size.x, 0, 1) * 0.25
		pin.spin = rng.randf_range(-0.5, 0.5)
		pin.stuck = -1.0
	_shuffle()
	var now := _wide if _wide > 0 else 1 - _wide
	if lines:
		_deal(now)
	else:
		_hang(now)

func _shuffle() -> void:
	for n in range(pins.size() - 1, 0, -1):
		var k := rng.randi_range(0, n)
		var other := pins[n]
		pins[n] = pins[k]
		pins[k] = other

func step(delta: float) -> void:
	for n in cols:
		late[n] += delta
		# A wheel with some weight: off at once, a little too far, and back.
		speed[n] += ((aim[n] - roll[n]) * 190.0 - speed[n] * 19.0) * delta
		roll[n] += speed[n] * delta
	for pin in pins:
		pin.swung += delta
		if pin.stuck >= 0:
			pin.stuck += delta
		if pin.go < 1:
			_fly(pin, delta)
			continue
		var to := _goal(pin)
		if not lines and absf(to.y - pin.at.y) > spare * big:   # It left at the top and is another pin now, at the foot.
			pin.stuck = -1.0
		_arrive(pin)
	if gone and late[cols - 1] > TURN:
		gone.clear()
	for pin in gone:
		_arrive(pin)
		pin.at.y -= (box.size.y / big + 40) * big

func _fly(pin: Pin, delta: float) -> void:
	pin.wait -= delta
	if pin.wait <= 0:
		pin.go = minf(1.0, pin.go + delta / FLIGHT)
	var u := pin.go * pin.go * (3 - 2 * pin.go)
	var to := _goal(pin)
	pin.pic = lerpf(pin.was.y, pin.to_pic, u)
	pin.tail = lerpf(pin.was.z, pin.to_tail, u)
	u = u + 0.10 * sin(PI * u) * u
	pin.at = pin.from.lerp(to, u) + (to - pin.from).orthogonal() * 0.16 * sin(PI * pin.go) * signf(pin.spin)
	pin.big = lerpf(pin.was.x, big, u)

func settled() -> bool:
	return pins.all(func(pin: Pin) -> bool: return pin.go >= 1)

func air(pin: Pin) -> float:
	return sin(PI * pin.go) if pin.go < 1 else 0.0

## Something large goes by with its tail at `to`, and was at `from` a moment ago. The pins swing after it.
func wash(from: Vector2, to: Vector2) -> void:
	for pin in pins:
		if (pin.at.x - from.x) * (pin.at.x - to.x) <= 0:
			var near_ := 1.0 - absf(pin.at.y - to.y) / (box.size.y * 0.75)
			if near_ > 0:
				pin.swung = 0.0
				pin.push = near_ * signf(to.x - from.x)

func rock(pin: Pin) -> float:
	return -0.13 * pin.push * exp(-pin.swung * 1.3) * sin(pin.swung * 5.5) if pin.swung < 4 else 0.0

## Where a pushpin goes into it: near the top of the photo.
func hole(pin: Pin) -> Vector2:
	return pin.at + Vector2(0, -high(pin) / 2 + Sheet.PAD * 0.9) * pin.big

## The free pin nearest to `spot` whose hole can be seen beside the lines, or null.
func near(spot: Vector2, covers: Array[Rect2]) -> Pin:
	var best: Pin = null
	var least := INF
	var room := box.grow(-14 * big)
	for pin in pins:
		if pin.stuck >= 0 and pin.stuck < 4 or pin.go < 1 or late[pin.col] < TURN:
			continue
		var p := hole(pin)
		if not room.has_point(p) or covers.any(func(it: Rect2) -> bool: return it.grow(14 * big).has_point(p)):
			continue
		var far := absf(p.x - spot.x) + 0.4 * absf(p.y - spot.y)
		if far < least:
			least = far
			best = pin
	return best

## The middle of the column that is nearest to a place from 0 to 1 across.
func middle(across: float) -> float:
	return box.position.x + (Sheet.PAD + clampi(int(across * cols), 0, cols - 1) * STEP + Sheet.WIDE / 2) * big
