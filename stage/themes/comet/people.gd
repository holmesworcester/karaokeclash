extends RefCounted
## Arms with two joints. They point at the comet, wave, lift a hat and embrace.

const Ages := preload("res://themes/comet/ages.gd")
const PIECE := Vector2(520, 260)     ## An arm's picture, its joint, and how far the elbow of a sleeve is from there.
const JOINT := Vector2(40, 130)
const ELBOW := 260.0
const HAND := 1.35                   ## From the elbow to the palm, in upper arms.
## Who has arms: [where the shoulder is on the card, to which side, the sleeve, its length on a card one high].
const ARMS := {
	"pointing": [[0.52, 0.125, 1, "sleeve", 0.162]], "waving": [[0.78, 0.13, 1, "sleeve2", 0.162]],
	"chris": [[0.16, 0.60, -1, "sleeve", 0.288]], "guido": [[0.80, 0.42, 1, "sleeve", 0.324]], "robin": [[0.86, 0.46, 1, "sleeve", 0.324]], "thomas": [[0.35, 0.42, -1, "sleeve", 0.348]],
	"lady": [[0.18, 0.21, -1, "sleeve", 0.204], [0.82, 0.21, 1, "sleeve", 0.204]], "maid": [[0.26, 0.18, -1, "sleeve3", 0.216], [0.72, 0.18, 1, "sleeve3", 0.216]], "lord": [[0.16, 0.17, -1, "sleeve2", 0.216], [0.86, 0.17, 1, "sleeve2", 0.216]],
	"tophat": [[0.20, 0.80, -1, "sleeve", 0.50]], "plume": [[0.88, 0.88, 1, "sleeve", 0.44]], "beard": [[0.88, 0.72, 1, "sleeve", 0.36]], "glass": [[0.90, 0.80, 1, "sleeve", 0.42]],
}
## What they hold: [picture, height on a card one high, where the middle of the brim is on the head].
const HATS := {"thomas": ["hat", 0.33, Vector2(0.45, 0.145)], "tophat": ["topper", 0.57, Vector2(0.38, 0.32)]}
const SLIM_SLEEVES := ["1066-", "1605-"]  ## There a forearm lies over the sleeve. Elsewhere it comes out from under it.
const LAMPS := {"chris": ["lantern", 0.24]}

## How much an arm points: only on the side where the comet is, and after a while only every third person.
static func _keen(side: float, mood: Dictionary, n: int) -> float:
	return mood.point * smoothstep(0.0, 0.25, mood.aim.x * side) * (1.0 if n % 3 == 0 else mood.fresh)

## The angles of an upper arm and a forearm, as they are on the right side: 0 is out, up is negative.
## Somebody `behind` a crowd reaches up between the heads.
static func bend(side: float, mood: Dictionary, n: int, lamp: bool, behind: bool) -> Vector2:
	var swing: float = sin(mood.beat * PI + (n * 0.7) * (1.0 - mood.same))
	var out := Vector2(1.42, 1.66)
	if lamp:
		out = Vector2(-0.45, -1.15 + 0.08 * swing)
	else:
		var aim: float = Vector2(mood.aim.x * side, mood.aim.y).angle()
		out = out.lerp(Vector2(-1.25, clampf(aim, -1.4, -0.85)) if behind else Vector2(aim - 0.45, aim - 0.08), _keen(side, mood, n))
	if behind:
		return out.lerp(Vector2(-1.28 + 0.07 * swing, -1.50 + 0.30 * swing), maxf(mood.wave, maxf(mood.up, mood.hug)))
	out = out.lerp(Vector2(-0.95 + 0.14 * swing, -1.50 + 0.42 * swing), maxf(mood.wave, mood.up))
	return out.lerp(Vector2(-0.20, 0.45 + 0.06 * swing), mood.hug if not lamp else 0.0)

