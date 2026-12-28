extends "res://core/theme.gd"
## A ballroom for old computers. In every window two big ones dance side by side on a polished
## floor, against paper in the mic's color, and sing with their lids. One sleeps there alone while
## nobody sings.

const Light := preload("res://themes/oldtech/light.gd")
const Floor := preload("res://themes/oldtech/floor.gd")
const Dancer := preload("res://themes/oldtech/dancer.gd")
const Models := preload("res://themes/oldtech/models.gd")
const Labels := preload("res://themes/oldtech/labels.gd")
const Live := preload("res://themes/oldtech/live.gd")
const M := Models
const DEPTH := 22.0
const ENDS := 0.19           ## How large they are in a long window, of its height.
## Who dances with whom.
const PAIRS := [
	[[M.PEMBLE, 0], [M.PEMBLE, 1]],
	[[M.BRISK, 0], [M.BRISK, 1]],
	[[M.LODESTAR, 0], [M.PORTMANTEAU, 0]],
	[[M.PIPKIN, 0], [M.PIPKIN, 1]],
	[[M.PORTMANTEAU, 1], [M.TELLER, 0]],
	[[M.TUPPENCE, 0], [M.TUPPENCE, 1]],
	[[M.TICKER, 0], [M.PEMBLE, 1]],
	[[M.SPOOLIE, 1], [M.PEMBLE, 0]],
	[[M.LODESTAR, 1], [M.LODESTAR, 0]],
	[[M.PAGER, 1], [M.PAGER, 0]],
	[[M.BRISK, 1], [M.TICKER, 1]],
	[[M.LODESTAR, 0], [M.MODEM, 0]],
]

var text := Lyrics.new(face("SairaSemiCondensed"))
var back: ShaderMaterial
var world: Node3D
var live: Live
var sheet_: ImageTexture            ## What is printed on the machines.
var floors := {}                    ## Lane -> Floor.
var over: Control
var clouds := {}                    ## Lane -> [the box of its words, how dark it is behind them].
var asleep := [1.0, 1.0, 1.0, 1.0]  ## 1 while a window has no words and one machine has it to itself.
var act := [0, 0, 0, 0]
var joy := [1.0, 1.0, 1.0, 1.0]     ## 0 to 1 after a good line, then it stays at 1.
var fit := [1.0, 1.0, 1.0, 1.0]     ## Smaller where a tall one would not fit.
var side := [0, 0, 0, 0]            ## Who hops next.
var began := [false, false, false, false]

func _ready() -> void:
	big_face = "SairaSemiCondensed"
	own = 0.0  # The paper below is in their colors already.
	text.gap = 0.12
	back = backdrop("""shader_type canvas_item;
uniform vec4 pool[4]; uniform vec4 cloud[4]; uniform float veil[4]; uniform float t; uniform float lines;
""" + Light.CLOUD + """
float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void fragment() {
	vec2 at = UV / own_px;
	vec3 seen = vec3(0.);
	for (int k = 0; k < own_count; k++) {
		vec2 f = (at - own_rect[k].xy) / own_rect[k].zw;
		if (f.x < 0. || f.y < 0. || f.x >= 1. || f.y >= 1.) continue;
		vec3 tone = own_tone[k];
		float heat = own_heat[k];
		vec2 q = (at - pool[k].xy) / own_rect[k].w;
		// Paper that rolls down the wall and out over the floor.
		float wall = smoothstep(-.75, .1, q.y);
		seen = mix(tone * .34, tone * .74, wall);
		float d = length(q * vec2(.72, 1.) - vec2(0., -.10));
		seen += mix(tone, vec3(1.), .30) * exp(-d * d * 7.) * (.26 + .20 * heat);
		// A window throws its light on the paper, slats and all, and the sun moves slowly.
		vec2 w = q - vec2(.42 * sin(t * .05 + float(k) * 1.3), -.42);
		w = vec2(w.x + w.y * .55, w.y);
		float slat = smoothstep(.0, .16, abs(fract(w.y * 5.2) - .5) - .10);
		vec2 edge = smoothstep(vec2(.02), vec2(-.06), abs(w) - vec2(.62, .44));
		seen += mix(tone, vec3(1.), .2) * edge.x * edge.y * slat * .085;
		float floor_ = smoothstep(.0, .5, q.y);
		seen *= 1. - .45 * floor_;
		vec2 e = abs(f - .5) * 2.;
		seen *= 1. - .30 * pow(e.x, 4.) - .22 * pow(e.y, 6.);
		seen *= clear(at * lines, cloud[k], veil[k]);
		break;
	}
	COLOR = vec4(seen + (grain(at) - .5) / 90., 1.);
}""")
	world = flat_world(0, DEPTH)
	live = Live.new(stage, face("Silkscreen"))
	add_child(live)
	var labels := Labels.new(self)
	labels.printed.connect(_printed)
	add_child(labels)
	for pair in PAIRS:  # Built now, so that none is built in the middle of a song.
		for who in pair:
			Models.design(who[0], who[1])
	over = sheet(5, _over)
	words_on_top()

