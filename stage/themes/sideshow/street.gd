extends Node3D
## One square as it stands: every building where the map has it, at its own size, with its own roof and
## color where somebody wrote them down, and the real roads, crossings, trees and lamps. A famous building is
## there if the map has its shape. Besides, one tower or building that says which country this is may stand
## far off, small, on the skyline ("backdrop").

const Kit := preload("res://themes/sideshow/kit.gd")
const Lot := preload("res://themes/sideshow/lot.gd")
const Solids := preload("res://themes/sideshow/solids.gd")
const CLEAR := 23.0          ## The pit: nothing from the map is built or paved over inside it.
const WINDOWS := ["sash", "tall", "gothic", "glass"]
const SCREEN := 4.0          ## The facade style of a video hoarding.
const FAR_OFF := 560.0       ## Where a backdrop stands: behind everything the map has.
const HOUSES := 40           ## Fewer buildings than this and the map is not to be relied on.
const STONE := ["#9c8a76", "#b0a086", "#a89078"]

const FACADE := """shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
uniform float t;
uniform float beat;
uniform float heat;
%s
varying vec3 at;
varying vec3 out_n;
varying flat vec3 dye;
varying flat float style;
varying flat float roll;
varying flat float top;
float h1(vec2 a) { a = fract(a * vec2(123.34, 456.21)); a += dot(a, a + 45.32); return fract(a.x * a.y); }
void vertex() {
	at = (MODEL_MATRIX * vec4(VERTEX, 1.)).xyz;
	out_n = NORMAL;
	style = floor(UV2.x); roll = fract(UV2.x); top = UV2.y; dye = COLOR.rgb;
}
// 1 inside [-h, h], with an edge no sharper than a pixel.
float in_(float x, float h, float w) { return smoothstep(h + w, h - w, abs(x)); }
void fragment() {
	int kind = int(style);
	vec3 view = CAMERA_POSITION_WORLD - at;
	float far = length(view); view /= far;
	vec3 n = normalize(out_n);
	// Floodlight and street lamps from below, the last of the sky from above.
	float facing = .55 + .45 * max(0., dot(n, normalize(vec3(.40, .15, .90))));
	vec3 warm = vec3(1., .62, .32) * (.62 * exp(-max(at.y, 0.) * .045) + .16) * facing;
	vec3 cool = vec3(.10, .14, .28) * (.55 + .45 * n.y);
	vec3 lit = mix(warm + cool, day > .5 ? sunlight(at, n) : vec3(0.), day);
	vec3 c = dye * lit;
	if (kind == 4) {
		// A video screen: an advert that changes every other beat or so. A big shape on a wash of color, a line
		// of lettering under it, and the dots it is all made of. A sign taller than wide is a stack of letters.
		float step_ = floor(beat * .25 + roll * 7.);
		float dice = h1(vec2(step_, floor(roll * 97.)));
		vec3 a_ = .5 + .5 * cos(6.2832 * (dice + vec3(0., .33, .67)));
		vec3 b_ = .5 + .5 * cos(6.2832 * (dice + .22 + vec3(0., .33, .67)));
		vec2 q = UV;
		vec3 pic;
		if (fract(roll * 13.) < .5 && fwidth(q.x) > fwidth(q.y) * 2.5) {
			vec2 cell = vec2(floor(q.x * 3.), floor(q.y * 9.));
			vec2 g = vec2(fract(q.x * 3.), fract(q.y * 9.));
			float ink = step(.45, h1(floor(g * 4.) + cell * 7. + floor(roll * 41.))) * step(abs(g.x - .5), .38) * step(abs(g.y - .5), .36) * step(abs(q.x - .5), .17);
			pic = mix(a_ * .75, vec3(.97), ink);
		} else {
			pic = mix(a_, b_ * .35, smoothstep(.0, 1., q.y * .7 + q.x * .3));
			vec2 mid = vec2(.28 + .45 * h1(vec2(step_, 2.)), .58);
			float d = length((q - mid) * vec2(1.5, 1.));
			pic = mix(pic, mix(vec3(1., .86, .72), b_, step(.5, h1(vec2(step_, 4.)))), smoothstep(.27, .25, d));
			pic *= 1. - .5 * smoothstep(.02, .0, abs(d - .32));
			float line = step(abs(q.y - .18), .085) * step(.08, q.x) * step(q.x, .92);
			float letter = step(.18, fract(q.x * 11.)) * step(.35, h1(floor(vec2(q.x * 33., q.y * 18.)) + step_));
			pic = mix(pic, vec3(.98), line * letter);
		}
		pic *= .86 + .14 * step(.25, fract(q.y * 70.));
		float edge = step(.015, q.x) * step(q.x, .985) * step(.015, q.y) * step(q.y, .985);
		c = pic * edge * (.85 + .3 * heat);
	} else if (abs(n.y) < .3 && UV.x >= 0.) {
		float floor_h = kind == 1 ? 4.0 : kind == 2 ? 5.2 : kind == 3 ? 3.5 : 3.1;
		vec2 q = vec2(UV.x, (at.y - 4.2) / floor_h);
		vec2 f = vec2(fract(q.x) - .5, fract(q.y) - .5);
		vec2 w = fwidth(q) * .6;
		vec2 cell = floor(q);
		float dice = h1(cell + floor(roll * 331.));
		float away = clamp(max(w.x, w.y) * 2.2 - .25, 0., 1.);
		float pane = 0., frame = 0., sill = 0.;
		if (kind == 0) {         // Sash windows with a stone surround and a sill.
			pane = in_(f.x, .23, w.x) * in_(f.y - .02, .29, w.y);
			frame = in_(f.x, .30, w.x) * in_(f.y - .02, .36, w.y) - pane;
			sill = in_(f.x, .33, w.x) * in_(f.y + .36, .03, w.y);
		} else if (kind == 1) {  // Tall French windows behind iron rails.
			pane = in_(f.x, .19, w.x) * in_(f.y, .37, w.y);
			frame = in_(f.x, .25, w.x) * in_(f.y, .42, w.y) - pane;
			sill = in_(f.y + .28, .02, w.y) * in_(f.x, .34, w.x) + pane * step(f.y, -.28) * step(.62, fract(UV.x * 14.));
		} else if (kind == 2) {  // Pointed windows between ribs of stone.
			float arch = .36 - max(0., f.y - .12) * 0. - pow(abs(f.x) / .2, 1.6) * .16;
			pane = in_(f.x, .20, w.x) * smoothstep(arch + w.y, arch - w.y, f.y) * step(-.38, f.y);
			frame = in_(f.x, .27, w.x) * in_(f.y, .43, w.y) - pane;
			sill = in_(abs(f.x) - .43, .06, w.x) + pane * in_(f.x, .015, w.x);
		} else {                 // A wall of glass.
			pane = in_(f.x, .46, w.x) * in_(f.y, .40, w.y);
		}
		float upper = step(4.2, at.y) * step(at.y, top - .7);
		float on = step(kind == 2 ? .80 : kind == 3 ? .52 : .68, dice) * (1. - day);
		vec3 lamp = mix(vec3(1., .68, .34), vec3(.78, .88, 1.), step(kind == 3 ? .5 : .84, fract(dice * 37.)));
		vec3 glass = vec3(.012, .018, .038) + vec3(.05, .07, .13) * (.5 + .5 * f.y) * (kind == 3 ? 1.6 : 1.);
		vec3 room = lamp * (.30 + .55 * fract(dice * 91.)) * (.75 + .25 * step(.0, f.y + .2 * fract(dice * 7.)));
		vec3 pane_c = mix(glass, room, on);
		// Curtains and glazing bars, while there are pixels enough to see them.
		// By day the glass has the sky in it, brighter higher up.
		// The sun is in the panes that face it, each hung a little differently.
		vec3 back = reflect(normalize(at - CAMERA_POSITION_WORLD), normalize(n + .05 * (vec3(dice, fract(dice * 7.), fract(dice * 13.)) - .5)));
		float glint = 1.5 * pow(max(0., dot(back, SUN)), 60.) + .22 * pow(max(0., dot(back, SUN)), 5.);
		pane_c = mix(pane_c, mix(vec3(.022, .030, .042), vec3(.20, .27, .36), clamp(.5 * f.y + .25 + .28 * fract(dice * 3.), 0., 1.) * (kind == 3 ? 1. : .55)) + vec3(1.9, 1.2, .55) * glint * (lit.r > .8 ? 1. : .0), day);
		pane_c *= 1. - .6 * (1. - away) * max(in_(f.x, .012, w.x), in_(f.y - .05, .012, w.y));
		vec3 trim = dye * lit * 1.35;
		vec3 wall = mix(c, c * .72, (kind == 2 ? in_(abs(f.x) - .36, .025, w.x) : 0.));
		wall = mix(wall, trim, clamp(frame, 0., 1.) * (kind == 2 ? .7 : 1.));
		wall = mix(wall, trim * 1.15, clamp(sill, 0., 1.) * (kind == 2 ? 1. : .9));
		vec3 near_c = mix(wall, pane_c, pane);
		vec3 mean = mix(c * 1.03, mix(mix(glass, room * .9, .34), vec3(.085, .11, .15), day), kind == 3 ? .7 : .34);
		c = mix(c, mix(near_c, mean, away), upper);
		// A band between storeys and a cornice that throws a shadow.
		c *= 1. - .25 * in_(at.y - 4.35, .12, fwidth(at.y));
		c = mix(c, trim * 1.2, in_(at.y - (top - .35), .18, fwidth(at.y)) * step(6., top));
		c *= 1. - .45 * in_(at.y - (top - .72), .16, fwidth(at.y)) * step(6., top);
		if (at.y < 4.2 && top > 3.) {
			// Ground floor: shop windows, lit, under awnings and signs.
			float shop = floor(UV.x / 2.);
			vec2 g = vec2(fract(UV.x / 2.), at.y);
			float open = step(kind == 2 ? 2. : .30, h1(vec2(shop, floor(roll * 97.))));
			float front = in_(g.x - .5, .43, fwidth(UV.x)) * step(.35, g.y) * step(g.y, 3.0);
			vec3 inside = mix(vec3(1., .76, .46), vec3(.80, .94, 1.), h1(vec2(shop, 3.))) * (.50 + .45 * step(.35, fract(UV.x * 3.)) * step(1.1, g.y));
			inside *= 1. - .5 * step(g.y, 1.1) * step(.5, fract(UV.x * 5.));
			inside *= mix(1., .22, day);
			c = mix(c, mix(dye * lit * .35, inside * .75, open), front);
			vec3 cloth = .5 + .5 * cos(6.2832 * (h1(vec2(shop, 9.)) + vec3(0., .33, .67)));
			cloth = mix(cloth, mix(vec3(dot(cloth, vec3(.33))), cloth, .55) * lit * .8, day);
			c = mix(c, cloth * (.35 + .9 * open * step(.55, h1(vec2(shop, 5.)))), in_(g.y - 3.45, .28, fwidth(at.y)) * in_(g.x - .5, .46, fwidth(UV.x)) * open);
		}
	} else if (n.y > .05) {
		// Roofs see only the sky and a little spill from the street.
		c = dye * mix(vec3(.16, .17, .28) * (.5 + .5 * n.y) + vec3(.55, .34, .18) * max(0., dot(n, normalize(vec3(.40, .15, .90)))) + .08, day > .5 ? sunlight(at, n) : vec3(0.), day);
		c *= 1. - .12 * step(.86, fract(at.y * 2.2)) * step(n.y, .95);
	}
	ALBEDO = haze(c, far * .42, -view);
}
"""

