extends RefCounted
## One window: a big sheet of paper on which somebody investigates the singer. Every word that lands moves the pencil on.
## When nobody sings, the narrator writes a statement, thinks better of one word and takes it back in a footnote. Others object.

const Kit := preload("res://themes/hunch/kit.gd")
const Lane := preload("res://core/lane.gd")
const WHOLE := Vector2(1920, 1080)    ## A sheet, in the points in which it was drawn.
const TALLY := 7.4                    ## From one stroke of the tally to the next.
const LONG := 1.75                    ## Beats that make a note a long one.
const LOUD := 0.5
const ORDER := ["stamp", "ring", "arrow", "ring", "stamp", "ring", "ring", "arrow", "stamp", "ring", "arrow", "ring", "ring", "arrow", "ring"]
const SPOTS := [                      ## Where there is room for a stamp on each sheet.
	[Vector2(1070, 64), Vector2(1800, 936), Vector2(1214, 975)],
	[Vector2(1080, 62), Vector2(500, 1040), Vector2(850, 62)],
	[Vector2(1000, 66), Vector2(240, 752), Vector2(1660, 1040)],
	[Vector2(1070, 64), Vector2(1240, 770), Vector2(1810, 1036), Vector2(1500, 1040)]]

var stage: Node
var kit: Kit
var lane: Lane
var rect := Rect2()
var u := 1.0                ## Points of the screen to one of the sheet.
var seats: Array = []       ## [number of a sheet, where it begins]. A wide window has two, taped together.
var ground := Rect2()       ## What was painted over for the words.
var plot: Array = []        ## What this window will show, in its order: {it, seat, page, wet}.
var far := 0.0              ## How many of these are drawn.
var goal := 0.0
var fresh: Array = []       ## What has to go onto the paper for good.
var marks: Array = []       ## One for every line that was heard: a stamp {name, at, turn}, or a {path}, and its age.
var tally := 0
var loud := 0.0
var kick := 0.0             ## Of the paper, when something lands on it.
var ribbon := PackedVector2Array()    ## The voice in this line: where it was, and how much paint.
var ribbon_line := -1
var old_ribbon := PackedVector2Array()
var old_age := 1.0
var walks: Array[PackedVector2Array] = []       ## The lines that long notes draw, and
var walked := 0.0           ## how far they have come, in points of the sheet.
var speech := {}            ## What is written while nobody sings: {parts, page, seat, age, wipe}.
var said := 0
var idle := 0.0
var ticks := [-1.0, -1.0, -1.0, -1.0]
var tool_ := {at = Vector2.ZERO, turn = 0.9, lift = 1.0, brush = false, above = false}

func sit(rect_: Rect2, sheets: Array) -> void:
	rect = rect_
	u = rect.size.y / WHOLE.y
	var wide := rect.size.x / sheets.size()
	seats.clear()
	for n in sheets.size():
		seats.append([sheets[n], rect.position + Vector2(n * wide + (wide - WHOLE.x * u) / 2, 0)])
	var g: Array = kit.data.ground
	ground = Rect2(seats[0][1] + Vector2(g[0], g[1]) * u, Vector2.ZERO)
	ground.end = seats[-1][1] + Vector2(g[2], g[3]) * u
	ground = ground.intersection(rect.grow(-0.012 * rect.size.x))
	var piles: Array = []
	for seat in seats:
		piles.append(kit.data.sheets[seat[0]].pieces.filter(func(it): return it.kind in ["hit", "paint", "slip", "stamp"]).map(func(it): return {it = it, seat = seat[1], page = seat[0], wet = true}))
	var was := plot
	plot = []
	for k in piles.map(func(p): return p.size()).max():
		for pile in piles:
			if k < pile.size():
				plot.append(pile[k])
	for k in mini(was.size(), plot.size()):
		plot[k].wet = was[k].wet
	walks.clear()
	for seat in seats:
		for path in kit.data.sheets[seat[0]].lines:
			walks.append(_curve(path, seat[1]))
	for n in marks.size():
		marks[n] = _mark(n, marks[n].age)
	ribbon.clear()
	old_ribbon.clear()
	tool_.at = rest_spot()
	tool_.above = false
	speech = {}

