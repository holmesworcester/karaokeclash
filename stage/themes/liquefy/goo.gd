extends Node
## Thick shake. Whatever is drawn into this as flat color or soft drops comes out as one heavy, glossy,
## creamy body: drops that touch run together, edges swell round, and the light slides over them.

const HALF := 0.5    ## The goo is shaped at half size, which also rounds it off.
const LOOK := """shader_type canvas_item;
render_mode unshaded;
uniform sampler2D map : filter_linear, repeat_disable;
uniform vec2 texel; uniform float t;
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3. - 2. * f);
	return mix(mix(h1(i), h1(i + vec2(1, 0)), f.x), mix(h1(i + vec2(0, 1)), h1(i + vec2(1)), f.x), f.y);
}
void fragment() {
	vec4 s = textureLod(map, UV, 0.);
	if (s.a < .4) discard;
	// How deep in we are, and which way the surface falls away: from eight looks around.
	vec2 fall = vec2(0.); float deep = 0.;
	for (int k = 0; k < 8; k++) {
		float a = float(k) * .7854; vec2 d = vec2(cos(a), sin(a));
		float near = textureLod(map, UV + d * texel * 4.5, 0.).a;
		float far = textureLod(map, UV + d * texel * 10., 0.).a;
		fall -= d * (near + far); deep += near + far;
	}
	deep /= 16.;
	vec3 n = normalize(vec3(fall * .34, 1.));
	vec3 light = normalize(vec3(-.55, -.7, .65));
	vec3 base = s.rgb / s.a;
	// Cream not quite stirred in.
	vec2 p = UV / texel / 34.;
	p += 2.2 * vec2(noise(p * .6 + vec2(0., t * .5)), noise(p * .6 + vec2(5., -t * .4)));
	float ribbon = smoothstep(.56, .76, noise(p * 1.1 + vec2(t * .2, t * .7)));
	base = mix(base, vec3(1., .96, .92), ribbon * .32);
	float lit = dot(n, light);
	vec3 c = base * (.82 + .24 * lit);
	c = mix(c, base * base * .86, smoothstep(.85, .45, deep) * .55);                 // Thick at the rim.
	c += vec3(1., .96, .95) * pow(max(dot(n, light), 0.), 5.) * .24;                 // A milky sheen,
	c = mix(c, vec3(1.), smoothstep(.955, .99, dot(n, normalize(vec3(-.45, -.6, .66)))));  // and a wet shine.
	c += vec3(.16, .10, .12) * smoothstep(.55, .95, dot(n, vec3(.55, .68, .48)));    // Light come through from behind.
	COLOR = vec4(c, smoothstep(.4, .56, s.a));
}
"""

var map := SubViewport.new()
var pen := Control.new()
var card := ColorRect.new()
var drop := GradientTexture2D.new()   ## Solid in the middle, fading out: at .5 it is .72 of its width.
var look := ShaderMaterial.new()
var painter: Callable
var splashes := []    ## Drops that are in the air: where from, what color, how big, how many, and for how long so far.
var _then := -1.0
const AIR := 1.1      ## Seconds a drop flies.

func _init(z: int, painter_: Callable) -> void:
	painter = painter_
	drop.width = 64
	drop.height = 64
	drop.fill = GradientTexture2D.FILL_RADIAL
	drop.fill_from = Vector2(0.5, 0.5)
	drop.fill_to = Vector2(1.0, 0.5)
	drop.gradient = Gradient.new()
	drop.gradient.offsets = PackedFloat32Array([0.0, 0.5, 1.0])
	drop.gradient.colors = PackedColorArray([Color.WHITE, Color(1, 1, 1, 0.85), Color(1, 1, 1, 0.0)])
	map.transparent_bg = true
	map.disable_3d = true
	map.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(map)
	pen.draw.connect(func() -> void: painter.call(self))
	map.add_child(pen)
	var layer := CanvasLayer.new()
	layer.layer = z
	add_child(layer)
	look.shader = Shader.new()
	look.shader.code = LOOK
	card.material = look
	card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(card)