var hero := Vector3(0, 30, -150)   ## Where the cameras look.
var _points := PackedVector3Array()
var _normals := PackedVector3Array()
var _colors := PackedColorArray()
var _uvs := PackedVector2Array()
var _stuff := PackedVector2Array()
var _roofs := PackedFloat32Array()   ## The highest roof in each degree round the square.

static func look_material() -> ShaderMaterial:
	var it := ShaderMaterial.new()
	it.shader = Shader.new()
	it.shader.code = FACADE % Lot.HAZE
	return it

func _init(spec: Dictionary, map: Dictionary, look: Material, facades: Material, font: Callable) -> void:
	var style: Dictionary = spec.get("street", {})
	_roofs.resize(360)
	var kit := Kit.new()
	kit.dice.seed = str(spec.name).hash()
	var dice: RandomNumberGenerator = kit.dice
	_buildings(map, style, dice)
	_fill(map, style, dice)
	_ground(kit, map)
	var trees: Array = map.get("trees", [])
	for k in range(0, trees.size() - 1, 2):
		var at_ := Vector2(trees[k], trees[k + 1])
		if at_.length() > CLEAR:
			kit.build([{k = "tree", h = dice.randf_range(7, 11), c = "#4f6b2c", at = [at_.x, 0, at_.y]}], Transform3D.IDENTITY)
	var lamps: Array = map.get("lamps", [])
	for k in range(0, lamps.size() - 1, 2):
		var foot := Vector3(lamps[k], 0, lamps[k + 1])
		if Vector2(foot.x, foot.z).length() > CLEAR and not style.has("boulevard"):
			Lot._street_lamp(kit.solids, foot, -foot.normalized())
	if style.has("boulevard"):
		_boulevard(kit, style.boulevard)
	for lamp in [] if style.has("boulevard") else Lot.LAMPS:
		Lot._street_lamp(kit.solids, lamp, Vector3(-signf(lamp.x), 0, -signf(lamp.z)).normalized())
	var far := Vector3(0, 30, -150)
	for item in style.get("backdrop", []):
		far = _backdrop(kit, spec, item)
	var view: Array = style.get("hero", [far.x, far.y, far.z])
	hero = Vector3(view[0], view[1], view[2])
	_show(kit.solids.mesh(), look)
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = _points
	arrays[Mesh.ARRAY_NORMAL] = _normals
	arrays[Mesh.ARRAY_COLOR] = _colors
	arrays[Mesh.ARRAY_TEX_UV] = _uvs
	arrays[Mesh.ARRAY_TEX_UV2] = _stuff
	if _points.size():
		var walls := ArrayMesh.new()
		walls.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
		_show(walls, facades)
	for word in kit.words:
		var sign_: MeshInstance3D = Lot.neon(word[0], font.call(word[1]), word[2], word[3], word[4])
		sign_.transform = word[5]
		add_child(sign_)