func _curve(path: Array, seat: Vector2) -> PackedVector2Array:
	var p: Array = path.map(func(q): return seat + Vector2(q[0], q[1]) * u)
	var out := PackedVector2Array()
	for k in p.size() - 1:
		for f in 12:
			out.append(p[k].cubic_interpolate(p[k + 1], p[maxi(0, k - 1)], p[mini(p.size() - 1, k + 2)], f / 12.0))
	return out

## A sheet that has just come out already knows what a song this far in would have told it.
func begin() -> void:
	far = floorf(0.6 * _due())
	goal = far
	marks.clear()
	tally = 0
	walked = 0.0
	said = 0
	for k in plot.size():
		plot[k].wet = k % 3 != 1

func rest_spot() -> Vector2:
	return Vector2(ground.end.x - 210 * u, rect.end.y - 60 * u)

## How much of this mic's song has been sung.
func _share() -> float:
	var all := 0
	var gone := 0
	for line in lane.lines:
		all += line.words.size()
		if line.to < stage.bar:
			gone += line.words.size()
	return gone / float(all) if all else 0.0

## How much of the drawing should be there by now. It comes quickly at first, and the last piece comes with the last line.
func _due() -> float:
	return plot.size() * pow(_share(), 0.6)

func hit(mark: Dictionary) -> void:
	goal = clampf(goal + [0.08 + 0.04 * mark.grade, 0.10, 0.4, 0.6][mark.kind], goal, maxf(goal, minf(plot.size(), _due() + 3.0)))
	if mark.kind == 0:
		tally += 1
		fresh.append({tally = tally})
	if mark.kind == 2:
		walked += 260
	if mark.kind == 3:
		marks.append(_mark(marks.size()))

## A whole line is worth a stamp, a circle or an arrow. When there is nothing left to point at, the stamps lie on top of
## each other, as they do in every office.
func _mark(n: int, age := 0.0) -> Dictionary:
	var seat: Array = seats[n % seats.size()]
	var k := n / seats.size()
	var about: Dictionary = kit.data.sheets[seat[0]]
	var kind: String = ORDER[k] if k < ORDER.size() else "stamp"
	var before := ORDER.slice(0, k).count(kind)
	if kind == "stamp":
		var spots: Array = SPOTS[seat[0]]
		var again_ := before >= spots.size()
		var spot: Vector2 = spots[before % spots.size()] + Vector2(sin(n * 5.1), cos(n * 3.3)) * (18 if again_ else 4)
		return {name = ["HEARD", "NOTED", "ON FILE", "AGAIN", "HM."][(n + lane.index) % 5], at = seat[1] + spot * u, turn = 0.16 * sin(n * 2.4 + lane.index), age = age, takes = 0.13}
	var path := PackedVector2Array()
	if kind == "ring":
		var r: Array = about.rings[before]
		for f in 64:
			var a := -2.2 + f * 0.196
			var wide := 1.0 + 0.05 * sin(f * 0.21 + n) + 0.0016 * f
			path.append(seat[1] + Vector2(r[0] + r[2] * wide * cos(a), r[1] + r[3] * wide * sin(a)) * u)
	else:
		path = _curve(about.arrows[before], seat[1])
		var end := path[-1]
		var way := (end - path[-4]).angle()
		for turn in [2.6, 0.0, -2.55]:   # The head, in one go.
			path.append(end + (Vector2.from_angle(way + turn) * 21 * u if turn else Vector2.ZERO))
	return {path = path, age = age, takes = 0.45}

func beat() -> void:
	if lane.state == Lane.REST and not speech:
		tool_.lift = 0.0

func step(delta: float) -> void:
	var voice: float = lane.voice.get("voice", 0.0)
	loud = lerpf(loud, voice, 1.0 - exp(-delta * (6.0 if voice > loud else 1.2)))
	kick *= exp(-delta * 11.0)
	idle = 0.0 if lane.shown or lane.state != Lane.REST else idle + delta
	_talk(delta)
	if idle > 1.5 and not _talking():   # Alone, the narrator goes on, but not for ever.
		goal = minf(goal + delta * 0.16, maxf(goal, minf(plot.size(), plot.size() * _share() + 0.35 * plot.size())))
	var want := goal
	if far < want:
		var it: Dictionary = plot[int(far)].it
		var least := 0.45 if it.kind in ["paint", "slip"] else clampf(it.long / 1500.0, 0.4, 2.4)
		if fposmod(far, 1.0) == 0.0:
			plot[int(far)].wet = loud > LOUD or lane.state == Lane.REST and int(far) % 2 == 0
		var next := minf(want, far + clampf((want - far) * 5.0, 0.35, 1.0 / least) * delta)
		if int(next) > int(far):
			next = floorf(far) + 1.0
			fresh.append({piece = plot[int(far)]})
			if it.kind == "slip":
				kick = 1.0
		far = next
	for it in marks:
		if it.age < it.takes and it.age + delta >= it.takes:
			fresh.append({mark = it})
			if it.has("name"):
				kick = 1.0
		it.age += delta
	_sing(voice, delta)
	_count()
	_hold(delta)

## The lower edge of the ground is painted while a line is sung: broad where it is loud, a pencil's width where it is soft.
func _sing(voice: float, delta: float) -> void:
	old_age += delta * 2.2
	if not lane.line or lane.to_go > 0 or stage.bar > lane.line.to + 0.05:
		return
	if ribbon_line != lane.line.id:
		ribbon_line = lane.line.id
		old_ribbon = ribbon
		old_age = 0.0
		ribbon = PackedVector2Array()
	var t: float = clampf((stage.bar - lane.line.from) / maxf(0.01, lane.line.to - lane.line.from), 0, 1)
	var x := lerpf(ground.position.x + 14 * u, ground.end.x - 14 * u, t)
	if ribbon.is_empty() or x - ribbon[-1].x > 9 * u:
		ribbon.append(Vector2(x, voice))
	else:
		ribbon[-1].y = maxf(ribbon[-1].y, voice)

## One step is ticked on each beat before an entry.
func _count() -> void:
	if lane.state == Lane.COUNT:
		var first: int = 4 - lane.line.beats.size()
		for n in lane.line.beats.size():
			var since: float = (stage.bar - lane.line.beats[n]) / stage.tempo
			if since >= 0:
				ticks[first + n] = since
	else:
		for n in 4:
			if ticks[n] >= 0:
				ticks[n] = -1.0 if lane.since_entry(stage.bar, stage.tempo) > 1.6 or lane.state == Lane.REST else ticks[n] + 0.02

## A long note lets one line wander on through the rooms.
func _hold(delta: float) -> void:
	if lane.state != Lane.SING or lane.voice.get("voice", 0.0) < 0.12:
		return
	for word in lane.line.words:
		if stage.bar > word.from + 0.12 and stage.bar < word.to and (word.to - word.from) * 4 >= LONG:
			walked += delta * 620
			return

# What the narrator says when nobody sings.

func _talking() -> bool:
	return speech and speech.wipe < 0 and speech.age < speech.long

## Seconds until the ground is needed for words.
func _spare() -> float:
	if lane.shown:
		return 0.0
	for line in lane.lines:
		if line.at > stage.bar:
			return (line.at - stage.bar) / stage.tempo
	return INF

func _talk(delta: float) -> void:
	var spare := _spare() * clampf(1.0 - stage.theme.title_card() * 9.0, 0, 1)
	if speech:
		speech.age += delta
		if speech.wipe < 0 and (spare < 0.7 or speech.age > speech.long + 6.0 and said < 2 * seats.size()):
			speech.wipe = 0.0
		if speech.wipe >= 0:
			speech.wipe += delta / 0.45
			if speech.wipe >= 1:
				speech = {}
				idle = 0.6
	elif idle > 1.1 and spare > 6.0 and said < 2 * seats.size() and stage.rate > 0:
		_speak()

func _speak() -> void:
	var seat: Array = seats[said % seats.size()]
	var n := said / seats.size() + 1
	var parts := []
	var t := 0.0
	for pair in [["say", 1.0], ["blot", 0.45], ["word", 0.9], ["foot", 0.8], ["reply", 0.7], ["third", 0.0]]:
		for it in kit.data.sheets[seat[0]].pieces:
			if it.name == "%s %d" % [pair[0], n]:
				var takes: float = 0.5 if pair[0] == "blot" else clampf(it.long / 1500.0, 0.5, 4.0)
				parts.append({it = it, from = t, to = t + takes})
				t += takes + pair[1]
	speech = {parts = parts, page = seat[0], seat = seat[1], age = 0.0, wipe = -1.0, long = t}
	said += 1

# Drawing. Everything here is painted by the shaders in kit.gd.

func base(canvas: CanvasItem) -> void:
	for seat in seats:
		for it in kit.data.sheets[seat[0]].pieces:
			if it.kind == "base":
				kit.put(canvas, kit.pages[seat[0]], it, seat[1], u, Kit.how(1, 1, Kit.MIC + lane.index))
	kit.lay(canvas, "cup", seats[0][1] + [Vector2(1010, 80), Vector2(1640, 1010), Vector2(1880, 1000), Vector2(1250, 1030)][seats[0][0]] * u, u, Kit.how(0, 1, Kit.COFFEE, 0.55), lane.index)
	for spot in [Vector2(320, 640), Vector2(1500, 260)]:
		kit.lay(canvas, "smudge", seats[-1][1] + spot * u, u * 1.4, Kit.how(1, 0, 0, 0.7), 0.2 * (lane.index - 1.5))
	if seats.size() > 1:   # Two sheets that belong together.
		for y in [2, 772, 1010]:
			kit.lay(canvas, "tape", Vector2(seats[1][1].x, rect.position.y + y * u), u, Kit.how(0, 1, Kit.TAPE, 0.8), 0.05 * sin(y))

## All that is on the paper for good, once more, after the windows have changed.
func again() -> void:
	fresh.clear()
	for k in int(far):
		fresh.append({piece = plot[k]})
	for n in tally:
		fresh.append({tally = n + 1})
	for it in marks:
		fresh.append({mark = it})

func put_down(canvas: CanvasItem, glazed: bool) -> void:
	for it in fresh:
		if it.has("piece"):
			_piece(canvas, it.piece, 1.0, glazed)
		elif it.has("mark") and it.mark.has("name") == glazed:
			_put_mark(canvas, it.mark, 1.0)
		elif it.has("tally") and not glazed:
			_stroke(canvas, it.tally)

func _put_mark(canvas: CanvasItem, it: Dictionary, t: float) -> void:
	if it.has("name"):
		kit.lay(canvas, it.name, it.at, u * (2.1 - 1.1 * t * t), Kit.how(0, 1, lane.index, 0.25 + 0.75 * t), it.turn + 0.3 * (1.0 - t))
		return
	var path: PackedVector2Array = it.path
	var one := PackedVector2Array()
	var other := PackedVector2Array()
	for k in maxi(2, int(t * path.size())):
		var side := (path[mini(k + 1, path.size() - 1)] - path[maxi(k - 1, 0)]).normalized().orthogonal() * (2.0 + 0.5 * sin(k * 0.6) + 0.3 * sin(k * 2.9)) * u
		one.append(path[k] + side)
		other.append(path[k] - side)
	Kit.band(canvas, one, other, Kit.how(1, 0, 0, 0.95))

func _stroke(canvas: CanvasItem, n: int) -> void:
	var most := int((ground.size.y + 300 * u) / (TALLY * u))
	var side := (n - 1) / most % 2
	var k := (n - 1) % most
	var x := rect.position.x + 13 * u if side == 0 else rect.end.x - 31 * u
	var y := rect.end.y - (22 + TALLY * k) * u
	var off := sin(n * 12.9) * 2.0 * u
	if n % 5 == 0:   # Every fifth one goes across the other four.
		canvas.draw_line(Vector2(x + 1 * u, y + 4.4 * TALLY * u), Vector2(x + 16 * u, y + 0.4 * TALLY * u), Kit.how(1, 0, 0), 2.8 * u)
	else:
		canvas.draw_line(Vector2(x + off, y), Vector2(x + 17 * u + off * 0.4, y - 1.6 * u + off * 0.5), Kit.how(1, 0, 0), 2.8 * u)

