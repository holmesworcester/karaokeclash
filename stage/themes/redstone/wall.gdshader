shader_type spatial;
render_mode unshaded, cull_back;
// Giant Minecraft Redstone Lamp display matrix wall behind stained glass, where the karaoke
// lyrics, beat-count lamps, long-note bars, sweep runner, and countdown are LITERALLY spelled
// out by individual 16x16 Minecraft Redstone Lamp blocks turning ON and OFF on the 3D wall!

uniform sampler2D atlas : filter_nearest, repeat_disable;
uniform sampler2D lamp_mask : filter_nearest, repeat_disable; // Semantic Redstone Lamp state (R=white, G=sung, B=gold/dust, A=moat).
uniform vec3 tone;           // This singer's mic color.
uniform vec2 grid;           // Redstone Lamp blocks wide and tall in the display matrix.
uniform float t;             // Seconds.
uniform float beat;          // Musical beats.
uniform float pulse;         // 1 on beat, decaying.
uniform float heat;          // 0 resting to 1 singing.
uniform float voice;         // Live mic amplitude 0..1.
uniform float pitch;         // Normalized vocal pitch 0..1.
uniform float cheer;         // Hit excitement 0..1.
uniform float count_lit;     // 0..4 lamps lit during countdown.
uniform float words_up;      // 1 while lyrics are displayed here.
uniform vec4 wave_a;         // [x, y, age, strength] of recent landed word #1 (in bay UV 0..1).
uniform vec4 wave_b;         // [x, y, age, strength] of recent landed word #2.
uniform vec4 wave_c;         // [x, y, age, strength] of recent landed word #3.
uniform vec4 bands;          // 4 music frequency bands.

const float STEP = 0.125;    // 1 / 8 tiles in the 8x8 atlas.

vec3 sample_tile(int idx, vec2 uv) {
	vec2 org = vec2(float(idx % 8), float(idx / 8)) * STEP;
	vec2 p = org + clamp(uv, vec2(0.01), vec2(0.99)) * STEP;
	return texture(atlas, p).rgb;
}

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.5);
	return fract(p.x * p.y);
}

// Minecraft Redstone Lamp hit wave: instant turn-on, ~0.22s off-decay tail, voxel diamond feel.
float shock(vec2 cell_uv, vec4 w) {
	if (w.w <= 0.01 || w.z < 0.0 || w.z > 1.8) return 0.0;
	vec2 d = abs((cell_uv - w.xy) * vec2(grid.x / max(grid.y, 1.0), 1.0));
	float dist = mix(length(d), d.x + d.y, 0.35);
	float radius = w.z * 1.15;
	float behind = radius - dist;
	float ring = step(0.0, behind) * exp(-behind * 6.0);
	float core = exp(-dist * dist * 18.0) * exp(-w.z * 4.2);
	return clamp((ring * 0.95 + core * 1.0) * w.w * exp(-w.z * 1.2), 0.0, 1.0);
}

