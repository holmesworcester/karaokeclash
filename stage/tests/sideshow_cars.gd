extends SceneTree
## Every city's own car, headless: it builds, stands on its wheels, and holds seven kittens where they belong. And
## where a city is seen from within the car, no camera leaves the cabin or looks out of somebody's head.

const Cities := preload("res://themes/sideshow/cities.gd")
const Garage := preload("res://themes/sideshow/garage.gd")
const Ride := preload("res://themes/sideshow/ride.gd")
const Car := preload("res://themes/sideshow/car.gd")
const Theme_ := preload("res://core/theme.gd")

var failed := 0
var done := 0

func _init() -> void:
	var cities := Cities.all()
	var ride := Ride.new(null, Theme_.face("BarlowCondensed"), 1, 2)
	# Shaped on another core first, and then built within a frame.
	var tries := 0
	while not ride.coming(cities.paris.car) and tries < 1000:
		OS.delay_msec(10)
		tries += 1
	_check(tries < 1000 and ride.car.is_empty(), "the car of Paris is never ready, or they are in it too soon")
	_check(ride.car.is_empty() and ride.long == 2.36 and ride.tall == 0.0 and _shown(ride) == 1, "at home it is not the convertible")
	var homes := {}
	for slug in cities:
		var order: Dictionary = cities[slug].get("car", {})
		_check(Garage.KINDS.has(order.get("kind", "")), "%s has no car of its own" % slug)
		var where: String = cities[slug].get("spot_of", slug)
		_check(homes.get(order.get("kind", ""), where) == where, "%s and %s drive the same car" % [slug, homes.get(order.get("kind", ""))])
		homes[order.get("kind", "")] = where
		_stands(slug, order, ride)
	_check(done == cities.size(), "only %d of %d cars were checked to the end" % [done, cities.size()])
	for row in [["MEW 510", "BarlowCondensed"], ["222 CAT", "DejaVuSans-Bold"], ["М510ЯУ", "DejaVuSans-Bold"], ["ニャン 2-22", "DelaGothicOne"]]:
		_check(Ride.writes(row[0], Theme_.face("BarlowCondensed")) == Theme_.face(row[1]), "'%s' is not written in %s" % row)
	# A car is built once, before it is needed, and one that nobody can build is the convertible.
	_check(not ride.coming(cities.paris.car), "the car of Paris is built twice")
	ride.dress({kind = "spaceship"})
	_check(ride.car.is_empty() and _shown(ride) == 1, "an unknown car is not the convertible")
	ride.dress(cities.moscow.car)
	_check(ride.inside().size() == 3, "Moscow is not seen from within")
	ride.dress({})
	_check(ride.inside().is_empty() and ride.car.is_empty(), "the convertible is still Moscow's")
	ride.free()
	print("Sideshow cars passed" if not failed else "%d sideshow car checks failed" % failed)
	quit(1 if failed else 0)

func _check(good: bool, what: String) -> void:
	if not good:
		failed += 1
		printerr(what)

func _shown(ride: Node3D) -> int:
	return ride.body.get_children().filter(func(it): return it.visible).size()

