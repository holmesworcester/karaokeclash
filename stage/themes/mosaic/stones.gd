extends MultiMeshInstance2D
## A handful of loose stones that lies as one picture, and can take itself apart and lie down as the next.

const ROOM := 1664         ## Of a row in stones.bin.
const PARTS := 12
const FLIGHT := 1.25       ## Seconds from one picture to the next.
const BLANK := -1

static var names: Array[String] = ["comic", "reveller", "elder", "heroine", "panther", "owl", "octopus", "dolphin", "horse", "chariot", "leaper", "wave", "one", "two", "three", "four", "laurel"]
static var counts := PackedInt32Array()
static var _book: ImageTexture
static var _print: Shader
static var _piles := {}

var look := ShaderMaterial.new()
var figure := BLANK
var next := BLANK
var go := 1.0               ## How far the stones are on their way.
var flight := FLIGHT
var _rigs := {}             ## Figure -> what its parts do now.

## What a stone looks like: a cut cube with a worn edge, lit from the upper left, in dark mortar.
const FACE := """
varying vec2 p; varying flat float bare; varying flat vec2 half_; varying flat vec3 tone; varying flat vec4 cut; varying flat vec2 sun;
vec4 stone(float mortar_) {
	vec2 q = vec2(p.x * (1. + cut.x * p.y / half_.y), p.y * (1. + cut.y * p.x / half_.x));
	float r = min(half_.x, half_.y) * .34;
	vec2 b = abs(q) - half_ + r;
	float d = length(max(b, 0.)) + min(max(b.x, b.y), 0.) - r;
	float soft = max(fwidth(p.x) + fwidth(p.y), 1e-5) * .5;
	float in_ = smoothstep(soft, -soft, d);
	float rim = smoothstep(-r * 1.15, 0., d);
	float vein = sin(q.x * cut.z + sin(q.y * cut.w) * 1.7) * .035;
	vec3 c = tone * (1. + vein + rim * dot(q / half_, sun) * .42 - rim * .10) + rim * max(0., dot(q / half_, sun)) * .07;
	float out_ = mortar_ * smoothstep(mortar_ * .16 + soft, mortar_ * .16 - soft, d - .001);
	return vec4(c * in_, max(in_, clamp(out_ / max(mortar_, 1e-5), 0., 1.) * step(1e-5, mortar_)));
}
"""

const CODE := """shader_type canvas_item;
uniform sampler2D book : filter_nearest, repeat_disable;
uniform int from_ = -1; uniform int to_ = -1; uniform int count_from; uniform int count_to; uniform int count = 1;
uniform float go = 1.; uniform float t; uniform float ring; uniform float beat_; uniform float grown = 9.; uniform float gold; uniform float glow; uniform float hop = .5; uniform vec4 lamp = vec4(0., 0., 99., 1.);
uniform vec3 pal[20]; uniform vec3 dim; uniform vec3 place = vec3(0., 0., 1.); uniform float words;
uniform vec4 rig_from[24]; uniform vec4 rig_to[24];
FACE
float h1(float n) { return fract(sin(n * 127.1) * 43758.5); }
// Move a stone with the part of the body it belongs to.
void pose(inout vec2 at, inout float turn, inout float flat_, vec4 a, vec4 b, float w) {
	vec2 q = at - a.xy;
	float bend = a.z * w + b.z * sin(b.w - abs(w) * 3.4) * w;
	q.y *= 1. - a.w;
	flat_ = mix(1. - a.w * .9, 1., smoothstep(.72, .92, abs(w)));
	float c = cos(bend), s = sin(bend);
	at = a.xy + vec2(q.x * c - q.y * s, q.x * s + q.y * c) + vec2(0., b.y * w) + vec2(b.x * abs(w), 0.);
	turn += bend;
}
void read(int k, int fig, out vec4 a, out vec4 b) {
	a = texelFetch(book, ivec2(k, fig * 2), 0);
	b = texelFetch(book, ivec2(k, fig * 2 + 1), 0);
}
void vertex() {
	int k = INSTANCE_ID % count;
	int tile = INSTANCE_ID / count;
	float seed = h1(float(k) + .37);
	vec4 a0 = vec4(0.), b0 = vec4(0.), a1 = vec4(0.), b1 = vec4(0.);
	bool was = from_ >= 0 && k < count_from;
	bool is = to_ >= 0 && k < count_to;
	float f0 = 1., f1 = 1.;
	float w0 = 0., w1 = 0.;
	if (was && go < 1.) {
		read(k, from_, a0, b0);
		int part = int(b0.z); w0 = (fract(b0.z) - .5) / .49;
		pose(a0.xy, a0.z, f0, rig_from[part * 2], rig_from[part * 2 + 1], w0);
	}
	if (is) {
		read(k, to_, a1, b1);
		int part = int(b1.z); w1 = (fract(b1.z) - .5) / .49;
		pose(a1.xy, a1.z, f1, rig_to[part * 2], rig_to[part * 2 + 1], w1);
	}
	// Each one leaves in its own time, tumbles over in the air and clicks into its new bed.
	float own_go = clamp(go * 1.7 - .7 * seed, 0., 1.);
	if (was && is && distance(a0.xy, a1.xy) < .004 && int(b0.y) == int(b1.y)) own_go = 1.;
	float ease = own_go * own_go * (3. - 2. * own_go);
	float air = own_go < 1. ? sin(3.14159 * own_go) : 0.;
	bool late = ease > .5;
	if (!was || go >= 1.) { a0 = vec4(a1.xy, a1.z, 0.); b0 = vec4(0., b1.y, 0., 0.); }
	if (!is) { a1 = vec4(a0.xy * (1. + hop), a0.z, 0.); b1 = vec4(0., b0.y, 0., 0.); }
	vec2 at = mix(a0.xy, a1.xy, ease);
	vec2 way = a1.xy - a0.xy;
	at += (vec2(way.y, -way.x) * .7 + vec2(h1(seed * 91.), h1(seed * 57.)) - vec2(.5, .72)) * hop * air;
	float turn = mix(a0.z, a1.z, ease) + air * (seed - .5) * 18. * hop;
	vec2 size = mix(vec2(a0.w, b0.x), vec2(a1.w, b1.x), smoothstep(.25, .75, own_go));
	float code = late ? b1.y : b0.y;
	float w = late ? w1 : w0;
	float flat_ = late ? f1 : f0;
	int kind = int(code + .001);
	float shade = (code - float(kind)) / .98;
	bool plate = kind == 0;
	size *= (1. + .30 * air) * (plate ? 1. - smoothstep(0., .25, air) : 1.);
	size *= smoothstep(-.02, .10, grown - (grown > 8. ? 0. : abs(w)));
	// A wave of light and lift runs out from the middle.
	float far = length(at);
	float bump = exp(-pow((far - ring) / .13, 2.)) * beat_;
	size *= 1. + .11 * bump;
	at *= 1. + .018 * bump;
	float spin = cos(own_go * 6.28318);
	float leaf = float(kind == 17 || kind == 18) * gold;
	float over = clamp(leaf * 1.6 - .6 * seed, 0., 1.);
	spin *= abs(cos(over * 3.14159));
	vec3 c = pal[kind];
	if (over > .5) c = kind == 17 ? vec3(.93, .66, .16) : vec3(1., .90, .48);
	if (!plate) {
		c *= .87 + .24 * shade;
		// No two stones lie quite level, so as the light goes round, some of them flash.
		float tilt = cos(seed * 50. + t * .9 + at.x * 2.2);
		float near = exp(-pow((dot(at, lamp.xy) - lamp.z) / lamp.w + (seed - .5) * 1.1, 2.));
		c *= 1. + .07 * tilt + .26 * bump + .24 * near + .25 * glow * (kind >= 12 && kind <= 15 ? 1. : .35);
		c += vec3(1., .95, .8) * (smoothstep(.985, 1., tilt) * .30 + .14 * bump * shade);
	}
	// Behind the words the stones show their dull side, so the picture goes on there without a sharp edge in it.
	float y = place.y + at.y * place.z;
	c = mix(c, dim * (plate ? .3 : .45 + 1.1 * dot(c, vec3(.34, .46, .20))), words * .80 * smoothstep(.665, .585, y));
	float grow = plate ? 1. : 1.22;
	half_ = size * (plate ? .5 : .455);
	cut = plate ? vec4(0.) : vec4((seed - .5) * .16, (h1(seed * 33.) - .5) * .16, 9. / max(half_.x, 1e-4) * .35, 7. / max(half_.y, 1e-4) * .3);
	p = VERTEX * size * grow;
	float co = cos(turn), si = sin(turn);
	sun = plate ? vec2(0.) : vec2(-co * .5 - si * .8, si * .5 - co * .8);
	vec2 corner = p * vec2(1., max(.12, abs(spin)));
	corner = vec2(corner.x * co - corner.y * si, corner.x * si + corner.y * co) * vec2(1., flat_);
	tone = c * (.55 + .45 * abs(spin));
	bare = float(plate);
	VERTEX = at + corner + vec2(float(tile), 0.);
}
void fragment() { COLOR = stone(bare > .5 ? 0. : .012); }"""

