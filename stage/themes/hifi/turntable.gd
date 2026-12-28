extends "res://themes/hifi/machine.gd"
## A direct-drive turntable. The arm swings over when a turn comes near and lands as the singing starts.

const GROOVES := """shader_type spatial;
render_mode unshaded;
uniform float angle;
void fragment() {
	vec2 p = (UV - .5) * 2.; float d = length(p); float a = atan(p.y, p.x);
	if (d > 1.) discard;
	float cut = step(abs(d - .62), .008) + step(abs(d - .80), .006) + step(abs(d - .47), .006);
	float fine = .5 + .5 * sin(d * 260. + sin(a + angle) * 1.2);
	float gleam = pow(abs(cos(a - .9)), 26.) + .45 * pow(abs(cos(a - 2.3)), 40.);
	float warp = .85 + .15 * sin(a * 3. + angle * 3.);
	ALBEDO = vec3(.014) + vec3(.95, .97, 1.) * gleam * (.30 + .25 * fine) * warp * (1. - .7 * cut) * smoothstep(.36, .42, d) * smoothstep(1., .97, d) + vec3(.05) * cut;
}"""
const BASE := Vector3(0, -1.0, 0)
const PLATTER := Vector3(0, 0.55, 0)
const RECORD := Vector3(0, 1.25, 0)
const ARM := Vector3(0, 0.75, 0)
var platter := Node3D.new()
var label_: Node3D
var arm := Node3D.new()
var lift := Node3D.new()
var record: ShaderMaterial
var strobe: ShaderMaterial

