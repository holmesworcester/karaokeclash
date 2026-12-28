extends Object
## The crowd's words in this theme, see core/crowd.gd: ASCII art in the terminal's own cells, with nothing behind it, so that
## the lyrics can be read through it. A word is made of # while it is shouted, and of lighter signs once it has been.

const FACE := "JetBrainsMonoNLBold"
const MOVE := "type"
const ROOM := 0.4
const TRACK := 0.03
const PAINT := """
float bar(vec2 g, vec2 r) { vec2 a = abs(g) - r; return max(a.x, a.y); }
// The signs, in widths of a cell from its middle.
float hash(vec2 g) { return min(bar(vec2(abs(g.x) - .17, g.y), vec2(.07, .62)), bar(vec2(g.x, abs(g.y) - .22), vec2(.43, .07))); }
float colon(vec2 g) { return length(vec2(g.x, abs(g.y - .03) - .33)) - .13; }
// Whether a cell belongs to a letter. The capitals, from .37 em above the middle of their row to .36 below, are stretched to whole cells.
bool ours(vec2 c, vec2 cell) {
	float row = floor((c.y - mid.y) / em / pitch + rows * .5);
	float top = mid.y + ((row + .5 - rows * .5) * pitch - .37) * em;
	float many = round(.73 * em / cell.y);
	float n = floor((c.y - round(top / cell.y) * cell.y) / cell.y);
	return at(vec2(c.x, top + (n + .5) / many * .73 * em)) > 0.;
}
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float tall = whole.y / 49.;   // The cells of the terminal, as in theme.gd.
	if (tall >= 16.) tall = floor(tall * .5) * 2.;
	vec2 cell = vec2(tall * .5, tall);
	vec2 c = (floor(p / cell) + .5) * cell;
	if (!ours(c, cell)) return vec4(0.);
	vec2 x = vec2(cell.x, 0.), y = vec2(0., cell.y);
	bool inside = ours(c + x, cell) && ours(c - x, cell) && ours(c + y, cell) && ours(c - y, cell);
	vec2 g = (p - c) / cell.x;
	float sign_ = inside && hot < .5 ? colon(g) : hash(g);
	return vec4(1., .53, .84, smoothstep(.6, -.6, sign_ * cell.x));   // Color 212, which no mic has and no lyric.
}
"""