func _printed(what: ImageTexture) -> void:
	sheet_ = what
	for it in floors.values():
		it.print_on(sheet_)

## Mirror images are for large windows, and they are the first to go.
func _fine() -> bool:
	return level < 2 and rects.size() < 3

func ease_off(to: int) -> void:
	super(to)
	for it in floors.values():
		it.fine(_fine())

func arranged() -> void:
	for i in floors.keys():
		if not rects.has(i) or floors[i].tone != stage.lanes[i].color:
			floors[i].queue_free()
			floors.erase(i)
	for i in rects:
		if not floors.has(i):
			floors[i] = Floor.new(stage.lanes[i].color, i, live)
			world.add_child(floors[i])
			if sheet_:
				floors[i].print_on(sheet_)
		floors[i].fine(_fine())
		_cast(i)

func new_song() -> void:
	var first := int(hash01(stage.song.id) * PAIRS.size())
	for i in 4:
		act[i] = first + i * 3
	for i in floors:
		_cast(i)

## Who is on the floor of a window now.
func _cast(i: int) -> void:
	var pair: Array = PAIRS[act[i] % PAIRS.size()]
	for n in 2:
		floors[i].dancers[n].turn_into(pair[n][0], pair[n][1])

func _wide(i: int) -> bool:
	return rects[i].size.x > rects[i].size.y * 2.5

func tick(delta: float) -> void:
	live.step(delta)
	var lines: float = 1080 / stage.size.y
	var pools := []
	var boxes := []
	var veils := []
	for i in rects:
		var lane = stage.lanes[i]
		var words: bool = not lane.shown.is_empty() or (lane.line and lane.line.at - stage.bar < 0.35)
		asleep[i] = lerpf(asleep[i], 0.0 if words else 1.0, 1 - exp(-delta * (5.0 if words else 2.5)))
		joy[i] = minf(1.0, joy[i] + delta * 1.1)
		if lane.state == Lane.SING and not began[i]:
			for n in 2:
				floors[i].dancers[n].leap(6.0)
				floors[i].dancers[n].burst = 0.0
		began[i] = lane.state == Lane.SING
		_cloud(i, lane, delta)
		var box: Rect2 = clouds[i][0]
		var half := (box.size / 2 * lines - Vector2(70, 50)).max(Vector2.ZERO)
		boxes.append(Vector4(box.get_center().x * lines, box.get_center().y * lines, half.x, half.y))
		veils.append(clouds[i][1])
		floors[i].veil(boxes[-1], veils[-1])
		pools.append(_pose(i, lane, delta))
	while pools.size() < 4:
		pools.append(Vector4.ZERO)
		boxes.append(Vector4.ZERO)
		veils.append(0.0)
	for pair in [["pool", pools], ["cloud", boxes], ["veil", veils], ["lines", lines], ["t", stage.clock]]:
		back.set_shader_parameter(pair[0], pair[1])
	over.queue_redraw()

