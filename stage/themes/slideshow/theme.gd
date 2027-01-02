extends "res://core/theme.gd"
## A classic iPhoto / Ken Burns slideshow of tonight's selected singer photos behind the lyrics.
##
## Reads manifest.json from the singer photo store (default /mnt/storage/karaoke-photos or
## KARAOKE_PHOTOS_DIR), keeps photos that are still selected and within the last 24 hours,
## smoothly pans and zooms each photo across the full stage with overlapping crossfades, and
## renders the karaoke lyrics on top over a subtle legibility scrim.

const WINDOW_SECONDS := 86400.0
const POLL_SECONDS := 1.5
const SLIDE_SECONDS := 7.0
const FADE_SECONDS := 1.8
const REVEAL_SECONDS := 1.6
const ZOOM_MIN := 1.04
const ZOOM_MAX := 1.18
const TEST_PHOTOS_DIR := "res://themes/slideshow/test_photos"

## Bar number at which the screen fades up from dark and begins showing photos.
## 0.0 means photos show immediately from the start of the song.
var start_bar := 0.0
## When true, show bundled stock test photos instead of manifest.json photos.
var use_test_photos := false

var text := Lyrics.new(face("Poppins"))
var back: ShaderMaterial
var slides_layer: Control
var over: Control

var _photos_dir := ""
var _manifest_path := ""
var _manifest_mtime := -1
var _last_wants_test := false
var _poll_timer := 0.0
var _expiry_timer := 0.0
var _reveal := 1.0                       ## 0 = dark screen, 1 = photos fully visible.
var _started := false                    ## Whether start_bar has been reached this song.

var _entries: Array[Dictionary] = []     ## Active 24h selected entries from manifest.json (or test photos).
var _textures := {}                      ## id -> ImageTexture
var _active_ids: Array[String] = []      ## Ordered playlist of ids.
var _cursor := 0
var _step := 0

var _current: Dictionary = {}            ## {id, age, motion}
var _previous: Dictionary = {}           ## {id, age, motion}

func _ready() -> void:
	handoffs = false
	big_face = "Poppins"
	_resolve_options()
	_resolve_photos_dir()

	back = backdrop("""shader_type canvas_item;
uniform float t; uniform float hue; uniform vec2 px; uniform float reveal;
vec3 hsv(float h, float s, float v) { return v * mix(vec3(1.), clamp(abs(fract(h + vec3(0., 2./3., 1./3.)) * 6. - 3.) - 1., 0., 1.), s); }
void fragment() {
	vec2 p = UV * vec2(px.x / max(px.y, 1.), 1.);
	float a = .5 + .5 * sin(p.x * 1.1 + p.y * 1.6 + t * .09);
	float b = .5 + .5 * sin(p.x * -1.4 + p.y * 1.2 - t * .06 + 1.7);
	vec3 c = mix(hsv(hue, .65, .11), hsv(hue + .08, .55, .24), a);
	c = mix(c, hsv(hue - .11, .58, .18), b * .65);
	c *= 1. - .45 * pow(length(UV - .5) * 1.25, 2.4);
	COLOR = vec4(c * reveal, 1.);
}""")

	slides_layer = sheet(-5, _draw_slides)
	over = sheet(5, _over)
	words_on_top()
	_reveal = 0.0 if start_bar > 0.0 else 1.0
	_started = start_bar <= 0.0
	_refresh_manifest(true)

func _resolve_options() -> void:
	var env_start := OS.get_environment("KARAOKE_SLIDESHOW_START_BAR")
	if not env_start.is_empty():
		start_bar = maxf(0.0, env_start.to_float())
	if stage and stage.has_meta("slideshow_start_bar"):
		start_bar = maxf(0.0, float(stage.get_meta("slideshow_start_bar")))

	var env_test := OS.get_environment("KARAOKE_SLIDESHOW_TEST_PHOTOS").to_lower()
	if env_test in ["1", "true", "yes", "on"]:
		use_test_photos = true
	if stage and stage.has_meta("slideshow_test_photos"):
		use_test_photos = bool(stage.get_meta("slideshow_test_photos"))

	# Command-line user args also override (handy for previews and tests).
	for word in OS.get_cmdline_user_args():
		if word.begins_with("--slideshow-start-bar="):
			start_bar = maxf(0.0, word.trim_prefix("--slideshow-start-bar=").to_float())
		elif word == "--slideshow-test-photos" or word == "--slideshow-test-photos=1" or word == "--slideshow-test-photos=true":
			use_test_photos = true
		elif word == "--slideshow-test-photos=0" or word == "--slideshow-test-photos=false":
			use_test_photos = false

