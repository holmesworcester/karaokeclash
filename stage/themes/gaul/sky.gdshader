shader_type canvas_item;
// Flat color, as a printer of albums would lay it down. The sky is the mic's own, in a screen of dots, and the land is
// grass, wheat and sand.
uniform vec2 px; uniform float t; uniform vec4 rect[4]; uniform vec4 tint[4]; uniform vec4 mood[4]; uniform vec4 center[4]; uniform int count;
float h1(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float cloud(vec2 p, float s) {
	p /= s;
	float d = length(p * vec2(1., 1.1)) - 34.;
	d = min(d, length(p - vec2(-38., 10.)) - 24.);
	d = min(d, length(p - vec2(40., 8.)) - 27.);
	d = min(d, length(p - vec2(74., 18.)) - 16.);
	return max(d, p.y - 24.) * s;
}
float hill(float x, float s) { return sin(x * .0052 + s) * 26. + sin(x * .0127 + s * 2.3) * 11.; }
void fragment() {
	vec2 at = UV * px;
	vec3 paint = vec3(1.);
	for (int k = 0; k < count; k++) {
		vec4 r = rect[k];
		vec2 q = at - r.xy;
		if (q.x < 0. || q.y < 0. || q.x > r.z || q.y > r.w) continue;
		float page = min(r.w / 540., r.z / 900.), u = page * center[k].z;
		float soft = .8 / u;
		vec2 p = vec2((q.x - r.z * .5) * tint[k].a, q.y - mood[k].w) / u;
		vec3 own = tint[k].rgb;
		float heat = mood[k].x, dark = mood[k].y, burst = mood[k].z;
		vec3 deep = mix(own, vec3(.16, .04, .16), .30);
		vec3 pale = mix(own, vec3(1.), .34);
		vec3 ink = vec3(.24, .15, .09);
		vec3 night = mix(own, vec3(.03, .02, .16), .66);
		vec3 sky = mix(mix(own, deep, .28 * (1. - heat)), night, dark);
		// The printer's dots grow toward the top. They belong to the paper and do not move with the picture.
		vec2 g2 = mat2(vec2(.7071, .7071), vec2(-.7071, .7071)) * q / (page * 13.);
		float dots = length(fract(g2) - .5) - .46 * smoothstep(.75, -.1, q.y / r.w);
		sky = mix(sky, mix(deep, night, dark), smoothstep(.05, -.05, dots) * .42);
		// Rays stand still, and only their strength moves.
		vec2 m = p - center[k].xy;
		float ray = smoothstep(-.12, .12, sin(atan(m.y, m.x) * 13.)) * smoothstep(40., 260., length(m));
		sky = mix(sky, pale, ray * min(.85, burst));
		float low = p.y + 150. + 12. * sin(p.x * .011 + 1.) + 6. * sin(p.x * .031);
		sky = mix(sky, mix(pale, mix(night, own, .3), dark), smoothstep(-soft, soft, low) * .7);
		for (int n = 0; n < 4; n++) {
			float f = float(n);
			float x = mod(p.x + f * 510. + t * (5. + 2. * f) + 1100., 2040.) - 1020.;
			float d = cloud(vec2(x, p.y + 390. - 74. * f + 20. * sin(f * 9.)), 1.2 - .12 * f);
			sky = mix(sky, mix(pale, mix(night, own, .22), dark), smoothstep(soft, -soft, d) * (1. - .8 * burst));
		}
		if (dark > .01) {
			vec2 g = p / 46.; vec2 cell = floor(g); vec2 f = fract(g) - .5;
			vec2 o = (vec2(h1(cell), h1(cell + 7.7)) - .5) * .7;
			float big = .05 + .09 * h1(cell + 3.3);
			vec2 e = abs(f - o);
			float twinkle = big * (.8 + .2 * sin(t * 1.4 + h1(cell) * 40.));
			sky = mix(sky, vec3(1., .96, .8), dark * step(.45, h1(cell + 1.9)) * smoothstep(.02, -.02, sqrt(e.x) + sqrt(e.y) - sqrt(twinkle) * 1.15));
			vec2 moon = p - vec2(330., -396.);
			sky = mix(sky, vec3(1., .95, .76), dark * smoothstep(soft, -soft, max(length(moon) - 44., 40. - length(moon - vec2(-20., -9.)))));
		}
		float raise = 64. * dark;
		float a = p.y + raise + 96. + hill(p.x, 1.4) * 1.25;
		sky = mix(sky, mix(mix(vec3(.55, .70, .33), own, .1), mix(night, vec3(.25, .4, .3), .35), dark), smoothstep(-soft, soft, a));
		sky = mix(sky, ink, smoothstep(soft, -soft, abs(a) - 1.3 - .8 * sin(p.x * .013)));
		float b = p.y + raise + 46. + hill(p.x + 300., 4.2) * .8;
		float furrow = smoothstep(-.1, .1, sin((p.x * .55 - p.y) * .12 + hill(p.x, 2.)));
		sky = mix(sky, mix(mix(vec3(.65, .78, .35), vec3(.73, .83, .42), furrow), mix(night, vec3(.3, .48, .32), .4 + .06 * furrow), dark), smoothstep(-soft, soft, b));
		sky = mix(sky, ink, smoothstep(soft, -soft, abs(b) - 1.7 - .9 * sin(p.x * .017 + 2.)));
		float c = p.y + raise + 12. + 3.5 * sin(p.x * .02) + 2. * sin(p.x * .051);
		vec3 soil = mix(mix(vec3(.94, .84, .62), own, .06), mix(night, vec3(.5, .42, .4), .4), dark);
		sky = mix(sky, soil, smoothstep(-soft, soft, c));
		sky = mix(sky, ink, smoothstep(soft, -soft, abs(c) - 2.2 - 1.1 * sin(p.x * .023)));
		paint = sky;
	}
	COLOR = vec4(paint, 1.);
}
