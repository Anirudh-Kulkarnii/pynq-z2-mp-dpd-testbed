"""Indirect Learning Architecture around a simulated PA (ideal feedback). Post-distorter fit F(y/g_t) ~ u (LS or RLS), copied to the predistorter."""
import numpy as np
from simulation import metrics as mt
from .mp_dpd import apply_mp, ls_extract, stability_check
from .models import MPModel
from .rls import rls_extract

def _mdl(cfg, model): return model if model is not None else MPModel(tuple(cfg["dpd"]["orders"]), int(cfg["dpd"]["memory"]))

def target_gain(y0, x, dcfg):
    g_ls = mt.ls_gain(y0, x)
    if dcfg["target_gain_mode"] == "ls_average": return g_ls
    return dcfg["target_peak_fraction"] * np.max(np.abs(y0)) / np.max(np.abs(x)) * np.exp(1j * np.angle(g_ls))

def capture(pa, x, coeffs, orders, memory, fb_snr_db=None, rng=None, model=None):
    u = model.apply(x, coeffs) if model is not None else apply_mp(x, coeffs, orders, memory); y = pa(u); y_fb = y
    if fb_snr_db is not None:
        sig = np.sqrt(np.mean(np.abs(y) ** 2) / 10 ** (fb_snr_db / 10) / 2)
        y_fb = y + sig * (rng.standard_normal(len(y)) + 1j * rng.standard_normal(len(y)))
    return u, y, y_fb

def run_ila(pa, wf, cfg, fb_snr_db=None, force_ridge_rel=None, n_iter=None, init_coeffs=None, noise_seed=None, model=None, solver="ls", rls_kw=None):
    d, mc = cfg["dpd"], cfg["metrics"]; mdl = _mdl(cfg, model); n_iter = d["ila_iterations"] if n_iter is None else n_iter
    rng = np.random.default_rng(cfg["seeds"]["feedback_noise"] if noise_seed is None else noise_seed)
    c = mdl.identity() if init_coeffs is None else init_coeffs.copy(); hist, best_c, best, g_t = [], c.copy(), np.inf, None
    sl = slice(mdl.warmup, len(wf.x) - mdl.tail)
    for k in range(n_iter + 1):
        u, y, y_fb = capture(pa, wf.x, c, None, None, fb_snr_db, rng, model=mdl); m = mt.all_metrics(y, wf, mc)
        if g_t is None: g_t = target_gain(y, wf.x, d) if init_coeffs is None else mt.ls_gain(y, wf.x)
        row = dict(iteration=k, accepted=True, note="", ext_cond_scaled=np.nan, ext_cond_raw=np.nan, ext_ridge_lambda=np.nan, ext_fit_nmse_db=np.nan,
                   coef_norm=float(np.linalg.norm(c)), peak_ratio=float(np.max(np.abs(u)) / np.max(np.abs(wf.x))), **m)
        if k > 0 and m["nmse_db"] > best + d["rollback_tol_db"]:
            row.update(accepted=False, note="rollback: NMSE worsened"); hist.append(row); c = best_c.copy(); break
        if m["nmse_db"] < best: best, best_c = m["nmse_db"], c.copy()
        hist.append(row)
        if k == n_iter: break
        A, dv = mdl.basis(y_fb / g_t)[sl], u[sl]
        if solver == "rls": c_new, rep, _ = rls_extract(A, dv, **(rls_kw or {}))
        else: c_new, rep = ls_extract(A, dv, d["cond_warn"], d["cond_fail"], d["ridge_rel"], force_ridge_rel)
        ok, why = stability_check(c_new, rep, wf.x, d, model=mdl)
        diag = dict(ext_cond_scaled=rep.cond_scaled, ext_cond_raw=rep.cond_raw, ext_ridge_lambda=rep.ridge_lambda, ext_fit_nmse_db=rep.fit_nmse_db)
        if not ok: hist[-1].update(note="update rejected: " + "; ".join(why), **diag); break
        hist[-1].update(diag); c = c_new
    return dict(coeffs=best_c, history=hist, g_target=g_t, final_coeffs=c, model=mdl)

def evaluate(pa, wf, cfg, coeffs, model=None):
    mdl = _mdl(cfg, model); u = mdl.apply(wf.x, coeffs); y = pa(u); m = mt.all_metrics(y, wf, cfg["metrics"])
    m["peak_ratio"] = float(np.max(np.abs(u)) / np.max(np.abs(wf.x))); return m, u, y

def matched_backoff_baseline(pa_factory, wf, cfg, target_out_rms):
    lo, hi = 0.0, 60.0
    for _ in range(60):
        mid = 0.5 * (lo + hi); r = np.sqrt(np.mean(np.abs(pa_factory(mid)(wf.x)) ** 2)); lo, hi = (mid, hi) if r > target_out_rms else (lo, mid)
    ibo = 0.5 * (lo + hi); return ibo, mt.all_metrics(pa_factory(ibo)(wf.x), wf, cfg["metrics"])
