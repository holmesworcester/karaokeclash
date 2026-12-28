extends "res://themes/hotornot/cast/guest.gd"
## A microphone that did not just wake up. Its hair says otherwise.

var hair: ShaderMaterial

func build() -> void:
	var black := paint(Color(0.10, 0.10, 0.12), {gloss = 0.62})
	var steel := paint(Color(0.86, 0.87, 0.90), {gloss = 0.85, metal = 0.9})
	Shape.solid(body, Shape.keep("mic foot", func() -> Mesh: return Shape.turned([Vector2(0, 0), Vector2(0.62, 0), Vector2(0.64, 0.05), Vector2(0.60, 0.13), Vector2(0.16, 0.19), Vector2(0.11, 0.26), Vector2(0.11, 0.5)])), black)
	Shape.solid(body, Shape.keep("mic body", func() -> Mesh: return Shape.turned([Vector2(0, 0.34), Vector2(0.20, 0.34), Vector2(0.24, 0.38), Vector2(0.37, 1.22), Vector2(0.45, 1.34), Vector2(0.47, 1.40), Vector2(0.47, 1.47), Vector2(0, 1.47)])), black)
	Shape.solid(body, Shape.donut(0.40, 0.50), paint(tone, {gloss = 0.8}), Vector3(0, 1.36, 0), Vector3(1, 1.3, 1))
	Shape.solid(body, Shape.keep("mic switch", func() -> Mesh: return Shape.block(Vector3(0.07, 0.14, 0.05), 0.03)), steel, Vector3(0, 0.92, 0.31), Vector3.ONE, Vector3(-0.15, 0, 0))
	var mesh := paint(Color(0.80, 0.81, 0.84), {gloss = 0.7, metal = 0.75, PRINT = """
	vec2 q = vec2(atan(at.x, at.z) * 13., asin(clamp(at.y / length(at), -1., 1.)) * 13.);
	vec2 w = abs(fract(vec2(q.x + q.y, q.x - q.y) * .72) - .5);
	float wire = smoothstep(.20, .34, max(w.x, w.y));
	float far = clamp(fwidth(q.y) * 1.3, 0., 1.);
	wire = mix(wire, .55, far);
	c *= mix(.10, 1., wire); g *= .4 + .6 * wire;
	n = normalize(n + (1. - far) * .5 * (VIEW_MATRIX * vec4(dFdx(wire) * -3., dFdy(wire) * 3., 0., 0.)).xyz);
"""})
	Shape.solid(body, Shape.ball(0.78), mesh, Vector3(0, 2.02, 0), Vector3(1, 0.96, 1))
	Shape.solid(body, Shape.keep("mic band", func() -> Mesh: return Shape.turned([Vector2(0.77, -0.075), Vector2(0.805, -0.06), Vector2(0.81, 0), Vector2(0.805, 0.06), Vector2(0.77, 0.075)])), steel, Vector3(0, 1.93, 0))
	hair = paint(Color(0.46, 0.22, 0.09), {gloss = 0.5, HEAD = "uniform vec3 blow;", BEND = "VERTEX += blow * UV.y * UV.y;", PRINT = "c *= COLOR.rgb * (.55 + .6 * UV.y);"})
	Shape.solid(body, Shape.keep("hair", _hair), hair, Vector3(0, 2.02, 0)).extra_cull_margin = 1.0
	face.position = Vector3(0, 2.13, 0.70)
	face.build(tone, Color(0.62, 0.62, 0.66), 0.235, 0.32, 0.47, 0.25, 0.42)

## Flat where it was slept on, and straight up where it was not.
func _hair() -> Mesh:
	var make := SurfaceTool.new()
	make.begin(Mesh.PRIMITIVE_TRIANGLES)
	var dice := RandomNumberGenerator.new()
	dice.seed = 11
	for tuft in 34:
		var a := dice.randf() * TAU
		var tilt := sqrt(dice.randf()) * 1.12
		var root := Vector3(sin(tilt) * cos(a), cos(tilt), sin(tilt) * sin(a) * (0.55 if sin(a) > 0 else 1.0)).normalized()
		var up := smoothstep(-0.55, 0.25, root.x)
		var way := (root * 0.7 + Vector3(-1.2 * (1.0 - up) + 0.5 * up * dice.randfn(0, 0.7), 1.25 * up + 0.1, dice.randfn(0, 0.35))).normalized()
		var long := lerpf(0.42, dice.randf_range(0.45, 0.92), up)
		var curl := Vector3(dice.randfn(0, 0.35), -0.25 - 0.3 * (1.0 - up), dice.randfn(0, 0.2))
		for k in 13:
			var from := (root + 0.13 * Vector3(dice.randfn(), dice.randfn(), dice.randfn())).normalized() * 0.74
			var go := (way + 0.16 * Vector3(dice.randfn(), dice.randfn(), dice.randfn())).normalized()
			var far := long * dice.randf_range(0.75, 1.1)
			var points := []
			for s in 6:
				var u := s / 5.0
				points.append(from + go * far * u + curl * far * u * u)
			var shade := dice.randf_range(0.65, 1.35)
			Shape.strand(make, points, 0.026, Color(shade, shade, shade))
	return make.commit()

func perform(beat: float, heat: float, _voice: float, cheer: float) -> void:
	var t := fposmod(beat, 1.0)
	var side := -1.0 if posmod(floori(beat), 2) else 1.0
	var late := exp(-t * 4.0) * cos(t * 13.0)
	hair.set_shader_parameter("blow", Vector3(0.22 * side * late, 0.20 * sin(t * 13.0) * exp(-t * 4.0) + 0.1 * cheer, 0) * heat)
