extends "res://core/theme.gd"
## A pinboard site of early 2012. The lines run through the photos of the wall, and the light of the song
## goes from photo to photo with the words. And one whale swims over all of it.

const Sheet := preload("res://themes/pinterest/sheet.gd")
const Wall := preload("res://themes/pinterest/wall.gd")
const Paper := preload("res://themes/pinterest/paper.gd")
const Whale := preload("res://themes/pinterest/whale.gd")
const Bubbles := preload("res://themes/pinterest/bubbles.gd")
const Ground := preload("res://themes/pinterest/ground.gd")
const Lines := preload("res://themes/pinterest/lines.gd")
const Bar := preload("res://themes/pinterest/bar.gd")
const Tack := preload("res://themes/pinterest/tack.gd")
const FALL := 0.13     ## Seconds that a pushpin takes to the wall.

## What one window does now.
class Window_:
	var box := Rect2()
	var unit := 1.0          ## Points of the screen for one of the page.
	var room := Rect2()      ## Where the lines go,
	var most := 0            ## and how large they may be.
	var pitch := 1.0         ## From one line to the next.
	var up := false          ## The wall has made room for lines.
	var rows := 0
	var lines: Lines
	var ground: Ground
	var front := Vector3()   ## The wave under the light: where across, how high it is, and on which line.
	var gone := Vector3()    ## The one before it, on its way out.
	var pace := 0.0          ## Its speed, in points a second.
	var ring := Vector4()    ## Middle, radius, height.
	var sing := 0.0          ## How much voice there is.
	var pitched := 0.0       ## How high it is.
	var due := false         ## New columns on the next bar line.
	var turned := -9.0       ## The bar of the last time.
	var likes := 0.0
	var repins := 0.0
	var want := Vector2()    ## Where the two counters go.
	var bump := 0.0
	var count := 0

var text := Lyrics.new(face("InterTight"))
var sheet_: Sheet
var paper := Paper.new()
var walls := {}
var views := {}          ## Lane -> Window_.
var grounds: CanvasLayer
var bar: Bar
var whale := Whale.new()
var bubbles := Bubbles.new()
var _nobody := Window_.new()
var tacks: Control
var counts: Control
var over: Control

func _ready() -> void:
	handoffs = false
	big_face = "InterTight"
	_nobody.lines = Lines.new(Rect2(0, 0, 1, 1))
	text.gap = 0.06
	grounds = _layer(-10)
	sheet_ = Sheet.new(face("Arimo"), face("GrandHotel"))
	add_child(sheet_)
	sheet_.print_(func(picture: Texture2D) -> void: paper.learn(sheet_.cards, picture))
	_layer(-6).add_child(paper)
	bar = Bar.new(sheet_)
	tacks = sheet(-5, _tacks)
	_layer(4).add_child(bar)
	counts = sheet(5, _counts)
	_layer(6).add_child(whale)
	over = sheet(7, _front)
	words_on_top()

func _layer(z: int) -> CanvasLayer:
	var it := CanvasLayer.new()
	it.layer = z
	add_child(it)
	return it

func arranged() -> void:
	walls.clear()
	views.clear()
	for old in grounds.get_children():
		old.queue_free()
	for i in rects:
		var view := Window_.new()
		view.box = rects[i]
		var cols: int = 4 if rects.size() > 2 and view.box.size.x < stage.size.x else 6 if rects.size() == 1 else 8
		view.unit = view.box.size.x / (cols * 237.0 + 15.0)
		view.most = int(minf(view.box.size.y * 0.16, view.box.size.x * 0.066) * (0.85 if rects.size() == 1 else 1.0))
		var top := bar.high(view.box, view.unit)
		var wide := minf(view.box.size.x * 0.90, 19.0 * view.most)
		view.room = Rect2(view.box.position + Vector2((view.box.size.x - wide) / 2, top), Vector2(wide, view.box.size.y - top))
		view.lines = Lines.new(view.box)
		view.ground = Ground.new(view.box, stage.lanes[i].color, view.most)
		grounds.add_child(view.ground)
		view.want = Vector2(380 + 97 * i, 1204 + 311 * i)
		view.likes = view.want.x
		view.repins = view.want.y
		views[i] = view
		var wall := Wall.new(sheet_.cards, 11 + i)
		wall.fill(Rect2(view.box.position + Vector2(0, top), view.box.size - Vector2(0, top)), cols, i * 9)
		walls[i] = wall
	bar.dress(views, stage)

