extends Node
## The singers' screen. The desk sends words and choices as lines of JSON; the native engine sends
## the clock, voices and hits through shared memory. This only draws.

const Feed := preload("res://core/feed.gd")
const Lane := preload("res://core/lane.gd")
const Governor := preload("res://core/governor.gd")
const Preview := preload("res://core/preview.gd")
const Curtain := preload("res://core/curtain.gd")
const Handoff := preload("res://core/handoff.gd")
const Takeover := preload("res://core/takeover.gd")
const Extras := preload("res://core/extras.gd")
const Lens := preload("res://core/lens.gd")
const Crowd := preload("res://core/crowd.gd")
const Pointer := preload("res://core/pointer.gd")

var feed := Feed.new()
var lanes: Array[Lane] = []
var cast: Array[int] = []
var song := {id = "", title = "", artist = ""}

var bar := 0.0            ## The room's clock, smoothed for drawing.
var rate := 0.0           ## Bars in a second. 0 when paused.
var tempo := 0.525        ## The same, but it keeps its last value in a pause.
var beat := 0.0           ## Beats, 4 to a bar.
var pulse := 0.0          ## 1 on the beat, falling to 0.
var thump := 0.0          ## 1 on the bar line, falling to 0.
var music := PackedFloat32Array([0, 0, 0, 0])
var clock := 0.0          ## Seconds, for motion that has nothing to do with the music.
var song_at := 0.0        ## When this song was announced.
var size := Vector2(1920, 1080)

var theme: Node
var theme_name := ""
var callouts := false   ## Whether to write praise and cue words ("PERFECT!!", "READY?").
var extra := true       ## Whether the switch that this theme's theme.json has is on.
var theme_fx: Array[String] = []  ## Optional theme-specific effects enabled from theme.json `effects`.
var _extra_set := false ## Whether the desk explicitly sent `extra` for this theme.
var _callouts := "auto"  ## What the desk wants. Auto leaves it to the theme.json.
var _pointer := "auto"   ## The same for the hand.
var governor: Governor
var curtain: Curtain
var handoff: Handoff
var takeover: Takeover
var extras: Extras
var lens: Lens
var crowd: Crowd
var pointer: Pointer
var preview: Preview
var witness = null        ## A test's notebook: what was on the screen, and when.

var _panes: Array[int] = []
var _wanted := ""
var _paused_bar = null
var _offset := -INF       ## The desk's clock less ours, in seconds.
var _jumps := -1
var _beat_seen := 0
var _bar_seen := 0
var cut_at := -9.0        ## When the windows last changed.
var _inbox: Array[String] = []
var _lock := Mutex.new()
var _reader: Thread
var _script: Array = []   ## A film's messages: [frame, message].
var _frame := 0
var _leaving := false

func _ready() -> void:
	var options := {}
	for word in OS.get_cmdline_user_args():
		var pair := word.trim_prefix("--").split("=", true, 1)
		options[pair[0]] = pair[1] if pair.size() > 1 else "1"
	get_window().title = "Karaoke stage"
	Engine.max_fps = 60
	for i in 4:
		var lane := Lane.new()
		lane.index = i
		lanes.append(lane)
	governor = Governor.new()
	governor.stage = self
	add_child(governor)
	takeover = Takeover.new()
	takeover.stage = self
	add_child(takeover)
	handoff = Handoff.new()
	handoff.stage = self
	add_child(handoff)
	extras = Extras.new()
	lens = Lens.new()
	crowd = Crowd.new()
	curtain = Curtain.new()
	pointer = Pointer.new()
	for part in [extras, lens, crowd, curtain, pointer]:
		part.stage = self
		add_child(part)
	size = get_viewport().get_visible_rect().size
	get_viewport().size_changed.connect(_resized)
	if options.has("film"):
		feed.film = FileAccess.open(options.film + ".feed", FileAccess.READ)
		for text in FileAccess.get_file_as_string(options.film + ".jsonl").split("\n", false):
			var message: Dictionary = JSON.parse_string(text)
			_script.append([int(message.frame), message])
		governor.fixed = true
	else:
		feed.path = options.get("feed", "")
		if OS.get_stdin_type() != OS.STD_HANDLE_INVALID and not options.has("alone"):
			_reader = Thread.new()
			_reader.start(_listen)
	if options.has("witness"):
		witness = load("res://tests/witness.gd").new(self, options.witness)
	if options.has("theme"):
		_wanted = options.theme
		options.pinned = true
		set_meta("pinned", options.theme)
	for key in ["callouts", "pointer"]:
		if options.has(key):
			set_meta(key, options[key])
	if options.has("theme-fx"):
		var pinned_fx: Array[String] = []
		for item in str(options["theme-fx"]).split(",", false):
			var clean := item.strip_edges()
			if not clean.is_empty():
				pinned_fx.append(clean)
		set_meta("theme_fx", pinned_fx)
		theme_fx = pinned_fx.duplicate()
	if options.has("preview"):
		preview = Preview.new()
		preview.path = options.preview
		preview.stage = self
		add_child(preview)
	if not feed.film:
		say({stage = "window", id = DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE)})

func say(message: Dictionary) -> void:
	print(JSON.stringify(message, "", false))

## Each message is its length in eight hex digits and then its JSON. A read waits for all it asked for.
func _listen() -> void:
	while true:
		var head := OS.read_buffer_from_stdin(8)
		var body := OS.read_buffer_from_stdin(head.get_string_from_ascii().hex_to_int()) if head.size() == 8 else PackedByteArray()
		if body.is_empty():
			_leaving = true  # The desk has closed.
			return
		_lock.lock()
		_inbox.append(body.get_string_from_utf8())
		_lock.unlock()

func _resized() -> void:
	size = get_viewport().get_visible_rect().size
	if theme:
		theme.arrange()

func _take(message: Dictionary) -> void:
	match message.t:
		"page":
			lanes[int(message.lane)].load_page(message)
		"song":
			var fresh: bool = message.id != song.id
			song = {id = message.id, title = message.title, artist = message.artist}
			for i in 4:
				lanes[i].name = message.names[i]
				lanes[i].color = Color.html(message.colors[i])
				if fresh:
					lanes[i].forget()
			if fresh:
				song_at = clock
			if theme:
				theme.arrange()
				if fresh:
					theme.new_song()
		"theme":
			_wanted = get_meta("pinned") if has_meta("pinned") else message.name
			_callouts = get_meta("callouts") if has_meta("callouts") else message.get("callouts", "auto")
			_pointer = get_meta("pointer") if has_meta("pointer") else message.get("pointer", "auto")
			extra = message.get("extra", true)
			_extra_set = message.has("extra")
			if has_meta("theme_fx"):
				theme_fx = (get_meta("theme_fx") as Array[String]).duplicate()
			else:
				theme_fx.clear()
				var raw_fx = message.get("theme_fx", [])
				if raw_fx is Array:
					for item in raw_fx:
						if item is String and not item.is_empty():
							theme_fx.append(item)
			_choose_words()
		"lead":
			pointer.ranks = message.ranks
		"panes":
			_panes.clear()
			for i in message.show:
				_panes.append(int(i))
		"fx":
			lanes[int(message.lane)].dress(message.base, message.spans)
		"crowd":
			crowd.load_calls(message)
		"desk":
			_paused_bar = message.bar
		"gpu":
			governor.busy = message.busy
		"late":
			governor.step_down()

func _process(delta: float) -> void:
	if _leaving:
		get_tree().quit()
		return
	clock += delta
	_messages()
	var live := feed.read()
	if feed.ended:
		get_tree().quit()
		return
	_keep_time(delta, live)
	for i in 4:
		lanes[i].voice = feed.lanes[i]
		lanes[i].wear(bar)
		lanes[i].follow(bar, delta)
	for mark in feed.fresh:
		var lane := lanes[mark.lane]
		if lane.base.get("hits", 100) <= 0:
			continue
		lane.hit(mark, clock)
		if theme and theme.rects.has(mark.lane):
			theme.landed(lane, mark)
		pointer.landed(lane, mark)
		takeover.landed(lane, mark)
	_change_windows()
	_change_theme()
	if theme:
		theme.color_in()
		for i in theme.rects:
			if lanes[i].count > 0 or not callouts:
				theme.hush(i)
		theme.tick(delta)
		theme.paint_page()
	if witness:
		witness.turn_page()
	_frame += 1

