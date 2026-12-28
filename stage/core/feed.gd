extends RefCounted
## The block of shared memory that the desk's native engine keeps current.
## Its layout is native/StageFeed.h. A film replays the same blocks from a file, one per frame.

const SIZE := 2840
const LANES := 80
const LANE := 48
const MARKS := 272
const MARK := 40
const RING := 64
const TAIL := 2832
const MAGIC := 0x4754534b

var path := ""
var film: FileAccess
var playing := false
var bar := 0.0
var rate := 0.0            ## Bars in a second.
var at := 0                ## Nanoseconds on the desk's clock.
var now := 0
var jumps := 0
var music := PackedFloat32Array([0, 0, 0, 0])
var lanes: Array[Dictionary] = []
var fresh: Array[Dictionary] = []  ## Marks since the last read.
var ended := false
var _told := -1

func _init() -> void:
	for i in 4:
		lanes.append(dict_for(PackedByteArray(), 0))

func dict_for(b: PackedByteArray, o: int) -> Dictionary:
	if b.is_empty():
		return {voice = 0.0, pitch = -1.0, clarity = 0.0, want = -1.0, on_pitch = 0.0, power = 0.0,
			streak = 0, landed = 0, singing = false, character = 0}
	return {voice = b.decode_float(o), pitch = b.decode_float(o + 4), clarity = b.decode_float(o + 8),
		want = b.decode_float(o + 12), on_pitch = b.decode_float(o + 16), power = b.decode_float(o + 20),
		streak = b.decode_u32(o + 24), landed = b.decode_u32(o + 28),
		singing = b.decode_s32(o + 32) != 0, character = b.decode_s32(o + 36)}

func read() -> bool:
	var b := PackedByteArray()
	if film:
		b = film.get_buffer(SIZE)
		if b.size() < SIZE:
			ended = true
			return false
	else:
		if path.is_empty():
			return false
		# A fresh handle each time: a kept one would answer from its own buffer.
		for attempt in 4:
			b = FileAccess.get_file_as_bytes(path)
			if b.size() == SIZE and b.decode_u32(8) == b.decode_u32(TAIL):
				break
			b = PackedByteArray()
	if b.size() != SIZE or b.decode_u32(0) != MAGIC:
		return false
	playing = b.decode_u32(12) != 0
	bar = b.decode_double(16)
	rate = b.decode_double(24)
	at = b.decode_s64(32)
	now = b.decode_s64(40)
	jumps = b.decode_u32(48)
	for i in 4:
		music[i] = clampf(b.decode_float(56 + 4 * i), 0, 1)
		lanes[i] = dict_for(b, LANES + LANE * i)
	var marks := b.decode_u32(52)
	if _told < 0 or marks < _told:
		_told = marks  # The stage has just joined. Old hits are not news.
	fresh.clear()
	for n in range(maxi(_told, marks - RING), marks):
		var o := MARKS + MARK * (n % RING)
		fresh.append({id = b.decode_s64(o), bar = b.decode_double(o + 8), lane = b.decode_s32(o + 16),
			kind = b.decode_s32(o + 20), grade = b.decode_s32(o + 24), late = b.decode_float(o + 28),
			share = b.decode_float(o + 32), streak = b.decode_u32(o + 36)})
	_told = marks
	return true
