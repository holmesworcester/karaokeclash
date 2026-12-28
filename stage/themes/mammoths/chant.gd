extends Object
## The crowd's words in this theme, see core/crowd.gd. The letters themselves are drawn by letters.gd: in this font they are
## only room. What has no drawing is painted here, in ink.

const FACE := "MammothShout"
const MOVE := "rise"          ## Every letter grows from its own foot: no row crosses another.
const TRACK := 0.02
const SIZE := 1.05
const PAINT := """
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	return over(vec4(.125, .085, .075, cover(d)), vec4(.984, .972, .940, cover(d + .035)));
}
"""
