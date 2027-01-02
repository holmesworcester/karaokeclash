extends SceneTree
## The sideshow on tour, headless: the song's cities are heard at the right bar, and every city builds
## with an open pit and its first landmark ahead.

const Cities := preload("res://themes/sideshow/cities.gd")
const Town := preload("res://themes/sideshow/town.gd")
const Street := preload("res://themes/sideshow/street.gd")
const Hills := preload("res://themes/sideshow/hills.gd")
const Lane := preload("res://core/lane.gd")
const Theme_ := preload("res://core/theme.gd")
const SONG := ["paris", "london", "los-angeles", "chicago", "tokyo", "baghdad", "new-york", "moscow", "memphis", "cape-town", "dallas", "amsterdam", "boston", "berlin", "san-francisco"]

var failed := 0
var climbed := false
var crewed := 0
var looked := 0       ## Street meshes whose pit was checked to the end.

func _init() -> void:
	_check(load("res://themes/sideshow/theme.gd").can_instantiate(), "the theme does not compile")
	var cities := Cities.all()
	_words(cities)
	_tour(cities)
	for slug in SONG:
		_check(cities.has(slug), "%s is missing" % slug)
	var builder: Script = Town
	_check(builder.can_instantiate(), "town.gd does not compile")
	if builder.can_instantiate():
		for slug in cities:
			if not cities[slug].has("spot_of"):    # Those are only ever shown as they stand.
				_build(slug, cities[slug])
		# Landmarks are optional.
		var bare: Dictionary = cities.paris.duplicate()
		bare.landmarks = []
		_build("paris", bare)
	var stood := 0
	_check((Street as Script).can_instantiate(), "street.gd does not compile")
	for slug in cities:
		if (Street as Script).can_instantiate() and FileAccess.file_exists("%s/%s.street.json" % [Cities.DIR, slug]):
			_stands(slug, cities[slug])
			stood += 1
	_check(stood == cities.size(), "only %d of %d cities can be shown as they stand" % [stood, cities.size()])
	_check(looked == stood * 2, "a street check did not finish")
	_check((Hills as Script).can_instantiate(), "hills.gd does not compile")
	if (Hills as Script).can_instantiate():
		for slug in ["san-francisco", "san-francisco-market"]:
			climbed = false
			_hill(slug, cities[slug])
	_check(climbed, "the hill check did not finish")
	for slug in ["san-francisco", "san-francisco-market", "paris", "moscow", ""]:
		_crew(slug, cities)
	_check(crewed == 5, "a check of the singers' cameras did not finish")
	_check(Cities.spot(cities, "san-francisco") == "san-francisco" and Cities.spot(cities, "paris", "san-francisco-market") == "paris", "the pit is not where the city is")
	_check(Cities.spot(cities, "san-francisco", "san-francisco-market") == "san-francisco-market", "Market Street cannot be asked for")
	print("Sideshow cities passed" if not failed else "%d sideshow city checks failed" % failed)
	quit(1 if failed else 0)

func _check(good: bool, what: String) -> void:
	if not good:
		failed += 1
		printerr(what)

func _sheet(rows: Array) -> RefCounted:
	var lane := Lane.new()
	var n := [0]
	lane.load_page({singers = [], lines = rows.map(func(row): return [0, row.map(func(w):
		n[0] += 1
		return [w[0], w[1], w[1] + 0.1, n[0], []]), 0, 0, 999])})
	return lane

func _words(cities: Dictionary) -> void:
	for pair in [["Paris,", "paris"], ["New York!", "new-york"], ["L.A.", "los-angeles"], ["CAPE TOWN", "cape-town"], ["Bagdad", "baghdad"], ["Tokio", "tokyo"], ["San Francisco", "san-francisco"], ["The Sound of San Francisco", "san-francisco"], ["بغداد،", "baghdad"], ["...", ""], ["comparison", ""], ["the new yorker", ""]]:
		var got := Cities.named(cities, pair[0])
		_check(got == pair[1], "%s is heard as '%s', not '%s'" % [pair[0], got, pair[1]])