func _stands(slug: String, order: Dictionary, ride: Node3D) -> void:
	ride.dress(order)
	var what: Dictionary = ride.car
	_check(_shown(ride) == 1, "%s: %d cars at once" % [slug, _shown(ride)])
	# The body: whole, off the ground, and as long as it says.
	var made: Array = Garage.make(order.kind)
	var at: PackedVector3Array = made[0].surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	var bad := 0
	var low := INF
	for p in at:
		bad += int(not p.is_finite())
		low = minf(low, p.y)
	_check(at.size() > 5000 and bad == 0, "%s: %d points, %d of them nowhere" % [slug, at.size(), bad])
	_check(low > 0.05, "%s: it drags on the ground at %.2f" % [slug, low])
	_check(made[0].get_aabb().size.z < 2 * what.half.y + 0.55 and made[0].get_aabb().size.x < 2 * what.half.x + 0.35, "%s: something sticks out: %s" % [slug, made[0].get_aabb()])
	_check((made[1] != null) == what.has("roof"), "%s: a roof without glass, or glass without a roof" % slug)
	# Four wheels, on the ground, under the body and not inside it.
	var on := 0
	for hub in ride.wheels:
		on += int(hub.visible)
		_check(absf(hub.position.y - what.roll) < 0.001, "%s: a wheel does not touch the ground" % slug)
		var out: float = absf(hub.position.x) + 0.142 * what.roll / Car.ROLLS
		_check(out < what.half.x + 0.10 and out > what.half.x * 0.72, "%s: a wheel stands %.2f out of %.2f" % [slug, out, what.half.x])
	_check(on == 4 and ride.get_children().filter(func(it): return it != ride.body and it.visible).size() == 4, "%s: not four wheels" % slug)
	_check(ride.wheels[0].position.z < -0.8 and ride.wheels[3].position.z > 0.8, "%s: its axles are not at its ends" % slug)
	# Its lamps are on its nose.
	_check(ride.lamps.size() == 2 and ride.lamps.all(func(p): return p.y > 0.4 and p.y < 1.3 and p.z < what.axles.x and p.z > -what.half.y - 0.2), "%s: lamps at %s" % [slug, ride.lamps])
	# The plate can be read: each of its letters is in the font, and it is not wider than the car.
	var shell: Node = ride.body.get_children().filter(func(it): return it.visible)[0]
	var words: Array = shell.find_children("*", "MeshInstance3D", true, false).filter(func(it): return it.mesh is TextMesh and it.mesh.text == order.get("plate", ""))
	_check(words.size() == 1, "%s: no plate" % slug)
	for it in words:
		for c in it.mesh.text:
			_check(Ride.owns(it.mesh.font, c), "%s: its plate has no letter for '%s'" % [slug, c])
	# Seven kittens, the first one at the wheel. Those with a roof over them fit under it, and everybody is on or in the car.
	var crew := Garage.crew(what)
	var places := Garage.places(what)
	_check(crew.size() == 7 and ride._litter.multimesh.visible_instance_count in [-1, 7], "%s: %d on board" % [slug, crew.size()])
	var seated: int = what.crew[0] + what.crew[1]
	for k in crew.size():
		var spot: Vector3 = crew[k][0].origin
		var size: float = crew[k][0].basis.get_scale().y
		_check(absf(spot.x) < what.half.x and absf(spot.z) < what.half.y, "%s: kitten %d is beside the car, at %s" % [slug, k, spot])
		if k < seated and what.has("roof"):
			_check(spot.y + 0.98 * size < places.top + 0.01, "%s: kitten %d goes through the roof by %.2f" % [slug, k, spot.y + 0.98 * size - places.top])
			_check(spot.z > what.hole[0] + 0.3 and spot.z < what.hole[1] and absf(spot.x) < what.roof[0].x - 0.15, "%s: kitten %d does not sit in the cabin" % [slug, k])
		for n in k:
			_check(spot.distance_to(crew[n][0].origin) > 0.30, "%s: kittens %d and %d sit in each other" % [slug, n, k])
	_check(crew[0][4] == preload("res://themes/sideshow/kitten.gd").DRIVE and (crew[0][0].origin.x > 0) == what.rhd, "%s: nobody drives" % slug)
	_check(ride._helm.position.distance_to(crew[0][0].origin) < 0.62, "%s: the wheel is out of reach" % slug)
	# From within.
	if what.has("roof"):
		for bar in [0.0, 1.0, 2.0]:
			var seen: Dictionary = Garage.inside(what, bar)
			for view in seen:
				var eye: Vector3 = seen[view][0]
				_check(absf(eye.x) < what.roof[0].x and eye.y > places.sill and eye.y < places.top - 0.03 and eye.z > what.hole[0] and eye.z < what.hole[1], "%s: '%s' is not in the cabin, but at %s" % [slug, view, eye])
				if order.get("inside", false):
					for k in crew.size():
						var head: Vector3 = crew[k][0] * Vector3(0, 0.68, -0.05)
						_check(eye.distance_to(head) > 0.27, "%s: '%s' is in the head of kitten %d" % [slug, view, k])
	done += 1
