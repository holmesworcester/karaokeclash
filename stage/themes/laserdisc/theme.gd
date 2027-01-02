extends "res://core/cinema.gd"
## The picture behind every song in every karaoke box: cherry blossoms, from a real laserdisc of 1991.
## A voice puts the soft-focus filter on the lens, and each word that lands shakes petals loose, unless the
## desk has switched the petals off.
##
## The words are the machine's own, as on the discs that were made in Asia: narrow gothic capitals, white with
## a hard black edge, laid flat on the picture. The mic's color wipes across them, and nothing jumps or glows.

const DiscLines := preload("res://themes/laserdisc/lines.gd")
const Warps := preload("res://themes/laserdisc/warps.gd")
const PETALS := 170
const WHITE := Color(0.96, 0.96, 0.94)
const SECOND := Color(0.66, 0.90, 1.0)   ## The words of another voice on the same mic.

var air: Control
var warps := Warps.new()
var glow := [0.0, 0.0, 0.0, 0.0]
var petals: Array[Dictionary] = []
var dice := RandomNumberGenerator.new()
var _owed := 0.0
var _alone := 1.0

func _init() -> void:
	var gothic := face("Kosugi")
	gothic.set_embolden(0, 0.45)
	text = DiscLines.new(gothic)
	big_face = "Kosugi"
	caps = true
	rows = 480
	edge = 0.38
	pop = 0.0
	print_ = {smear = 1.0, shadow = 0.0, wrap = 0.0}

const CAMERA := """
uniform vec2 px; uniform vec2 shape; uniform int panes; uniform vec4 pane[4]; uniform vec2 state[4]; uniform vec2 words_at;
vec2 shot(vec2 at, out float soft, out float shade) {
	float wide = (px.x / px.y) / (shape.x / shape.y);
	vec2 uv = (at - .5) * (wide > 1. ? vec2(1., 1. / wide) : vec2(wide, 1.)) + .5;
	soft = 0.; shade = 0.; float sum = 1e-4;
	for (int k = 0; k < panes; k++) {
		// The windows run into one another. It is one picture.
		vec2 f = (at - pane[k].xy) / pane[k].zw;
		vec2 side = smoothstep(vec2(-.10), vec2(.10), f) * smoothstep(vec2(1.10), vec2(.90), f);
		float here = panes == 1 ? 1. : side.x * side.y;
		soft += here * state[k].x;
		shade += here * state[k].y * smoothstep(words_at.x - .24, words_at.x + .24, f.y) * smoothstep(words_at.y + .30, words_at.y - .06, f.y);
		sum += here;
	}
	soft /= sum; shade /= sum;
	return .5 + (uv - .5) / (1.015 + .045 * soft);
}
vec2 camera(vec2 at) { float a; float b; return shot(at, a, b); }
"""

