extends ColorRect
## The visualizers. As it was done then, each picture grows out of the last one: that one is moved, turned and
## dimmed, new sound is drawn on top, and at the very end a palette gives it the mic's color.

const COMMON := """shader_type canvas_item;
uniform sampler2D before : filter_linear, repeat_disable;
uniform vec2 size; uniform vec3 tone; uniform float t; uniform float dt; uniform float beat; uniform float pulse; uniform float voice; uniform float kick;
uniform vec4 music; uniform vec4 hits[6]; uniform vec4 past[20]; uniform float drift;
float stroke(float d, float w) { return smoothstep(w, w * .25, abs(d)); }
vec2 turned(vec2 p, float a) { return mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * p; }
// From black through the mic's color to white, in steps, as a palette of 256 colors gave it.
vec3 ink(float v) {
	v = floor(clamp(v, 0., 1.) * 47. + .5) / 47.;
	return v < .62 ? tone * v / .62 : mix(tone, vec3(1.), (v - .62) / .38);
}
// Rings where words have landed.
float rings(vec2 p) {
	float v = 0.;
	for (int k = 0; k < 6; k++) {
		float a = hits[k].z;
		if (a < .22) v += stroke(length(p - hits[k].xy) - .02 - a * .8, .02) * (.45 + .12 * hits[k].w);
	}
	return v;
}
"""

## A coil that winds out of the dark, and a star of teeth in its middle that bites as somebody sings.
const COIL := ["""
void fragment() {
	vec2 a = vec2(size.x / size.y, 1.); vec2 p = (UV - .5) * a;
	float r = length(p) + .001; float th = atan(p.y, p.x);
	vec2 q = turned(p, dt * (.5 + 2.2 * voice) * sin(t * .5 + r * 4.)) * (1. - dt * (1.1 + 1.8 * voice + 1.4 * pulse * music.x));
	float v = texture(before, q / a + .5).r * exp(-dt * 1.5) - .003;
	float teeth = abs(fract(th * 1.27324 + sin(t * .7)) * 2. - 1.);
	float edge = .10 + .05 * music.x + .05 * music.y * sin(th * 7. - t * 5.) + .26 * voice * teeth * teeth;
	v = max(v, stroke(r - edge, .022) * (.75 + .25 * voice));
	float coil = abs(fract(th * .4774 + log(r) * 1.1 - beat * .25) * 2. - 1.);
	v = max(v, smoothstep(.93, 1., coil) * (.30 + .5 * music.x + .4 * voice) * smoothstep(.02, .12, r));
	COLOR = vec4(vec3(clamp(v + rings(p) * .8, 0., 1.)), 1.);
}
""", """
void fragment() {
	vec2 e = 1.5 / size;
	float v = texture(before, UV).r;
	float shine = v - texture(before, UV + e).r;   // Light from above, so the coils are round.
	COLOR = vec4(ink(v * .9 + shine * .9 + .03), 1.);
}
"""]

## Liquid metal: two streams that fold into one another, lit like a relief.
const MELT := ["""
void fragment() {
	vec2 a = vec2(size.x / size.y, 1.); vec2 p = (UV - .5) * a;
	vec2 go = vec2(sin(p.y * 6. + t * .9) + .5 * sin(p.y * 13. - t * 1.7), cos(p.x * 5. - t * 1.1) + .5 * sin(p.x * 11. + t * 1.3));
	vec2 q = turned(p * (1. - dt * (.35 + .8 * voice)), dt * .35 * sin(t * .23)) + go * dt * (.10 + .16 * voice + .10 * music.x);
	float v = texture(before, q / a + .5).r * exp(-dt * .85) - .002;
	for (int k = 0; k < 2; k++) {
		float s = float(k) * 3.1416;
		float y = .20 * sin(p.x * 2.2 + t * .8 + s) + (.10 * music.x * sin(p.x * 9. + t * 6. + s) + .06 * music.z * sin(p.x * 31. - t * 13.)) + voice * .20 * sin(p.x * 17. + t * 15. + s) * cos(p.x * 1.4);
		v = max(v, stroke(p.y - y, .035 + .03 * voice) * (.62 + .38 * max(voice, music.x)));
	}
	vec2 orb = p - vec2(cos(t * .7), sin(t * 1.1)) * vec2(.8, .28);
	v = max(v, smoothstep(.10 + .16 * voice, .02, length(orb)) * (.5 + .5 * voice));
	COLOR = vec4(vec3(clamp(v + rings(p) * .6, 0., 1.)), 1.);
}
""", """
void fragment() {
	vec2 e = 2. / size;
	float v = texture(before, UV).r;
	vec3 n = normalize(vec3(texture(before, UV - vec2(e.x, 0.)).r - texture(before, UV + vec2(e.x, 0.)).r, texture(before, UV - vec2(0., e.y)).r - texture(before, UV + vec2(0., e.y)).r, .22));
	float lit = max(0., dot(n, normalize(vec3(-.5, -.7, .75))));
	float spark = pow(lit, 24.) * smoothstep(.02, .3, v);
	COLOR = vec4(ink(v * (.30 + .72 * lit) + .55 * spark + .04), 1.);
}
"""]

