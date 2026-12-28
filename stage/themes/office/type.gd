extends Object
## The letters of 1997: a hand-drawn bitmap face for menus, and outline faces set on the pixel grid without smoothing.

const TALL := 11      ## Rows of the small face. Nine of them stand on the line.
const RISE := 9

static var _faces := {}

static func small() -> FontFile:
	return _known("small", func(): return _cast(1))

## The old screens had no bold small face. They printed the plain one twice, a dot apart.
static func bold() -> FontFile:
	return _known("bold", func(): return _cast(2))

static func outline(name_: String, even := false) -> FontFile:
	return _known(name_ + str(even), _open.bind(name_, even))

static func _known(name_: String, make: Callable) -> FontFile:
	if not _faces.has(name_):
		_faces[name_] = make.call()
	return _faces[name_]

static func _open(name_: String, even: bool) -> FontFile:
	var font := FontFile.new()
	font.load_dynamic_font(ProjectSettings.globalize_path("res://fonts/%s.ttf" % name_))
	font.antialiasing = TextServer.FONT_ANTIALIASING_NONE
	font.hinting = TextServer.HINTING_NORMAL
	font.force_autohinter = even
	font.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
	return font

## `small.txt` holds a row of letters and under each one its dots, eleven rows of them.
static func _cast(times: int) -> FontFile:
	var glyphs := {" ": ["..."]}
	for block in FileAccess.get_file_as_string("res://themes/office/small.txt").strip_edges().split("\n\n"):
		var rows := Array(block.split("\n")).map(func(row): return row.split(" "))
		for n in rows[0].size():
			glyphs[rows[0][n]] = rows.slice(1).map(func(row): return row[n])
	var sheet := Image.create(1024, TALL, false, Image.FORMAT_LA8)
	var font := FontFile.new()
	var size := Vector2i(TALL, 0)
	font.antialiasing = TextServer.FONT_ANTIALIASING_NONE
	font.fixed_size = TALL
	font.set_cache_ascent(0, TALL, RISE)
	font.set_cache_descent(0, TALL, TALL - RISE)
	var x := 0
	for letter in glyphs:
		var wide: int = glyphs[letter][0].length() + times - 1
		for j in glyphs[letter].size():
			for i in glyphs[letter][j].length():
				if glyphs[letter][j][i] == "#":
					for k in times:
						sheet.set_pixel(x + i + k, j, Color.WHITE)
		var code: int = letter.unicode_at(0)
		font.set_glyph_advance(0, TALL, code, Vector2(wide, 0))
		font.set_glyph_offset(0, size, code, Vector2(0, -RISE))
		font.set_glyph_size(0, size, code, Vector2(wide + 1, TALL))
		font.set_glyph_uv_rect(0, size, code, Rect2(x, 0, wide + 1, TALL))
		font.set_glyph_texture_idx(0, size, code, 0)
		x += wide + 2
	font.set_texture_image(0, size, 0, sheet)
	font.fallbacks = [outline("LiberationSans")]   # For letters that this one does not have.
	return font