## The middle of a line's place, as `text.read` has it.
func _middle(view: Window_, row: float) -> float:
	return view.room.get_center().y + (row - view.rows / 2.0 + 0.5) * view.pitch

func target(i: int) -> Vector2:
	return views[i].room.get_center()

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func tick(delta: float) -> void:
	_swim(delta)
	for i in rects:
		_live(i, views[i], stage.lanes[i], delta)
	_tell()
	paper.show_(walls)
	bar.tick(views, stage)
	tacks.queue_redraw()
	counts.queue_redraw()
	over.queue_redraw()

func _live(i: int, view: Window_, lane: Lane, delta: float) -> void:
	_make_room(i, view, lane)
	var voice := 1.0 if lane.voice.singing else 0.0
	view.sing = lerpf(view.sing, clampf(0.75 * voice + lane.cheer, 0, 1), 1.0 - exp(-delta * 9))
	if lane.voice.pitch > 0:
		view.pitched = lerpf(view.pitched, clampf((lane.voice.pitch - 57.0) / 14.0, -1, 1), 1.0 - exp(-delta * 7))
	view.lines.step(text, lane, stage, view.room, view.most, view.sing, delta)
	_wave(view, delta)
	view.ring.z += view.box.size.y * 1.5 * delta
	view.ring.w *= exp(-delta * 3.2)
	view.bump *= exp(-delta * 6)
	if lane.count != view.count:   # Each pushpin of the count lights a photo and shakes the wall.
		view.count = lane.count
		if lane.count:
			var spot := _count_spot(i, view, lane.line.row, 4 - lane.count)
			view.ring = Vector4(spot.x, spot.y, 0, 0.7)
			view.lines.paint(lane.line.row, spot.x - view.box.size.x * 0.09, spot.x + view.box.size.x * 0.09, 0.9)
	view.likes = lerpf(view.likes, view.want.x, 1.0 - exp(-delta * 8))
	view.repins = lerpf(view.repins, view.want.y, 1.0 - exp(-delta * 8))
	walls[i].step(delta)

## The whale goes its way, and the pins swing after it.
func _swim(delta: float) -> void:
	var was := whale.tail
	whale.step(delta, stage)
	bubbles.step(delta, whale.spot(Whale.BLOW), stage.size.y)
	if whale.visible:
		for i in walls:
			walls[i].wash(was, whale.tail)
	if stage.witness and stage.witness.frame:   # A test wants to know where it is.
		stage.witness.frame.whale = {here = whale.visible, at = [whale.at.x, whale.at.y], to = whale.to, layer = whale.get_parent().layer, words = page.get_parent().layer}

## The pins move together when lines come, and drift apart when there is nothing left to read.
func _make_room(i: int, view: Window_, lane: Lane) -> void:
	var up := _busy(lane, view.up)
	if up == view.up and (not up or lane.rows == view.rows):
		return
	view.up = up
	view.rows = lane.rows
	view.pitch = minf(view.room.size.y / lane.rows, view.most * text.lead * 2.2)
	var middles := PackedFloat32Array()
	for r in lane.rows if up else 0:
		middles.append(_middle(view, r))
	walls[i].make_room(middles, view.most * 0.5, target(i))

## Whether there is something to read now or soon. The pins stay together through a short rest.
func _busy(lane: Lane, open: bool) -> bool:
	if lane.shown:
		return true
	var soon: float = stage.bar + (2.0 if open else 0.5 * stage.tempo)
	return lane.focus >= 0 and lane.lines.slice(lane.focus, lane.focus + 4).any(func(line): return line.at <= soon)

