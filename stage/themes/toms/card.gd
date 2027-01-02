extends Control
## One photo on its card: the place, the tom in front of it, what it says and the stamp.

const Tom := preload("res://themes/toms/tom.gd")
const Shelf := preload("res://themes/toms/shelf.gd")
const PLACE := """shader_type canvas_item;
render_mode unshaded, skip_vertex_transform;
uniform mat3 card; uniform vec2 origin; uniform vec2 shift; uniform vec3 rim; uniform float glow; uniform float edge; uniform float light; uniform float flash; uniform float show; uniform sampler2D place : filter_linear_mipmap;
varying vec2 here;
void vertex() { here = (MODEL_MATRIX * vec4(VERTEX, 0., 1.)).xy - origin; VERTEX = origin + (card * vec3(here, 1.)).xy; }
float box(vec2 p, vec2 half_, float r) { vec2 d = abs(p) - half_ + r; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r; }
void fragment() {
	float d = box(here, vec2(.45, .5), .035);
	vec2 at = (here - shift) / vec2(.9, 1.);
	vec3 c = texture(place, clamp(at + .5, .002, .998)).rgb * (1. + light);
	c = mix(c, vec3(1.), flash);
	float soft = max(fwidth(d), .0001);
	float on = step(abs(at.x), .5);
	// The frame is the singer's own color.
	float frame = clamp(.5 - (d - edge) / soft, 0., 1.);
	c = mix(mix(rim, vec3(1.), .25 * glow), c, clamp(.5 - d / soft, 0., 1.));
	float shade = .5 * smoothstep(.06, 0., box(here - vec2(.0, .018), vec2(.45, .5), .05));
	COLOR = vec4(c * frame, max(frame, shade * (1. - frame))) * vec4(1., 1., 1., show);
	COLOR.a *= max(on, float(edge > 0.));
}
"""
static var _shader: Shader
static var _quad: QuadMesh

var tom := Tom.new()
var place := Control.new()
var ink := Control.new()
var look := ShaderMaterial.new()
var shelf: Shelf
var stage: Node
var photo := -1
var at := Transform2D.IDENTITY  ## From the card to the window.
var shift := Vector2.ZERO       ## How far the photo has been pushed along inside its frame.
var framed := true
var light := 0.0
var flash := 0.0
var stamp := -1.0               ## Seconds since the stamp came down, or less than 0.
var big := false
var about := 0.0                ## How much of his profile can be read.
var since := 0.0
var show_ := 1.0
var span := 1.0                 ## Seconds for the whole swipe.
var how := ""                   ## What the swipe does to him.
var from := Vector2.ZERO
var turned := 0.0
var struck := false
var number := 0                 ## Which swipe of this mic it went with.

func _init() -> void:
	set_anchors_preset(PRESET_FULL_RECT)
	mouse_filter = MOUSE_FILTER_IGNORE
	if not _shader:
		_shader = Shader.new()
		_shader.code = PLACE
		_quad = QuadMesh.new()
		_quad.size = Vector2(1.1, 1.2)
	look.shader = _shader
	place.material = look
	for it in [place, tom, ink]:
		it.set_anchors_preset(PRESET_FULL_RECT)
		it.mouse_filter = MOUSE_FILTER_IGNORE
		add_child(it)
	place.draw.connect(func() -> void:
		RenderingServer.canvas_item_set_custom_rect(place.get_canvas_item(), true, Rect2(Vector2.ZERO, size))
		place.draw_mesh(_quad, null))
	ink.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	ink.draw.connect(_ink)

func deal(shelf_: Shelf, stage_: Node, n: int) -> void:
	shelf = shelf_
	stage = stage_
	photo = n
	tom.sit(shelf, stage, n)
	look.set_shader_parameter("place", tom.pictures[shelf.photos[n].name])
	shift = Vector2.ZERO
	framed = true
	stamp = -1
	since = 0
	light = 0
	flash = 0
	how = ""
	big = false
	struck = false
	about = 0
	show_ = 1
	visible = true

