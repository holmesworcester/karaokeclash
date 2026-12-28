extends SubViewport
## Every pin there is, printed once on one large sheet: photo, caption, counts and who pinned it. All
## measures are those of the site in early 2012, in its own points.

const K := 1.5            ## Points of the sheet for one of the page.
const WIDE := 222.0       ## A pin,
const PAD := 15.0         ## the white around its photo, which is also the gutter,
const PIC := 192.0        ## and the photo.
const ACROSS := 9
const INK := Color("211922")
const PALE := Color("8c7e7e")

static var _done := {}    ## The sheet of an earlier visit: {cards, picture}.

var cards: Array[Dictionary] = []   ## Each {at (on the sheet), high, pic, note (caption and counts), post}.
var plain: Font
var bold := FontVariation.new()
var script_: Font
var _photos: ImageTexture
var _spots: Dictionary
var _paper := Control.new()

static func posts() -> Dictionary:
	return JSON.parse_string(FileAccess.get_file_as_string("res://themes/pinterest/posts.json"))

func _init(plain_: Font, fancy: Font) -> void:
	plain = plain_
	script_ = fancy
	bold.base_font = plain
	bold.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): 700}
	disable_3d = true
	transparent_bg = true
	render_target_update_mode = SubViewport.UPDATE_ONCE

## Calls `ready_` with a picture that shrinks well, and before that with a plain one.
func print_(ready_: Callable) -> void:
	if _done:
		cards = _done.cards
		ready_.call(_done.picture)
		return
	var book := posts()
	_spots = book.photos
	_photos = ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://themes/pinterest/photos.webp")))
	var foot := PackedFloat32Array()
	foot.resize(ACROSS)
	for post in book.posts:
		var col := 0
		for n in ACROSS:
			if foot[n] < foot[col]:
				col = n
		var pic := _tall(post)
		var high := _pin(null, post, Vector2.ZERO, pic)
		cards.append({at = Rect2(Vector2(col * (WIDE * K + 4), foot[col]), Vector2(WIDE, high) * K), high = high, pic = pic, note = _note(null, post, Vector2.ZERO, 0), post = post})
		foot[col] += ceilf(high * K) + 4
	var tall := 0.0
	for f in foot:
		tall = maxf(tall, f)
	size = Vector2i(int(ACROSS * (WIDE * K + 4)), int(tall))
	_paper.draw.connect(func() -> void:
		for card in cards:
			_pin(_paper, card.post, card.at.position, card.pic))
	add_child(_paper)
	ready_.call(get_texture())
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	if not is_inside_tree():
		return
	var picture := get_texture().get_image()
	picture.generate_mipmaps()
	_done = {cards = cards, picture = ImageTexture.create_from_image(picture)}
	ready_.call(_done.picture)

func _tall(post: Dictionary) -> float:
	if post.has("poster"):
		return post.tall
	var spot: Array = _spots[post.photo].at
	return roundf(PIC * spot[3] / spot[2])

## One pin with its corner at `at`. Without a canvas it only says how tall it is.
func _pin(canvas: Control, post: Dictionary, at: Vector2, pic: float) -> float:
	var y := PAD
	if canvas:
		canvas.draw_rect(Rect2(at, Vector2(WIDE, _pin(null, post, at, pic)) * K), Color.WHITE)
		var frame := Rect2(at + Vector2(PAD, y) * K, Vector2(PIC, pic) * K)
		if post.has("poster"):
			_poster(canvas, post, frame)
		else:
			var spot: Array = _spots[post.photo].at
			canvas.draw_texture_rect_region(_photos, frame, Rect2(spot[0], spot[1], spot[2], spot[3]))
		if post.has("price"):
			_price(canvas, post.price, frame.position)
	y += pic
	y += _note(canvas, post, at, y)
	y += _convo(canvas, at, y, post.who, [[bold, INK, post.who], [plain, PALE, "onto"], [bold, INK, post.board]])
	for remark in post.get("said", []):
		if canvas:
			canvas.draw_rect(Rect2(at + Vector2(0, y) * K, Vector2(WIDE, 1) * K), Color("d9d4d4"))
		y += _convo(canvas, at, y, remark[0], [[bold, INK, remark[0]], [plain, INK, remark[1]]])
	return y

