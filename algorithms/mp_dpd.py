"""MP DPD basis/application/LS extraction/stability. Single convention for extraction AND application:
   z[n] = sum_p sum_m a[p,m] x[n-m]|x[n-m]|^(p-1), x[n<0]=0, coefficient index = i_p*M + m."""
from dataclasses import dataclass, field
import numpy as np

def _delay(x, m):
    if m == 0: return x
    y = np.zeros_like(x); y[m:] = x[:-m]; return y

def mp_basis(x, orders=(1, 3, 5, 7), memory=5):
    x = np.asarray(x, complex); cols = []
    for p in orders:
        term = x * np.abs(x) ** (p - 1)
        for m in range(memory): cols.append(_delay(term, m))
    return np.stack(cols, axis=1)

def apply_mp(x, coeffs, orders=(1, 3, 5, 7), memory=5): return mp_basis(x, orders, memory) @ coeffs

def identity_coeffs(orders=(1, 3, 5, 7), memory=5):
    c = np.zeros(len(orders) * memory, complex); c[list(orders).index(1) * memory] = 1.0; return c

@dataclass
class LSReport:
    cond_raw: float = np.nan; cond_scaled: float = np.nan; ridge_lambda: float = 0.0; ridge_used: bool = False
    fit_nmse_db: float = np.nan; coef_norm: float = np.nan; ok: bool = True; reasons: list = field(default_factory=list)

def ls_extract(A, d, cond_warn=1e6, cond_fail=1e12, ridge_rel=1e-6, force_ridge_rel=None):
    rep = LSReport(); K = A.shape[1]
    rep.cond_raw = np.linalg.svd(A, compute_uv=False)[0] / max(np.linalg.svd(A, compute_uv=False)[-1], 1e-300)
    cn = np.linalg.norm(A, axis=0) / np.sqrt(A.shape[0]); cn[cn == 0] = 1.0; As = A / cn
    s = np.linalg.svd(As, compute_uv=False); rep.cond_scaled = s[0] / max(s[-1], 1e-300)
    rel = force_ridge_rel if force_ridge_rel is not None else (ridge_rel if rep.cond_scaled > cond_warn else 0.0)
    if rel > 0:
        lam = rel * np.sum(np.abs(As) ** 2) / K; rep.ridge_lambda, rep.ridge_used = lam, True
        cs, *_ = np.linalg.lstsq(np.vstack([As, np.sqrt(lam) * np.eye(K)]), np.concatenate([d, np.zeros(K, complex)]), rcond=None)
    else:
        cs, *_ = np.linalg.lstsq(As, d, rcond=None)
    c = cs / cn
    rep.fit_nmse_db = 10 * np.log10(np.sum(np.abs(A @ c - d) ** 2) / np.sum(np.abs(d) ** 2)); rep.coef_norm = float(np.linalg.norm(c))
    return c, rep

def stability_check(c, rep, x_probe, dcfg, orders=(1, 3, 5, 7), memory=5, model=None):
    reasons = []
    if not np.all(np.isfinite(c)): return False, ["non-finite coefficients"]
    if rep.cond_scaled > dcfg["cond_fail"]: reasons.append(f"cond {rep.cond_scaled:.2e} > cond_fail")
    if np.max(np.abs(c)) > dcfg["coef_abs_max"]: reasons.append(f"max|coef| {np.max(np.abs(c)):.2f} > coef_abs_max")
    z = model.apply(x_probe, c) if model is not None else apply_mp(x_probe, c, orders, memory)
    if not np.all(np.isfinite(z)): reasons.append("non-finite DPD output")
    elif np.max(np.abs(z)) / np.max(np.abs(x_probe)) > dcfg["output_peak_ratio_max"]: reasons.append("output peak ratio above limit")
    return len(reasons) == 0, reasons