func _wants_test_photos() -> bool:
	if use_test_photos:
		return true
	if stage != null and stage.has_meta("slideshow_test_photos"):
		return bool(stage.get_meta("slideshow_test_photos"))
	# Only obey stage.extra when the desk explicitly sent it (never leak stock photos on startup defaults).
	if stage != null and stage.get("_extra_set") == true:
		return bool(stage.extra)
	return false

func _resolve_photos_dir() -> void:
	var env := OS.get_environment("KARAOKE_PHOTOS_DIR")
	if not env.is_empty():
		_photos_dir = env
	elif DirAccess.dir_exists_absolute("/mnt/storage/karaoke-photos") or FileAccess.file_exists("/mnt/storage/karaoke-photos/manifest.json"):
		_photos_dir = "/mnt/storage/karaoke-photos"
	else:
		var home := OS.get_environment("HOME")
		_photos_dir = home.path_join(".config/karaoke-playground-four/photos")
	_manifest_path = _photos_dir.path_join("manifest.json")

func new_song() -> void:
	back.set_shader_parameter("hue", 0.56 + 0.34 * hash01(stage.song.id))
	_started = start_bar <= 0.0
	_reveal = 1.0 if _started else 0.0
	_current = {}
	_previous = {}
	_cursor = 0
	if _started and not _active_ids.is_empty():
		_start_slide(_active_ids[0], false)
		_cursor = 1 % _active_ids.size()

func tick(delta: float) -> void:
	back.set_shader_parameter("t", stage.clock)
	back.set_shader_parameter("px", stage.size)

	# Dark-start gate: stay dark until stage.bar reaches start_bar, then smoothly reveal photos.
	if not _started and stage.bar >= start_bar:
		_started = true
		if _current.is_empty() and not _active_ids.is_empty():
			_cursor = _cursor % _active_ids.size()
			_start_slide(_active_ids[_cursor], false)
			_cursor = (_cursor + 1) % _active_ids.size()

	var target_reveal := 1.0 if _started else 0.0
	if _reveal != target_reveal:
		var step := delta / REVEAL_SECONDS
		_reveal = move_toward(_reveal, target_reveal, step)
	back.set_shader_parameter("reveal", _reveal)

	_poll_timer += delta
	_expiry_timer += delta
	if _poll_timer >= POLL_SECONDS:
		_poll_timer = 0.0
		_refresh_manifest(false)
	elif _expiry_timer >= 30.0:
		_expiry_timer = 0.0
		_refresh_manifest(true)

	if _started:
		_advance_slideshow(delta)
	slides_layer.queue_redraw()
	over.queue_redraw()

func _refresh_manifest(force: bool) -> void:
	var wants_test := _wants_test_photos()
	if wants_test != _last_wants_test:
		_last_wants_test = wants_test
		force = true
		_manifest_mtime = -1
	if wants_test:
		if not force and not _active_ids.is_empty() and _manifest_mtime == -2:
			return
		_manifest_mtime = -2
		_load_test_photos()
		return

	if not FileAccess.file_exists(_manifest_path):
		if not _active_ids.is_empty():
			_entries.clear()
			_active_ids.clear()
			_textures.clear()
			_current = {}
			_previous = {}
		return

	var mtime := FileAccess.get_modified_time(_manifest_path)
	if not force and mtime == _manifest_mtime:
		return
	_manifest_mtime = mtime

	var raw_text := FileAccess.get_file_as_string(_manifest_path)
	var parsed = JSON.parse_string(raw_text)
	if not (parsed is Dictionary) or not (parsed.get("photos") is Array):
		return

	var now := Time.get_unix_time_from_system()
	var cutoff := now - float(parsed.get("window_seconds", WINDOW_SECONDS))
	var fresh_entries: Array[Dictionary] = []
	var fresh_ids: Array[String] = []
	var allowed := {}

	for item in parsed.photos:
		if not (item is Dictionary):
			continue
		if not bool(item.get("selected", true)):
			continue
		var created := float(item.get("created_at", 0.0))
		if created < cutoff:
			continue
		var id := str(item.get("id", ""))
		var filename := str(item.get("filename", ""))
		if id.is_empty() or filename.is_empty():
			continue
		var full_path := _photos_dir.path_join(filename)
		fresh_entries.append({id = id, path = full_path, created_at = created})
		fresh_ids.append(id)
		allowed[id] = full_path

	_apply_entries(fresh_entries, fresh_ids, allowed)