func _piece(canvas: CanvasItem, what: Dictionary, t: float, glazed: bool) -> void:
	var it: Dictionary = what.it
	if glazed != (it.kind == "paint"):
		return
	var page: Texture2D = kit.pages[what.page]
	if it.kind == "paint":
		kit.put(canvas, page, it, what.seat, u, Kit.how(0, t, lane.index) if what.wet else Kit.how(t, 0, lane.index))
	elif it.kind == "slip":
		var fall := 1.0 - minf(1.0, t / 0.55)
		var move := Transform2D(it.turn + 0.25 * fall, Vector2.ONE * (1.0 + 0.30 * fall), 0, Vector2(30, -120) * u * fall)
		kit.put(canvas, page, it, what.seat + Vector2(5, 7) * u * (1 + 4 * fall), u, Kit.how(0, 1, Kit.SHADOW, 0.22 * (1 - 0.6 * fall)), move)
		kit.put(canvas, page, it, what.seat, u, Kit.how(1, 1, Kit.SLIP, clampf(t * 8, 0, 1)), move)
		if t > 0.7:
			kit.lay(canvas, "tape", what.seat + (Vector2(it.at[0], it.at[1]) + Vector2(it.cell[2] / kit.fine * (0.5 + 0.2 * sin(it.at[0])), 2)) * u, 0.72 * u, Kit.how(0, clampf((t - 0.7) / 0.2, 0, 1), Kit.TAPE, 0.82), it.turn + 0.09 * sin(it.at[1]))
	else:
		kit.put(canvas, page, it, what.seat, u, Kit.how(t, 1, lane.index))

## What is being drawn now.
func live(canvas: CanvasItem, glazed: bool) -> void:
	if fposmod(far, 1.0) > 0:
		_piece(canvas, plot[int(far)], fposmod(far, 1.0), glazed)
	if glazed:
		_walk(canvas)
	for it in marks.slice(-3):
		if it.age < it.takes and it.has("name") == glazed:
			_put_mark(canvas, it, it.age / it.takes)
	if glazed:
		return
	if speech:
		_speech(canvas)
	for n in 4:
		if ticks[n] >= 0:
			for seat in seats:
				kit.lay(canvas, "tick %d" % (n % 3), seat[1] + (Vector2(kit.data.steps[n][0], kit.data.steps[n][1]) + Vector2(28, 14)) * u, 0.92 * u * (1.0 + 0.35 * exp(-ticks[n] * 12.0)), Kit.how(0, clampf(ticks[n] / 0.10, 0, 1), lane.index))
	if old_age < 1:
		_ribbon(canvas, old_ribbon, 1.0 - old_age)
	_ribbon(canvas, ribbon, 1.0 if lane.line and lane.line.id == ribbon_line else maxf(0.35, lane.heat))

func _speech(canvas: CanvasItem) -> void:
	var there := 1.0 - 0.88 * clampf(speech.wipe, 0, 1)   # It is never quite gone.
	for part in speech.parts:
		var t := clampf((speech.age - part.from) / (part.to - part.from), 0, 1)
		if t <= 0:
			continue
		if part.it.kind == "blot":
			kit.put(canvas, kit.pages[speech.page], part.it, speech.seat, u, Kit.how(0, t, Kit.WHITE, 0.88 * there))   # The first word shows through.
		else:
			kit.put(canvas, kit.pages[speech.page], part.it, speech.seat, u, Kit.how(t, 0, 0, there))

func _ribbon(canvas: CanvasItem, dots: PackedVector2Array, much: float) -> void:
	var n := dots.size()
	if n < 3 or much <= 0:
		return
	var thick := PackedFloat32Array()
	for k in n:
		var near := 0.0
		for d in range(-3, 4):
			near += dots[clampi(k + d, 0, n - 1)].y / 7
		thick.append((5.0 + 84.0 * near * near) * u * much)
	kit.stroke(canvas, dots, thick, ground, Kit.MIC + lane.index)

func _walk(canvas: CanvasItem) -> void:
	var left := walked * u
	for path: PackedVector2Array in walks:
		if left <= 0:
			return
		var part := PackedVector2Array([path[0]])
		for k in range(1, path.size()):
			var leg := path[k - 1].distance_to(path[k])
			part.append(path[k - 1].lerp(path[k], minf(1, left / leg)))
			left -= leg
			if left <= 0:
				break
		var colors := PackedColorArray()
		for at in part:   # Faint where the words are.
			colors.append(Kit.how(0, 1, lane.index, 0.28 if ground.has_point(at) else 0.85))
		canvas.draw_polyline_colors(part, colors, 5.0 * u)

# The pencil, and the brush where there is paint. They come from the lower right, as from somebody who sits there.