## A plain of dots that the sound pushes up, as every player had one, and a beam that hangs over it.
const PLAIN := ["""
void fragment() {
	vec2 a = vec2(size.x / size.y, 1.); vec2 p = (UV - .5) * a;
	float v = texture(before, UV + vec2((UV.x - .5) * -.10, .16) * dt * 2.).r * exp(-dt * 3.6) - .004;
	for (int k = 0; k < 20; k++) {
		float deep = 1.05 + (float(k) - drift) * .19;
		if (deep < 1.) continue;
		float x = (p.x + .10 * sin(t * .3)) * deep;
		float hill = past[k].x * exp(-x * x * 2.6) * (.55 + .45 * sin(x * 9. + float(int(past[k].w)) * 2.4)) + past[k].y * exp(-x * x * 5.) * (.7 + .3 * sin(x * 21. + past[k].w));
		float y = -.02 + (.44 - hill * .62) / deep;
		float dots = smoothstep(.34, .10, abs(fract(x * 9.) - .5));
		v = max(v, stroke(p.y - y, .017) * dots * clamp(1.25 - float(k) * .045, 0., 1.) * (.42 + 1.1 * hill));
	}
	float beam = -.33 + .05 * music.y * sin(p.x * 11. + t * 7.) + .03 * music.z * sin(p.x * 37. - t * 17.) + voice * .13 * sin(p.x * 23. + t * 19.) * cos(p.x * 1.5);
	v = max(v, stroke(p.y - beam, .02 + .012 * voice) * .95);
	COLOR = vec4(vec3(clamp(v, 0., 1.)), 1.);
}
""", """
void fragment() {
	float v = texture(before, UV).r;
	v = max(v, rings((UV - .5) * vec2(size.x / size.y, 1.)) * 1.5);   // Here they do not smear.
	COLOR = vec4(ink(v + .05 + .10 * voice * UV.y), 1.);
}
"""]

## A flower of six mirrors that opens and closes over deep water.
const BLOOM := ["""
void fragment() {
	vec2 a = vec2(size.x / size.y, 1.); vec2 p = (UV - .5) * a;
	float r = length(p) + .001; float th = atan(p.y, p.x) + .25 * sin(t * .4);
	float leaf = abs(fract(th * .95493) * 2. - 1.) * .5236;   // Six times the same slice, every other one mirrored.
	vec2 s = r * vec2(cos(leaf), sin(leaf));
	vec2 q = turned(p, -dt * (.45 + .9 * voice)) * (1. - dt * (.6 * sin(beat * .7854) + .5 + 1.5 * voice));
	q += .02 * dt * vec2(sin(p.y * 40. + t * 4.), cos(p.x * 40. + t * 3.));
	float v = texture(before, q / a + .5).r * exp(-dt * 1.7) - .003;
	float curl = .07 * sin(s.x * 26. - t * 6.) * (.4 + music.x) + .05 * music.z * sin(s.x * 61. + t * 15.) + .10 * voice * sin(s.x * 38. - t * 21.);
	v = max(v, stroke(s.y - .10 - curl, .016 + .012 * voice) * smoothstep(.62 + .3 * voice, .2, r) * (.7 + .3 * voice));
	v = max(v, stroke(r - .10 - .07 * pulse * music.x - .20 * voice, .02) * .9);
	COLOR = vec4(vec3(clamp(v + rings(p) * .8, 0., 1.)), 1.);
}
""", """
void fragment() {
	float v = texture(before, UV).r;
	vec2 p = (UV - .5) * vec2(size.x / size.y, 1.);
	float water = sin(p.x * 9. + t) + sin(p.y * 13. - t * 1.3) + sin((p.x + p.y) * 8. + t * .7) + sin(length(p) * 22. - beat * 1.5708);
	COLOR = vec4(ink(v + (.17 + .035 * water) * (1. - v)), 1.);
}
"""]

const KINDS := {coil = COIL, melt = MELT, plain = PLAIN, bloom = BLOOM}

var _next := SubViewport.new()     ## The picture that is being made, and
var _last := SubViewport.new()     ## the one it is made from.
var _make := ColorRect.new()
var _past := []                    ## The sound of the last steps, for what rolls away over the plain.
var _step := 0.0
var _far := 0

func _init(kind: String, box: Rect2, tone: Color) -> void:
	position = box.position
	size = box.size
	var copy := TextureRect.new()
	for it in [_next, _last]:
		it.size = Vector2i(size)
		it.disable_3d = true
		it.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		add_child(it)
	_make.size = size
	_next.add_child(_make)
	copy.size = size
	copy.texture = _next.get_texture()
	_last.add_child(copy)
	for pair in [[_make, 0, _last], [self, 1, _next]]:
		var look := ShaderMaterial.new()
		look.shader = Shader.new()
		look.shader.code = COMMON + KINDS[kind][pair[1]]
		look.set_shader_parameter("before", pair[2].get_texture())
		look.set_shader_parameter("size", size)
		look.set_shader_parameter("tone", Vector3(tone.r, tone.g, tone.b))
		pair[0].material = look
	for k in 20:
		_past.append(Vector4.ZERO)

func step(delta: float, stage: Node, voice: float, kick: float, hits: PackedVector4Array) -> void:
	var music := Vector4(stage.music[0], stage.music[1], stage.music[2], stage.music[3])
	_step += delta * 7
	while _step >= 1:
		_step -= 1
		_far += 1
		_past.pop_back()
		_past.push_front(Vector4.ZERO)
	_past[0] = Vector4(0.10 + 0.35 * music.x + 0.25 * music.y, voice, 0, _far % 97)
	for look in [_make.material, material]:
		for pair in [["t", stage.clock], ["dt", minf(delta, 0.05)], ["beat", stage.beat], ["pulse", stage.pulse], ["voice", voice], ["kick", kick],
				["music", music], ["hits", hits], ["past", PackedVector4Array(_past)], ["drift", 1 - _step]]:
			look.set_shader_parameter(pair[0], pair[1])