func _pose(i: int, lane: Lane, delta: float) -> Vector4:
	var it: Floor = floors[i]
	var rect: Rect2 = rects[i]
	var tall: float = rect.size.y / stage.size.y * 10.8
	var nap: float = smoothstep(0.0, 1.0, asleep[i])
	var middle := Vector2(0.5, lerpf(0.72 if _wide(i) else 0.79, 0.66, nap))
	var size := tall * lerpf(ENDS if _wide(i) else 0.185, 0.25, nap)
	var highest := 0.0
	for who in it.dancers.slice(0, 1 if nap > 0.5 and not _wide(i) else 2):
		highest = maxf(highest, who.design.tall * who.design.size)
	fit[i] = lerpf(fit[i], minf(1.0, tall * middle.y / size / highest), 1 - exp(-delta * 5))
	size *= fit[i]
	var roof := clampf(tall * middle.y / size - 3.1, 0.35, 1.2)
	var spots := _ends(rect.size.x / stage.size.y * 5.4 / size, nap, roof) if _wide(i) else _pair(it, nap, roof)
	it.place(at(rect.position + rect.size * middle), size, DEPTH, Vector4(rect.position.x / stage.size.x, rect.position.y / stage.size.y, rect.end.x / stage.size.x, rect.end.y / stage.size.y), spots[2])
	for n in 2:
		it.dancers[n].roof = roof
		it.dancers[n].step(delta, _open(lane, n), _face(lane, n, spots[n][0].x), spots[n][0], spots[n][1], stage.beat)
	var voice := clampf(lane.voice.get("voice", 0.0) * 1.1, 0, 1) if lane.state == Lane.SING else 0.0
	for who in it.dancers:
		who.paper.step(delta, who.design.mouth and lane.state == Lane.SING, voice)
	it.dancers[1].visible = nap < 0.97 or _wide(i)
	it.fly(delta)
	var cheer: float = 1.0 - joy[i]
	var near := clampf(1.0 - lane.to_go / Lane.NOTICE, 0, 1) if lane.state == Lane.READY or lane.state == Lane.COUNT else 0.0
	it.shine(lane.heat, 13.0 * sin(stage.clock * 0.42 + i), stage.beat, {power = clampf(lane.heat * 2.0 + 0.25, 0, 1),
		level = clampf(voice + 0.12, 0, 1) if lane.state == Lane.SING else 0.0, lamp = clampf(lane.heat * 1.5, 0, 1) * (0.45 + 0.55 * voice),
		full = near, joy = cheer if cheer > 0.02 else 0.0,
		ripple = (0.35 + 0.65 * lane.heat) * float(stage.rate > 0) * float(lane.heat > 0.3), typing = 0.8 if lane.state == Lane.READY else 0.0})
	var pool: Vector2 = rect.position + rect.size * middle
	return Vector4(pool.x, pool.y, 0, 0)

## Side by side, one steps forward while the other steps back. With the screen to themselves they
## change places at the end of every phrase, and whoever goes behind hops over. Whoever sleeps has the
## middle. The partner leaps in from outside. Returns [where, how high] for each, and then the floors.
func _pair(it: Floor, nap: float, roof: float) -> Array:
	var sway := 0.45 * sin(PI / 2 * (floorf(stage.beat) + _ease(fposmod(stage.beat, 1.0) / 0.5)))
	var turn := PI * (floorf(stage.bar / 4) + _ease((fposmod(stage.bar, 4.0) - 3.5) / 0.5)) if rects.size() == 1 else 0.0
	var found := []
	for n in 2:
		var side := 1.0 if n == 0 else -1.0
		var way := Vector2(cos(turn) * it.dancers[n].girth(), 1.4 * sin(turn) + sway) * side
		if it.dancers[n].design.mouth:
			way.y -= 0.8  # Room for its paper.
		found.append([way * (1 - nap) + Vector2(9.0 * nap * n, 0), roof * (sin(PI * nap) * n + maxf(0, -sin(turn) * side) * (1 - nap))])
	return found + [PackedVector3Array([Vector3(0, 0, lerpf(4.75, 2.75, nap)), Vector3.ZERO])]

