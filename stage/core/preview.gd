extends Node
## Hands the desk small copies of real frames, read back without ever waiting for the GPU.

const WIDTH := 640
const ROOM := WIDTH * WIDTH * 4   ## Each of the two pages, for any shape of window up to square.
const HEAD := 84                  ## "<4sIIII16f"
const EVERY := 4                  ## Frames.

var stage: Node
var path := ""
var _view := SubViewport.new()
var _picture := TextureRect.new()
var _file: FileAccess
var _serial := 0
var _busy := false
var _n := 0

func _ready() -> void:
	_view.disable_3d = true
	_view.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_picture.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_picture.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	# Cairo keeps blue first. Four taps, because this is a third of the size.
	look.shader.code = """shader_type canvas_item;
render_mode unshaded, blend_disabled;
void fragment() {
	vec2 d = fwidth(UV) * .25;
	vec3 c = .25 * (texture(TEXTURE, UV + d).rgb + texture(TEXTURE, UV - d).rgb
		+ texture(TEXTURE, UV + vec2(d.x, -d.y)).rgb + texture(TEXTURE, UV + vec2(-d.x, d.y)).rgb);
	COLOR = vec4(c.bgr, 1.);
}"""
	_picture.material = look
	_view.add_child(_picture)
	add_child(_view)
	_file = FileAccess.open(path, FileAccess.WRITE_READ)
	_file.resize(HEAD + 2 * ROOM)
	_file.flush()

func _process(_delta: float) -> void:
	_n += 1
	if _n % EVERY or _busy or not _file:
		return
	var whole: Vector2 = stage.size
	var want := Vector2i(WIDTH, clampi(roundi(WIDTH * whole.y / maxf(1, whole.x)), 1, WIDTH))
	if _view.size != want:
		_view.size = want
		_picture.size = want
	_picture.texture = get_viewport().get_texture()
	_view.render_target_update_mode = SubViewport.UPDATE_ONCE
	_busy = true
	var rects: Array[Rect2] = stage.rects()
	await RenderingServer.frame_post_draw
	var device := RenderingServer.get_rendering_device()
	if not device:
		_store(_view.get_texture().get_image().get_data(), want, rects, whole)
		return
	var texture := RenderingServer.texture_get_rd_texture(_view.get_texture().get_rid())
	if device.texture_get_data_async(texture, 0, _store.bind(want, rects, whole)) != OK:
		_busy = false

func _store(data: PackedByteArray, at: Vector2i, rects: Array[Rect2], whole: Vector2) -> void:
	_busy = false
	if data.size() != at.x * at.y * 4:
		return
	var next := _serial + 1
	_file.seek(HEAD + (next % 2) * ROOM)
	_file.store_buffer(data)
	_file.flush()
	var head := PackedByteArray()
	head.resize(HEAD)
	head.encode_u32(0, 0x4552504b)  # "KPRE"
	head.encode_u32(4, next)
	head.encode_u32(8, at.x)
	head.encode_u32(12, at.y)
	for i in 4:
		var r := rects[i]
		head.encode_float(20 + 16 * i, r.position.x / whole.x)
		head.encode_float(24 + 16 * i, r.position.y / whole.y)
		head.encode_float(28 + 16 * i, r.size.x / whole.x)
		head.encode_float(32 + 16 * i, r.size.y / whole.y)
	_file.seek(0)
	_file.store_buffer(head)
	_file.flush()
	_serial = next
