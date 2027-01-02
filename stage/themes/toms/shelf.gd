extends RefCounted
## Every photo of every tom, cut into layers by toms/shoot.py in the swipe-cats repository. Only those that
## are needed soon are in memory: a worker reads them, and they go when many others have come.

const HOME := "res://themes/toms/art/"
const KEEP := 12
const WIDE := .9        ## A card is this wide, where its height is 1.
const MENU := ["", "fish", "", "tuna", "", "fish", "", ""]   ## Every singer's next eight: one in four has a fish, one in eight a can.

var toms: Array = []
var photos: Array = []      ## Each one: tom, name, parts, and what he holds: "fish", "tuna" or "".
var paw: Array = []
var order: Array[int] = []  ## Photos, the one that has not been seen for longest first.
var _ready_ := {}           ## Number -> its pictures, by name.
var _tasks := {}            ## Number -> [task, the images].
var _used: Array[int] = []
var _single := {}

func _init() -> void:
	var said: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(HOME + "photos.json"))
	toms = said.toms
	photos = said.photos
	paw = said.get("paw", [])
	for n in photos.size():
		var first: String = photos[n].name.get_slice("_", 0)
		photos[n].holds = first if first in MENU else ""
		for part in photos[n].parts:
			part.solid = {}
			for face in part.art:
				var box: Array = part.art[face][1]
				part.solid[face] = _grid(Rect2(box[0], box[1], box[2], box[3]), part)
			part.free = _grid(Rect2(part.art.calm[1][0], part.art.calm[1][1], part.art.calm[1][2], part.art.calm[1][3]), part, true)
			part.at = spot(part.pivot)

	var most: int = toms.map(func(it): return it.photos.size()).max()
	for k in most:
		for n in toms.size():
			var his: Array = toms[(n * 7 + 1) % toms.size()].photos
			if k < his.size():
				order.append(int(his[(k + n) % his.size()]))

## The photo that has waited longest, but never one that is on the screen, never a tom somebody is looking
## at while there is another, and rather not one who is next in some window or was just here. `holds` is
## what is on the menu: a fish, a can of tuna, or anything else.
func deal(shown: Array, looked_at: Array, waiting: Array, holds := "") -> int:
	var tom_of := func(n: int) -> int: return int(photos[n].tom)
	var looked := looked_at.map(tom_of)
	var soon_ := waiting.map(tom_of)
	var best := order[0]
	var least := INF
	for k in order.size():
		var n := order[k]
		var tom: int = tom_of.call(n)
		var cost := k + (10000 if n in shown else 0) + (2000 if photos[n].holds != holds else 0) + (1000 if tom in looked else 0) + (30 if tom in soon_ else 0)
		if cost < least:
			least = cost
			best = n
	seen(best)
	for what in ["", "fish", "tuna"]:    # Whoever comes after him can be fetched already.
		for n in order.filter(func(it): return photos[it].holds == what).slice(0, 2 if what == "" else 1):
			soon(n)
	return best

func seen(n: int) -> void:
	order.erase(n)
	order.append(n)

static func spot(it: Array) -> Vector2:
	return Vector2(it[0], it[1])

static func image(name_: String) -> Image:
	var it := Image.load_from_file(ProjectSettings.globalize_path(HOME + name_ + ".webp"))
	it.generate_mipmaps()
	return it

## A picture that stays.
func single(name_: String) -> Texture2D:
	if not _single.has(name_):
		_single[name_] = ImageTexture.create_from_image(image(name_))
	return _single[name_]

func soon(n: int) -> void:
	if _ready_.has(n) or _tasks.has(n):
		return
	var names := [photos[n].name]
	for part in photos[n].parts:
		for face in part.art:
			names.append(part.art[face][0])
	var got := {}
	_tasks[n] = [WorkerThreadPool.add_task(func() -> void:
		for it in names:
			got[it] = image(it)), got]

func take(n: int) -> Dictionary:
	_used.erase(n)
	_used.append(n)
	if not _ready_.has(n):
		soon(n)
		WorkerThreadPool.wait_for_task_completion(_tasks[n][0])
		var made := {}
		for it in _tasks[n][1]:
			made[it] = ImageTexture.create_from_image(_tasks[n][1][it])
		_tasks.erase(n)
		_ready_[n] = made
		while _used.size() > KEEP:
			_ready_.erase(_used.pop_front())
	return _ready_[n]

func close() -> void:
	for it in _tasks.values():
		WorkerThreadPool.wait_for_task_completion(it[0])
	_tasks.clear()

## A layer as a net that can bend. Its color says what it hangs on: r the head, g the body, b that it
## has come loose and leaves the frame.
static func _grid(box: Rect2, part: Dictionary, free := false) -> ArrayMesh:
	var across := clampi(ceili(box.size.x * 12), 2, 9)
	var down := clampi(ceili(box.size.y * 12), 2, 9)
	var tone := Color(0, 0, 1) if free else Color(1 if part.on == "head" else 0, 1 if part.on in ["head", "body"] else 0, 0)
	var points := PackedVector3Array()
	var places := PackedVector2Array()
	var tones := PackedColorArray()
	var order := PackedInt32Array()
	for y in down + 1:
		for x in across + 1:
			var u := Vector2(float(x) / across, float(y) / down)
			points.append(Vector3(box.position.x + box.size.x * u.x, box.position.y + box.size.y * u.y, 0))
			places.append(u)
			tones.append(tone)
			if x < across and y < down:
				var k := y * (across + 1) + x
				order.append_array([k, k + 1, k + across + 1, k + 1, k + across + 2, k + across + 1])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = points
	arrays[Mesh.ARRAY_TEX_UV] = places
	arrays[Mesh.ARRAY_COLOR] = tones
	arrays[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh
