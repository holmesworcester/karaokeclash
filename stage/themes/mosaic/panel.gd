extends Control
## One singer's floor: the ground and its border, the sea, the dolphins and the emblem that turns into a mask.

const Stones := preload("res://themes/mosaic/stones.gd")
const Ground := preload("res://themes/mosaic/ground.gd")
const Poses := preload("res://themes/mosaic/poses.gd")
const Breath := preload("res://themes/mosaic/breath.gd")
const Lane := preload("res://core/lane.gd")
const MASKS := ["comic", "reveller", "elder", "heroine"]
const BEASTS := ["panther", "owl", "octopus", "dolphin", "horse"]
const DIGITS := ["", "one", "two", "three", "four"]
const NOTICE := 5.0        ## Bars before a turn at which the stones start to gather into a mask.
const LEAP := 1.15         ## Seconds in the air.
const WIDE := 2.6           ## A window this many times as wide as it is high has room for chariots.
const SCENE := 32          ## Beats until all four resting floors turn to their next picture.

var stage: Node
var lane: Lane
var own: Color
var under := ColorRect.new()
var ground: Ground
var emblem: Stones
var laurel: Stones
var sea: Stones
var breath: Breath
var counts: Array[Stones] = []
var fish: Array[Stones] = []
var chariots: Array[Stones] = []
var leaps := []            ## For each dolphin: [age, side, height], or [] while it is under water.
var beast := 0
var words := 0.0           ## Whether there are words up. The stones behind them go dull.
var low := 0.0             ## 0 with an animal in the middle of the floor, 1 with the mask under the words.
var masked := false
var open_ := 0.0
var high := 0.0
var hit := 0.0
var proud := 0.0           ## A finished line turns the laurel to gold.
var grown := 0.0
var warm := 0.0            ## How far the ground has turned its bright side up.
var reach := 0.0           ## From the middle to the end of the longest line that is up.
var gaze := 0.0            ## The eyes follow the light through the words: -1 left, 1 right.
var fill := 0.0
var steps := 0
var stepped := false
var rings := []            ## Gold rings that run out from the mask: [age, strength, width].
var side := 1
var told := -1             ## The number on the round stones.

func _init(stage_: Node, lane_: Lane, beast_: int) -> void:
	stage = stage_
	lane = lane_
	own = lane.color
	beast = beast_
	clip_contents = true
	mouse_filter = MOUSE_FILTER_IGNORE

func tone(v: float, white := 0.0) -> Color:
	# Dark gold would look brown, so gold is never as dark as the others.
	var lift := 1.0 + 1.7 * maxf(0.0, own.g - own.b) * own.r * (1.0 - v)
	return (own * minf(1.0, v * lift)).lerp(Color.WHITE, white)

func _tones() -> PackedVector3Array:
	var result := PackedVector3Array()
	for c in [tone(0.09), Color("1c181c"), Color("f8efdb"), Color("e8d4ac"), Color("d2a878"), Color("b65634"), Color("68322a"), Color("cf9030"), Color("fbd062"),
			Color("34363f"), Color("6c7078"), Color("b2b4b4"), tone(0.40), tone(0.80), tone(1.0, 0.22), tone(1.0, 0.58), tone(0.20), Color("345e2e"), Color("7ea348"), Color("dc8a64")]:
		result.append(Vector3(c.r, c.g, c.b))
	return result

func tall() -> float:
	return size.y

func open_floor(rect: Rect2, whole: bool) -> void:
	position = rect.position
	size = rect.size
	var tones := _tones()
	under.color = tone(0.11)
	under.size = size
	add_child(under)
	ground = Ground.new(size.x / size.y, whole)
	ground.scale = Vector2.ONE * tall()
	for pair in [["rest_", tone(0.27)], ["deep", tone(0.38)], ["near_", tone(0.80)], ["line_", tone(0.66)], ["hot", tone(1.0, 0.18)], ["pale", tone(1.0, 0.68)], ["dark", tone(0.16)]]:
		ground.put(pair[0], Vector3(pair[1].r, pair[1].g, pair[1].b))
	# The lit words are gold as well, so the gold floor is darker behind them.
	ground.put("shade", 0.34 * clampf(2.0 * (own.g - own.b) * own.r, 0, 1))
	add_child(ground)
	for k in 3:
		fish.append(_pool(tones, Stones.count_of("leaper")))
		leaps.append([])
	if size.x > WIDE * tall():
		for k in 2:
			chariots.append(_pool(tones, Stones.count_of("chariot")))
			chariots[k].become("chariot", 0)
	var curl := Stones.count_of("wave")
	sea = _pool(tones, curl, ceili(size.x / _wave()) + 3)
	sea.become("wave", 0)
	laurel = _pool(tones, Stones.count_of("laurel"))
	laurel.become("laurel", 0)
	emblem = _pool(tones)
	var bright := []
	for c in [tone(1.0, 0.3), tone(1.0, 0.65), Color("ffd66e"), tone(0.9)]:
		bright.append(Vector3(c.r, c.g, c.b))
	breath = Breath.new(bright)
	add_child(breath)
	for k in 2:
		var stone := _pool(tones, 640)
		stone.put("hop", 0.10)
		counts.append(stone)
	var dull := tone(0.30)
	for it in get_children():
		if it is MultiMeshInstance2D and it != ground:
			it.put("dim", Vector3(dull.r, dull.g, dull.b))
	masked = _due()
	warm = 1.0 if masked else 0.0
	low = warm
	words = 1.0 if _words_up() else 0.0
	emblem.become(MASKS[lane.index] if masked else BEASTS[beast], 0)

