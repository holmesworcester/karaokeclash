extends RefCounted
## The pictures that cut.py made, and two soft lights.

const GAP := 8   ## Between pictures on a sheet.
static var _known := {}

static func named(name_: String) -> Texture2D:
	if not _known.has(name_):
		var image := Image.load_from_file(ProjectSettings.globalize_path("res://themes/oldmagic/%s.webp" % name_))
		image.generate_mipmaps()
		_known[name_] = ImageTexture.create_from_image(image)
	return _known[name_]

static func load_all() -> void:
	for file in DirAccess.get_files_at("res://themes/oldmagic"):
		if file.ends_with(".webp"):
			named(file.get_basename())

## A material, finished before anything wears it: a node that already has one does not notice its shader coming.
static func shaded(code: String, values := {}) -> ShaderMaterial:
	var look := ShaderMaterial.new()
	look.shader = Shader.new()
	look.shader.code = code
	for key in values:
		look.set_shader_parameter(key, values[key])
	return look

## Where picture `n` is on a sheet.
static func cell(n: int, across: int, size: Vector2) -> Rect2:
	return Rect2(Vector2(n % across, n / across) * (size + Vector2(GAP, GAP)), size)

## A round light, bright in the middle.
static func glow() -> Texture2D:
	return _soft("glow", GradientTexture2D.FILL_RADIAL, Vector2(0.5, 0.0), [0.0, 0.35, 1.0], [1.0, 0.38, 0.0])

## A patch of dusk, even in the middle and gone at the edge.
static func dusk() -> Texture2D:
	return _soft("dusk", GradientTexture2D.FILL_SQUARE, Vector2(1.0, 0.5), [0.0, 0.45, 1.0], [1.0, 1.0, 0.0])

static func _soft(name_: String, fill: int, to: Vector2, offsets: Array, alphas: Array) -> Texture2D:
	if not _known.has(name_):
		var it := GradientTexture2D.new()
		it.gradient = Gradient.new()
		it.gradient.interpolation_mode = Gradient.GRADIENT_INTERPOLATE_CUBIC
		it.gradient.offsets = PackedFloat32Array(offsets)
		it.gradient.colors = PackedColorArray(alphas.map(func(a): return Color(1, 1, 1, a)))
		it.fill = fill
		it.fill_from = Vector2(0.5, 0.5)
		it.fill_to = to
		it.width = 128
		it.height = 128
		_known[name_] = it
	return _known[name_]
