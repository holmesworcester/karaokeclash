extends "res://themes/classic/theme.gd"
## Kitten chorus: one screen, one floor, a ton of kittens. Classic's lettering above, the show below.

const Diamonds := preload("res://themes/kittens/diamonds.gd")
const Show := preload("res://themes/kittens/show.gd")
const Monuments := preload("res://themes/kittens/monuments.gd")
const Story := preload("res://themes/kittens/story.gd")
const Exhaust := preload("res://themes/kittens/exhaust.gd")
const POSES := ["sit", "meow", "wash", "stand", "trot", "crouch", "pounce", "tumble", "ginger", "reach", "tall", "back", "leap"]
const SITTERS := ["sit", "ginger", "crouch", "sit", "trot", "ginger", "crouch", "sit", "reach"]
const PULSE := [0.0, .75, 1.5, 2.25, 3.0, 3.5]  ## The riff's meows, in beats of a bar.
const FORMS := ["stand", "wash", "tall", "reach"]        ## The tai chi, a pose every two beats.
const LEAPS := [0, 2, 4, 6, 8, 12, 16]  ## Bars after the drop when they all go again.
const RUNNERS := ["trot", "leap", "pounce", "leap"]
const HAUL := 4.5         ## Bars the record cats take to cross. "number" is sung half way.
const ZONES := .56        ## How far down the windows of several singers reach.
const BARKS := 15.0       ## Beats from "rough" until the dog is gone.
const CANDY := [Color(1, .25, .55), Color(1, .84, .1), Color(.2, .9, 1), Color(.55, 1, .35), Color(.78, .45, 1)]

var art := "res://themes/kittens/cats"
var coats := 1           ## Pictures of each pose, one for each coat.
var story := Story.new()
var show: Show
var fountain := _fountain()
var pictures := {}
var floor_look: ShaderMaterial
var herd: Control        ## The kittens, each with a die-cut rim.
var front: Control       ## Hearts, gems, shouts: what passes before them.
var bits: Array[Dictionary] = []
var shouts: Array[Dictionary] = []
var count := [0, 0, 0, 0]  ## By mic: meows heard.
var next := [0, 0, 0, 0]
var last_bar := -INF
var launched := -INF
var juice := 0.0
var rng := RandomNumberGenerator.new()
var crate := _prop("crate")
var dog := _prop("dog")
var jaw := _prop("jaw")
var echo := -1            ## The last beat of the dog's barking that the kittens have heard.
var monuments: Monuments
var exhaust: Exhaust
var road := 0.0           ## How much of the rainbow road is showing; on it, the stone kitties have wheels.
var gems: Control        ## The stones, through their own shader,
var flare: Control       ## and the light that spills off them.
var sparks: Array = []   ## Where the big stones are this frame: place, radius, turn.
var shown: Array[int] = []  ## The mics with a window of words.

