shader_type canvas_item;
// Whatever walks or flies on a page. Behind the words it turns into a quiet shade of the page, and
// around them it keeps all of its colors.
uniform vec3 own;
uniform float wide = 1.78;
uniform vec4 rows[5];   // The middle and half the size of each row of words, in window heights.
uniform float on[5];
void fragment() {
	vec2 p = vec2(SCREEN_UV.x * wide, SCREEN_UV.y);
	float loud = 1.;
	for (int k = 0; k < 5; k++) loud *= 1. - on[k] * (1. - smoothstep(0., .075, length(max(abs(p - rows[k].xy) - rows[k].zw, 0.))));
	vec3 quiet = own * (.70 + .42 * dot(COLOR.rgb, vec3(.30, .55, .15)));
	COLOR.rgb = mix(quiet, COLOR.rgb, .14 + .86 * loud);
}
