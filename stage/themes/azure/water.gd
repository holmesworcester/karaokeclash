extends Node2D
## The fountain in the pool, which stands as high as the voice.

const Cut := preload("res://themes/azure/cut.gd")
const BOX := Rect2(-0.30, 0.24, 0.60, 0.70)

func _init(which: int) -> void:
	material = Cut.look(CODE, {water = Cut.JEWELS[which].water})
	draw.connect(draw_rect.bind(BOX, Color.WHITE))

func put(key: String, value) -> void:
	material.set_shader_parameter(key, value)

const CODE := "shader_type canvas_item;\n" + Cut.RAMP + Cut.DIM + """
uniform vec3 water; uniform float dot_; uniform float voice[8]; uniform float beat;
// A thread of water from 0 to `far`, `high` in the middle. It leaves thin and lands thick, in drops.
float thread(vec2 p, float far, float high, float thin) {
	float u = p.x / far * 2. - 1.;
	if (abs(u) > 1. || p.y < 0. || high < .002) return 0.;
	float slope = 4. * high * u / far;
	float d = abs(p.y - high * (1. - u * u)) / sqrt(1. + slope * slope);
	float fall = smoothstep(-.3, 1., u);
	float drops = mix(1., .30 + .70 * smoothstep(-.5, .2, sin(high * (u + 1.) * (u + 1.) * 90. / max(high, .12) - beat * 12.566)), fall);
	return clamp(.5 + (thin * (.75 + .9 * fall) - d) / dot_, 0., 1.) * drops * mix(1., .7, fall);
}
void fragment() {
	vec2 p = vec2(-.30, .24) + UV * vec2(.60, .70); p.x = abs(p.x);
	float a = 0.;
	vec2 q = vec2(p.x, .853 - p.y);
	float top = .10 + .40 * voice[0];
	for (int k = 0; k < 4; k++) {
		float f = float(k);
		a = max(a, thread(q, .050 + .048 * f, (.085 + .38 * voice[k]) * (1. - .16 * f), .0014));
	}
	float stem = q.y / top;
	a = max(a, step(0., q.y) * clamp(.5 + (.0034 * (1. - stem * .8) - q.x) / dot_, 0., 1.) * step(stem, 1.));
	COLOR = vec4(dim(mix(ramp(water, .86), vec3(1.), .45), SCREEN_UV), a * .92);
}"""