func _tour(cities: Dictionary) -> void:
	var lead := _sheet([[["Are", 0.5], ["you", 0.75], ["going", 1.0]], [["Paris,", 4.0], ["London", 4.5]], [["New", 6.0], ["York", 6.25]], [["Cape", 8.0], ["Town", 8.5]]])
	var other := _sheet([[["Paris,", 4.0]]])
	var line := Cities.timeline(cities, [lead.lines, other.lines])
	_check(line == [[4.0, "paris"], [4.5, "london"], [6.0, "new-york"], [8.0, "cape-town"]], "the timeline is %s" % [line])
	_check(Cities.is_tour(line), "four cities are a tour")
	for pair in [[0.0, "paris"], [4.2, "paris"], [4.5, "london"], [7.9, "new-york"], [50.0, "cape-town"]]:
		var got := Cities.at(line, pair[0], "")
		_check(got == pair[1], "at bar %s the pit is in '%s', not %s" % [pair[0], got, pair[1]])
	# As the import heard "The Sound of San Francisco": a word to a line, "L.A." as "la".
	var heard := _sheet([[["paris", 1.0]], [["london", 1.5]], [["la", 2.0]], [["chicago", 2.5]], [["new", 3.0]], [["york", 3.25]], [["San-Fran-cisco", 4.0]]])
	_check(Cities.timeline(cities, [heard.lines]).map(func(it): return it[1]) == ["paris", "london", "los-angeles", "chicago", "new-york", "san-francisco"], "the heard list is %s" % [Cities.timeline(cities, [heard.lines])])
	var humming := _sheet([[["la", 1.0], ["la", 1.25], ["la", 1.5], ["dam", 2.0]]])
	_check(Cities.timeline(cities, [humming.lines]).is_empty(), "humming goes to %s" % [Cities.timeline(cities, [humming.lines])])
	var two := Cities.timeline(cities, [_sheet([[["London", 1.0], ["Berlin", 2.0]]]).lines])
	_check(Cities.at(two, 5.0, "") == "" and Cities.at(two, 5.0, "london") == "london", "two names are not a tour")

func _build(slug: String, spec: Dictionary) -> void:
	var map = JSON.parse_string(FileAccess.get_file_as_string("%s/%s.map.json" % [Cities.DIR, slug]))
	_check(map is Dictionary and map.get("buildings", []).size() > 0, "%s has no streets" % slug)
	if not map is Dictionary:
		return
	var town := Town.new(spec, map, StandardMaterial3D.new(), Theme_.face)
	_open_pit(slug, town.get_child(0).mesh)
	_check(town.hero.z < -60 and town.hero.y > 8, "%s's first landmark is not ahead: %s" % [slug, town.hero])
	town.free()

func _open_pit(slug: String, mesh: ArrayMesh) -> void:
	var points: PackedVector3Array = mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	_check(points.size() > 2000, "%s is nearly empty" % slug)
	var intruder := Vector3.ZERO
	for p in points:
		# The car needs the pit, up to the height of anything it could hit.
		if Vector2(p.x, p.z).length() < 16.0 and p.y > 0.2 and p.y < 6.0:
			intruder = p
	_check(intruder == Vector3.ZERO, "%s has something in the pit at %s" % [slug, intruder])
	# Nor may a lawn or a pond lie over the asphalt.
	var listed = mesh.surface_get_arrays(0)[Mesh.ARRAY_INDEX]
	var order: PackedInt32Array = listed if listed != null and listed.size() else PackedInt32Array(range(points.size()))
	var covered := false
	for k in range(0, order.size(), 3):
		var tri := [points[order[k]], points[order[k + 1]], points[order[k + 2]]]
		if tri.all(func(p): return p.y < 0.2) and Geometry2D.is_point_in_polygon(Vector2.ZERO, PackedVector2Array(tri.map(func(p): return Vector2(p.x, p.z)))):
			covered = true
	_check(not covered, "%s has something laid over the pit" % slug)

