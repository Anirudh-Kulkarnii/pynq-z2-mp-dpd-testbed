"""Bit-true integer model of the MP-DPD datapath (golden reference for the RTL). Odd orders only (no sqrt).
 in Q1.15 (x/FS), env=|u|^2 Q2.18, basis Q1.17, coef Q3.15 with per-order left shift s_p, acc frac 32, out Q1.15. Round-half-up, saturate."""
import numpy as np
FX = dict(in_w=16, in_frac=15, fs_in=4.0, env_w=21, env_frac=18, basis_w=18, basis_frac=17, coef_w=18, coef_frac=15, s_max=8, out_w=16, out_frac=15)

def _sat(v, w):
    lo, hi = -(1 << (w - 1)), (1 << (w - 1)) - 1; n = int(np.sum((v < lo) | (v > hi))); return np.clip(v, lo, hi), n
def _rs(v, s):  # round-half-up right shift
    return (v + (1 << (s - 1))) >> s if s > 0 else v << (-s)
def quantize_generic(x, frac, w):
    q, _ = _sat(np.floor(np.asarray(x) * (1 << frac) + 0.5).astype(np.int64), w); return q

def to_int_input(x, fx=FX):
    u = np.asarray(x) / fx["fs_in"]; return quantize_generic(u.real, fx["in_frac"], fx["in_w"]), quantize_generic(u.imag, fx["in_frac"], fx["in_w"])

def quantize_mp(coeffs, orders, memory, fx=FX):
    """Float coeffs -> (cr, ci int arrays [NP*M], shifts [NP]). a' = a*FS^(p-1); s_p smallest shift with |a'|/2^s < 4."""
    c = np.asarray(coeffs).reshape(len(orders), memory); cr = np.zeros(c.shape, np.int64); ci = np.zeros(c.shape, np.int64); sh = np.zeros(len(orders), int)
    for i, p in enumerate(orders):
        a = c[i] * fx["fs_in"] ** (p - 1); mx = max(np.max(np.abs(a.real)), np.max(np.abs(a.imag)), 1e-30); s = 0
        while mx / 2 ** s >= 3.999 and s < fx["s_max"]: s += 1
        sh[i] = s; cr[i] = quantize_generic(a.real / 2 ** s, fx["coef_frac"], fx["coef_w"]); ci[i] = quantize_generic(a.imag / 2 ** s, fx["coef_frac"], fx["coef_w"])
    return cr.ravel(), ci.ravel(), sh

def dequantize_mp(cr, ci, sh, orders, memory, fx=FX):
    out = np.zeros(len(orders) * memory, complex)
    for i, p in enumerate(orders):
        s = slice(i * memory, (i + 1) * memory); out[s] = (cr[s] + 1j * ci[s]) / 2 ** fx["coef_frac"] * 2 ** sh[i] / fx["fs_in"] ** (p - 1)
    return out

def _d(v, m):
    if m == 0: return v
    y = np.zeros_like(v); y[m:] = v[:-m]; return y

def dpd_bittrue(xr, xi, cr, ci, sh, orders, memory, fx=FX, return_phi=False):
    xr = np.asarray(xr, np.int64); xi = np.asarray(xi, np.int64); sat = dict(env=0, basis=0, out=0)
    m2 = xr * xr + xi * xi; env, n = _sat(_rs(m2, 2 * fx["in_frac"] - fx["env_frac"]), fx["env_w"]); sat["env"] += n
    sb = fx["basis_frac"] - fx["in_frac"]; tr, ti = xr << sb, xi << sb; terms = {}; cur = (tr, ti)
    for p in orders:
        if p > 1:
            # t_p = t_{p-2} * env, product frac = basis_frac+env_frac -> shift env_frac
            pr, n1 = _sat(_rs(cur[0] * env, fx["env_frac"]), fx["basis_w"]); pi_, n2 = _sat(_rs(cur[1] * env, fx["env_frac"]), fx["basis_w"]); sat["basis"] += n1 + n2
            cur = (pr, pi_); terms[p] = cur
        else: terms[1] = (tr, ti)
    # note: orders must be consecutive odd starting at 1 for the chain above
    F = fx["basis_frac"] + fx["coef_frac"]; accr = np.zeros(len(xr), np.int64); acci = np.zeros(len(xr), np.int64); phi = []
    for i, p in enumerate(orders):
        for m in range(memory):
            br, bi = _d(terms[p][0], m), _d(terms[p][1], m); c_r, c_i = int(cr[i * memory + m]), int(ci[i * memory + m])
            accr += ((br * c_r - bi * c_i) << int(sh[i])); acci += ((br * c_i + bi * c_r) << int(sh[i]))
    s_out = F - fx["out_frac"]; outr, n1 = _sat(_rs(accr, s_out), fx["out_w"]); outi, n2 = _sat(_rs(acci, s_out), fx["out_w"]); sat["out"] += n1 + n2
    return (outr, outi, sat) if not return_phi else (outr, outi, sat, terms)

def dpd_fixed(x, coeffs, orders, memory, fx=FX):
    xr, xi = to_int_input(x, fx); cr, ci, sh = quantize_mp(coeffs, orders, memory, fx); o_r, o_i, sat = dpd_bittrue(xr, xi, cr, ci, sh, orders, memory, fx)
    return (o_r + 1j * o_i) / 2 ** fx["out_frac"] * fx["fs_in"], sat