func _show(mesh: Mesh, look: Material) -> void:
	var it := MeshInstance3D.new()
	it.mesh = mesh
	it.material_override = look
	it.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(it)

# The skyline

## How high the roofs already stand in a direction, as height over distance. `bearing` is from straight ahead.
func _skyline(bearing: float, half: float) -> float:
	var high := 0.0
	var spread := int(rad_to_deg(half))
	for k in range(-spread, spread + 1):
		high = maxf(high, _roofs[posmod(roundi(rad_to_deg(bearing)) + k, 360)])
	return high

## Notes the top of a wall in every direction it covers, seen from the middle.
func _overlook(a: Vector2, b: Vector2, top: float) -> void:
	var steps := 1 + int(a.distance_to(b) / 2.0)
	for k in steps + 1:
		var p := a.lerp(b, float(k) / steps)
		var bin := posmod(roundi(rad_to_deg(p.angle() + PI / 2)), 360)
		_roofs[bin] = maxf(_roofs[bin], (top - 1.5) / maxf(p.length(), CLEAR))

## One of the city's made landmarks, far off: in the direction near straight ahead where the roofs leave the
## most sky, and only as tall as it needs to be to stand just over them. Returns the middle of what shows.
func _backdrop(kit: Kit, spec: Dictionary, item) -> Vector3:
	var mark: Dictionary = item if item is Dictionary else {}
	for known in spec.get("landmarks", []):
		if item is String and known.name == item:
			mark = known
	if mark.is_empty():
		return Vector3(0, 30, -150)
	# Half of how wide it will look.
	var half: float = clampf(atan(mark.width / mark.height * 0.16), 0.05, 0.45)
	var bearing := 0.0
	var best := INF
	for k in range(-10, 11):
		var b := deg_to_rad(4.0 * k)
		var cost := _skyline(b, half) + 0.003 * absf(k)
		if cost < best:
			best = cost
			bearing = b
	# Its top is this far up the sky: a little over the roofs, never so high that it stops being far away.
	var rise := clampf(_skyline(bearing, half) + 0.09 + clampf((mark.width / mark.height - 2.0) * 0.08, 0.0, 0.08), 0.15, 0.55)
	var size: float = FAR_OFF * rise / mark.height
	var at_ := Vector2(sin(bearing), -cos(bearing)) * FAR_OFF
	var was := Vector2(mark.at[0], mark.at[1])
	var turn := atan2(-at_.x, -at_.y) - atan2(-was.x, -was.y) + deg_to_rad(mark.get("turn", 0.0))
	# Only the thing itself: not the signs and stalls that stood round it when it was near.
	var own: Array = mark.parts.filter(func(part):
		var foot: Array = part.get("at", part.get("from", [0, 0, 0]))
		return not part.k in ["text", "screen", "palm", "tree"] and Vector2(foot[0], foot[2]).length() <= mark.width * 0.7)
	kit.build(own, Transform3D(Basis(Vector3.UP, turn).scaled(Vector3.ONE * size), Vector3(at_.x, 0, at_.y)))
	return Vector3(at_.x, FAR_OFF * rise * 0.7, at_.y)

