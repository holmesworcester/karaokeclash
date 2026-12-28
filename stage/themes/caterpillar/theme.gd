extends "res://core/theme.gd"
## A picture book for each singer, of painted tissue paper on white board. Whoever sings eats it.

const Art := preload("res://themes/caterpillar/art.gd")
const Page := preload("res://themes/caterpillar/page.gd")
const SUNG := [Color(1.0, 0.56, 0.52), Color(1.0, 0.74, 0.05), Color(0.42, 0.98, 0.50), Color(0.52, 0.80, 1.0)]
const WHITE := Color(1.0, 0.995, 0.965)
const PLUM := Color(0.16, 0.05, 0.16)

var text := Lyrics.new(face("Grandstander"))
var book: CanvasLayer
var cover: Control
var pages := {}
var soft: GradientTexture2D       ## The shade behind the words.

func _ready() -> void:
	big_face = "PaytoneOne"
	handoffs = false
	Art.open()
	text.gap = 0.15
	soft = GradientTexture2D.new()
	soft.fill = GradientTexture2D.FILL_RADIAL
	soft.fill_from = Vector2(0.5, 0.5)
	soft.fill_to = Vector2(1.0, 0.5)
	soft.gradient = Gradient.new()
	soft.gradient.offsets = PackedFloat32Array([0.0, 0.35, 0.7, 1.0])
	soft.gradient.colors = PackedColorArray([Color.WHITE, Color(1, 1, 1, 0.80), Color(1, 1, 1, 0.25), Color(1, 1, 1, 0)])
	book = CanvasLayer.new()
	book.layer = 1
	add_child(book)
	cover = sheet(5, _cover)
	cover.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	words_on_top()

func arranged() -> void:
	for i in pages.keys():
		if not rects.has(i):
			pages[i].queue_free()
			pages.erase(i)
	for i in rects:
		if not pages.has(i):
			pages[i] = Page.new(stage, stage.lanes[i], place.bind(i))
			book.add_child(pages[i])
			pages[i].fit(rects[i], _sharp())
		elif Rect2(pages[i].position, pages[i].size) != rects[i]:
			pages[i].fit(rects[i], _sharp())

func _sharp() -> float:
	return [1.0, 1.0, 0.8, 0.65, 0.5][level]

func ease_off(to: int) -> void:
	super(to)
	for i in pages:
		pages[i].fit(rects[i], _sharp())

func new_song() -> void:
	for it in pages.values():
		it.new_song()

func tick(delta: float) -> void:
	for it in pages.values():
		it.tick(delta)
	cover.queue_redraw()

func landed(lane: Lane, mark: Dictionary) -> void:
	var page = pages.get(lane.index)
	if not page or page.night:
		return
	if page.flyer.on:
		page.flyer.cheer()
	elif mark.kind < 3:
		page.walker.eat(mark)
	elif page.walker.full() and lane.state == Lane.SING:
		page.flyer.begin()

# --- Words.

func _box(i: int) -> Rect2:
	var r: Rect2 = rects[i]
	return Rect2(r.position + r.size * Vector2(0.045, 0.045), r.size * Vector2(0.91, 0.555))

func _most(i: int) -> int:
	return int(minf(rects[i].size.y * 0.135, rects[i].size.x * 0.062))

## Where a line lies in its window, in window heights.
func place(line: Dictionary, i: int) -> Rect2:
	var box := _box(i)
	var lay := text.lay_out(line, stage.lanes[i], box, _most(i))
	var half := Vector2(lay.width / 2 + 0.2 * lay.px, lay.height / 2)
	var mid := text.top_of(line, stage.lanes[i], box, lay, _most(i)) + Vector2(0, half.y)
	return Rect2((mid - half - rects[i].position) / rects[i].size.y, half * 2 / rects[i].size.y)

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return _box(i).get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var r: Rect2 = rects[i]
	var ink: Color = Page.INK[i]
	var most := _most(i)
	for line in lane.shown:       # One soft cloud. It ends inside the window.
		var lay := text.lay_out(line, lane, _box(i), most)
		var mid := text.top_of(line, lane, _box(i), lay, most) + Vector2(0, lay.height / 2)
		var half := Vector2(minf(lay.width * 0.62 + lay.px, r.size.x / 2), lay.height * 0.5 + lay.px * 0.62)
		canvas.draw_texture_rect(soft, Rect2(mid - half, half * 2), false, Color(ink, 0.62 * alpha * Lyrics.presence(line, lane, stage)))
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		return {base = WHITE, lit = SUNG[i] if pair.is_empty() else pair[1], rim = ink, edge = 0.25, shade = ink, drop = Vector2(0.03, 0.055), pop = 0.05, lift = 0.07}
	text.read(canvas, lane, stage, _box(i), most, look, alpha)