## As it stands: real buildings and roads, a landmark only on the skyline, and still an open pit.
func _stands(slug: String, spec: Dictionary) -> void:
	var map: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("%s/%s.street.json" % [Cities.DIR, slug]))
	_check(map.buildings.size() > 0 and map.roads.size() > 20, "%s's street is nearly empty" % slug)
	var it := Street.new(spec, map, StandardMaterial3D.new(), StandardMaterial3D.new(), Theme_.face)
	var meshes := it.get_children().filter(func(c): return c is MeshInstance3D and c.mesh is ArrayMesh)
	_check(meshes.size() == 2, "%s has no ground or no walls" % slug)
	for one in meshes:
		_open_pit(slug, one.mesh)
		looked += 1
	# A backdrop is far off, and still shows: higher in the sky than a distant roof.
	if spec.street.has("backdrop"):
		var shows := 0.0
		for p in meshes[0].mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]:
			var far := Vector2(p.x, p.z).length()
			if far > 420.0:
				shows = maxf(shows, p.y / far)
		_check(shows > 0.12, "%s's backdrop does not show on the skyline: %s" % [slug, shows])
	it.free()

## San Francisco, from below the top of Twin Peaks and from Market Street: the real ground, Sutro Tower where it
## stands, fog in the west and sun downtown, and cameras that never go through a hill or a house.
func _hill(slug: String, spec: Dictionary) -> void:
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("%s/%s.hills.json" % [Cities.DIR, slug]))
	var lights := Image.load_from_file(ProjectSettings.globalize_path("%s/%s.lights.png" % [Cities.DIR, slug]))
	var at_ := func(lat: float, lon: float) -> Vector2:
		return Vector2((lon - spec.hills.at[1]) * 111320 * cos(deg_to_rad(spec.hills.at[0])), (spec.hills.at[0] - lat) * 110950)
	var fog := Image.load_from_file(ProjectSettings.globalize_path("%s/%s.fog.png" % [Cities.DIR, slug]))
	var it := Hills.new(spec, data, lights.duplicate(), fog)
	var street: bool = it.street
	# The fog comes in off the ocean and is patchy: it covers the west side and the Golden Gate, and leaves the
	# Mission and downtown in the sun.
	var fogged := func(lat: float, lon: float) -> float:
		var p: Vector2 = (at_.call(lat, lon) / (2.0 * data.far) + Vector2(0.5, 0.5)) * fog.get_width()
		return fog.get_pixelv(Vector2i(p)).r
	for place in [["the Sunset", 37.754, -122.500], ["the Richmond", 37.778, -122.495], ["the Golden Gate", 37.819, -122.478], ["the saddle by Sutro Tower", 37.7561, -122.4558]]:
		_check(fogged.call(place[1], place[2]) > 0.7, "%s: no fog over %s" % [slug, place[0]])
	for place in [["the Mission", 37.760, -122.415], ["downtown", 37.790, -122.402], ["Potrero Hill", 37.758, -122.400]]:
		_check(fogged.call(place[1], place[2]) < 0.1, "%s: fog over %s" % [slug, place[0]])
	for k in 36:   # Level under the pit, and no hillside pokes through it.
		var p := Vector2.from_angle(TAU * k / 36) * (Hills.EDGE - 1.0)
		_check(absf(it.height(p.x, p.y)) < 1.1, "%s: the pit is not level at %s" % [slug, p])
	_check(data.buildings.size() > 3000, "%s: only %d buildings" % [slug, data.buildings.size()])
	_check(data.buildings.all(func(b): return Vector2(b[2][0], b[2][1]).length() > 30), "%s: a building stands in the pit" % slug)
	_check(data.sun.size() == data.heights.size() and data.sky.size() == data.heights.size(), "%s: the ground has no light on it" % slug)
	# The bay is water and the Mission is streets, in the picture the ground is painted from.
	var colour := func(lat: float, lon: float) -> Color:
		var p: Vector2 = (at_.call(lat, lon) / (2.0 * data.far) + Vector2(0.5, 0.5)) * lights.get_width()
		return lights.get_pixelv(Vector2i(p))
	_check(colour.call(37.800, -122.370).g > 0.9 and colour.call(37.760, -122.418).g < 0.1, "%s: the bay is not where the water is" % slug)
	var lit := 0.0
	for k in 40:
		lit = maxf(lit, colour.call(37.760, -122.421 + k * 0.0001).r)
	_check(lit > 0.3, "%s: no streets in the Mission" % slug)
	var mast: Dictionary = data.towers[0]
	var top := Vector3(mast.at[0], mast.at[1] + mast.height, mast.at[2])
	_check(absf(top.y + data.base - 553) < 8, "%s: the top of Sutro Tower is %d m above the sea, not 553" % [slug, top.y + data.base])
	if street:
		_check(Vector2(top.x, top.z).length() > 3000 and data.base < 40, "%s is not downtown" % slug)
	else:
		# Below the top: the hill stands well over the pit to the south and west, and the city falls away to the
		# north and east.
		_check(data.base > 180 and Vector2(top.x, top.z).length() < 800, "%s: the pit is %s m up" % [slug, data.base])
		var rise := func(bearing: float) -> float:
			var high := -90.0
			for d in range(40, 600, 10):
				var p := Vector2(sin(deg_to_rad(bearing)), -cos(deg_to_rad(bearing))) * d
				high = maxf(high, rad_to_deg(atan2(it.height(p.x, p.y) - 2.0, d)))
			return high
		for bearing in [165.0, 195.0, 225.0, 255.0]:
			_check(rise.call(bearing) > 10, "the hill is only %d degrees up at bearing %d" % [rise.call(bearing), bearing])
		for bearing in [0.0, 30.0, 60.0]:
			_check(rise.call(bearing) < 0, "the hill shuts out the city at bearing %d" % bearing)
		_check(data.trees.size() / 4 > 5000, "only %d trees" % (data.trees.size() / 4))
	_check(it.views.size() == 8 and it.views[0].name.begins_with("Sutro"), "%s: the cameras look at %s" % [slug, it.views.map(func(v): return v.name)])
	_moves(slug, it, top)
	it.free()
	climbed = true

