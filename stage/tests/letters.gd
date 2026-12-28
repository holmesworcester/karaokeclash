extends SceneTree
## How far the drawn letters of Mammoth Works reach while they work, for tests/test_stage_letters.py: for each letter the
## least and the most x and y in six beats, how far a part travels, and how far a wheel's middle is from its pivot.

func _init() -> void:
	var Letters: Script = load("res://themes/mammoths/letters.gd")
	Letters.new(null).free()
	var sheet := Image.load_from_file(ProjectSettings.globalize_path("res://themes/mammoths/art/letters.webp"))
	var told := {}
	for name_ in Letters.book:
		var least := Vector2.INF
		var most := -Vector2.INF
		var far := 0.0
		var off := 0.0
		for part in Letters.book[name_].parts:
			var rim := _rim(sheet, part[0])
			if part.size() > 2 and part[2] == "turn":
				var middle := Rect2(rim[0], Vector2.ZERO)
				for p in rim:
					middle = middle.expand(p)
				off = maxf(off, middle.get_center().distance_to(Vector2(part[1][0], part[1][1])))
			var first: Transform2D = Letters.moved(part, 0.0)[0][0]
			for k in 6 * 24:
				for where in Letters.moved(part, k / 24.0):
					if where[1] < 0.1:
						continue
					for p in rim:
						var at: Vector2 = where[0] * p
						least = least.min(at)
						most = most.max(at)
						far = maxf(far, at.distance_to(first * p))
		told[name_] = [least.x, least.y, most.x, most.y, far, off]
	print("REACH ", JSON.stringify(told))
	quit()

## The outermost points of a piece, in units.
func _rim(sheet: Image, s: Array) -> PackedVector2Array:
	var points := PackedVector2Array()
	for y in range(0, int(s[3]), 2):
		for x in range(0, int(s[2]), 2):
			if sheet.get_pixel(int(s[0]) + x, int(s[1]) + y).a > 0.5:
				points.append(Vector2(s[4] + x / s[6], s[5] + y / s[6]))
	return Geometry2D.convex_hull(points)