## In a long window each has a floor at its own end, `half` a window from the middle. Every four bars they
## change places behind the words.
func _ends(half: float, nap: float, roof: float) -> Array:
	var far := lerpf(half - 2.7, 3.2, nap)
	var into := clampf((fposmod(stage.bar, 4.0) - 3.5) / 0.5, 0, 1) * float(nap < 0.5)
	var step := floorf(stage.bar / 4) + _ease(into)
	var way := Vector2(cos(PI * step) * far, 1.6 * sin(PI * step))
	var arc := roof * sin(PI * into)
	return [[way * Vector2(-1, 1), arc], [way * Vector2(1, -1), arc], PackedVector3Array([Vector3(-far, 0, 2.6), Vector3(far, 0, 2.6)])]

## How far a lid is open. Asleep it breathes. Before a turn it opens a notch on every beat. Then it is
## the mouth that sings.
func _open(lane: Lane, n: int) -> float:
	match lane.state:
		Lane.REST:
			return 0.62 + 0.30 * sin(stage.clock * 0.7 + n * 2.0)
		Lane.READY:
			return lerpf(0.45, 0.95, clampf(1.0 - (floorf(lane.to_go * 4) / 4 - 1.0) / 3.0, 0, 1))
		Lane.COUNT:
			return 1.0
	var phrase := fposmod(stage.bar, 4.0)
	if phrase > 2.75 and phrase < 2.87:
		return 0.3  # They clap once and spin.
	return 0.76 + 0.24 * clampf(live.past[lane.index][0] * 1.4, 0, 1)

## Where a machine looks: at us, and a little at its partner on the other side. The two mirror each other.
func _face(lane: Lane, n: int, side: float) -> float:
	var way := 1.0 if n == 0 else -1.0
	if lane.state == Lane.REST:
		# It shows its face, swaying a little, and then turns once, quickly.
		var t := fposmod(stage.clock * 0.09 + lane.index * 0.27 + n * 0.33, 1.0)
		return way * (0.4 * sin(2 * TAU * t) + TAU * _ease((t - 0.77) / 0.2))
	var lean := -0.2 * clampf(side, -1, 1)
	if lane.state != Lane.SING:
		return lean
	var spin := TAU * _ease((fposmod(stage.bar, 4.0) - 3.0) / 0.3)
	if floors[lane.index].dancers[n].design.mouth:
		spin = 0.0  # Its paper would sweep the floor.
	return lean + way * (0.2 * cos(PI * stage.bar) + spin)

static func _ease(t: float) -> float:
	t = clampf(t, 0, 1)
	return t * t * (3 - 2 * t)

func on_beat(beat: int) -> void:
	for i in floors:
		var lane = stage.lanes[i]
		if lane.heat > 0.3:
			for n in 2:
				if lane.count > 0 or posmod(beat, 2) == n:  # They hop in turn, and together on the count.
					floors[i].dancers[n].leap(3.6 if lane.count > 0 else 1.8 + 0.8 * lane.heat)
		if beat % 32 == 0 and lane.state == Lane.SING or beat % 32 == 16 and lane.state == Lane.REST:
			act[i] += 1
			_cast(i)

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	if not floors.has(i):
		return
	var it: Floor = floors[i]
	match mark.kind:
		0:
			it.dancers[side[i]].leap(2.4 + 0.7 * mark.grade)
			it.dancers[side[i]].burst = 0.0
			it.pop(side[i], 1, 6.0 + mark.grade)
			side[i] = 1 - side[i]
		1:
			it.pop(side[i], 2, 9.0)
		2:
			for n in 2:
				it.dancers[n].burst = 0.0
				it.dancers[n].leap(4.5, 0, 1 if n == 0 else -1)
		3:
			joy[i] = 0.0
			for n in 2:
				# The better the line, the higher they go: a spin, a somersault, or both.
				var way := 1 if n == 0 else -1
				it.dancers[n].tear()
				it.dancers[n].leap(6.4 + 0.3 * mark.grade, -1 if mark.grade > 1 else 0, way if mark.grade != 2 else 0)
				it.dancers[n].burst = 0.0
				if asleep[i] < 0.5 or n == 0:
					it.pop(n, 3 + 3 * mark.grade, 9.0 + mark.grade)

