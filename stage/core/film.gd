extends RefCounted
## A real film for a theme to stand in front of. ffmpeg decodes it in a process of its own, at a low
## priority, and hands over raw pictures; a thread here collects them. So a slow disk or a busy
## processor can only ever make a picture late, never hold up the drawing or the sound.
##
## The films are not part of the source. linux-four/stage_films.py says where they are and cuts them.

const AHEAD := 8           ## Pictures kept ready.
const EVERY := 45.0        ## In a long scene a song may open at any multiple of this, in seconds.

var luma: ImageTexture     ## Brightness, and
var chroma: ImageTexture   ## color at half the size, as they are on the disc. PICTURE puts them together.
var up: Image              ## The brightness of the picture that is up, as it came from the film.
var on := 0.0              ## 0 while there is nothing to show yet, and then to 1.
var broken := false
var thrift := false        ## Every other picture of a fast film.
var card := {}             ## What stage_films.py wrote down about the film.

var _path := ""
var _legs: Array = []      ## [first picture, how many], in the order they are shown.
var _began := -1.0
var _shown := -1
var _ready: Array = []     ## [number, luma, chroma]
var _lock := Mutex.new()
var _room := Semaphore.new()
var _come := Semaphore.new()
var _thread: Thread
var _stop := false
var _pids: Array[int] = []

## Limited-range BT.709, which is what every one of the films is in.
const PICTURE := """
uniform sampler2D film_y : filter_linear, repeat_disable; uniform sampler2D film_c : filter_linear, repeat_disable; uniform float film_on;
float grey(vec2 uv) { return (texture(film_y, uv).r - .0627) * 1.1644; }
vec3 film(vec2 uv, float y) {
	vec2 c = (texture(film_c, uv).rg - .5020) * 1.1384;
	return clamp(vec3(y + 1.5748 * c.y, y - .1873 * c.x - .4681 * c.y, y + 1.8556 * c.x), 0., 1.) * film_on;
}
"""

static func folder() -> String:
	var named := OS.get_environment("KARAOKE_FILM_FOLDER")
	if named:
		return named
	var home := OS.get_environment("HOME")
	var config := OS.get_environment("XDG_CONFIG_HOME")
	var note := (config if config else home + "/.config") + "/karaokeclash/films"
	if FileAccess.file_exists(note):
		return FileAccess.get_file_as_string(note).split("\n")[0].strip_edges()
	return home + "/.local/share/karaokeclash/films"

## Show a film from one of its openings. The same `pick`, from 0 to 1, is always the same one.
func play(name_: String, pick: float) -> void:
	close()
	_path = folder().path_join(name_ + ".mp4")
	var about = JSON.parse_string(FileAccess.get_file_as_string(folder().path_join(name_ + ".json"))) if FileAccess.file_exists(_path) else null
	broken = not about is Dictionary
	if broken:
		return
	card = about
	_legs = legs(card, pick)
	_began = -1.0
	_shown = -1
	_stop = false
	_ready.clear()
	_room = Semaphore.new()
	_come = Semaphore.new()
	for k in AHEAD:
		_room.post()
	_thread = Thread.new()
	_thread.start(_collect)

static func rate_of(about: Dictionary) -> float:
	return float(about.rate[0]) / float(about.rate[1])

## The order of the film's parts for one song: from an opening to the end, and around again. A film with
## a part that nobody may miss shows one scene, then that part, and then the others.
static func legs(about: Dictionary, pick: float) -> Array:
	var opens := []
	for n in about.scenes.size():
		var scene: Dictionary = about.scenes[n]
		if not scene.opens:
			continue
		opens.append([n, int(scene.at)])
		var step := roundi(EVERY * rate_of(about))
		if not about.then:
			for at in range(int(scene.at) + step, int(scene.at + scene.frames) - step, step):
				opens.append([n, at])
	var first: Array = opens[clampi(int(pick * opens.size()), 0, opens.size() - 1)]
	if not about.then:
		return [[first[1], int(about.frames) - first[1]], [0, int(about.frames)]]
	var order := [first[0]]
	for n in about.scenes.size():
		if about.scenes[n].name == about.then and n != first[0]:
			order.append(n)
	for k in about.scenes.size():
		var n: int = (first[0] + k) % about.scenes.size()
		if not n in order:
			order.append(n)
	return order.map(func(n): return [int(about.scenes[n].at), int(about.scenes[n].frames)])

