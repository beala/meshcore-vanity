#pragma once
#include "ge.h"
// Without -msimd128 the generic vector types below lower to scalar code.
// That build is the fallback for browsers without WebAssembly SIMD.
#ifdef __wasm_simd128__
#include <wasm_simd128.h>
#endif

// Four signed radix-2^25.5 field elements, one per SIMD lane.
typedef int V __attribute__((vector_size(16)));
typedef long long L __attribute__((vector_size(16)));
typedef unsigned long long U __attribute__((vector_size(16)));
typedef struct {
    V a[10];
} F;
static void put(F *f, const fe a, int lane) {
    for (int i = 0; i < 10; i++)
        f->a[i][lane] = a[i];
}
static F splat(const fe a) {
    F x;
    for (int i = 0; i < 10; i++)
#ifdef __wasm_simd128__
        x.a[i] = (V)wasm_i32x4_splat(a[i]);
#else
        x.a[i] = (V){a[i], a[i], a[i], a[i]};
#endif
    return x;
}
static void get(fe a, const F *f, int lane) {
    for (int i = 0; i < 10; i++)
        a[i] = f->a[i][lane];
}
static inline F sum(F a, F b) {
    for (int i = 0; i < 10; i++)
        a.a[i] += b.a[i];
    return a;
}
static inline F sub(F a, F b) {
    for (int i = 0; i < 10; i++)
        a.a[i] -= b.a[i];
    return a;
}

#define INLINE static inline __attribute__((always_inline))
INLINE L widen(V x, V y, int high) {
#ifdef __wasm_simd128__
    return high ? (L)wasm_i64x2_extmul_high_i32x4((v128_t)x, (v128_t)y)
                : (L)wasm_i64x2_extmul_low_i32x4((v128_t)x, (v128_t)y);
#else
    int o = high ? 2 : 0;
    return (L){(long long)x[o] * y[o], (long long)x[o + 1] * y[o + 1]};
#endif
}

// Write x = P(B) + 2^26 Q(B) with B=2^51, and similarly for y.
// B^5 = 19 mod p. Three 5x5 convolutions give PR, QS and the
// cross term PS+QR. Since 2^52 = 2B, QS moves up one digit.
// Inputs are at most sums of two normalized ref10 outputs, so even
// 19*(r+s) fits int32 (19*1.01*(2^26+2^25) < 2^31).
INLINE void convolution(L z[10], const F *x, const F *y, int high) {
    L a[5], b[5], c[5];
#pragma clang loop unroll(full)
    for (int k = 0; k < 5; k++) {
        L u = {0}, v = {0}, t = {0};
#pragma clang loop unroll(full)
        for (int i = 0; i < 5; i++) {
            int j = (k + 5 - i) % 5;
            V p = x->a[2 * i], q = x->a[2 * i + 1], r = y->a[2 * j], s = y->a[2 * j + 1];
            if (i > k) {
                r *= 19;
                s *= 19;
            }
            u += widen(p, r, high);
            v += widen(q, s, high);
            t += widen(p + q, r + s, high);
        }
        a[k] = u;
        b[k] = v;
        c[k] = t - u - v;
    }
#pragma clang loop unroll(full)
    for (int k = 0; k < 5; k++) {
        z[2 * k] = a[k] + (k ? 2 * b[k - 1] : 38 * b[4]);
        z[2 * k + 1] = c[k];
    }
}

// Center digits with logical shifts. Each product here has at least
// one normalized operand, so the accumulated coefficients fit below
// 2^60 in magnitude. The bias cancels exactly in the carry.
INLINE void carry(L z[10], int i) {
    int n = 26 - i % 2;
    L t = z[i] + (1LL << 60) + (1LL << (n - 1));
    L c = (L)((U)t >> n) - (1LL << (60 - n));
    z[(i + 1) % 10] += i == 9 ? ((c << 4) + (c << 1) + c) : c;
    z[i] = (t & ((1LL << n) - 1)) - (1LL << (n - 1));
}

static __attribute__((noinline)) void mul(F *out, const F *x, const F *y) {
    L lo[10], hi[10];
    convolution(lo, x, y, 0);
    convolution(hi, x, y, 1);
// Two parallel chains. Revisit limbs 5 and 0 after their neighbors wrap.
#pragma clang loop unroll(full)
    for (int j = 0; j < 12; j++) {
        int i = (j == 10 ? 5 : j == 11 ? 0 : j / 2 + 5 * (j % 2));
        carry(lo, i);
        carry(hi, i);
    }
#pragma clang loop unroll(full)
    for (int i = 0; i < 10; i++)
#ifdef __wasm_simd128__
        out->a[i] = (V)wasm_i32x4_shuffle((v128_t)lo[i], (v128_t)hi[i], 0, 2, 4, 6);
#else
        out->a[i] = __builtin_shufflevector((V)lo[i], (V)hi[i], 0, 2, 4, 6);
#endif
}
#undef INLINE
