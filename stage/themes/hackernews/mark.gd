extends Object
## The page's two small signs: the site's mark, which was made up for this theme, and the vote arrow.

const Type := preload("res://themes/hackernews/type.gd")
const ORANGE := Color("ff6600")
const SIDE := 20.0 / 24.0   ## How wide the mark is, for a bar that is 1 tall.

static func arrow(canvas: CanvasItem, foot: Vector2, u: float, color: Color) -> void:
	canvas.draw_colored_polygon(PackedVector2Array([foot + Vector2(-4.4, 0) * u, foot + Vector2(0, -9) * u, foot + Vector2(4.4, 0) * u]), color)

## Where the mark is in a bar this `tall`: a square, with a twelfth of the bar above and below it.
static func square(left: float, tall: float) -> Rect2:
	return Rect2(left, 0.5 * (1.0 - SIDE) * tall, SIDE * tall, SIDE * tall)

## HN in a square with a thin white border. The answer is where it ends.
static func letters(canvas: CanvasItem, type: Type, left: float, tall: float) -> float:
	var at := square(left, tall)
	var side := at.size.x
	canvas.draw_set_transform(Vector2.ZERO)
	canvas.draw_rect(at, Color.WHITE)
	canvas.draw_rect(at.grow(-side / 20.0), ORANGE)
	var px := 0.62 * side
	var narrow := 0.74 * side / type.wide("HN", px, true)
	type.put(canvas, "HN", at.position + Vector2(0.13 * side, 0.5 * (side + Type.CAPS * px)), px, Color.WHITE, true, narrow)
	return at.end.x