# Market Street

## A wide street with streetcars through the pit: two tracks under their wires, old cars that cannot get past the
## sideshow, and lamp posts with three globes down both sides. `through` is a point in the middle of it.
func _boulevard(kit: Kit, road: Dictionary) -> void:
	var s: RefCounted = kit.solids
	var way := Vector3(sin(deg_to_rad(road.bearing)), 0, -cos(deg_to_rad(road.bearing)))
	var side := Vector3(-way.z, 0, way.x)
	var mid := Vector3(road.through[0], 0, road.through[1])
	var spot := func(along: float, off: float, high := 0.0) -> Vector3:
		return mid + way * along + side * off + Vector3(0, high, 0)
	for end in [-1.0, 1.0]:
		for off in [-2.45, -1.0, 1.0, 2.45]:       # Rails,
			s.made_of = Kit.STEEL
			s.paint = Color(0.20, 0.19, 0.18)
			s.block(spot.call(end * 181.0, off, 0.13), Vector3(0.045, 0.03, 158.0), 20, Basis(side, Vector3.UP, way), 1)
		for off in [-1.72, 1.72]:                  # and wires.
			s.paint = Color(0.05, 0.05, 0.05)
			s.pipe(PackedVector3Array([spot.call(end * 20.0, off, 6.1), spot.call(end * 330.0, off, 6.1)]), 0.022, 3)
		for n in 11:
			var along: float = end * (27.0 + 28.0 * n)
			for off in [-float(road.wide), float(road.wide)]:
				_golden_lamp(s, spot.call(along, off), side)
			s.made_of = Kit.STEEL
			s.paint = Color(0.05, 0.05, 0.05)
			s.pipe(PackedVector3Array([spot.call(along, -road.wide, 6.6), spot.call(along, 0, 6.15), spot.call(along, road.wide, 6.6)]), 0.018, 3)
	for car in road.get("cars", []):
		_streetcar(kit, Transform3D(Basis(side * signf(car[0]), Vector3.UP, way * signf(car[0])), spot.call(car[0], car[1])), Color.html(car[2]).srgb_to_linear(), Color.html(car[3]).srgb_to_linear())

