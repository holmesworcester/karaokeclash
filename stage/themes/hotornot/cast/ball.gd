extends "res://themes/hotornot/cast/guest.gd"
## A mirror ball. It has been the center of attention for so long that it wears a crown.

const FACETS := """
	float high = asin(clamp(at.y / length(at), -1., 1.));
	float row = floor(high / 3.14159 * 25.);
	float mid = (row + .5) / 25. * 3.14159;
	float many = max(3., floor(cos(mid) * 50.));
	float round = fract(atan(at.x, at.z) / 6.28318 + t) * many;
	float cell = floor(round);
	float a = ((cell + .5) / many - t) * 6.28318;
	vec3 flat_ = vec3(sin(a) * cos(mid), sin(mid), cos(a) * cos(mid));
	vec2 tilt = vec2(h1(vec2(cell, row)), h1(vec2(row, cell + 7.))) - .5;
	flat_ = normalize(flat_ + .16 * vec3(tilt.x, tilt.y, 0.));
	vec2 edge = abs(vec2(fract(round), fract(high / 3.14159 * 25.)) - .5);
	float far = clamp(max(fwidth(edge.x), fwidth(edge.y)) * 1.2, 0., 1.);
	float glass = mix(1. - smoothstep(.42, .47, max(edge.x, edge.y)), .85, far);
	n = normalize((VIEW_MATRIX * MODEL_MATRIX * vec4(flat_, 0.)).xyz);
	float twinkle = pow(h1(vec2(cell + floor(t * 31.), row)), 9.);
	c *= mix(.05, .75 + .5 * h1(vec2(cell, row * 3.)), glass);
	e = glass * twinkle * 1.1 * lamp;
"""
var glass: ShaderMaterial
var crown: Node3D

func build() -> void:
	swing = 0.55
	glass = paint(Color(0.93, 0.94, 0.97), {gloss = 0.9, metal = 0.93, PRINT = FACETS})
	Shape.solid(body, Shape.ball(0.98), glass, Vector3(0, 1.76, 0))
	Shape.solid(body, Shape.rod(0.018, 0.018, 2.4), paint(Color(0.2, 0.2, 0.2)), Vector3(0, 3.9, 0))
	crown = Node3D.new()
	crown.position = Vector3(0.10, 2.63, 0.05)
	body.add_child(crown)
	var gold := paint(Color(1.0, 0.72, 0.22), {gloss = 0.9, metal = 0.8, glow = 0.06})
	var gem := paint(tone, {gloss = 0.95, glow = 0.25})
	Shape.solid(crown, Shape.keep("crown", func() -> Mesh: return Shape.turned([Vector2(0.44, 0), Vector2(0.48, 0.02), Vector2(0.48, 0.07), Vector2(0.45, 0.09), Vector2(0.47, 0.20), Vector2(0.45, 0.20), Vector2(0.43, 0.09)])), gold)
	for k in 9:
		var a := TAU * k / 9
		var out := Vector3(sin(a), 0, cos(a))
		Shape.solid(crown, Shape.rod(0.012, 0.135, 0.26, 4), gold, out * 0.475 + Vector3(0, 0.30, 0), Vector3(1, 1, 0.35), Vector3(0, a, 0))
		Shape.solid(crown, Shape.ball(0.045), gold, out * 0.48 + Vector3(0, 0.45, 0))
		Shape.solid(crown, Shape.ball(0.042), gem, out * 0.48 + Vector3(0, 0.12, 0), Vector3(1, 1, 0.6), Vector3(0, a, 0))
	face.position = Vector3(0, 1.98, 0.89)
	face.build(tone, tone.lerp(Color(0.9, 0.9, 0.95), 0.35), 0.27, 0.37, 0.60, 0.24, 0.44)

## It hangs, so it swings from the ceiling and turns under its own face.
func perform(beat: float, heat: float, _voice: float, cheer: float) -> void:
	glass.set_shader_parameter("t", beat / 32.0)
	var t := fposmod(beat, 1.0)
	crown.rotation = Vector3(0.10, 0, -0.16 + 0.10 * heat * sin(t * 12.0) * exp(-t * 4.0))
	crown.position.y = 2.63 + 0.10 * heat * absf(sin(PI * t)) + 0.25 * cheer * absf(sin(PI * t))
	body.position.y *= 0.4
