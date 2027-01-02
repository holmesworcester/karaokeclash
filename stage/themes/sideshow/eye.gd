extends RefCounted
## Who holds the camera. Every window has one, and it cuts on the bar line: close to whoever drives while its
## singer sings, and back over the crowd and the city in between.

const NEAR := 0.12
const CLOSE := ["hood", "low", "chase", "orbit", "door", "low"]
const WIDE := ["crane", "town", "crowd", "orbit", "roof"]
const INSIDE := ["dash", "faces", "rider"]    ## In the car with them: see `inside` in garage.gd.
const APART := 0.9          ## Two cameras this far round from one another, in radians, see different pictures.
const ABROAD := ["postcard", "crane", "crowd", "town", "orbit"]   ## In a city with a landmark to look for.

var name := ""
var since := -99.0          ## The bar of the last cut.
var long := 2.0
var at := Vector3(0, 3, 9)
var goal := Vector3.ZERO
var lens := 40.0
var low := 0.16             ## How far below the middle its subject is, as a share of the picture's height.
var hero := Vector3.ZERO     ## The landmark, when there is one.
var views: Array = []       ## Made for one place, and taken in turn. Each is a move from one end of its pairs to the
                            ## other: how far back and how high, how far round (in degrees, from where the car stands
                            ## right in front of `at`), how far it looks up, and the lens. "hold" is a lens that keeps the
                            ## car the same size however far back it goes, while what is behind it grows.
var floor_ := Callable()    ## How high the ground is at (x, z), where it is not flat.
var inside := false         ## Whether this city is seen from within the car.
var hops: Array = []        ## Where the lowriders stand, as angles round the pit. Their noses come up as high as a head.
var reach := 900.0          ## How far the camera sees.
var side := NAN             ## Which side of the pit it stands on, and how far away.
var away := 4.0
var _view := 0
var _dice := 0
var _turn := 0
var _from := 0.0
var _way := 1.0
var _step := 0
var _hand := Vector3.ZERO

## `others` are the cameras of the other windows. No two windows show the same thing: not the same shot, nor two that
## stand on the same side of the pit, equally far off.
func cut(bar: float, seed_: int, busy: bool, others: Array) -> void:
	since = bar
	_step += 1
	var list: Array = CLOSE if busy else WIDE if hero == Vector3.ZERO else ABROAD
	if views:
		# Every second cut is one of the moves made for this place, and the windows do not all make them at once. While
		# somebody sings it is one that stays near, but where there are other windows one of them may go far away.
		list = CLOSE if busy else ["crowd", "orbit", "low"]
		if (_step + seed_) % 2 == 0 or not busy and (_step + seed_) % 4 != 1:
			list = _shots(busy and (others.is_empty() or others.any(func(it): return it.far_off())))
	elif inside and (_step + seed_) % 3 != 0:      # Two cuts of three, and then one look at the car.
		list = INSIDE
	_pick(list, absi(hash([floori(bar), seed_, _step])), seed_, others)
	long = [2.0, 2.0, 1.0, 2.0][_dice / 7 % 4] if busy else [4.0, 2.0][_dice / 7 % 2]
	if name.begins_with("shot"):
		long = views[_view].get("bars", 4.0)
		if busy:
			long = minf(long, 2.0)

## The city has just changed: the window that has the turn goes at once to the landmark, and the others around it.
func show_off(bar: float, seed_: int, others: Array) -> void:
	since = bar
	_step += 1
	_dice = absi(hash([floori(bar), seed_, _step]))
	_way = 1.0 if _dice / 13 % 2 else -1.0
	if others.is_empty():
		name = "shot0" if views else INSIDE[0] if inside else "postcard"
		_look_at(0)
	elif inside and others.size() == 1:      # The first rides along, so the second has the view of the place.
		name = "postcard"
		_stand()
	else:
		_pick(_shots(false) if views else INSIDE if inside and seed_ % 2 == 0 else ABROAD, _dice, seed_, others)
	long = views[_view].get("bars", 4.0) if views else 2.0

func _shots(near: bool) -> Array:
	var list := []
	for k in views.size():
		if not near or views[k].get("busy", false):
			list.append("shot%d" % k)
	return list

func _pick(list: Array, dice: int, seed_: int, others: Array) -> void:
	_dice = dice
	_way = 1.0 if dice / 13 % 2 else -1.0
	var taken := others.map(func(it): return it.name)
	var was := name
	var made: bool = list[0].begins_with("shot")
	var first := dice
	if made:
		first = _turn + seed_ * 3        # In order, so that all of them are seen.
		_turn += 1
	var best := -1.0
	var found := [name, _from, _view, side, away]
	for n in list.size():
		var it: String = list[(first + n) % list.size()]
		if it == was or it in taken:
			continue
		for turn in [0] if made else range(4):
			name = it
			_from = (dice / 31 % 1000) / 1000.0 * TAU
			if made:
				_look_at(int(it.trim_prefix("shot")))
			elif views:
				# Close up as well, something this place is known for stands behind the car more often than not.
				_look_at([0, seed_ - 1, seed_ + 1, seed_ + 3][turn])
				_from = atan2(-hero.z, -hero.x) + (_from / TAU - 0.5) * 1.5
			else:
				_from += TAU / 4 * turn
			_stand()
			var gap := INF
			for other in others:
				gap = minf(gap, _apart(other))
			if gap > best + 0.001:
				best = gap
				found = [name, _from, _view, side, away]
			if best >= 1.0:
				break
		if best >= 1.0:
			break
	name = found[0]
	_from = found[1]
	_look_at(found[2])
	side = found[3]
	away = found[4]

