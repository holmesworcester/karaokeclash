shader_type spatial;
render_mode unshaded, cull_back;
// Crisp 16x16 nearest-neighbor Minecraft block shader with authentic directional face shading.
// Vertex color encodes (tint_r, tint_g, tint_b, face_shade_and_emissive).

uniform sampler2D atlas : filter_nearest, repeat_disable;
uniform float glow_boost : hint_range(0.0, 2.0) = 0.0;
uniform float dusk : hint_range(0.0, 1.0) = 0.15;

void fragment() {
	vec4 tex = texture(atlas, UV);
	vec3 tint = COLOR.rgb;
	// Classic Minecraft directional face shading baked from normal.
	vec3 n = abs(NORMAL);
	float face = 0.84;
	if (NORMAL.y > 0.5) face = 1.00;
	else if (NORMAL.y < -0.5) face = 0.52;
	else if (n.x > 0.5) face = 0.70;
	else face = 0.84;
	// Slight warm twilight shading on unlit blocks, lifted by vertex alpha emissive flag.
	float emissive = COLOR.a;
	vec3 ambient = mix(vec3(1.0), vec3(0.76, 0.80, 0.94), dusk * (1.0 - emissive));
	vec3 c = tex.rgb * tint * mix(face, 1.15 + glow_boost, emissive) * ambient;
	ALBEDO = c;
}
