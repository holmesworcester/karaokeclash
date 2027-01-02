extends RefCounted
## Once in a long while the storm finds the blender. Every window's is struck at once, and for a second
## everybody in the yard is a cartoon skeleton.

const EVERY := 75.0   ## Seconds to one strike in each such stretch: two or three a song.
const LASTS := 1.1    ## and how long the skeletons show.
const SMOKE := 1.4    ## Seconds they smoke afterwards.

## Seconds since the last strike, or a large number before the first one.
static func ago(clock: float) -> float:
	for n in [floori(clock / EVERY), floori(clock / EVERY) - 1]:
		if n < 0:
			break
		var at: float = n * EVERY + 20.0 + fposmod(sin(n * 91.7) * 4375.85, 1.0) * (EVERY - 40.0)
		if clock >= at:
			return clock - at
	return 999.0

## One blink back to flesh on the way, and no more: faster flicker is hard on the eyes.
static func bones(clock: float) -> bool:
	var t := ago(clock)
	return t < LASTS and not (t > 0.45 and t < 0.6)

## The bolt, out of the top of the window into the lid of the blender, and the current crawling over it.
static func paint(canvas: CanvasItem, clock: float, top: float, mouth: Vector2, u: float) -> void:
	var t := ago(clock)
	if t >= LASTS:
		return
	var jump := floorf(t * 9.0)
	var shake := func(n: float) -> float: return fposmod(sin(n * 12.99 + jump * 7.23) * 43758.5, 1.0) - 0.5
	if t < 0.4:
		var line := PackedVector2Array()
		for n in 10:
			var k := n / 9.0
			line.append(Vector2(mouth.x + (1.0 - k) * 70 * u + shake.call(n) * 70 * u * sin(PI * k), lerpf(top, mouth.y, k)))
		var fade := 1.0 - smoothstep(0.25, 0.4, t)
		for pass_ in [[34.0, Color(1.0, 0.9, 0.35, 0.35)], [15.0, Color(1.0, 0.95, 0.5, 0.95)], [6.0, Color.WHITE]]:
			canvas.draw_polyline(line, Color(pass_[1], pass_[1].a * fade), pass_[0] * u, true)
		canvas.draw_circle(mouth, 46 * u, Color(1.0, 0.95, 0.6, 0.6 * fade))
	for n in 6:   # Arcs round the blender while it lasts.
		var a: float = n * TAU / 6 + shake.call(n + 20) * 1.5
		var from := mouth + Vector2(0, 110 * u) + Vector2(cos(a) * 75, sin(a) * 120) * u
		var out := Vector2.from_angle(a) * 46 * u
		var side: Vector2 = out.orthogonal() * (0.5 + shake.call(n + 40))
		canvas.draw_polyline(PackedVector2Array([from, from + out * 0.35 + side * 0.5, from + out * 0.65 - side * 0.4, from + out]), Color(0.75, 0.95, 1.0, 1.0 - t / LASTS * 0.5), 5 * u, true)
