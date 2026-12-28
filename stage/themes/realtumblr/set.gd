extends "res://themes/realtumblr/post.gd"
## A GIF set: equal, wide GIFs under each other with a thin gap. Each line of the song is the caption of one.

const Gif := preload("res://themes/realtumblr/gif.gd")
const Scenes := preload("res://themes/realtumblr/scenes.gd")
const GAP := 10.0
const STEPS := 6.0         ## A picture that loads comes in so many pieces.

var gifs := []             ## From the top down.
var tall := 72.0           ## One of them.
var bare := false          ## Without tags, where a window has no room for them.
var count := 0             ## On the back of the portrait, or 0.
var loud := 0.0
var _was := []             ## The GIFs that these load over,
var _load := 9.0           ## and seconds since that began.
var _beaten := 9.0         ## Seconds since the heart was last pressed,
var _strong := 0.0         ## and how hard.

func _init(tall_: float, sharp_: float, tone_: Color) -> void:
	tall = tall_
	sharp = sharp_
	tone = tone_

## Another scene in the same frame, with its owner, tags and notes.
func open(scene: String, gifs_: Array, seed_: int) -> void:
	gifs = gifs_
	for r in gifs.size():
		gifs[r].open(scene, [0, 1].map(func(k): return posmod(seed_ + 2 * r + k, Scenes.ALL[scene].size())))
	who = Copy.SETS[scene][0]
	from = posmod(seed_ * 5 + 3, Copy.BLOGS.size())
	from = from if from != who else (from + 1) % Copy.BLOGS.size()
	source = Copy.BLOGS[posmod(seed_ * 7 + 1, Copy.BLOGS.size())]
	source = "" if source in [Copy.BLOGS[who], Copy.BLOGS[from]] else source
	tags = [] if bare else Copy.SETS[scene][1][posmod(seed_, Copy.SETS[scene][1].size())].duplicate()
	notes = 1200 + posmod(seed_ * 7919, 48000)
	_liked = false
	_shared = false
	fit()

func load_over(scene: String, gifs_: Array, seed_: int) -> void:
	_was = gifs
	_load = 0.0
	open(scene, gifs_, seed_)

## Other photographs for this GIF: those that the rest of the set does not show, and first of them one that is new here.
func cut(r: int) -> void:
	var many: int = Scenes.ALL[gifs[r].kind].size()
	var last: int = gifs[r].shots[1]
	var worn := range(many).map(func(n): return posmod(n - last, many))
	for it in gifs:
		for n in it.shots:
			worn[n] += many * (1 if it == gifs[r] else 2)
	var best := range(many)
	best.sort_custom(func(a, b): return worn[a] < worn[b])
	gifs[r].cut(best.slice(0, 2))

func strip(r: int) -> Rect2:
	return Rect2(LEFT, HEAD + r * (tall + GAP), WIDE, tall)

func press(much: float, many: int) -> void:
	notes += many
	_liked = true
	_beaten = 0.0
	_strong = much

func share() -> void:
	_shared = true

## One more tag, by somebody who was moved.
func add(tag: String) -> void:
	if not bare and tags.size() < 7 and not tag in tags:
		tags.append(tag)

func step(delta: float, count_: int, loud_: float) -> void:
	if _beaten < 0.6 or _load < 0.6 or count != count_ or absf(loud - loud_) > 0.03:
		queue_redraw()
	_beaten += delta
	_load += delta
	count = count_
	loud = loud_

func _inside(c: CanvasItem, y: float) -> float:
	for r in gifs.size():
		if not c:
			break
		var at := strip(r)
		c.draw_texture_rect(gifs[r].get_texture(), at, false)
		var here := clampf(floorf((_load - 0.07 * r) / 0.25 * STEPS) / STEPS, 0, 1)
		if here < 1 and r < _was.size():
			var old: Texture2D = _was[r].get_texture()
			var rest := Rect2(0, here, 1, 1 - here)
			c.draw_texture_rect_region(old, Rect2(at.position + rest.position * at.size, rest.size * at.size), Rect2(rest.position * old.get_size(), rest.size * old.get_size()))
		Kit.write(c, Copy.BLOGS[who], at.position + Vector2(5, 11), 9, Color(1, 1, 1, 0.42), sharp, "plain")
	return y + gifs.size() * (tall + GAP) - GAP

## Before a turn the portrait counts. An animated one could.
func _portrait(at: Rect2) -> void:
	if not count:
		super(at.grow(roundf(3.0 * loud)))
		return
	draw_style_box(Kit.box(tone.darkened(0.25), 5), at)
	Kit.write(self, str(count), at.get_center() + Vector2(0, 20), 56, Color.WHITE, sharp, "bold", HORIZONTAL_ALIGNMENT_CENTER)

func _foot(y: float, _kick := 0.0) -> void:
	super(y, _strong * exp(-_beaten * 8.0) if _beaten < 0.6 else 0.0)
