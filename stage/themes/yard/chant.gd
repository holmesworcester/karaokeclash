extends Object
## The crowd's words in this theme, see core/crowd.gd: the ice cream truck drives through with the word
## on its side: white van, big cone on the roof, serving window and awning, its tune coming out in front.
## The snout leads, to the left, and the body is as long as the words are. It drives along the lawn, under
## the lyrics, and a long shout takes two.

const FACE := "AlfaSlabOne"
const MOVE := "drive"
const SIZE := 0.5
const ROOM := 1.9
const TRACK := 0.03
const PAINT := """
float slab(vec2 q, vec2 lo, vec2 hi, float r) {
	vec2 d = abs(q - (lo + hi) * .5) - (hi - lo) * .5 + r;
	return (length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r) * em;
}
vec4 lay(vec4 c, vec3 color, float d) {   // Onto what is under it, with a dark edge.
	c = over(vec4(.14, .03, .08, smoothstep(1., -1., d - .03 * em)), c);
	return over(vec4(color, smoothstep(1., -1., d)), c);
}
vec4 wheel(vec4 c, vec2 q, vec2 at_) {
	vec2 o = q - at_;
	float r = length(o);
	c = lay(c, vec3(.13, .10, .13), (r - .25) * em);
	c = lay(c, vec3(.93, .94, .97), (r - .13) * em);
	float spoke = step(.5, fract(atan(o.y, o.x) / 6.2832 * 5. + t * 2.5));
	return over(vec4(.45, .46, .55, spoke * step(r, .11) * step(.04, r)), c);
}
float oval(vec2 q, vec2 at_, vec2 r) { return (length((q - at_) / r) - 1.) * min(r.x, r.y) * em; }
vec4 cone(vec4 c, vec2 q, vec2 foot_) {   // The one on the roof.
	vec2 o = (q - foot_) / .7;
	float waffle = max(abs(o.x) - .30 * clamp(-o.y / .55, 0., 1.), max(o.y, -o.y - .55)) * em;
	c = lay(c, vec3(.93, .67, .32), waffle);
	float hatch = max(step(.82, fract((o.x + o.y) * 9.)), step(.82, fract((o.x - o.y) * 9.)));
	c = over(vec4(.66, .42, .16, hatch * step(waffle, -2.)), c);
	vec3 cream_ = vec3(1., .76, .86);
	c = lay(c, cream_, oval(o, vec2(0., -.63), vec2(.37, .15)));
	c = lay(c, vec3(1., .96, .90), oval(o, vec2(.02, -.82), vec2(.29, .14)));
	c = lay(c, cream_, oval(o, vec2(-.01, -.99), vec2(.21, .12)));
	c = lay(c, vec3(1., .96, .90), oval(o, vec2(.05, -1.12), vec2(.11, .10)));
	return lay(c, vec3(.92, .10, .22), (length(o - vec2(.08, -1.22)) - .075) * em);
}
vec4 chant(vec2 p, vec2 q, float d, float hot) {
	float w = reach.x + .16;
	float top = -reach.y - .14;
	float foot = reach.y + .24;
	float back = w + .80;          // The serving end, behind the words,
	float nose = -w - 1.02;        // and the snout of the van in front of them.
	float roof = max(top + .08, foot - 1.22);
	vec3 white = vec3(.99, .98, .95);
	vec3 pink = vec3(.96, .34, .60);
	vec3 sky = vec3(.30, .74, .88);
	vec4 c = vec4(0.);
	// The cone stands on the roof at the back, and the tune comes out of a horn at the front.
	c = cone(c, q, vec2(w + .34, top + .04));
	vec2 horn = vec2(-w + .06, top - .02);
	c = lay(c, vec3(.75, .77, .84), slab(q, horn + vec2(-.05, -.16), horn + vec2(.05, .02), .02));
	c = lay(c, vec3(.86, .88, .93), oval(q, horn + vec2(-.06, -.20), vec2(.17, .12)));
	for (int k = 0; k < 3; k++) {
		float f = fract(t * .9 + float(k) / 3.);
		vec2 n = horn + vec2(-.25 - f * .85, -.28 - f * .42 + .08 * sin(f * 12.));
		float note = min(oval(q, n, vec2(.085, .062)), slab(q, n + vec2(.05, -.26), n + vec2(.085, 0.), .012));
		note = min(note, slab(q, n + vec2(.05, -.27), n + vec2(.17, -.20), .02));
		vec4 lit = lay(c, white, note);
		c = mix(c, lit, 1. - f * f);
	}
	// The body: one tall white box from the windscreen to the back.
	float body = slab(q, vec2(-w - .10, top), vec2(back, foot), .16);
	float snout = min(slab(q, vec2(nose + .26, roof), vec2(-w + .05, foot), .30), slab(q, vec2(nose, roof + .56), vec2(-w + .05, foot), .20));
	float van = min(body, snout);
	c = lay(c, white, van);
	// Two stripes along the whole of it.
	float inside = smoothstep(1., -1., van + 2.);
	c = over(vec4(pink, inside * step(foot - .24, q.y) * step(q.y, foot - .11)), c);
	c = over(vec4(sky, inside * step(foot - .11, q.y)), c);
	// The windscreen, a driver in a paper hat, a headlight and the bumpers.
	c = lay(c, vec3(.62, .86, 1.), slab(q, vec2(nose + .40, roof + .13), vec2(-w - .22, roof + .58), .10));
	c = lay(c, vec3(.62, .42, .30), (length(q - vec2(-w - .48, roof + .44)) - .12) * em);
	c = lay(c, white, slab(q, vec2(-w - .60, roof + .24), vec2(-w - .36, roof + .35), .03));
	c = lay(c, vec3(1., .86, .30), oval(q, vec2(nose + .08, foot - .38), vec2(.07, .09)));
	c = lay(c, vec3(.72, .74, .82), slab(q, vec2(nose - .09, foot - .14), vec2(nose + .22, foot + .02), .06));
	c = lay(c, vec3(.72, .74, .82), slab(q, vec2(back - .10, foot - .14), vec2(back + .09, foot + .02), .06));
	// The serving window, its striped awning, and pictures of what there is.
	float wl = w + .12;
	float wr = back - .12;
	float wt = top + .30;
	float wb = min(wt + .56, foot - .34);
	c = lay(c, vec3(.20, .12, .24), slab(q, vec2(wl, wt), vec2(wr, wb), .04));
	c = lay(c, vec3(.72, .74, .82), slab(q, vec2(wl - .05, wb), vec2(wr + .05, wb + .08), .03));
	float stripe = step(.5, fract((q.x - wl) * 4.2));
	float flap = slab(q, vec2(wl - .08, wt - .12), vec2(wr + .08, wt + .06), .03);
	float scallop = (length(vec2(mod(q.x - wl, .119) - .06, q.y - wt - .06)) - .06) * em;
	scallop = max(scallop, max(wl - .08 - q.x, q.x - wr - .08) * em);
	c = lay(c, mix(pink, white, stripe), min(flap, scallop));
	for (int k = 0; k < 2; k++) {   // Two ice lollies.
		vec2 at_ = vec2(mix(wl, wr, .28 + .44 * float(k)), wb + .24);
		if (at_.y < foot - .30) {
			c = lay(c, vec3(.86, .64, .36), slab(q, at_ + vec2(-.022, .05), at_ + vec2(.022, .19), .015));
			c = lay(c, k == 0 ? vec3(.95, .25, .30) : vec3(1., .72, .20), slab(q, at_ + vec2(-.08, -.15), at_ + vec2(.08, .09), .07));
		}
	}
	// A pink line round the roof.
	c = over(vec4(pink, inside * step(q.y, top + .08) * step(-w - .10, q.x)), c);
	c = wheel(c, q, vec2(nose + .50, foot + .06));
	c = wheel(c, q, vec2(back - .52, foot + .06));
	// The word, painted on the side.
	c = over(vec4(.36, .05, .30, cover(d + .075)), c);
	c = over(vec4(1., .80, .88, cover(d + .035)), c);
	return over(vec4(mix(vec3(.90, .12, .42), vec3(1., .46, .08), hot * (1. - high(q))), cover(d)), c);
}
"""
