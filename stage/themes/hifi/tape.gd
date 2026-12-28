extends "res://themes/hifi/machine.gd"
## A blank cassette: a glossy shell, a printed label in the singer's stripes, and reels that turn.

const REELS := """shader_type spatial;
render_mode unshaded;
uniform float angle; uniform float spent; uniform float lamp;
void fragment() {
	vec2 p = (UV - .5) * vec2(2.9, .86) * vec2(1., -1.);
	vec3 c = vec3(.035, .035, .045);
	float gloss = 0.;
	for (int k = 0; k < 2; k++) {
		float side = float(k) * 2. - 1.;
		vec2 q = p - vec2(side * .78, 0.);
		float d = length(q); float a = atan(q.y, q.x) ;
		float full = k == 0 ? 1. - spent : spent;
		float r = sqrt(mix(.115, .60, full));
		float soft = fwidth(d);
		float sheen = pow(abs(cos(a - .8)), 14.) * .5 + .06 * sin(d * 160.);
		c = mix(c, vec3(.20, .085, .05) + sheen * vec3(.55, .32, .24), smoothstep(r + soft, r - soft, d));
		c = mix(c, vec3(.93, .92, .88), smoothstep(.30 + soft, .30 - soft, d));
		float turn = mod(a + angle * (k == 0 ? 1.15 : 1.), 1.0472) - .5236;
		float tooth = smoothstep(soft, -soft, abs(turn) * d - .035) * smoothstep(.10, .12, d);
		c = mix(c, mix(vec3(.015), vec3(.93, .92, .88), tooth), smoothstep(.21 + soft, .21 - soft, d));
	}
	// The pane between the reels, with its scale.
	float mark = step(abs(p.x), .30) * step(.30, abs(p.y)) * step(.75, fract(p.x * 14.));
	ALBEDO = mix(c, vec3(.8), mark * .8) * (.62 + .5 * lamp);
}"""
const BACK := Vector3(0, 0, -1.3)
const FRONT := Vector3(0, 0, 0.9)
const LABEL := Vector3(0, 0, 1.9)
var reels: ShaderMaterial

func build() -> void:
	tags = [["LID", Vector3(1.7, 1.2, 0), BACK], ["TAPE", Vector3(0.95, -0.35, 0), Vector3.ZERO], ["OTHER LID", Vector3(1.2, -1.2, 0), FRONT], ["ADVERTISING", Vector3(-1.2, 1.0, 0), LABEL]]
	Kit.solid(self, tone, "tape", func(kit) -> void:
		kit.away = BACK
		kit.put("black", Kit.slab(Vector3(4.0, 2.55, 0.17), 0.08), Vector3(0, 0, -0.085))
		kit.away = Vector3.ZERO
		for x in [-1.0, 1.0]:
			kit.put("board", Kit.rod(0.95 if x < 0 else 0.6, 0.13, 40), Vector3(0.95 * x, 0.1, 0), Vector3(PI / 2, 0, 0))
			kit.put("satin", Kit.rod(0.32, 0.16, 28), Vector3(0.95 * x, 0.1, 0), Vector3(PI / 2, 0, 0))
			kit.put("chrome", Kit.rod(0.09, 0.15, 16), Vector3(1.6 * x, -0.95, 0), Vector3(PI / 2, 0, 0))
		kit.put("copper", Kit.slab(Vector3(3.2, 0.03, 0.12), 0.01), Vector3(0, -1.12, 0))
		kit.away = FRONT
		kit.put("black", Kit.slab(Vector3(4.0, 2.55, 0.17), 0.08), Vector3(0, 0, 0.085))
		kit.put("black", Kit.slab(Vector3(2.7, 0.52, 0.25), 0.07), Vector3(0, -1.0, 0.125))
		for x in [-1.0, 1.0]:
			for y in [-1.0, 1.0]:
				kit.put("chrome", Kit.rod(0.075, 0.04), Vector3(1.86 * x, 1.13 * y, 0.17), Vector3(PI / 2, 0, 0))
			kit.put("ink", Kit.rod(0.11, 0.02), Vector3(0.95 * x, -1.0, 0.25), Vector3(PI / 2, 0, 0)))
	var label := Kit.solid(shelf(LABEL), tone, "label", func(kit) -> void: kit.put("paper", Kit.card(3.62, 1.72), Vector3(0, 0.22, 0.176)))
	label.set_surface_override_material(0, Kit.face(self, "label " + tone.to_html(), Vector2i(1024, 488), _label))
	var pane := Kit.solid(shelf(LABEL), tone, "reels", func(kit) -> void: kit.put("paper", Kit.card(2.55, 0.756), Vector3(0, 0.14, 0.182)))
	reels = Kit.shader(REELS)
	pane.set_surface_override_material(0, reels)

func _label(on: Control) -> void:
	var box := StyleBoxFlat.new()
	box.set_corner_radius_all(40)
	box.bg_color = CREAM
	on.draw_style_box(box, Rect2(0, 0, 1024, 488))
	for n in 5:
		on.draw_rect(Rect2(0, 330 + n * 22, 1024, 20), stripe(4 - n) if n < 4 else tone)
		var x := 742 + n * 34
		on.draw_colored_polygon(PackedVector2Array([Vector2(x, 0), Vector2(x + 31, 0), Vector2(x + 31 - 110, 110), Vector2(x - 110, 110)]), stripe(n) if n > 0 else tone)
	words(on, "AQ-90", Vector2(44, 98), 104, INK)
	words(on, "HIGHER BIAS", Vector2(392, 52), 22, INK, true)
	words(on, "45 MIN. A SIDE", Vector2(392, 86), 18, INK, true)
	words(on, "ADEQUON®", Vector2(44, 476), 28, INK, true)
	words(on, "SIDE A", Vector2(850, 476), 28, INK, true)
	box.bg_color = INK
	on.draw_style_box(box, Rect2(142, 125, 740, 234))

func work(stage: Node, _lane, _delta: float) -> void:
	reels.set_shader_parameter("angle", angle)
	reels.set_shader_parameter("spent", 0.15 + 0.7 * fposmod(stage.bar / 96.0, 1.0))
	reels.set_shader_parameter("lamp", 0.35 * wake)
