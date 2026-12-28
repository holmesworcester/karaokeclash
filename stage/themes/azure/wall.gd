extends SubViewport
## The arch of star tiles for each window. It stands still, so it is painted once. Only its light moves.

const Cut := preload("res://themes/azure/cut.gd")
const PIER := 0.042      ## From the side of a window to its opening, of the window's height.
const TILE := 0.074
var _paint := ColorRect.new()

func _init() -> void:
	transparent_bg = true
	disable_3d = true
	_paint.set_anchors_preset(Control.PRESET_FULL_RECT)
	_paint.material = Cut.look(ARCH)
	add_child(_paint)

func build(stage: Node, rects: Dictionary) -> void:
	var boxes := []
	var tints := PackedVector3Array()
	var gems := PackedVector3Array()
	var bows := []
	var feet := []
	for i in rects:
		var r: Rect2 = rects[i]
		boxes.append(Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
		tints.append(Cut.plain(stage.lanes[i].color))
		gems.append(Cut.plain(Cut.JEWELS[i].dome))
		bows.append(_bow(r.size.x / r.size.y / 2))
		feet.append(_foot(r.size.x / r.size.y / 2))
	while boxes.size() < 4:
		boxes.append(Vector4.ZERO)
		tints.append(Vector3.ZERO)
		gems.append(Vector3.ZERO)
		bows.append(Vector4.ONE)
		feet.append(0.0)
	for pair in [["rect", boxes], ["tint", tints], ["gem", gems], ["bow", bows], ["foot", feet], ["count", rects.size()], ["px", stage.size]]:
		_paint.material.set_shader_parameter(pair[0], pair[1])
	size = Vector2i(stage.size)
	render_target_update_mode = SubViewport.UPDATE_ONCE

## How high up the arch rests on its columns. A narrow window has its shoulders higher, for the words.
static func _foot(half: float) -> float:
	return 0.225 if half < 0.6 else 0.285

## Two arcs on each side that share a tangent: their radii, where they meet, and the end at the crown.
static func _bow(half: float) -> Vector4:
	var wide := half - PIER
	var rise := _foot(half) - 0.060
	var r := 0.4 * rise
	var side := wide - r
	var up := PI / 2 - atan(clampf(0.08 / wide, 0.05, 0.16))
	var big := (side * side + rise * rise - r * r) / (2 * (rise * sin(up) - r - side * cos(up)))
	return Vector4(r, atan2(big * sin(up) - rise, big * cos(up) + side), big, up)

const ARCH := "shader_type canvas_item;\nrender_mode blend_disabled;" + Cut.RAMP + """
uniform vec4 rect[4]; uniform vec3 tint[4]; uniform vec3 gem[4]; uniform vec4 bow[4]; uniform float foot[4]; uniform int count; uniform vec2 px;
const float PIER = .042, TILE = .074;
const vec3 MARBLE = vec3(.86, .80, .76);
float mask(float d, float e) { return clamp(.5 - d / e, 0., 1.); }
vec2 fold8(vec2 p, float turn) {
	float s = .7853982; float a = mod(atan(p.y, p.x) + turn + s * .5, s) - s * .5;
	return length(p) * vec2(cos(a), abs(sin(a)));
}
// One tile of zellige: an eight-pointed star in the arms of a larger one. `heart` is the small star.
vec3 zellige(vec2 p, float e, vec3 of, vec3 other, out float heart) {
	float big = dot(fold8(p, 0.) - vec2(.5, 0.), vec2(.3827, .9239));
	heart = dot(fold8(p, .3927) - vec2(.245, 0.), vec2(.7071));
	vec2 k = .5 - abs(p);
	float cross_ = (k.x + k.y) * .7071 - .115;
	vec3 c = mix(ramp(of, .05), ramp(of, .21), mask(big, e));
	c = mix(c, ramp(other, .44), mask(cross_, e));
	c = mix(c, ramp(of, .10), mask(heart, e));
	float seam = min(min(abs(big), abs(cross_)), abs(heart + .012));
	return mix(c, ramp(of, .62), mask(seam - .012, e));
}
// How far outside of the arch, and how far along it from its column.
vec2 bent(vec2 p, vec4 b, float wide, float spring) {
	vec2 q = vec2(p.x - wide + b.x, spring - p.y);
	float a = atan(q.y, q.x);
	if (a < b.y) return vec2(length(q) - b.x, b.x * a);
	q += (b.z - b.x) * vec2(cos(b.y), sin(b.y));
	return vec2(length(q) - b.z, b.x * b.y + b.z * (atan(q.y, q.x) - b.y));
}
vec4 over(vec4 under, vec3 c, float a) { return vec4(mix(under.rgb, c, under.a > 0. || a > 0. ? a / max(a + under.a * (1. - a), 1e-4) : 0.), a + under.a * (1. - a)); }
// A column that stands free of the wall. x from the edge of the opening, y down from where the arch rests.
vec4 column(float x, float y, float low, vec3 of, float e) {
	vec4 c = vec4(0.);
	float s = x - .0195, w = .0115;
	float round_ = 1. - .55 * pow(clamp(abs(s) / w, 0., 1.), 2.);
	c = over(c, mix(ramp(of, .50 * round_ + .04), ramp(MARBLE, .78 * round_ + .04), step(.38, fract(y * 11. + .32 * asin(clamp(s / w, -1., 1.))))), mask(abs(s) - w, e) * step(.08, y));
	if (y > .022 && y < .088) {
		float t = (y - .022) / .066, wide = mix(.0285, .0135, smoothstep(0., 1., t));
		float leaf = abs(fract(s / wide * 1.5 + .5) - .5) * 2.;
		c = over(c, ramp(of, mix(.62, .30, smoothstep(.2, 1., leaf + .35 * t))), mask(abs(s) - wide, e));
	}
	c = over(c, gilt(.72), mask(max(abs(s) - .0165, abs(y - .090) - .0045), e));
	c = over(c, gilt(.60), mask(max(abs(s) - .0145, abs(y - low * .55) - .0040), e));
	c = over(c, gilt(.72), mask(max(abs(s) - .0170, abs(y - low + .022) - .0040), e));
	c = over(c, ramp(MARBLE, .56), mask(max(abs(s) - .0215, abs(y - low + .009) - .0090), e));
	c = over(c, ramp(MARBLE, .40), mask(max(abs(s) - .0250, low - y), e));
	return c;
}
// Color, and how solid the wall is. Star tiles and stones say instead when their turn to light up
// comes: 2 to 3 and 4 to 5, which the picture keeps as 200 to 250 and 140 to 190.
vec4 wall(vec2 p, float a, vec4 b, float spring, vec3 of, vec3 other, float e) {
	p.x = abs(p.x);
	float wide = a - PIER; vec4 c = vec4(0.); float star = 1., block = 1.;
	float x = p.x - wide, y = p.y - spring;
	if (y > 0.) {
		c = column(x, y, .95 - spring, of, e);
		// The stone that carries the arch.
		c = over(c, ramp(of, .70), mask(max(-.012 - x, y - .018), e));
		c = over(c, gilt(.72), mask(max(-.012 - x, abs(y - .0195) - .0025), e));
	} else {
		vec2 at = bent(p, b, wide, spring); float all = b.x * b.y + b.z * (b.w - b.y);
		// Lobes, a whole number of them from the column to the middle of the crown.
		float many = floor(all / .060) + .5, u = (fract(at.y / all * many) - .5) * 2.;
		float edge = -.003 - .021 * (1. - sqrt(1. - .93 * u * u));
		float hole = edge - at.x;
		c = over(c, ramp(of, .60), mask(hole, e));
		c = over(c, gilt(.66), mask(hole + .0035, e) );
		c = over(c, ramp(of, .12), mask(hole + .0065, e));
		vec2 g = vec2((p.x - a) / TILE + .5, p.y / TILE), id = floor(g); float heart;
		vec3 tile = zellige(fract(g) - .5, e / TILE, of, other, heart);
		vec2 mid = bent(vec2(a + id.x * TILE, (id.y + .5) * TILE), b, wide, spring);
		c = over(c, tile, mask(.052 - at.x, e));
		if (heart < -.016 && at.x > .050) star = clamp(mid.y / all / .9 - .11, 0., .999);
		// The stones, and half of the one in the middle.
		float stones = floor(all / .062) + .5, turn = at.y / all * stones; bool dyed_ = mod(floor(turn), 2.) < .5;
		if (at.x > .003 && at.x < .049) { c = vec4(ramp(of, dyed_ ? .66 : .17), 1.); if (dyed_) block = floor(turn) / stones; }
		float joint = abs(fract(turn + .5) - .5) / stones * all;
		c = over(c, ramp(of, .05), mask(joint - .0009, e) * step(.004, at.x) * step(at.x, .048));
		c = over(c, gilt(.70), mask(abs(at.x - .0020) - .0024, e));
		c = over(c, gilt(.70), mask(abs(at.x - .0500) - .0024, e));
	}
	float rim = min(a - p.x, min(p.y, 1. - p.y));
	if (rim < .0050) { c = vec4(mix(ramp(of, .03), gilt(.62), mask(.0026 - rim, e)), 1.); star = block = 1.; }
	return vec4(c.rgb, star < 1. ? 2. + star : block < 1. ? 4. + block : c.a);
}
void fragment() {
	vec2 at = UV * px; vec4 sum = vec4(0.); float sign_ = 0.;
	for (int k = 0; k < count; k++) {
		vec4 r = rect[k];
		if (any(lessThan(at, r.xy)) || any(greaterThanEqual(at, r.xy + r.zw))) continue;
		for (int n = 0; n < 16; n++) {
			vec2 p = (at + vec2(float(n % 4), float(n / 4)) * .25 - .375 - r.xy - vec2(r.z * .5, 0.)) / r.w;
			vec4 w = wall(p, r.z / r.w * .5, bow[k], foot[k], tint[k], gem[k], .5 / r.w);
			if (w.a >= 2.) { sign_ = w.a < 4. ? 200. + 50. * (w.a - 2.) : 140. + 50. * (w.a - 4.); w.a = 1.; }
			sum += vec4(w.rgb * w.a, w.a);
		}
	}
	vec3 c = sum.a > 0. ? sum.rgb / sum.a : vec3(0.);
	float a = sum.a / 16.; a = a > .97 ? 1. : a * .53;
	COLOR = vec4(c, sign_ > 0. ? sign_ / 255. : a);
}"""

## Where on the right side the star with this turn is, in window heights from the middle of the top.
static func tile(turn: float, half: float) -> Vector2:
	var b := _bow(half)
	var along := (0.1 + 0.9 * turn) * (b.x * b.y + b.z * (b.w - b.y))
	var a := along / b.x if along < b.x * b.y else b.y + (along - b.x * b.y) / b.z
	var mid := Vector2(half - PIER - b.x, 0) - (Vector2.ZERO if a < b.y else (b.z - b.x) * Vector2(cos(b.y), sin(b.y)))
	var out := mid + (b.x if a < b.y else b.z) * Vector2(cos(a), sin(a)) + 0.075 * Vector2(cos(a), sin(a))
	return Vector2(minf(out.x, half - 0.03), maxf(_foot(half) - out.y, 0.03))