# --- The title is the cover of the book, bitten here and there, with everybody who sings today on it.

func _cover(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var tall: float = stage.size.y
	var mid: Vector2 = stage.size / 2 + Vector2(0, tall * 1.0 * pow(1.0 - card, 2.5))
	var half := Vector2(minf(0.80 * tall, stage.size.x * 0.45), 0.36 * tall)
	var turn := -0.012
	canvas.draw_set_transform(mid + Vector2(0.012, 0.018) * tall, turn)
	canvas.draw_rect(Rect2(-half, half * 2), Color(0.05, 0.02, 0.05, 0.45))
	canvas.draw_set_transform(mid, turn)
	canvas.draw_rect(Rect2(-half, half * 2), Color(1, 0.99, 0.962))
	var patches := Art.picture("patchwork")
	canvas.draw_texture_rect_region(patches, Rect2(-half, Vector2(0.075 * tall, half.y * 2)), Rect2(40, 0, 75, 720))
	var panel := Rect2(-half + Vector2(0.095, 0.022) * tall, Vector2(half.x * 2 - 0.117 * tall, half.y + 0.075 * tall))
	for i in rects:                         # Painted in everybody's paper, each over their own window.
		var part := panel.intersection(Rect2(rects[i].position - mid, rects[i].size))
		if part.has_area():
			canvas.draw_texture_rect_region(Art.picture(Page.WHO[i] + "-sheet"), part, Rect2((part.position - panel.position) / panel.size * Vector2(1600, 900), part.size / panel.size * Vector2(1600, 900)))
	var lines := _broken(stage.song.title)
	var room := 0.27 / lines.size()
	for n in lines.size():
		var px := int(minf(room * 0.92 * tall, 100 * (half.x * 1.70) / maxf(1.0, text.width(lines[n], 100))))
		text.say(canvas, lines[n], mid + Vector2(0.035, -0.170 + room * (n - (lines.size() - 1) / 2.0)) * tall, px, WHITE, PLUM, int(px * 0.24), Vector2.ONE, turn)
	if stage.song.artist:
		var small := int(minf(0.06 * tall, 100 * half.x * 1.5 / maxf(1.0, text.width(stage.song.artist, 100))))
		text.say(canvas, stage.song.artist, mid + Vector2(0.035, 0.022) * tall, small, WHITE, PLUM, int(small * 0.24), Vector2.ONE, turn)
	var beat: float = stage.beat if stage.rate > 0 else stage.clock * 1.9
	var many: int = 13
	for k in range(many - 1, -1, -1):       # One long one, in the colors of everybody.
		var who: String = Page.WHO[stage.cast[(k / 2) % stage.cast.size()]]
		var x := 0.44 - k * 0.078
		var wave := sin(TAU * (beat / 2 + k / 6.0))
		var at := mid + Vector2(x, 0.232 - 0.022 * maxf(0, wave)).rotated(turn) * tall
		Art.put(canvas, "%s-ring%d" % [who, k % 6], Transform2D(0.06 * wave, Vector2(1.0 + 0.10 * wave, 1.0 - 0.07 * wave) * tall * 0.00048, 0, at))
	var lead = pages[stage.cast[0]].walker
	lead.face(canvas, mid + Vector2(0.525, 0.205 + 0.008 * sin(PI * beat)) * tall, 0.05 * sin(PI * beat / 2), tall * 0.00058, 1.0, false)

## A long title in two rows of about the same length.
func _broken(title: String) -> Array[String]:
	var best := -1
	for k in title.length():
		if title[k] == " " and (best < 0 or absi(2 * k - title.length()) < absi(2 * best - title.length())):
			best = k
	if title.length() < 16 or best < 0:
		return [title]
	return [title.left(best), title.substr(best + 1)]