const BACK := """shader_type canvas_item;
render_mode unshaded;
uniform float wild; uniform float aurora; uniform float road; uniform float t; uniform float beat; uniform float bar; uniform float juice; uniform float shine; uniform float pump; uniform vec2 px; uniform float wake;
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
vec3 hsv(float h, float s, float v) { return v * mix(vec3(1.), clamp(abs(fract(h + vec3(0., .667, .333)) * 6. - 3.) - 1., 0., 1.), s); }
void fragment() {
	float wide = px.x / px.y;
	vec2 p = vec2(UV.x * wide, UV.y);
	// A spotlight in the dark, until the room fills.
	vec2 s = (p - vec2(wide * .5, .84)) * vec2(1., 1.7);
	float spot = exp(-dot(s, s) * 3.) * (.5 + .5 * pump);
	vec3 c = vec3(.035, .012, .07) + vec3(.55, .22, .50) * spot;
	// The sunburst turns with the song.
	vec2 q = p - vec2(wide * .5, .72);
	float a = atan(q.y, q.x) + bar * .35;
	float ray = smoothstep(-.1, .1, sin(a * 14.));
	vec3 candy = mix(hsv(.86 + .06 * sin(t * .2), .78, .46), hsv(.74, .75, .30), ray);
	candy = mix(candy, mix(hsv(.13, .9, .95), hsv(.95, .8, .85), ray), shine * .75);
	candy *= 1.05 - .55 * smoothstep(.2, 1.1, length(q));
	c = mix(c, candy, juice);
	// Bokeh lights drifting up.
	for (int k = 0; k < 3; k++) {
		float n = 5. + float(k) * 3.;
		vec2 g = p * n + vec2(0., t * (.12 + .1 * float(k)) * (1. + 2. * shine));
		vec2 cell = floor(g); vec2 f = fract(g) - .5 - (vec2(h1(cell + 3.), h1(cell + 9.)) - .5) * .5;
		float r = .06 + .16 * h1(cell);
		float d = smoothstep(r, r - .06, length(f));
		c += hsv(h1(cell + 1.), .55, 1.) * d * .16 * juice * step(.55, h1(cell + 5.)) * (.6 + .4 * sin(t * 3. + h1(cell) * 6.));
	}
	// A glossy tiled floor running away from the eye.
	float horizon = .70;
	if (UV.y > horizon) {
		float depth = .085 / (UV.y - horizon + .02);
		float x = (p.x - wide * .5) * depth * 7.;
		vec2 tile = floor(vec2(x, depth * 5. + bar * 2. * shine));
		float odd = mod(tile.x + tile.y, 2.);
		float lit = step(.82, h1(tile + floor(beat)));
		vec3 ground = mix(vec3(.16, .04, .26), vec3(.34, .08, .42), odd);
		ground += hsv(h1(tile), .8, 1.) * lit * (.25 + .5 * pump) * juice;
		ground *= .5 + .5 * smoothstep(horizon, 1., UV.y);
		c = mix(c, mix(vec3(.035, .012, .07) + vec3(.55, .22, .50) * spot, ground, juice), smoothstep(horizon, horizon + .02, UV.y));
	}
	// When it goes wild the tiles blaze and throw their light up into the room.
	if (wild > 0.) {
		float thud = exp(-fract(beat) * 3.5);
		if (UV.y > horizon) {
			float depth = .085 / (UV.y - horizon + .02);
			vec2 tile = floor(vec2((p.x - wide * .5) * depth * 7., depth * 5. + bar * 2. * shine));
			vec3 tint = hsv(fract(h1(tile) + floor(beat) * .17), .85, 1.);
			float on = step(.45, h1(tile + floor(beat) * 3.1));
			c = mix(c, tint * (.75 + .45 * thud), wild * on * .85 * smoothstep(horizon, horizon + .03, UV.y));
		}
		for (int k = 0; k < 11; k++) {
			float seed = float(k) + floor(beat) * 11.;
			float foot = (float(k) + .2 + .6 * h1(vec2(seed, 1.))) / 11. * wide;
			float base = .78 + .2 * h1(vec2(seed, 2.));
			float rise = base - UV.y;
			if (rise <= 0.) continue;
			// A shaft that widens and leans away from the middle as it climbs, and shoots up on the beat.
			float x = foot + (foot - wide * .5) * rise * .45 + .03 * sin(t * 2. + float(k)) * rise;
			float half_ = .016 + .05 * rise;
			float reach = .35 + .75 * (1. - thud * thud);
			float shaft = smoothstep(half_, 0., abs(p.x - x)) * smoothstep(reach, reach * .35, rise);
			c += hsv(fract(h1(vec2(seed, 3.)) + bar * .1), .7, 1.) * shaft * wild * (.35 + .65 * thud);
		}
	}
	// Northern lights: a cold night, and curtains of light that fold and ripple while the kittens gather energy.
	if (aurora > 0.) {
		vec3 night = mix(vec3(.005, .02, .09), vec3(.01, .10, .16), smoothstep(0., horizon, UV.y));
		vec2 sc = floor(p * 90.);
		night += step(.985, h1(sc)) * (.5 + .5 * sin(t * 3. + h1(sc + 2.) * 6.)) * smoothstep(horizon, .3, UV.y);
		for (int k = 0; k < 3; k++) {
			float f = float(k);
			// The lower hem of a curtain, and rays that stand up from it.
			float hem = .34 + .13 * f + .09 * sin(p.x * (2.1 + f) + t * (.5 + .2 * f) + f * 2.) + .035 * sin(p.x * 7. - t * 1.1 + f);
			float above = hem - UV.y;
			float body = smoothstep(-.012, .012, above) * exp(-max(above, 0.) * (5. - f));
			float rays = .55 + .45 * sin(p.x * (38. + 9. * f) + 3. * sin(p.x * 4. + t * .7) + f) * sin(p.x * 13. - t * (1.3 - .3 * f));
			vec3 tint = mix(vec3(.1, 1., .55), mix(vec3(.2, .7, 1.), vec3(.75, .3, 1.), f * .5), smoothstep(0., .22, above));
			night += tint * body * rays * (.75 + .35 * exp(-fract(beat) * 3.));
		}
		if (UV.y > horizon) {
			// Ice that mirrors them.
			float glint = .5 + .5 * sin(p.x * 9. + sin(UV.y * 60. + t) * 2.);
			night = mix(vec3(.02, .12, .18), vec3(.1, .55, .45), glint * (UV.y - horizon) * 2.2);
		}
		c = mix(c, night, aurora);
	}
	// A rainbow highway through space, winding off to nowhere, with the stars rushing past.
	if (road > 0.) {
		vec3 space = mix(vec3(.01, 0., .05), vec3(.09, .02, .22), UV.y);
		for (int k = 0; k < 3; k++) {
			float n = 26. + 17. * float(k);
			vec2 from = p - vec2(wide * .5, .31);
			vec2 polar = vec2(atan(from.y, from.x) * n / 6.283, log(length(from) + .02) * n * .12 - t * (.7 + .4 * float(k)));
			vec2 cell = floor(polar);
			space += step(.93, h1(cell + float(k) * 7.)) * smoothstep(.5, .1, length((fract(polar) - .5) * vec2(1., 2.5))) * hsv(h1(cell), .3, 1.);
		}
		float down = UV.y - .31;
		if (down > 0.) {
			float depth = .2 / (down + .015);
			float bend = .34 * sin(depth * .9 + bar * 1.6) * smoothstep(.55, 0., down);
			float across = (p.x - wide * .5 - bend) / (down * 1.75 + .02);
			float run = depth * 3. + bar * 8.;
			if (abs(across) < 1.) {
				vec3 lane = hsv(fract((across + 1.) * .5 * .86), .9, 1.);
				lane *= .72 + .28 * step(.5, fract(run)) + .25 * exp(-fract(beat) * 4.);
				lane += step(.86, abs(across)) * step(.5, fract(run * 2.)) * .8;
				space = mix(space, lane, smoothstep(0., .08, down));
			} else {
				// Its rails glow.
				space += hsv(fract(run * .07), .6, 1.) * exp(-(abs(across) - 1.) * 12.) * .8;
			}
		}
		c = mix(c, space, road);
	}
	// Marquee lamps around the whole screen, chasing on the beat.
	vec2 edge = min(p, vec2(wide, 1.) - p);
	float m = min(edge.x, edge.y);
	if (m < .034) {
		float along = edge.x < edge.y ? p.y : p.x;
		float at = floor(along * 26.);
		vec2 d = vec2(fract(along * 26.) - .5, (m - .017) * 26.);
		float on = step(.5, fract((at - floor(beat * 2.)) / 3.) * 1.5);
		vec3 lamp = hsv(fract(at * .07 + bar * .2), .65, 1.) * (.3 + .9 * on);
		c = mix(c, vec3(.1, .02, .12), juice * .8);
		c += lamp * smoothstep(.34, .22, length(d)) * max(juice, .25 * wake);
	}
	// Quieter behind the words.
	c *= 1. - .5 * smoothstep(.46, .2, UV.y);
	COLOR = vec4(c + (h1(UV * 731.) - .5) / 128., 1.);
}
"""
## A yellow stone that bends light: each color a little differently, so the facets break into rainbows.
const GEM := """shader_type canvas_item;
render_mode unshaded;
uniform float t;
float lights(vec3 d) {
	float a = pow(max(0., sin(d.x * 7.3 + d.y * 4.1 + t * 1.7)), 6.);
	float b = pow(max(0., sin(d.y * 9.7 - d.x * 3.2 - t * 1.1 + 2.)), 14.);
	float c = pow(max(0., dot(d, normalize(vec3(-.5, -.6, .62)))), 24.);
	return a * .75 + b + c * 1.6;
}
void fragment() {
	vec3 n = normalize(COLOR.rgb * 2. - 1.);
	// Light goes in, strikes the back and comes out: the place on the facet shifts what it sees.
	vec3 inside = vec3(UV * .55, 0.);
	float body = lights(reflect(vec3(0., 0., -1.), n) + inside);
	vec3 split = vec3(lights(refract(vec3(0., 0., -1.), n, .42) - inside), lights(refract(vec3(0., 0., -1.), n, .50) - inside), lights(refract(vec3(0., 0., -1.), n, .58) - inside));
	float facing = clamp(dot(n, normalize(vec3(-.45, -.55, .7))), 0., 1.);
	vec3 c = mix(vec3(.34, .17, .0), vec3(1., .83, .04), smoothstep(0., .9, facing + .25 * sin(n.x * 11. + UV.y * 3.)));
	c = mix(c, vec3(1., .98, .55), clamp(body * .7, 0., 1.));
	c += split * vec3(.85, .8, 1.) * .55;
	// The cuts between facets catch a white line.
	c += vec3(1., .97, .8) * smoothstep(.04, .2, length(fwidth(COLOR.rgb))) * .85;
	COLOR = vec4(c, 1.);
}
"""
const RIM := """shader_type canvas_item;
render_mode unshaded;
uniform float shine; uniform float t;
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	vec2 step_ = TEXTURE_PIXEL_SIZE * 6.;
	float near = 0.;
	for (int k = 0; k < 12; k++) {
		float a = float(k) * .5236;
		near = max(near, texture(TEXTURE, UV + vec2(cos(a), sin(a)) * step_).a);
	}
	vec3 rim = mix(vec3(1.), vec3(1., .82, .18), shine);
	// A gleam that sweeps across every coat.
	float sweep = pow(max(0., sin((FRAGCOORD.x + FRAGCOORD.y) * .006 - t * 5.)), 24.);
	c.rgb += vec3(1., .9, .6) * sweep * shine * .4;
	vec4 behind = vec4(rim, smoothstep(.1, .8, near));
	float a = c.a + behind.a * (1. - c.a);
	COLOR = vec4((c.rgb * c.a + behind.rgb * behind.a * (1. - c.a)) / max(a, .001), a) * vec4(1., 1., 1., COLOR.a);
}
"""

