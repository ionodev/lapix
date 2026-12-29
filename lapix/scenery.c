/* Draws a scene as the first PlayStation would and finds the faults. scenery.py compiles this and explains the words. */
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef struct { double wrong, bent, holes, drawn, ties; } Result;

/* n surfaces with 4 corners. raw, snapped: x, y (in pixels, times depth), depth. k: how much of the depth the picture's bending
   uses. see: which pixels of the pictures can be seen, layer: which picture. weight: how many
   triangles of the console one of its triangles is. who: for each pixel the surface shown, the one in front, one in the same place, and the one without whole pixels */
Result look(int n, const double *raw, const double *snapped, const double *uv, const double *k, const double *back, const double *middle, const double *weight, const unsigned char *three,
            const unsigned char *see, const int *layer, int see_wide, int see_high, int by_middle, int wide, int high, int *who, float *space)
{
    Result r = {0, 0, 0, 0, 0};
    int all = wide * high;
    float *near = space, *best = space + all, *best_deep = space + 2 * all, *exact = space + 3 * all, *off = space + 4 * all, *second = space + 5 * all, *within = space + 6 * all;
    int *shown = who, *front = who + all, *other = who + 2 * all, *really = who + 3 * all;
    for (int i = 0; i < all; i++) { near[i] = best[i] = best_deep[i] = exact[i] = 1e9f; off[i] = 0; second[i] = 1e9f; within[i] = 0; shown[i] = front[i] = other[i] = really[i] = -1; }
    for (int s = 0; s < n; s++)
        for (int half = 0; half < (three[s] ? 1 : 2); half++)
            for (int real = 0; real < 2; real++) {
                const double *all3 = (real ? raw : snapped) + 12 * s;
                int c[3] = {0, half ? 2 : 1, half ? 3 : 2};
                const double *a = all3 + 3 * c[0], *b = all3 + 3 * c[1], *d = all3 + 3 * c[2];
                if (a[2] <= 1 && b[2] <= 1 && d[2] <= 1) continue;
                /* Beside the picture. Without perspective, so it holds for corners behind the camera too */
                double w2 = wide / 2.0, h2 = high / 2.0;
                if ((a[0] > w2 * a[2] && b[0] > w2 * b[2] && d[0] > w2 * d[2]) || (a[0] < -w2 * a[2] && b[0] < -w2 * b[2] && d[0] < -w2 * d[2]) ||
                    (a[1] > h2 * a[2] && b[1] > h2 * b[2] && d[1] > h2 * d[2]) || (a[1] < -h2 * a[2] && b[1] < -h2 * b[2] && d[1] < -h2 * d[2])) continue;
                double area = a[0] * (b[1] * d[2] - b[2] * d[1]) - a[1] * (b[0] * d[2] - b[2] * d[0]) + a[2] * (b[0] * d[1] - b[1] * d[0]);
                if (area < 1e-6) continue;                  /* Seen from behind */
                int x0 = 0, x1 = wide, y0 = 0, y1 = high;
                if (a[2] > 1 && b[2] > 1 && d[2] > 1) {
                    double ax = a[0] / a[2], bx = b[0] / b[2], dx = d[0] / d[2], ay = a[1] / a[2], by = b[1] / b[2], dy = d[1] / d[2];
                    x0 = (int)fmax(0, floor(fmin(ax, fmin(bx, dx)) + wide / 2.0)); x1 = (int)fmin(wide, ceil(fmax(ax, fmax(bx, dx)) + wide / 2.0));
                    y0 = (int)fmax(0, floor(high / 2.0 - fmax(ay, fmax(by, dy)))); y1 = (int)fmin(high, ceil(high / 2.0 - fmin(ay, fmin(by, dy))));
                }
                /* What turns a pixel into parts of the three corners. Works for corners behind the camera too */
                double l[3][3] = {{b[1] * d[2] - b[2] * d[1], b[2] * d[0] - b[0] * d[2], b[0] * d[1] - b[1] * d[0]},
                                  {d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0]},
                                  {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]}};
                /* How deep this place of the surface really is, without whole pixels. Both are drawn there, only which one is in front counts */
                const double *r0 = raw + 12 * s + 3 * c[0], *r1 = raw + 12 * s + 3 * c[1], *r2 = raw + 12 * s + 3 * c[2];
                double flat[3], solid = r0[0] * (r1[1] * r2[2] - r1[2] * r2[1]) - r0[1] * (r1[0] * r2[2] - r1[2] * r2[0]) + r0[2] * (r1[0] * r2[1] - r1[1] * r2[0]);
                flat[0] = (r1[1] * r2[2] - r1[2] * r2[1] + r2[1] * r0[2] - r2[2] * r0[1] + r0[1] * r1[2] - r0[2] * r1[1]) / solid;
                flat[1] = (r1[2] * r2[0] - r1[0] * r2[2] + r2[2] * r0[0] - r2[0] * r0[2] + r0[2] * r1[0] - r0[0] * r1[2]) / solid;
                flat[2] = (r1[0] * r2[1] - r1[1] * r2[0] + r2[0] * r0[1] - r2[1] * r0[0] + r0[0] * r1[1] - r0[1] * r1[0]) / solid;
                const double *t = uv + 8 * s, *w = k + 4 * s;
                int any = 0;
                for (int y = y0; y < y1; y++)
                    for (int x = x0; x < x1; x++) {
                        double gx = x + 0.5 - wide / 2.0, gy = high / 2.0 - y - 0.5, p[3], sum = 0;
                        int inside = 1;
                        for (int i = 0; i < 3; i++) { p[i] = (l[i][0] * gx + l[i][1] * gy + l[i][2]) / area; if (p[i] < 0) { inside = 0; break; } sum += p[i]; }
                        if (!inside || sum <= 0) continue;
                        double deep = 1 / sum, u = 0, v = 0, lu = 0, lv = 0, lower = 0;
                        for (int i = 0; i < 3; i++) {
                            u += p[i] * t[2 * c[i]]; v += p[i] * t[2 * c[i] + 1];
                            lu += p[i] * w[c[i]] * t[2 * c[i]]; lv += p[i] * w[c[i]] * t[2 * c[i] + 1]; lower += p[i] * w[c[i]];
                        }
                        u *= deep; v *= deep;
                        if (see) {
                            int su = (int)((u - floor(u)) * see_wide), sv = (int)((v - floor(v)) * see_high);
                            if (!see[(size_t)layer[s] * see_wide * see_high + (sv < see_high ? sv : see_high - 1) * see_wide + (su < see_wide ? su : see_wide - 1)]) continue;
                        }
                        int at = y * wide + x;
                        if (real) { if (deep < exact[at]) { exact[at] = (float)deep; really[at] = s; } continue; }
                        any = 1;
                        double true_deep = flat[0] * gx + flat[1] * gy + flat[2], sorted;
                        true_deep = fabs(solid) > 1e-6 && true_deep > 1e-6 ? 1 / true_deep : deep;
                        if (true_deep > 1.5 * deep + 2 || true_deep < deep / 1.5 - 2) true_deep = deep;      /* Only an edge is there */
                        sorted = back[s] - 1 / (by_middle == 1 ? middle[s] : by_middle == 2 ? true_deep : deep);      /* 2: as Lapix does it */
                        int in = fmin(p[0], fmin(p[1], p[2])) * deep > 0.02;          /* Not just at an edge, where neighbours meet */
                        if (true_deep < near[at]) {
                            if (front[at] != s && within[at]) { second[at] = near[at]; other[at] = front[at]; }
                            near[at] = (float)true_deep; front[at] = s; within[at] = in;
                        } else if (in && true_deep < second[at] && front[at] != s) { second[at] = (float)true_deep; other[at] = s; }
                        if (sorted < best[at]) {
                            best[at] = (float)sorted; best_deep[at] = (float)true_deep; shown[at] = s;
                            if (fabs(lower) < 1e-9) lower = 1e-9;
                            off[at] = (float)hypot(lu / lower - u, lv / lower - v);
                        }
                    }
                r.drawn += any * weight[s];
            }
    double pixels = see ? see_wide : 256;
    for (int i = 0; i < all; i++) {
        if (shown[i] >= 0 && best_deep[i] > near[i] * 1.0005f + 0.02f) r.wrong++; else shown[i] = -1;
        /* Two surfaces in the same place: which one shows is chance */
        if (other[i] >= 0 && within[i] && back[front[i]] == back[other[i]] && second[i] < near[i] * 1.00005f + 0.004f) r.ties++; else other[i] = -1;
        if (off[i] * pixels > 8) r.bent++;
        /* A hole: something further away shows, though what is really there goes on evenly to both sides. So thin things don't count */
        int x = i % wide, y = i / wide;
        #define SAME(j) (near[j] < exact[j] * 1.05f + 1)
        #define EVEN(j) (SAME(i - j) && SAME(i + j) && fabsf(exact[i - j] + exact[i + j] - 2 * exact[i]) < 0.05f * exact[i])
        if (x && y && x < wide - 1 && y < high - 1 && exact[i] < 1e8f && !SAME(i) &&
            (EVEN(1) || EVEN(wide))) r.holes++;
    }
    return r;
}