func _ready() -> void:
	dice.seed = 7
	project(CAMERA, """
uniform float cheap; uniform float veil; uniform float warp_on;
uniform vec4 blast_a[6]; uniform vec4 blast_b[6];

vec3 sample_film(vec2 uv) {
	vec2 u = clamp(uv, vec2(.001), vec2(.999));
	return film(u, grey(u));
}

vec2 soft_cap(vec2 v, float m) {
	float l = length(v);
	return l > 1e-5 ? v * (l / (1. + l / m) / l) : v;
}

void fragment() {
	float soft; float shade;
	vec2 uv = shot(UV, soft, shade);
	vec2 wuv = uv;
	vec2 chroma = vec2(0.);
	vec3 caustic = vec3(0.);
	float shadow_lens = 0.;

	if (warp_on > .5) {
		float aspect = px.x / max(px.y, 1.);
		vec2 inv_aspect = vec2(1. / aspect, 1.);
		vec2 disp = vec2(0.);

		// Gravity Blast: Cloud Atlas spherical gravitational shockwave shells.
		for (int k = 0; k < 6; k++) {
			vec4 a = blast_a[k];
			if (a.w <= .001) continue;
			vec4 b = blast_b[k];
			float t = a.z;
			float str = a.w;
			vec2 d = (UV - a.xy) * vec2(aspect, 1.);
			float r = length(d);
			vec2 dir = d / max(r, 1e-4);
			vec2 perp = vec2(-dir.y, dir.x);
			float ang = atan(d.y, d.x);

			// Brief vacuum inhale pinch right before detonation.
			if (t < .11) {
				float inh = sin(clamp(t / .10, 0., 1.) * 3.14159);
				float core = exp(-r * r / .022);
				disp += dir * (inh * .058 * str * core);
				chroma += dir * (inh * .009 * str * core);
				shadow_lens += inh * .32 * str * exp(-r * r / .005);
				caustic += mix(vec3(.78, .94, 1.), vec3(1., .86, .74), b.z) * inh * 1.15 * str * exp(-r * r / .0018);
			}

			// Expanding spherical gravitational lensing shell + trailing harmonic ripples.
			if (t > .04) {
				float et = clamp((t - .04) / .96, 0., 1.);
				float R = b.x * pow(et, .72);
				float rw = mix(.030, .092, et);
				float env = smoothstep(.04, .11, t) * pow(1. - t, 1.28) * str;
				float turb = 1. + .11 * sin(ang * 5. + t * 7. + b.z * 6.28) * sin(ang * 3. - t * 4.5);
				float x = (r - R) / rw;
				float crest = exp(-x * x);
				float ahead = exp(-pow(x - 1.08, 2.) * 1.55);
				float trail1 = exp(-pow(x + 1.55, 2.) * .88);
				float trail2 = exp(-pow(x + 2.95, 2.) * .55);
				// Outward bulge at crest, sharp compression lip ahead, elastic harmonic wake behind.
				float radial = (-1.05 * crest + .58 * ahead - .44 * trail1 + .20 * trail2) * turb;
				float shear = sin(x * 2.3) * exp(-x * x * .75) * .20 * b.y;
				vec2 delta_p = (dir * radial + perp * shear) * (.082 * env);
				disp += delta_p;
				// Prismatic dispersion concentrated along the steep shockfront gradient.
				float edge_grad = exp(-pow(x - .22, 2.) * 1.9) + .45 * trail1;
				chroma += dir * (edge_grad * .0145 * env * turb);
				// Dark glass compression rim ahead + translucent refractive caustic on the crest.
				shadow_lens += ahead * .28 * env;
				vec3 tint = mix(vec3(.68, .92, 1.0), vec3(1.0, .82, .90), .35 + .45 * b.z);
				caustic += tint * (exp(-x * x * 3.6) * .78 + exp(-pow(x + 1.55, 2.) * 2.2) * .24) * env * turb;
				// Crisp fading ignition core.
				if (t < .22) {
					float ig = (1. - smoothstep(.06, .22, t)) * str;
					caustic += vec3(1.0, .96, .92) * exp(-r * r / .0024) * ig * .95;
				}
			}
		}

		vec2 capped = soft_cap(disp, .24) * inv_aspect;
		wuv = clamp(uv + capped, vec2(.001), vec2(.999));
		chroma = soft_cap(chroma, .026) * inv_aspect;
	}

	vec3 c;
	if (warp_on > .5 && cheap < .5 && dot(chroma, chroma) > 1e-7) {
		c = vec3(sample_film(wuv + chroma * 1.25).r, sample_film(wuv).g, sample_film(wuv - chroma * 1.25).b);
	} else {
		c = sample_film(wuv);
	}

	if (soft > .01) {
		// A stocking over the lens: the light spreads, and the highlights turn into stars.
		vec2 e = vec2(shape.y / shape.x, 1.) * .020;
		vec3 mist = vec3(0.); float n = cheap > .5 ? 6. : 12.;
		for (float k = 0.; k < n; k++) {
			float a = k * 2.39996; float r = sqrt((k + .5) / n);
			vec2 at = clamp(wuv + vec2(cos(a), sin(a)) * r * e * (1. + soft), vec2(.001), vec2(.999));
			mist += film(at, grey(at));
		}
		mist /= n;
		float star = 0.;
		if (cheap < .5) for (float k = 1.; k < 7.; k++) {
			float far = k * .0075; vec2 d = vec2(shape.y / shape.x, 1.) * far;
			star += (max(0., grey(clamp(wuv + d, vec2(.001), vec2(.999))) - .86)
				+ max(0., grey(clamp(wuv - d, vec2(.001), vec2(.999))) - .86)
				+ max(0., grey(clamp(wuv + vec2(d.x, -d.y), vec2(.001), vec2(.999))) - .86)
				+ max(0., grey(clamp(wuv - vec2(d.x, -d.y), vec2(.001), vec2(.999))) - .86)) * (1. - k / 7.);
		}
		vec3 lit = mist * mist * vec3(1.02, .95, .98);
		c = mix(c, 1. - (1. - c) * (1. - lit * .80), soft) + vec3(1., .93, .95) * star * .22 * soft;
		c = mix(c, vec3(dot(c, vec3(.3, .6, .1))) * vec3(1.06, .97, 1.0), .10 * soft);
	}

	if (warp_on > .5) {
		float luma = dot(c, vec3(.299, .587, .114));
		c *= clamp(1. - clamp(shadow_lens, 0., .76), .18, 1.);
		// Refractive caustics catch the underlying film's light so they feel embedded in the footage.
		c += caustic * (.32 + .68 * luma);
		c = clamp(c, vec3(0.), vec3(1.));
	}

	c *= (1. - .30 * shade) * (1. - .35 * veil);
	COLOR = vec4(c, 1.);
}""")
	air = sheet(4, _petals)

