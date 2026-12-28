extends Object
## The type of a web page of 2001. DejaVu Sans is the free sister of the face that every such page asked
## for. The file is shipped as it is. In memory it gets the other one's widths and its I and J with bars,
## and it forgets kerning and joined letters, as browsers did then.

## Thousandths of the type size, from the space to the tilde. The slash is an exception: this one is narrower.
const PLAIN := [352,394,459,818,636,1076,727,269,454,454,636,818,364,454,364,454,636,636,636,636,636,636,636,636,636,636,454,454,818,818,818,545,
	1000,684,686,698,771,632,575,775,751,421,455,693,557,843,748,787,603,787,695,684,616,732,684,989,685,615,685,454,454,454,818,636,
	636,601,623,521,623,596,352,623,633,274,344,592,274,973,633,607,623,623,427,521,394,633,592,818,592,592,525,635,454,635,818]
const BOLD := [342,402,587,867,711,1272,862,332,543,543,711,867,361,480,361,560,711,711,711,711,711,711,711,711,711,711,402,402,867,867,867,617,
	964,776,762,724,830,683,650,811,837,546,555,771,637,948,847,850,733,850,782,710,682,812,764,1128,764,737,692,543,689,543,867,711,
	711,668,699,588,699,664,422,699,712,342,403,671,342,1058,712,687,699,699,497,593,456,712,650,979,669,651,597,711,543,711,867]
const BARRED := {"DejaVuSans": [6015, 5995], "DejaVuSans-Bold": [5995, 5975], "DejaVuSans-BoldOblique": []}   ## The glyphs with bars: I and J.

static var _made := {}

static func plain() -> FontFile: return _face("DejaVuSans", PLAIN)
static func bold() -> FontFile: return _face("DejaVuSans-Bold", BOLD)
static func slanted() -> FontFile: return _face("DejaVuSans-BoldOblique", BOLD)

## Buttons and lists were drawn by the system, in its own face.
static func system() -> FontFile:
	if not _made.has("system"):
		_made.system = _open(FileAccess.get_file_as_bytes("res://fonts/LiberationSans-Regular.ttf"))
	return _made.system

static func _open(raw: PackedByteArray) -> FontFile:
	var font := FontFile.new()
	font.data = raw
	font.antialiasing = TextServer.FONT_ANTIALIASING_GRAY
	font.hinting = TextServer.HINTING_NORMAL
	font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
	return font

static func _face(name: String, widths: Array) -> FontFile:
	if not _made.has(name):
		_made[name] = _open(_fitted(FileAccess.get_file_as_bytes("res://fonts/%s.ttf" % name), widths, BARRED[name]))
	return _made[name]

static func _fitted(raw: PackedByteArray, widths: Array, barred: Array) -> PackedByteArray:
	var tables := {}
	for n in _read(raw, 4, 2):
		var at := 12 + 16 * n
		var tag := raw.slice(at, at + 4).get_string_from_ascii()
		tables[tag] = _read(raw, at + 8, 4)
		if tag in ["GPOS", "GSUB", "kern"]:
			raw[at] = 120   # A table that nobody asks for.
	var glyphs := _glyphs(raw, tables.cmap)
	for k in barred.size():
		var letter: int = glyphs[73 + k]
		for table: int in [tables.loca, tables.hmtx]:
			for b in 4:
				raw[table + 4 * letter + b] = raw[table + 4 * int(barred[k]) + b]
	for k in widths.size():
		var at: int = tables.hmtx + 4 * glyphs[32 + k]
		var was := _read(raw, at, 2)
		var now := roundi(widths[k] * 2.048)
		_write(raw, at, now)
		_write(raw, at + 2, _read(raw, at + 2, 2) + (now - was) / 2)   # The letter stays in its middle.
	return raw

## Letter -> glyph, for plain Latin, from the font's own map.
static func _glyphs(raw: PackedByteArray, cmap: int) -> Dictionary:
	var found := {}
	for n in _read(raw, cmap + 2, 2):
		var part := cmap + _read(raw, cmap + 8 + 8 * n, 4)
		if _read(raw, part, 2) != 4:
			continue
		var twice := _read(raw, part + 6, 2)
		for k in twice / 2:
			var last := _read(raw, part + 14 + 2 * k, 2)
			var first := _read(raw, part + 16 + twice + 2 * k, 2)
			var shift := _read(raw, part + 16 + 2 * twice + 2 * k, 2)
			var way := part + 16 + 3 * twice + 2 * k
			var hop := _read(raw, way, 2)
			for c in range(maxi(first, 32), mini(last, 126) + 1):
				found[c] = ((_read(raw, way + hop + 2 * (c - first), 2) if hop else c) + shift) & 0xffff
		break
	return found

static func _read(raw: PackedByteArray, at: int, bytes: int) -> int:
	var value := 0
	for b in bytes:
		value = value << 8 | raw[at + b]
	return value

static func _write(raw: PackedByteArray, at: int, value: int) -> void:
	raw[at] = value >> 8 & 255
	raw[at + 1] = value & 255