func build() -> void:
	tags = [["MUSIC", Vector3(-1.7, 0.3, -0.5), RECORD], ["PLATE", Vector3(-1.9, 0.2, 0.4), PLATTER], ["TINY ARM", Vector3(1.72, 0.45, -1.4), ARM], ["FLOOR", Vector3(1.9, -0.3, 1.3), BASE]]
	Kit.solid(self, tone, "table", func(kit) -> void:
		kit.away = BASE
		kit.put("black", Kit.slab(Vector3(4.6, 0.3, 3.3), 0.1), Vector3(0, -0.28, 0))
		for x in [-1.9, 1.9]:
			for z in [-1.3, 1.3]:
				kit.put("chrome", Kit.rod(0.24, 0.2, 28), Vector3(x, -0.5, z))
		kit.away = BASE * 0.5
		kit.put("copper", Kit.rod(0.62, 0.16, 40), Vector3(-0.55, 0, 0))
		kit.put("chrome", Kit.rod(0.2, 0.3, 24), Vector3(-0.55, 0.02, 0))
		kit.put("board", Kit.slab(Vector3(1.3, 0.05, 1.6), 0.01), Vector3(1.3, 0, 0.4))
		for n in 8:
			kit.put(["ink", "chrome"][n % 2], Kit.rod(0.09, 0.2, 14), Vector3(0.85 + 0.3 * (n % 4), 0.06, 0.1 + 0.55 * (n / 4)))
		kit.away = Vector3.ZERO
		kit.put("satin", Kit.slab(Vector3(4.6, 0.34, 3.3), 0.1))
		kit.put("matte", Kit.rod(1.5, 0.06, 64), Vector3(-0.55, 0.18, 0))
		kit.put("chrome", Kit.rod(0.34, 0.12, 36), Vector3(1.72, 0.22, -0.95))
		kit.put("black", Kit.rod(0.28, 0.2, 36), Vector3(1.72, 0.26, -0.95))
		kit.put("ink", Kit.slab(Vector3(0.12, 0.03, 1.1), 0.01), Vector3(2.0, 0.18, 0.75))
		kit.put("chrome", Kit.slab(Vector3(0.26, 0.12, 0.14), 0.03), Vector3(2.0, 0.23, 0.62))
		kit.put("chrome", Kit.slab(Vector3(0.44, 0.1, 0.44), 0.04), Vector3(-1.95, 0.19, 1.3))
		kit.put("black", Kit.rod(0.13, 0.22, 24), Vector3(-1.98, 0.25, 0.86)))
	platter.position = Vector3(-0.55, 0.22, 0)
	shelf(PLATTER).add_child(platter)
	Kit.solid(platter, tone, "platter", func(kit) -> void:
		kit.put("satin", Kit.rod(1.46, 0.12, 72))
		for k in 60:
			var a := TAU * k / 60
			kit.put("ink", Kit.slab(Vector3(0.07, 0.05, 0.02), 0.005), Vector3(sin(a), 0, cos(a)) * 1.46, Vector3(0, a, 0)))
	var disc := Kit.solid(shelf(RECORD), tone, "record", func(kit) -> void: kit.put("black", Kit.card(2.76, 2.76), Vector3(-0.55, 0.30, 0), Vector3(-PI / 2, 0, 0)))
	record = Kit.shader(GROOVES)
	disc.set_surface_override_material(0, record)
	var spindle := Node3D.new()
	spindle.position = platter.position
	shelf(RECORD).add_child(spindle)
	label_ = spindle
	var label := Kit.solid(spindle, tone, "record label", func(kit) -> void:
		kit.put("paper", Kit.card(0.98, 0.98), Vector3(0, 0.087, 0), Vector3(-PI / 2, 0, 0))
		kit.put("chrome", Kit.rod(0.035, 0.2, 12), Vector3(0, 0.14, 0)))
	var art := Kit.face(self, "record " + tone.to_html(), Vector2i(384, 384), _art)
	label.set_surface_override_material(0, art)
	arm.position = Vector3(1.72, 0.42, -0.95)
	shelf(ARM).add_child(arm)
	arm.add_child(lift)
	Kit.solid(lift, tone, "arm", func(kit) -> void:
		var path := [Vector3(0, 0, -0.45), Vector3(0, 0, 0.5)]
		for n in range(1, 13):  # One long S.
			path.append(Vector3(-0.36 * smoothstep(0, 1, n / 12.0) + 0.05 * sin(TAU * n / 12.0), 0, 0.5 + 1.55 * n / 12.0))
		for n in path.size() - 1:
			var way: Vector3 = path[n + 1] - path[n]
			kit.put("chrome", Kit.pill(0.038, way.length() + 0.07), (path[n] + path[n + 1]) / 2, Vector3(PI / 2, 0, 0) + Vector3(0, atan2(way.x, way.z), 0))
		kit.put("satin", Kit.rod(0.15, 0.3, 28), Vector3(0, 0, -0.45), Vector3(PI / 2, 0, 0))
		kit.put("black", Kit.slab(Vector3(0.18, 0.09, 0.36), 0.03), Vector3(-0.42, -0.03, 2.18), Vector3(0, -0.45, 0)))
	strobe = Kit.lamp(Color.RED)
	Kit.solid(self, tone, "strobe", func(kit) -> void: kit.put("own", Kit.ball(0.07), Vector3(-1.98, 0.38, 0.86)), {own = strobe})

func _art(on: Control) -> void:
	var c := Vector2(192, 192)
	on.draw_circle(c, 190, tone, true, -1, true)
	for n in 5:
		on.draw_line(Vector2(20 + n * 3, 214 + n * 17), Vector2(364 - n * 3, 214 + n * 17), stripe(n), 15)
	on.draw_arc(c, 192, 0, TAU, 64, INK, 10, true)
	words(on, "ADEQUON®", Vector2(192, 120), 32, INK, true, true)
	words(on, "33⅓", Vector2(192, 178), 40, INK, false, true)

func work(_stage: Node, lane, delta: float) -> void:
	var near: float = lane.to_go if lane.line else INF
	var over: bool = lane.state == 3 or near < 2.2
	arm.rotation.y = lerp_angle(arm.rotation.y, -0.42 - 0.12 * loud * 0.3 if over else 0.08, 1.0 - exp(-delta * 2.6))
	lift.rotation.x = lerpf(lift.rotation.x, 0.012 if lane.state == 3 else -0.10, 1.0 - exp(-delta * 9.0))
	lift.rotation.x += 0.004 * kick * sin(angle * 20)
	platter.rotation.y = -angle
	label_.rotation.y = -angle
	record.set_shader_parameter("angle", angle)
	strobe.set_shader_parameter("body", Color(0.3, 0.03, 0.02).lerp(Color(2.0, 0.35, 0.2), clampf(wake * 0.5 + loud * 0.7, 0, 1)))
