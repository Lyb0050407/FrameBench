/* FrameBench: in-place heapsort, interpolated percentiles, no allocations.
 * FB_MEM is empty for ordinary C, __global for the OpenCL test adapter.
 */
#ifndef FB_MEM
#define FB_MEM
#endif
#ifndef FB_API
#define FB_API
#endif

static void exchange(FB_MEM double *v, unsigned a, unsigned b) {
    double t = v[a];
    v[a] = v[b];
    v[b] = t;
}

static void sift(FB_MEM double *v, unsigned root, unsigned n) {
    while (root < n / 2) {
        unsigned next = 2 * root + 1;
        if (next + 1 < n && v[next] < v[next + 1]) ++next;
        if (v[root] >= v[next]) break;
        exchange(v, root, next);
        root = next;
    }
}

static double percentile(FB_MEM const double *v, unsigned n, double p) {
    double pos = (n - 1) * p;
    unsigned i = (unsigned)pos;
    if (i == n - 1) return v[i];
    return v[i] + (v[i + 1] - v[i]) * (pos - i);
}

/* Input: milliseconds in (0, 86400000], mutated on success.
 * Output: five doubles (mean, p50, p95, p99, max), no overlap with v.
 * Returns 0 on success, 1 for missing buffers or empty input, 2 for bad times.
 */
FB_API int fb_stats(FB_MEM double *v, unsigned n, FB_MEM double *out) {
    if (!v || !out || !n) return 1;
    double sum = 0.0, correction = 0.0;
    for (unsigned i = 0; i < n; ++i) {
        if (!(v[i] > 0.0 && v[i] <= 86400000.0)) return 2;
        double y = v[i] - correction;
        double t = sum + y;
        correction = (t - sum) - y;
        sum = t;
    }
    for (unsigned i = n / 2; i; --i) sift(v, i - 1, n);
    for (unsigned i = n - 1; i; --i) {
        exchange(v, 0, i);
        sift(v, 0, i);
    }
    out[0] = sum / n;
    out[1] = percentile(v, n, 0.50);
    out[2] = percentile(v, n, 0.95);
    out[3] = percentile(v, n, 0.99);
    out[4] = v[n - 1];
    return 0;
}
