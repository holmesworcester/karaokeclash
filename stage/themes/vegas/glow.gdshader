shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled;
stencil_mode read, compare_equal, 1;
// Bulbs, halos, fire, cones of light and the water of the fountain. They always face the singer.
#include "res://themes/vegas/pane.gdshaderinc"
uniform sampler2D clouds : filter_linear_mipmap, repeat_enable;
uniform float call;         // Somebody is about to sing here.
uniform float tick;         // Beats so far.
varying vec2 spot;
varying flat vec2 kind;
varying flat float strong;

// The great fountain: where jet `n` of a ring is after part `s` of its flight.
vec3 water(vec3 mid, float ring, float n, float s) {
	float a, from, reach, high;
	if (ring < .5) {              // The heart follows the voice.
		a = 6.2832 * n / 9. + t * .2;
		from = .5;
		reach = .5 + .6 * sing;
		high = (n < 1. ? 1.25 : .9) * (1.3 + 6.2 * sing + .7 * beat);
	} else if (ring < 1.5) {      // Every other one jumps on a beat, and they sway together.
		a = 6.2832 * n / 16.;
		from = 2.2;
		reach = .5 * sin(t * .8);
		high = 1.2 + (mod(n + floor(tick), 2.) < 1. ? 3.2 * beat : .8 * (1. - beat)) * (.4 + power);
	} else {                      // A crown of arcs, and a wave that runs around it.
		a = 6.2832 * n / 28.;
		from = 5.1;
		reach = -2.4;
		high = 1.3 + 1.2 * power * (.5 + .5 * sin(a * 3. - t * 2.2));
	}
	high = min(high * (1. + .8 * after + .5 * wonder), 10.);
	float out_ = from + reach * s;
	return mid + vec3(sin(a) * out_, .4 + 4. * high * s * (1. - s), cos(a) * out_);
}

void vertex() {
	spot = UV;
	kind = UV2;
	int is = int(kind.x + .5);
	float size = COLOR.a * 4.;
	float hall = MODEL_MATRIX[3].z;
	vec3 at = is == 6 ? lowered(VERTEX) : is == 0 && kind.y == 3. ? float_up(VERTEX, hall) : VERTEX;
	if (is == 5) at = water(VERTEX, floor(kind.y / 64.), mod(kind.y, 64.) - .5, UV.y);
	vec3 v = seen(at + vec3(0., 0., hall));
	float far = length(v);
	float extra = joy(far);
	strong = 1.;
	if (is == 0) {
		strong = (.10 + .26 * power) * (1. + 1.2 * extra) * smoothstep(.8, 3., far);
		if (kind.y == 7.) {        // The mist over the fountain.
			strong *= (.4 + 1.6 * sing + .5 * beat) * smoothstep(3., 9., far);
			size *= 1.4;
		}
	} else if (is == 1) {          // Chasing bulbs.
		float on = smoothstep(.2, .9, sin(kind.y * 2.0944 - t * 5.) * .5 + .5);
		strong = (mix(.35, 1., on) * (.40 + .55 * power) + extra) * smoothstep(1.4, 4.5, far);
		size *= 1. + .5 * extra;
	} else if (is == 2) {          // The runway: the count comes in from the horizon.
		float lead = hump((far - run) / (1. + .22 * run));
		float idle = .20 + (.25 * power + .9 * call) * smoothstep(.4, 1., sin(VERTEX.z * .5 - t * (3. + 3. * call)) * .5 + .5);
		strong = mix(idle, smoothstep(run - .5, run + .5, far) * .75 + lead * 1.5, running) + extra;
		size *= 1. + running * lead * .8 + .3 * extra;
	} else if (is == 3) {          // A volcano goes off.
		v.y += (UV.y * .5 + .5) * 4.5 * clamp(extra, 0., 1.6);
		v.x += UV.x * size * (.35 + 2.2 * (UV.y * .5 + .5));
		strong = clamp(extra * 2., 0., 1.4);
	} else if (is == 4) {          // A cone under a lamp.
		v.y += (UV.y * .5 + .5) * 1.5;
		v.x += UV.x * mix(1.15, .55, UV.y * .5 + .5);
		strong = (.07 + .13 * power + .12 * extra) * smoothstep(1.5, 5., far);
	} else if (is == 5) {          // A ribbon of water, turned to the singer all along its way.
		vec3 next = seen(water(VERTEX, floor(kind.y / 64.), mod(kind.y, 64.) - .5, UV.y + .02) + vec3(0., 0., hall));
		vec2 along = normalize(next.xy / max(.1, -next.z) - v.xy / max(.1, -v.z) + vec2(0., 1e-5));
		v.xy += vec2(-along.y, along.x) * UV.x * (.05 + .28 * UV.y) * (kind.y < 64. ? 1.5 : .8);
		strong = (.40 + .35 * power + .3 * beat) * smoothstep(1.2, 5., far);
	} else {                       // Candles, and 99 is the light of them all.
		strong = wonder * (kind.y == 99. ? .22 : .9 + .2 * sin(t * 5. + kind.y * 2.4)) * smoothstep(1., 5., far);
	}
	size *= step(.005, strong);   // What is dark takes no room.
	if (is < 3 || is == 6) v.xy += UV * size * (is == 0 ? 1. : 1.8);
	v *= .985;
	strong *= 1. - mist(far) * .75;
	POSITION = cast(v, PROJECTION_MATRIX);
}

void fragment() {
	vec2 f = (SCREEN_UV - pane.xy) / pane.zw;
	int is = int(kind.x + .5);
	float d = length(spot);
	vec3 c = mix(COLOR.rgb, tone, .35);
	float a;
	if (is == 0 || kind.y == 99.) a = pow(max(0., 1. - d), 2.2);
	else if (is < 3 || is == 6) {
		float core = smoothstep(.42, .30, d);
		a = core + pow(max(0., 1. - d), 2.) * .55;
		c = mix(c, vec3(1., .95, .85), core * .7);
	} else if (is == 3) {
		float u = spot.y * .5 + .5;
		float grain = texture(clouds, vec2(spot.x * .3 + kind.y * .13, u * .7 + t * .9)).g;
		a = pow(max(0., 1. - abs(spot.x)), 1.4) * smoothstep(1., .55, u + grain * .35) * (.45 + .7 * grain);
	} else if (is == 5) {      // Lit from below: brightest where it leaves the pool. It breaks into drops.
		float grain = texture(clouds, vec2(spot.x * .12 + kind.y * .37, spot.y * .9 - t * .8)).b;
		a = pow(max(0., 1. - abs(spot.x)), 1.3) * mix(1., smoothstep(.35, .75, grain) * 1.3, smoothstep(0., .4, spot.y));
		a *= .35 + .9 * exp(-spot.y * 5.) + .25 * hump((spot.y - .5) * 4.);
		c = mix(tone, vec3(1.), .55);
	} else a = pow(max(0., 1. - abs(spot.x)), 1.3) * (.35 + .65 * (spot.y * .5 + .5));
	ALBEDO = pow(c, vec3(2.2)) * a * strong * (1. - .91 * (is > 4 ? hushed(f) : smoothstep(0., .55, quiet(f))));
}