func new_song() -> void:
	super()
	warps.reset()

## Two lines at the foot of the picture. A quarter of a screen needs more of itself.
func arranged() -> void:
	place = Rect2(0.09, 0.60, 0.82, 0.34) if rects.size() < 2 else Rect2(0.06, 0.48, 0.88, 0.46)
	super()

func ease_off(to: int) -> void:
	super(to)
	back.set_shader_parameter("cheap", 1.0 if to >= 1 else 0.0)

func tick(delta: float) -> void:
	roll(delta)
	var boxes := []
	var states := []
	var air_ := 0.0
	for i in rects:
		var lane = stage.lanes[i]
		var want: float = clampf(0.55 * float(lane.voice.get("singing", false)) + 0.75 * lane.voice.get("voice", 0.0) + 0.35 * lane.cheer, 0, 1)
		glow[i] = lerpf(glow[i], want, 1.0 - exp(-delta * (5.0 if want > glow[i] else 1.3)))
		dark[i] = move_toward(dark[i], reading(i) if lane.shown else 0.0, delta * 3)
		air_ += glow[i]
		var r: Rect2 = rects[i]
		boxes.append(Vector4(r.position.x / stage.size.x, r.position.y / stage.size.y, r.size.x / stage.size.x, r.size.y / stage.size.y))
		states.append(Vector2(glow[i], dark[i]))
	while boxes.size() < 4:
		boxes.append(Vector4(0, 0, 1, 1))
		states.append(Vector2.ZERO)
	warps.tick(delta, stage.music, stage.pulse, stage.thump, stage.has_theme_fx("blast"))
	for pair in warps.uniforms():
		back.set_shader_parameter(pair[0], pair[1])
	shoot([["panes", rects.size()], ["pane", boxes], ["state", states]])
	_alone = move_toward(_alone, 1.0 if rects.size() < 2 else 0.0, delta * 4)
	_owed = _owed + delta * minf(air_, 1.5) * 9.0 if stage.extra else 0.0
	while _owed > 1.0:
		_owed -= 1.0
		_shed(Vector2(dice.randf_range(-0.05, 1.0) * stage.size.x, -0.03 * stage.size.y), Vector2(40, 60))
	_fall(delta)
	air.queue_redraw()

