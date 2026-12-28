extends RefCounted
## Where the lines of one window run across its wall: how dark the photos are behind each one, where its
## light is, and how much voice every place on it has heard.

const MOST := 4       ## Lines in a window.
const BINS := 24      ## Places across a window that remember a voice.
const SOON := 0.35    ## Seconds that the wall is dark before a line comes.

class Row:
	var id := -1
	var at := Vector4()      ## Left, right, middle and half the height of its letters.
	var dark := 0.0
	var light := 0.0         ## Where the song is on it,
	var power := 0.0         ## and whether it is there at all.
	var begun := false
	var lit := PackedFloat32Array()

var box := Rect2()       ## The window.
var rows: Array[Row] = []
var _new := true         ## The window has just opened, with its lines.

func _init(box_: Rect2) -> void:
	box = box_
	for r in MOST:
		rows.append(Row.new())
		rows[r].lit.resize(BINS)

## `room` and `most` are what the words are set in. `sing` is how much voice there is.
func step(text, lane, stage, room: Rect2, most: int, sing: float, delta: float) -> void:
	var stay := exp(-delta * 0.12)
	var go := exp(-delta * 4.0)
	for r in MOST:
		var row := rows[r]
		if r >= lane.rows and row.dark <= 0:
			continue
		var line := _line(lane, stage, r)
		row.dark = 1.0 if line and _new else move_toward(row.dark, 1.0 if line else 0.0, delta / (0.22 if line else 0.40))
		var now = null
		if line:
			var lay: Dictionary = text.lay_out(line, lane, room, most)
			var top: Vector2 = text.top_of(line, lane, room, lay, most)
			var want := Vector4(top.x - lay.width / 2, top.x + lay.width / 2, top.y + lay.height / 2, lay.height / 2 - 0.12 * lay.px)
			row.at = row.at.lerp(want, 1.0 - exp(-delta * 14)) if row.dark > 0.2 and not _new else want
			if row.id != line.id:
				row.id = line.id
				row.begun = false
			for track in lay.tracks:
				if stage.rate > 0 and stage.bar >= track.time[0] and stage.bar < track.time[-1]:
					now = top.x + text.edge(track, stage.bar)
		row.power = lerpf(row.power, 1.0 if now != null else 0.0, 1.0 - exp(-delta * 12))
		if now != null:
			paint(r, row.light if row.begun and now >= row.light else now, now, 0.62 + 0.38 * sing)
			row.light = now
			row.begun = true
		var kept := _bin(row.light) if row.begun and line else -1   # What was sung stays lit as long as its line is there.
		for n in BINS:
			row.lit[n] *= stay if n <= kept else go
	_new = false

## The line in a row, or the one that is about to come there.
func _line(lane, stage, r: int) -> Dictionary:
	for line in lane.shown:
		if line.row == r:
			return line
	if lane.focus >= 0:
		for line in lane.lines.slice(lane.focus, lane.focus + 6):
			if line.row == r and line.at > stage.bar and line.at - stage.bar < SOON * stage.tempo:
				return line
	return {}

func paint(r: int, from: float, to: float, much: float) -> void:
	var row := rows[clampi(r, 0, MOST - 1)]
	for n in range(_bin(from), _bin(to) + 1):
		row.lit[n] = maxf(row.lit[n], much)

func _bin(x: float) -> int:
	return clampi(int((x - box.position.x) / box.size.x * (BINS - 1)), 0, BINS - 1)

## The row whose light is on its way, or -1.
func sung() -> int:
	var best := -1
	for r in MOST:
		if rows[r].power > 0.3 and (best < 0 or rows[r].power > rows[best].power):
			best = r
	return best

## The places that nothing small may cover.
func covers(grow: float) -> Array[Rect2]:
	var found: Array[Rect2] = []
	for row in rows:
		if row.dark > 0:
			var half := row.at.w + grow
			found.append(Rect2(row.at.x, row.at.z - half, row.at.y - row.at.x, 2 * half))
	return found