## The wave rides under the light. When the light jumps to the next line, the old wave runs on.
func _wave(view: Window_, delta: float) -> void:
	var cruise := maxf(view.pace, view.box.size.x * 0.5 * stage.tempo) * delta
	var r := view.lines.sung()
	view.gone.x += cruise
	view.gone.y *= exp(-delta * 2.2)
	if r < 0:
		view.front.x += cruise if stage.rate > 0 else 0.0
		view.front.y = lerpf(view.front.y, 0.35, 1.0 - exp(-delta * 1.5))
		return
	var row := view.lines.rows[r]
	if row.at.z != view.front.z:
		view.gone = view.front
		view.front = Vector3(row.light, 0.0, row.at.z)
		view.pace = 0.0
	view.pace = lerpf(view.pace, clampf((row.light - view.front.x) / maxf(delta, 0.001), 0, view.box.size.x * 2), 1.0 - exp(-delta * 6))
	view.front.x = row.light
	view.front.y = lerpf(view.front.y, 0.55 + 0.45 * view.sing, 1.0 - exp(-delta * 10))

## A wave crosses an idle wall every other bar.
func on_beat(beat: int) -> void:
	for i in rects:
		var view: Window_ = views[i]
		var lane: Lane = stage.lanes[i]
		var wall: Wall = walls[i]
		if beat % 8 == 0 and view.lines.sung() < 0:
			view.gone = view.front
			view.front = Vector3(view.box.position.x - view.box.size.x * 0.1, 0.35, -1)
		if lane.heat > 0.4:   # The columns dance: one half on each beat.
			wall.scroll(view.box.size.y * 0.075, func(n: int) -> bool: return (n + beat) % 2 == 0)
		elif beat % 4 == 0:
			wall.scroll(view.box.size.y * 0.14, func(_n: int) -> bool: return true)
		if beat % 4 == 0 and view.due and stage.bar - view.turned > 3.9 and wall.settled():
			view.due = false
			view.turned = stage.bar
			if view.lines.sung() < 0 and lane.to_go > 1.5:
				wall.reflow(target(i))
			else:
				wall.roll_on()

func landed(lane: Lane, mark: Dictionary) -> void:
	var i := lane.index
	var view: Window_ = views[i]
	var spot := word_spot(i, mark.id)
	var power: float = [0.45 + 0.2 * mark.grade, 0.8, 1.0, 1.0][mark.kind]
	view.want += Vector2(3 + 4 * mark.grade, 7 + 9 * mark.grade + 3 * mini(lane.streak, 20))
	view.bump = 1.0
	var row := int(roundf((spot.y - _middle(view, 0)) / view.pitch))
	view.lines.paint(row, spot.x - view.box.size.x * 0.05, spot.x + view.box.size.x * 0.05, power)
	view.ring = Vector4(spot.x, spot.y, 0, 0.5 * power)
	if mark.kind >= 2 and whale.visible:   # It breathes out for a long note and for a good line.
		bubbles.blow()
	for n in 3 if mark.kind == 3 else 1:
		var pin = walls[i].near(spot, view.lines.covers(view.most * 0.4))
		if pin:
			pin.stuck = 0.0
	if mark.kind == 3:
		view.due = true
		view.want += Vector2(40, 100)