func landed(lane: Lane, mark: Dictionary) -> void:
	if not stage.extra:
		return
	var from := word_spot(lane.index, mark.id)
	for k in 5 + 3 * int(mark.get("grade", 0)):
		_shed(from + Vector2(dice.randf_range(-90, 90), dice.randf_range(-40, 10)) * stage.size.y / 1080, Vector2(dice.randf_range(-120, 260), dice.randf_range(-330, -120)))

## One more petal, in points of a 1080-line screen.
func _shed(at_: Vector2, push: Vector2) -> void:
	if petals.size() >= PETALS:
		petals.pop_front()
	petals.append({at = at_, go = push, turn = dice.randf_range(0, TAU), spin = dice.randf_range(-3, 3), roll = dice.randf_range(0, TAU), rate = dice.randf_range(2.0, 5.0),
		size = dice.randf_range(11, 23), tone = Color(1.0, dice.randf_range(0.78, 0.90), dice.randf_range(0.85, 0.94))})

func _fall(delta: float) -> void:
	var unit: float = stage.size.y / 1080
	var aspect: float = stage.size.x / maxf(stage.size.y, 1.0)
	for it in petals:
		var wind := Vector2(70 + 45 * sin(stage.clock * 0.7 + it.roll), 105 + 40 * sin(it.roll * 1.3))
		it.go = it.go.lerp(wind, 1.0 - exp(-delta * 2.2))
		if warps.active_any:
			var kick := warps.petal_kick(Vector2(it.at.x / maxf(stage.size.x, 1.0), it.at.y / maxf(stage.size.y, 1.0)), aspect, delta)
			it.go += kick
			it.spin += clampf(kick.length() * 0.012, 0.0, 4.0) * (1.0 if kick.x >= 0.0 else -1.0)
		it.at += it.go * delta * unit
		it.turn += it.spin * delta
		it.roll += it.rate * delta
	petals = petals.filter(func(it): return it.at.y < stage.size.y + 40 and it.at.x < stage.size.x + 40)

const LEAF: Array[Vector2] = [Vector2(0, 1), Vector2(0.42, 0.55), Vector2(0.55, -0.05), Vector2(0.36, -0.72), Vector2(0.14, -0.92), Vector2(0, -0.70),
	Vector2(-0.14, -0.92), Vector2(-0.36, -0.72), Vector2(-0.55, -0.05), Vector2(-0.42, 0.55)]

func _petals(canvas: Control) -> void:
	var unit: float = stage.size.y / 1080
	for it in petals:
		var flat := cos(it.roll)
		var move := Transform2D(it.turn, Vector2(it.size, it.size * maxf(0.12, absf(flat))) * unit, 0, it.at)
		var points := PackedVector2Array()
		var tones := PackedColorArray()
		for p in LEAF:
			points.append(move * p)
			tones.append(Color((it.tone as Color).lerp(Color(0.97, 0.52, 0.66), clampf(p.y, 0, 1) * 0.65) * (1.0 if flat > 0 else 0.90), 0.92))
		canvas.draw_polygon(points, tones)

func most_of(i: int) -> float:
	var rect: Rect2 = rects[i]
	return minf(rect.size.y * 0.15, rect.size.x * 0.075) * (0.76 if rects.size() == 1 else 1.0)

## One singer gets white words and a light in the mic's color, so the yellow mic looks just like a disc. Where
## several share the screen, their words are in their mics' colors, as in every film.
func worn(line: Dictionary, lane) -> Dictionary:
	var look := super(line, lane)
	var other: bool = line.role > 0 and lane.singers.size() > 1
	look.base = (look.base as Color).lerp(SECOND if other else WHITE, _alone)
	look.lit = (look.lit as Color).lerp(lane.color, _alone)
	return look.merged({rim = Color.BLACK, flash = 0.0, comet = false, steady = true}, true)
