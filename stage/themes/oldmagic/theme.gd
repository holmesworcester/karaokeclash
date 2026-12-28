extends "res://core/theme.gd"
## Midwinter on the chalk downs, cut like a block print. An old hill wakes when somebody sings to it.

const Hill := preload("res://themes/oldmagic/hill.gd")
const Horse := preload("res://themes/oldmagic/horse.gd")
const Pictures := preload("res://themes/oldmagic/pictures.gd")
const NIGHT := Color(0.035, 0.045, 0.085)
const BONE := Color(0.96, 0.93, 0.85)

var text := Lyrics.new(bold(face("IMFellEnglish")))
var loud := Lyrics.new(face("UncialAntiqua"))
var back: ShaderMaterial
var hills := {}
var land := CanvasLayer.new()
var over: Control
var title: Control
var horse := Horse.new(BONE, BONE, BONE)

## Three hundred years of wear made the letters thin. This gives them their ink back.
static func bold(thin: Font) -> FontVariation:
	var it := FontVariation.new()
	it.base_font = thin
	it.variation_embolden = 0.5
	return it

func _ready() -> void:
	big_face = "IMFellEnglish"
	text.gap = 0.07
	back = backdrop("""shader_type canvas_item;
uniform vec2 px; uniform float bar; uniform vec4 rect[4]; uniform vec4 now[4]; uniform vec4 gone; uniform int count;
const float RIDE = .745;
const float HUMP = 1.7;
float wave(float s) { return .013 * sin(s * 2.1) + .006 * sin(s * 4.7 + 1.); }
// Cut lines: black wood, and white wherever the light is strong enough.
float cuts(float at, float light, float soft) { return smoothstep(light + soft, light - soft, abs(fract(at) - .5) * 2.) * smoothstep(.03, .15, light); }
void fragment() {
	vec2 p = UV * px;
	vec3 d = vec3(0.);
	for (int k = 0; k < count; k++) {
		vec4 r = rect[k];
		vec2 f = (p - r.xy) / r.zw;
		if (f.x < 0. || f.y < 0. || f.x > 1. || f.y > 1.) continue;
		float heat = now[k].x, light = now[k].y, ring = now[k].z, moon = now[k].w, s = gone[k];
		vec2 q = vec2((p.x - r.x - r.z * .5) / r.w, f.y);
		float e = 1.2 / r.w;
		// The sky: black, and lines around a moon that rises and swells for a singer. They drift outward with the bars.
		vec2 m = q - vec2(0., mix(.80, .53, moon));
		float far = length(m), ang = atan(m.y, m.x), full = mix(.21, .37, moon), out_ = far - full;
		float at = far * 44. - bar * .5 + .22 * sin(ang * 11. + far * 9.) + .10 * sin(ang * 31. - far * 14.);
		float glow = exp(-max(out_, 0.) * mix(5.2, 4.2, moon)) * (.56 + .10 * heat) + .09 * sin(ang * 17. + floor(at) * 2.4) * exp(-out_ * 2.);
		glow += .5 * ring * smoothstep(.07, 0., abs(out_ - (1. - ring) * .8));
		float v = .015 + .10 * glow + (.30 + .10 * heat) * cuts(at, glow, e * 60.);
		// Pale and low at rest. High up it takes the full color, so that white words and a white horse stand out.
		float shade = clamp(.16 - .5 * dot(m / full, vec2(.5, -.6)) + .10 * sin(m.x * 31. + m.y * 17.), 0., .8);
		float cut = cuts(m.y * 58. + 9. * m.x * m.x + .3 * sin(m.x * 23.), shade, e * 116.);
		v = mix(v, mix(.80 - .40 * cut, mix(.30, .60, smoothstep(.34, .66, f.y)) - .19 * cut, moon), smoothstep(e, -e, out_));
		// Far downs, cut along their slopes.
		float x = q.x + s * .3;
		float y1 = q.y - (RIDE - .062 + .017 * sin(x * 2.9) + .009 * sin(x * 6.1 + 2.));
		float lit = exp(-m.x * m.x * 2.2);
		if (y1 > -e) {
			float t = .03 + .42 * cuts(y1 * 74. + 3.2 * sin(x * 3.1) + .5 * sin(x * 17.), .16 + .46 * lit - 5. * y1 + .20 * cos(x * 2.9), e * 150.);
			t = mix(.30 + .45 * lit, t, smoothstep(.002, .005, y1));
			v = mix(v, t, smoothstep(-e, e, y1));
		}
		// The ridge where the stones stand, in deep snow.
		x = q.x + s;
		float y2 = q.y - (RIDE + wave(x));
		if (y2 > -e) {
			float t = .50 + .26 * lit;
			t *= 1. - .88 * cuts(y2 * 66. / (1. + 5. * y2) + .35 * sin(x * 7. + y2 * 22.), .08 + 8. * y2 - .14 * cos(x * 2.1), e * 90.);
			v = mix(v, t * (.8 + .2 * heat), smoothstep(-e, e, y2));
		}
		// The dark downs of the horse, hump after hump, combed by the wind. The voice lights them.
		float g = q.x + s * 1.45;
		x = (fract(g / HUMP) - .5) * HUMP;
		float y3 = q.y - (.768 + .040 * x * x / (HUMP * HUMP * .25) + .003 * sin(g * 31.));
		if (y3 > -e) {
			vec2 h = (q - vec2(0., .885)) / vec2(.66, .14);
			float near = exp(-dot(h, h));
			// Furrows that run down the slope toward us.
			float deep = y3 + .10, row = q.x * 2.1 / deep + s * 11. + .30 * sin(y3 * 19. + 1.7 * sin(g * 2.));
			float swell = .5 + .5 * sin(y3 * 34. + floor(row) * 2.7);
			float t = .012 + .05 * near * light + (.15 + .30 * near * light) * cuts(row, (.06 + .22 * swell) * (1. - .8 * near * (1. - moon)) + .14 * near * light, e * 4.2 / deep);
			t += .34 * cuts(y3 * 52. + .3 * sin(g * 9.), .72 - 19. * y3, e * 70.) * step(y3, .04);
			t = mix(.50 + .22 * lit, t, smoothstep(.005, .009, y3));
			v = mix(v, t, smoothstep(-e, e, y3));
		}
		// Drifts at the foot.
		x = q.x + s * 2.2;
		float y4 = q.y - (.984 + .008 * sin(x * 2.3) + .005 * sin(x * 7.));
		v = mix(v, .62 - .5 * cuts(y4 * 60. + sin(x * 9.) * .3, 14. * y4, e * 80.), smoothstep(-e, e, y4));
		d = in_color(vec3(v), UV / own_px);
		d = mix(d * (.58 + .42 * smoothstep(0., .30, v)), vec3(1.), .5 * smoothstep(.75, 1., v));
	}
	COLOR = vec4(d, 1.);
}""")
	land.layer = 2
	add_child(land)
	over = sheet(5, _dream)
	over.add_child(horse)
	title = sheet(6, _title)
	words_on_top()
	Pictures.load_all()
	for px in [40, 60, 80]:
		text.warm(px, int(px * 0.2))