func _golden_lamp(s: RefCounted, foot: Vector3, side: Vector3) -> void:
	s.made_of = Kit.STEEL
	s.paint = Color(0.085, 0.095, 0.085)
	s.pipe(PackedVector3Array([foot, foot + Vector3(0, 0.9, 0), foot + Vector3(0, 1.1, 0), foot + Vector3(0, 7.4, 0)]), [0.30, 0.26, 0.15, 0.10], 8)
	s.pipe(PackedVector3Array([foot + side * 0.85 + Vector3(0, 7.2, 0), foot + Vector3(0, 6.9, 0), foot - side * 0.85 + Vector3(0, 7.2, 0)]), 0.055, 5)
	for at_ in [Vector3(0, 7.95, 0), side * 0.85 + Vector3(0, 7.6, 0), -side * 0.85 + Vector3(0, 7.6, 0)]:
		s.paint = Color(0.95, 0.72, 0.36)
		s.block(foot + at_, Vector3(0.24, 0.38, 0.24), 2.2, Basis.IDENTITY, 5)
		s.paint = Color(0.45, 0.28, 0.06)
		s.block(foot + at_ + Vector3(0, 0.44, 0), Vector3(0.09, 0.13, 0.09), 2, Basis.IDENTITY, 3)

## A streamlined car of 1948. It faces -z.
func _streetcar(kit: Kit, where: Transform3D, low: Color, high: Color) -> void:
	var s := Solids.new()
	s.made_of = Kit.STEEL
	s.paint = Color(0.02, 0.02, 0.022)
	s.block(Vector3(0, 0.45, 0), Vector3(1.12, 0.32, 6.2), 8, Basis.IDENTITY, 4)
	s.paint = low
	s.block(Vector3(0, 1.22, 0), Vector3(1.31, 0.72, 7.05), 7, Basis.IDENTITY, 12)
	s.paint = high
	s.block(Vector3(0, 2.28, 0), Vector3(1.28, 0.80, 6.95), 6, Basis.IDENTITY, 12)
	s.block(Vector3(0, 3.06, 0), Vector3(0.98, 0.20, 6.2), 4, Basis.IDENTITY, 6)
	s.paint = Color(0.60, 0.06, 0.03)
	s.block(Vector3(0, 1.76, 0), Vector3(1.325, 0.05, 7.07), 7, Basis.IDENTITY, 12)
	for k in 11:                # Windows down the sides, and two big panes in front and behind.
		for side in [-1.0, 1.0]:
			s.paint = Color(0.035, 0.050, 0.065)
			s.block(Vector3(1.275 * side, 2.32, -5.3 + 1.06 * k), Vector3(0.03, 0.36, 0.44), 6, Basis.IDENTITY, 2)
	for end in [-1.0, 1.0]:
		for side in [-1.0, 1.0]:
			s.paint = Color(0.035, 0.050, 0.065)
			s.block(Vector3(0.55 * side, 2.34, 6.90 * end), Vector3(0.47, 0.40, 0.06), 5, Basis(Vector3.UP, 0.10 * side * end), 3)
			s.paint = Color(0.30, 0.02, 0.01)
			s.block(Vector3(0.9 * side, 1.15, 7.0 * end), Vector3(0.10, 0.10, 0.06), 2, Basis.IDENTITY, 3)
	s.paint = Color(0.55, 0.55, 0.52)
	s.block(Vector3(0, 1.35, -7.04), Vector3(0.27, 0.27, 0.10), 2, Basis.IDENTITY, 5)
	s.block(Vector3(0, 0.62, -7.0), Vector3(1.15, 0.12, 0.16), 5, Basis.IDENTITY, 4)
	s.made_of = Kit.LAMP
	s.paint = Color(1.0, 0.94, 0.80)
	s.also = 4.0
	s.block(Vector3(0, 1.35, -7.10), Vector3(0.19, 0.19, 0.08), 2, Basis.IDENTITY, 5)
	s.made_of = Kit.STEEL
	s.paint = Color(0.05, 0.05, 0.05)
	s.pipe(PackedVector3Array([Vector3(0, 3.2, 1.5), Vector3(0, 6.1, 5.6)]), 0.03, 4)
	kit.solids.add(s, where)
	kit.words.append(["F  MEOWKET ST", "BarlowCondensed", 0.24, Color(1.0, 0.62, 0.10), 2.0, where * Transform3D(Basis(Vector3.UP, PI), Vector3(0, 2.90, -6.93))])

# Buildings

## Where the map has hardly any buildings, plain low houses keep the square from being a desert.
func _fill(map: Dictionary, style: Dictionary, dice: RandomNumberGenerator) -> void:
	if map.get("buildings", []).size() >= HOUSES:
		return
	var more := []
	for ring in [[55.0, 14], [82.0, 20], [112.0, 26], [150.0, 30]]:
		for k in int(ring[1]):
			var a: float = TAU * (k + dice.randf_range(-0.2, 0.2)) / float(ring[1])
			var mid: Vector2 = Vector2.from_angle(a) * (ring[0] + dice.randf_range(-6, 6))
			var turn := Transform2D(a, mid)
			var w := dice.randf_range(4, 7)
			var d := dice.randf_range(4, 7)
			var flat := []
			for p in [Vector2(-w, -d), Vector2(w, -d), Vector2(w, d), Vector2(-w, d)]:
				var q: Vector2 = turn * p
				flat.append_array([q.x, q.y])
			more.append([0.0, dice.randf_range(5, 13), STONE[dice.randi() % STONE.size()], "", "", 0.0, flat])
	_buildings({buildings = more}, style, dice)