## Bring the picture up to date. A film of the stage itself waits for exactly the right one.
func tick(clock: float, delta: float, wait: bool) -> void:
	if broken or not _thread:
		on = 0.0
		return
	if _began < 0:
		_began = clock
	var due := int((clock - _began) * rate_of(card) + 0.001)
	var next = null
	while _shown < due:
		if wait:
			_come.wait()
		_lock.lock()
		var it = _ready.pop_front() if _ready and _ready[0][0] <= due else null
		_lock.unlock()
		if it == null:
			break
		next = it
		_shown = it[0]
		_room.post()
	if not wait and due - _shown > AHEAD * 2:
		_began = clock - (_shown + 1) / rate_of(card)  # It fell behind. Go on from here and skip nothing.
	if next == null or (thrift and luma and rate_of(card) > 40 and next[0] % 2):
		pass
	elif luma and luma.get_size() == Vector2(next[1].get_size()):
		up = next[1]
		luma.update(next[1])
		chroma.update(next[2])
	else:
		up = next[1]
		luma = ImageTexture.create_from_image(next[1])
		chroma = ImageTexture.create_from_image(next[2])
	if luma:
		on = 1.0 if wait else minf(1.0, on + delta * 4)

## How far into the film the picture on show is, in seconds.
func here() -> float:
	if _legs.is_empty():
		return 0.0
	var n := maxi(_shown, 0)
	var turn := 0
	while n >= _legs[turn][1]:
		n -= _legs[turn][1]
		turn = (turn + 1) % _legs.size()
	return (_legs[turn][0] + n) / rate_of(card)

func dress(look: ShaderMaterial) -> void:
	look.set_shader_parameter("film_on", on)
	if luma:
		look.set_shader_parameter("film_y", luma)
		look.set_shader_parameter("film_c", chroma)

func close() -> void:
	if not _thread:
		return
	_lock.lock()
	_stop = true
	for pid in _pids:
		OS.kill(pid)
	_lock.unlock()
	_room.post()
	_thread.wait_to_finish()
	_thread = null

# Everything below runs in the thread.

func _start(leg: Array) -> Dictionary:
	var run := OS.execute_with_pipe("nice", ["-n", "10", "ffmpeg", "-nostdin", "-v", "error", "-threads", "2",
		"-ss", "%.5f" % (leg[0] / rate_of(card)), "-i", _path, "-an", "-frames:v", str(leg[1]), "-f", "rawvideo", "-pix_fmt", "nv12", "pipe:1"])
	if run:
		_lock.lock()
		_pids.append(run.pid)
		if _stop:
			OS.kill(run.pid)
		_lock.unlock()
	return run

func _collect() -> void:
	var wide := int(card.size[0])
	var high := int(card.size[1])
	var size := wide * high * 3 / 2
	var number := 0
	var turn := 0
	var now := _start(_legs[0])
	while now and not _stop:
		var left: int = _legs[turn][1]
		var after := {}
		var got := 0
		while not _stop:
			var bytes := PackedByteArray()
			while bytes.size() < size:
				var some: PackedByteArray = now.stdio.get_buffer(size - bytes.size())
				if some.is_empty():
					break
				bytes.append_array(some)
			if bytes.size() < size:
				break
			var picture := [number, Image.create_from_data(wide, high, false, Image.FORMAT_L8, bytes.slice(0, wide * high)),
				Image.create_from_data(wide / 2, high / 2, false, Image.FORMAT_RG8, bytes.slice(wide * high))]
			_room.wait()
			_lock.lock()
			_ready.append(picture)
			_lock.unlock()
			_come.post()
			number += 1
			got += 1
			if not after and left - got < 90:
				after = _start(_legs[(turn + 1) % _legs.size()])  # The next part has its first pictures ready in time.
		_end(now)
		turn = (turn + 1) % _legs.size()
		now = after if after or got == 0 else _start(_legs[turn])
	if now:
		_end(now)
	if not _stop:
		broken = true
		_come.post()  # Nobody has to wait for a picture that never comes.

func _end(run: Dictionary) -> void:
	run.stdio.close()
	run.stderr.close()
	OS.kill(run.pid)
	_lock.lock()
	_pids.erase(run.pid)
	_lock.unlock()
