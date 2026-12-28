extends Node3D
## A house music robot: a polished helmet in its mic's color, and lamps behind black glass for a face.
## Two kinds take turns. One has a shield over the whole face, the other a band from ear to ear and
## a mouth of lamps. One unit is its width.

const Toon := preload("res://core/toon.gd")

var skull := Node3D.new()
var visor := ShaderMaterial.new()
var strips: Array[StandardMaterial3D] = []
var cones: Array[Node3D] = []
var nod := 0.0

static func metal(color: Color, rough: float) -> StandardMaterial3D:
	var it := StandardMaterial3D.new()
	it.albedo_color = color
	it.metallic = 0.72
	it.roughness = rough
	return it

static func plastic(color: Color, rough := 0.35) -> StandardMaterial3D:
	var it := StandardMaterial3D.new()
	it.albedo_color = color
	it.roughness = rough
	return it

## A helmet: round on top, flat at the sides and narrower at the chin.
static func helmet(half: Vector3, hard: float, jaw: float) -> ArrayMesh:
	var bend := func(v: float, e: float) -> float: return signf(v) * pow(absf(v), e)
	var points := PackedVector3Array()
	var around := 72
	var down := 44
	for y in down + 1:
		var v := -PI / 2 + PI * y / down
		for x in around + 1:
			var u := TAU * x / around
			var c := Vector3(bend.call(cos(v), hard) * bend.call(sin(u), 0.92), bend.call(sin(v), hard), bend.call(cos(v), hard) * bend.call(cos(u), 0.92))
			var slim := lerpf(1.0, jaw, pow(maxf(0.0, -c.y), 1.6))
			points.append(Vector3(c.x * slim, c.y, c.z * lerpf(1.0, slim, 0.6)) * half)
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	tool.set_smooth_group(0)
	for y in down:
		for x in around:
			var k := y * (around + 1) + x
			for q in [k, k + around + 1, k + 1, k + 1, k + around + 1, k + around + 2]:
				tool.add_vertex(points[q])
	tool.index()
	tool.generate_normals()
	return tool.commit()

func _lamp(tone: Color) -> StandardMaterial3D:
	var it := StandardMaterial3D.new()
	it.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	it.albedo_color = tone
	strips.append(it)
	return it

## A speaker: a dark cone in a bright ring. It jumps on the beat.
func _cone(parent: Node3D, at: Vector3, r: float, turn: Vector3, shell: Material, dark: Material, tone: Color) -> void:
	var it := Node3D.new()
	it.position = at
	it.rotation = turn
	parent.add_child(it)
	Toon.solid(it, Toon.can(r, r * 1.12, 0.12, 36), Vector3.ZERO, shell)
	Toon.solid(it, Toon.can(r * 0.86, r * 0.5, 0.05, 36), Vector3(0, 0.06, 0), dark)
	Toon.solid(it, Toon.donut(r * 0.86, r * 0.97), Vector3(0, 0.07, 0), _lamp(tone))
	Toon.solid(it, Toon.ball(r * 0.34), Vector3(0, 0.07, 0), shell)
	cones.append(it)