func _tell() -> void:
	var told := {box = [], tone = [], line_at = [], line_now = [], ladder = [], lit = [], run = [], ring = []}
	for i in 4:
		var view: Window_ = views.get(i, _nobody)
		var tone: Color = stage.lanes[i].color
		var at := []
		var now := []
		for row in view.lines.rows:
			at.append(row.at)
			now.append(Vector4(row.dark, row.light, row.power, 0))
		if view.ground:
			view.ground.show_(at, now, stage.lanes[i].heat)
		told.line_at.append_array(at)
		told.line_now.append_array(now)
		for n in Lines.BINS:
			told.lit.append(Vector4(view.lines.rows[0].lit[n], view.lines.rows[1].lit[n], view.lines.rows[2].lit[n], view.lines.rows[3].lit[n]))
		told.ladder.append(Vector4(_middle(view, 0), view.pitch, maxf(0, view.rows - 1), maxf(1, view.most)))
		told.box.append(Vector4(view.box.position.x, view.box.position.y, maxf(1, view.box.size.x), maxf(1, view.box.size.y)))
		told.tone.append(Vector3(tone.r, tone.g, tone.b))
		for w: Vector3 in [view.front, view.gone]:
			told.run.append(Vector4(w.x, w.y, w.z, 0.0 if w.z < 0 else 9.0))
		told.ring.append(view.ring)
	for key in told:
		paper.look.set_shader_parameter(key, told[key])
	for key in ["box", "line_at", "line_now", "ladder"]:
		whale.look.set_shader_parameter(key, told[key])

## How high the paper is at a point, as the shader has it.
func _swell(view: Window_, p: Vector2) -> float:
	var z := 0.0
	for w: Vector3 in [view.front, view.gone]:
		var d := (p.x + (p.y - w.z) * 0.10 - w.x) / view.box.size.y
		var e := (p.y - w.z) / view.box.size.y
		z += w.y * exp(-d * d * (190.0 if d > 0 else 26.0) - e * e * (0.0 if w.z < 0 else 9.0))
	var r := (p.distance_to(Vector2(view.ring.x, view.ring.y)) - view.ring.z) / view.box.size.y
	return z + view.ring.w * exp(-r * r * 110.0)

func _tacks(canvas: Control) -> void:
	for i in rects:
		var view: Window_ = views[i]
		var tone: Color = stage.lanes[i].color
		for pin in walls[i].pins:
			if pin.stuck >= 0:
				var hit := exp(-pin.stuck * 5.0)
				var z := _swell(view, pin.at) + hit * 0.8
				var p: Vector2 = pin.at + (walls[i].hole(pin) - pin.at) * (1.0 + Paper.LIFT * z) - Vector2(0, z * view.box.size.y * Paper.RISE)
				if p.y < view.box.position.y + 24 * pin.big or p.y > view.box.end.y or not view.box.grow(-9 * pin.big).has_point(p):
					continue
				if pin.stuck < 1.4:   # What the mouse of somebody who likes it brings up.
					Tack.buttons(canvas, p - Vector2(Sheet.WIDE / 2, Sheet.PAD * 0.9) * pin.big, pin.big, sheet_.bold, tone, clampf(minf(pin.stuck * 8, (1.4 - pin.stuck) * 5), 0, 1))
				Tack.paint(canvas, p, 11.0 * pin.big, tone, 1.0 - clampf(pin.stuck / 0.09, 0, 1))

## Where a pushpin of the count goes: over the line it is for, in four columns from left to right.
func _count_spot(i: int, view: Window_, row: int, k: int) -> Vector2:
	return Vector2(walls[i].middle((k + 0.5) / 4), maxf(_middle(view, row - 0.5), view.room.position.y + view.box.size.y * 0.05))

## Four pushpins come on the four beats before the singer does, and fall when the turn has begun.
func _count(canvas: Control, i: int, view: Window_) -> void:
	var lane: Lane = stage.lanes[i]
	if not lane.line or not lane.line.entry:
		return
	var beats: Array = lane.line.beats
	var off: float = clampf((stage.bar - lane.line.from) / stage.tempo / 0.5, 0, 1)
	for k in beats.size():
		var since: float = (stage.bar - beats[k]) / stage.tempo
		if since < -FALL or off >= 1:
			continue
		var grow := 1.0 + 0.55 * exp(-maxf(0, since) * 5.0)
		var spot := _count_spot(i, view, lane.line.row, 4 - beats.size() + k) + Vector2(0, view.box.size.y * 0.2 * off * off)
		Tack.paint(canvas, spot, view.box.size.y * 0.040 * grow, lane.color, clampf(-since / FALL, 0, 1), str(beats.size() - k), text.font, 1.0 - off)