/* --- Where the player can walk ------------------------------------------- */

typedef struct { int triangles, floors, cells_x, cells_z, low_x, low_z, *first, *list; const double *corners; const int *kinds; double cell; } Ground;

static int crosses(const double *t, const double *p, const double *way)
{
    double e1[3], e2[3], h[3], s[3], q[3];
    for (int i = 0; i < 3; i++) { e1[i] = t[3 + i] - t[i]; e2[i] = t[6 + i] - t[i]; s[i] = p[i] - t[i]; }
    h[0] = way[1] * e2[2] - way[2] * e2[1]; h[1] = way[2] * e2[0] - way[0] * e2[2]; h[2] = way[0] * e2[1] - way[1] * e2[0];
    double f = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2];
    if (fabs(f) < 1e-9) return 0;
    double u = (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]) / f;
    if (u < 0 || u > 1) return 0;
    q[0] = s[1] * e1[2] - s[2] * e1[1]; q[1] = s[2] * e1[0] - s[0] * e1[2]; q[2] = s[0] * e1[1] - s[1] * e1[0];
    double v = (way[0] * q[0] + way[1] * q[1] + way[2] * q[2]) / f;
    if (v < 0 || u + v > 1) return 0;
    double at = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) / f;
    return at >= 0 && at <= 1;
}

/* Is anything between two places? Looks in the squares around square x, z */
static int blocked(const Ground *g, int x, int z, double ax, double ay, double az, double bx, double by, double bz)
{
    double p[3] = {ax, ay, az}, way[3] = {bx - ax, by - ay, bz - az};
    for (int i = x - 1; i <= x + 1; i++)
        for (int j = z - 1; j <= z + 1; j++) {
            if (i < 0 || j < 0 || i >= g->cells_x || j >= g->cells_z) continue;
            int c = i * g->cells_z + j;
            for (int k = g->first[c]; k < g->first[c + 1]; k++) if (crosses(g->corners + 9 * g->list[k], p, way)) return 1;
        }
    return 0;
}

static int heights(const Ground *g, int x, int z, double *out, int most)
{
    int n = 0, c = x * g->cells_z + z;
    double px = (x + g->low_x + 0.5) * g->cell, pz = (z + g->low_z + 0.5) * g->cell;
    for (int k = g->first[c]; k < g->first[c + 1] && n < most; k++) {
        if (g->kinds[g->list[k]]) continue;
        const double *a = g->corners + 9 * g->list[k], *b = a + 3, *d = a + 6;
        double area = (b[0] - a[0]) * (d[2] - a[2]) - (d[0] - a[0]) * (b[2] - a[2]);
        if (fabs(area) < 1e-9) continue;
        double u = ((px - a[0]) * (d[2] - a[2]) - (d[0] - a[0]) * (pz - a[2])) / area, v = ((b[0] - a[0]) * (pz - a[2]) - (px - a[0]) * (b[2] - a[2])) / area;
        if (u < -1e-6 || v < -1e-6 || u + v > 1 + 1e-6) continue;
        double y = a[1] + u * (b[1] - a[1]) + v * (d[1] - a[1]);
        int known = 0;
        for (int i = 0; i < n; i++) known |= fabs(out[i] - y) < 0.05;
        if (!known) out[n++] = y;
    }
    return n;
}