## A triangle seen from the side `out` is on.
func _tri(at_: Array, uv: Array, out: Vector3, color: Color, style: float, top: float) -> void:
	var turn := [0, 1, 2]
	if (at_[1] - at_[0]).cross(at_[2] - at_[0]).dot(out) > 0:
		turn = [0, 2, 1]
	for k in turn:
		_points.append(at_[k])
		_normals.append(out)
		_colors.append(color)
		_uvs.append(uv[k])
		_stuff.append(Vector2(style, top))

func _quad(a: Vector3, b: Vector3, c: Vector3, d: Vector3, out: Vector3, color: Color, style: float, top: float, u0 := -1.0, u1 := -1.0, v0 := 0.0, v1 := 0.0) -> void:
	_tri([a, b, c], [Vector2(u0, v0), Vector2(u1, v0), Vector2(u1, v1)], out, color, style, top)
	_tri([a, c, d], [Vector2(u0, v0), Vector2(u1, v1), Vector2(u0, v1)], out, color, style, top)

static func _area(plan: PackedVector2Array) -> float:
	var sum := 0.0
	for k in plan.size():
		sum += plan[k].cross(plan[(k + 1) % plan.size()])
	return sum / 2

## Which way is out of the wall from `a` to `b`, in a plan that runs with a positive area.
static func _outward(a: Vector2, b: Vector2) -> Vector3:
	var way := (b - a).normalized()
	return Vector3(way.y, 0, -way.x)

## Rows of [low, high, wall color, roof color, roof shape, roof height, ground plan].
func _buildings(map: Dictionary, style: Dictionary, dice: RandomNumberGenerator) -> void:
	var walls: Array = style.get("walls", ["#cbb89a"])
	var roofs: Array = style.get("roofs", ["#4a4a52"])
	var usual: float = WINDOWS.find(style.get("window", "sash"))
	var reach: float = style.get("screens", 0.0)
	for row in map.get("buildings", []):
		var plan := PackedVector2Array()
		for k in range(0, row[6].size() - 1, 2):
			plan.append(Vector2(row[6][k], row[6][k + 1]))
		if plan.size() < 3 or Geometry2D.triangulate_polygon(plan).is_empty():
			continue
		if _area(plan) < 0:
			plan.reverse()
		var mid := Vector2.ZERO
		var near := INF
		for p in plan:
			mid += p / plan.size()
			near = minf(near, p.length())
		if near < CLEAR or Geometry2D.is_point_in_polygon(Vector2.ZERO, plan):
			continue
		var low: float = row[0]
		var high: float = row[1]
		var wall := Color.html(row[2] if row[2] else walls[dice.randi() % walls.size()])
		var roof := Color.html(row[3] if row[3] else roofs[dice.randi() % roofs.size()])
		var shape: String = row[4] if row[4] else style.get("roof", "flat")
		var area := _area(plan)
		var rise: float = row[5]
		if shape != "flat":
			if rise <= 0:
				# A pinnacle's roof is most of it; a house's is its top floor.
				rise = sqrt(area) * (0.9 if shape in ["dome", "onion", "pyramidal"] else 0.35)
				rise = minf(rise, (high - low) * (1.0 if area < 40 else 0.4))
		else:
			rise = 0.0
		var eave: float = maxf(low, high - rise)
		var roll := dice.randf_range(0.0, 0.98)
		var kind := usual
		if row[4] == "" and high > 45 and area > 250 and style.get("towers", "glass") == "glass":
			kind = 3.0
		for k in plan.size():
			_overlook(plan[k], plan[(k + 1) % plan.size()], high)
		var perimeter := 0.0
		for k in plan.size():
			var a := plan[k]
			var b := plan[(k + 1) % plan.size()]
			var long := a.distance_to(b)
			perimeter += long
			if eave - low < 0.05:
				continue
			var out := _outward(a, b)
			# Whole windows only; a short or low piece of wall has none.
			var bays := float(maxi(1, roundi(long / style.get("bay", 2.8))))
			var plain_wall := long < 1.8 or eave - low < 2.5 or area < 14
			var u0 := -1.0 if plain_wall else 0.0
			var u1 := -1.0 if plain_wall else bays
			_quad(Vector3(a.x, low, a.y), Vector3(b.x, low, b.y), Vector3(b.x, eave, b.y), Vector3(a.x, eave, a.y), out, wall, kind + roll, eave, u0, u1)
			var half := (a + b) / 2
			var inward := Vector2(out.x, out.z).dot(-half.normalized())
			if reach > 0 and half.length() < reach and long > 6 and eave > 11 and low < 5 and inward > 0.45:
				_hoardings(a, b, out, eave, dice)
		if low > 0.5:
			_cap(plan, low, Vector3.DOWN, wall, kind + roll, eave)
		_roof(plan, mid, eave, high, shape, roof, wall, kind + roll, perimeter)