func move_tool(delta: float) -> void:
	var to := rest_spot()
	var down := 0.0
	var brush := false
	if lane.state == Lane.COUNT or lane.state == Lane.READY and lane.to_go * 4 < 5.5:
		var next: int = mini(3, 4 - ceili(lane.to_go * 4) + 1) if lane.state == Lane.COUNT else 4 - lane.line.beats.size()
		var late := fposmod(stage.beat, 1.0)
		if lane.state == Lane.COUNT and late < 0.45:
			next = maxi(0, next - 1)
		next = clampi(next, 0, 3)
		to = seats[-1][1] + (Vector2(kit.data.steps[next][0], kit.data.steps[next][1]) + Vector2(20 + 50 * late, 34)) * u
		down = 1.0 if late < 0.3 and lane.state == Lane.COUNT else 0.0
		brush = true
	elif fposmod(far, 1.0) > 0 or far < goal:
		var what: Dictionary = plot[mini(int(far), plot.size() - 1)]
		var spot := Kit.tip(what.it, fposmod(far, 1.0))
		if what.it.kind == "slip":
			spot += Vector3(it_size(what.it).x, it_size(what.it).y, 0)
		to = what.seat + Vector2(spot.x, spot.y) * u
		down = spot.z
		brush = what.it.kind == "paint" and what.wet
	elif _talking():
		for part in speech.parts:
			if speech.age <= part.to + 0.1 or part == speech.parts[-1]:
				var spot := Kit.tip(part.it, clampf((speech.age - part.from) / (part.to - part.from), 0, 1))
				to = speech.seat + Vector2(spot.x, spot.y) * u
				down = spot.z
				brush = part.it.kind == "blot"
				break
	else:   # It waits, and taps on the beat.
		down = exp(-fposmod(stage.beat, 1.0) * 3.0) if stage.rate > 0 else 1.0
	# It never crosses the words: it leaves the sheet where it is and comes in again on the other side.
	var above: bool = to.y < ground.position.y
	if above != tool_.above:
		var out: float = rect.position.y - 90 * u if tool_.above else rect.end.y + 90 * u
		to = Vector2(tool_.at.x, out + (-60 if tool_.above else 60) * u)
		down = 0.0
		if (tool_.at.y - out) * (-1 if tool_.above else 1) > 0:
			tool_.above = above
			tool_.at = Vector2(to.x, rect.position.y - 90 * u if above else rect.end.y + 90 * u)
			tool_.turn = -0.80 if above else 0.92
	var was: Vector2 = tool_.at
	tool_.at = tool_.at.lerp(to, 1.0 - exp(-delta * 16.0))
	var lean: float = clampf((tool_.at.x - was.x) / maxf(delta, 0.001) / rect.size.x, -1, 1) * 0.22
	tool_.turn = lerpf(tool_.turn, (-0.80 if tool_.above else 0.92) - lean, 1.0 - exp(-delta * 10.0))
	tool_.lift = lerpf(tool_.lift, 1.0 - down, 1.0 - exp(-delta * 26.0))
	tool_.brush = brush

func it_size(it: Dictionary) -> Vector2:
	return Vector2(it.cell[2], it.cell[3]) / kit.fine

func tool(canvas: CanvasItem) -> void:
	var name_ := "brush" if tool_.brush else "pencil"
	var hold := Vector2(20, 42 if tool_.brush else 40)       # Where its tip is on its own picture.
	for coat in 3:
		var it: Dictionary = kit.prop[name_ + (" wood" if coat == 1 else "")]
		var high: float = 6.0 + 26.0 * tool_.lift
		var spot: Vector2 = tool_.at + (Vector2(high * 0.8, high) * u if coat == 0 else Vector2(0, -0.45 * high) * u * tool_.lift)
		for shade in ([it, kit.prop[name_ + " wood"]] if coat == 0 else [it]):
			canvas.draw_set_transform_matrix(Transform2D(tool_.turn, Vector2.ONE * u, 0, spot))
			canvas.draw_texture_rect_region(kit.things, Rect2(Vector2(shade.at[0], shade.at[1]) - hold, it_size(shade)), Rect2(shade.cell[0], shade.cell[1], shade.cell[2], shade.cell[3]),
				Kit.how(0, 1, Kit.SHADOW, 0.20) if coat == 0 else Kit.how(1, 1, Kit.SLIP if coat == 1 else lane.index))
	canvas.draw_set_transform_matrix(Transform2D.IDENTITY)