func _pool(tones: PackedVector3Array, many := Stones.ROOM, tiles := 1) -> Stones:
	var pool := Stones.new(tones, many, tiles)
	pool.visible = false
	add_child(pool)
	return pool

func _wave() -> float:
	return tall() * 0.17

func _due() -> bool:
	return lane.state == Lane.SING or (lane.line and lane.to_go < NOTICE)

func _words_up() -> bool:
	return lane.line and stage.bar > lane.line.at - 0.7 and stage.bar < lane.line.until

## The middle of the emblem, and how long a unit of it is.
func heart() -> Vector2:
	return Vector2(size.x / 2, tall() * lerpf(0.50 + 0.07 * words, 0.745, low))

func unit() -> float:
	return tall() * lerpf(0.66, 0.60, low)

func on_beat(beat: int) -> void:
	stepped = lane.heat > 0.2 or beat % 2 == 0
	if stepped:
		steps += 1
	if _due() != masked or (not masked and beat % SCENE == 0):
		_turn()

## The stones come up and lie down again as whatever the floor should show now.
func _turn() -> void:
	masked = _due()
	if not masked:
		beast = (beast + 1) % BEASTS.size()
	emblem.become(MASKS[lane.index] if masked else BEASTS[beast])

func landed(mark: Dictionary) -> void:
	hit = 1.0
	_ring(0.45 + 0.18 * mark.grade, 0.030 + 0.012 * mark.grade)
	if not masked:
		return
	breath.burst()
	match mark.kind:
		0, 2:
			_leap(0.75 + 0.12 * mark.grade)
		3:
			proud = 1.0
			_ring(1.3, 0.10)
			_leap(1.1)
			_leap(1.1)

func _ring(strong: float, wide: float) -> void:
	rings.push_front([0.0, strong, wide])
	rings.resize(mini(rings.size(), 3))

func _leap(far_up: float) -> void:
	if told > 0:
		return  # The count stones stand there now.
	if stage.theme.level >= 3:
		return
	for k in leaps.size():
		if leaps[k].is_empty():
			side = -side
			leaps[k] = [0.0, side, far_up]
			fish[k].become("leaper", 0)
			fish[k].visible = true
			return

func step(delta: float) -> void:
	if stage.rate <= 0 and _due() != masked:
		_turn()
	words = move_toward(words, 1.0 if _words_up() else 0.0, delta / 0.5)
	low = move_toward(low, 1.0 if masked else 0.0, delta / 1.0)
	warm = move_toward(warm, 1.0 if masked else 0.0, delta / 1.6)
	hit *= exp(-delta * 6)
	proud = maxf(0, proud - delta / 2.6)
	var singing: bool = lane.state == Lane.SING
	var voice: float = clampf(lane.voice.get("voice", 0.0) * 1.15, 0, 1) if singing else 0.0
	open_ = lerpf(open_, maxf(voice, _word() * 0.45), 1.0 - exp(-delta * 22))
	var pitch: float = lane.voice.get("pitch", -1.0)
	high = lerpf(high, clampf((pitch - 55) / 10.0, -0.6, 1.2) if singing and pitch > 0 else 0.0, 1.0 - exp(-delta * 7))
	_floor(delta, voice)
	_sea(delta)
	_race()
	_emblem(delta)
	_count(delta)
	breath.step(delta, stage.clock, maxf(voice, _word() * 0.5) if singing else 0.0)
	breath.position = emblem.position + Vector2(0, 0.235 * unit())
	breath.scale = Vector2.ONE * tall()
	breath.put("words", words)
	breath.put("mouth_y", breath.position.y / tall())
	_shade(sea)
	for it in fish + chariots + counts:
		_shade(it)
	for it in chariots:
		it.put("words", words * smoothstep(0.0, 0.2, reach / tall() - 1.15))
	for it in counts:
		it.put("words", words)
	_shade(emblem)
	emblem.put("words", words)
	_shade(laurel)

