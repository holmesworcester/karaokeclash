shader_type canvas_item;
// One thick page: painted sheets glued on white board, and the holes that were bitten through all of it.
uniform sampler2D sheet : filter_linear_mipmap, repeat_enable;
uniform sampler2D strip : filter_linear_mipmap, repeat_enable;
uniform sampler2D holes : filter_linear, repeat_disable;
uniform float wide = 1.78;   // Of the page, in its height.
uniform float dot_ = .002;   // One point of the screen, in its height.
uniform float night;
uniform float seed;
uniform vec3 ink;

float dice(float n) { return fract(sin(n * 91.345 + seed) * 43758.545); }
// An edge as a knife leaves it: short straight cuts.
float knife(float x, float row, float cell) { float i = floor(x / cell); return mix(dice(i + row * 57.), dice(i + 1. + row * 57.), fract(x / cell)); }
float inside(float d) { return smoothstep(-dot_ * .7, dot_ * .7, d); }
// Every page is cut from another part of the sheet, or the sheet is turned over.
vec2 part(vec2 q, float n) { q.x = .06 * dice(n) + .94 * q.x; return dice(n + 1.) > .5 ? vec2(1. - q.x, q.y) : q; }
float hole(vec2 p) { return smoothstep(.35, .65, textureLod(holes, vec2(p.x / wide, p.y), 0.).a); }

vec3 page(vec2 p) {
	float left = .010 + .014 * knife(p.y, 1., .23);
	float right = .010 + .014 * knife(p.y, 2., .27);
	float top = .012 + .016 * knife(p.x, 3., .31);
	float side = min(min(p.x - left, wide - right - p.x), p.y - top);
	vec3 paint = texture(sheet, part(vec2(p.x / wide, p.y), 11.)).rgb;
	vec3 c = vec3(1., .990, .962) * (.985 + .015 * paint.g / max(.2, max(paint.r, paint.b)));
	if (night > .5) return mix(c, paint, inside(min(side, 1. - .012 - .016 * knife(p.x, 4., .29) - p.y)));
	float low = .640 + .030 * knife(p.x, 5., .19) - p.y;
	float under = min(min(p.x - .016 - .02 * knife(p.y, 6., .05), wide - .014 - .022 * knife(p.y, 7., .06) - p.x), min(p.y - .60, .706 + .034 * knife(p.x, 8., .13) - p.y));
	vec3 lively = texture(strip, part(vec2(p.x / wide, (p.y - .595) / .42), 13.)).rgb;
	c = mix(c, lively, inside(under));
	c = mix(c, vec3(1., .99, .96), inside(min(side, low) + .0022) * .85);
	paint *= mix(vec3(1.), lively * .9 + .12, inside(under) * .55);    // Two sheets of tissue are darker than one.
	return mix(c, paint, inside(min(side, low)));
}

void fragment() {
	vec2 p = vec2(UV.x * wide, UV.y);
	float m = hole(p);
	vec4 above = vec4(0., 0., 0., 1.);
	vec4 into = above;
	if (m < .999) {
		above.rgb = page(p);
		vec2 e = vec2(.0034, 0.);
		float rim = max(max(hole(p + e), hole(p - e)), max(hole(p + e.yx), hole(p - e.yx)));
		above.rgb = mix(above.rgb, vec3(1., .985, .95), rim * .92);
	}
	if (m > .001) {
		float open = 0.;
		for (int k = 1; k <= 5; k++) open += hole(p - vec2(.55, .85) * .0075 * float(k));
		into = vec4(ink * .35, .10 + .62 * (1. - open / 5.));
		float wall = 1. - hole(p + vec2(.0042, .0066));
		into = mix(into, vec4(mix(vec3(.93, .90, .84), ink, .10), 1.), wall);
	}
	COLOR = mix(above, into, m);
}
