"""Closed-loop DPD: x -> DPD -> PA -> feedback -> align -> ILA(LS/RLS) -> coefficient update. Controller sees ONLY the feedback capture;
truth metrics use the PA output directly. Software timing is host wall-clock and is NOT hardware timing."""
import time, numpy as np
from simulation import metrics as mt
from algorithms.alignment import align_phase_only
from algorithms.mp_dpd import ls_extract, stability_check
from algorithms.rls import rls_extract

GUARD = 100   # alignment zero-fills up to |delay|+FIR samples at the block edges; exclude them from measured NMSE and the LS fit

class ClosedLoop:
    def __init__(self, model, cfg, fb, solver="ls", rls_kw=None):
        self.model, self.cfg, self.fb, self.solver, self.rls_kw = model, cfg, fb, solver, rls_kw or {}
        self.c = model.identity(); self.g_t = None; self.n_updates = 0; self.rls_state = None; self.kappa = cfg["dpd"]["target_peak_fraction"]; self.last = {}; self._low = 0
    def _reach(self, yh, x):
        return np.max(np.abs(yh)) / (self.g_t * np.max(np.abs(x)))
    def transmit(self, pa, x):
        u = self.model.apply(x, self.c); y = pa(u); return u, y, self.fb(y)
    def capture(self, pa, wf):
        u, y, y_fb = self.transmit(pa, wf.x); yh, est = align_phase_only(wf.x, y_fb)
        if self.g_t is None: self.g_t = self.kappa * np.max(np.abs(yh)) / np.max(np.abs(wf.x))
        # peak_reach: if the target peak is unreachable with the current PA, lower the target gain (never raise above initial)
        reach = self._reach(yh, wf.x)
        self._low = self._low + 1 if reach < 0.97 else 0   # persistence: one unlucky high-PAPR block must not lower the target gain
        meas = dict(nmse_db=mt.nmse_db(yh[GUARD:-GUARD], wf.x[GUARD:-GUARD]), reach=float(reach), delay=est["delay"], phase_deg=est["phase_deg"], gain=est["gain"])
        return u, y, yh, meas
    def update(self, u, yh, wf, gamma_adapt=True):
        d, m = self.cfg["dpd"], self.model; t0 = time.perf_counter()
        if gamma_adapt:
            reach = self._reach(yh, wf.x)
            if reach < 0.97 and self._low >= 2: self.g_t *= reach * 0.98
        sl = slice(max(m.warmup, GUARD), len(wf.x) - max(m.tail, GUARD)); A = m.basis(yh / self.g_t)[sl]; dv = u[sl]
        if self.solver == "rls": cn, rep, self.rls_state = rls_extract(A, dv, state=self.rls_state, **self.rls_kw)
        else: cn, rep = ls_extract(A, dv, d["cond_warn"], d["cond_fail"], d["ridge_rel"])
        ok, why = stability_check(cn, rep, wf.x, d, model=m); dt = time.perf_counter() - t0
        if ok: self.c = cn; self.n_updates += 1
        L = self.cfg["loop"]; axi_us = m.n_coeffs * 2 * L["axi_cycles_per_write"] / L["axi_clk_hz"] * 1e6
        return dict(accepted=ok, reasons=why, sw_solve_s=dt, axi_write_us_est=axi_us, cond=rep.cond_scaled)