## Every move a camera makes here, all the way through: above the ground and outside the houses, with the car in
## the picture, and with Sutro Tower in it where the move is named for it.
func _moves(slug: String, it: Node3D, top: Vector3) -> void:
	var blocks := []      # [plan, how high], of every house near enough to matter.
	if it.street:
		var map: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("%s/%s.street.json" % [Cities.DIR, slug]))
		for row in map.buildings:
			var plan := PackedVector2Array()
			for k in range(0, row[6].size() - 1, 2):
				plan.append(Vector2(row[6][k], row[6][k + 1]))
			blocks.append([plan, row[1]])
	for row in it._data.buildings:
		if Vector2(row[2][0], row[2][1]).length() < 700 or it.street:
			var plan := PackedVector2Array()
			for k in range(0, row[2].size() - 1, 2):
				plan.append(Vector2(row[2][k], row[2][k + 1]))
			blocks.append([plan, row[1]])
	# The first thing between two points, or "".
	var between := func(a: Vector3, b: Vector3) -> String:
		var from := Vector2(a.x, a.z)
		var to := Vector2(b.x, b.z)
		for block in blocks:
			for k in block[0].size():
				var hit = Geometry2D.segment_intersects_segment(from, to, block[0][k], block[0][(k + 1) % block[0].size()])
				if hit != null and lerpf(a.y, b.y, from.distance_to(hit) / maxf(from.distance_to(to), 0.01)) < block[1]:
					return "a house at %s" % hit
		for k in range(1, 120):
			var p := a.lerp(b, k / 120.0)
			if Vector2(p.x, p.z).length() > Hills.EDGE and p.y < it.height(p.x, p.z) and a.distance_to(b) * (1 - k / 120.0) > 150:
				return "the hill at %s" % p
		return ""
	var who = (load("res://themes/sideshow/eye.gd") as Script).new()
	who.views = it.views
	who.floor_ = it.height
	var car := Node3D.new()
	for k in it.views.size():
		who._look_at(k)
		who.name = "shot%d" % k
		who.since = 0.0
		who.long = it.views[k].bars
		var before := Vector3.INF
		for n in 9:
			who.follow(0.016, 0.0, who.long * n / 8.0, car, 0.0, 0.0, 0.0, false)
			var label := "%s, %s, %d/8 of the way" % [slug, it.views[k].name, n]
			_check(who.at.y > it.height(who.at.x, who.at.z) + 0.3, "%s: the camera is in the ground" % label)
			for block in blocks:
				if who.at.y < block[1] + 1.0 and Geometry2D.is_point_in_polygon(Vector2(who.at.x, who.at.z), block[0]):
					_check(false, "%s: the camera is in a house" % label)
			_check(before == Vector3.INF or before.distance_to(who.at) > 0.02, "%s: the camera stands still" % label)
			before = who.at
			var hidden: String = between.call(who.at, Vector3(0, 1.5, 0)) if who.at.length() > Hills.EDGE else ""
			_check(hidden == "", "%s: the car is behind %s" % [label, hidden])
			var look: Basis = Basis.looking_at(who.goal - who.at, Vector3.UP)
			var seen := func(p: Vector3) -> bool:    # Inside a 16:9 picture.
				var q: Vector3 = look.inverse() * (p - who.at)
				var half: float = tan(deg_to_rad(who.lens / 2.0))
				return q.z < 0 and absf(q.y / q.z) < half and absf(q.x / q.z) < half * 16.0 / 9.0
			_check(seen.call(Vector3(0, 1.0, 0)) or n == 0 or who.at.length() < 60 and it.views[k].name in ["up out of the crowd", "up over the crowd"], "%s: the car is out of the picture" % label)
			if it.views[k].name.begins_with("Sutro") and n == 8 or it.views[k].name in ["a long way off", "over the roofs"]:
				var crown := top - Vector3(0, 69, 0)
				_check(seen.call(crown), "%s: Sutro Tower is out of the picture" % label)
				_check(between.call(who.at, crown) == "", "%s: Sutro Tower is behind %s" % [label, between.call(who.at, crown)])
	car.free()

