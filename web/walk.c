// Paired Edwards projections as in src/avx.cpp, using MeshCore's field math.
#include "field.h"
enum { N = 2048 };

#ifndef __wasm_bulk_memory__
// The MVP fallback has no bulk memory instructions or libc.
// Field structs are 16-byte aligned, so copy eight bytes at a time.
__attribute__((no_builtin)) void *memcpy(void *d, const void *s, unsigned long n) {
    unsigned char *o = d;
    const unsigned char *i = s;
    if ((((unsigned long)o | (unsigned long)i) & 7) == 0)
        for (; n >= 8; n -= 8, o += 8, i += 8)
            *(unsigned long long *)o = *(const unsigned long long *)i;
    while (n--)
        *o++ = *i++;
    return d;
}
__attribute__((no_builtin)) void *memset(void *d, int c, unsigned long n) {
    unsigned char *o = d;
    while (n--)
        *o++ = c;
    return d;
}
#endif

static struct {
    F u, v, duv;
} table[N / 8];
static struct {
    F num, den, prod;
} rows[N / 4];
static ge_p3 center;
static ge_cached stride;
static unsigned char scalar[32], pub[32];
static unsigned words[N];

static void step(ge_cached *out, unsigned n) {
    unsigned char bytes[32] = {n, n >> 8, n >> 16, n >> 24};
    ge_p3 p;
    ge_scalarmult_base(&p, bytes);
    ge_p3_to_cached(out, &p);
}
static void advance(ge_p3 *p, const ge_cached *q) {
    ge_p1p1 r;
    ge_add(&r, p, q);
    ge_p1p1_to_p3(p, &r);
}
unsigned char *origin(void) { return scalar; }
unsigned *prefixes(void) { return words; }
void init(void) {
    const fe d = {-10913610, 13857413, -15372611, 6949391,   114729,
                  -8787816,  -6275908, -3247719,  -18696448, -12055116};
    ge_cached delta;
    ge_p3 q;
    ge_p3_0(&q);
    step(&delta, 4);
    advance(&q, &delta);
    step(&delta, 8);
    // Normalize 64 successive offsets together. Share one inversion per
    // chunk while keeping the scratch space within the WASM stack.
    enum { CHUNK = 64 };
    _Static_assert(N % (2 * CHUNK) == 0, "offset chunk size");
    for (int base = 0; base < N / 2; base += CHUNK) {
        ge_p3 points[CHUNK];
        fe prefix[CHUNK], product;
        fe_1(product);
        for (int j = 0; j < CHUNK; j++) {
            points[j] = q;
            fe_copy(prefix[j], product);
            fe_mul(product, product, q.Z);
            advance(&q, &delta);
        }
        fe_invert(product, product);
        for (int j = CHUNK - 1; j >= 0; j--) {
            int i = base + j;
            fe inv, u, v, duv;
            fe_mul(inv, product, prefix[j]);
            fe_mul(product, product, points[j].Z);
            fe_mul(u, points[j].X, inv);
            fe_mul(v, points[j].Y, inv);
            fe_mul(duv, points[j].T, inv);
            fe_mul(duv, duv, d);
            put(&table[i / 4].u, u, i % 4);
            put(&table[i / 4].v, v, i % 4);
            put(&table[i / 4].duv, duv, i % 4);
        }
    }
    ge_scalarmult_base(&center, scalar);
    step(&delta, 4 * (N - 1));
    advance(&center, &delta);
    step(&stride, 8 * N);
}
// Return the first matching index, or N. The caller reconstructs the
// scalar from the original clamped value and the absolute candidate index.
int scan(unsigned mask, unsigned target) {
    fe one;
    fe_1(one);
    F prod = splat(one), inv = {0};
    F x = splat(center.X), y = splat(center.Y), z = splat(center.Z), t = splat(center.T);
    for (int i = 0; i < N / 8; i++) {
        F xx, yy, tt;
        mul(&xx, &x, &table[i].u);
        mul(&yy, &y, &table[i].v);
        mul(&tt, &t, &table[i].duv);
        rows[2 * i].num = sub(yy, xx);
        rows[2 * i].den = sum(z, tt);
        rows[2 * i + 1].num = sum(yy, xx);
        rows[2 * i + 1].den = sub(z, tt);
        for (int j = 2 * i; j <= 2 * i + 1; j++) {
            rows[j].prod = prod;
            mul(&prod, &prod, &rows[j].den);
        }
    }
    // One inversion across all four product chains.
    fe factors[4], prefix[4], tail;
    for (int j = 0; j < 4; j++)
        get(factors[j], &prod, j);
    fe_copy(prefix[0], factors[0]);
    for (int j = 1; j < 4; j++)
        fe_mul(prefix[j], prefix[j - 1], factors[j]);
    fe_invert(tail, prefix[3]);
    for (int j = 3; j > 0; j--) {
        fe a;
        fe_mul(a, tail, prefix[j - 1]);
        put(&inv, a, j);
        fe_mul(tail, tail, factors[j]);
    }
    put(&inv, tail, 0);
    for (int i = N / 4 - 1; i >= 0; i--) {
        F zi, r;
        mul(&zi, &inv, &rows[i].prod);
        mul(&inv, &inv, &rows[i].den);
        mul(&r, &rows[i].num, &zi);
        // Same quotient as fe_tobytes. Only the low 32 bits are needed.
        V q = (19 * r.a[9] + (1 << 24)) >> 25;
#pragma clang loop unroll(full)
        for (int j = 0; j < 10; j++)
            q = (r.a[j] + q) >> (26 - j % 2);
        V low = r.a[0] + 19 * q + (r.a[1] << 26);
        int off = i / 2 * 4;
#ifdef __wasm_simd128__
        if (i & 1)
            wasm_v128_store(words + N / 2 + off, (v128_t)low);
        else
            wasm_v128_store(words + N / 2 - off - 4,
                            wasm_i32x4_shuffle((v128_t)low, (v128_t)low, 3, 2, 1, 0));
#else
        for (int j = 0; j < 4; j++) {
            if (i & 1)
                words[N / 2 + off + j] = low[j];
            else
                words[N / 2 - off - 1 - j] = low[j];
        }
#endif
    }
    advance(&center, &stride);
#ifndef __wasm_simd128__
    for (int i = 0; i < N; i++)
        if ((words[i] & 255) - 1u < 254u && (words[i] & mask) == target)
            return i;
#else
    for (int i = 0; i < N; i += 4) {
        v128_t a = wasm_v128_load(words + i);
        v128_t b = wasm_v128_and(a, wasm_i32x4_splat(255));
        v128_t valid = wasm_u32x4_lt(wasm_i32x4_sub(b, wasm_i32x4_splat(1)), wasm_i32x4_splat(254));
        v128_t match =
            wasm_i32x4_eq(wasm_v128_and(a, wasm_i32x4_splat(mask)), wasm_i32x4_splat(target));
        unsigned hits = wasm_i32x4_bitmask(wasm_v128_and(valid, match));
        if (hits)
            return i + __builtin_ctz(hits);
    }
#endif
    return N;
}
unsigned char *public_key(void) {
    ge_p3 p;
    ge_scalarmult_base(&p, scalar);
    ge_p3_tobytes(pub, &p);
    return pub;
}