enum { LEVELS = 8 };

/* Walks over all floors from start. corners: 9 numbers for each triangle, kinds: 0 for floors. Writes places of the feet to out and
   gives how many there are, -1 without a floor under start, -2 if there are more than most */
int walk(int n, const double *corners, const int *kinds, const double *start, double height, double step, double wide, double cell, double *out, int most)
{
    double low[2] = {1e30, 1e30}, high[2] = {-1e30, -1e30};
    for (int t = 0; t < 3 * n; t++) for (int k = 0; k < 2; k++) { low[k] = fmin(low[k], corners[3 * t + 2 * k]); high[k] = fmax(high[k], corners[3 * t + 2 * k]); }
    Ground g = {n, 0, (int)floor(high[0] / cell) - (int)floor(low[0] / cell) + 1, (int)floor(high[1] / cell) - (int)floor(low[1] / cell) + 1,
                (int)floor(low[0] / cell), (int)floor(low[1] / cell), 0, 0, corners, kinds, cell};
    int cells = g.cells_x * g.cells_z, found = 0, done = 0;
    g.first = calloc(cells + 2, sizeof(int));
    for (int pass = 0; pass < 2; pass++) {                  /* Counts the triangles in each square, then lists them */
        for (int t = 0; t < n; t++) {
            const double *a = corners + 9 * t;
            int x0 = (int)floor(fmin(a[0], fmin(a[3], a[6])) / cell) - g.low_x, x1 = (int)floor(fmax(a[0], fmax(a[3], a[6])) / cell) - g.low_x;
            int z0 = (int)floor(fmin(a[2], fmin(a[5], a[8])) / cell) - g.low_z, z1 = (int)floor(fmax(a[2], fmax(a[5], a[8])) / cell) - g.low_z;
            for (int x = x0; x <= x1; x++) for (int z = z0; z <= z1; z++) {
                int c = x * g.cells_z + z;
                if (pass) g.list[g.first[c + 1]++] = t; else g.first[c + 2]++;
            }
        }
        if (!pass) { for (int c = 2; c < cells + 2; c++) g.first[c] += g.first[c - 1]; g.list = malloc(sizeof(int) * (g.first[cells + 1] + 1)); }
    }
    double *levels = malloc(sizeof(double) * cells * LEVELS), some[64];
    int *count = calloc(cells, sizeof(int)), *square = malloc(sizeof(int) * most);
    int x = (int)floor(start[0] / cell) - g.low_x, z = (int)floor(start[2] / cell) - g.low_z, many = 0;
    double best = -1e30;
    if (x >= 0 && z >= 0 && x < g.cells_x && z < g.cells_z) many = heights(&g, x, z, some, 64);
    for (int i = 0; i < many; i++) if (some[i] <= start[1] + 1 && some[i] > best) best = some[i];
    if (best < -1e29) found = -1;
    else { square[0] = x * g.cells_z + z; levels[square[0] * LEVELS] = best; count[square[0]] = 1; out[1] = best; found = 1; }
    static const int ways[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    while (done < found && found > 0) {
        int cx = square[done] / g.cells_z, cz = square[done] % g.cells_z;
        double y = out[3 * done + 1], px = (cx + g.low_x + 0.5) * cell, pz = (cz + g.low_z + 0.5) * cell;
        out[3 * done] = px; out[3 * done + 2] = pz;
        done++;
        for (int w = 0; w < 4; w++) {
            int tx = cx + ways[w][0], tz = cz + ways[w][1], c = tx * g.cells_z + tz;
            if (tx < 0 || tz < 0 || tx >= g.cells_x || tz >= g.cells_z) continue;
            double qx = px + ways[w][0] * cell, qz = pz + ways[w][1] * cell;
            many = heights(&g, tx, tz, some, 64);
            for (int i = 0; i < many; i++) {
                double h = some[i], top = fmax(y, h);
                int bad = h - y > fmax(step, cell) || h - y < -4 * cell || count[c] == LEVELS;
                for (int k = 0; k < count[c] && !bad; k++) bad = fabs(levels[c * LEVELS + k] - h) < 0.05;
                double up[3] = {step + 1, height / 2, height - 1};
                for (int k = 0; k < 3 && !bad; k++)
                    bad = blocked(&g, cx, cz, px, top + up[k], pz, qx, top + up[k], qz) || blocked(&g, tx, tz, px, top + up[k], pz, qx, top + up[k], qz) ||
                          blocked(&g, tx, tz, qx - wide, h + up[k], qz, qx + wide, h + up[k], qz) || blocked(&g, tx, tz, qx, h + up[k], qz - wide, qx, h + up[k], qz + wide);
                if (bad || blocked(&g, tx, tz, qx, h + step, qz, qx, h + height + 1, qz)) continue;
                if (found == most) { found = -2; goto end; }
                levels[c * LEVELS + count[c]++] = h;
                square[found] = c; out[3 * found + 1] = h; found++;
            }
        }
    }
end:
    free(g.first); free(g.list); free(levels); free(count); free(square);
    return found;
}

/* How close the eyes come to each surface with 4 corners */
void distances(int n, const double *place, int eyes, const double *eye, double *out)
{
    for (int s = 0; s < n; s++) {
        const double *q = place + 12 * s;
        double low[3], high[3], best = 1e30, longest = 0;
        for (int i = 0; i < 3; i++) { low[i] = fmin(fmin(q[i], q[3 + i]), fmin(q[6 + i], q[9 + i])); high[i] = fmax(fmax(q[i], q[3 + i]), fmax(q[6 + i], q[9 + i])); longest = fmax(longest, high[i] - low[i]); }
        int parts = 1 + (int)fmin(longest / 6, 24), nearest = 0;
        double nearly = 1e30;                               /* The most likely one first, then most others needn't be looked at */
        for (int e = 0; e < eyes; e++) {
            const double *p = eye + 3 * e;
            double box = 0;
            for (int i = 0; i < 3; i++) { double d = fmax(0, fmax(low[i] - p[i], p[i] - high[i])); box += d * d; }
            if (box < nearly) { nearly = box; nearest = e; }
        }
        for (int n = -1; n < eyes; n++) {
            int e = n < 0 ? nearest : n;
            const double *p = eye + 3 * e;
            double box = 0;
            for (int i = 0; i < 3; i++) { double d = fmax(0, fmax(low[i] - p[i], p[i] - high[i])); box += d * d; }
            if (box >= best) continue;
            for (int r = 0; r <= parts; r++) for (int c = 0; c <= parts; c++) {
                double a = (double)r / parts, b = (double)c / parts, far = 0;
                for (int i = 0; i < 3; i++) {
                    double d = (q[i] * (1 - a) + q[3 + i] * a) * (1 - b) + (q[9 + i] * (1 - a) + q[6 + i] * a) * b - p[i];
                    far += d * d;
                }
                if (far < best) best = far;
            }
        }
        out[s] = sqrt(best);
    }
}

/* The same for very many eyes. They are sorted into squares of the ground, and each surface looks at the squares around it, the nearest
   first, until no other can be closer. */
void distances_near(int n, const double *place, int eyes, const double *eye, double cell, double *out)
{
    double low_x = 1e30, low_z = 1e30, high_x = -1e30, high_z = -1e30;
    for (int e = 0; e < eyes; e++) {
        low_x = fmin(low_x, eye[3 * e]); high_x = fmax(high_x, eye[3 * e]);
        low_z = fmin(low_z, eye[3 * e + 2]); high_z = fmax(high_z, eye[3 * e + 2]);
    }
    int wide = 1 + (int)((high_x - low_x) / cell), deep = 1 + (int)((high_z - low_z) / cell);
    int *first = calloc((size_t)wide * deep + 2, sizeof *first), *list = malloc(sizeof *list * (size_t)(eyes + 1));
    #define SQUARE(e) ((size_t)((eye[3 * (e)] - low_x) / cell) * deep + (size_t)((eye[3 * (e) + 2] - low_z) / cell))
    for (int e = 0; e < eyes; e++) first[SQUARE(e) + 2]++;
    for (size_t k = 2; k < (size_t)wide * deep + 2; k++) first[k] += first[k - 1];
    for (int e = 0; e < eyes; e++) list[first[SQUARE(e) + 1]++] = e;
    for (int s = 0; s < n; s++) {
        const double *q = place + 12 * s;
        double low[3], high[3], best = 1e30, longest = 0;
        for (int i = 0; i < 3; i++) { low[i] = fmin(fmin(q[i], q[3 + i]), fmin(q[6 + i], q[9 + i])); high[i] = fmax(fmax(q[i], q[3 + i]), fmax(q[6 + i], q[9 + i])); longest = fmax(longest, high[i] - low[i]); }
        int parts = 1 + (int)fmin(longest / 6, 24);
        int x0 = (int)floor((low[0] - low_x) / cell), x1 = (int)floor((high[0] - low_x) / cell), z0 = (int)floor((low[2] - low_z) / cell), z1 = (int)floor((high[2] - low_z) / cell);
        for (int ring = 0; ; ring++) {
            double least = ring > 1 ? (ring - 1) * cell : 0;
            if (least * least >= best || (x0 - ring < 0 && z0 - ring < 0 && x1 + ring >= wide && z1 + ring >= deep && ring > 0 && x0 - ring + 1 <= 0 && z0 - ring + 1 <= 0 && x1 + ring - 1 >= wide - 1 && z1 + ring - 1 >= deep - 1)) break;
            for (int x = x0 - ring; x <= x1 + ring; x++) {
                if (x < 0 || x >= wide) continue;
                int side = ring == 0 || x == x0 - ring || x == x1 + ring;
                for (int z = z0 - ring; z <= z1 + ring; z += side || z == z1 + ring ? 1 : z1 - z0 + 2 * ring) {
                    if (z < 0 || z >= deep) continue;
                    size_t k = (size_t)x * deep + z;
                    for (int m = first[k]; m < first[k + 1]; m++) {
                        const double *p = eye + 3 * list[m];
                        double box = 0;
                        for (int i = 0; i < 3; i++) { double d = fmax(0, fmax(low[i] - p[i], p[i] - high[i])); box += d * d; }
                        if (box >= best) continue;
                        for (int r = 0; r <= parts; r++) for (int c = 0; c <= parts; c++) {
                            double a = (double)r / parts, b = (double)c / parts, far = 0;
                            for (int i = 0; i < 3; i++) {
                                double d = (q[i] * (1 - a) + q[3 + i] * a) * (1 - b) + (q[9 + i] * (1 - a) + q[6 + i] * a) * b - p[i];
                                far += d * d;
                            }
                            if (far < best) best = far;
                        }
                    }
                }
            }
        }
        out[s] = sqrt(best);
    }
    free(first); free(list);
}

/* What is seen from behind, in one picture. three: (n, 3, 3) corners as the camera sees them, x and y times the lens. who: the triangle
   whose back is in front in each pixel, or -1 if a front is there too or close behind it. space: twice as many numbers as pixels. */
void backs(int n, const double *three, int wide, int high, int *who, float *space)
{
    int i, k, px, py;
    float *front = space + wide * high;
    for (i = 0; i < wide * high; i++) { who[i] = -1; space[i] = front[i] = 1e9f; }
    for (i = 0; i < n; i++) {
        const double *a = three + 9 * i, *b = a + 3, *c = a + 6;
        double e[3][3], m[3], x0 = wide, x1 = -1, y0 = high, y1 = -1, whole;
        int close = 0;
        if (a[2] < 1 && b[2] < 1 && c[2] < 1) continue;
        for (k = 0; k < 3; k++) {
            const double *p = a + 3 * k, *q = a + 3 * ((k + 1) % 3), *r = a + 3 * ((k + 2) % 3);
            e[k][0] = q[1] * r[2] - q[2] * r[1]; e[k][1] = q[2] * r[0] - q[0] * r[2]; e[k][2] = q[0] * r[1] - q[1] * r[0];
            if (p[2] < 1) close = 1;
            else {
                double sx = p[0] / p[2] + wide / 2.0, sy = high / 2.0 - p[1] / p[2];
                if (sx < x0) x0 = sx;
                if (sx > x1) x1 = sx;
                if (sy < y0) y0 = sy;
                if (sy > y1) y1 = sy;
            }
        }
        if (close) { x0 = y0 = 0; x1 = wide; y1 = high; }
        for (k = 0; k < 3; k++) m[k] = e[0][k] + e[1][k] + e[2][k];
        whole = a[0] * e[0][0] + a[1] * e[0][1] + a[2] * e[0][2];
        if (fabs(whole) < 1e-9) continue;
        for (py = y0 < 0 ? 0 : (int)y0; py < high && py <= y1; py++)
            for (px = x0 < 0 ? 0 : (int)x0; px < wide && px <= x1; px++) {
                double dx = px + 0.5 - wide / 2.0, dy = high / 2.0 - py - 0.5, f[3], z, down;
                for (k = 0; k < 3; k++) f[k] = e[k][0] * dx + e[k][1] * dy + e[k][2];
                if (!((f[0] >= 0 && f[1] >= 0 && f[2] >= 0) || (f[0] <= 0 && f[1] <= 0 && f[2] <= 0))) continue;
                down = m[0] * dx + m[1] * dy + m[2];
                if (fabs(down) < 1e-12) continue;
                z = whole / down;
                if (z < 1) continue;
                k = py * wide + px;
                if (whole > 0) { if (z < front[k]) front[k] = (float)z; }
                else if (z < space[k]) { space[k] = (float)z; who[k] = i; }
            }
    }
    for (i = 0; i < wide * high; i++) if (front[i] < space[i] + 0.7 + space[i] * 0.002) who[i] = -1;
}

/* Which corners lie on which edges, not at their ends. v: corners, e: two corners for each edge. Answers how many, or -1 if there are more than most.
   edge, corner: the pairs; along: how far from the edge's first corner, 0 to 1 */
int on_edges(int nv, double const *v, int ne, int const *e, double near, int most, int *edge, int *corner, double *along)
{
    double const cell = 4;
    enum { TABLE = 1 << 16 };
    int *first = malloc(sizeof(int) * TABLE), *next = malloc(sizeof(int) * (nv + 1)), found = 0;
#define SLOT(i, j, k) (((unsigned)(i) * 73856093u ^ (unsigned)(j) * 19349663u ^ (unsigned)(k) * 83492791u) & (TABLE - 1))
    for (int n = 0; n < TABLE; n++) first[n] = -1;
    for (int n = 0; n < nv; n++) {
        int const s = SLOT((int)floor(v[3 * n] / cell), (int)floor(v[3 * n + 1] / cell), (int)floor(v[3 * n + 2] / cell));
        next[n] = first[s]; first[s] = n;
    }
    for (int n = 0; n < ne && found >= 0; n++) {
        double const *a = v + 3 * e[2 * n], *b = v + 3 * e[2 * n + 1];
        double d[3] = {b[0] - a[0], b[1] - a[1], b[2] - a[2]}, size = d[0] * d[0] + d[1] * d[1] + d[2] * d[2];
        int low[3], high[3];
        if (size < 1e-9) continue;
        for (int k = 0; k < 3; k++) {
            low[k] = (int)floor((fmin(a[k], b[k]) - near) / cell);
            high[k] = (int)floor((fmax(a[k], b[k]) + near) / cell);
        }
        for (int i = low[0]; i <= high[0]; i++) for (int j = low[1]; j <= high[1]; j++) for (int k = low[2]; k <= high[2]; k++)
            for (int m = first[SLOT(i, j, k)]; m >= 0 && found >= 0; m = next[m]) {
                double const *p = v + 3 * m;
                if ((int)floor(p[0] / cell) != i || (int)floor(p[1] / cell) != j || (int)floor(p[2] / cell) != k) continue;
                double const t = ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1] + (p[2] - a[2]) * d[2]) / size;
                double const x = a[0] + t * d[0] - p[0], y = a[1] + t * d[1] - p[1], z = a[2] + t * d[2] - p[2];
                if (t * t * size < 4 * near * near || (1 - t) * (1 - t) * size < 4 * near * near || t < 0 || t > 1 || x * x + y * y + z * z > near * near) continue;
                if (found == most) { found = -1; break; }
                edge[found] = n; corner[found] = m; along[found++] = t;
            }
    }
    free(first); free(next);
    return found;
}