## In the site's bar, hearts and repins go up with every word that lands.
func _counts(canvas: Control) -> void:
	for i in rects:
		var view: Window_ = views[i]
		var tone: Color = stage.lanes[i].color
		var dark := tone.lerp(Color.BLACK, 0.62)
		var u := view.unit * 0.92
		var px := int(13 * u)
		var y := view.box.position.y + 27 * u
		var x := view.box.position.x + view.box.size.x * 0.5 + 74 * u
		Tack.heart(canvas, Vector2(x + 6 * u, y - px * 0.34), px * (0.52 + 0.34 * view.bump), tone.lerp(Color.BLACK, 0.12))
		x += 18 * u
		for part in [["%d" % roundi(view.likes), sheet_.bold], [" likes    ", sheet_.plain], ["%d" % roundi(view.repins), sheet_.bold], [" repins", sheet_.plain]]:
			canvas.draw_string(part[1], Vector2(x, y), part[0], HORIZONTAL_ALIGNMENT_LEFT, -1, px, dark)
			x += part[1].get_string_size(part[0], HORIZONTAL_ALIGNMENT_LEFT, -1, px).x

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane: Lane = stage.lanes[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color if pair.is_empty() else pair[1]
		return {base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.3), lit = tone.lerp(Color.WHITE, 0.14), rim = tone.lerp(Color.BLACK, 0.90), edge = 0.20, pop = 0.04, lift = 0.05}
	text.read(canvas, lane, stage, views[i].room, views[i].most, look, alpha)

## What nothing swims in front of.
func _front(canvas: Control) -> void:
	bubbles.paint(canvas)
	for i in rects:
		_count(canvas, i, views[i])
	_title(canvas)

## The song itself is a pin, too.
func _title(canvas: Control) -> void:
	var card := title_card()
	if card <= 0:
		return
	var unit: float = stage.size.y / 1080
	var go := 1.0 - pow(1.0 - card, 3)
	var px := int(118 * unit)
	while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.72:
		px = int(px * 0.92)
	var tone: Color = stage.lanes[rects.keys()[0]].color if rects.size() == 1 else Color(0.80, 0.76, 0.76)
	var half := Vector2(maxf(text.width(stage.song.title, px) / 2 + 90 * unit, 420 * unit), 190 * unit)
	var mid: Vector2 = stage.size / 2 - Vector2(0, 40 * unit * (1.0 - go))
	var pin := Rect2(mid - half, half * 2)
	var white := StyleBoxFlat.new()
	white.bg_color = Color(tone.lerp(Color.WHITE, 0.93), card)
	white.shadow_color = Color(0, 0, 0, 0.5 * card)
	white.shadow_size = int(34 * unit)
	white.shadow_offset = Vector2(0, 10 * unit)
	canvas.draw_style_box(white, pin)
	var photo := Rect2(pin.position + Vector2.ONE * 22 * unit, pin.size - Vector2(44, 44 + (52 if stage.song.artist else 0)) * unit)
	canvas.draw_rect(photo, Color(tone.lerp(Color.BLACK, 0.86), card))
	var picture := Whale.picture()
	var part := Vector2(photo.size.x / photo.size.y, 1) * 640
	canvas.draw_texture_rect_region(picture, photo, Rect2(Vector2((picture.get_width() - part.x) * (1.0 - 0.5 * go), 94), part), Color(0.32, 0.62, 0.95, card))
	var up := 26 * unit if stage.song.artist else 0.0
	text.say(canvas, stage.song.title, mid - Vector2(0, up), px, Color(1, 1, 1, card), Color(0.06, 0.04, 0.05, card), int(px * 0.16))
	if stage.song.artist:
		text.say(canvas, stage.song.artist, Vector2(mid.x, pin.end.y - 38 * unit), int(40 * unit), Color(tone.lerp(Color.BLACK, 0.72), card))
	Tack.paint(canvas, Vector2(mid.x, pin.position.y + 10 * unit), 24 * unit, tone, 1.0 - go, "", text.font, card)
