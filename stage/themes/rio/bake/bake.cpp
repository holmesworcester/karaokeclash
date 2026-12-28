// Paints Rio as it looks from the top of Corcovado: one map by compass and distance for the land, one from above for the summit.
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <vector>
#include <string>
#include <algorithm>
using std::vector; using std::max; using std::min;
static const std::string DIR = std::string(getenv("RIO")) + "/bake/";
struct V { float x, y, z; };
static V operator+(V a, V b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
static V operator-(V a, V b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
static V operator*(V a, float s) { return {a.x * s, a.y * s, a.z * s}; }
static V mul(V a, V b) { return {a.x * b.x, a.y * b.y, a.z * b.z}; }
static float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static V norm(V a) { float l = sqrtf(dot(a, a)); return a * (1.f / max(l, 1e-6f)); }
static V mix(V a, V b, float t) { return a * (1 - t) + b * t; }
static float mixf(float a, float b, float t) { return a + (b - a) * t; }
static float sat(float x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
static float step_(float a, float b, float x) { x = sat((x - a) / (b - a)); return x * x * (3 - 2 * x); }
template <class T> vector<T> file(const char* name, size_t n) { vector<T> a(n); FILE* f = fopen((DIR + name).c_str(), "rb"); if (!f || fread(a.data(), sizeof(T), n, f) != n) { fprintf(stderr, "bad %s\n", name); exit(1); } fclose(f); return a; }
template <class T> vector<T> whole(const char* name) { FILE* f = fopen((DIR + name).c_str(), "rb"); fseek(f, 0, SEEK_END); size_t n = ftell(f) / sizeof(T); fclose(f); return file<T>(name, n); }
static void save(const char* name, const vector<float>& a) { FILE* f = fopen((DIR + name).c_str(), "wb"); fwrite(a.data(), 4, a.size(), f); fclose(f); }

static const int GN = 3400, CN = 9; static const float HALF = 17000, CELL = 10;
static const int BW = 15000, BH = 10200; static const float BX0 = -13600, BY0 = -7800, BC = 2;
static const int NN = 2048; static const float SPAN = 460;
static const int WN = 1500; static const float WHALF = 90000, WC = 120;
static const V EYE = {0, 0, 742};
static const float SUN_AZ = 247 * M_PI / 180, SUN_EL = 13 * M_PI / 180;
static const V SUN = {sinf(SUN_AZ) * cosf(SUN_EL), cosf(SUN_AZ) * cosf(SUN_EL), sinf(SUN_EL)};
static vector<float> G, C, WG, WCov, NG, NM, HOUSE, LAMP, BOAT; static vector<int32_t> ID; static vector<uint8_t> ROAD, EXTRA; static vector<float> DENSE;

static uint32_t hs(int a, int b, int c = 0) { uint32_t h = a * 374761393u + b * 668265263u + c * 2147483647u; h = (h ^ (h >> 13)) * 1274126177u; h ^= h >> 16; h *= 2246822519u; return h ^ (h >> 13); }
static float rnd(int a, int b, int c = 0) { return hs(a, b, c) / 4294967296.f; }
static float vn(float x, float y, int s = 0) { int i = floorf(x), j = floorf(y); float u = x - i, v = y - j; u = u * u * (3 - 2 * u); v = v * v * (3 - 2 * v);
	return mixf(mixf(rnd(i, j, s), rnd(i + 1, j, s), u), mixf(rnd(i, j + 1, s), rnd(i + 1, j + 1, s), u), v); }
static float fbm(float x, float y, int n, int s = 0) { float a = .5, r = 0; for (int k = 0; k < n; k++) { r += a * vn(x, y, s + k); x *= 2.03f; y *= 2.03f; a *= .5f; } return r; }
static float bil(const vector<float>& a, int w, int h, float fx, float fy, int ch = 1, int c = 0) {
	fx = min(max(fx, 0.f), w - 1.001f); fy = min(max(fy, 0.f), h - 1.001f); int i = fx, j = fy; float u = fx - i, v = fy - j;
	auto at = [&](int x, int y) { return a[((size_t)y * w + x) * ch + c]; };
	return mixf(mixf(at(i, j), at(i + 1, j), u), mixf(at(i, j + 1), at(i + 1, j + 1), u), v); }
static bool inner(float x, float y) { return fabsf(x) < HALF - 30 && fabsf(y) < HALF - 30; }
static float land(float x, float y) {
	float near_ = max(fabsf(x), fabsf(y));
	if (near_ < SPAN - 3) { float a = bil(NG, NN, NN, (x + SPAN) / (2 * SPAN) * NN - .5f, (y + SPAN) / (2 * SPAN) * NN - .5f); if (near_ < 400) return a;
		return mixf(a, bil(G, GN, GN, (x + HALF) / CELL - .5f, (y + HALF) / CELL - .5f), (near_ - 400) / (SPAN - 403)); }
	float w = bil(WG, WN, WN, (x + WHALF) / WC - .5f, (y + WHALF) / WC - .5f);
	if (!inner(x, y)) return max(w, 0.f);
	float a = bil(G, GN, GN, (x + HALF) / CELL - .5f, (y + HALF) / CELL - .5f);
	float edge = max(fabsf(x), fabsf(y)); return edge > 15500 ? mixf(a, w, sat((edge - 15500) / 1400)) : a; }
enum { TREE, BUILT, GRASS, BARE, WATER, ROCK, SAND, LAWN, GRAVE };
static float cov(float x, float y, int c) { if (!inner(x, y)) { if (c == TREE || c == BUILT || c == WATER) return bil(WCov, WN, WN, (x + WHALF) / WC - .5f, (y + WHALF) / WC - .5f, 3, c == TREE ? 0 : c == BUILT ? 1 : 2); return 0; }
	return bil(C, GN, GN, (x + HALF) / CELL - .5f, (y + HALF) / CELL - .5f, CN, c); }
static int cellb(float x, float y) { int i = floorf((x - BX0) / BC), j = floorf((y - BY0) / BC); return i < 0 || j < 0 || i >= BW || j >= BH ? -1 : 0; }
static int house(float x, float y) { int i = floorf((x - BX0) / BC), j = floorf((y - BY0) / BC); return i < 0 || j < 0 || i >= BW || j >= BH ? 0 : ID[(size_t)j * BW + i]; }
static int road(float x, float y) { int i = floorf((x - BX0) / BC), j = floorf((y - BY0) / BC); return i < 0 || j < 0 || i >= BW || j >= BH ? 0 : ROAD[(size_t)j * BW + i]; }
static int extra(float x, float y) { int i = floorf((x - BX0) / BC), j = floorf((y - BY0) / BC); return i < 0 || j < 0 || i >= BW || j >= BH ? 0 : EXTRA[(size_t)j * BW + i]; }
static float dense(float x, float y) { int i = floorf((x - BX0) / 50), j = floorf((y - BY0) / 50); return i < 0 || j < 0 || i >= 600 || j >= 408 ? 0 : DENSE[j * 600 + i]; }
static V slope(float x, float y, float e) { return norm({land(x - e, y) - land(x + e, y), land(x, y - e) - land(x, y + e), 2 * e}); }
static float path(float x, float y, int c) { return max(fabsf(x), fabsf(y)) < SPAN - 2 ? bil(NM, NN, NN, (x + SPAN) / (2 * SPAN) * NN - .5f, (y + SPAN) / (2 * SPAN) * NN - .5f, 2, c) : 0; }

struct Thing { float h = 0; int kind = 0; int id = 0; float a = 0, b = 0, r = 1; };   // kind 1 house, 2 tree, 3 invented house
static const float TC = 8.5f, WOOD = 150; static bool CLEAR = false;
static Thing crown(float x, float y, bool fine) {
	Thing best; int ci = floorf(x / TC), cj = floorf(y / TC);
	for (int j = cj - 1; j <= cj + 1; j++) for (int i = ci - 1; i <= ci + 1; i++) {
		float cx = (i + .15f + .7f * rnd(i, j, 1)) * TC, cy = (j + .15f + .7f * rnd(i, j, 2)) * TC, big = rnd(i, j, 3);
		float R = 3.4f + 4.6f * big * big + 1.2f * rnd(i, j, 4); float dx = x - cx, dy = y - cy, q = (dx * dx + dy * dy) / (R * R);
		if (q >= 1) continue;
		float t = cov(cx, cy, TREE), wood = step_(.35f, .62f, t);
		if (wood < .99f) { float town = cov(cx, cy, BUILT); wood = max(wood, .30f * town + .10f * cov(cx, cy, GRASS)); if (wood > .01f && t < .6f && (house(cx, cy) || road(cx, cy))) wood = 0; }
		{ float bare = cov(cx, cy, ROCK); if (bare > .4f) wood *= bare > 1.2f ? .03f : .22f; float mid = hypotf(cx, cy); if (mid < WOOD) { if (CLEAR) continue; wood = cy > 16 && cx > -40 ? .45f : .96f; } }
		if (cov(cx, cy, WATER) > .4f || cov(cx, cy, SAND) > .3f) wood = 0;
		if (rnd(i, j, 5) > wood) continue;
		if (path(cx, cy, 0) > (hypotf(cx, cy) < 45 ? .7f : .25f) || path(cx, cy, 1) > .12f) continue;
		V n = slope(cx, cy, 6); bool top = hypotf(cx, cy) < 95 && cy < 20; if (n.z < .5f && rnd(i, j, 6) > (n.z - .22f) * (top ? 9.f : 3.5f)) continue;
		float tall = (t > .5f ? 5.f + 6.f * rnd(i, j, 7) : 4.f + 4.f * rnd(i, j, 7)) + R * .4f + (rnd(i, j, 8) > .95f && t > .8f ? 4.5f : 0);
		float near_ = hypotf(cx, cy); if (near_ < 60) tall *= .55f + .45f * near_ / 60;
		float h = tall - R * .95f * (1 - sqrtf(1 - q));
		if (fine) h += 1.5f * (vn(x * .62f, y * .62f, 11) - .5f) + .7f * (vn(x * 1.7f, y * 1.7f, 12) - .5f);
		if (h > best.h) { best.h = h; best.kind = 2; best.id = hs(i, j, 9) & 0xffffff; best.a = dx / R; best.b = dy / R; best.r = R; }
	}
	return best; }
static Thing invented(float x, float y) {
	Thing it; float town = cov(x, y, BUILT); if (town < .55f || (inner(x, y) && dense(x, y) > .06f)) return it;
	int bi = floorf(x / 380 + .3f * vn(x / 200, y / 200, 31)), bj = floorf(y / 380 + .3f * vn(x / 200, y / 200, 32)); float turn = rnd(bi, bj, 33) * 1.57f, c = cosf(turn), s = sinf(turn);
	V n = slope(x, y, 10); bool hill = n.z < .985f; float cell = hill ? 8.5f : 17; float u = x * c + y * s, v = -x * s + y * c; int i = floorf(u / cell), j = floorf(v / cell);
	if (!hill && (((i % 6) + 6) % 6 == 0 || ((j % 4) + 4) % 4 == 0)) return it;
	float fu = u / cell - i, fv = v / cell - j; float m = .08f + .1f * rnd(i, j, 34); if (fu < m || fu > 1 - m || fv < m || fv > 1 - m || rnd(i, j, 35) > .86f) return it;
	float k = rnd(i, j, 36); it.kind = 3; it.id = hs(i, j, 37) & 0xffffff; it.h = hill ? 3 + 5 * k : k < .8f ? 4 + 7 * k : 15 + 160 * (k - .8f); it.r = hill ? 1 : 0; return it; }
static Thing thing(float x, float y, bool fine) {
	int id = house(x, y); Thing it; if (x * x + y * y < WOOD * WOOD) id = 0;
	if (id) { it.h = HOUSE[id * 4]; it.kind = 1; it.id = id; return it; }
	if (cov(x, y, WATER) > .9f) return it;
	it = crown(x, y, fine); Thing b = invented(x, y); return b.h > it.h ? b : it; }

struct Paint { V c = {0, 0, 0}; float sun = 0, water = 0; V glow = {0, 0, 0}; };
static vector<vector<int>> LG; static const float LC = 40; static const int LN = 850;
static void lampgrid() { LG.resize(LN * LN); for (size_t k = 0; k < LAMP.size() / 4; k++) { int i = (LAMP[k * 4] + HALF) / LC, j = (LAMP[k * 4 + 1] + HALF) / LC; if (i >= 0 && j >= 0 && i < LN && j < LN) LG[j * LN + i].push_back(k); } }
static V lampcolor(int k) { float h = LAMP[k * 4 + 3], zone = vn(LAMP[k * 4] / 900, LAMP[k * 4 + 1] / 900, 71); return h < .12f + .75f * step_(.4f, .6f, zone) ? V{1.f, .52f, .18f} : V{1.f, .80f, .52f}; }
static V lamplight(float x, float y, float up) {
	V sum = {0, 0, 0}; int i = (x + HALF) / LC, j = (y + HALF) / LC; if (i < 1 || j < 1 || i >= LN - 1 || j >= LN - 1) return sum;
	for (int b = j - 1; b <= j + 1; b++) for (int a = i - 1; a <= i + 1; a++) for (int k : LG[b * LN + a]) { float dx = LAMP[k * 4] - x, dy = LAMP[k * 4 + 1] - y, dz = up - 8, d = dx * dx + dy * dy + dz * dz; if (d > 1600) continue;
		sum = sum + lampcolor(k) * (LAMP[k * 4 + 2] * 60.f / (d + 45) * (1 - d / 1600)); }
	return sum; }

static float sunlit(V p, bool fine) {
	float t = 2.5f; float run = 1;
	while (t < 420) { V q = p + SUN * t; float g = land(q.x, q.y); if (q.z < g + thing(q.x, q.y, false).h) return 0; if (q.z > g + 130) break; t += max(1.8f, t * .035f); }
	t = 60; while (t < 9000) { V q = p + SUN * t; if (q.z > 1050) break; float over = q.z - land(q.x, q.y); run = min(run, over / (t * .008f) + .5f); if (run <= 0) return 0; t += max(18.f, t * .03f); }
	return sat(run); }
static float open_(V p, int seed) { float hide = 0; for (int k = 0; k < 6; k++) { float a = (k + rnd(seed, k)) * 1.0472f; for (float d : {5.f, 14.f, 34.f}) { float x = p.x + cosf(a) * d, y = p.y + sinf(a) * d; float up = land(x, y) + thing(x, y, false).h - p.z; if (up > 0) hide += (up / sqrtf(up * up + d * d)) * (d < 10 ? .42f : d < 20 ? .34f : .24f); } } return 1 - .92f * sat(hide / 6); }

static Paint shade(V p, Thing it, bool wall, V side, bool fine, int seed) {
	Paint out; V n = {0, 0, 1}; float x = p.x, y = p.y; float ao = 1; V glow = {0, 0, 0}; float g = land(x, y);
	if (it.kind == 2) {
		float q = sqrtf(max(0.f, 1 - it.a * it.a - it.b * it.b)); int h = it.id;
		float v1 = (h & 255) / 255.f, v2 = ((h >> 8) & 255) / 255.f, v3 = ((h >> 16) & 255) / 255.f;
		V c = mix(V{.030f, .058f, .016f}, V{.070f, .105f, .028f}, v1); c = mix(c, V{.115f, .120f, .030f}, .45f * v2 * v2);
		if (v3 > .975f) c = V{.115f, .140f, .085f}; else if (v3 < .0025f) c = V{.20f, .10f, .19f}; else if (v3 < .006f) c = V{.30f, .22f, .035f};
		float l1 = vn(x * .75f, y * .75f, 21), l2 = vn(x * 2.1f, y * 2.1f, 22);
		n = norm({it.a * 1.05f + (vn(x * .7f + 5, y * .7f, 23) - .5f) * 1.5f, it.b * 1.05f + (vn(x * .7f, y * .7f + 9, 24) - .5f) * 1.5f, q + .28f});
		ao = mixf(.30f, 1.08f, q) * mixf(.62f, 1.28f, l1) * (fine ? mixf(.7f, 1.3f, l2) : 1);
		if (wall) ao *= .55f;
		out.c = c * ao; float patch = fbm(x / 160, y / 160, 3, 25); out.c = out.c * mixf(.72f, 1.3f, patch);
	} else if (it.kind) {
		bool slum = it.kind == 3 && it.r > .5f; float area = it.kind == 1 ? HOUSE[it.id * 4 + 1] : 150, tall = it.h; int h = hs(it.id, 5, it.kind);
		float v1 = (h & 255) / 255.f, v2 = ((h >> 8) & 255) / 255.f, v3 = ((h >> 16) & 255) / 255.f; bool small = tall < 9 && area < 160;
		V roof = small ? (v1 < .48f ? V{.36f, .165f, .095f} : v1 < .75f ? V{.33f, .31f, .29f} : V{.50f, .47f, .42f}) : (v1 < .3f ? V{.46f, .44f, .40f} : v1 < .7f ? V{.32f, .305f, .285f} : V{.56f, .52f, .45f});
		V face = v2 < .42f ? V{.70f, .67f, .61f} : v2 < .62f ? V{.62f, .54f, .43f} : v2 < .80f ? V{.46f, .43f, .40f} : v2 < .92f ? V{.56f, .43f, .34f} : V{.16f, .16f, .17f};
		if (slum || (small && v2 > .55f)) face = mix(V{.42f, .22f, .13f}, face, v3);
		if (wall) {
			n = side; float up = p.z - g, along = x * side.y - y * side.x; float fl = up / 3.05f, co = along / 3.6f; int F = floorf(fl), K = floorf(co); float ff = fl - F, fc = co - K;
			bool pane = ff > .30f && ff < .78f && fc > .16f && fc < .80f && up < tall - .8f; float dark = pane ? .33f : 1; if (v3 > .6f && ff < .16f) dark *= 1.18f;
			out.c = face * dark; ao = mixf(.45f, 1, sat(up / 26));
			float lit = rnd(F, K, it.id ^ 77), chance = tall > 9 ? .34f : .22f;
			if (pane && lit < chance) { float t = rnd(K, F, it.id ^ 78); V c = t < .55f ? V{1.f, .60f, .26f} : t < .9f ? V{1.f, .82f, .56f} : V{.62f, .80f, 1.f}; glow = c * (1.1f + 1.6f * rnd(F, K, it.id ^ 79)); }
			glow = glow + mul(lamplight(x + side.x * 2, y + side.y * 2, up), face) * .55f;
		} else {
			out.c = roof * mixf(.75f, 1.15f, vn(x * .35f, y * .35f, 41)); ao = open_(p, seed);
			if (v3 > .8f && tall > 14 && vn(x * .5f, y * .5f, 42) > .72f) glow = V{.9f, .75f, .5f} * .35f;
		}
		out.c = out.c * ao;
	} else {
		n = slope(x, y, fine ? 1.2f : 7); V deep = slope(x, y, 12); float water = cov(x, y, WATER), built = cov(x, y, BUILT), sand = max(cov(x, y, SAND), 0.f), rock = cov(x, y, ROCK);
		float n1 = fbm(x / 34, y / 34, 4, 51), n2 = vn(x / 3.2f, y / 3.2f, 52);
		if (water > .5f && !(extra(x, y)) && !(road(x, y))) { out.water = 1; float sh = fbm(x / 700, y / 1500, 4, 53); out.c = mix(V{.010f, .036f, .055f}, V{.016f, .058f, .075f}, sh); out.sun = 1; float shore = step_(.99f, .55f, water); out.c = mix(out.c, V{.05f, .13f, .13f}, .35f * shore); return out; }
		V c = mix(V{.060f, .080f, .030f}, V{.125f, .120f, .060f}, n1);
		float cliff = max(step_(.74f, .52f, deep.z), step_(.3f, .6f, rock)); bool loaf = rock > 1.2f;
		V stone = mix(V{.105f, .092f, .084f}, V{.23f, .198f, .175f}, fbm(x / 22 + y / 60, y / 22 - x / 60, 4, 54));
		float streak = .6f * vn(x / 3.1f, y / 3.1f, 55) + .4f * vn(x / 9.f, y / 9.f, 58); stone = stone * mixf(.55f, 1.2f, streak) * mixf(.85f, 1.1f, n2);
		float moss = step_(.52f, .7f, fbm(x / 18, y / 18, 3, 56)) * step_(.35f, .8f, deep.z); stone = mix(stone, V{.055f, .072f, .028f}, .75f * moss); if (loaf) stone = V{.27f, .215f, .175f} * mixf(.5f, 1.15f, fbm(x / 9, y / 9, 3, 59)) * mixf(.75f, 1.1f, fbm(x / 60, p.z / 45, 3, 60));
		c = mix(c, stone, cliff);
		c = mix(c, V{.205f, .19f, .165f} * mixf(.7f, 1.25f, n2), step_(.3f, .7f, built) * (1 - cliff));
		c = mix(c, V{.095f, .16f, .042f} * mixf(.85f, 1.15f, n2), step_(.35f, .65f, cov(x, y, LAWN)));
		if (cov(x, y, GRAVE) > .5f) c = mix(V{.42f, .40f, .37f}, V{.15f, .14f, .12f}, step_(.35f, .65f, vn(x / 4.2f, y / 4.2f, 57)));
		c = mix(c, V{.66f, .555f, .415f} * mixf(.92f, 1.06f, n2), step_(.35f, .6f, max(sand, cov(x, y, BARE) * (p.z < 9 ? 1.2f : 0.f) * (built < .3f))));
		int rd = road(x, y); if (rd) c = V{.088f, .087f, .092f} * mixf(.85f, 1.2f, n2); if (extra(x, y)) c = V{.16f, .16f, .165f};
		if (path(x, y, 0) > .3f) c = mix(c, V{.17f, .165f, .16f}, step_(.3f, .8f, path(x, y, 0)));
		ao = open_(p, seed); out.c = c * ao;
		glow = mul(lamplight(x, y, 0), c + V{.05f, .05f, .05f}) * 2.0f * mixf(.6f, 1, ao);
		if (sand > .5f && p.z < 12 && y < -900 && x > -6000) glow = glow + V{1.f, .88f, .66f} * .34f;            // Floodlit beaches.
	}
	float d = dot(n, SUN); out.sun = d > 0 ? d * sunlit(p + n * .6f, fine) : 0; out.glow = glow; return out; }

static float row_r(float v, const vector<float>& T) { float f = min(max(v, 0.f), .99999f) * (T.size() - 1); int i = f; return mixf(T[i], T[i + 1], f - i); }
static vector<float> table(float r0, float r1, float share) {   // Rows by distance: some even in log r, the rest even in what the eye sees.
	const int M = 20000; vector<float> cum(M + 1), rr(M + 1); float a0 = atanf(EYE.z / r0), a1 = atanf(EYE.z / r1); vector<float> T(4097);
	for (int k = 0; k <= M; k++) { rr[k] = r0 * powf(r1 / r0, k / (float)M); cum[k] = share * k / M + (1 - share) * (a0 - atanf(EYE.z / rr[k])) / (a0 - a1); }
	int j = 0; for (int k = 0; k <= 4096; k++) { float v = k / 4096.f; while (j < M - 1 && cum[j + 1] < v) j++; T[k] = mixf(rr[j], rr[j + 1], sat((v - cum[j]) / (cum[j + 1] - cum[j]))); } return T; }

static bool hit(V P, float r, V& at, Thing& it, bool& wall, V& side) {
	// From the eye to P, only what stands on the land close by can hide P, not the hills between.
	V d = EYE - P; float L = hypotf(d.x, d.y); V u = d * (1 / L); float rise = max(u.z, .004f); float reach = min(min(150 / rise, 1500.f), L - 300 > 40 ? L - 300 : 40.f);
	float ds = min(max(r * .0011f, .8f), 5.f); float s = reach; bool have = false; bool was_out = true; bool fine = r < 1500;
	while (s > 0) {
		V q = P + u * s; float g = land(q.x, q.y), over = q.z - g;
		if (over < -1) { have = false; was_out = true; s -= max(ds, 6.f); continue; }
		if (over > 150) { s -= max(ds, (over - 150) * .5f); continue; }
		if (!have) { Thing t = thing(q.x, q.y, fine); if (t.h > over) { have = true; at = q; it = t; at.z = g + min(over, t.h);
			// A wall if the ray came in from the side.
			float before = s + ds; V b = P + u * before; Thing tb = thing(b.x, b.y, fine); wall = t.kind != 2 && t.h - over > ds * rise * 1.5f; if (t.kind == 2) wall = t.h - over > 1.6f + ds * rise; (void)tb;
			if (wall && t.kind != 2) { V nn = {0, 0, 0}; for (int k = 0; k < 16; k++) { float a = k * .3926991f; for (float e : {2.2f, 4.2f}) { float X = q.x + cosf(a) * e, Y = q.y + sinf(a) * e; int o = t.kind == 1 ? house(X, Y) : (invented(X, Y).kind ? invented(X, Y).id : 0); if (o != t.id) nn = nn + V{cosf(a), sinf(a), 0}; } } if (dot(nn, nn) < .3f) nn = {u.x, u.y, 0}; side = norm(nn); if (side.x * u.x + side.y * u.y < .05f) side = norm(V{u.x, u.y, 0}); } } }
		s -= ds;
	}
	return have; }

static bool seen(V P) { V d = EYE - P; float L = hypotf(d.x, d.y); V u = d * (1 / L); float ds = 4; for (float s = 6; s < min(L - 200, 900.f); s += ds) { V q = P + u * s; float over = q.z - land(q.x, q.y); if (over > 130) break; if (over < thing(q.x, q.y, false).h) return false; ds = min(ds * 1.05f, 9.f); } return true; }

int main(int argc, char** argv) {
	const int W = argc > 1 ? atoi(argv[1]) : 8192, H = argc > 2 ? atoi(argv[2]) : 1536, SS = argc > 3 ? atoi(argv[3]) : 4;
	G = file<float>("ground.f4", (size_t)GN * GN); C = file<float>("cover.f4", (size_t)GN * GN * CN); WG = file<float>("wide.f4", (size_t)WN * WN); WCov = file<float>("widecover.f4", (size_t)WN * WN * 3);
	NG = file<float>("near_ground.f4", (size_t)NN * NN); NM = file<float>("near_masks.f4", (size_t)NN * NN * 2); HOUSE = whole<float>("houses.f4"); LAMP = whole<float>("lamps.f4"); BOAT = whole<float>("boats.f4");
	ID = file<int32_t>("ids.i4", (size_t)BW * BH); ROAD = file<uint8_t>("roads.u1", (size_t)BW * BH); EXTRA = file<uint8_t>("extra.u1", (size_t)BW * BH);
	lampgrid();
	{ vector<float> raw(600 * 408), tmp(600 * 408); for (int j = 0; j < BH; j++) for (int i = 0; i < BW; i++) if (ID[(size_t)j * BW + i]) raw[(j / 25) * 600 + i / 25] += 1 / 625.f;
		DENSE = raw; for (int j = 2; j < 406; j++) for (int i = 2; i < 598; i++) { float s = 0; for (int b = -2; b <= 2; b++) for (int a = -2; a <= 2; a++) s += raw[(j + b) * 600 + i + a]; DENSE[j * 600 + i] = s / 25; } }
	const float R0 = 400, R1 = 95000; vector<float> T = table(R0, R1, .42f);
	{ vector<float> t(T.begin(), T.end()); save("rows.f4", t); }
	vector<float> A((size_t)W * H * 3), S((size_t)W * H), Wt((size_t)W * H), E((size_t)W * H * 3);
	#pragma omp parallel for schedule(dynamic, 8)
	for (int i = 0; i < W; i++) for (int j = 0; j < H; j++) {
		V c = {0, 0, 0}, e = {0, 0, 0}; float s = 0, w = 0;
		for (int k = 0; k < SS; k++) {
			int seed = hs(i, j, k); float jx = SS == 1 ? .5f : ((k & 1) + rnd(i, j, k + 90)) / 2, jy = SS == 1 ? .5f : ((k >> 1 & 1) + rnd(i, j, k + 95)) / 2;
			float a = (i + jx) / W * 2 * M_PI, r = row_r((j + jy) / H, T); V P = {sinf(a) * r, cosf(a) * r, 0}; P.z = land(P.x, P.y);
			V at; Thing it; bool wall = false; V side = {0, 0, 1}; Paint p;
			if (r < 16500 && hit(P, r, at, it, wall, side)) p = shade(at, it, wall, side, r < 1500, seed);
			else if (r < 16500) p = shade(P, Thing(), false, side, r < 1500, seed);
			else { float wa = cov(P.x, P.y, WATER), tr = cov(P.x, P.y, TREE), bu = cov(P.x, P.y, BUILT); if (wa > .5f) { p.water = 1; p.c = mix(V{.010f, .036f, .055f}, V{.016f, .058f, .075f}, fbm(P.x / 700, P.y / 1500, 4, 53)); p.sun = 1; }
				else { V n = slope(P.x, P.y, 150); float sp = rnd(P.x / 40, P.y / 40, 8); p.c = mix(mix(V{.11f, .12f, .05f}, V{.045f, .07f, .024f}, tr), V{.34f, .32f, .29f} * (.4f + 1.1f * sp), step_(.3f, .7f, bu)); p.sun = max(0.f, dot(n, SUN)); if (bu > .4f && rnd(P.x / 60, P.y / 60, 9) > .55f) p.glow = V{1.f, .68f, .36f} * (1.2f * bu); } }
			c = c + p.c; e = e + p.glow; s += p.sun; w += p.water;
		}
		size_t o = (size_t)j * W + i; float q = 1.f / SS; A[o * 3] = c.x * q; A[o * 3 + 1] = c.y * q; A[o * 3 + 2] = c.z * q; E[o * 3] = e.x * q; E[o * 3 + 1] = e.y * q; E[o * 3 + 2] = e.z * q; S[o] = s * q; Wt[o] = w * q;
	}
	// Lamps and boats are smaller than a dot of the picture, so they are set on it one by one.
	auto place = [&](float x, float y, float& fi, float& fj, float& r) { r = hypotf(x, y); float a = atan2f(x, y); if (a < 0) a += 2 * M_PI; fi = a / (2 * M_PI) * W - .5f; int lo = std::lower_bound(T.begin(), T.end(), r) - T.begin(); fj = lo / 4096.f * H - .5f; return r > R0 && r < 16500 && lo > 0; };
	auto dab = [&](float fi, float fj, float wide, float high, V c, vector<float>& to, float keep) { int J = roundf(fj), I = roundf(fi); for (int j = J - 2; j <= J + 2; j++) for (int i = I - 2; i <= I + 2; i++) { if (j < 0 || j >= H) continue; float dx = (i - fi) / wide, dy = (j - fj) / high, k = expf(-(dx * dx + dy * dy)); size_t o = ((size_t)j * W + ((i % W) + W) % W) * 3; to[o] = to[o] * (1 - keep * k) + c.x * k; to[o + 1] = to[o + 1] * (1 - keep * k) + c.y * k; to[o + 2] = to[o + 2] * (1 - keep * k) + c.z * k; } };
	size_t shown = 0; vector<float> POINTS, CARS; vector<char> open(LAMP.size() / 4);
	#pragma omp parallel for schedule(dynamic, 64)
	for (size_t k = 0; k < LAMP.size() / 4; k++) { float x = LAMP[k * 4], y = LAMP[k * 4 + 1], fi, fj, r; if (!place(x, y, fi, fj, r)) continue; if (!seen({x, y, land(x, y) + 8})) continue; open[k] = 1; if (r < 9500) { V c = lampcolor(k);
		#pragma omp critical
		POINTS.insert(POINTS.end(), {x, y, land(x, y) + 9, LAMP[k * 4 + 2], c.y, c.z}); continue; }
		float amp = LAMP[k * 4 + 2] * min(3.2f, .55f + 2.6f * powf(1800 / max(r, 900.f), 1.1f)); 
		#pragma omp critical
		{ dab(fi, fj, .85f, .85f, lampcolor(k) * amp, E, 0); shown++; } }
	for (size_t k = 0; k < BOAT.size() / 4; k++) { float x = BOAT[k * 4], y = BOAT[k * 4 + 1], fi, fj, r; if (!place(x, y, fi, fj, r) || cov(x, y, WATER) < .95f || land(x, y) > 2) continue; float size = BOAT[k * 4 + 2]; float px = size * W / (2 * M_PI * r);
		dab(fi, fj, max(.6f, px), .8f, V{.75f, .74f, .72f} * min(1.f, .55f + px), A, min(1.f, .55f + px)); float d = min(1.f, .5f + px); int I = ((int)roundf(fi) % W + W) % W, J = roundf(fj); if (J > 0 && J < H - 1) { Wt[(size_t)J * W + I] *= 1 - d; S[(size_t)J * W + I] = .7f; } if (BOAT[k * 4 + 3] > .4f) dab(fi, fj, .7f, .7f, V{1.f, .9f, .7f} * .8f, E, 0); }
	// Cars run where a broad road can be seen for a while: from the first lamp in sight to the last.
	for (size_t k = 0; k + 1 < open.size();) { size_t e = k; auto X = [&](size_t i) { return V{LAMP[i * 4], LAMP[i * 4 + 1], 0}; };
		while (e + 1 < open.size() && open[k] && open[e + 1] && LAMP[(e + 1) * 4 + 2] >= 1.6f && LAMP[k * 4 + 2] >= 1.6f) { V d = X(e + 1) - X(e); if (dot(d, d) > 3600) break; if (e > k) { V a = norm(X(e + 1) - X(k)), b = norm(X(k + 1) - X(k)); if (dot(a, b) < .97f) break; } e++; }
		if (e >= k + 4) { V a = X(k), b = X(e); CARS.insert(CARS.end(), {a.x, a.y, land(a.x, a.y) + 4, b.x, b.y, land(b.x, b.y) + 4}); }
		k = e + 1; }
	save("cars.f4", CARS); fprintf(stderr, "lamps in sight %zu, roads for cars %zu\n", shown, CARS.size() / 6);
	save("points.f4", POINTS); save("far_color.f4", A); save("far_sun.f4", S); save("far_water.f4", Wt); save("far_glow.f4", E);
	// The trees that stand close enough to be solid.
	vector<float> wood; for (int j = -20; j < 20; j++) for (int i = -20; i < 20; i++) {
		float cx = (i + .15f + .7f * rnd(i, j, 1)) * TC, cy = (j + .15f + .7f * rnd(i, j, 2)) * TC; if (hypotf(cx, cy) >= WOOD) continue; Thing it = crown(cx, cy, false); if (it.kind != 2 || it.a * it.a + it.b * it.b > 1e-4f) continue;
		float g = land(cx, cy); V p = {cx, cy, g + it.h}; float lit = 0; for (int q = 0; q < 6; q++) lit += sunlit(p + V{cosf(q * 1.05f) * it.r * .5f, sinf(q * 1.05f) * it.r * .5f, .5f}, false) / 6; wood.insert(wood.end(), {cx, cy, g, it.h, it.r, (float)(it.id & 255), (float)((it.id >> 8) & 255), lit}); }
	save("wood.f4", wood); fprintf(stderr, "trees %zu\n", wood.size() / 8); CLEAR = true;
	// The summit from straight above.
	vector<float> a2((size_t)NN * NN * 3), s2((size_t)NN * NN), h2((size_t)NN * NN), e2((size_t)NN * NN * 3);
	#pragma omp parallel for schedule(dynamic, 8)
	for (int j = 0; j < NN; j++) for (int i = 0; i < NN; i++) {
		V c = {0, 0, 0}, e = {0, 0, 0}; float s = 0, top = 0;
		for (int k = 0; k < SS; k++) { float x = -SPAN + 2 * SPAN * (i + ((k & 1) + .5f) / 2) / NN, y = -SPAN + 2 * SPAN * (j + ((k >> 1 & 1) + .5f) / 2) / NN; float g = land(x, y); Thing it = thing(x, y, true); if (path(x, y, 1) > .3f) it = Thing(); V p = {x, y, g + it.h}; Paint q = shade(p, it, false, {0, 0, 1}, true, hs(i, j, k)); c = c + q.c; e = e + q.glow; s += q.sun; top += p.z; }
		size_t o = (size_t)j * NN + i; float q = 1.f / SS; a2[o * 3] = c.x * q; a2[o * 3 + 1] = c.y * q; a2[o * 3 + 2] = c.z * q; e2[o * 3] = e.x * q; e2[o * 3 + 1] = e.y * q; e2[o * 3 + 2] = e.z * q; s2[o] = s * q; h2[o] = top * q;
	}
	save("near_color.f4", a2); save("near_sun.f4", s2); save("near_height.f4", h2); save("near_glow.f4", e2);
}
