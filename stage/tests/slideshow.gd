extends SceneTree
## Headless reliability checks for the slideshow theme:
##   1. Ken Burns aspect-fill math never leaves gaps for any aspect ratio or zoom direction.
##   2. Bundled stock test photos are NEVER loaded by default (even if stage.extra starts true without _extra_set).
##   3. Manifest filtering enforces selected==true and 24h window, and live reload evicts unselected photos.
##   4. Dark-start (start_bar) keeps _reveal at 0 until start_bar is reached, then fades smoothly to 1.
##   5. Crossfade transition activates when advancing past SLIDE_SECONDS.

const Slideshow := preload("res://themes/slideshow/theme.gd")

class MockTakeover extends Node:
	func opened(_i: int) -> float: return 0.0

class MockLens extends Node:
	func bends(_i: int) -> bool: return false

class MockStage extends Node:
	var lanes: Array = []
	var cast: Array[int] = [0]
	var song := {id = "test-song", title = "Test", artist = "Tester"}
	var bar := 0.0
	var clock := 0.0
	var song_at := 0.0
	var size := Vector2(1920, 1080)
	var extra := true        ## Deliberately true like main.gd startup default!
	var _extra_set := false  ## Desk has NOT explicitly sent `extra` yet.
	var witness = null
	var takeover := MockTakeover.new()
	var lens := MockLens.new()

func _expect(cond: bool, msg: String) -> bool:
	if not cond:
		printerr("FAIL: ", msg)
	return cond