/* Which surfaces come from behind and end in the face of another one, also where two parts of that face meet.
   v: 4 corners each, up: their fronts, 1 long. behind: 1 for those */
void from_behind(int n, double const *v, double const *up, double near, unsigned char *behind)
{
    double const cell = 4, spots[2] = {0.37, 0.71};
    enum { TABLE = 1 << 16 };
    int *first = malloc(sizeof(int) * TABLE), *next = malloc(sizeof(int) * (8 * n + 1));
    enum { SIDES = 4 };                                     /* Faces that end at a place: their fronts, and the way to their middle */
    double *p = malloc(sizeof(double) * (24 * n + 1)), (*ends)[SIDES][6] = malloc(sizeof(double[SIDES][6]) * (8 * n + 1));
    unsigned char *many = calloc(8 * n + 1, 1);
    for (int i = 0; i < TABLE; i++) first[i] = -1;
    for (int i = 0; i < n; i++) {
        behind[i] = 0;
        for (int k = 0; k < 8; k++) {                       /* Two places on each edge */
            double const *a = v + 12 * i + 3 * (k / 2), *b = v + 12 * i + 3 * ((k / 2 + 1) % 4);
            double *q = p + 3 * (8 * i + k);
            for (int j = 0; j < 3; j++) q[j] = a[j] + (b[j] - a[j]) * spots[k % 2];
            int const s = SLOT((int)floor(q[0] / cell), (int)floor(q[1] / cell), (int)floor(q[2] / cell));
            next[8 * i + k] = first[s]; first[s] = 8 * i + k;
        }
    }
    for (int f = 0; f < n; f++) {
        double const *c = v + 12 * f, *u = up + 3 * f;
        int low[3], high[3];
        for (int k = 0; k < 3; k++) {
            low[k] = (int)floor((fmin(fmin(c[k], c[3 + k]), fmin(c[6 + k], c[9 + k])) - near) / cell);
            high[k] = (int)floor((fmax(fmax(c[k], c[3 + k]), fmax(c[6 + k], c[9 + k])) + near) / cell);
        }
        for (int i = low[0]; i <= high[0]; i++) for (int j = low[1]; j <= high[1]; j++) for (int k = low[2]; k <= high[2]; k++)
            for (int m = first[SLOT(i, j, k)]; m >= 0; m = next[m]) {
                double const *q = p + 3 * m, *a = v + 12 * (m / 8);
                int const s = m / 8;
                if (behind[s] || s == f || fabs((q[0] - c[0]) * u[0] + (q[1] - c[1]) * u[1] + (q[2] - c[2]) * u[2]) > near) continue;
                double deepest = 0, front = 0;              /* All of it has to be behind */
                for (int e = 0; e < 4; e++) {
                    double const d = (a[3 * e] - c[0]) * u[0] + (a[3 * e + 1] - c[1]) * u[1] + (a[3 * e + 2] - c[2]) * u[2];
                    deepest = fmin(deepest, d); front = fmax(front, d);
                }
                if (front > near || deepest > -0.2) continue;
                int inside = 1, end = 0;
                for (int e = 0; e < 4 && inside; e++) {     /* Corners go round clockwise as seen from the front */
                    double const *g = c + 3 * e, *h = c + 3 * ((e + 1) % 4), w[3] = {h[0] - g[0], h[1] - g[1], h[2] - g[2]};
                    double const o[3] = {q[0] - g[0], q[1] - g[1], q[2] - g[2]}, size = sqrt(w[0] * w[0] + w[1] * w[1] + w[2] * w[2]);
                    if (size < 1e-6) continue;
                    double const side = -(u[0] * (w[1] * o[2] - w[2] * o[1]) + u[1] * (w[2] * o[0] - w[0] * o[2]) + u[2] * (w[0] * o[1] - w[1] * o[0])) / size;
                    if (side < -near) inside = 0;
                    else if (side < near) {                 /* At its end: does another part go on from here? */
                        double way[3] = {-(w[1] * u[2] - w[2] * u[1]) / size, -(w[2] * u[0] - w[0] * u[2]) / size, -(w[0] * u[1] - w[1] * u[0]) / size};
                        double turn = 0;
                        for (int t = 0; t < 3; t++) turn += way[t] * (c[t] + c[3 + t] + c[6 + t] + c[9 + t] - 4 * q[t]);
                        for (int t = 0; t < 3; t++) { ends[m][many[m] < SIDES ? many[m] : SIDES - 1][t] = u[t]; ends[m][many[m] < SIDES ? many[m] : SIDES - 1][3 + t] = turn < 0 ? -way[t] : way[t]; }
                        end = 1;
                    }
                }
                if (inside && end) {
                    int const last = many[m] < SIDES ? many[m] : SIDES - 1;
                    double const *x = ends[m][last];
                    for (int t = 0; t < last; t++) {
                        double const *y = ends[m][t];
                        if (x[0] * y[0] + x[1] * y[1] + x[2] * y[2] > 0.98 && x[3] * y[3] + x[4] * y[4] + x[5] * y[5] < -0.9) behind[s] = 1;
                    }
                    if (many[m] < SIDES) many[m]++;
                    continue;
                }
                if (inside) behind[s] = 1;
            }
    }
    free(first); free(next); free(p); free(ends); free(many);
}

