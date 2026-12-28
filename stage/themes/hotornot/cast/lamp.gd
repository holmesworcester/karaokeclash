extends "res://themes/hotornot/cast/guest.gd"
## The lamp on the bar. Sixty watts, and not one of them is flattering.

var shade: ShaderMaterial
var hat := Node3D.new()
var chain := []

func build() -> void:
	swing = 0.4
	var brass := paint(Color(0.86, 0.62, 0.28), {gloss = 0.85, metal = 0.7})
	Shape.solid(body, Shape.keep("lamp foot", func() -> Mesh: return Shape.turned([Vector2(0, 0), Vector2(0.62, 0), Vector2(0.64, 0.05), Vector2(0.58, 0.11), Vector2(0.34, 0.16), Vector2(0.24, 0.26), Vector2(0.34, 0.44), Vector2(0.40, 0.62), Vector2(0.32, 0.82), Vector2(0.14, 0.94), Vector2(0.10, 1.05), Vector2(0.16, 1.10), Vector2(0.08, 1.16), Vector2(0.06, 1.7)])), brass)
	hat.position = Vector3(0, 1.2, 0)
	body.add_child(hat)
	shade = paint(Color(0.96, 0.84, 0.62), {gloss = 0.08, HEAD = "uniform float watts;", PRINT = """
	float thread = .5 + .5 * sin(UV.x * 1500.) * (1. - clamp(fwidth(UV.x * 1500.) * .3, 0., 1.));
	c *= .90 + .10 * thread;
	c *= 1. - .14 * smoothstep(.40, .5, abs(fract(UV.x * 24.) - .5));
	e = watts * (.35 + .75 * exp(-7. * pow(UV.y - .62, 2.))) * mix(1., .72, thread);
"""})
	Shape.solid(hat, Shape.keep("shade", func() -> Mesh: return Shape.turned([Vector2(1.16, 0), Vector2(1.17, 0.04), Vector2(0.66, 1.42), Vector2(0.65, 1.46)])), shade)
	var trim := paint(tone, {gloss = 0.35})
	Shape.solid(hat, Shape.donut(1.13, 1.21), trim, Vector3(0, 0.02, 0), Vector3(1, 1.3, 1))
	Shape.solid(hat, Shape.donut(0.63, 0.69), trim, Vector3(0, 1.45, 0), Vector3(1, 1.3, 1))
	for k in 48:
		var a := TAU * k / 48
		Shape.solid(hat, Shape.keep("tassel", func() -> Mesh: return Shape.turned([Vector2(0.012, -0.17), Vector2(0.032, -0.16), Vector2(0.03, -0.06), Vector2(0.012, 0)], 6)), trim, Vector3(sin(a) * 1.17, 0, cos(a) * 1.17))
	for k in 9:
		chain.append(Shape.solid(hat, Shape.ball(0.022 if k < 8 else 0.06), brass, Vector3(0.62, -0.05 * k, 0.75)))
	face.reparent(hat, false)
	face.position = Vector3(0, 0.90, 0.82)
	face.rotation.x = -0.34
	face.build(tone, tone.lerp(Color(0.96, 0.84, 0.62), 0.4), 0.27, 0.37, 0.52, 0.30, 0.30)

func perform(beat: float, heat: float, voice: float, cheer: float) -> void:
	var t := fposmod(beat, 1.0)
	var late := exp(-t * 3.4) * cos(t * 10.0)
	var side := -1.0 if posmod(floori(beat), 2) else 1.0
	hat.rotation.z = -0.13 + 0.11 * heat * side * late
	hat.position.y = 1.2 + 0.05 * cheer
	shade.set_shader_parameter("watts", 0.10 + 0.30 * heat + 0.75 * voice + 0.12 * heat * exp(-t * 4.0))
	for k in chain.size():
		chain[k].position = Vector3(0.62 + 0.016 * k * side * late * heat * 2, -0.05 * k - 0.02, 0.75)
