extends MeshInstance2D
## The great bird. Its wings and plumes bend in the graphics chip: all it is told is how high the wings
## are, what the air does and where a glow runs. The origin is its back, 1000 points of the drawing are 1.

const Cut := preload("res://themes/azure/cut.gd")
const BACK := Vector2(861, 640)
static var _mesh: ArrayMesh

func _init(which: int, tone: Color) -> void:
	texture = Cut.picture("bird.webp")
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	if not _mesh:
		var tool := SurfaceTool.new()
		tool.begin(Mesh.PRIMITIVE_TRIANGLES)
		for part in [["curl", 26, 16, 0.1], ["short", 12, 12, 0.3], ["long", 18, 26, 0.2], ["body", 46, 38, 0.0]]:
			var corner := Vector2(Cut.place(part[0]).at[0], Cut.place(part[0]).at[1])
			Cut.net(tool, part[0], texture.get_size(), part[1], part[2], part[3], func(p: Vector2) -> Vector2: return (corner + p - BACK) / 1000)
		_mesh = tool.commit()
	mesh = _mesh
	material = Cut.look(CODE, {tone = tone, jewel = Cut.JEWELS[which].bird})

func put(key: String, value) -> void:
	material.set_shader_parameter(key, value)

const CODE := "shader_type canvas_item;\n" + Cut.RAMP + Cut.DIM + """
uniform vec3 tone; uniform vec3 jewel[3]; uniform float lift; uniform float late; uniform float swing; uniform float wave; uniform float nod; uniform float spread; uniform vec2 glow; uniform float haze;
varying vec2 at;
vec2 turned(vec2 p, vec2 pin, float a) { p -= pin; return pin + vec2(p.x * cos(a) - p.y * sin(a), p.x * sin(a) + p.y * cos(a)); }
void vertex() {
	int part = int(COLOR.r * 10. + .5); vec2 p = VERTEX;
	COLOR = vec4(1.);
	if (part == 0) {
		// A wing swings from its shoulder, and the farther out, the later.
		float side = p.x < 0. ? -1. : 1.;
		float far = clamp((abs(p.x) - .055) / .56, 0., 1.);
		if (side < 0.) far *= smoothstep(-.05, .03, p.y - (abs(p.x) - .09) * .30 + .012) * (1. - smoothstep(.235, .290, p.y));
		float a = lift * pow(far, .62) + late * far * far;
		vec2 q = turned(p, vec2(side * .05, .02), -side * a);
		q.x *= 1. - .10 * abs(lift) * far;
		// The head follows.
		float neck = smoothstep(-.10, -.34, p.y) * step(abs(p.x + .06), .16);
		p = turned(q, vec2(-.06, -.10), nod * neck);
		at = vec2(abs(VERTEX.x) * step(.09, abs(VERTEX.x)), 0.);
	} else {
		vec2 root = vec2(.035, .40);
		float r = length(p - root), far = smoothstep(.03, .85, r);
		float a = swing * far + wave * far * sin(r * 6.5 - TIME * 2.6 + float(part) * 1.9) + (part == 1 ? spread : part == 3 ? -spread : 0.) * far;
		p = turned(p, root, a);
		at = vec2(.25 + r, 1.);
	}
	VERTEX = p;
}
void fragment() {
	vec4 c = texture(TEXTURE, UV);
	c.r += .16 * glow.y * exp(-pow((at.x - glow.x) * 6., 2.));
	vec3 paint = set_(jewel, vec3(min(c.r, 1.), c.gb));
	COLOR = vec4(dim(mix(paint, ramp(tone, .62), haze), SCREEN_UV), c.a);
}"""