## Where this camera stands in the middle of its shot: on which side of the pit, and how far from it.
func _stand() -> void:
	side = NAN           # It rides along, or hangs above: there is no side to it.
	away = 4.0
	if name.begins_with("shot"):
		var shot: Dictionary = views[_view]
		away = Vector2(_mid(shot, "dist", 12.0), _mid(shot, "high", 2.0)).length()
		if _mid(shot, "dist", 12.0) > 4.0:
			side = atan2(-hero.z, -hero.x) - deg_to_rad(_mid(shot, "swing", 0.0))
	elif name in ["low", "orbit", "crowd", "crane", "roof"]:
		away = {low = 9.4, orbit = 9.5, crowd = 13.5, crane = 14.0, roof = 17.0}[name]
		side = _from
	elif name == "postcard":
		away = 12.5
		side = atan2(-hero.z, -hero.x)
	elif name == "town":
		away = 9.6
		side = PI / 2 + 0.24 if _way > 0 else 0.10

static func _mid(shot: Dictionary, key: String, other: float) -> float:
	var ends = shot.get(key)
	return (ends[0] + ends[1]) / 2.0 if ends else other

## How different two cameras are: 1 and up is another picture.
func _apart(other) -> float:
	if name == other.name:
		return 0.0
	if is_nan(side) or is_nan(other.side):
		return 1.0
	return absf(angle_difference(side, other.side)) / APART + absf(log(away / other.away)) / log(2.5)

func far_off() -> bool:
	return name.begins_with("shot") and _view < views.size() and not views[_view].get("busy", false)

func _look_at(which: int) -> void:
	if views:
		_view = posmod(which, views.size())
		hero = views[_view].at

## `ride` is the car. `voice` pushes in, and `jolt` shakes the hand.
func follow(delta: float, clock: float, bar: float, ride: Node3D, voice: float, pulse: float, jolt: float, tall: bool) -> void:
	var t := bar - since
	var car: Vector3 = ride.position
	low = 0.17
	if name in INSIDE:
		var seen: Dictionary = ride.inside(t)
		if seen:
			at = ride.seat() * (seen[name][0] as Vector3)
			goal = ride.seat() * (seen[name][1] as Vector3)
			lens = minf(96.0, seen[name][2] * (1.2 if tall else 1.0)) * (1.0 - 0.05 * voice - 0.02 * pulse)
			low = 0.0
			_shake(delta, clock, jolt)
			return
		name = "chase"       # It has left that car.
	if name.begins_with("shot") and _view < views.size():
		_move(views[_view], t, car, voice, pulse)
		if tall:
			lens = minf(78.0, lens * 1.35)
		_shake(delta, clock, jolt)
		return
	match name:
		"hood":        # On the end of the bonnet, looking back into all the faces.
			at = ride.transform * Vector3(-1.05 * _way, 1.62 + ride.tall + 0.05 * t, -0.99 - ride.long + 0.18 * t)
			goal = ride.transform * Vector3(0.05, 1.18 + ride.tall, 0.75)
			lens = 47
		"door":        # Beside it, going along.
			at = ride.transform * Vector3((3.7 - 0.25 * t) * _way, 1.55 + ride.tall, -1.5 + 0.9 * t)
			goal = ride.transform * Vector3(0, 0.98 + ride.tall, 0.35)
			lens = 50
			low = 0.20
		"chase":       # Behind the ones on the deck.
			at = ride.transform * Vector3((2.1 - 0.5 * t) * _way, 2.05 + ride.tall, 2.34 + ride.long - 0.2 * t)
			goal = ride.transform * Vector3(0, 1.05 + ride.tall, 0.3)
			lens = 50
		"low":         # On the ground before the crowd's feet. It comes right past.
			var a := _from + 0.16 * _way * t
			at = Vector3(cos(a) * 9.35, 0.42, sin(a) * 9.35)
			goal = car * 0.80 + Vector3(0, 0.75, 0)
			lens = 36
			low = 0.20
		"crane":
			var a := _from + 0.12 * _way * t
			at = Vector3(cos(a), 0, sin(a)) * (13.5 - 0.9 * t) + Vector3(0, 7.2 - 0.75 * t, 0)
			goal = car * 0.45 + Vector3(0, 0.3, 0)
			lens = 46
			low = 0.12
		"town":        # Downtown behind it, or the port.
			var a := (PI / 2 + 0.24 if _way > 0 else 0.10) + 0.05 * t
			at = Vector3(cos(a) * 9.5, 1.35 + 0.1 * t, sin(a) * 9.5)
			goal = car * 0.25 + Vector3(0, 1.25, 0)
			lens = 56
			low = 0.20
		"postcard":    # From across the pit, with the landmark standing over the car.
			var way := Vector3(hero.x, 0, hero.z).normalized()
			var side := way.cross(Vector3.UP)
			at = -way * (12.5 - 0.4 * t) + side * (1.6 - 0.5 * t) * _way + Vector3(0, 1.5 + 0.15 * t, 0)
			at.y += _over(atan2(at.z, at.x))
			goal = car * 0.20 + way * 6.0 + Vector3(0, clampf(12.5 * hero.y / Vector2(hero.x, hero.z).length() * 1.1 + 0.9, 2.0, 6.5), 0)
			lens = 56
			low = 0.14
		"crowd":       # Between the ears of the last row.
			var a := _from + 0.05 * _way * t
			at = Vector3(cos(a), 0, sin(a)) * 13.4 + Vector3(0, 1.72 + _over(a), 0)
			goal = car * 0.7 + Vector3(0, 0.75, 0)
			lens = 36
			low = 0.13
		"roof":        # From the helicopter.
			var a := _from + 0.20 * _way * t
			at = Vector3(cos(a), 0, sin(a)) * 5.5 + Vector3(0, 16.5 - 0.5 * t, 0)
			goal = car * 0.7
			lens = 52
			low = 0.20
		_:
			var a := _from + 0.28 * _way * t
			at = Vector3(cos(a) * 9.4, 1.65 + 0.35 * sin(t * 0.8), sin(a) * 9.4)
			goal = car * 0.70 + Vector3(0, 0.85, 0)
			lens = 42
	if tall:      # A narrow window needs more height for the same width.
		lens = minf(74.0, lens * 1.5)
	lens *= 1.0 - 0.07 * voice - 0.025 * pulse
	_shake(delta, clock, jolt)