func _ready() -> void:
	super()
	rng.seed = 4
	var names: Array = POSES.duplicate()
	if coats > 1:
		names = []
		for pose in POSES:
			for k in coats:
				names.append("%s_%d" % [pose, k])
	for pose in names:
		var image := Image.load_from_file(ProjectSettings.globalize_path("%s/%s.webp" % [art, pose]))
		image.convert(Image.FORMAT_RGBA8)
		# Room around each picture for its rim.
		var padded := Image.create_empty(image.get_width() + 24, image.get_height() + 24, false, Image.FORMAT_RGBA8)
		padded.blit_rect(image, Rect2i(Vector2i.ZERO, image.get_size()), Vector2i(12, 12))
		padded.generate_mipmaps()
		pictures[pose] = ImageTexture.create_from_image(padded)
	floor_look = backdrop(BACK, -9)
	_washed.erase(floor_look)
	floor_look.shader.code = BACK
	herd = sheet(2, _draw_herd)
	var rim := ShaderMaterial.new()
	rim.shader = Shader.new()
	rim.shader.code = RIM
	herd.material = rim
	herd.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	gems = sheet(3, _draw_gems)
	var gem := ShaderMaterial.new()
	gem.shader = Shader.new()
	gem.shader.code = GEM
	gems.material = gem
	front = sheet(4, _draw_front)
	flare = sheet(4, _draw_flare, true)
	exhaust = Exhaust.new(self)
	monuments = Monuments.new(flat_world(0, 14))

func new_song() -> void:
	super()
	show = null
	story = Story.new()
	fountain = _fountain()
	bits.clear()
	shouts.clear()
	last_bar = -INF
	launched = -INF
	juice = 0.0
	shown = []
	echo = -1
	if show:
		show = null

static func _prop(name_: String) -> Texture2D:
	var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/kittens/props/%s.png" % name_))
	image.generate_mipmaps()
	return ImageTexture.create_from_image(image)

## A sprinkle that follows the lead's voice; the big stones are the show.
static func _fountain() -> Diamonds:
	var it := Diamonds.new()
	it.share = .13
	return it

## The title would dim the first meows.
func title_card() -> float:
	return 0.0 if stage.bar > minf(story.first, 1e9) - 1.0 else super()

func plan(cast: Array[int], size: Vector2) -> Dictionary:
	# One screen of kittens. Words are one lyric box, or a window for each singer in a crossover.
	if cast.is_empty():
		return {}
	if shown.size() > 1:
		return super(shown, Vector2(size.x, size.y * ZONES))  # The kittens keep the rest.
	return {shown[0] if shown else _lead(): Rect2(Vector2.ZERO, size)}

func _lead() -> int:
	var lead: int = stage.pointer.ranks.find_custom(func(rank): return int(rank) == 0)
	return 3 if lead < 0 else lead  # A, the blue mic, when the song has no assigned lead.

func _box(i: int) -> Rect2:
	var r: Rect2 = rects[i]
	if rects.size() > 1:
		return Rect2(r.position + r.size * Vector2(.05, .08), r.size * Vector2(.9, .84))
	return Rect2(r.position + r.size * Vector2(.06, .05), r.size * Vector2(.88, .34))

