extends RefCounted
## The blenders. Each lives the same short life over and over: it drops onto the counter, spins up, comes to
## a bad end (it erupts, shorts out or burns), tips off, and the next one drops. Some have nothing in them
## and do not mind. All of it follows the bar, and `pose` works out where every one is once a frame.

const ART := {base = Vector2(240, 160), jar = Vector2(260, 300), lid = Vector2(210, 60), banana = Vector2(100, 100), carrot = Vector2(100, 100),
	berry = Vector2(100, 100), scoop = Vector2(100, 100), cherry = Vector2(90, 120)}
const FOOD := ["banana", "carrot", "berry", "scoop", "banana", "carrot", "cherry"]
const FRONT := 3
const LIFE := 6.0     ## Bars from one drop to the next.
const INK := Color(0.23, 0.08, 0.20)
## The mic's own flavor first, then what goes with it.
const FLAVORS := [
	[Color(0.98, 0.33, 0.57), Color(1.0, 0.52, 0.62), Color(0.93, 0.27, 0.40)],
	[Color(0.98, 0.68, 0.14), Color(1.0, 0.54, 0.27), Color(0.99, 0.79, 0.25)],
	[Color(0.24, 0.74, 0.47), Color(0.52, 0.78, 0.28), Color(0.25, 0.77, 0.66)],
	[Color(0.33, 0.48, 0.97), Color(0.55, 0.40, 0.94), Color(0.27, 0.65, 0.95)]]
const BASES := [Color(1.0, 0.68, 0.82), Color(0.72, 0.90, 1.0), Color(0.78, 1.0, 0.84), Color(1.0, 0.90, 0.66), Color(0.86, 0.76, 1.0)]

var pictures := {}
var added := []      ## [mic, which, seconds old]
var go := [0.0, 0.0, 0.0, 0.0]
var all := []        ## This frame's blenders.

static func flavor(i: int, n: int) -> Color:
	return FLAVORS[i][posmod(n, 3)]

func _init() -> void:
	for name_ in ART:
		var image := Image.new()
		image.load_svg_from_string(FileAccess.get_file_as_string("res://themes/liquefy/art/%s.svg" % name_), 2.0)
		image.generate_mipmaps()
		pictures[name_] = ImageTexture.create_from_image(image)

func forget() -> void:
	added.clear()

func step(delta: float, stage) -> void:
	for i in 4:
		var want := clampf(maxf(0.45 + 0.55 * stage.lanes[i].heat, stage.crowd.solid), 0.0, 1.0)
		go[i] = lerpf(go[i], want, 1.0 - exp(-delta * 5))
	for it in added:
		it[2] += delta
	added = added.filter(func(it): return it[2] < 0.5)

func lob(i: int, which: int) -> void:
	if added.size() < 24:
		added.append([i, which, 0.0])

## The top of the counter, where they stand.
static func counter(rect: Rect2, u: float) -> float:
	return rect.end.y - 112 * u

func _foot(rect: Rect2, u: float, k: int) -> Vector2:
	return Vector2(rect.position.x + rect.size.x * (0.18 + 0.32 * k), counter(rect, u) + 8 * u)

func _size(rect: Rect2, u: float) -> float:
	return minf(u * 0.80, rect.size.x / FRONT / 270)

func mouth(rect: Rect2, u: float, k: int) -> Vector2:
	return _foot(rect, u, k) - Vector2(0, 420 * _size(rect, u))

func pose(stage, rects: Dictionary, units: Dictionary) -> void:
	all.clear()
	for i in rects:
		for k in FRONT:
			all.append(_pose(stage, i, rects[i], units[i], k))