## Tell some stones where they are in the window, so that those behind the words go dull.
func _shade(it: Stones) -> void:
	it.put("words", words)
	it.put("place", Vector3(it.position.x, it.position.y, it.scale.y) / tall())

## Whether a word is being sung now, so the mask sings along with somebody who is shy.
func _word() -> float:
	if lane.line:
		for word in lane.line.words:
			if stage.bar >= word.from and stage.bar < word.to:
				return 0.7 + 0.3 * exp(-(stage.bar - word.from) / stage.tempo * 8)
	return 0.0

func _floor(delta: float, voice: float) -> void:
	var since: float = fposmod(stage.beat, 1.0) / (4 * stage.tempo)
	var strong: float = (0.6 + 0.4 * lane.heat) * exp(-since * 2.0) if stage.rate > 0 else 0.0
	if lane.heat < 0.3 and int(floorf(stage.beat)) % 2 == 1:
		strong *= 0.2
	for it in rings:
		it[0] += delta
	var gold := []
	for k in 3:
		var it: Array = rings[k] if k < rings.size() else [9.0, 0.0, 0.03]
		gold.append(Vector4(0.16 + it[0] * 1.15, it[2], clampf(it[1] * (1.25 - it[0] * 1.1), 0, 1), 0))
	var n: int = lane.line.beats.size() if lane.line else 0
	var want := 0.0
	if lane.count > 0 and n > 0:
		want = (n - lane.count + 1.0 - pow(1.0 - lane.into, 3)) / n * 1.12
	elif lane.since_entry(stage.bar, stage.rate) >= 0 and lane.since_entry(stage.bar, stage.rate) < 0.45:
		want = 1.3
	fill = maxf(want, fill - delta * 1.6)
	var ease := ease(clampf(since / 0.24, 0, 1), 0.4)
	for pair in [["t", stage.clock], ["heat", lane.heat], ["warm", warm], ["ring", 0.10 + since * 1.7], ["beat_", strong], ["voice", voice], ["free", 1.0 - words], ["fill", fill],
			["lit", clampf((lane.heat - 0.8) * 5, 0, 1) * (0.55 + 0.45 * stage.pulse)], ["run", stage.bar * 0.5], ["step_", steps], ["step_go", ease if stepped else 1.0], ["gold", gold]]:
		ground.put(pair[0], pair[1])
	var lamp := lerpf(-0.4, size.x / size.y * 0.8 + 1.0, fposmod(stage.clock / 7.0 + lane.index * 0.25, 1.0))
	ground.put("lamp", lamp)
	var there := heart() / tall()
	emblem.put("lamp", Vector4(0.8, 0.6, (lamp - there.x * 0.8 - there.y * 0.6) * tall() / unit(), 0.16 * tall() / unit()))
	for it in [emblem, laurel]:
		it.put("ring", (0.10 + since * 1.7) * tall() / unit())
		it.put("beat_", strong)

func _sea(delta: float) -> void:
	# A surge on each beat, and a pull back before the next one.
	var into := fposmod(stage.beat, 1.0)
	var run: float = floorf(stage.beat) + 1.0 - pow(1.0 - into, 2.6)
	var swell := sin(stage.beat * PI / 2)
	var wave := _wave()
	sea.scale = Vector2.ONE * wave
	sea.position = Vector2(fposmod(run * 0.25, 1.0) * wave - wave, tall() - wave * (0.46 + 0.05 * swell + 0.10 * hit))
	sea.put("t", stage.clock)
	sea.put("glow", 0.5 * hit + 0.4 * lane.heat * stage.pulse)
	for k in fish.size():
		if leaps[k].is_empty():
			continue
		leaps[k][0] += delta
		var u: float = leaps[k][0] / LEAP
		if u >= 1.0:
			leaps[k] = []
			fish[k].visible = false
			continue
		# From beside the mask, up behind the words and down again at the edge of the floor, or before the chariots.
		var from: float = 0.36 * tall()
		var far: float = minf(size.x / 2, 0.92 * tall()) - from - 0.10 * tall()
		var way: int = leaps[k][1]
		var high_: float = leaps[k][2] * 0.62 * tall()
		fish[k].position = Vector2(size.x / 2 + way * (from + far * u), tall() * 1.12 - high_ * 4 * u * (1 - u))
		# The drawing looks left and is already bent like a leap.
		var lean := atan2(-high_ * 4 * (1 - 2 * u), far)
		fish[k].rotation = way * lean * 0.9
		fish[k].scale = Vector2(-way, 1) * tall() * 0.34
		fish[k].put("t", stage.clock)
		fish[k].pose(Poses.rig.bind(_mood(u * 4.0)))