## Screens across a wall that faces the square, one over another, and signs that hang up its side.
func _hoardings(a: Vector2, b: Vector2, out: Vector3, eave: float, dice: RandomNumberGenerator) -> void:
	var long := a.distance_to(b)
	var way := (b - a).normalized()
	var off := Vector2(out.x, out.z) * 0.3
	var hang := func(from: float, wide: float, foot: float, tall: float) -> void:
		var p := a + way * from + off
		var q := a + way * (from + wide) + off
		_quad(Vector3(p.x, foot, p.y), Vector3(q.x, foot, q.y), Vector3(q.x, foot + tall, q.y), Vector3(p.x, foot + tall, p.y), out,
				Color.BLACK, SCREEN + dice.randf_range(0.0, 0.98), eave, 0.0, 1.0, 0.0, 1.0)
	var foot := dice.randf_range(4.4, 6.0)
	while foot < eave - 4.0 and foot < 34.0:
		var wide := minf(long - 1.0, dice.randf_range(7.0, 22.0))
		var tall := minf(eave - foot - 0.6, wide * dice.randf_range(0.5, 0.8))
		if tall > 2.5 and dice.randf() < 0.7:
			hang.call(dice.randf_range(0.5, maxf(0.5, long - wide - 0.5)), wide, foot, tall)
		foot += maxf(tall, 3.0) + dice.randf_range(0.8, 4.0)
	if dice.randf() < 0.55:
		var tall := minf(eave - 5.0, dice.randf_range(9.0, 18.0))
		off = Vector2(out.x, out.z) * 0.55
		hang.call(0.3 if dice.randf() < 0.5 else long - 1.9, 1.6, 4.6, tall)

func _cap(plan: PackedVector2Array, high: float, out: Vector3, color: Color, style: float, top: float) -> void:
	var tris := Geometry2D.triangulate_polygon(plan)
	for k in range(0, tris.size(), 3):
		var at_ := []
		for n in 3:
			at_.append(Vector3(plan[tris[k + n]].x, high, plan[tris[k + n]].y))
		_tri(at_, [Vector2(-1, 0), Vector2(-1, 0), Vector2(-1, 0)], out, color, style, top)

## Each corner moved inwards by `far`, keeping the walls parallel.
static func _inset(plan: PackedVector2Array, far: float) -> PackedVector2Array:
	var got := PackedVector2Array()
	for k in plan.size():
		var a := plan[(k - 1 + plan.size()) % plan.size()]
		var b := plan[k]
		var c := plan[(k + 1) % plan.size()]
		var one := _outward(a, b)
		var two := _outward(b, c)
		var both := Vector2(one.x + two.x, one.z + two.z)
		var much := maxf(1.0 + one.dot(two), 0.35)
		got.append(b - both * far / much)
	return got

## One band of a roof, from a ring at one height to a ring higher up, corner for corner.
func _band(under: PackedVector2Array, low: float, over: PackedVector2Array, high: float, color: Color, style: float) -> void:
	for k in under.size():
		var j := (k + 1) % under.size()
		var a := Vector3(under[k].x, low, under[k].y)
		var b := Vector3(under[j].x, low, under[j].y)
		var c := Vector3(over[j].x, high, over[j].y)
		var d := Vector3(over[k].x, high, over[k].y)
		var out := _outward(under[k], under[j])
		var slope := (d + c - a - b) / 2
		var normal := (out * slope.y + Vector3.UP * -out.dot(slope)).normalized()
		_quad(a, b, c, d, normal, color, style, high)