func _unit(i: int) -> float:
	return minf(rects[i].size.y / 540, rects[i].size.x / 960 * 1.25)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	if rects.size() == 1:
		return Rect2(rect.position + rect.size * Vector2(0.06, 0.045), rect.size * Vector2(0.88, 0.50))
	if _wide(i):
		return Rect2(rect.position + rect.size * Vector2(0.18, 0.05), rect.size * Vector2(0.64, 0.66))
	return Rect2(rect.position + rect.size * Vector2(0.04, 0.03), rect.size * Vector2(0.92, 0.51))

func target(i: int) -> Vector2:
	return _box(i).get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

## The pet runs over to whoever sings next. This layer adds light, so it is a creature of light.
func draw_handoff(canvas: CanvasItem, a: Vector2, b: Vector2, t: float, after: float, from: Color, to: Color) -> void:
	var dot: float = maxf(2, roundf(stage.size.y / 1080 * 7))
	var low: Vector2 = Vector2(0, rects.values()[0].size.y * 0.34)  # Under the words.
	a += low
	b += low
	if after > 0:
		_bits(canvas, b, 8, dot * 22 * (1 - pow(1 - after, 3)), dot * 2 * (1 - after), 0.0, to)
		return
	var hop := absf(sin(3 * PI * t))
	var spot := (a.lerp(b, _ease(t)) - Vector2(0, hop * dot * 9)).snapped(Vector2.ONE * dot)
	var body: Array = Live.PET["cheer" if hop > 0.5 else "sing"]
	for row in body.size():
		for k in 12:
			if body[row][k] == "#":
				canvas.draw_rect(Rect2(spot + Vector2(k - 6, row - 5) * dot, Vector2.ONE * (dot - 1)), from.lerp(to, t).lerp(Color.WHITE, 0.25))

## Squares that fly apart, on a coarse grid as in an old game.
func _bits(canvas: CanvasItem, spot: Vector2, n: int, far: float, half: float, turn: float, tone: Color) -> void:
	for k in n:
		var where := spot + (Vector2.from_angle(turn + TAU * k / n) * far * (1.0 if k % 2 else 0.7)).snapped(Vector2.ONE * maxf(1, half))
		canvas.draw_rect(Rect2(where - Vector2.ONE * half, Vector2.ONE * half * 2), tone)

## Where the cloud behind the words lies. It glides when lines come and go.
func _cloud(i: int, lane: Lane, delta: float) -> void:
	var want := Rect2()
	if not lane.shown.is_empty():
		for seen in text.spots.get(i, {}).values():
			var line := Rect2(seen[1] - Vector2(seen[0].width / 2, 0), Vector2(seen[0].width, seen[0].height))
			want = line if want.size == Vector2.ZERO else want.merge(line)
	if not clouds.has(i):
		clouds[i] = [_box(i), 0.0]
	var it: Array = clouds[i]
	if want.size != Vector2.ZERO:
		it[0] = want if it[1] < 0.02 else Rect2(it[0].position.lerp(want.position, 1 - exp(-delta * 5)), it[0].size.lerp(want.size, 1 - exp(-delta * 5)))
	it[1] = lerpf(it[1], 0.54 * reading(i) if want.size != Vector2.ZERO else 0.0, 1 - exp(-delta * 6))

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		# Far from the paper and far from white: blue turns pale, and gold stays gold.
		var lit := tone.lerp(Color.WHITE, clampf(0.72 - 0.85 * tone.get_luminance(), 0.0, 0.45))
		var dark: Color = lane.color.darkened(0.93)
		return {base = Color.WHITE, lit = lit, rim = dark, edge = 0.28, pop = 0.035, lift = 0.05}
	text.read(canvas, lane, stage, _box(i), int(80 * _unit(i) * (0.94 if rects.size() == 1 else 1.0)), look, alpha)