func _pose(stage, i: int, rect: Rect2, u: float, k: int) -> Dictionary:
	var lived: float = (stage.bar + k * 2.05 + i * 0.7) / LIFE
	var life := int(floor(lived))
	var t: float = lived - floor(lived)
	var empty := posmod(life + k + i, 4) == 1
	var fate := posmod(life + k, 3)   # 0 erupts, 1 shorts out, 2 burns.
	var s := _size(rect, u)
	var e: float = go[i]
	var bad := smoothstep(0.56, 0.62, t)
	var wild := 2.6 if empty else 1.0
	var spin: float = stage.clock * (5.0 + 8.0 * e) * (1.4 if empty else 1.0) + k * 2.0
	var at := _foot(rect, u, k) + Vector2(sin(spin * 7.1), sin(spin * 9.3) * 0.5) * (3.0 + 7.0 * bad) * e * s * wild
	var turn: float = sin(stage.beat * PI + k) * (0.04 * e + 0.07 * bad) * wild
	if empty:   # Nothing to hold it down.
		at.y -= absf(sin(PI * stage.beat + k)) * 46 * e * s
		at.x += sin(PI * stage.beat * 0.5 + k) * 26 * e * s
	if t < 0.07:   # In from above, with a bounce.
		var f := t / 0.07
		at.y -= (1.0 - f * f) * (rect.size.y * 0.9)
	else:
		var settle := (t - 0.07) * LIFE
		at.y -= absf(sin(settle * 14.0)) * exp(-settle * 6.0) * 60 * s
	var drop := clampf((t - 0.88) / 0.12, 0.0, 1.0)
	if drop > 0.0:   # And over the edge.
		var way := 1.0 if (life + k) % 2 else -1.0
		turn += way * drop * 3.2
		at += Vector2(way * 130 * drop, 700 * drop * drop - 90 * sin(PI * minf(1.0, drop * 2.0))) * s
	var body := Transform2D(turn, at)
	var jar := body * Transform2D(0, Vector2(0, -146 * s))
	var lid := jar * (Vector2(0, -280) * s)
	var lean := turn
	var blown := clampf((t - 0.62) / 0.26, 0.0, 1.0)
	if fate == 0 and blown > 0.0:
		lid += Vector2((1 if k % 2 else -1) * 150 * blown, -300 * sin(PI * blown * 0.8)) * s
		lean += blown * TAU * 2
	else:
		lid.y -= maxf(0.0, sin(stage.beat * TAU + k)) * (14 + 30 * bad) * e * s * wild
	var level := 0.0 if empty else minf(252.0, 175 + 80 * smoothstep(0.07, 0.6, t) + 9 * sin(spin * 1.7))
	if not empty and t > 0.66 and fate == 0:
		level = maxf(130.0, level - (t - 0.66) * 700)
	return {i = i, k = k, u = u, s = s, rect = rect, t = t, life = life, fate = fate, empty = empty, e = e, bad = bad, spin = spin,
		at = at, turn = turn, body = body, jar = jar, lid = lid, lean = lean, drop = drop, level = level,
		color = flavor(i, life + k), foot = _foot(rect, u, k)}

func _part(canvas: CanvasItem, name_: String, at: Vector2, pivot: Vector2, scale: float, turn := 0.0, tint := Color.WHITE) -> void:
	canvas.draw_set_transform(at, turn, Vector2.ONE * scale)
	canvas.draw_texture_rect(pictures[name_], Rect2(-pivot, ART[name_]), false, tint)
	canvas.draw_set_transform(Vector2.ZERO)

func paint_bases(canvas: CanvasItem) -> void:
	for b in all:
		# The empty glass still has a back.
		canvas.draw_set_transform_matrix(b.jar)
		canvas.draw_colored_polygon(PackedVector2Array([Vector2(-62, -2) * b.s, Vector2(-90, -268) * b.s, Vector2(90, -268) * b.s, Vector2(62, -2) * b.s]), Color(1, 1, 1, 0.22))
		canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
		_part(canvas, "base", b.at, Vector2(120, 156), b.s, b.turn, BASES[posmod(b.life + b.k * 2 + b.i, BASES.size())])

## The shake in the jars.
func paint_within(goo) -> void:
	for b in all:
		if b.empty:
			continue
		var s: float = b.s
		var level: float = b.level
		var color: Color = b.color
		var spin: float = b.spin
		var e: float = b.e
		var half := func(h: float) -> float: return 58.0 + 26.0 * h / 266.0
		var tops := []
		for n in 17:   # A heavy surface: it heaves, and climbs the glass.
			var f := n / 16.0 * 2.0 - 1.0
			var h: float = level - 66 * e * (1.0 - f * f) * level / 250 + (15 + 16 * b.bad) * e * sin(spin * 1.3 + f * 3.4) + 7 * sin(spin * 2.1 - f * 7.0)
			tops.append(Vector2(f * half.call(h), -h) * s)
		goo.place(b.jar)
		for n in 16:   # In strips from the foot up, which no heave of the surface can upset.
			var left: float = (n / 8.0 - 1.0) * half.call(0.0) * s
			var right: float = ((n + 1) / 8.0 - 1.0) * half.call(0.0) * s
			goo.body(PackedVector2Array([Vector2(left, 0), tops[n], tops[n + 1], Vector2(right, 0)]), color)
		for n in tops.size():
			goo.blob(tops[n] + Vector2(0, 7 * s), (13 + 5 * sin(n * 2.7 + spin)) * s, color)
		for n in 7:   # Froth.
			var at: Vector2 = tops[2 + n * 2]
			goo.blob(at + Vector2(0, (-3 - 5 * sin(spin * 2.0 + n)) * s), (9 + 4 * (n % 3)) * s, color.lerp(Color.WHITE, 0.6))
	goo.place()

