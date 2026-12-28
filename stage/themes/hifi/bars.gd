extends MeshInstance3D
## A fluorescent display: columns that rise with the band and with the singer's voice at its pitch.

const Kit := preload("res://themes/hifi/kit.gd")
const CODE := """shader_type spatial;
render_mode unshaded;
uniform float level[16]; uniform float peak[16]; uniform int across; uniform float rows; uniform vec3 tone : source_color;
void fragment() {
	vec2 g = vec2(UV.x * float(across), (1. - UV.y) * rows);
	int k = clamp(int(g.x), 0, across - 1); float row = floor(g.y);
	vec2 f = abs(fract(g) - .5); vec2 soft = fwidth(g) * .7;
	float cell = smoothstep(.40 + soft.x, .40 - soft.x, f.x) * smoothstep(.36 + soft.y, .36 - soft.y, f.y);
	float on = step(row + .5, level[k] * rows);
	on = max(on, 1. - step(.5, abs(row - floor(peak[k] * rows))));
	vec3 lit = row / rows > .74 ? vec3(1., .22, .12) : mix(tone, vec3(1.), .16) * 1.25;
	ALBEDO = vec3(.006, .010, .014) + cell * mix(tone * .07, lit, on);
}"""
var look: ShaderMaterial
var level := PackedFloat32Array()
var peak := PackedFloat32Array()
var across := 10

func _init() -> void:
	level.resize(16)
	peak.resize(16)

func dress(tone: Color, across_: int, rows: int, size: Vector2) -> void:
	across = across_
	var kit := Kit.new()
	kit.put("own", Kit.card(size.x, size.y))
	mesh = kit.whole()
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	look = Kit.shader(CODE)
	look.set_shader_parameter("across", across)
	look.set_shader_parameter("rows", float(rows))
	look.set_shader_parameter("tone", tone)
	material_override = look

func follow(stage: Node, lane, delta: float) -> void:
	var voice: float = lane.voice.get("voice", 0.0)
	var pitch: float = clampf((lane.voice.get("pitch", 57.0) - 45.0) / 30.0, 0, 1) * (across - 1)
	for k in across:
		var at := float(k) / (across - 1) * 3.0
		var band: float = lerpf(stage.music[int(at)], stage.music[mini(3, int(at) + 1)], fposmod(at, 1.0))
		var want: float = band * (0.12 + 0.38 * lane.heat) * (0.8 + 0.2 * sin(k * 2.4 + stage.clock * 5)) + voice * 0.85 * exp(-pow((k - pitch) / 2.6, 2)) + 0.4 * lane.cheer * lane.heat
		level[k] = lerpf(level[k], clampf(want, 0.04, 1.0), 1.0 - exp(-delta * (26.0 if want > level[k] else 8.0)))
		peak[k] = maxf(level[k], peak[k] - delta * 0.45)
	look.set_shader_parameter("level", level)
	look.set_shader_parameter("peak", peak)