func tick(delta: float) -> void:
	super(delta)
	var bar: float = stage.bar
	var wide: float = stage.size.x / stage.size.y
	var singers := Story.windows(stage.lanes, _lead(), bar)
	if singers != shown:
		shown = singers
		arrange()
	story.read(stage.lanes, _lead())
	if not show or bar < last_bar - .25 or bar > last_bar + 4:
		show = Show.new(wide)
		bits.clear()
		shouts.clear()
		launched = -INF
		juice = 0.0
		_join(bar)
	show.wide = wide
	last_bar = bar
	var dt := minf(delta, .1)
	var moving: bool = stage.rate > 0
	_hear_meows(bar)

	var scene: int = Show.SIT
	var charge := 0.0
	if bar >= story.alive and bar < story.chorus:
		scene = Show.TAICHI
	elif bar >= story.build and bar < story.drop:
		scene = Show.CIRCLE
		charge = clampf((bar - story.build) / (story.drop - story.build), 0, 1)
	var due := _leap(bar)
	if moving and due > launched and bar < due + .5:
		launched = due
		show.launch()
		var first: bool = due == story.drop
		_burst(Vector2(wide / 2, .7), 220 if first else 70, 1.7 if first else 1.2)
		if first:
			_shout("MEOW!!!", Vector2(wide / 2, .52), .36, 1.6)
	var barked := _dog_beats(bar)
	if barked >= 0 and floori(barked) != echo and moving:
		# The first barks send everybody flying. Later ones, further off, only startle them.
		show.scatter(_dog_at(barked)[0], 1.0 - barked / BARKS)
	echo = floori(barked) if barked >= 0 else -1
	show.tick(dt if moving else 0.0, scene, bar, charge)

	var want := 0.0
	if bar >= story.riff - 3:
		want = clampf((bar - (story.riff - 3)) / 3.0, 0, 1) * .75
	if bar >= story.riff:
		want = .85
	if bar >= story.alive:
		want = 1.0
	juice = move_toward(juice, want, dt * .8)
	var shine := clampf((bar - story.alive) * 2.0, 0, 1) if bar >= story.alive and bar < story.drop + 24 else 0.0
	# The floor blazes through the riser and hardest at the drop.
	var wild := 0.0
	if bar >= story.build and bar < story.drop + 24:
		wild = 1.0 if bar >= story.drop else .25 + .6 * clampf((bar - story.build) / (story.drop - story.build), 0, 1)
	# The sky changes with the story: northern lights to gather under, the rainbow road once the dust settles.
	var aurora := smoothstep(story.alive - .25, story.alive + .75, bar) * (1.0 - smoothstep(story.chorus - .5, story.chorus, bar)) if story.alive < INF else 0.0
	# A crossover stays on the road until its last riser.
	var road_ends := story.blast if story.blast < INF else story.drop + 24
	road = smoothstep(story.drop + 7.5, story.drop + 8.0, bar) * (1.0 - smoothstep(road_ends - 1.0, road_ends, bar)) if story.drop < INF else 0.0
	if bar >= story.blast:
		wild = .2 + .25 * clampf((bar - story.blast) / 8.0, 0, 1) if bar < story.finale else .6
	floor_look.set_shader_parameter("aurora", aurora)
	floor_look.set_shader_parameter("road", road)
	floor_look.set_shader_parameter("wild", wild * (1.0 - road * .7))
	floor_look.set_shader_parameter("t", stage.clock)
	floor_look.set_shader_parameter("beat", stage.beat)
	floor_look.set_shader_parameter("bar", bar)
	floor_look.set_shader_parameter("juice", juice)
	floor_look.set_shader_parameter("shine", shine)
	floor_look.set_shader_parameter("pump", stage.pulse)
	floor_look.set_shader_parameter("px", stage.size)
	floor_look.set_shader_parameter("wake", clampf(bar - story.first, 0, 1))
	herd.material.set_shader_parameter("shine", shine)
	herd.material.set_shader_parameter("t", stage.clock)

	if stage.extra and bar >= story.gems:
		fountain.tick(dt, wide, stage.lanes[_lead()].voice)
	for k in range(bits.size() - 1, -1, -1):
		var b := bits[k]
		b.age += dt
		b.v.y += b.fall * dt
		b.p += b.v * dt
		if b.age > b.life:
			bits.remove_at(k)
	for k in range(shouts.size() - 1, -1, -1):
		shouts[k].age += dt
		if shouts[k].age > shouts[k].life:
			shouts.remove_at(k)
	# Hearts for every "love", thrown from the crowd.
	if moving and story.since(["love"], bar) < .12 and rng.randf() < dt * 90:
		bits.append({kind = "heart", p = Vector2(rng.randf() * wide, 1.02), v = Vector2(rng.randf_range(-.15, .15), rng.randf_range(-1.1, -.6)),
			fall = .35, age = 0.0, life = 2.4, size = rng.randf_range(.022, .055), color = CANDY[0].lerp(CANDY[4], rng.randf() * .4)})
	if moving and bar >= story.alive and rng.randf() < dt * (14 + 30 * charge):
		var c: Show.Kitten = show.cats[rng.randi() % show.cats.size()]
		if c.born >= 0:
			bits.append({kind = "glint", p = c.p + Vector2(rng.randf_range(-.4, .4), rng.randf_range(-.9, -.1)) * c.size, v = Vector2(0, -.05),
				fall = 0.0, age = 0.0, life = .55, size = rng.randf_range(.014, .04), color = Color(1, .97, .8)})
	herd.queue_redraw()
	front.queue_redraw()
	gems.queue_redraw()
	gems.material.set_shader_parameter("t", stage.clock)
	flare.queue_redraw()
	var up := [0.0, 0.0, 0.0]
	if stage.extra and story.alive < INF:
		# The stones take their time.
		up[0] = clampf((bar - story.alive) / 13.0, 0, 1) * (1 - smoothstep(story.build - 1, story.build, bar))
		up[1] = smoothstep(story.build + 2, story.drop, bar) * (1 - smoothstep(story.drop + 7, story.drop + 8, bar))
		up[2] = smoothstep(story.drop + 8, story.drop + 11, bar)
		if story.spin == INF:
			up[2] *= 1 - smoothstep(story.drop + 23, story.drop + 24, bar)
	monuments.pose(up, bar, stage.clock, stage.thump)
	_rockets(bar)
	monuments.drive(road > .5, story.spin < INF, stage.clock)

## The statues' own act in a crossover, with fire and smoke behind those that fly.
func _rockets(bar: float) -> void:
	var jets := []
	var smoke := []
	if stage.extra and story.spin < INF:
		var eye: Camera3D = monuments.things[2].get_parent().get_meta("eye")
		var unit: float = stage.size.y / 1080.0
		for it in monuments.dance(bar, story.spin, story.sway, story.blast, story.finale):
			var k: int = it[0]
			var foot: Vector3 = it[1]
			var tilt: float = it[2]
			var size: float = it[3]
			var color: Color = stage.lanes[k % 4].color
			var at := eye.unproject_position(foot)
			var along := (eye.unproject_position(foot - Basis(Vector3.BACK, tilt) * Vector3.UP) - at).normalized()
			var wide := eye.unproject_position(foot + Vector3(2.3 * size, 0, 0)).distance_to(at)
			if it[4] > 0 and at.y > -wide * 2:
				jets.append([at, along, wide * (1.25 if bar >= story.finale else 1.0), it[4], color])
			elif it[4] > 0:
				jets.append([at, along, wide, 0.0, color])
			_plume(smoke, k, bar, eye, color, unit)
	exhaust.show_(jets, smoke, stage.clock)