## Fruit in it, the glass over that, and the lids.
func paint_glass(canvas: CanvasItem) -> void:
	for b in all:
		var s: float = b.s
		if not b.empty:
			for n in 5:   # Whole bananas and carrots, going round without end, half sunk.
				var a: float = b.spin * (0.9 + 0.08 * n) + n * 1.26
				var h: float = 34.0 + fposmod(n * 47.0 + b.spin * 22.0, maxf(30.0, b.level - 70))
				var near := 0.75 + 0.25 * sin(a)
				var what: String = FOOD[posmod(b.life + b.k + n * 2, FOOD.size())]
				var pivot := Vector2(45, 84) if what == "cherry" else Vector2(50, 50)
				var sunk: Color = Color.WHITE.lerp(b.color, 0.55 - 0.45 * near)
				_part(canvas, what, b.jar * (Vector2(cos(a) * (50 + h * 0.08), -h) * s), pivot, s * 0.9 * near, a * 1.7, Color(sunk, 0.55 + 0.45 * near))
		_part(canvas, "jar", b.jar.origin, Vector2(120, 294), s, b.turn)

## The shake that got out: down the glass, over the counter, off its edge, and all over the screen.
func paint_without(goo, stage) -> void:
	goo.place()
	for b in all:
		var s: float = b.s
		var color: Color = b.color
		var foot: Vector2 = b.foot
		var edge: float = counter(b.rect, b.u) + 22 * b.u
		if b.empty:
			continue
		var full := smoothstep(0.22, 0.5, b.t)
		if full > 0.0 and b.drop <= 0.0:
			for n in 3:   # Over the rim.
				var from: Vector2 = b.jar * (Vector2(-72 + n * 70, -262) * s)
				var age: float = fposmod(stage.bar * (0.42 + 0.11 * n) + b.k * 0.3 + n * 0.37, 1.0)
				goo.drip(from, (130 + 130 * b.bad) * s * full, (23 + 6 * (n % 2)) * s * full, age, color)
			for n in 8:   # A thick lip of it.
				goo.blob(b.jar * (Vector2(-86 + n * 24.5, -264 + 6 * sin(n * 2.3 + stage.bar)) * s), (19 + 12 * absf(sin(n * 1.7 + b.life))) * s * full, color)
		# A puddle that spreads, and runs off the edge in strings. It stays when the blender has gone.
		var spread: float = smoothstep(0.2, 0.9, b.t) * (1.0 - smoothstep(0.96, 1.0, b.t))
		if spread > 0.0:
			for n in 9:
				var x: float = (n - 4) * 30 * s * (0.5 + 0.7 * spread)
				goo.blob(Vector2(foot.x + x, edge - 12 * b.u + 3 * sin(n * 2.0) * b.u), (32 - absf(n - 4) * 3.0) * s * spread * 1.2, color)
			for n in 3:
				var age: float = fposmod(stage.bar * (0.3 + 0.07 * n) + n * 0.41 + b.k * 0.2, 1.0)
				goo.drip(Vector2(foot.x + (n - 1) * 70 * s, edge - 6 * b.u), (52 + 18 * n) * b.u * spread, 21 * s * spread, age, color)
		if b.fate == 0 and b.t > 0.62:
			_erupt(goo, b)
	for it in added:   # A well sung word lands with a splash.
		for b in all:
			if b.i == it[0] and b.k == it[1]:
				var f: float = it[2] / 0.5
				var from: Vector2 = b.jar * (Vector2(0, -262) * b.s)
				for n in 11:
					var a := -PI * (0.08 + 0.84 * n / 10.0)
					var way: Vector2 = Vector2(cos(a), sin(a)) * (90 + 60 * absf(sin(n * 3.1))) * b.s
					goo.blob(from + way * f + Vector2(0, 170 * f * f * b.s), (32 - 22 * f) * b.s, b.color)

## Up it goes, and some of it stays on the glass of the screen and slides.
func _erupt(goo, b: Dictionary) -> void:
	var s: float = b.s
	var age: float = b.t - 0.62
	var color: Color = b.color
	var from: Vector2 = b.foot - Vector2(0, 410 * s)
	var much := clampf(1.0 - (age - 0.12) * 9.0, 0.0, 1.0)
	if much > 0.0:
		for n in 30:
			var f := fposmod(age * 9.0 + n * 0.033, 1.0)
			var way := Vector2((n % 7 - 3) * 58 * f, -330 * f + 260 * f * f)
			goo.blob(from + way * s, (44 - 24 * f) * s * much, color)
	var fade := 1.0 - smoothstep(0.30, 0.38, age)
	for n in 3:   # Beside the glass, clear of one another.
		var dice := absi(hash(Vector3i(b.life, b.k * 7 + n, b.i)))
		var side := 1.0 if n % 2 else -1.0
		var at: Vector2 = b.foot + Vector2(side * (110 + dice % 50) * s, -(230 + n * 130 + (dice >> 9) % 60) * s)
		at.x = clampf(at.x, b.rect.position.x + 30 * b.u, b.rect.end.x - 30 * b.u)
		at.y = maxf(at.y, b.rect.position.y + 24 * b.u)
		var hit := clampf((age - 0.015 * n) * 30.0, 0.0, 1.0)
		var r := (32 + dice % 22) * s * hit * fade
		var slid := Vector2(0, maxf(0.0, age) * (260 + dice % 200) * s)
		goo.blob(at + slid * 0.5, r, color)
		for q in 6:
			var way := Vector2.from_angle(q * 1.05 + dice % 7)
			goo.blob(at + slid * 0.5 + way * r * 1.25, r * (0.26 + 0.2 * ((dice >> q) % 2)), color)
		for q in 8:   # The trail it leaves.
			var f := q / 7.0
			goo.blob(at + slid * (0.5 + f * 0.9), r * (0.3 + 0.45 * f * f), color)

