extends Node
## Give the GPU back before anyone hears it. Homer and the other characters need it on time;
## a picture can always be a little softer.

var stage: Node
var busy := false     ## A character voice is on the GPU.
var fixed := false    ## A film has all the time it wants.
var level := 0        ## 0 is everything. Each step costs less.
var gpu := 0.0        ## Milliseconds a frame, averaged.
var _settle := 0.0
var _easy := 0.0
var _report := 0.0
var _frames := 0
var _worst := 0.0
const LEVELS := 4

func _ready() -> void:
	RenderingServer.viewport_set_measure_render_time(get_viewport().get_viewport_rid(), true)

func budget() -> float:
	return 2.5 if busy else 6.0

func fresh() -> void:
	_settle = 1.5   # New shaders are not a trend.
	apply.call_deferred()

func step_down() -> void:
	_easy = -20.0
	if level < LEVELS and not fixed:
		level += 1
		apply()

func apply() -> void:
	var view := get_viewport()
	view.scaling_3d_scale = [1.0, 0.85, 0.7, 0.55, 0.45][level]
	view.msaa_3d = Viewport.MSAA_2X if level < 2 else Viewport.MSAA_DISABLED
	Engine.max_fps = 60 if level < 4 else 40
	if stage.theme:
		stage.theme.ease_off(level)
	_settle = 0.8

func _process(delta: float) -> void:
	var took := RenderingServer.viewport_get_measured_render_time_gpu(get_viewport().get_viewport_rid())
	gpu = lerpf(gpu, took, 0.08)
	_frames += 1
	_worst = maxf(_worst, delta)
	_report += delta
	if _report >= 1.0:
		if not fixed:
			stage.say({stage = "stats", fps = _frames, gpu = snappedf(gpu, 0.01), level = level,
				worst = snappedf(_worst * 1000, 0.1), theme = stage.theme_name})
		_report = 0.0
		_frames = 0
		_worst = 0.0
	if fixed:
		return
	_settle -= delta
	if _settle > 0:
		return
	if gpu > budget():
		_easy = 0.0
		if level < LEVELS:
			level += 1
			apply()
	elif level > 0 and gpu < budget() * 0.4:
		_easy += delta
		if _easy > 8.0:   # Slow to climb, so it never hunts.
			_easy = 0.0
			level -= 1
			apply()
	else:
		_easy = minf(_easy, 0.0)
