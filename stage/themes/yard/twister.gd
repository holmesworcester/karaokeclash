extends RefCounted
## When a singer is hot, the sky answers: a tornado comes down behind the yard, wanders across it and
## ropes away. Only now and then, however hot they stay.

const HOT := 6           ## Words in a row that it takes,
const LASTS := 5.0       ## bars that it stays,
const REST := 10.0       ## and bars before the same singer can raise another.
const COILS := 22

var since := [-99.0, -99.0, -99.0, -99.0]   ## The bar at which each lane's last one touched down.

func new_song() -> void:
	since = [-99.0, -99.0, -99.0, -99.0]

func watch(stage) -> void:
	for i in 4:
		if stage.lanes[i].streak >= HOT and (stage.bar - since[i] > LASTS + REST or stage.bar < since[i]):
			since[i] = stage.bar

## 0 when there is none, else how far through its stay it is.
func through(stage, lane: int) -> float:
	var f: float = (stage.bar - since[lane]) / LASTS
	return f if f > 0.0 and f < 1.0 else 0.0

func paint(canvas: CanvasItem, stage, rect: Rect2, u: float, lane: int) -> void:
	var f := through(stage, lane)
	if f == 0.0:
		return
	var tone: Color = stage.lanes[lane].color
	var sky := rect.position.y + rect.size.y * 0.24
	var ground := rect.end.y - 170 * u
	var down := smoothstep(0.0, 0.14, f)                 # It reaches down, and at the end
	var thin := 1.0 - smoothstep(0.82, 1.0, f) * 0.85    # it ropes out.
	var x := rect.position.x + rect.size.x * lerpf(0.84, 0.24, f) + sin(f * 17.0) * 30 * u
	var spine := PackedVector2Array()
	var wide: Array = []
	for n in COILS + 1:
		var k := n / float(COILS) * down
		var sway: float = sin(k * 4.2 + stage.clock * 3.1) * 38 * u * sin(PI * k) + (1.0 - k) * (1.0 - k) * 90 * u
		spine.append(Vector2(x + sway, lerpf(sky, ground, k)))
		wide.append((13 + 105 * pow(1.0 - k, 2.1)) * u * thin)
	var alpha := smoothstep(0.0, 0.05, f) * (1.0 - smoothstep(0.93, 1.0, f))
	var dark := tone.darkened(0.80)
	var left := PackedVector2Array()
	var right := PackedVector2Array()
	for n in spine.size():
		left.append(spine[n] - Vector2(wide[n], 0))
		right.append(spine[n] + Vector2(wide[n], 0))
	for n in spine.size() - 1:   # In slices: a whole outline that crosses itself will not fill.
		canvas.draw_colored_polygon(PackedVector2Array([left[n], right[n], right[n + 1], left[n + 1]]), Color(dark, 0.90 * alpha))
	# It turns: bands running round it, dark and pale by turns.
	for n in range(1, spine.size()):
		var turn: float = stage.clock * 11.0 + n * 1.9
		var pale := Color(tone.lerp(Color.WHITE, 0.35), (0.55 if n % 3 == 0 else 0.25) * alpha)
		canvas.draw_set_transform(spine[n] + Vector2(sin(turn) * wide[n] * 0.14, 0), 0.0, Vector2(1.0, 0.26))
		canvas.draw_arc(Vector2.ZERO, wide[n] * 1.06, turn, turn + PI * 0.9, 14, pale, 7 * u, true)
		canvas.draw_arc(Vector2.ZERO, wide[n] * 1.12, turn + PI * 1.1, turn + PI * 1.7, 10, Color(dark, alpha), 9 * u, true)
		canvas.draw_set_transform(Vector2.ZERO)
	# Where it touches, the yard goes up: dirt, leaves and pickets going round.
	if down >= 1.0:
		var foot := spine[spine.size() - 1]
		for n in 16:
			var a: float = stage.clock * (5.0 + (n % 4)) + n * 2.4
			var far := (20 + (n * 13) % 60) * u
			var at := foot + Vector2(cos(a) * far, sin(a) * far * 0.3 - ((n * 7) % 46) * u)
			var bit := Color(0.96, 0.92, 0.86) if n % 4 == 0 else Color(0.34, 0.24, 0.18) if n % 2 else Color(0.30, 0.55, 0.22)
			canvas.draw_set_transform(at, a * 1.7)
			canvas.draw_rect(Rect2(Vector2(-4, -11 if n % 4 == 0 else -5) * u, Vector2(8, 22 if n % 4 == 0 else 10) * u), Color(bit, alpha))
			canvas.draw_set_transform(Vector2.ZERO)