## A window that only moves keeps all it has. One that changes its size grows a new thorn.
func arranged() -> void:
	var before := hills
	hills = {}
	for i in rects:
		var it: Hill = before.get(i)
		if it and it.size == rects[i].size and it.ink == stage.lanes[i].color:
			it.move_to(rects[i].position)
			before.erase(i)
		else:
			it = Hill.new(stage, stage.lanes[i], rects[i])
			land.add_child(it)
			if before.has(i):
				it.go_on_from(before[i])
		hills[i] = it
	for it in before.values():
		it.queue_free()
	ease_off(level)
	var boxes := rects.values().map(func(r): return Vector4(r.position.x, r.position.y, r.size.x, r.size.y))
	boxes.resize(4)
	back.set_shader_parameter("rect", boxes.map(func(r): return r if r else Vector4(0, 0, 1, 1)))
	back.set_shader_parameter("count", rects.size())
	back.set_shader_parameter("px", stage.size)

func new_song() -> void:
	for it in hills.values():
		it.fresh()

func ease_off(to: int) -> void:
	level = to
	for it in hills.values():
		it.ease_off(to)

func tick(delta: float) -> void:
	var nows := []
	var gone := Vector4.ZERO
	for i in rects:
		var it: Hill = hills[i]
		it.tick(delta)
		gone[nows.size()] = it.way * Hill.APART
		nows.append(Vector4(stage.lanes[i].heat, it.light, it.ring, it.moon))
	nows.resize(4)
	back.set_shader_parameter("now", nows.map(func(n): return n if n else Vector4.ZERO))
	back.set_shader_parameter("gone", gone)
	back.set_shader_parameter("bar", stage.bar)
	if title_card() > 0 or horse.visible:
		over.queue_redraw()
		title.queue_redraw()

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not hills.has(i):
		return
	hills[i].hit(mark, word_spot(i, mark.id) - rects[i].position)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.08, 0.075), rect.size * Vector2(0.84, 0.44))

