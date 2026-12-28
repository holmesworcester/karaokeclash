extends MeshInstance2D
## An animal in its window's color, with a gold contour. It is cut like a shadow puppet: some limbs are loose
## pieces on a pin, and four joints bend softly. It is measured in points of the first drawing.

const Cut := preload("res://themes/azure/cut.gd")
# parts: from back to front, a piece and the pin it turns on, or -1. pins: where limbs turn.
# joints: where one turns, and the oval round what turns with it. neck: where the head can be turned over like
# a page: x, the two heights between which that fades, and how far to the side it reaches. way: where the animal looks, 1 is right. floor: where its feet are.
const KINDS := [
	{tall = 0.36, high = 764, wide = 1244, way = 1.0, parts = [["mouth", 1], ["fangs", -1], ["jaw", 0], ["lion", -1]], pins = [Vector2(1122, 180), Vector2(1130, 172)],
		joints = [[889, 231, 1112, 119, 225, 225], [445, 557, 148, 653, 290, 290]], neck = Vector4(0, -9, -8, 1), lips = Vector2(1222, 166)},
	{tall = 0.38, high = 968, wide = 700, way = -1.0, parts = [["arm", 1], ["leopard", -1], ["drum", -1], ["arm", 0]], pins = [Vector2(290, 312), Vector2(290, 312)],
		joints = [[362, 259, 438, 136, 130, 130], [607, 866, 105, 930, 480, 62]], neck = Vector4(400, 235, 330, 190)},
	{tall = 0.38, high = 786, wide = 1032, way = -1.0, parts = [["doe", -1]], pins = [],
		joints = [[234, 242, 247, 101, 130, 130], [687, 101, 727, 71, 50, 50]], neck = Vector4(241, 170, 275, 135)},
	{tall = 0.30, high = 583, wide = 1119, way = 1.0, parts = [["ibex", -1]], pins = [],
		joints = [[916, 211, 800, 80, 330, 105], [345, 231, 355, 185, 45, 45], [908, 366, 1015, 430, 105, 80], [285, 402, 120, 470, 150, 110]], neck = Vector4(0, -9, -8, 1)}]
const SCALE := 0.66
static var _meshes := {}
var kind: Dictionary

func _init(which: int, tone: Color) -> void:
	kind = KINDS[which]
	texture = Cut.picture("beasts.webp")
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	if not _meshes.has(which):
		var tool := SurfaceTool.new()
		tool.begin(Mesh.PRIMITIVE_TRIANGLES)
		for part in kind.parts:
			var at := Vector2(Cut.place(part[0]).at[0], Cut.place(part[0]).at[1])
			var fine: int = 26 if part[1] < 0 and part[0] != "drum" else 6
			Cut.net(tool, part[0], texture.get_size(), fine, fine, 0.1 * (part[1] + 1), func(p: Vector2) -> Vector2: return at + p / SCALE)
		_meshes[which] = tool.commit()
	mesh = _meshes[which]
	var pins := [Vector2.ZERO, Vector2.ZERO]
	for k in kind.pins.size():
		pins[k] = kind.pins[k]
	var pin := []
	var oval := []
	for k in 4:
		var j: Array = kind.joints[k] if k < kind.joints.size() else [0, 0, -9999, 0, 1, 1]
		pin.append(Vector2(j[0], j[1]))
		oval.append(Vector4(j[2], j[3], j[4], j[5]))
	material = Cut.look(CODE, {jewel = [tone, Cut.JEWELS[which].dome, Cut.RUBY], pins = pins, pin = pin, oval = oval, neck = kind.neck})
	pose(Vector4.ZERO)

## How far the joints are bent, how the loose limbs hang, and how the head is turned over: 1 as drawn, -1 the other way.
func pose(bend: Vector4, limb := Vector2.ZERO, turn := 1.0) -> void:
	material.set_shader_parameter("bend", bend)
	material.set_shader_parameter("limb", limb)
	material.set_shader_parameter("turn", turn)

const CODE := "shader_type canvas_item;\n" + Cut.RAMP + Cut.DIM + """
uniform vec3 jewel[3]; uniform vec2 pins[2]; uniform vec2 pin[4]; uniform vec4 oval[4]; uniform vec4 bend; uniform vec2 limb; uniform vec4 neck; uniform float turn;
vec2 turned(vec2 p, vec2 on, float a) { p -= on; return on + vec2(p.x * cos(a) - p.y * sin(a), p.x * sin(a) + p.y * cos(a)); }
void vertex() {
	vec2 was = VERTEX, p = VERTEX; int part = int(COLOR.r * 10. + .5) - 1;
	COLOR = vec4(1.);
	if (part >= 0) p = turned(p, pins[part], limb[part]);
	p.x = mix(neck.x + (p.x - neck.x) * turn, p.x, max(smoothstep(neck.y, neck.z, was.y), smoothstep(neck.w, neck.w + 40., abs(was.x - neck.x))));
	for (int k = 0; k < 4; k++) p = turned(p, pin[k], bend[k] * smoothstep(1.35, .75, length((was - oval[k].xy) / oval[k].zw)));
	VERTEX = p;
}
void fragment() { vec4 c = texture(TEXTURE, UV); COLOR = vec4(dim(set_(jewel, c.rgb), SCREEN_UV), c.a); }"""
