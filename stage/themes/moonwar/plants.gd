extends RefCounted
## Night flowers. All of them are one mesh, and a shader bends them and opens them.

const Needle := preload("res://themes/moonwar/needle.gd")
const FLOWER := """shader_type canvas_item;
""" + Needle.WIND + Needle.SHADE + """
uniform vec3 paper; uniform vec3 own; uniform vec3 ink; uniform float heat; uniform float beat; uniform float wide_;
varying vec3 way; varying vec2 mood; varying float kind; varying float fresh;
void vertex() {
	kind = VERTEX.y;
	float az = VERTEX.x;
	float seed = fract(INSTANCE_CUSTOM.z);
	float age = t - INSTANCE_CUSTOM.x;
	float was = floor(INSTANCE_CUSTOM.z) * .1;
	// It springs open on the hit, a little too far, and settles.
	float o = age < 0. ? 0. : 1. - (1. - was) * exp(-age * 7.5) * cos(age * 13.);
	o *= 1. - smoothstep(0., 2.2, t - INSTANCE_CUSTOM.y);
	fresh = age < 0. ? 0. : exp(-age * 3.2);
	float big = age < 0. ? .8 : .72 + .16 * INSTANCE_CUSTOM.w;
	big *= mix(.8, 1., o) * (1. + .05 * beat * heat * o);
	float lean = (fract(seed * 9.1) - .5) * .5 + wind(COLOR.r * wide_, seed) * .9;
	float reach = COLOR.g * 10. + .2 * o;
	float tilt = .48 + .50 * fract(seed * 5.3);
	vec2 top = vec2(lean * reach * .55, -reach * (1. - .2 * lean * lean));
	float u = UV.x; float v = UV.y;
	way = vec3(u, v, az);
	mood = vec2(seed, o);
	if (kind < .5) {          // The stem.
		VERTEX = vec2(top.x * v * v + u * mix(.075, .04, v), top.y * v);
	} else if (kind < 1.5) {  // A leaf on each side.
		float side = az;
		float at = .30 + .14 * side;
		vec2 root = vec2(top.x * at * at, top.y * at);
		vec2 dir = normalize(vec2(side * .8 + lean, -.75));
		VERTEX = root + dir * v * 1.25 + vec2(-dir.y, dir.x) * (u * .10 * sin(3.1416 * pow(v, .8)) + side * .5 * v * v);
	} else if (kind < 3.5) {  // A petal: an arc that swings out from the axis of the flower.
		float inner = step(2.5, kind);
		// Five broad ones, six long ones or eight narrow ones, counted from the far side to the near.
		float sort_ = floor(fract(seed * 7.13) * 3.);
		float n = sort_ < .5 ? 5. : sort_ < 1.5 ? 6. : 8.;
		float slim = sort_ < .5 ? .66 : sort_ < 1.5 ? .34 : .27;
		float turned = -1.5708 + ceil(az * .5) * (mod(az, 2.) < .5 ? -1. : 1.) * 6.28318 / n + inner * 3.1416 / n;
		float here = step(az, n - .5);
		float a = mix(.60, .66 - .34 * inner, o);
		float b = mix(-1.25, (sort_ < .5 ? .75 : 1.25) - .45 * inner, o) + .02;
		float far = mix(1., .62, inner) * here;
		float r = (cos(a) - cos(a + b * v)) / b * far;
		float z = (sin(a + b * v) - sin(a)) / b * far;
		float wide = slim * far * pow(sin(3.1416 * pow(v, sort_ < .5 ? 1.25 : .8)), .8) * mix(.7, 1., o);
		vec2 out_ = vec2(cos(turned), sin(turned));
		vec2 flat_ = out_ * r + vec2(-out_.y, out_.x) * u * wide;
		z += u * u * wide * .34;
		vec2 p = vec2(flat_.x, -z * cos(tilt) + flat_.y * sin(tilt));
		float turn = lean * .8;
		VERTEX = top + mat2(vec2(cos(turn), sin(turn)), vec2(-sin(turn), cos(turn))) * p * big;
		way.z = sin(turned);
	} else {                  // Its heart.
		VERTEX = top + vec2(cos(az), sin(az) * sin(tilt)) * v * .15 * o * big + vec2(0., -.10 * o * big);
	}
}
void fragment() {
	float seed = mood.x; float o = mood.y;
	float a = abs(way.x);
	float solid = smoothstep(0., fwidth(a) * 1.4, 1. - a);
	vec3 c;
	if (kind < 1.5) {
		c = mix(ink, mix(own * .42, paper, .07), (1. - smoothstep(.2, .8, a)) * (.30 + .4 * way.y));
	} else if (kind < 3.5) {
		// Drawn with a needle: a rim, veins that thin out toward the tip and short strokes at the root.
		float fine = 1. - smoothstep(.12, .45, fwidth(way.x));
		float vein = abs(fract(way.x * 2.5) - .5) * 2.;
		float line = smoothstep(.26, .06, vein) * smoothstep(.98, .2, way.y) * .85 * mix(.45, 1., fine);
		line = max(line, smoothstep(.80, .98, a) * .80);
		line = max(line, smoothstep(.36, .0, way.y - .10 * vein) * .85);
		float odd = fract(seed * 23.7);
		vec3 tint = mix(paper, own, .10 + .50 * fract(seed * 11.9) * way.y);
		tint = odd > .90 ? mix(paper, vec3(1., .58, .26), .25 + .5 * way.y) : odd > .82 ? mix(paper, vec3(.42, .55, 1.), .2 + .5 * way.y) : tint;
		// Petals on the near side show their backs until they lie flat.
		float light = mix(.62 - .22 * way.z, .80 + .20 * way.y, o) * mix(.62, .80 + .24 * heat, o);
		light *= kind > 2.5 ? 1.04 : .92;
		c = mix(ink, tint * light, 1. - line * .92);
		c += tint * fresh * .5;
	} else {
		float dots = step(.5, fract(way.z * 1.9099)) * smoothstep(.45, .6, way.y);
		c = mix(ink, vec3(1., .84, .42) * (.85 + fresh), dots * .9);
		solid = 1.;
	}
	COLOR = vec4(mix(c, night, .66 * page(SCREEN_UV)), solid);
}"""

