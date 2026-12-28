extends "res://core/cinema.gd"
## Four friends on one couch, one television, and a real match on it. A voice gets the screen: the camera
## pushes in on a player who has something going on, cuts to another one on a bar line, as on television,
## and backs out to all four in a rest.

const HOLD := 1.4        ## Seconds of silence before the camera backs out.
const SHOT := 2          ## Bars that the camera stays with a player, at least, and
const TIRED := 4         ## bars after which it would rather see another one.

var grade := Vector3(1.0, 1.0, 1.0)  ## Contrast, color and brightness of the film.
var zoom := 2.02         ## So that one player's window fills the screen, without the bars between them.
var seat := 0            ## Whose player fills the screen.
var _heard := [-9.0, -9.0, -9.0, -9.0]
var near := [0.0, 0.0, 0.0, 0.0]     ## How far in the camera is on each player.
var kick := [0.0, 0.0, 0.0, 0.0]     ## A small push for a word that lands.
var _watch: Array = []   ## For each player: how much there is to see, twice a second, "0" to "9".
var _bar := -99
var _cut := -99

const CAMERA := """
uniform vec2 px; uniform vec2 shape; uniform int panes; uniform vec4 pane[4]; uniform vec4 state[4]; uniform vec2 corner; uniform vec2 words_at; uniform float zoom;
vec2 shot(vec2 at, out float in_, out float bright, out float shade) {
	// The film covers the whole screen, whatever its shape.
	float wide = (px.x / px.y) / (shape.x / shape.y);
	vec2 uv = (at - .5) * (wide > 1. ? vec2(1., 1. / wide) : vec2(wide, 1.)) + .5;
	in_ = 0.; bright = 1.; shade = 0.;
	float most = 0.;
	for (int k = 0; k < panes; k++) most = max(most, state[k].x);
	for (int k = 0; k < panes; k++) {
		vec2 f = (at - pane[k].xy) / pane[k].zw;
		if (f.x < 0. || f.y < 0. || f.x > 1. || f.y > 1.) continue;
		in_ = state[k].x;
		shade = state[k].z * smoothstep(words_at.x - .20, words_at.x + .24, f.y) * smoothstep(words_at.y + .30, words_at.y - .06, f.y);
		if (panes == 1) {
			// From all four to one player, who stays in their corner of the screen all the way.
			uv = corner + (uv - corner) / (mix(1., zoom, in_) * (1. + .035 * state[k].y));
		} else {
			vec2 mid = (floor(uv * 2.) + .5) * .5;
			uv = mid + (uv - mid) / (1. + .10 * in_ + .03 * state[k].y);
			bright = 1. - .24 * (most - in_);
		}
		bright *= 1. + .10 * state[k].y;
		break;
	}
	return uv;
}
vec2 camera(vec2 at) { float a; float b; float c; return shot(at, a, b, c); }
"""

func _init() -> void:
	caps = true

func _ready() -> void:
	var path := "res://themes/%s/watch.json" % named()
	var notes = JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else null
	_watch = notes.windows if notes is Dictionary else []
	project(CAMERA, """
uniform vec3 grade; uniform float veil;
void fragment() {
	float in_; float bright; float shade;
	vec2 uv = shot(UV, in_, bright, shade);
	float y = grey(uv);
	// A window of the split screen has a quarter of the points, so its outlines get some help.
	vec2 e = .75 / shape;
	float round_ = .25 * (grey(uv + e) + grey(uv - e) + grey(uv + vec2(e.x, -e.y)) + grey(uv - vec2(e.x, -e.y)));
	vec3 c = film(uv, y + (y - round_) * (panes == 1 ? .85 * in_ : .15));
	float l = dot(c, vec3(.2126, .7152, .0722));
	c = mix(vec3(l), c, grade.y);
	c = (c - .5) * grade.x + .5;
	c = max(c, 0.) * grade.z * bright;
	c *= (1. - .30 * shade) * (1. - .45 * veil);
	COLOR = vec4(c, 1.);
}""")

func landed(lane: Lane, mark: Dictionary) -> void:
	kick[lane.index] = minf(1.0, kick[lane.index] + 0.55 + 0.15 * int(mark.get("grade", 0)))

## What there is to see of a player from now on. Nothing, if they are out, or behind a menu.
func worth(who: int, now: float, long := 8) -> float:
	if who >= _watch.size():
		return 5.0
	var row: String = _watch[who]
	var from := clampi(int(now * 2), 0, row.length() - 1)
	var sum := 0.0
	var to := mini(from + long, row.length())
	for k in range(from, to):
		var n := row.unicode_at(k) - 48
		if n == 0 and k < from + 4:
			return 0.0
		sum += n
	return sum / (to - from)

## The next shot. The singer's own corner comes first, if it is as good.
func direct(i: int, going: bool) -> void:
	var bar := floori(stage.bar)
	var line := bar != _bar
	_bar = bar
	if not going and near[i] > 0:
		return
	var now := film.here()
	var fresh: bool = near[i] <= 0
	var age := bar - _cut
	var here := worth(seat, now)
	if not fresh and not (line and age >= SHOT) and not (here == 0 and line):
		return
	var best := seat
	var most := -INF
	for who in 4:
		var much := worth(who, now) + (1.0 if who == i else 0.0) - (2.5 if who == seat and age >= TIRED else 0.0)
		if much > most:
			best = who
			most = much
	if fresh or here == 0 or age >= TIRED or most > here + 1.2:
		if best != seat or fresh:
			_cut = bar
		seat = best

func tick(delta: float) -> void:
	roll(delta)
	var boxes := []
	var states := []
	for i in rects:
		var lane = stage.lanes[i]
		if lane.voice.get("voice", 0.0) > 0.25 or lane.voice.get("singing", false):
			_heard[i] = stage.clock
		var go: float = 1.0 if stage.clock - _heard[i] < HOLD else 0.0
		if rects.size() == 1:
			direct(i, go > 0)
		near[i] = move_toward(near[i], go, delta * (1.9 if go > near[i] else 0.9))
		kick[i] *= exp(-delta * 5.0)
		dark[i] = move_toward(dark[i], reading(i) if lane.shown else 0.0, delta * 3)
		var r: Rect2 = rects[i]
		boxes.append(Vector4(r.position.x / stage.size.x, r.position.y / stage.size.y, r.size.x / stage.size.x, r.size.y / stage.size.y))
		states.append(Vector4(smoothstep(0.0, 1.0, near[i]), kick[i], maxf(dark[i], 0.0), 0))
	while boxes.size() < 4:
		boxes.append(Vector4(0, 0, 1, 1))
		states.append(Vector4.ZERO)
	back.set_shader_parameter("grade", grade)
	shoot([["panes", rects.size()], ["pane", boxes], ["state", states], ["corner", Vector2(seat % 2, seat / 2)], ["zoom", zoom]])