## Smoke where statue `k` has been, older puffs bigger and fainter.
func _plume(smoke: Array, k: int, bar: float, eye: Camera3D, color: Color, unit: float) -> void:
	var far := bar >= story.finale
	var from := story.finale if far else Monuments.takeoff(k, story.blast) - .35
	var home: Vector3 = monuments.things[2].position + monuments.stands[k][0] * Monuments.SIZE[2]
	var size: float = monuments.stands[k][2] * Monuments.SIZE[2]
	var step_ := .06 if far else .05
	var many := 34 if far else 70
	var newest := floorf(bar / step_) * step_
	for n in range(many, -1, -1):
		var when := newest - n * step_
		if when < from:
			continue
		var fly := Monuments.flight(k, when, story.blast, story.finale, home, size)
		if fly.is_empty():
			continue
		var age := bar - when
		var seed_ := when * 97.0 + k * 13.0
		var foot: Vector3 = fly[0] - Basis(Vector3.BACK, fly[1].z) * Vector3(0, 2.2 * float(fly[2]), 0)
		if not far:
			# On the pad it rolls out sideways, as a launch's cloud does.
			foot.x += sin(seed_) * minf(age, 2.5) * (1.6 if when - from < .7 else .25)
			foot.y += minf(age, 2.0) * .15
		var at := eye.unproject_position(foot)
		var grow: float = (34.0 + 90.0 * minf(age, 2.0)) * unit * (.6 if far else 1.0) * (1.0 + .3 * sin(seed_ * 1.7))
		var fade := (1.0 - float(n) / (many + 1)) * (.8 if far else .9)
		var tinted := Color(.86, .86, .92).lerp(color, .62 * exp(-age * (1.6 if far else 2.5)) + .14)
		tinted.a = fade * minf(1.0, age * 8 + .3)
		smoke.append([at, grow, tinted, seed_])

## A film or a seek may start in the middle: bring in everybody who has already meowed.
func _join(bar: float) -> void:
	for i in 4:
		count[i] = 0
		next[i] = 0
		while next[i] < story.meows[i].size() and story.meows[i][next[i]] < bar - .05:
			next[i] += 1
			count[i] += 1
		for k in mini(count[i], 12):
			show.meow(team_of(i), .5, k + 2)
	for c in show.cats:
		if c.born >= 0:
			c.p = c.home
			c.v = Vector2.ZERO
			c.mode = Show.SIT
	if bar > story.drop + .5:
		launched = _leap(bar)

## The latest bar, up to this one, on which they all jump.
func _leap(bar: float) -> float:
	var due := -INF
	for after in LEAPS:
		if bar >= story.drop + after:
			due = story.drop + after
	return due

func _hear_meows(bar: float) -> void:
	var loudest := -1
	var room := 0.0
	for i in 4:
		var said: Array = story.meows[i]
		while next[i] < said.size() and said[next[i]] <= bar:
			var at: float = said[next[i]]
			next[i] += 1
			count[i] += 1
			var gap: float = (said[next[i]] - at) if next[i] < said.size() else 1.0
			var seconds := minf(gap, 1.0) / maxf(stage.tempo, .1)
			show.meow(team_of(i), seconds, count[i])
			if loudest < 0:
				loudest = i
				room = seconds
	if loudest < 0 or stage.crowd.call != null or story.plain or shown.size() > 1:
		return
	var wide: float = show.wide
	var n: int = count[loudest]
	if bar < story.riff - 3:
		# Alone in the dark: one great word over one great kitten, then they stack up.
		_shout("meow", Vector2(wide / 2 + [0.0, -.42, .42][n % 3] * minf(1, (n - 1) / 2.0), .44 + .05 * (n % 2)), .19, minf(room, 1.1))
	elif _learning(bar):
		# One word in one place, hit after hit, so that the room can join in.
		_shout("MEOW", Vector2(wide / 2, .68), .2, minf(room, .42), true)
		_burst(Vector2(wide / 2, .5), 6, .7)
	elif bar >= story.riff and bar < story.drop + 24:
		# The flashing words, on the riff's own rhythm.
		var spot: int = n % 5
		_shout("MEOW", Vector2(wide * [.5, .22, .78, .34, .66][spot], [.53, .46, .46, .56, .56][spot]), .15 + .06 * float(spot == 0), minf(room, .5))
		_burst(Vector2(wide * [.5, .22, .78, .34, .66][spot], .52), 7, .7)

## The three meowing mics are the three teams of kittens, in the order of the stage's lanes.
func team_of(lane: int) -> int:
	return mini(3, 1 + lane - int(lane > _lead()))

## The bars in which the screen teaches the riff's meow: before the words, and again from the drop.
func _learning(bar: float) -> bool:
	if story.plain:
		return false
	return (bar >= story.riff and bar < story.riff + 8) or (bar >= story.drop + 2 and bar < story.drop + 10)

func _shout(text_: String, at: Vector2, size: float, life: float, alone := false) -> void:
	if alone:
		shouts.clear()
	shouts.append({text = text_, p = at, size = size, age = 0.0, life = maxf(.16, life), color = CANDY[shouts.size() % CANDY.size()] if shouts else CANDY[rng.randi() % CANDY.size()],
		tilt = rng.randf_range(-.14, .14)})
	while shouts.size() > 3:
		shouts.pop_front()

func _burst(at: Vector2, many: int, speed: float) -> void:
	for k in many:
		var a := rng.randf() * TAU
		bits.append({kind = "star", p = at, v = Vector2(cos(a), sin(a)) * rng.randf_range(.2, speed), fall = 1.3, age = 0.0,
			life = rng.randf_range(.45, 1.1), size = rng.randf_range(.008, .026), color = CANDY[k % CANDY.size()]})
	if bits.size() > 420:
		bits = bits.slice(bits.size() - 420)

func _picture(pose: String, who: int) -> Texture2D:
	return pictures[pose] if coats == 1 else pictures["%s_%d" % [pose, who % coats]]

func _pose(c: Show.Kitten, bar: float) -> String:
	match c.mode:
		Show.TUMBLE:
			return "tumble" if c.n % 2 == 0 else "back"
		Show.FLY:
			return "leap" if absf(c.v.x) > .55 else ["tall", "stand", "reach", "leap"][c.n % 4]
		Show.TAICHI:
			return FORMS[posmod(floori(bar * 2) + c.n % 3 + (c.n / 3 + c.team) % 2, FORMS.size())]
		Show.CIRCLE:
			return RUNNERS[posmod(floori(bar * 8) + c.n, RUNNERS.size())]
	if c.mouth > 0 and (c.n + c.team) % 2 == 0:
		return "meow"
	return SITTERS[(c.n * 3 + c.team) % SITTERS.size()] if c.size < .3 else ("meow" if c.mouth > 0 else "sit")