static func open_book() -> void:
	if _book:
		return
	var bytes := FileAccess.get_file_as_bytes("res://themes/mosaic/stones.bin")
	var n := bytes.decode_s32(0)
	for k in n:
		counts.append(bytes.decode_s32(4 + 4 * k))
	_book = ImageTexture.create_from_image(Image.create_from_data(ROOM, 2 * n, false, Image.FORMAT_RGBAF, bytes.slice(4 + 4 * n)))
	_print = Shader.new()
	_print.code = CODE.replace("FACE", FACE)

## One flat square for each stone. The shader puts it in its place.
static func pile(many: int) -> MultiMesh:
	if _piles.has(many):
		return _piles[many]
	var pile_ := MultiMesh.new()
	var card := QuadMesh.new()
	card.size = Vector2.ONE
	pile_.mesh = card
	pile_.instance_count = many
	var same := PackedFloat32Array()
	for k in many:
		same.append_array([1, 0, 0, 0, 0, 1, 0, 0])
	pile_.buffer = same
	_piles[many] = pile_
	return pile_

func _init(tones: PackedVector3Array, many := ROOM, tiles := 1) -> void:
	open_book()
	multimesh = pile(many * tiles)
	look.shader = _print
	material = look
	look.set_shader_parameter("book", _book)
	look.set_shader_parameter("pal", tones)
	look.set_shader_parameter("count", many)
	RenderingServer.canvas_item_set_custom_rect(get_canvas_item(), true, Rect2(-40, -40, 80, 80))

static func count_of(name_: String) -> int:
	open_book()
	return counts[names.find(name_)]

func _show() -> void:
	var now := figure if go < 1.0 else BLANK
	look.set_shader_parameter("from_", now)
	look.set_shader_parameter("count_from", counts[now] if now >= 0 else 0)
	look.set_shader_parameter("to_", next)
	look.set_shader_parameter("count_to", counts[next] if next >= 0 else 0)
	visible = next >= 0 or now >= 0

## Take the stones apart and set them as another figure, or as nothing with "".
func become(name_: String, seconds := FLIGHT) -> void:
	var to := names.find(name_)
	if to == next:
		return
	figure = next
	next = to
	go = 0.0 if seconds > 0 else 1.0
	flight = seconds
	_show()

func step(delta: float) -> void:
	if go < 1.0:
		go = minf(1.0, go + delta / flight)
		look.set_shader_parameter("go", go)
		if go >= 1.0:
			_show()

## `parts` answers with the rig of a figure: for each part its pivot, turn, squash, shift, wave and phase.
func pose(parts: Callable) -> void:
	if go < 1.0 and figure >= 0:
		look.set_shader_parameter("rig_from", parts.call(names[figure]))
	if next >= 0:
		look.set_shader_parameter("rig_to", parts.call(names[next]))

func put(name_: String, value: Variant) -> void:
	look.set_shader_parameter(name_, value)