## How much higher to hold the camera at this angle, so that no lowrider hops into it.
func _over(a: float) -> float:
	var near := 0.0
	for b in hops:
		near = maxf(near, smoothstep(0.34, 0.18, absf(angle_difference(a, b))))
	return 0.65 * near

func _shake(delta: float, clock: float, jolt: float) -> void:
	_hand = _hand.lerp(Vector3(sin(clock * 1.9), sin(clock * 2.3 + 1.0), sin(clock * 1.7 + 2.0)) * 0.05 + Vector3(sin(clock * 43.0), sin(clock * 51.0), 0) * 0.05 * jolt, 1 - exp(-delta * 20.0))
	goal += _hand * clampf(at.distance_to(goal) / 12.0, 0.5, 1.0) * clampf(lens / 45.0, 0.2, 1.0)

## One of the moves made for this place, `t` bars in.
func _move(shot: Dictionary, t: float, car: Vector3, voice: float, pulse: float) -> void:
	var u := clampf(t / maxf(long, 0.5), 0.0, 1.0)
	u = lerpf(u, u * u * (3.0 - 2.0 * u), 0.7)     # It starts and stops softly, but never stands still.
	var part := func(key: String, other: float) -> float:
		var ends = shot.get(key)
		return lerpf(ends[0], ends[1], u) if ends else other
	var way := Vector3(hero.x, 0, hero.z).normalized()
	var far: float = part.call("dist", 12.0)
	var back := -way.rotated(Vector3.UP, deg_to_rad(part.call("swing", 0.0)))
	at = back * far + Vector3(0, part.call("high", 2.0), 0)
	if floor_.is_valid():
		at.y = maxf(at.y, floor_.call(at.x, at.z) + 0.8)
	lens = part.call("lens", 50.0)
	if shot.has("hold"):
		lens = rad_to_deg(2.0 * atan(float(shot.hold) / far))
	lens *= 1.0 - 0.03 * voice - 0.012 * pulse
	# It follows the car a little, less from far off.
	var mid := car * clampf(4.0 / far, 0.0, 0.35)
	var ahead := Vector3(mid.x - at.x, 0, mid.z - at.z).normalized()
	var up := deg_to_rad(part.call("tilt", 0.0))
	goal = at + (ahead * cos(up) + Vector3.UP * sin(up)) * 40.0
	low = 0.0

func aim(eye: Camera3D, mirror: Camera3D) -> void:
	eye.look_at_from_position(at, goal, Vector3.UP)
	var high := 2.0 * NEAR * tan(deg_to_rad(lens) / 2.0)
	eye.set_frustum(high, Vector2(0, low * high), NEAR, reach)
	# The same from under the ground, so its picture is upside down.
	var way := -eye.basis.z
	var under := Vector3(way.x, -way.y, way.z)
	var right := eye.basis.x
	mirror.transform = Transform3D(Basis(right, right.cross(under), -under), Vector3(at.x, -at.y, at.z))
	mirror.set_frustum(high, Vector2(0, -low * high), NEAR, reach)