func show_it(color: Color, glow: float, alone: bool) -> void:
	tom.place(at, shift, light, show_)
	place.visible = not alone
	look.set_shader_parameter("card", Basis(Vector3(at.x.x, at.x.y, 0), Vector3(at.y.x, at.y.y, 0), Vector3(at.origin.x, at.origin.y, 1)))
	for pair in [["origin", place.global_position], ["shift", shift], ["rim", Vector3(color.r, color.g, color.b)], ["glow", glow], ["edge", .016 + .010 * glow if framed else 0.0],
			["light", light], ["flash", flash], ["show", show_]]:
		look.set_shader_parameter(pair[0], pair[1])
	place.queue_redraw()
	ink.queue_redraw()

const FONT := preload("res://core/theme.gd")
func _ink() -> void:
	if photo < 0:
		return
	var it: Dictionary = shelf.photos[photo]
	var tall := at.get_scale().y
	ink.draw_set_transform_matrix(at * Transform2D(0, Vector2.ONE / tall, 0, Vector2.ZERO))
	if about > .01:
		var him: Dictionary = shelf.toms[it.tom]
		var left := -.45 * tall + .035 * tall
		# One dash for each of his photos.
		var n: int = him.photos.size()
		var wide := (.83 * tall - (n - 1) * .012 * tall) / n
		for k in n:
			var bar_ := Rect2(left + k * (wide + .012 * tall), -.478 * tall, wide, .009 * tall)
			ink.draw_rect(bar_.grow(.0025 * tall), Color(0, 0, 0, .35 * about))
			ink.draw_rect(bar_, Color(1, 1, 1, (1.0 if him.photos[k] == photo else .45) * about))
		# A shade for his name to stand on, which goes round the lower corners just like the photo.
		var dark := Color(0, 0, 0, .70 * about)
		ink.draw_polygon(PackedVector2Array([Vector2(-.45, .26) * tall, Vector2(.45, .26) * tall, Vector2(.45, .465) * tall, Vector2(-.45, .465) * tall]), PackedColorArray([Color(dark, 0), Color(dark, 0), dark, dark]))
		var foot := PackedVector2Array()
		for k in 18:
			var turn := PI / 2 * (k if k < 9 else k - 1) / 8
			foot.append((Vector2(.415 if k < 9 else -.415, .465) + .0355 * Vector2.from_angle(turn)) * tall)
		ink.draw_colored_polygon(foot, dark)
		_text("Poppins", "%s, %d" % [him.name, him.age], Vector2(left, .445 * tall), .105 * tall, Color(1, 1, 1, about), .83 * tall)
	if stamp >= 0:
		var down := clampf(stamp / .05, 0, 1)
		var grow := lerpf(1.9, 1.0, down) * (1.0 - .07 * exp(-maxf(0, stamp - .05) * 14) * cos(maxf(0, stamp - .05) * 40))
		var art := shelf.single("no")
		var wide := (.80 if big else .52) * tall * grow
		var spot := Vector2(0, -.10) if big else Vector2(-.13, -.25)
		ink.draw_set_transform_matrix(at * Transform2D(-.20 if big else -.27, Vector2.ONE / tall, 0, spot))
		ink.draw_texture_rect(art, Rect2(-wide / 2, -wide * .27, wide, wide * .54), false, Color(1, 1, 1, down * show_))

func _text(face: String, text: String, at_: Vector2, px: float, tone: Color, most: float) -> void:
	var font: Font = FONT.face(face)
	var real := maxi(8, int(px))
	var wide := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, real).x
	if wide > most:
		real = maxi(8, int(real * most / wide))
	ink.draw_string(font, at_ + Vector2(0, real * .05), text, HORIZONTAL_ALIGNMENT_LEFT, -1, real, Color(0, 0, 0, .5 * tone.a))
	ink.draw_string(font, at_, text, HORIZONTAL_ALIGNMENT_LEFT, -1, real, tone)