## In a wide window two chariots race through the surf toward the mask, and jump when a line is finished.
func _race() -> void:
	var pull: float = 0.035 * sin(stage.beat * PI / 2) * (0.3 + 0.7 * lane.heat)
	var jump := sin(PI * clampf((1.0 - proud) * 3.0, 0, 1)) * float(proud > 0)
	var bound: float = 0.022 * absf(sin(stage.beat * PI)) * (0.3 + 0.7 * lane.heat)
	for k in chariots.size():
		var way := 2 * k - 1
		var it := chariots[k]
		it.position = Vector2(size.x / 2 + way * tall() * (1.23 - pull), tall() * (0.725 - bound - 0.13 * jump))
		it.rotation = way * 0.16 * jump
		it.scale = Vector2(way, 1) * tall() * 0.32 * (1.0 + 0.03 * hit)
		it.put("t", stage.clock)
		it.put("glow", 0.35 * hit + 0.3 * proud)
		it.pose(Poses.rig.bind(_mood(stage.beat)))

func _mood(beat: float) -> Dictionary:
	var wink := fposmod(stage.clock + lane.index * 1.3, 4.1)
	return {beat = beat, bar = stage.bar, open = lerpf(0.30, 1.0, open_), high = high, cheer = maxf(lane.cheer, proud), gaze = gaze, heat = lane.heat, hit = hit,
		blink = smoothstep(0.0, 0.07, wink) * (1.0 - smoothstep(0.09, 0.2, wink))}

func _emblem(delta: float) -> void:
	emblem.step(delta)
	var bob := sin(stage.bar * PI)
	var nod: float = stage.pulse * lane.heat
	var name_: String = Stones.names[emblem.next]
	var drift := Vector2.ZERO
	if name_ == "dolphin":
		drift = Vector2(0.10 * sin(stage.bar * PI / 2), -0.07 * absf(sin(stage.beat * PI / 4)))
	elif name_ == "panther" or name_ == "octopus":
		drift = Vector2(0.05 * sin(stage.bar * PI / 2), 0.02 * bob)
	emblem.position = heart() + drift * unit() + Vector2(0, 0.024 * nod * unit())
	emblem.scale = Vector2.ONE * unit() * (1.0 + 0.04 * nod + 0.05 * hit)
	emblem.rotation = 0.05 * bob * (lane.heat if masked else 0.5)
	emblem.put("t", stage.clock)
	emblem.put("glow", 0.35 * hit + 0.3 * proud)
	emblem.pose(Poses.rig.bind(_mood(stage.beat)))
	grown = lerpf(grown, clampf(lane.streak / 14.0, 0.12, 1.1) if masked and emblem.go >= 1.0 else 0.0, 1.0 - exp(-delta * 5))
	laurel.visible = grown > 0.02
	laurel.position = heart()
	laurel.scale = Vector2.ONE * unit() * (1.0 + 0.05 * hit)
	laurel.put("t", stage.clock)
	laurel.put("grown", grown)
	laurel.put("gold", smoothstep(0.0, 0.35, proud))

## Two round stones turn over to the next number on each beat, and burst when it is time to sing.
func _count(delta: float) -> void:
	var now: int = lane.count if stage.rate > 0 else 0
	if now != told:
		for stone in counts:
			stone.put("hop", 0.04 if now > 0 else 0.9)
			stone.become(DIGITS[clampi(now, 0, 4)], 0.11 if now > 0 else 0.5)
		if told == 1 and now == 0:
			_ring(1.5, 0.14)
		told = now
	var off := minf(0.70 * tall(), size.x / 2 - 0.285 * tall())
	var at := Vector2(off, 0.775 * tall())
	var big := 0.33
	for k in 2:
		counts[k].step(delta)
		counts[k].position = Vector2(size.x / 2 + (2 * k - 1) * at.x, at.y)
		counts[k].scale = Vector2.ONE * tall() * big * (1.0 + 0.16 * exp(-lane.into * 7) * float(now > 0))
		counts[k].put("t", stage.clock)
