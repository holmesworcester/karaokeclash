extends RefCounted
## The site's colors, with its orange and its pale blue traded for one mic's color.

const LINK := Color("0000ff")
const NAME := Color("336699")

var page: Color      ## The ground, always light enough for dark type.
var mist: Color      ## Large quiet shapes on it.
var band: Color      ## The header,
var tab: Color       ## a tab that is not chosen,
var edge: Color      ## and the line under them.
var strong: Color    ## In place of the orange.
var deep: Color
var plate: Color     ## Behind the words that have been sung,
var letter: Color    ## and the words on it.
var grey: Color      ## Small type,
var faint: Color     ## the score and arrows that nobody has touched,
var rank: Color      ## and the place of a post.

func _init(c: Color) -> void:
	var low := minf(c.r, minf(c.g, c.b))
	page = Color.WHITE.lerp(c, 0.18 / (1.0 - low))
	mist = page.lerp(c, 0.17)
	band = Color.WHITE.lerp(c, 0.62)
	tab = Color.WHITE.lerp(c, 0.26)
	edge = c.darkened(0.22)
	var gold := c.h > 0.08 and c.h < 0.19
	strong = c.darkened(0.06 if gold else 0.10)
	deep = c.darkened(0.62)
	plate = c if gold else c.darkened(clampf(0.75 * c.get_luminance() - 0.16, 0.08, 0.4))
	letter = Color("2b1800") if gold else Color.WHITE
	grey = Color("7d7d7d").lerp(deep, 0.45)
	rank = page.lerp(deep, 0.42)
	faint = page.lerp(Color("808080"), 0.42).lerp(c, 0.12)
