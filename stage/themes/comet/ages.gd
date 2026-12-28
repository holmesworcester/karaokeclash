extends RefCounted
## The ages: which cards stand in which row, from the farthest to the nearest. A window's height is 1.
## `foot`: where it stands. `ride`: how much a wave lifts it. `drift`: its way in a beat. `spare`: a busy machine leaves it out.
## `near`: the comet is in front of the people. `behind`: arms reach up from behind the row. `free`: where the sky is free for the year.

const CROWD := [["grin", 0.50], ["tophat", 0.40], ["plume", 0.47], ["beard", 0.57], ["glass", 0.49], ["braid", 0.45], ["blanket", 0.62]]
const LONDON := 5
static var ALL := [
	{year = "1066", keep = 0.45, free = 0.74, rows = [
		{cards = [["1066-tower", 0.62, 1]], foot = 0.98, gap = 1.6, drift = 0.010, ride = 0.1, shade = 0.55, spare = true},
		{cards = [["1066-ship", 0.84, 1]], foot = 1.0, pin = 0.25, ride = 1.0, hop = 0.014, rock = 0.05},
		{cards = [["1066-sea", 0.20, 1]], foot = 1.04, gap = -0.002, drift = 0.03, ride = 1.0, water = true, swell = 0.012},
		{cards = [["1066-pointing", 0.58, 1]], foot = 1.09, pin = 0.56, ride = 1.0, hop = 0.05},
		{cards = [["1066-waving", 0.60, 1]], foot = 1.10, pin = 0.88, ride = 1.0, hop = 0.05},
		{cards = [["1066-border", 0.17, 1]], foot = 1.09, gap = -0.002, drift = 0.05, ride = 0.4, shade = 0.8, water = true, swell = 0.004},
	]},
	{year = "1607", keep = 0.0, free = 0.80, rows = [
		{cards = [["1607-tower", 0.55, 1], ["1607-port", 0.26, 1]], foot = 0.86, gap = 0.35, drift = 0.012, ride = 0.15, shade = 0.8},
		{cards = [["1607-far", 0.24, 1]], foot = 1.02, gap = -0.002, drift = 0.016, ride = 0.4, shade = 0.72, water = true, swell = 0.0},
		{cards = [["1607-ship", 0.92, 1]], foot = 1.03, pin = 0.25, ride = 1.0, hop = 0.014, rock = 0.055},
		{cards = [["1607-sea", 0.32, 1]], foot = 1.14, gap = -0.20, drift = 0.03, ride = 0.8, shade = 0.86, water = true, swell = 0.014},
		{cards = [["1607-rowers", 0.22, 1]], foot = 1.0, gap = 0.95, drift = -0.03, ride = 1.0, hop = 0.014, rock = 0.07},
		{cards = [["1607-sea", 0.36, -1]], foot = 1.29, gap = -0.22, drift = 0.05, ride = 1.0, water = true, swell = 0.02},
	]},
	{year = "1835", keep = 0.3, free = 0.79, rows = [
		{cards = [["1835-fuji", 0.24, 1]], foot = 0.93, pin = 0.62, ride = 0.1},
		{cards = [["1835-wave", 0.98, 1]], foot = 1.18, pin = 0.20, ride = 0.7, water = true, swell = 0.02, long = 2.0},
		{cards = [["1835-front", 0.52, 1]], foot = 1.26, gap = -0.58, drift = 0.035, ride = 1.0, water = true, swell = 0.02, long = 3.0},
		{cards = [["1835-porter", 0.60, 1]], foot = 1.13, pin = 0.07, ride = 1.0, hop = 0.03},
		{cards = [["1835-lady", 0.64, 1]], foot = 1.15, pin = 0.55, ride = 1.0, hop = 0.03, number = 1},
		{cards = [["1835-maid", 0.61, 1]], foot = 1.16, pin = 0.66, ride = 1.0, hop = 0.03, number = 2},
		{cards = [["1835-lord", 0.60, 1]], foot = 1.15, pin = 0.93, ride = 1.0, hop = 0.03, number = 3},
	]},
	{year = "1910", keep = 0.0, free = 0.5, near = true, rows = _crowd("1910")},
	{year = "2061", keep = 0.0, free = 0.62, near = true, rows = _crowd("2061", [{cards = [["2061-ship", 0.52, 1]], foot = 0.76, pin = 0.24, ride = 0.7, hop = 0.03, rock = 0.04}])},
	{year = "1607", keep = 0.0, free = 0.74, near = true, rows = [
		{cards = [["1605-london", 0.24, 1]], foot = 0.755, gap = -0.002, drift = 0.006, ride = 0.1, shade = 0.62},
		{cards = [["1607-far", 0.12, 1]], foot = 0.84, gap = -0.002, drift = 0.016, ride = 0.3, shade = 0.55, water = true, swell = 0.0},
		_plotter("john", 0.33, 0.265, 0.80, 1),
		_plotter("chris", 0.54, 0.21, 1.0, 2),
		_plotter("percy", 0.49, 0.32, 1.0, 3),
		_plotter("guido", 0.48, 0.405, 1.0, 4),
		_plotter("robert", 0.49, 0.19, 1.0, 5),
		_plotter("robin", 0.48, 0.48, 1.0, 6),
		_plotter("thomas", 0.44, 0.955, 1.0, 0),
		{dominoes = true},
	]},
]
static var _pictures := {}

## The same people, in the same places, in two ages, and what flies over their city.
static func _crowd(year: String, above := []) -> Array:
	var near := CROWD.map(func(it): return [year + "-" + it[0], it[1], 1])
	return [{cards = [[year + "-city", 0.66, 1]], foot = 1.10, gap = -0.01, drift = 0.012, ride = 0.12, shade = 0.9}] + above + [
		{cards = near, foot = 1.17, gap = -0.03, drift = 0.022, ride = 1.0, hop = 0.04, behind = true},
	]

## One man of the old engraving. They stand together as they do there.
static func _plotter(name_: String, tall: float, pin: float, foot: float, number: int) -> Dictionary:
	return {cards = [["1605-" + name_, tall, 1]], foot = foot, pin = pin, ride = 0.8, hop = 0.02, lean = 0.3, number = number}

static func picture(name_: String) -> ImageTexture:
	if not _pictures.has(name_):
		var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/comet/art/%s.webp" % name_))
		image.generate_mipmaps()
		_pictures[name_] = ImageTexture.create_from_image(image)
	return _pictures[name_]

## How large a card is, in heights of the window.
static func size_of(card: Array) -> Vector2:
	var its := picture(card[0]).get_size()
	return Vector2(card[1] * its.x / its.y, card[1])

## Every card of a row that can be seen: [card, its middle, its size, its number], in heights.
static func standing(row: Dictionary, wide: float, beat: float) -> Array:
	var seen := []
	if row.has("pin"):
		var its := size_of(row.cards[0])
		return [[row.cards[0], minf(row.pin * wide, its.x / 2 - 0.03) if row.has("water") else row.pin * wide, its, row.get("number", 0)]]
	var sizes: Array = row.cards.map(func(card): return size_of(card))
	var round_: float = sizes.reduce(func(sum, size): return sum + size.x + row.gap, 0.0)
	var x := -fposmod(row.drift * beat + 0.3 * round_, round_)
	var n := 0
	while x < wide:
		var k: int = n % sizes.size()
		if x + sizes[k].x > -0.05:
			seen.append([row.cards[k], x + sizes[k].x / 2, sizes[k], n])
		x += sizes[k].x + row.gap
		n += 1
	return seen