void fragment() {
	vec2 uv = UV;
	// Bottom 12% of the wall: chunky full-size exposed Minecraft Redstone circuit bus!
	float bus_frac = 0.12;
	if (uv.y >= 1.0 - bus_frac) {
		float by = (uv.y - (1.0 - bus_frac)) / bus_frac; // 0 top of bus -> 1 bottom of bus
		vec2 bus_grid = vec2(max(12.0, floor(grid.x / 4.0)), 2.0);
		vec2 bcell = floor(vec2(uv.x, by) * bus_grid);
		vec2 bsub = fract(vec2(uv.x, by) * bus_grid);
		float travel = fract((bcell.x + 0.5) / bus_grid.x * 2.0 - beat * 0.5);
		float power = clamp((1.0 - travel) * 0.72 + pulse * 0.45 + voice * 0.8 + cheer * 0.6, 0.0, 1.0);
		bool lit = power > 0.46;
		vec3 base_tex;
		if (bcell.y >= 1.0) {
			// Bottom row: color-coded Minecraft wool backing + Copper Bulbs & grumpy Observers!
			int m = int(mod(bcell.x, 5.0));
			if (m == 0) {
				base_tex = sample_tile(lit ? 24 : 23, bsub); // Copper Bulb
			} else if (m == 2) {
				base_tex = sample_tile(16, bsub); // Observer front
			} else {
				base_tex = sample_tile(13, bsub) * mix(tone * 0.72, tone * 1.04, lit ? 0.60 : 0.25);
			}
		} else {
			// Upper bus row: Redstone Repeaters, Comparators, and glowing Redstone Dust!
			int m = int(mod(bcell.x, 4.0));
			if (m == 0) {
				base_tex = sample_tile(lit ? 33 : 32, bsub); // Repeater
			} else if (m == 2) {
				base_tex = sample_tile((voice > 0.14 || pulse > 0.5) ? 35 : 34, bsub); // Comparator
			} else {
				base_tex = sample_tile(lit ? 31 : 30, bsub); // Redstone Dust
			}
			base_tex = mix(base_tex, base_tex * (0.68 + 0.52 * tone), 0.34);
		}
		ALBEDO = base_tex;
	} else {
		// Upper 88% of the wall: high-density Minecraft Redstone Lamp Matrix (`grid.x x grid.y`)!
		// Every single pixel of every karaoke word is ONE physical 16x16 Minecraft Redstone Lamp block!
		vec2 disp_uv = vec2(uv.x, uv.y / (1.0 - bus_frac));
		vec2 cell_f = disp_uv * grid;
		vec2 cell = floor(cell_f);
		vec2 sub = fract(cell_f);
		vec2 cell_uv = (cell + 0.5) / grid;
		float from_bottom = 1.0 - cell_uv.y;

		// Sample the exact semantic lamp state at the center of THIS Redstone Lamp block (100% whole-block!).
		vec4 mask = textureLod(lamp_mask, cell_uv, 0.0);
		float is_white = step(0.32, mask.r);
		float is_sung  = step(0.32, mask.g);
		float is_gold  = step(0.32, mask.b);
		float is_letter = max(is_white, max(is_sung, is_gold));
		float is_moat  = step(0.35, mask.a) * (1.0 - is_letter);

		// Also sample the 16x16 Minecraft Redstone Lamp OFF / ON + Stained Glass textures for this block!
		vec3 tex_off = sample_tile(10, sub);   // Redstone Lamp OFF (16x16 dark wooden cross-lattice)
		vec3 tex_on  = sample_tile(11, sub);   // Redstone Lamp ON  (16x16 warm glowing cross-lattice)
		vec3 glass   = sample_tile(12, sub);   // Stained Glass     (16x16 border + glint)

		float lum_off = dot(tex_off, vec3(0.35, 0.45, 0.20));
		float lum_on  = dot(tex_on,  vec3(0.35, 0.45, 0.20));
		float wood_off = smoothstep(0.25, 0.13, lum_off);
		float wood_on  = smoothstep(0.68, 0.44, lum_on);

		// Subtle 1-pixel mortar border around every individual Redstone Lamp block!
		float edge_px = max(step(sub.x, 0.07) + step(0.93, sub.x), step(sub.y, 0.07) + step(0.93, sub.y));

		vec3 c;
		if (is_white > 0.5) {
			// UNSUNG LYRIC LAMP: Full-power bright glowing white Sea-Lantern / Redstone Lamp block!
			// Center stays crisp bright white (>0.92 in all RGB) with unmistakable dark-timber
			// Redstone Lamp cross-lattice border so every pixel reads as a physical Minecraft lamp block!
			vec3 core = mix(vec3(0.95, 0.96, 0.98), vec3(1.0, 0.99, 0.95), lum_on);
			vec3 rim_c = vec3(0.68, 0.62, 0.52);
			c = mix(core, rim_c, wood_on * 0.34 + edge_px * 0.45);
		} else if (is_sung > 0.5) {
			// SUNG LYRIC LAMP: Blazing warm golden-amber Minecraft lit Redstone Lamp tinted with mic color!
			vec3 amber = vec3(1.0, 0.86, 0.32);
			vec3 base_lit = is_gold > 0.5
				? mix(amber, vec3(1.0, 0.97, 0.62), 0.55)
				: mix(tone * 1.15, amber, 0.52);
			vec3 lamp_c = base_lit * (0.82 + 0.28 * lum_on);
			c = mix(lamp_c, vec3(0.46, 0.26, 0.08), wood_on * 0.48 + edge_px * 0.52);
		} else if (is_gold > 0.5) {
			// REDSTONE DUST RUNNER LAMP: Blazing crimson Redstone Block / Redstone Dust lamp!
			vec3 dust_c = mix(vec3(1.0, 0.16, 0.06), vec3(1.0, 0.78, 0.40), lum_on * 0.75);
			c = mix(dust_c, vec3(0.36, 0.04, 0.02), wood_on * 0.42 + edge_px * 0.55);
		} else if (is_moat > 0.5) {
			// SWITCHED-OFF MOAT LAMP: Deep unlit brown Minecraft Redstone Lamp framing every glowing letter!
			vec3 dark_lamp = mix(tex_off * 0.36, tone * 0.12, 0.28);
			c = mix(dark_lamp, vec3(0.04, 0.02, 0.01), edge_px * 0.70);
		} else {
			// BACKGROUND WALL LAMPS: Stained-glass Redstone Lamps driven by live voice EQ, beat chase, & hit shockwaves!
			float scan_diag = sin((cell.x * 0.22 - cell.y * 0.18) - t * 2.5);
			float idle_wave = smoothstep(0.76, 0.98, scan_diag) * 0.26;
			float side_clock = (cell.x < 2.0 || cell.x >= grid.x - 2.0) ? smoothstep(0.45, 0.92, sin(cell.y * 0.45 - beat * 3.14159)) * 0.48 : 0.0;

			// Chunky 2-lamp-wide EQ columns rising from the bottom bus!
			float eq_col = floor(cell.x * 0.5);
			float col_seed = hash21(vec2(eq_col, 3.0));
			float x_norm = cell_uv.x;
			float band_mix = x_norm < 0.25 ? bands.x : (x_norm < 0.5 ? bands.y : (x_norm < 0.75 ? bands.z : bands.w));
			float pitch_peak = exp(-pow((x_norm - mix(0.18, 0.82, pitch)) * 4.2, 2.0)) * voice;
			float eq_h = (0.07 + 0.16 * band_mix + 0.44 * voice * (0.45 + 0.55 * col_seed) + 0.34 * pitch_peak) * (0.35 + 0.65 * heat);
			eq_h += 0.06 * pulse * (0.4 + 0.6 * sin(eq_col * 0.9 + beat));
			float eq_lit = step(from_bottom, eq_h) * (0.58 + 0.42 * smoothstep(0.0, 0.26, eq_h - from_bottom));

			// Count-in 4-segment Redstone Lamp bar along the very top 2 lamp rows!
			float count_glow = 0.0;
			if (count_lit > 0.5 && cell.y < 2.0) {
				float seg = floor(cell_uv.x * 4.0);
				if (seg < count_lit) {
					count_glow = 0.95;
				}
			}

			// Landed-word Redstone Lamp shockwaves (instant ON, ~0.22s off-decay!).
			float hit_glow = max(shock(cell_uv, wave_a), max(shock(cell_uv, wave_b), shock(cell_uv, wave_c)));

			// Outer border lamp chase.
			bool is_edge = cell.x < 1.0 || cell.x >= grid.x - 1.0 || cell.y < 1.0;
			float rim_chase = is_edge ? (mod(floor(cell.x + cell.y + beat * 2.0), 4.0) < 1.0 ? 0.70 + 0.30 * pulse : 0.10) : 0.0;

			float raw_on = clamp(idle_wave + side_clock + eq_lit * 0.92 + count_glow + hit_glow * 1.10 + rim_chase * (0.38 + 0.62 * heat) + cheer * 0.16, 0.0, 1.0);
			float lamp_on = smoothstep(0.20, 0.72, raw_on);

			vec3 dark_pane = tone * (0.28 + 0.58 * lum_off) * (0.72 + 0.36 * glass);
			dark_pane = mix(dark_pane, tone * 0.15 + vec3(0.05, 0.03, 0.015), wood_off * 0.66);

			vec3 warm_core = mix(tone * 1.12, vec3(1.0, 0.93, 0.66), 0.24 + 0.28 * hit_glow + 0.18 * count_glow);
			vec3 bright_pane = warm_core * (0.58 + 0.46 * lum_on) * (0.84 + 0.22 * glass);
			bright_pane = mix(bright_pane, tone * 0.42 + vec3(0.18, 0.10, 0.04), wood_on * 0.58);

			c = mix(dark_pane, bright_pane, lamp_on);

			// Calm the background slightly behind active lyrics so the lit white/colored Redstone Lamp letters pop!
			float lyric_zone = smoothstep(0.04, 0.12, cell_uv.x) * smoothstep(0.96, 0.88, cell_uv.x)
				* smoothstep(0.06, 0.16, cell_uv.y) * smoothstep(0.92, 0.78, cell_uv.y);
			c *= 1.0 - words_up * lyric_zone * (0.36 - 0.12 * lamp_on);
		}

		// Architectural ambient occlusion along the recessed stone-brick bay perimeter.
		float ao = smoothstep(0.0, 0.035, uv.x) * smoothstep(1.0, 0.965, uv.x) * smoothstep(0.0, 0.045, uv.y);
		c *= 0.78 + 0.22 * ao;

		ALBEDO = c;
	}
}