func _messages() -> void:
	while not _script.is_empty() and _script[0][0] <= _frame:
		_take(_script.pop_front()[1])
	_lock.lock()
	var got := _inbox
	_inbox = []
	_lock.unlock()
	for text in got:
		var message = JSON.parse_string(text)
		if message is Dictionary:
			_take(message)

func _keep_time(delta: float, live: bool) -> void:
	var target := bar
	if live and feed.playing:
		rate = feed.rate
		tempo = rate if rate > 0 else tempo
		if feed.film:
			target = feed.bar
		else:
			# The desk writes every few milliseconds. Its freshest note is the truest.
			var here := Time.get_ticks_usec() / 1e6
			_offset = maxf(_offset - delta * 0.0005, feed.now / 1e9 - here)
			target = feed.bar + rate * clampf(here + _offset - feed.at / 1e9, 0.0, 0.25)
	else:
		rate = 0.0
		if _paused_bar != null:
			target = float(_paused_bar)
	bar += rate * delta
	var off := target - bar
	if feed.film or absf(off) > 0.06 or feed.jumps != _jumps:
		bar = target
		_jumps = feed.jumps
	else:
		bar += off * minf(1.0, delta * 6.0)  # Audio callbacks are uneven. A picture must not be.
	beat = bar * 4
	var on := floori(beat)
	var seconds := (beat - on) / (4 * tempo)
	pulse = exp(-seconds * 7.0) if rate > 0 else 0.0
	thump = exp(-(fposmod(bar, 1.0)) / tempo * 5.0) if rate > 0 else 0.0
	if on != _beat_seen:
		if rate > 0 and theme and on == _beat_seen + 1:
			theme.on_beat(on)
		_beat_seen = on
	for i in 4:
		music[i] = feed.music[i] if live else music[i] * exp(-delta * 4)

## Windows open and close on the bar line, like a cut in a film.
func _change_windows() -> void:
	if _panes == cast or (rate > 0 and fposmod(bar, 1.0) > 0.06 and not cast.is_empty() and _bar_seen == floori(bar)):
		_bar_seen = floori(bar)
		return
	_bar_seen = floori(bar)
	cast.assign(_panes)
	cut_at = clock
	if theme:
		theme.arrange()

func _change_theme() -> void:
	if _wanted.is_empty() or _wanted == theme_name or curtain.moving:
		return
	if not theme:
		_open(_wanted)
		return
	# Close in time to open again on the bar line.
	var left := (1.0 - fposmod(bar, 1.0)) / tempo
	if rate <= 0 or feed.film or absf(left - curtain.CLOSE) < 0.03 or left < curtain.CLOSE:
		curtain.run(_open.bind(_wanted))

func _choose_words() -> void:
	var about = JSON.parse_string(FileAccess.get_file_as_string("res://themes/%s/theme.json" % theme_name)) if theme_name else null
	callouts = _callouts == "on" or _callouts == "auto" and about is Dictionary and about.get("callouts", false)
	pointer.on = _pointer == "on" or _pointer == "auto" and about is Dictionary and about.get("pointer", false)
	if not _extra_set and about is Dictionary and about.get("switch") is Dictionary and bool(about.switch.get("opt_in", false)):
		extra = false

func _open(name_: String) -> void:
	var script: Script = load("res://themes/%s/theme.gd" % name_)
	theme_name = name_
	if not script:
		say({stage = "error", text = "The %s theme could not be opened" % name_})
		return
	if theme:
		theme.queue_free()
		remove_child(theme)
	_choose_words()
	theme = script.new()
	theme.stage = self
	governor.fresh()
	add_child(theme)
	move_child(theme, 0)
	theme.arrange()
	theme.new_song()
	if not has_meta("ready"):
		set_meta("ready", true)
		if not feed.film:
			await get_tree().process_frame
			await get_tree().process_frame
			say({stage = "ready"})

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.double_click:
		say({stage = "fullscreen"})

func has_theme_fx(key: String) -> bool:
	return key in theme_fx

## Where each singer is now, for the desk's own pictures of them.
func rects() -> Array[Rect2]:
	var result: Array[Rect2] = [Rect2(), Rect2(), Rect2(), Rect2()]
	if theme:
		for i in 4:
			result[i] = theme.rects.get(i, Rect2())
	return result

func _exit_tree() -> void:
	if _reader and _reader.is_started() and _leaving:
		_reader.wait_to_finish()