func _roof(plan: PackedVector2Array, mid: Vector2, eave: float, high: float, shape: String, roof: Color, wall: Color, style: float, perimeter: float) -> void:
	var rise := high - eave
	if rise < 0.05:
		_cap(plan, high, Vector3.UP, roof, style, high)
		# A parapet, so that a flat roof still has an edge against the sky.
		if perimeter > 30:
			_band(plan, high, plan, high + 0.6, wall, style)
		return
	var rings := []    # [share of the width, share of the rise]
	match shape:
		"pyramidal", "cone": rings = [[1.0, 0.0], [0.02, 1.0]]
		"dome", "round": rings = [[1.0, 0.0], [0.92, 0.38], [0.71, 0.71], [0.38, 0.92], [0.02, 1.0]]
		"onion": rings = [[1.0, 0.0], [1.15, 0.22], [0.9, 0.48], [0.35, 0.72], [0.02, 1.0]]
	if rings:
		var last := plan
		for k in range(1, rings.size()):
			var next := PackedVector2Array()
			for p in plan:
				next.append(mid + (p - mid) * rings[k][0])
			_band(last, eave + rise * rings[k - 1][1], next, eave + rise * rings[k][1], roof, style)
			last = next
		return
	# Hipped, gabled, mansard: slopes in from the walls to a flat or a ridge.
	var narrow := 2.0 * _area(plan) / maxf(perimeter, 1.0)
	var far := minf(rise * (0.45 if shape == "mansard" else 1.1), narrow * 0.8)
	var over := _inset(plan, far)
	var within := func(ring: PackedVector2Array) -> bool:
		return (not Geometry2D.triangulate_polygon(ring).is_empty() and _area(ring) > 0 and _area(ring) <= _area(plan)
				and Array(ring).all(func(p): return Geometry2D.is_point_in_polygon(p, plan)))
	if not within.call(over):
		over = PackedVector2Array()
		for p in plan:
			over.append(mid + (p - mid) * 0.55)
	if not within.call(over):
		# A plan too crooked for a sloped roof gets a flat one, rather than one that sticks out into the air.
		_cap(plan, eave, Vector3.UP, roof, style, eave)
		return
	_band(plan, eave, over, high, roof, style)
	_cap(over, high, Vector3.UP, roof, style, high)

# The ground

func _flat(s: RefCounted, plan: PackedVector2Array, high: float, color: String, kind: int, also := 0.0) -> void:
	if plan.size() < 3:
		return
	var pit := PackedVector2Array()
	for n in 32:
		pit.append(Vector2.from_angle(TAU * n / 32) * CLEAR)
	var pieces := Geometry2D.clip_polygons(plan, pit)
	if pieces.any(func(p): return Geometry2D.is_polygon_clockwise(p)):
		return   # It goes right round the square.
	s.made_of = kind
	s.paint = Color.html(color).srgb_to_linear()
	s.also = also
	for piece in pieces:
		Kit.cap(s, piece, high)

## Roads are [width, [x, z, ...]]; crossings [x, z]; waters and lawns plain outlines.
func _ground(kit: Kit, map: Dictionary) -> void:
	var s: RefCounted = kit.solids
	for flat in map.get("green", []):
		_flat(s, _plan(flat), 0.02, "#2c4a22", Kit.FLOOD, 0.45)
	for flat in map.get("water", []):
		_flat(s, _plan(flat), 0.03, "#16304e", Kit.FLOOD, 0.60)
	var roads: Array = map.get("roads", [])
	for layer in [[1.8, 0.05, "#787c88"], [0.0, 0.08, "#4c546a"]]:
		for road in roads:
			var line := _plan(road[1])
			# Footways are paving all over.
			var foot: bool = road[0] < 4
			if foot and layer[0] > 0:
				continue
			for piece in Geometry2D.offset_polyline(line, road[0] / 2 + layer[0], Geometry2D.JOIN_ROUND, Geometry2D.END_ROUND):
				if not Geometry2D.is_polygon_clockwise(piece):
					_flat(s, piece, 0.11 if foot else layer[1], "#787c88" if foot else layer[2], Kit.FLOOD, 0.55)
	for road in roads:
		if road[0] < 8:
			continue
		var line := _plan(road[1])
		var gone := 0.0
		for k in line.size() - 1:
			var way := (line[k + 1] - line[k]).normalized()
			var long := line[k].distance_to(line[k + 1])
			var d := fposmod(-gone, 9.0)
			while d < long:
				_stripe(s, line[k] + way * d, way, minf(3.5, long - d), 0.2)
				d += 9.0
			gone += long
	var crossings: Array = map.get("crossings", [])
	for k in range(0, crossings.size() - 1, 2):
		var at_ := Vector2(crossings[k], crossings[k + 1])
		var best := {d = 3.0, way = Vector2.ZERO, wide = 0.0}
		for road in roads:
			var line := _plan(road[1])
			for n in line.size() - 1:
				var d := at_.distance_to(Geometry2D.get_closest_point_to_segment(at_, line[n], line[n + 1]))
				if d < best.d and road[0] >= 6:
					best = {d = d, way = (line[n + 1] - line[n]).normalized(), wide = road[0]}
		if best.way != Vector2.ZERO:
			var side: Vector2 = best.way.orthogonal()
			var x: float = -best.wide / 2 + 0.6
			while x < best.wide / 2 - 0.3:
				_stripe(s, at_ + side * x - best.way * 1.7, best.way, 3.4, 0.55)
				x += 1.2

func _stripe(s: RefCounted, from: Vector2, way: Vector2, long: float, wide: float) -> void:
	var side := way.orthogonal() * wide / 2
	_flat(s, PackedVector2Array([from - side, from + way * long - side, from + way * long + side, from + side]), 0.14, "#d8d6cc", Kit.FLOOD, 0.75)

static func _plan(flat: Array) -> PackedVector2Array:
	var plan := PackedVector2Array()
	for k in range(0, flat.size() - 1, 2):
		plan.append(Vector2(flat[k], flat[k + 1]))
	return plan