func _init() -> void:
	var ok := true

	# 1. Ken Burns aspect-fill coverage across aspect ratios & zoom directions.
	var view := Vector2(1920, 1080)
	for zoom_pair in [[1.04, 1.18], [1.18, 1.04]]:
		var motion := {
			zoom_from = zoom_pair[0],
			zoom_to = zoom_pair[1],
			pan_from = Vector2(0.0, 0.0),
			pan_to = Vector2(1.0, 1.0),
		}
		for tex in [Vector2(1600, 1200), Vector2(1080, 1920), Vector2(1920, 1080), Vector2(2560, 1080)]:
			for p in [0.0, 0.25, 0.5, 0.75, 1.0]:
				var r := Slideshow.compute_ken_burns_rect(tex, view, p, motion)
				ok = _expect(
					r.position.x <= 0.01 and r.position.y <= 0.01 and r.end.x >= view.x - 0.01 and r.end.y >= view.y - 0.01,
					"Ken Burns rect gap for tex=%s zoom=%s p=%s rect=%s" % [tex, zoom_pair, p, r]
				) and ok

	var r0 := Slideshow.compute_ken_burns_rect(Vector2(1600, 1200), view, 0.0, {zoom_from = 1.04, zoom_to = 1.18, pan_from = Vector2(0.1, 0.2), pan_to = Vector2(0.9, 0.8)})
	var r1 := Slideshow.compute_ken_burns_rect(Vector2(1600, 1200), view, 1.0, {zoom_from = 1.04, zoom_to = 1.18, pan_from = Vector2(0.1, 0.2), pan_to = Vector2(0.9, 0.8)})
	ok = _expect(r1.size.x > r0.size.x, "Expected zoom-in to grow width: %s -> %s" % [r0.size.x, r1.size.x]) and ok

	# 2. Test photos MUST stay OFF by default even if stage.extra starts true with _extra_set=false.
	var tmp_dir := "/mnt/storage/holmes-tmp/godot-slideshow-test-%d" % Time.get_ticks_usec()
	DirAccess.make_dir_recursive_absolute(tmp_dir)
	var manifest_path := tmp_dir.path_join("manifest.json")
	var now := Time.get_unix_time_from_system()
	var img_a := tmp_dir.path_join("a.png")
	var img_b := tmp_dir.path_join("b.png")
	var sample := Image.create(64, 64, false, Image.FORMAT_RGB8)
	sample.fill(Color.RED)
	sample.save_png(img_a)
	sample.fill(Color.BLUE)
	sample.save_png(img_b)

	var stage := MockStage.new()
	var theme := Slideshow.new()
	theme.stage = stage
	theme._photos_dir = tmp_dir
	theme._manifest_path = manifest_path
	theme.start_bar = 0.0
	theme._started = true
	theme._reveal = 1.0
	theme.back = ShaderMaterial.new()
	theme.slides_layer = Control.new()
	theme.over = Control.new()

	ok = _expect(not theme._wants_test_photos(), "Test photos leaked when _extra_set=false!") and ok
	theme._refresh_manifest(true)
	ok = _expect(theme._active_ids.is_empty(), "Missing manifest should leave slideshow empty, got %s" % [theme._active_ids]) and ok

	# Explicit desk opt-in enables test photos; explicit opt-out disables them again.
	stage._extra_set = true
	stage.extra = true
	ok = _expect(theme._wants_test_photos(), "Explicit stage.extra=true should enable test photos") and ok
	stage.extra = false
	ok = _expect(not theme._wants_test_photos(), "Explicit stage.extra=false should disable test photos") and ok

	# 3. Manifest filtering: keeps only selected && within 24h; evicts on unselect.
	var payload := {
		version = 1,
		window_seconds = 86400,
		photos = [
			{id = "recent_ok", filename = "a.png", created_at = now - 60, selected = true},
			{id = "recent_ok2", filename = "b.png", created_at = now - 30, selected = true},
			{id = "recent_hidden", filename = "a.png", created_at = now - 20, selected = false},
			{id = "expired_ok", filename = "b.png", created_at = now - 90000, selected = true},
		]
	}
	var f := FileAccess.open(manifest_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(payload))
	f.close()
	theme._refresh_manifest(true)
	ok = _expect(theme._active_ids.size() == 2, "Expected 2 active photos, got %s" % [theme._active_ids]) and ok
	for id in theme._active_ids:
		ok = _expect(not id.begins_with("test:"), "Found test photo in production manifest run: %s" % id) and ok

	# 4. Crossfade progression across multiple photos.
	var first_id: String = str(theme._current.id)
	theme._advance_slideshow(Slideshow.SLIDE_SECONDS + 0.1)
	ok = _expect(not theme._previous.is_empty(), "Expected _previous slide populated during crossfade") and ok
	ok = _expect(str(theme._current.id) != first_id, "Expected slideshow to advance to second photo") and ok

	# Unselect everything -> clears active list & textures.
	var empty_payload := {
		version = 1,
		window_seconds = 86400,
		photos = [
			{id = "recent_ok", filename = "a.png", created_at = now - 60, selected = false},
			{id = "recent_ok2", filename = "b.png", created_at = now - 30, selected = false},
		]
	}
	f = FileAccess.open(manifest_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(empty_payload))
	f.close()
	theme._refresh_manifest(true)
	ok = _expect(theme._active_ids.is_empty() and theme._current.is_empty(), "Expected empty slideshow after unselecting all") and ok

	# 5. Dark-start (start_bar) gate.
	theme.start_bar = 4.0
	theme._started = false
	theme._reveal = 0.0
	stage.bar = 2.0
	theme.tick(0.5)
	ok = _expect(not theme._started and theme._reveal == 0.0, "Screen should stay dark before start_bar") and ok
	stage.bar = 4.0
	theme.tick(0.5)
	ok = _expect(theme._started and theme._reveal > 0.0, "Screen should begin fading up at start_bar") and ok

	# Cleanup temp dir
	DirAccess.remove_absolute(img_a)
	DirAccess.remove_absolute(img_b)
	DirAccess.remove_absolute(manifest_path)
	DirAccess.remove_absolute(tmp_dir)
	theme.slides_layer.free()
	theme.over.free()
	theme.free()
	stage.takeover.free()
	stage.lens.free()
	stage.free()

	print("slideshow reliability ok=", ok)
	quit(0 if ok else 1)
