extends RefCounted
## Short-lived marks of a hit. Each one is a function of its age, so nothing piles up or drifts.

const MOST := 90
var items: Array[Dictionary] = []
var rng := RandomNumberGenerator.new()

func add(kind: String, at: Vector2, color: Color, size: float, life: float, more := {}) -> void:
	var it := {kind = kind, at = at, color = color, size = size, life = life, age = 0.0, turn = rng.randf() * TAU}
	it.merge(more)
	if kind == "spark" or kind == "paper":
		var ways := PackedVector2Array()
		var aim: float = more.get("aim", -PI / 2)
		var wide: float = more.get("wide", PI)
		for k in more.get("n", 10):
			ways.append(Vector2.from_angle(aim + rng.randf_range(-wide, wide)) * rng.randf_range(0.35, 1.0))
		it.ways = ways
	items.append(it)
	if items.size() > MOST:
		items.pop_front()

func step(delta: float) -> void:
	for it in items:
		it.age += delta
	items = items.filter(func(it): return it.age < it.life)

func paint(canvas: CanvasItem, kinds: Array) -> void:
	for it in items:
		if it.kind in kinds:
			call("_" + it.kind, canvas, it, it.age / it.life)

static func star(points: int, outer: float, inner: float, turn: float, jag := 0.0) -> PackedVector2Array:
	var shape := PackedVector2Array()
	for k in points * 2:
		var r := (outer * (1.0 + jag * sin(k * 7.3))) if k % 2 == 0 else inner
		shape.append(Vector2.from_angle(turn + PI * k / points) * r)
	return shape

func _star(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	var grow := 1.0 - pow(1.0 - t, 4)
	var r: float = it.size * (0.35 + 0.65 * grow)
	var thin := lerpf(0.42, 0.05, t)
	canvas.draw_set_transform(it.at)
	canvas.draw_colored_polygon(star(it.get("points", 9), r, r * thin, it.turn, 0.35), Color(it.color, 1.0 - t * t))
	canvas.draw_colored_polygon(star(it.get("points", 9), r * 0.6, r * thin * 0.7, it.turn, 0.35), Color(1, 1, 1, 1.0 - t))
	canvas.draw_set_transform(Vector2.ZERO)

func _ring(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	var grow := 1.0 - pow(1.0 - t, 3)
	canvas.draw_arc(it.at, it.size * grow, 0, TAU, 56, Color(it.color, 1.0 - t), maxf(1.0, it.size * 0.16 * (1.0 - t)), true)

func _spark(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	var drop: float = it.get("drop", 1.6) * it.size
	for way in it.ways:
		var now := _along(way, t, it.size, drop)
		var was := _along(way, maxf(0, t - 0.09), it.size, drop)
		canvas.draw_line(it.at + was, it.at + now, Color(it.color, 1.0 - t * t), maxf(1.0, it.size * 0.028 * (1.0 - t)), true)

static func _along(way: Vector2, t: float, size: float, drop: float) -> Vector2:
	return way * size * (1.0 - pow(1.0 - t, 2.2)) + Vector2(0, drop * t * t * 0.5)

## Scraps that tumble down.
func _paper(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	for k in it.ways.size():
		var p: Vector2 = it.at + _along(it.ways[k], t, it.size, it.size * 1.3)
		var spin: float = it.turn + k * 1.7 + t * (9 + 3 * k)
		canvas.draw_set_transform(p, spin, Vector2(1, cos(spin * 1.6)))
		var s: float = it.size * 0.036 * (1.0 - t * t * t)
		canvas.draw_rect(Rect2(-s, -s * 0.6, s * 2, s * 1.2), it.color)
	canvas.draw_set_transform(Vector2.ZERO)

func _slash(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	var long: float = it.size * (1.0 - pow(1.0 - t, 5))
	var wide: float = it.size * 0.07 * pow(1.0 - t, 1.5)
	canvas.draw_set_transform(it.at, it.get("angle", -0.5))
	canvas.draw_colored_polygon(PackedVector2Array([Vector2(-long, 0), Vector2(0, -wide), Vector2(long, 0), Vector2(0, wide)]), Color(it.color, 1.0 - t))
	canvas.draw_set_transform(Vector2.ZERO)

## Words that slam in, hold and leave. `look` is a Callable(canvas, text, at, px, scale, alpha, color).
func _text(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	var inn := clampf(it.age / 0.12, 0, 1)
	var out := clampf((it.age - it.life + 0.22) / 0.22, 0, 1)
	var scale := lerpf(2.4, 1.0, 1.0 - pow(1.0 - inn, 3)) + 0.05 * sin(minf(1.0, it.age / 0.4) * PI)
	it.look.call(canvas, it.text, it.at - Vector2(0, it.size * 0.6 * out), int(it.size), scale, inn * (1.0 - out), it.color)