func target(i: int) -> Vector2:
	return rects[i].position + rects[i].size * Vector2(0.5, 0.86)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else _box(i).get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		# Sung words are paler than anything behind them, and far from white.
		var pale := lerpf(0.30, 0.12, smoothstep(0.5, 0.75, tone.get_luminance()))
		return {base = Color.WHITE, lit = tone.lerp(Color.WHITE, pale), rim = tone.darkened(0.93), edge = 0.25, pop = 0.06, lift = 0.10, tilt = 0.02}
	_shade(canvas, i, alpha)
	text.read(canvas, lane, stage, _box(i), int(84 * hills[i].unit), look, alpha)

## Dusk behind each line, so that whatever rides by there stays quiet.
func _shade(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	hills[i].words = 0.0
	for line in lane.shown:
		var seen: Array = text.spots.get(i, {}).get(line.id, [])
		if not seen:
			continue
		var lay: Dictionary = seen[0]
		hills[i].words = maxf(hills[i].words, seen[1].y + lay.height - rects[i].position.y)
		var half := Vector2(lay.width / 2 + 2.4 * lay.px, lay.height / 2 + 0.85 * lay.px)
		var tone := Color(lane.color.darkened(0.75), 0.42 * alpha * Lyrics.presence(line, lane, stage))
		canvas.draw_texture_rect(Pictures.dusk(), Rect2(seen[1] + Vector2(0, lay.height / 2) - half, half * 2), false, tone)

## The word passes from one singer to the next as a wandering light.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var u: float = stage.size.y / 1080
	var side := (b - a).orthogonal()
	for k in 9:
		var go := smoothstep(0.0, 1.0, clampf(t - k * 0.035, 0, 1))
		var spot := a.lerp(b, go) + side * (0.14 * sin(PI * go) + 0.02 * sin(go * 19.0 + k))
		var r := (46.0 - 4.0 * k) * u * (1.0 - after) * (0.6 + 0.4 * sin(PI * go))
		canvas.draw_texture_rect(Pictures.glow(), Rect2(spot - Vector2(r, r), Vector2(r, r) * 2), false, Color(from.lerp(to, go).lerp(BONE, 0.65 - 0.06 * k), 0.9 - 0.09 * k))

## Before a song: four old stories sleep in the dusk, and the horse runs across them all.
func _dream(canvas: Control) -> void:
	var card := title_card()
	horse.visible = card > 0
	if card <= 0:
		return
	var size: Vector2 = stage.size
	canvas.draw_rect(Rect2(Vector2.ZERO, size), Color(0, 0, 0, 0.22 * card))
	var one := size.y * 0.52 / 340
	var foot := Vector2(size.x / 2, size.y * (0.945 - 0.02 * absf(sin(stage.clock * 2.4))))
	horse.ride(Transform2D(0, Vector2(one, one), 0, foot - Vector2(0, Horse.SOLE * one)), 1.0, stage.clock * 1.3, 0.0, card)

func _title(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var u: float = stage.size.y / 1080
	var size: Vector2 = stage.size
	var px := int(150 * u)
	while px > 30 and loud.width(stage.song.title, px) > size.x * 0.86:
		px = int(px * 0.92)
	loud.say(canvas, stage.song.title, Vector2(size.x / 2, size.y * 0.21), px, Color(BONE, card), Color(NIGHT, card), int(px * 0.26), Vector2.ONE * (1.0 + 0.12 * pow(1.0 - card, 2)))
	if stage.song.artist:
		text.say(canvas, stage.song.artist, Vector2(size.x / 2, size.y * 0.21 + px * 0.92), int(58 * u), Color(BONE, card), Color(NIGHT, card), int(16 * u))
