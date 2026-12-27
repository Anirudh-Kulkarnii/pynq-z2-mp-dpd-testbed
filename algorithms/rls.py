"""Exponentially-weighted complex RLS (column-scaled). lam=1, large delta -> plain LS."""
import numpy as np
from .mp_dpd import LSReport

class RLS:
    def __init__(self, K, lam=1.0, delta=1e6, w0=None):
        self.lam = lam; self.P = np.eye(K, dtype=complex) * delta
        self.w = np.zeros(K, complex) if w0 is None else w0.astype(complex).copy()
    def update(self, A, d, passes=1):
        P, w, lam = self.P, self.w, self.lam
        for _ in range(passes):
            for a, dn in zip(A, d):
                Pa = P @ a.conj(); k = Pa / (lam + (a @ Pa)); w = w + k * (dn - a @ w)
                P = (P - np.outer(k, a @ P)) / lam; P = 0.5 * (P + P.conj().T)
        self.P, self.w = P, w; return w

def rls_extract(A, d, lam=1.0, delta=1e6, passes=1, state=None):
    cn = np.linalg.norm(A, axis=0) / np.sqrt(A.shape[0]); cn[cn == 0] = 1.0; As = A / cn
    s = np.linalg.svd(As, compute_uv=False)
    rep = LSReport(cond_raw=np.nan, cond_scaled=s[0] / max(s[-1], 1e-300), ridge_lambda=1.0 / delta)
    if state is None: state = RLS(A.shape[1], lam, delta)
    else: state.lam = lam
    c = state.update(As, d, passes) / cn
    rep.fit_nmse_db = 10 * np.log10(np.sum(np.abs(A @ c - d) ** 2) / np.sum(np.abs(d) ** 2)); rep.coef_norm = float(np.linalg.norm(c))
    return c, rep, state