## Lids, fire, sparks, and whatever is on its way in.
func paint_top(canvas: CanvasItem, stage) -> void:
	for b in all:
		var s: float = b.s
		_part(canvas, "lid", b.lid, Vector2(105, 40), s * 0.92, b.lean)
		if b.fate == 0 and b.t > 0.62 and b.t < 0.70:   # With fruit.
			var f: float = (b.t - 0.62) / 0.08
			for n in 4:
				var way := Vector2((n - 1.5) * 190 * f, -330 * f + 380 * f * f)
				_part(canvas, FOOD[n], b.foot - Vector2(0, 410 * s) + way * s, Vector2(50, 50), s, f * (9.0 + n))
		if b.drop <= 0.0 and (b.t > 0.62 or b.empty and b.t > 0.2):
			if b.fate == 1 or b.empty:
				_sparks(canvas, stage, b.body, s, b.k)
			elif b.fate == 2:
				_fire(canvas, stage, b.body * (Vector2(0, -30) * s), s, smoothstep(0.62, 0.70, b.t))
	for it in added:
		for b in all:
			if b.i == it[0] and b.k == it[1]:
				var f: float = it[2] / 0.5
				var what: String = FOOD[posmod(int(f * 3) + b.k + b.life, FOOD.size())]
				_part(canvas, what, (b.jar * (Vector2(0, -250) * b.s)) - Vector2(0, (1.0 - f * f) * 260 * b.s), Vector2(50, 50), b.s * 1.2, f * 7.0)

## A short: jagged blue light round the motor. It crawls, it does not flash.
func _sparks(canvas: CanvasItem, stage, body: Transform2D, s: float, k: int) -> void:
	for n in 5:
		var a := n * TAU / 5 + floorf(stage.clock * 9.0 + n) * 1.9 + k
		var from := body * (Vector2(cos(a) * 70, -70 + sin(a) * 50) * s)
		var line := PackedVector2Array([from])
		var way := Vector2.from_angle(a)
		for q in 4:
			from += (way * 34 + way.orthogonal() * (22 if q % 2 else -22)) * s
			line.append(from)
		canvas.draw_polyline(line, INK, 22 * s)
		canvas.draw_polyline(line, Color(0.45, 0.92, 1.0), 14 * s)
		canvas.draw_polyline(line, Color.WHITE, 6 * s)
		canvas.draw_circle(from, 7 * s, Color(1.0, 0.95, 0.4))

func _fire(canvas: CanvasItem, stage, at: Vector2, s: float, much: float) -> void:
	for flame in [[1.0, Color(0.98, 0.30, 0.36)], [0.72, Color(1.0, 0.60, 0.20)], [0.42, Color(1.0, 0.93, 0.50)]]:
		var shape := PackedVector2Array([Vector2(-96, 0) * s * flame[0]])
		for n in 9:
			var f := n / 8.0 * 2.0 - 1.0
			var tall: float = (60 + 120 * (1.0 - f * f)) * (1.0 if n % 2 == 0 else 0.45) * (1.0 + 0.22 * sin(stage.clock * 13.0 + n * 2.3))
			shape.append(Vector2(f * 112 + 9 * sin(stage.clock * 9.0 + n), -tall) * s * flame[0] * much)
		shape.append(Vector2(96, 0) * s * flame[0])
		canvas.draw_set_transform(at)
		if Geometry2D.triangulate_polygon(shape):
			canvas.draw_colored_polygon(shape, flame[1])
			canvas.draw_polyline(shape, INK, 4 * s, true)
		canvas.draw_set_transform(Vector2.ZERO)
	for n in 4:
		var f := fposmod(stage.beat * 0.4 + n * 0.25, 1.0)
		canvas.draw_circle(at + Vector2(sin(n * 2.1 + stage.beat) * 40 * f, -170 - 230 * f) * s, (18 + 34 * f) * s, Color(0.55, 0.42, 0.55, 0.6 * (1.0 - f) * much))