## Four singers in one place, for 160 bars, some singing and some not: each window has a camera of its own, and no two
## show the same picture.
func _crew(slug: String, cities: Dictionary) -> void:
	var Eye: Script = load("res://themes/sideshow/eye.gd")
	var ring: Node3D = (load("res://themes/sideshow/ring.gd") as Script).new(1, 2)
	var boats: Array = ring.spots.filter(func(it): return it[1] == "boat").map(func(it): return it[0].affine_inverse())
	var half: Vector2 = (load("res://themes/sideshow/car.gd") as Script).KINDS.boat.half
	_check(boats.size() == 5, "there are %d lowriders" % boats.size())
	var hill: Node3D = null
	if slug.begins_with("san-francisco"):
		var at_ := "%s/%s" % [Cities.DIR, slug]
		hill = Hills.new(cities[slug], JSON.parse_string(FileAccess.get_file_as_string(at_ + ".hills.json")), Image.load_from_file(ProjectSettings.globalize_path(at_ + ".lights.png")), Image.load_from_file(ProjectSettings.globalize_path(at_ + ".fog.png")))
	var crew := []
	var car: Node3D = (load("res://themes/sideshow/ride.gd") as Script).new(null, Theme_.face("BarlowCondensed"), 1, 2)
	car.dress(cities[slug].get("car", {}) if slug else {})
	var within: bool = not car.inside().is_empty()
	_check(within == (slug == "moscow"), "%s is%s seen from within the car" % [slug, "" if within else " not"])
	var rides := 0
	for i in 4:
		var who = Eye.new()
		who.hops = ring.lowriders()
		who.inside = within
		if hill:
			who.views = hill.views
			who.hero = hill.hero
			who.floor_ = hill.height
		elif slug:
			who.hero = Vector3(300, 120, -900)
		if slug:
			who.show_off(0.0, i + 1, crew.duplicate())
		else:
			who.cut(0.0, i + 1, false, crew.duplicate())
		crew.append(who)
	if slug:
		_check(crew[0].name == ("shot0" if hill else "postcard") or within and crew.any(func(it): return it.name == "postcard") and crew.any(func(it): return it.name in Eye.INSIDE), "%s: nobody starts with the view of the place" % slug)
	var alike := 0
	var pairs := 0
	var seen := {}
	var near := 0
	var sung := 0
	for n in 160 * 4:
		var bar := n / 4.0
		car.position = Vector3(cos(bar * 1.3), 0, sin(bar * 1.3)) * 4.0
		car.rotation.y = -bar * 2.1
		for i in 4:
			var who = crew[i]
			var busy := (n / 64 + i) % 4 < 2 or n > 480      # Two at a time, and in the end all of them.
			if n % 4 == 0 and bar - who.since >= who.long - 0.13:
				who.cut(bar, i + 1, busy, crew.filter(func(it): return it != who))
			who.follow(0.016, bar, bar, car, 0.0, 0.0, 0.0, false)
			if who.name.begins_with("shot"):
				seen[who.name] = true
			rides += int(who.name in Eye.INSIDE)
			for boat in boats:      # Seen from the car, which turns round its back wheels when it hops.
				var at_: Vector3 = boat * who.at - Vector3(0, 0.36, 1.5)
				for hop in 5:
					var p := at_.rotated(Vector3.RIGHT, -ring.HOP * hop / 4.0) + Vector3(0, 0.36, 1.5)
					var inside: bool = absf(p.x) < half.x + 0.1 and absf(p.z) < half.y + 0.1 and p.y < (1.1 if p.z < -0.8 else 1.5)
					_check(not inside, "%s: at bar %s a lowrider hops through the camera of '%s'" % [slug, bar, who.name])
			if busy:
				sung += 1
				near += int(who.at.distance_to(car.position) < 20.0)
		for a in 4:
			for b in a:
				pairs += 1
				_check(crew[a].name != crew[b].name, "%s: at bar %s two windows have '%s'" % [slug, bar, crew[a].name])
				var turned: float = (crew[a].goal - crew[a].at).angle_to(crew[b].goal - crew[b].at)
				var further: float = absf(log(crew[a].at.distance_to(car.position) / crew[b].at.distance_to(car.position)))
				alike += int(turned < deg_to_rad(20) and further < log(1.5))
	print("%s: %.1f%% of the time two windows look alike, %d%% of the singing is seen from near, %d moves" % [slug if slug else "oakland", 100.0 * alike / pairs, 100 * near / sung, seen.size()])
	_check(alike < pairs * 0.03, "%s: %d of %d pairs of windows show the same picture" % [slug, alike, pairs])
	_check((rides > 640 * 4 / 3) if within else rides == 0, "%s: %d of %d views are from within the car" % [slug, rides, 640 * 4])
	_check(near > sung * 0.6, "%s: only %d of %d singers are seen from near" % [slug, near, sung])
	_check(not hill or seen.size() == hill.views.size(), "%s: only %s are ever seen" % [slug, seen.keys()])
	car.free()
	ring.free()
	if hill:
		hill.free()
	crewed += 1