## Where a point of a person's card is. `who` holds: card, foot, turn, size, flip, mood, n, behind, color.
static func _on(who: Dictionary, x: float, y: float) -> Vector2:
	return who.foot + Vector2((x - 0.5) * who.size.x * who.flip, (y - 1.0) * who.size.y).rotated(who.turn)

## An arm as it is now: its joints and its two angles.
static func _reach(who: Dictionary, arm: Array) -> Dictionary:
	var side: float = arm[2] * who.flip
	var both := bend(side, who.mood, who.n, LAMPS.has(who.card.substr(5)), who.behind)
	var long: float = arm[4] * who.size.y
	var shoulder := _on(who, arm[0], arm[1])
	var elbow := shoulder + Vector2(cos(both.x) * side, sin(both.x)) * long
	return {side = side, both = both, long = long, shoulder = shoulder, elbow = elbow, hand = elbow + Vector2(cos(both.y) * side, sin(both.y)) * long * HAND}

static func paint_arms(canvas: CanvasItem, who: Dictionary) -> void:
	var year: String = who.card.left(5)
	var its: String = who.card.substr(5)
	var mood: Dictionary = who.mood
	for arm in ARMS.get(its, []):
		var at := _reach(who, arm)
		var k: float = at.long / ELBOW
		var points: bool = _keen(at.side, mood, who.n) > maxf(0.4, maxf(mood.wave, maxf(mood.up, mood.hug))) and not HATS.has(its) and not LAMPS.has(its)
		var parts := [[arm[3], at.shoulder, at.both.x], ["point" if points else "open", at.elbow, at.both.y]]
		if not year in SLIM_SLEEVES:
			parts.reverse()
		for part in parts:
			canvas.draw_set_transform(part[1], part[2] * at.side, Vector2(k * at.side, k))
			canvas.draw_texture_rect(Ages.picture(year + part[0]), Rect2(-JOINT, PIECE), false, who.color)
	canvas.draw_set_transform(Vector2.ZERO)

## A lantern in a hand, and a hat on a head or in a hand.
static func paint_things(canvas: CanvasItem, who: Dictionary) -> void:
	var year: String = who.card.left(5)
	var its: String = who.card.substr(5)
	var mood: Dictionary = who.mood
	if LAMPS.has(its):
		var hand: Vector2 = _reach(who, ARMS[its][0]).hand
		var r: float = who.size.y * 0.45
		canvas.draw_set_transform(hand + Vector2(0, r * 0.3))
		canvas.draw_texture_rect(Ages.picture("glow"), Rect2(-r, -r, 2 * r, 2 * r), false, Color(who.color.r, 1.3, 0.3, 0.6))
		_held(canvas, year + LAMPS[its][0], hand, 0.10 * sin(mood.beat * PI / 2), LAMPS[its][1] * who.size.y, 0.0, Color(who.color.r, 1.0, 0.45))
	if HATS.has(its):
		var hat: Array = HATS[its]
		var at := _reach(who, ARMS[its][0])
		var lifted := maxf(mood.wave, mood.up)
		lifted = maxf(lifted, mood.hug) if who.behind else lifted * (1.0 - mood.hug)
		var off := smoothstep(0.45, 0.85, lifted)
		_held(canvas, year + hat[0], _on(who, hat[2].x, hat[2].y).lerp(at.hand, off), who.turn + off * 0.5 * (at.both.y + PI / 2) * at.side, hat[1] * who.size.y, lerpf(1.0, 0.82, off), who.color)
	canvas.draw_set_transform(Vector2.ZERO)

## Something at a hand: it hangs from there, or (`up` is 1) stands on it.
static func _held(canvas: CanvasItem, name_: String, at_: Vector2, turn: float, tall: float, up: float, color: Color) -> void:
	var its := Ages.picture(name_).get_size()
	var size := Vector2(tall * its.x / its.y, tall)
	canvas.draw_set_transform(at_, turn)
	canvas.draw_texture_rect(Ages.picture(name_), Rect2(-size.x / 2, -size.y * up, size.x, size.y), false, color)