/* Which surfaces hold each other: those that touch the same cube of space, or two cubes side by side. Only cubes between low and high
   (x and z) count. parent: for each surface, one that it hangs together with. Gives 0 if memory is short. */
static int top_of(int *parent, int n) { while (parent[n] != n) n = parent[n] = parent[parent[n]]; return n; }

static void one(int *parent, int a, int b) { a = top_of(parent, a); b = top_of(parent, b); if (a != b) parent[a] = b; }

typedef struct { long long *keys; int *who; size_t size, used; } Cubes;

static size_t slot(const Cubes *t, long long key) {
    size_t at = ((unsigned long long)key * 0x9E3779B97F4A7C15ull >> 20) & (t->size - 1);
    while (t->who[at] >= 0 && t->keys[at] != key) at = (at + 1) & (t->size - 1);
    return at;
}

static int bigger(Cubes *t, size_t size) {
    Cubes old = *t;
    t->keys = malloc(size * sizeof(long long)); t->who = malloc(size * sizeof(int)); t->size = size;
    if (!t->keys || !t->who) { free(t->keys); free(t->who); *t = old; return 0; }
    for (size_t n = 0; n < size; n++) t->who[n] = -1;
    for (size_t n = 0; n < old.size; n++) if (old.who[n] >= 0) { size_t at = slot(t, old.keys[n]); t->keys[at] = old.keys[n]; t->who[at] = old.who[n]; }
    free(old.keys); free(old.who);
    return 1;
}