## The caption and the counts.
func _note(canvas: Control, post: Dictionary, at: Vector2, y: float) -> float:
	var tall := 10.0
	tall += _say(canvas, [[plain, INK, post.text]], at, Vector2(PAD, y + tall), PIC, 13) + 5
	var talk: int = post.get("said", []).size()
	var counts := "%d likes  " % post.likes + ("" if talk == 0 else " 1 comment  " if talk == 1 else " %d comments  " % talk) + " %d repins" % post.repins
	return tall + _say(canvas, [[plain, PALE, counts]], at, Vector2(PAD, y + tall), PIC, 11) + 9

## A grey row: somebody's little picture and what they did.
func _convo(canvas: Control, at: Vector2, y: float, who: String, runs: Array) -> float:
	var tall := maxf(50.0, 20 + _say(null, runs, at, Vector2(PAD + 36, y + 10), PIC - 36, 11))
	if canvas:
		canvas.draw_rect(Rect2(at + Vector2(0, y) * K, Vector2(WIDE, tall) * K), Color("f2f0f0"))
		var face := Rect2(at + Vector2(PAD, y + 10) * K, Vector2(30, 30) * K)
		var names := _spots.keys()
		var spot: Array = _spots[names[absi(who.hash()) % names.size()]].at
		var side: float = minf(spot[2], spot[3]) * 0.5
		canvas.draw_texture_rect_region(_photos, face, Rect2(spot[0] + (spot[2] - side) / 2, spot[1] + (spot[3] - side) / 2, side, side))
		_say(canvas, runs, at, Vector2(PAD + 36, y + 10), PIC - 36, 11)
	return tall

## Words in several faces that wrap as one text.
func _say(canvas: Control, runs: Array, at: Vector2, from: Vector2, wide: float, px: int) -> float:
	var big := int(px * K)
	var x := 0.0
	var row := 0
	var lead := px * 1.28
	for run in runs:
		var font: Font = run[0]
		for word in String(run[2]).split(" "):
			var w := font.get_string_size(word, HORIZONTAL_ALIGNMENT_LEFT, -1, big).x / K
			if x > 0 and x + w > wide:
				x = 0.0
				row += 1
			if canvas:
				canvas.draw_string(font, (at + (from + Vector2(x, row * lead + px)) * K).round(), word, HORIZONTAL_ALIGNMENT_LEFT, -1, big, run[1])
			x += w + px * 0.28
	return (row + 1) * lead

## The strip across the corner of whatever is for sale.
func _price(canvas: Control, price: String, corner: Vector2) -> void:
	var far := 74.0 * K
	var band := 30.0 * K
	canvas.draw_colored_polygon(PackedVector2Array([corner + Vector2(far - band * 1.4, 0), corner + Vector2(far, 0), corner + Vector2(0, far), corner + Vector2(0, far - band * 1.4)]), Color(0.95, 0.94, 0.94, 0.96))
	canvas.draw_set_transform(corner + Vector2.ONE * (far - band * 0.7) / 2, -PI / 4)
	var px := int(14 * K)
	canvas.draw_string(bold, Vector2(-bold.get_string_size(price, HORIZONTAL_ALIGNMENT_LEFT, -1, px).x / 2, px * 0.36), price, HORIZONTAL_ALIGNMENT_LEFT, -1, px, Color("524d4d"))
	canvas.draw_set_transform(Vector2.ZERO)

## Words as art, which every second board had. A row that starts with ~ is in script.
func _poster(canvas: Control, post: Dictionary, frame: Rect2) -> void:
	canvas.draw_rect(frame, Color(post.ground))
	var ink := Color(post.ink)
	if post.get("rule", false):
		canvas.draw_rect(frame.grow(-8 * K), ink, false, 1.5 * K)
	var rows: Array = post.poster
	var sizes := []
	var tall := 0.0
	for row in rows:
		var font := script_ if row.begins_with("~") else bold
		var text: String = row.trim_prefix("~")
		var px := int(minf(100 * PIC * 0.80 / maxf(1, font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, 100).x), post.get("most", 40)) * K)
		sizes.append([font, text, px])
		tall += px * (0.95 if font == script_ else 1.02)
	var y := frame.get_center().y - tall / 2
	for it in sizes:
		var lead: float = it[2] * (0.95 if it[0] == script_ else 1.02)
		var w: float = it[0].get_string_size(it[1], HORIZONTAL_ALIGNMENT_LEFT, -1, it[2]).x
		canvas.draw_string(it[0], Vector2(frame.get_center().x - w / 2, y + lead * 0.80), it[1], HORIZONTAL_ALIGNMENT_LEFT, -1, it[2], ink)
		y += lead