func _load_test_photos() -> void:
	var dir_path := ProjectSettings.globalize_path(TEST_PHOTOS_DIR)
	var files := PackedStringArray()
	if DirAccess.dir_exists_absolute(dir_path):
		for f in DirAccess.get_files_at(dir_path):
			var lower := f.to_lower()
			if lower.ends_with(".jpg") or lower.ends_with(".jpeg") or lower.ends_with(".png") or lower.ends_with(".webp"):
				files.append(f)
	files.sort()
	var fresh_entries: Array[Dictionary] = []
	var fresh_ids: Array[String] = []
	var allowed := {}
	for f in files:
		var id := "test:" + f
		var full_path := dir_path.path_join(f)
		fresh_entries.append({id = id, path = full_path, created_at = 0.0})
		fresh_ids.append(id)
		allowed[id] = full_path
	_apply_entries(fresh_entries, fresh_ids, allowed)

func _apply_entries(fresh_entries: Array[Dictionary], fresh_ids: Array[String], allowed: Dictionary) -> void:
	# Keep textures bounded to currently eligible photos.
	for cached_id in _textures.keys():
		if not allowed.has(cached_id):
			_textures.erase(cached_id)

	_entries = fresh_entries
	_active_ids = fresh_ids

	if _active_ids.is_empty():
		_current = {}
		_previous = {}
		_cursor = 0
		return

	if not _previous.is_empty() and not allowed.has(_previous.id):
		_previous = {}

	if _started and (_current.is_empty() or not allowed.has(_current.id)):
		_cursor = _cursor % _active_ids.size()
		_start_slide(_active_ids[_cursor], false)
		_cursor = (_cursor + 1) % _active_ids.size()

func _advance_slideshow(delta: float) -> void:
	if not _current.is_empty():
		_current.age = float(_current.age) + delta
	if not _previous.is_empty():
		_previous.age = float(_previous.age) + delta
		if float(_previous.age) >= SLIDE_SECONDS + FADE_SECONDS:
			_previous = {}

	if _active_ids.is_empty():
		return

	if _current.is_empty():
		_cursor = _cursor % _active_ids.size()
		_start_slide(_active_ids[_cursor], false)
		_cursor = (_cursor + 1) % _active_ids.size()
		return

	if float(_current.age) >= SLIDE_SECONDS:
		if _active_ids.size() == 1:
			# Keep gently drifting on a single photo with a fresh Ken Burns path.
			_start_slide(_active_ids[0], true)
		else:
			var next_id := _active_ids[_cursor % _active_ids.size()]
			if next_id == _current.id and _active_ids.size() > 1:
				_cursor = (_cursor + 1) % _active_ids.size()
				next_id = _active_ids[_cursor]
			_cursor = (_cursor + 1) % _active_ids.size()
			_start_slide(next_id, true)

func _start_slide(photo_id: String, crossfade: bool) -> void:
	if crossfade and not _current.is_empty():
		_previous = _current.duplicate(true)
	else:
		_previous = {}
	_step += 1
	_current = {
		id = photo_id,
		age = 0.0,
		motion = _make_motion(photo_id, _step),
	}
	_ensure_texture(photo_id)

func _make_motion(photo_id: String, step_index: int) -> Dictionary:
	var h := hash01(photo_id + ":" + str(step_index))
	var zoom_in := (step_index % 2 == 0)
	var z0 := ZOOM_MIN if zoom_in else ZOOM_MAX
	var z1 := ZOOM_MAX if zoom_in else ZOOM_MIN
	var pan_x0 := 0.15 + 0.7 * fposmod(h * 1.7, 1.0)
	var pan_y0 := 0.15 + 0.7 * fposmod(h * 2.9, 1.0)
	var pan_x1 := clampf(1.0 - pan_x0 + (fposmod(h * 3.7, 1.0) - 0.5) * 0.25, 0.05, 0.95)
	var pan_y1 := clampf(1.0 - pan_y0 + (fposmod(h * 5.3, 1.0) - 0.5) * 0.25, 0.05, 0.95)
	return {
		zoom_from = z0,
		zoom_to = z1,
		pan_from = Vector2(pan_x0, pan_y0),
		pan_to = Vector2(pan_x1, pan_y1),
	}

func _ensure_texture(photo_id: String) -> ImageTexture:
	if _textures.has(photo_id):
		return _textures[photo_id]
	for entry in _entries:
		if entry.id == photo_id:
			var path := str(entry.path)
			if not FileAccess.file_exists(path):
				return null
			var img := Image.load_from_file(path)
			if img == null or img.is_empty():
				return null
			var tex := ImageTexture.create_from_image(img)
			_textures[photo_id] = tex
			return tex
	return null