func _draw_herd(canvas: Control) -> void:
	if not show:
		return
	var h: float = stage.size.y
	var bar: float = stage.bar
	for c in show.cats:
		if c.born < 0:
			continue
		var pose := _pose(c, bar)
		var picture: Texture2D = _picture(pose, c.n + c.team)
		var tall: float = c.size * h * (.68 if pose in ["leap", "back"] else 1.0)
		var size := Vector2(picture.get_width(), picture.get_height()) * (tall / picture.get_height())
		var squash := c.squash + (.14 * maxf(0, c.mouth - .12) if c.mode == Show.SIT else 0.0)
		var scale := Vector2((1 + squash * .6) * (-1.0 if c.face < 0 else 1.0), 1 - squash * .6)
		var foot: Vector2 = c.p * h
		if absf(foot.x - stage.size.x / 2) > stage.size.x:
			continue
		var flying: bool = c.mode == Show.FLY or c.mode == Show.TUMBLE
		# Turn about the middle in the air, about the feet on the ground.
		var pivot := Vector2(0, -size.y / 2) if flying else Vector2.ZERO
		# A second copy on the other side while one is crossing the edge.
		for wrap in [0.0, stage.size.x, -stage.size.x]:
			var x: float = foot.x + wrap
			if wrap != 0.0 and not (flying and x > -size.x / 2 and x < stage.size.x + size.x / 2):
				continue
			var place := Transform2D(c.angle, scale, 0.0, Vector2(x, foot.y) + pivot)
			canvas.draw_set_transform_matrix(place)
			canvas.draw_texture_rect(picture, Rect2(Vector2(-size.x / 2, -size.y) - pivot, size), false)
	canvas.draw_set_transform(Vector2.ZERO)

func _draw_front(canvas: Control) -> void:
	if not show:
		return
	var h: float = stage.size.y
	var bar: float = stage.bar
	if bar >= story.gems - 4:
		var W: float = stage.size.x
		# Lighter once the rockets are up, so that their fire shows behind the words.
		var dark := Color(.05, 0, .1, .62 - .45 * clampf(bar - story.blast + 1, 0, 1))
		var clear := Color(.05, 0, .1, 0)
		canvas.draw_polygon(PackedVector2Array([Vector2.ZERO, Vector2(W, 0), Vector2(W, h * .24), Vector2(0, h * .24)]), PackedColorArray([dark, dark, dark, dark]))
		canvas.draw_polygon(PackedVector2Array([Vector2(0, h * .24), Vector2(W, h * .24), Vector2(W, h * .42), Vector2(0, h * .42)]), PackedColorArray([dark, dark, clear, clear]))
	_draw_gags(canvas, bar, h)
	if _learning(bar):
		_draw_pulse(canvas, bar, h)
	for b in bits:
		var u: float = b.age / b.life
		var at: Vector2 = b.p * h
		var r: float = b.size * h
		var color := Color(b.color, 1 - u * u)
		match b.kind:
			"heart":
				_heart(canvas, at, r * minf(1, b.age * 6), color)
			"glint":
				_star(canvas, at, r * sin(PI * u), color, 4, .14, 0)
			"star":
				_star(canvas, at, r, color, 5, .45, b.age * 7)
	for s in shouts:
		var u: float = s.age / s.life
		var pop := 1.0 + .55 * exp(-s.age * 22)
		var px := int(s.size * h * pop)
		var at: Vector2 = s.p * h
		var fade := 1.0 - smoothstep(.65, 1.0, u)
		text.say(canvas, s.text, at + Vector2(0, px * .09), px, Color(.25, 0, .3, fade), Color(.25, 0, .3, fade), int(px * .2), Vector2.ONE, s.tilt)
		text.say(canvas, s.text, at, px, Color(s.color.lerp(Color.WHITE, exp(-s.age * 14)), fade), Color(1, 1, 1, fade), int(px * .09), Vector2.ONE, s.tilt)

## Six paws, one for each meow in the bar, laid out in time. Each lights as its meow comes.
func _draw_pulse(canvas: Control, bar: float, h: float) -> void:
	var W: float = stage.size.x
	var here := fposmod(bar, 1.0) * 4
	for k in PULSE.size():
		var at := Vector2(W * (.16 + .7 * PULSE[k] / 4.0 + .04), h * .47)
		var since: float = here - PULSE[k]
		var lit := exp(-since * 4) if since >= 0 else 0.0
		var r := h * (.04 + .025 * lit)
		var color: Color = CANDY[k % CANDY.size()].lerp(Color.WHITE, lit * .6) if since >= 0 else Color(1, 1, 1, .4)
		canvas.draw_circle(at, r * 1.75, Color(.1, 0, .15, .75))
		canvas.draw_circle(at + Vector2(0, r * .25), r * .8, color)
		for toe in [-1.0, 0.0, 1.0]:
			canvas.draw_circle(at + Vector2(toe * r * .85, -r * .85 + absf(toe) * r * .25), r * .36, color)

## Lens flares and prism rings, added on top of everything.
func _draw_flare(canvas: Control) -> void:
	var size: Vector2 = stage.size
	for spark in sparks:
		var at: Vector2 = spark[0]
		var r: float = spark[1]
		var turn: float = spark[2]
		var bright: float = .2 + .8 * pow(maxf(0, sin(turn * 1.7)), 10) + .25 * stage.pulse
		var hot := at + Vector2(cos(turn) * .6, -.5) * r
		_streak(canvas, hot, Vector2(r * (3.2 + 2 * bright), 0), r * .09, Color(.55, .75, 1, .6 * bright))
		_streak(canvas, hot, Vector2(0, r * (1.1 + bright)), r * .06, Color(1, .95, .7, .8 * bright))
		for k in 2:
			_streak(canvas, hot, Vector2.from_angle(PI / 4 + k * PI / 2 + turn * .1) * r * (.8 + bright), r * .04, Color(1, 1, 1, .7 * bright))
		canvas.draw_circle(hot, r * .16 * bright, Color(1, 1, .9, .8 * bright))
	if sparks.size() > 3:
		# The hero stone throws a string of ghosts across the lens, and a ring of its colors.
		var at: Vector2 = sparks[3][0]
		var bright: float = .35 + .65 * pow(maxf(0, sin(sparks[3][2] * 1.7)), 4)
		var away := size / 2 - at
		for k in 5:
			var tint := Color.from_hsv(fposmod(.55 + k * .17, 1.0), .7, 1)
			canvas.draw_circle(at + away * (.5 + .38 * k), sparks[3][1] * [.35, .9, .22, .55, 1.3][k], Color(tint, .09 * bright))
		for k in 6:
			canvas.draw_arc(at, sparks[3][1] * (2.3 + k * .07), -2.6, -.5, 40, Color(Color.from_hsv(k / 6.5, .85, 1), .22 * bright), 3.0, true)