func update(size: Vector2, seconds: float) -> void:
	var delta := 0.0 if _then < 0.0 else clampf(seconds - _then, 0.0, 0.1)
	_then = seconds
	for it in splashes:
		it.age += delta
	splashes = splashes.filter(func(it): return it.age < AIR)
	map.size = Vector2i(size * HALF)
	card.size = size
	look.set_shader_parameter("map", map.get_texture())
	look.set_shader_parameter("texel", Vector2.ONE / Vector2(map.size))
	look.set_shader_parameter("t", seconds)
	pen.queue_redraw()

## Everything below is in points of the screen.
func place(at := Transform2D.IDENTITY) -> void:
	pen.draw_set_transform_matrix(Transform2D(0, Vector2.ONE * HALF, 0, Vector2.ZERO) * at)

func blob(at: Vector2, r: float, color: Color) -> void:
	if r > 0.5:
		var half := r / 0.72
		pen.draw_texture_rect(drop, Rect2(at - Vector2(half, half), Vector2(half, half) * 2), false, color)

func body(shape: PackedVector2Array, color: Color) -> void:
	if Geometry2D.triangulate_polygon(shape):
		pen.draw_colored_polygon(shape, color)

func rope(line: PackedVector2Array, wide: float, color: Color) -> void:
	pen.draw_polyline(line, color, wide, true)

## A heavy string of it from `at`: it stretches, thins at the neck, lets the bulb go, and starts over.
## `age` runs 0 to 1 through one drop.
func drip(at: Vector2, long: float, r: float, age: float, color: Color) -> void:
	blob(at, r * 1.25, color)
	var out := minf(1.0, age / 0.7)
	var fall := maxf(0.0, age - 0.7) / 0.3
	var reach := long * out * out * (3.0 - 2.0 * out) * (1.0 - 0.7 * minf(1.0, fall * 3.0))
	var steps := int(reach / (r * 0.3)) + 1
	for k in steps + 1:
		var f := k / float(steps)
		var neck := 1.0 - 0.55 * out * sin(PI * clampf(f * 1.1, 0, 1))
		blob(at + Vector2(0, reach * f), r * 0.8 * neck, color)
	if fall <= 0.0:
		blob(at + Vector2(0, reach), r * (0.8 + 0.55 * out), color)
	else:
		var y := long + long * 1.6 * fall * fall
		blob(at + Vector2(0, y), r * 1.2 * (1.0 - 0.5 * fall * fall), color)
		blob(at + Vector2(0, y - r * 1.1), r * 0.7 * (1.0 - fall), color)

## Throw some of it: `u` is the size of the window, `strong` 1 for a splash and 2 for an eruption.
func throw(at: Vector2, color: Color, u: float, many: int, strong := 1.0) -> void:
	splashes.append({at = at, color = color, u = u, many = many, strong = strong, age = 0.0, seed_ = splashes.size() * 17 + many})
	if splashes.size() > 24:
		splashes.pop_front()

## Call this from the painter, with the pen at rest.
func fly() -> void:
	for it in splashes:
		var t: float = it.age / AIR
		for n in it.many:
			var dice := absi(hash(Vector2i(it.seed_, n)))
			var angle := -PI * (0.06 + 0.88 * (dice % 101) / 100.0)
			var speed: float = (240 + (dice >> 8) % 320) * it.u * it.strong
			var go := Vector2(cos(angle), sin(angle)) * speed
			var fall: float = 760 * it.u * it.strong
			var at: Vector2 = it.at + go * t + Vector2(0, fall * t * t)
			var r: float = (15 + (dice >> 4) % 17) * it.u * (0.7 + 0.3 * it.strong) * (1.0 - 0.6 * t * t)
			blob(at, r, it.color)
			# A tail behind each, so that it reads as something thick and not as a ball.
			var back := (go + Vector2(0, 2 * fall * t)) * 0.035
			blob(at - back, r * 0.72, it.color)
			blob(at - back * 1.9, r * 0.45, it.color)
