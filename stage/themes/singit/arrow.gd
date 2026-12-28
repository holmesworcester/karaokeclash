extends RefCounted
## The arrow that everybody clicks, drawn once and kept: a head, a stem that fades, and a darker edge.

const WIDE := 15.0     ## In the site's own points.
const HIGH := 14.0
const SHAPE: Array[Vector2] = [Vector2(7.5, 0.4), Vector2(14.6, 8.0), Vector2(10.0, 8.0), Vector2(10.0, 13.7), Vector2(5.0, 13.7), Vector2(5.0, 8.0), Vector2(0.4, 8.0)]
const FINE := 9        ## Pixels to a point.

static var _made := {}

## `wide` is its width on the canvas. Upside down with `down`.
static func draw(canvas: CanvasItem, at: Vector2, wide: float, color: Color, down := false, flat := true) -> void:
	var size := Vector2(wide, wide * HIGH / WIDE)
	# A height below zero turns the picture over in its place.
	canvas.draw_texture_rect(picture(flat), Rect2(at - size / 2, Vector2(size.x, -size.y if down else size.y)), false, color)

static func picture(flat: bool) -> Texture2D:
	if not _made.has(flat):
		var img := Image.create_empty(int(WIDE * FINE), int(HIGH * FINE), false, Image.FORMAT_RGBA8)
		for y in img.get_height():
			for x in img.get_width():
				var p := Vector2(x + 0.5, y + 0.5) / FINE
				var d := _deep(p)
				var tone := 1.0 if flat else lerpf(0.80, 1.0, smoothstep(0.55, 0.85, d))
				var there := clampf(d * FINE + 0.5, 0, 1)
				if not flat:
					there *= lerpf(1.0, 0.5, smoothstep(8.0, 13.7, p.y) if d > 0.7 else 0.0)
				img.set_pixel(x, y, Color(tone, tone, tone, there))
		img.generate_mipmaps()
		_made[flat] = ImageTexture.create_from_image(img)
	return _made[flat]

## How far inside the outline a point is.
static func _deep(p: Vector2) -> float:
	var far := INF
	for k in SHAPE.size():
		far = minf(far, p.distance_to(Geometry2D.get_closest_point_to_segment(p, SHAPE[k], SHAPE[(k + 1) % SHAPE.size()])))
	return far if Geometry2D.is_point_in_polygon(p, PackedVector2Array(SHAPE)) else -far