func _streak(canvas: Control, at: Vector2, long: Vector2, wide: float, color: Color) -> void:
	var across := long.orthogonal().normalized() * wide
	var none := Color(color, 0)
	for way in [long, -long]:
		canvas.draw_polygon(PackedVector2Array([at - across, at + way, at + across]), PackedColorArray([color, none, color]))

## Big yellow stones: they drop in with their name, stand about, rise through the build and then whirl overhead.
func _draw_gems(canvas: Control) -> void:
	sparks.clear()
	var bar: float = stage.bar
	var h: float = stage.size.y
	if not show or bar < story.gems:
		return
	var wide: float = show.wide
	var age := bar - story.gems
	var up := smoothstep(story.chorus, story.drop, bar) if story.alive < INF else 0.0
	var whirl := clampf(bar - story.drop, 0, 1) if story.drop < INF else 0.0
	fountain.draw(canvas, stage.size, stage.clock)
	for k in 7:
		var side := (k - 3) / 3.0
		var born := k * .09
		if age < born:
			continue
		var fall := minf(1, (age - born) * 2.2)
		var rest := Vector2(wide * (.5 + side * .44), .49 + .05 * (k % 2))
		var at := Vector2(rest.x, lerpf(-.2, rest.y, _bounce(fall)))
		at.y = lerpf(at.y, .34 + .1 * absf(side) + .02 * sin(stage.clock * 3 + k), up)
		var round := TAU * (k / 7.0 + bar * .42)
		at = at.lerp(Vector2(wide / 2 + cos(round) * wide * .40, .30 + sin(round) * .2), whirl)
		var radius: float = h * (.052 + .022 * float(k == 3) + .012 * stage.pulse * up)
		var turn: float = stage.clock * (1.2 + 5.0 * up + 6.0 * whirl) + k
		fountain.big(canvas, at * h, radius, turn)
		sparks.append([at * h, radius, turn])

static func _bounce(u: float) -> float:
	if u < .6:
		return pow(u / .6, 2)
	return 1 - .18 * sin(PI * (u - .6) / .4)

## The words, taken at their word.
func _draw_gags(canvas: Control, bar: float, h: float) -> void:
	var W: float = stage.size.x
	# "light": two spot beams sweep the floor.
	var lit := story.since(["light"], bar)
	if lit < 2.0:
		for side in [-1.0, 1.0]:
			var from := Vector2(W / 2 + side * W * .52, -20)
			var to := Vector2(W / 2 + side * W * .25 * cos(bar * PI), h)
			canvas.draw_colored_polygon(PackedVector2Array([from, to + Vector2(-h * .16, 0), to + Vector2(h * .16, 0)]), Color(1, .96, .6, .2 * (1 - lit / 2.0)))
	# "shadow": the shadow of an enormous kitten crosses the room.
	var dark := story.since(["shadow"], bar)
	if dark < 1.6:
		var picture: Texture2D = _picture("trot", 0)
		var size := Vector2(picture.get_width(), picture.get_height()) * (h * .95 / picture.get_height())
		var x := lerpf(-size.x, W, dark / 1.6)
		canvas.draw_texture_rect(picture, Rect2(Vector2(x, h - size.y), size), false, Color(0, 0, .04, .55))
	var over := bar - story.drop
	if over >= .5 and over < 2.5:
		var picture: Texture2D = _picture("leap", 0)
		var size: Vector2 = Vector2(picture.get_width(), picture.get_height()) * (stage.size.x * .75 / picture.get_width())
		var u := (over - .5) / 2.0
		var at := Vector2(lerpf(stage.size.x, -size.x, u), h * (.75 - .55 * sin(PI * u)) - size.y / 2)
		canvas.draw_texture_rect(picture, Rect2(at, size), false, Color(0, 0, .04, .5))
	# "eyes", "mind": a great pair of eyes opens in the dark and watches.
	var seen := story.since(["mind"], bar)
	if seen < 1.5:
		var open := sin(PI * seen / 1.5)
		for side in [-1.0, 1.0]:
			var at := Vector2(W / 2 + side * h * .2, h * .5)
			canvas.draw_set_transform(at, 0, Vector2(1, maxf(.05, open)))
			canvas.draw_circle(Vector2.ZERO, h * .11, Color(.6, 1, .5, .75))
			canvas.draw_set_transform(at, 0, Vector2(.28, maxf(.05, open)))
			canvas.draw_circle(Vector2.ZERO, h * .1, Color(.03, .02, .05, .9))
		canvas.draw_set_transform(Vector2.ZERO)
	# "door", "open": a door swings and the light comes through.
	var door := story.since(["door"], bar)
	if door < 1.8:
		var swing := minf(1, door * 2)
		var at := Vector2(W * .5, h * .9)
		var half := h * .13
		canvas.draw_rect(Rect2(at - Vector2(half, h * .42), Vector2(half * 2, h * .42)), Color(1, .95, .7, .85 * (1 - smoothstep(1.3, 1.8, door))))
		canvas.draw_rect(Rect2(at - Vector2(half, h * .42), Vector2(half * 2 * (1 - swing * .85), h * .42)), Color(.45, .12, .5, 1 - smoothstep(1.3, 1.8, door)))
	# "divide": the room splits down the middle.
	var split := story.since(["divide"], bar)
	if split < 1.0:
		var points := PackedVector2Array()
		for k in 13:
			points.append(Vector2(W / 2 + h * .03 * (1 if k % 2 else -1), h * k / 12.0))
		canvas.draw_polyline(points, Color(1, 1, 1, 1 - split), h * .02 * (1 - split), true)
	# "heartbeat", "heart", "alive": one huge heart beats behind everything that moves.
	var beat := minf(story.since(["heartbeat", "heart"], bar), story.since(["alive"], bar))
	if beat < 1.5:
		var thud: float = exp(-fposmod(stage.beat, 1.0) * 6)
		_heart(canvas, Vector2(W / 2, h * .62), h * (.16 + .07 * thud) * minf(1, beat * 5), Color(1, .15, .4, .55 * (1 - smoothstep(1.0, 1.5, beat))))
	# "go": balls of yarn are let go and sail away.
	var gone := story.since(["go"], bar)
	if gone < 2.0:
		for k in 6:
			var at := Vector2(W * (.12 + .152 * k), h * (.82 - gone * (.45 + .06 * (k % 3))))
			canvas.draw_line(at, at + Vector2(sin(gone * 6 + k) * h * .03, h * .16), Color(1, 1, 1, .7), 2)
			canvas.draw_circle(at, h * .038, CANDY[k % CANDY.size()])
			for n in 3:
				canvas.draw_arc(at, h * .026, k + n * 1.1, k + n * 1.1 + 2.4, 12, Color(1, 1, 1, .7), 2.5, true)
	# "records ... number": two cats haul a crate of records across, setting off well before "number".
	var number := story.coming("number", bar - HAUL)
	if number < INF and _near("records", number):
		var age := bar - (number - HAUL * .5)
		if age >= 0 and age < HAUL:
			_draw_record_cats(canvas, age / HAUL, bar, W, h)
	_draw_dog(canvas, bar, h)

