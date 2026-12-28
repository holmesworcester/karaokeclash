extends Object
## The mouse pointer, pixel by pixel as it was: # is black, o is white.

const SHAPES := {
	"arrow": [Vector2(0, 0), ["#", "##", "#o#", "#oo#", "#ooo#", "#oooo#", "#ooooo#", "#oooooo#", "#ooooooo#", "#oooooooo#", "#ooooo#####", "#oo#oo#", "#o# #oo#", "##  #oo#", "#    #oo#", "     #oo#", "      ##"]],
	"hand": [Vector2(6, 0), ["     ##", "    #oo#", "    #oo#", "    #oo#", "    #oo#", "    #oo###", "    #oo#oo###", "    #oo#oo#oo##", "    #oo#oo#oo#o#", "### #oo#oo#oo#oo#", "#oo##oooooooo#oo#", "#ooo#ooooooooooo#", " #oo#ooooooooooo#",
		"  #o#ooooooooooo#", "  #ooooooooooooo#", "   #oooooooooooo#", "   #ooooooooooo#", "    #oooooooooo#", "    #oooooooooo#", "     #oooooooo#", "     #oooooooo#", "     ##########"]],
}

static func paint(canvas: CanvasItem, shape: String, at: Vector2, px: float, alpha: float) -> void:
	var from: Vector2 = at - SHAPES[shape][0] * px
	var rows: Array = SHAPES[shape][1]
	for y in rows.size():
		var x := 0
		while x < rows[y].length():   # One box for each piece of one color.
			var long := 1
			while x + long < rows[y].length() and rows[y][x + long] == rows[y][x]:
				long += 1
			if rows[y][x] != " ":
				canvas.draw_rect(Rect2(from + Vector2(x, y) * px, Vector2(long, 1) * px), Color(Color.BLACK if rows[y][x] == "#" else Color.WHITE, alpha))
			x += long