#define CUBE(x, y, z) ((((long long)(x) << 20) + (y) << 20) + (z))

int holds(int n, const double *place, const int *up, const int *across, double gap, const long long *base, const long long *low, const long long *high, int *parent) {
    Cubes t = {0};
    if (!bigger(&t, 1 << 16)) return 0;
    for (int k = 0; k < n; k++) {
        const double *q = place + 12 * k;
        for (int i = 0; i <= up[k]; i++) for (int j = 0; j <= across[k]; j++) {
            double s = (double)i / up[k], u = (double)j / across[k];
            long long at[3];
            for (int c = 0; c < 3; c++)
                at[c] = (long long)floor(((q[c] * (1 - s) + q[3 + c] * s) * (1 - u) + (q[9 + c] * (1 - s) + q[6 + c] * s) * u) / gap) - base[c];
            if (at[0] < low[0] || at[0] > high[0] || at[2] < low[1] || at[2] > high[1]) continue;
            long long key = CUBE(at[0] + 2, at[1] + 2, at[2] + 2);
            size_t here = slot(&t, key);
            if (t.who[here] >= 0) one(parent, k, t.who[here]);
            else {
                t.keys[here] = key; t.who[here] = k;
                if (++t.used * 2 > t.size && !bigger(&t, t.size * 2)) { free(t.keys); free(t.who); return 0; }
            }
        }
    }
    for (size_t m = 0; m < t.size; m++) if (t.who[m] >= 0)
        for (int i = 0; i <= 1; i++) for (int j = -1; j <= 1; j++) for (int c = -1; c <= 1; c++) if (i || j > 0 || (!j && c > 0)) {
            size_t other = slot(&t, t.keys[m] + CUBE(i, j, c));
            if (t.who[other] >= 0) one(parent, t.who[m], t.who[other]);
        }
    free(t.keys); free(t.who);
    return 1;
}

