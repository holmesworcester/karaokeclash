extends RefCounted
## The sun in dark glasses who cannot keep still, high in the top right window, behind whatever cloud goes
## by. The clouds are the sky shader's, in theme.gd.

const INK := Color(0.23, 0.08, 0.20)

## Only the window that is furthest up and to the right has the sun.
func paint_sun(canvas: CanvasItem, stage, rects: Dictionary) -> void:
	var best = null
	for i in rects:
		var r: Rect2 = rects[i]
		if best == null or r.position.y < rects[best].position.y - 1 or (r.position.y < rects[best].position.y + 1 and r.end.x > rects[best].end.x):
			best = i
	if best != null:
		var rect: Rect2 = rects[best]
		var u := minf(rect.size.x / 960, rect.size.y / 540)
		_sun(canvas, stage, rect.position + rect.size * Vector2(0.89, 0.27), u * 1.15, 0)

## Leans one way on one beat and the other way on the next, throwing its arms about.
func _sun(canvas: CanvasItem, stage, at: Vector2, u: float, lane: int) -> void:
	var beat: float = stage.beat + lane * 0.5
	var sway := sin(PI * beat)
	var hop := absf(sin(PI * beat))
	var r := 40.0 * u
	at += Vector2(sway * 18, -hop * 14) * u
	var gold := Color(1.0, 0.82, 0.16)
	var edge := Color(0.95, 0.47, 0.10)
	for n in 12:    # The rays turn, and stick out further on every beat.
		var a: float = n * TAU / 12 + stage.clock * 0.7
		var far := r * (1.42 + 0.22 * hop * (1.0 if n % 2 else 0.5) + (0.0 if n % 2 else 0.14))
		canvas.draw_colored_polygon(PackedVector2Array([at + Vector2.from_angle(a - 0.16) * r * 1.1, at + Vector2.from_angle(a) * far, at + Vector2.from_angle(a + 0.16) * r * 1.1]), gold)
	for side in [-1, 1]:    # Arms: one up, the other down, turn about.
		var up: float = sway * side
		var shoulder := at + Vector2(side * r * 0.85, r * 0.2)
		var elbow := shoulder + Vector2(side * 24, -6 - 14 * up) * u
		var hand := elbow + Vector2(side * 8, -24 * up) * u
		for pass_ in [[13.0, edge], [8.0, gold]]:
			canvas.draw_polyline(PackedVector2Array([shoulder, elbow, hand]), pass_[1], pass_[0] * u, true)
		canvas.draw_circle(hand, 8 * u, gold)
	canvas.draw_set_transform(at, 0.22 * sway, Vector2(1.0 + 0.07 * (1.0 - hop), 1.0 - 0.07 * (1.0 - hop)))
	canvas.draw_circle(Vector2.ZERO, r + 4 * u, edge)
	canvas.draw_circle(Vector2.ZERO, r, gold)
	for side in [-1, 1]:    # The glasses.
		canvas.draw_circle(Vector2(side * 0.40 * r, -0.14 * r), 0.31 * r, INK)
		canvas.draw_line(Vector2(side * 0.52 * r, -0.30 * r), Vector2(side * 0.34 * r, -0.28 * r), Color(1, 1, 1, 0.9), 4 * u, true)
		canvas.draw_line(Vector2(side * 0.68 * r, -0.18 * r), Vector2(side * r, -0.26 * r), INK, 4 * u, true)
		canvas.draw_circle(Vector2(side * 0.62 * r, 0.24 * r), 0.13 * r, Color(1.0, 0.45, 0.45, 0.7))
	canvas.draw_line(Vector2(-0.12 * r, -0.18 * r), Vector2(0.12 * r, -0.18 * r), INK, 5 * u)
	var grin := PackedVector2Array()
	for n in 11:
		grin.append(Vector2(-0.38 + 0.076 * n, 0.24 + 0.30 * sin(PI * n / 10.0)) * r)
	canvas.draw_colored_polygon(grin, INK)
	canvas.draw_set_transform(Vector2.ZERO)
