shader_type canvas_item;
// What is glued to the page is bitten through with it.
uniform sampler2D holes : filter_linear, repeat_disable;
void fragment() {
	COLOR.a *= 1. - smoothstep(.25, .5, textureLod(holes, SCREEN_UV, 0.).a);
}