## Embossed tape from a label maker, cut off by hand at both ends.
func _tape(canvas: CanvasItem, what: String, spot: Vector2, px: int, scale: float, alpha: float, color: Color) -> void:
	var step := px * 0.77
	var half := Vector2(step * what.length() / 2 + px * 0.5, px * 0.72)
	canvas.draw_set_transform(spot, 0, Vector2.ONE * scale)
	var shape := PackedVector2Array([Vector2(-half.x, -half.y), Vector2(half.x, -half.y), Vector2(half.x - px * 0.14, 0), Vector2(half.x, half.y), Vector2(-half.x, half.y), Vector2(-half.x + px * 0.14, 0)])
	canvas.draw_colored_polygon(Transform2D(0, Vector2(0, px * 0.12)) * shape, Color(0, 0, 0, 0.35 * alpha))
	canvas.draw_colored_polygon(shape, Color(0.07, 0.07, 0.08, alpha))
	canvas.draw_rect(Rect2(-half.x + px * 0.1, -half.y + px * 0.08, half.x * 2 - px * 0.2, px * 0.09), Color(1, 1, 1, 0.16 * alpha))
	canvas.draw_set_transform(Vector2.ZERO)
	for k in what.length():
		var here := spot + Vector2((k - what.length() / 2.0 + 0.5) * step, 0) * scale
		text.say(canvas, what[k], here + Vector2(0, px * 0.05), px, Color(0, 0, 0, alpha), Color(0, 0, 0, alpha), int(px * 0.1), Vector2.ONE * scale)
		text.say(canvas, what[k], here, px, Color(color, alpha), Color.TRANSPARENT, 0, Vector2.ONE * scale)

## The name of the machine that sleeps here, on the edge of its floor.
func _name_plate(canvas: Control, i: int, alpha: float) -> void:
	var it: Floor = floors[i]
	var eye: Camera3D = world.get_meta("eye")
	for n in 2 if _wide(i) else 1:
		var who: int = it.dancers[n].kind
		if Labels.NAMES[who]:
			var disc: MeshInstance3D = it.discs[n]
			var spot := eye.unproject_position(it.global_transform * (disc.position + Vector3(0, -0.32, disc.scale.z)))
			_tape(canvas, Labels.NAMES[who], spot, int(it.scale.x * 0.26 * stage.size.y / 10.8), 1.0, alpha, Color(1, 1, 1, 0.9))

func _over(canvas: Control) -> void:
	var card := title_card()
	for i in rects:
		var napping := clampf((asleep[i] - 0.9) * 10, 0, 1) * (1 - card)
		if napping > 0:
			_name_plate(canvas, i, napping)
	if card > 0:
		var u: float = stage.size.y / 1080
		var most: float = stage.size.x * 0.9
		var name_: String = stage.song.title.to_upper()
		var px := int(minf(112 * u, most / (name_.length() * 0.77 + 1)))
		var mid: Vector2 = stage.size * Vector2(0.5, 0.13 if rects.size() == 1 else 0.48)
		_tape(canvas, name_, mid, px, 1.0, card, Color.WHITE)
		if stage.song.artist:
			var by: String = stage.song.artist.to_upper()
			_tape(canvas, by, mid + Vector2(0, px * 1.55), int(minf(54 * u, most / (by.length() * 0.77 + 1))), 1.0, card, Color.WHITE)