## Compute the destination Rect2 for a classic Ken Burns aspect-fill pan-and-zoom frame.
static func compute_ken_burns_rect(tex_size: Vector2, view_size: Vector2, progress: float, motion: Dictionary) -> Rect2:
	if tex_size.x <= 0.0 or tex_size.y <= 0.0 or view_size.x <= 0.0 or view_size.y <= 0.0:
		return Rect2(Vector2.ZERO, view_size)
	var t := clampf(progress, 0.0, 1.0)
	var smooth := t * t * (3.0 - 2.0 * t)
	var ease_t := lerpf(t, smooth, 0.55)
	var zoom := lerpf(float(motion.get("zoom_from", ZOOM_MIN)), float(motion.get("zoom_to", ZOOM_MAX)), ease_t)
	var base_scale := maxf(view_size.x / tex_size.x, view_size.y / tex_size.y)
	var draw_size := tex_size * (base_scale * zoom)
	var slack := draw_size - view_size
	var pan_from: Vector2 = motion.get("pan_from", Vector2(0.2, 0.3))
	var pan_to: Vector2 = motion.get("pan_to", Vector2(0.8, 0.7))
	var pan := pan_from.lerp(pan_to, ease_t)
	var pos := Vector2(-slack.x * pan.x, -slack.y * pan.y)
	return Rect2(pos, draw_size)

func _draw_slide(canvas: Control, slide: Dictionary, alpha: float) -> void:
	if slide.is_empty() or alpha <= 0.001:
		return
	var tex := _ensure_texture(str(slide.id))
	if tex == null:
		return
	var total := SLIDE_SECONDS + FADE_SECONDS
	var progress := clampf(float(slide.age) / total, 0.0, 1.0)
	var dest := compute_ken_burns_rect(tex.get_size(), stage.size, progress, slide.motion)
	canvas.draw_texture_rect(tex, dest, false, Color(1, 1, 1, alpha))

func _draw_slides(canvas: Control) -> void:
	if _current.is_empty() or _reveal <= 0.001:
		return
	var fade := clampf(float(_current.age) / FADE_SECONDS, 0.0, 1.0)
	var has_prev := not _previous.is_empty() and fade < 1.0
	if has_prev:
		_draw_slide(canvas, _previous, _reveal)
		_draw_slide(canvas, _current, fade * _reveal)
	else:
		_draw_slide(canvas, _current, _reveal)

func _box(i: int) -> Rect2:
	var rect: Rect2 = rects[i]
	return Rect2(rect.position + rect.size * Vector2(0.05, 0.14), rect.size * Vector2(0.90, 0.72))

func word_spot(i: int, id: int) -> Vector2:
	var known = text.spot(i, id)
	return known if known != null else target(i)

func target(i: int) -> Vector2:
	return rects[i].get_center()

func paint_words(canvas: Control, i: int, alpha: float) -> void:
	var lane = stage.lanes[i]
	var rect: Rect2 = rects[i]
	var look := func(line: Dictionary) -> Dictionary:
		var pair: Array = lane.role_colors(line.role)
		var tone: Color = lane.color.lerp(Color.WHITE, 0.12) if pair.is_empty() else pair[1]
		return {
			base = Color.WHITE if pair.is_empty() else pair[0].lightened(0.25),
			lit = tone,
			rim = Color(0.02, 0.02, 0.06),
			edge = 0.20,
			pop = 0.0,
			lift = 0.0,
		}
	text.read(
		canvas,
		lane,
		stage,
		_box(i),
		int(minf(rect.size.y * 0.16, rect.size.x * 0.066) * (0.85 if rects.size() == 1 else 1.0)),
		look,
		alpha
	)

func _over(canvas: Control) -> void:
	var unit: float = stage.size.y / 1080.0
	# Subtle legibility scrim so lyrics stay crisp in front of bright singer photos.
	canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0.01, 0.01, 0.03, (0.34 * _reveal) if not _current.is_empty() else 0.0))

	if rects.size() > 1:
		for i in rects:
			var rect: Rect2 = rects[i]
			if rect.position.y > 0:
				canvas.draw_rect(
					Rect2(rect.position + Vector2(rect.size.x * 0.03, -unit), Vector2(rect.size.x * 0.94, 2 * unit)),
					Color(1, 1, 1, 0.18)
				)

	var card := title_card()
	if card > 0:
		canvas.draw_rect(Rect2(Vector2.ZERO, stage.size), Color(0, 0, 0.02, 0.52 * card))
		var px := int(110 * unit)
		while px > 30 and text.width(stage.song.title, px) > stage.size.x * 0.88:
			px = int(px * 0.92)
		var mid: Vector2 = stage.size / 2
		text.say(canvas, stage.song.title, mid - Vector2(0, 30 * unit), px, Color(1, 1, 1, card), Color(0.02, 0.02, 0.06, card), int(px * 0.12))
		if stage.song.artist:
			text.say(canvas, stage.song.artist, mid + Vector2(0, px * 0.75), int(46 * unit), Color(1, 1, 1, 0.85 * card), Color(0.02, 0.02, 0.06, card), int(6 * unit))