/* Whether each ray from one place meets a triangle nearer than far */
void meets(int triangles, const float *three, int rays, const float *ray, const float *eye, double far, unsigned char *out) {
    memset(out, 0, rays);
    for (int k = 0; k < triangles; k++) {
        const float *a = three + 9 * k;
        double b[3], c[3], off[3];
        for (int i = 0; i < 3; i++) { b[i] = a[3 + i] - a[i]; c[i] = a[6 + i] - a[i]; off[i] = eye[i] - a[i]; }
        double turned[3] = {off[1] * b[2] - off[2] * b[1], off[2] * b[0] - off[0] * b[2], off[0] * b[1] - off[1] * b[0]};
        double deep = turned[0] * c[0] + turned[1] * c[1] + turned[2] * c[2];
        for (int r = 0; r < rays; r++) if (!out[r]) {
            const float *d = ray + 3 * r;
            double across[3] = {d[1] * c[2] - d[2] * c[1], d[2] * c[0] - d[0] * c[2], d[0] * c[1] - d[1] * c[0]};
            double size = across[0] * b[0] + across[1] * b[1] + across[2] * b[2];
            if (fabs(size) < 1e-7) continue;
            double u = (across[0] * off[0] + across[1] * off[1] + across[2] * off[2]) / size;
            if (u < 0 || u > 1) continue;
            double v = (d[0] * turned[0] + d[1] * turned[1] + d[2] * turned[2]) / size, t = deep / size;
            if (v >= 0 && u + v <= 1 && t > 0 && t < far) out[r] = 1;
        }
    }
}

/* Which points (x, y, z) lie less than reach beside a wall, seen from above, whose height is within tall of theirs. walls: 9 numbers for each triangle.
   Walls are sorted into squares first, and each point only looks until it finds one */
int beside_walls(int n, const double *points, int m, const double *walls, double reach, double tall, unsigned char *out) {
    const double cell = 16;
    double low[2] = {1e300, 1e300}, high[2] = {-1e300, -1e300};
    for (int k = 0; k < n; k++) for (int c = 0; c < 2; c++) { double v = points[3 * k + 2 * c]; if (v < low[c]) low[c] = v; if (v > high[c]) high[c] = v; }
    if (n < 1) return 1;
    long long wide = (long long)((high[0] - low[0]) / cell) + 1, deep = (long long)((high[1] - low[1]) / cell) + 1;
    size_t squares = (size_t)(wide * deep);
    int *first = calloc(squares + 1, sizeof(int)), *next = malloc(squares * sizeof(int)), *all = NULL;     /* The walls of square k are all[first[k]] to all[first[k + 1] - 1] */
    if (!first || !next) { free(first); free(next); return 0; }
    for (int pass = 0; pass < 2; pass++) {
        for (int k = 0; k < m; k++) {
            const double *w = walls + 9 * k;
            long long from[2], to[2], most[2] = {wide, deep};
            int away = 0;
            for (int c = 0; c < 2; c++) {
                double a = fmin(w[2 * c], fmin(w[3 + 2 * c], w[6 + 2 * c])) - reach, b = fmax(w[2 * c], fmax(w[3 + 2 * c], w[6 + 2 * c])) + reach;
                from[c] = (long long)floor((a - low[c]) / cell); to[c] = (long long)floor((b - low[c]) / cell);
                if (to[c] < 0 || from[c] >= most[c]) away = 1;
                if (from[c] < 0) from[c] = 0;
                if (to[c] >= most[c]) to[c] = most[c] - 1;
            }
            if (away) continue;
            for (long long i = from[0]; i <= to[0]; i++) for (long long j = from[1]; j <= to[1]; j++) {
                size_t at = (size_t)(i * deep + j);
                if (pass) all[next[at]++] = k; else first[at + 1]++;
            }
        }
        if (!pass) {
            for (size_t k = 0; k < squares; k++) { first[k + 1] += first[k]; next[k] = first[k]; }
            all = malloc(sizeof(int) * (size_t)(first[squares] + 1));
            if (!all) { free(first); free(next); return 0; }
        }
    }
    for (int k = 0; k < n; k++) {
        const double *p = points + 3 * k;
        size_t at = (size_t)((long long)((p[0] - low[0]) / cell) * deep + (long long)((p[2] - low[1]) / cell));
        out[k] = 0;
        for (int q = first[at]; q < first[at + 1] && !out[k]; q++) {
            const double *w = walls + 9 * all[q];
            if (fmin(w[1], fmin(w[4], w[7])) >= p[1] + tall || fmax(w[1], fmax(w[4], w[7])) <= p[1] - tall) continue;
            for (int s = 0; s < 3; s++) {
                const double *a = w + 3 * s, *b = w + 3 * ((s + 1) % 3);
                double dx = b[0] - a[0], dz = b[2] - a[2], px = p[0] - a[0], pz = p[2] - a[2];
                double t = (px * dx + pz * dz) / fmax(dx * dx + dz * dz, 1e-9);
                t = t < 0 ? 0 : t > 1 ? 1 : t;
                px -= t * dx; pz -= t * dz;
                if (px * px + pz * pz < reach * reach) { out[k] = 1; break; }
            }
        }
    }
    free(first); free(next); free(all);
    return 1;
}