static func _strip(from: int, rows: int) -> PackedInt32Array:
	var order := PackedInt32Array()
	for k in rows - 1:
		var a := from + k * 2
		order.append_array([a, a + 1, a + 2, a + 1, a + 3, a + 2])
	return order

static func _mesh(points: PackedVector2Array, uvs: PackedVector2Array, order: PackedInt32Array) -> ArrayMesh:
	var parts := []
	parts.resize(Mesh.ARRAY_MAX)
	parts[Mesh.ARRAY_VERTEX] = points
	parts[Mesh.ARRAY_TEX_UV] = uvs
	parts[Mesh.ARRAY_INDEX] = order
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, parts)
	return mesh

## A stem, two leaves, sixteen petals from the far side to the near one, and a heart between them.
static func flower() -> ArrayMesh:
	var points := PackedVector2Array()
	var uvs := PackedVector2Array()
	var order := PackedInt32Array()
	var add := func(kind: float, az: float, rows: int) -> void:
		order.append_array(_strip(points.size(), rows))
		for k in rows:
			for u in [-1, 1]:
				points.append(Vector2(az, kind))
				uvs.append(Vector2(u, k / float(rows - 1)))
	add.call(0.0, 0.0, 8)
	add.call(1.0, -1.0, 5)
	add.call(1.0, 1.0, 5)
	for j in 4:
		add.call(2.0, j, 8)
	for j in 3:
		add.call(3.0, j, 8)
	var hub := points.size()
	points.append(Vector2(0, 4))
	uvs.append(Vector2.ZERO)
	for k in 13:
		points.append(Vector2(TAU * k / 12, 4))
		uvs.append(Vector2(0, 1))
		if k:
			order.append_array([hub, hub + k, hub + k + 1])
	for j in range(3, 8):
		add.call(3.0, j, 8)
	for j in range(4, 8):
		add.call(2.0, j, 8)
	return _mesh(points, uvs, order)

## Many flowers, each with four numbers and a place.
static func many(count: int, size: Vector2) -> MultiMeshInstance2D:
	var it := MultiMeshInstance2D.new()
	it.multimesh = MultiMesh.new()
	it.multimesh.transform_format = MultiMesh.TRANSFORM_2D
	it.multimesh.use_custom_data = true
	it.multimesh.use_colors = true
	it.multimesh.mesh = flower()
	it.multimesh.instance_count = count
	# They stand far above their roots, which may lie below the window.
	it.multimesh.custom_aabb = AABB(Vector3.ZERO, Vector3(size.x, size.y, 1))
	it.material = Needle.look(FLOWER)
	return it