func _init(kind: int, tone: Color, bust: bool) -> void:
	add_child(skull)
	var band := kind % 2 == 1
	var shell := metal(tone.lerp(Color.WHITE, 0.10), 0.15)
	var trim := metal(Color(0.88, 0.9, 0.95), 0.16)
	var dark := plastic(Color(0.02, 0.02, 0.028), 0.2)
	var half := Vector3(0.42, 0.47, 0.45) if band else Vector3(0.43, 0.48, 0.44)
	var hard := 0.80 if band else 0.88
	var jaw := 0.80 if band else 0.70
	Toon.solid(skull, helmet(half, hard, jaw), Vector3.ZERO, shell)
	for s in [-1, 1]:
		_cone(skull, Vector3(s * 0.415, 0.02, -0.02), 0.115 if band else 0.095, Vector3(0, 0, -s * PI / 2), trim, dark, tone)
	Toon.solid(skull, Toon.donut(0.25, 0.32), Vector3(0, -0.43, 0.0), dark)
	# The face itself: lamps behind black glass.
	visor.shader = Shader.new()
	visor.shader.code = """shader_type spatial;
render_mode unshaded, cull_back;
uniform vec3 tone : source_color; uniform float bar; uniform float t; uniform float voice; uniform float heat; uniform float pulse; uniform int show; uniform float hot; uniform bool band;
varying vec3 p;
// Digits, hearts and a smile as rows of lamps, five across.
int row(int n, int y) {
	const int a[40] = int[](
		14,17,17,17,14,  4,12,4,4,14,  14,1,14,16,31,  30,1,14,1,30,  18,18,31,2,2,
		10,31,31,14,4,   10,10,0,17,14,  0,0,0,0,0);
	return a[n * 5 + y];
}
vec3 hue(float h) { return .5 + .5 * cos(6.28318 * (h + vec3(0., .33, .67))); }
void vertex() { p = VERTEX; }
void fragment() {
	// Around the head and up it, so that the glass follows the helmet.
	float side = atan(p.x, p.z);
	float down = smoothstep(.12, -.30, p.y);
	vec2 q = band ? vec2(side / 1.42, (p.y - .085 + .05 * side * side * .3) / .135) : vec2(side / mix(1.12, .74, down), (p.y - .015) / .295);
	bool mouth = band && p.y < -.09;
	if (mouth) q = vec2(side / .52, (p.y + .215) / .045);
	if (pow(abs(q.x), band ? 8. : 3.6) + pow(abs(q.y), band ? 5. : 3.2) > 1.) discard;
	// The lamps.
	vec2 grid = mouth ? vec2(18., 3.) : band ? vec2(48., 12.) : vec2(28., 18.);
	vec2 cell = floor((q * .5 + .5) * grid); vec2 in_ = fract((q * .5 + .5) * grid) - .5;
	vec2 c = (cell + .5) / grid * 2. - 1.;
	float on = 0.; vec3 ink = tone;
	if (mouth) {
		on = step(abs(c.x), voice * 1.1) * step(.04, voice);
		ink = mix(tone, vec3(1.), .25);
	} else if (show >= 0) {
		float unit = band ? 2. : 3.;
		vec2 g = vec2(cell.x - floor(grid.x * .5) + 2.5 * unit, (grid.y * .5 + 2.5 * unit) - cell.y);
		ivec2 k = ivec2(floor(g / unit));
		if (k.x >= 0 && k.x < 5 && k.y >= 0 && k.y < 5) on = float((row(show, k.y) >> (4 - k.x)) & 1);
		if (show == 5) ink = vec3(1., .12, .3);
	} else if (voice > .04) {
		// The voice as a wall of bars, tallest in the middle.
		float bars = voice * (1.15 - .75 * abs(c.x)) * (.62 + .38 * sin(c.x * 23. + t * 31.) * sin(c.x * 11. - t * 17.));
		on = step(abs(c.y), bars);
		ink = mix(tone, hue(c.x * .4 + bar * .5), .62);
	} else {
		// Two eyes that look about, or one light that waits.
		float look = .22 * sin(t * .9) + .1 * sin(t * 2.3);
		vec2 wide = band ? vec2(3.6, .85) : vec2(1.5, 1.);
		vec2 apart = vec2(band ? .24 : .40, 0.);
		look *= band ? .5 : 1.;
		float eyes = min(length((c + apart - vec2(look, .05)) * wide), length((c - apart - vec2(look, .05)) * wide));
		on = step(eyes, band ? .62 : .34) * step(.05, abs(fract(t * .23) - .5) - .012);
		on = max(on * .75, 0.);
	}
	float dot_ = smoothstep(.44, .30, length(in_));
	vec3 glass = vec3(.006, .007, .012);
	float rim = pow(1. - max(0., dot(NORMAL, VIEW)), 3.);
	glass += vec3(.35, .4, .5) * rim * .5 + vec3(.6) * smoothstep(.03, .0, abs(q.x + q.y * (band ? .06 : .3) + .52) - .05) * .16;
	vec3 lampc = ink * (1.0 + 1.1 * on * (.6 + .4 * pulse) + 2. * hot);
	ALBEDO = glass + lampc * dot_ * (on * 1.25 + .035);
}"""
	visor.set_shader_parameter("tone", tone.lerp(Color.WHITE, 0.12))
	visor.set_shader_parameter("band", band)
	Toon.solid(skull, helmet(half * 1.012, hard, jaw), Vector3.ZERO, visor)
	Toon.solid(self, Toon.can(0.13, 0.15, 0.22), Vector3(0, -0.47, 0), dark)
	if not bust:
		return
	# A biker's jacket with piping that glows.
	Toon.solid(self, helmet(Vector3(0.80, 0.46, 0.36), 0.62, 0.92), Vector3(0, -1.02, 0), dark)
	Toon.solid(self, Toon.donut(0.19, 0.27), Vector3(0, -0.58, 0.02), dark)
	for s in [-1, 1]:
		var seam := Toon.solid(self, Toon.pill(0.014, 0.52), Vector3(s * 0.27, -0.86, 0.335), _lamp(tone))
		seam.rotation.z = s * 0.42
	Toon.solid(self, Toon.pill(0.012, 0.5), Vector3(0, -0.98, 0.365), trim)

func pose(stage: Node, lane, turn: float, joy: float) -> void:
	var on: float = lane.heat
	var into := fposmod(stage.beat, 1.0)
	var down := exp(-into * 5.5) * minf(1.0, into * 14)
	nod = down * (0.10 + 0.24 * on)
	skull.rotation = Vector3(nod - 0.05, turn + 0.10 * sin(stage.bar * PI) * on + TAU * smoothstep(0.0, 1.0, joy), 0.05 * sin(stage.beat * PI) * on)
	skull.position = Vector3(0, -0.06 * down * (0.4 + on), 0)
	var show := -1
	if lane.count > 0:
		show = lane.count
	elif lane.line and lane.state == 1 and stage.rate > 0 and fposmod(stage.beat, 2.0) < 1.0:
		show = 6
	elif lane.cheer > 0.93:
		show = 5
	for pair in [["bar", stage.bar], ["t", stage.clock], ["voice", clampf(lane.voice.get("voice", 0.0) * 1.15, 0, 1)], ["heat", on], ["pulse", stage.pulse], ["show", show], ["hot", exp(-lane.into * 6) if lane.count > 0 else 0.0]]:
		visor.set_shader_parameter(pair[0], pair[1])
	for cone in cones:
		cone.scale = Vector3.ONE * (1.0 + 0.10 * down * (0.4 + on) + 0.12 * lane.voice.get("voice", 0.0))
	for lamp in strips:
		lamp.albedo_color = lane.color * (0.35 + 1.5 * on * (0.5 + 0.5 * stage.pulse) + lane.cheer)