/* How much of polygon b lies on polygon a, both flat and with corners that go round clockwise as seen from the front u */
static double shared(double const *a, double const *b, double const *u)
{
    double p[16][3], q[16][3], sum[3] = {0, 0, 0};
    int m = 4;
    memcpy(p, b, sizeof(double) * 12);
    for (int e = 0; e < 4 && m; e++) {
        double const *g = a + 3 * e, *h = a + 3 * ((e + 1) % 4), w[3] = {h[0] - g[0], h[1] - g[1], h[2] - g[2]};
        double const size = sqrt(w[0] * w[0] + w[1] * w[1] + w[2] * w[2]);
        if (size < 1e-6) continue;
        double const in[3] = {-(u[1] * w[2] - u[2] * w[1]) / size, -(u[2] * w[0] - u[0] * w[2]) / size, -(u[0] * w[1] - u[1] * w[0]) / size};
        int k = 0;
        for (int i = 0; i < m; i++) {
            double const *s = p[i], *t = p[(i + 1) % m];
            double const x = (s[0] - g[0]) * in[0] + (s[1] - g[1]) * in[1] + (s[2] - g[2]) * in[2], y = (t[0] - g[0]) * in[0] + (t[1] - g[1]) * in[1] + (t[2] - g[2]) * in[2];
            if (x >= 0) { memcpy(q[k++], s, sizeof(double) * 3); }
            if ((x > 0 && y < 0) || (x < 0 && y > 0)) { for (int j = 0; j < 3; j++) q[k][j] = s[j] + (t[j] - s[j]) * x / (x - y); k++; }
        }
        m = k;
        memcpy(p, q, sizeof(double) * 3 * m);
    }
    for (int i = 2; i < m; i++) {
        double const x[3] = {p[i - 1][0] - p[0][0], p[i - 1][1] - p[0][1], p[i - 1][2] - p[0][2]}, y[3] = {p[i][0] - p[0][0], p[i][1] - p[0][1], p[i][2] - p[0][2]};
        sum[0] += x[1] * y[2] - x[2] * y[1]; sum[1] += x[2] * y[0] - x[0] * y[2]; sum[2] += x[0] * y[1] - x[1] * y[0];
    }
    return m < 3 ? 0 : sqrt(sum[0] * sum[0] + sum[1] * sum[1] + sum[2] * sum[2]) / 2;
}

/* Which surfaces lie in exactly the same place as others. level: how many lie below each, in the order in which they were made; below:
   one of them, or -1. near: up to how far apart that is "the same place", least: how much they have to share. Gives how many there are */
int layers(int n, double const *v, double const *up, double near, double least, int *level, int *below)
{
    double const cell = 24;
    enum { TABLE = 1 << 18 };
    int *first = malloc(sizeof(int) * TABLE), size = 4 * n + 1024, used = 0, *next = malloc(sizeof(int) * size), *who = malloc(sizeof(int) * size), *seen = malloc(sizeof(int) * (n + 1)), found = 0;
    for (int i = 0; i < TABLE; i++) first[i] = -1;
    for (int i = 0; i <= n; i++) seen[i] = -1;
    for (int s = 0; s < n; s++) {
        double const *c = v + 12 * s, *u = up + 3 * s;
        int low[3], high[3];
        level[s] = 0; below[s] = -1;
        if (u[0] * u[0] + u[1] * u[1] + u[2] * u[2] < 0.5) continue;
        for (int k = 0; k < 3; k++) {
            low[k] = (int)floor((fmin(fmin(c[k], c[3 + k]), fmin(c[6 + k], c[9 + k])) - near) / cell);
            high[k] = (int)floor((fmax(fmax(c[k], c[3 + k]), fmax(c[6 + k], c[9 + k])) + near) / cell);
        }
        for (int i = low[0]; i <= high[0]; i++) for (int j = low[1]; j <= high[1]; j++) for (int k = low[2]; k <= high[2]; k++) {
            unsigned const slot = ((unsigned)i * 73856093u ^ (unsigned)j * 19349663u ^ (unsigned)k * 83492791u) % TABLE;
            for (int m = first[slot]; m >= 0; m = next[m]) {
                int const t = who[m];
                if (t == s || seen[t] == s) continue;
                seen[t] = s;
                double const *w = up + 3 * t, *d = v + 12 * t;
                if (u[0] * w[0] + u[1] * w[1] + u[2] * w[2] < 0.9995) continue;
                int same = 1;
                for (int e = 0; e < 4 && same; e++) {        /* In one plane where they meet. Where they don't, it doesn't matter */
                    double const x = (c[3 * e] - d[0]) * w[0] + (c[3 * e + 1] - d[1]) * w[1] + (c[3 * e + 2] - d[2]) * w[2];
                    if (fabs(x) > near) same = 0;
                }
                if (!same || shared(d, c, w) < least) continue;
                if (level[t] + 1 > level[s]) { level[s] = level[t] + 1; below[s] = t; }
            }
            if (used == size) { size *= 2; next = realloc(next, sizeof(int) * size); who = realloc(who, sizeof(int) * size); }
            who[used] = s; next[used] = first[slot]; first[slot] = used++;
        }
        found += level[s] > 0;
    }
    free(first); free(next); free(who); free(seen);
    return found;
}