func _near(word: String, bar: float) -> bool:
	var at := story.coming(word, bar - 2)
	return at <= bar + 2

## Two cats walking across the floor with a milk crate of records between them. Nobody says a word.
func _draw_record_cats(canvas: Control, u: float, bar: float, W: float, h: float) -> void:
	var fade := smoothstep(0.0, .04, u) * (1.0 - smoothstep(.95, 1.0, u))
	var cx := lerpf(-h * .5, W + h * .5, u)
	var base_y := h * .99
	var step_ := bar * TAU * 2
	var bob := [absf(sin(step_)) * h * .022, absf(cos(step_)) * h * .022]
	# A spotlight's worth of shade, so that the haulers stand out from the herd.
	for k in 5:
		canvas.draw_set_transform(Vector2(cx, base_y - h * .26), 0.0, Vector2(1.0, .66))
		canvas.draw_circle(Vector2.ZERO, h * (.60 - .045 * k), Color(.05, 0, .12, .17 * fade))
	canvas.draw_set_transform(Vector2.ZERO)
	# The crate, held between them, and in front of each a hauler.
	var wide := h * .56
	var crate_size := Vector2(wide, wide * crate.get_height() / crate.get_width())
	canvas.draw_set_transform(Vector2(cx, base_y - h * .11 - (bob[0] + bob[1]) * .4), .035 * sin(step_))
	canvas.draw_texture_rect(crate, Rect2(Vector2(-crate_size.x * .5, -crate_size.y), crate_size), false, Color(1, 1, 1, fade))
	for k in 2:
		var picture: Texture2D = _picture("trot", k)
		var size := Vector2(picture.get_width(), picture.get_height()) * (h * .36 / picture.get_height())
		canvas.draw_set_transform(Vector2(cx + h * (-.33 if k == 0 else .33), base_y - bob[k]), .07 * sin(step_ + k * PI))
		canvas.draw_texture_rect(picture, Rect2(Vector2(-size.x * .5, -size.y), size), false, Color(1, 1, 1, fade))
	canvas.draw_set_transform(Vector2.ZERO)

## How long the dog has been at it, in beats since "rough" was sung, or -1 when there is no dog.
func _dog_beats(bar: float) -> float:
	var at := story.coming("rough", bar - BARKS / 4.0)
	var beats := (bar - at) * 4.0 if at <= bar else -1.0
	return beats if beats >= 1.0 and beats < BARKS else -1.0

## Where the dog is and how big: it floats across, away into the distance.
func _dog_at(beats: float) -> Array:
	var u := (beats - 1.0) / (BARKS - 1.0)
	var far := 1.0 - pow(1.0 - u, 1.7)
	var wide: float = stage.size.x / stage.size.y
	var at := Vector2(lerpf(wide * .2, wide * .8, u), lerpf(.77, .66, u) + .015 * sin(u * 17.0))
	return [at, lerpf(.44, .05, far), 1.0 - smoothstep(.86, 1.0, u)]

## A dog's head barks on every beat of the echo, getting smaller as the echo fades.
func _draw_dog(canvas: Control, bar: float, h: float) -> void:
	var beats := _dog_beats(bar)
	if beats < 0:
		return
	var placed := _dog_at(beats)
	var at: Vector2 = placed[0] * h
	var tall: float = placed[1] * h
	var fade: float = placed[2]
	var within := fposmod(beats, 1.0)
	var open := sin(PI * clampf(within / .55, 0.0, 1.0))
	var size := Vector2(tall * dog.get_width() / dog.get_height(), tall)
	var tint := Color(1, 1, 1, fade)
	canvas.draw_set_transform(at, .09 * sin(beats * PI * .5), Vector2.ONE * (1.0 + .06 * open))
	canvas.draw_texture_rect(jaw, Rect2(-size / 2 + Vector2(0, tall * (-.17 + .2 * open)), size), false, tint)
	canvas.draw_texture_rect(dog, Rect2(-size / 2, size), false, tint)
	canvas.draw_set_transform(Vector2.ZERO)

func _star(canvas: Control, at: Vector2, r: float, color: Color, points: int, waist: float, turn: float) -> void:
	if r < 1.0 or color.a < .02:
		return
	var shape := PackedVector2Array()
	for k in points * 2:
		var a := turn + PI * k / points
		shape.append(at + Vector2(cos(a), sin(a)) * r * (1.0 if k % 2 == 0 else waist))
	canvas.draw_colored_polygon(shape, color)

func _heart(canvas: Control, at: Vector2, r: float, color: Color) -> void:
	if r < 1.0 or color.a < .02:
		return
	var shape := PackedVector2Array()
	for k in 28:
		var a := TAU * k / 28
		shape.append(at + Vector2(16 * pow(sin(a), 3), -(13 * cos(a) - 5 * cos(2 * a) - 2 * cos(3 * a) - cos(4 * a))) * r / 16)
	canvas.draw_colored_polygon(shape, color)

func _over(canvas: Control) -> void:
	pass
